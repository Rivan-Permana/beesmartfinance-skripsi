"""Laporan setelah tutup buku, plafon anggaran, dan arus kas Beranda."""

import uuid
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import DatabaseError, transaction
from rest_framework.test import APITestCase

from accounting.models import MsPeriodeAkuntansi, TrAnggaran, TrJurnal, TrJurnalDetail
from accounting.services import close_period, post_reversal
from accounting.test_anggaran_bulanan import _akun


class LaporanAkurasiTests(APITestCase):
    def setUp(self):
        for kode, nama, posisi in (
            ("111", "Kas di Tangan", "D"), ("112", "Kas di Bank", "D"), ("115", "Kas PG", "D"),
            ("121", "Aset Tetap", "D"), ("311", "Modal", "K"), ("312", "Laba Ditahan", "K"),
            ("411", "SPP", "K"), ("5401", "Administrasi", "D"),
        ):
            _akun(kode, nama, posisi)
        self.periode = MsPeriodeAkuntansi.objects.create(
            kode="2025/2026", tgl_mulai=date(2025, 7, 1), tgl_selesai=date(2026, 6, 30))
        self.user = get_user_model().objects.create_user("keu")
        self.user.groups.add(Group.objects.get(name="Finance"))
        self.client.force_authenticate(self.user)

    def jurnal(self, on, debit, kredit, nilai):
        j = TrJurnal.objects.create(id=uuid.uuid4(), no_bukti=str(uuid.uuid4()), tanggal=on)
        TrJurnalDetail.objects.create(jurnal=j, kode_akun_id=debit, debit=nilai, kredit=0)
        TrJurnalDetail.objects.create(jurnal=j, kode_akun_id=kredit, debit=0, kredit=nilai)
        TrJurnal.objects.filter(pk=j.pk).update(status="POSTED")
        return j

    def ambil(self, url):
        res = self.client.get(f"/api/v1/{url}")
        self.assertEqual(res.status_code, 200, res.data)
        return res.data

    def _setahun(self):
        self.jurnal(date(2025, 8, 1), "112", "411", 500)
        self.jurnal(date(2026, 6, 10), "112", "411", 1000)
        self.jurnal(date(2026, 6, 20), "5401", "112", 300)
        self.jurnal(date(2026, 8, 5), "112", "411", 50)

    def _laba(self):
        p = self.periode.pk
        bulanan = {(r["tahun"], r["bulan"]): (r["pendapatan"], r["beban"])
                   for r in self.ambil(f"dashboard/laba-rugi-bulanan/?periode={p}")["data"]}
        kalender = {r["bulan"]: (r["pendapatan"], r["beban"])
                    for r in self.ambil("dashboard/laba-rugi-bulanan/?tahun=2026")["data"]}
        return {
            "tahun": self.ambil("laporan/laba-rugi/?tahun=2026")["laba_rugi"],
            "periode": self.ambil(f"laporan/laba-rugi/?periode={p}")["laba_rugi"],
            "beranda": self.ambil(f"dashboard/ringkasan/?periode={p}")["surplus_defisit"],
            "juni": bulanan[(2026, 6)], "juni_kalender": kalender[6],
            "realisasi": self.ambil(f"laporan/anggaran-bulanan/?periode={p}")["akun"][0]["total_realisasi"],
        }

    def test_laba_rugi_tidak_berubah_oleh_tutup_buku(self):
        self._setahun()
        sebelum = self._laba()
        self.assertEqual((sebelum["tahun"], sebelum["periode"], sebelum["juni"]), (750, 1200, (1000, 300)))
        close_period(self.periode, user=self.user, akun_ekuitas="312")
        self.assertEqual(self._laba(), sebelum)

    def test_saldo_kumulatif_tetap_memuat_jurnal_penutup(self):
        self._setahun()
        close_period(self.periode, user=self.user, akun_ekuitas="312")
        posisi = self.ambil("laporan/posisi-keuangan/?tahun=2026")
        saldo = {r["kode_akun"]: r["saldo_akhir"] for k in posisi.values() for r in k}
        # Laba yang sudah ditutup ada di ekuitas; sisanya (Agustus) masih laba berjalan.
        self.assertEqual((saldo["112"], saldo["312"]), (1250, 1200))
        neraca = {r["kode_akun"]: r["saldo_akhir"] for r in self.ambil("laporan/neraca-saldo/?tahun=2026")}
        self.assertEqual((neraca["411"], neraca["5401"]), (50, 0))

    def test_pembalik_jurnal_penutup_tidak_menggandakan_laba(self):
        self._setahun()
        sebelum = self.ambil(f"laporan/laba-rugi/?tahun={date.today().year}")["laba_rugi"]
        penutup = close_period(self.periode, user=self.user, akun_ekuitas="312")
        post_reversal(penutup, user=self.user)
        self.assertEqual(self.ambil(f"laporan/laba-rugi/?tahun={date.today().year}")["laba_rugi"], sebelum)

    # --- Anggaran: hanya plafon tahunan yang menolak beban ---
    def anggaran(self, nominal, tahun=2025, bulan=None, periode=True):
        return TrAnggaran.objects.create(kode_akun_id="5401", tahun_anggaran=tahun, bulan=bulan,
                                         nominal_anggaran=nominal, periode=self.periode if periode else None)

    def ditolak(self, on, nilai):
        with self.assertRaisesMessage(DatabaseError, "Pagu anggaran terlampaui"), transaction.atomic():
            self.jurnal(on, "5401", "112", nilai)

    def test_plafon_tidak_ditambah_anggaran_bulanan(self):
        self.anggaran(1000)
        self.anggaran(400, bulan=8)
        self.jurnal(date(2025, 8, 1), "5401", "112", 1000)
        self.ditolak(date(2025, 8, 2), 1)

    def test_plafon_berlaku_setahun_pelajaran_melintasi_tahun_kalender(self):
        self.anggaran(1000)
        self.jurnal(date(2025, 3, 1), "5401", "112", 900)  # sebelum tahun pelajaran, tidak dihitung
        self.jurnal(date(2025, 9, 1), "5401", "112", 700)
        self.ditolak(date(2026, 2, 1), 301)
        self.jurnal(date(2026, 2, 1), "5401", "112", 300)
        self.jurnal(date(2026, 7, 1), "5401", "112", 5000)  # tahun pelajaran berikutnya tanpa plafon

    def test_anggaran_bulanan_tanpa_plafon_tidak_menolak(self):
        self.anggaran(100, tahun=2026, bulan=1)
        self.jurnal(date(2026, 2, 1), "5401", "112", 5000)

    def test_plafon_lama_tanpa_periode_memakai_tahun_kalender(self):
        self.anggaran(100, tahun=2026, periode=False)
        self.jurnal(date(2025, 12, 31), "5401", "112", 900)
        self.ditolak(date(2026, 1, 1), 101)

    def test_tutup_buku_tidak_membuka_kembali_plafon_lama(self):
        self.anggaran(100, tahun=2026, periode=False)
        self.jurnal(date(2026, 3, 1), "5401", "112", 100)
        close_period(self.periode, user=self.user, akun_ekuitas="312")
        self.ditolak(date(2026, 8, 1), 1)

    def test_laporan_realisasi_memakai_plafon_dan_tahun_pelajaran(self):
        self.anggaran(1000)
        self.anggaran(400, bulan=8)
        self.anggaran(200, tahun=2026, bulan=1)  # bagian dari plafon yang sama
        self.jurnal(date(2025, 8, 1), "5401", "112", 250)
        self.jurnal(date(2026, 1, 1), "5401", "112", 50)
        baris = self.ambil("laporan/realisasi-anggaran/?tahun=2025")
        self.assertEqual([(r["pagu"], r["realisasi"], r["sisa_pagu"]) for r in baris], [(1000, 300, 700)])
        self.assertEqual(self.ambil("laporan/realisasi-anggaran/?tahun=2026"), [])

    def test_laporan_realisasi_tanpa_plafon_menjumlahkan_bulanan(self):
        self.anggaran(400, bulan=8)
        self.anggaran(100, bulan=9)
        self.jurnal(date(2025, 8, 1), "5401", "112", 250)
        baris = self.ambil("laporan/realisasi-anggaran/?tahun=2025")
        self.assertEqual([(r["pagu"], r["realisasi"]) for r in baris], [(500, 250)])

    # --- Arus kas ---
    def test_arus_kas_memakai_akun_kas_dan_netto_antarkas(self):
        self.jurnal(date(2026, 2, 1), "112", "411", 1000)
        self.jurnal(date(2026, 2, 2), "5401", "111", 200)
        self.jurnal(date(2026, 2, 3), "115", "112", 700)   # pindah dana antarkas
        self.jurnal(date(2026, 3, 1), "121", "311", 9000)  # tanpa kas
        rows = self.ambil("dashboard/prediksi-kas/?tahun=2026")
        self.assertEqual(
            [(r["periode"], r["tahun"], r["bulan"], r["arus_kas_masuk"], r["arus_kas_keluar"], r["net_cash_flow_bulanan"]) for r in rows],
            [("2026-02", 2026, 2, Decimal(1000), Decimal(200), Decimal(800))],
        )
        self.assertEqual(len(self.ambil(f"dashboard/prediksi-kas/?periode={self.periode.pk}")), 1)
        self.assertEqual(self.ambil("dashboard/prediksi-kas/?tahun=2025"), [])
