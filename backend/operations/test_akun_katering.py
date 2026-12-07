"""Pendapatan katering: 419 bila ada, kalau tidak 417; tidak lagi bercampur dengan 412 Uang Masuk."""

from datetime import date
from importlib import import_module
from types import SimpleNamespace
import uuid

from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.test import TestCase

from accounting.models import MsCoa
from operations.models import AlokasiPembayaranTagihan, MsPostingRule, PembayaranTagihan, Siswa, Tagihan, TagihanDetail
from operations.services.coa_resolve import resolve_komponen_pendapatan, seed_system_posting_rules
from operations.test_api import _coa


class AkunKateringTests(TestCase):
    def setUp(self):
        _coa("112", "Kas di Bank", "D")
        _coa("412", "Uang Masuk", "K")
        _coa("417", "Pendapatan Lain-lain", "K")

    def migrasi(self):
        # Model versi migrasi, bukan model sekarang: kolomnya lebih sedikit.
        lama = MigrationLoader(connection).project_state(("operations", "0024_akun_katering")).apps
        modul = import_module("operations.migrations.0024_akun_katering")
        modul.pindahkan_katering(lama, SimpleNamespace(connection=connection))

    def rule(self, komponen, akun):
        return MsPostingRule.objects.create(event_code="TAGIHAN", komponen=komponen, akun_debit_id="112", akun_kredit_id=akun)

    def test_akun_katering(self):
        self.assertEqual(resolve_komponen_pendapatan("KATERING"), "417")
        _coa("419", "Pendapatan Katering", "K")
        self.assertEqual(resolve_komponen_pendapatan("KATERING"), "419")
        self.assertEqual(resolve_komponen_pendapatan("UANG_MASUK"), "412")

    def test_seed_posting_rule_tidak_mengunci_akun_cadangan(self):
        for kode, nama, posisi in (("211", "Utang Gaji", "K"), ("411", "SPP", "K"), ("5301", "Beban Gaji", "D")):
            _coa(kode, nama, posisi)
        seed_system_posting_rules()
        _coa("419", "Pendapatan Katering", "K")
        _coa("418", "Pendapatan LSU", "K")
        self.assertEqual([resolve_komponen_pendapatan(k) for k in ("KATERING", "LSU", "SPP")], ["419", "418", "411"])

    def test_migrasi_hanya_rule_katering_lama_dan_rincian_belum_dibayar(self):
        self.rule("KATERING", "412")
        self.rule("UANG_MASUK", "412")
        tagihan = Tagihan.objects.create(siswa=Siswa.objects.create(nama="Uji"), periode_bulan=2, periode_tahun=2026, total=30)
        belum, dibayar, masuk = [
            TagihanDetail.objects.create(tagihan=tagihan, komponen=k, akun_pendapatan_id="412", nominal=10)
            for k in ("KATERING", "KATERING", "UANG_MASUK")
        ]
        bayar = PembayaranTagihan.objects.create(tagihan=tagihan, tanggal=date(2026, 3, 1), no_bukti="A", nominal=10,
                                                 request_id=uuid.uuid4(), saldo_awal=True)
        AlokasiPembayaranTagihan.objects.create(pembayaran=bayar, detail=dibayar, nominal=10)
        self.migrasi()
        for d in (belum, dibayar, masuk):
            d.refresh_from_db()
        self.assertEqual([d.akun_pendapatan_id for d in (belum, dibayar, masuk)], ["419", "412", "412"])
        self.assertEqual(list(MsPostingRule.objects.values_list("komponen", "akun_kredit_id")), [("UANG_MASUK", "412")])
        self.assertEqual(resolve_komponen_pendapatan("KATERING"), "419")

    def test_migrasi_membuat_419_seperti_417(self):
        self.migrasi()
        self.migrasi()
        akun, lain = MsCoa.objects.get(kode_akun="419"), MsCoa.objects.get(kode_akun="417")
        self.assertEqual((akun.nama_akun, akun.posisi_normal, akun.is_active), ("Pendapatan Katering", "K", True))
        self.assertEqual(akun.sub_golongan_id, lain.sub_golongan_id)

    def test_migrasi_tidak_mengubah_419_yang_sudah_ada(self):
        _coa("419", "Dibuat Sekolah", "K")
        self.migrasi()
        self.assertEqual(MsCoa.objects.get(kode_akun="419").nama_akun, "Dibuat Sekolah")

    def test_migrasi_melewati_basis_data_tanpa_coa(self):
        MsCoa.objects.all().delete()
        self.migrasi()
        self.assertFalse(MsCoa.objects.exists())

    def test_migrasi_membiarkan_rule_pilihan_sekolah(self):
        self.rule("KATERING", "417")
        self.migrasi()
        self.assertEqual(MsPostingRule.objects.count(), 1)
