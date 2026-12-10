# Checklist rilis Batch 14 → `main` — disiapkan 7 Desember 2026

Merge ke `main` = deploy produksi (dump → migrasi → backend → Worker). Dokumen ini hanya persiapan: belum ada PR, merge, atau deploy. Hasil dicatat sebagai lulus/gagal dan hitungan, tanpa nama dan nominal.

## Isi rilis

`origin/main` (`dbcfe48`, rilis Batch 13) `..codex/auto-deploy-fe-be`. Perubahan aplikasi ada di `cbcbb7c` dan commit "Create catering income account 419 in the migration"; sisanya dokumen dan nama contoh. Schema API tetap. Dua migrasi: `accounting.0004_plafon_anggaran` dan `operations.0024_akun_katering`.

| Perubahan | Yang terasa oleh pengguna |
|---|---|
| Katering ke 419, cadangan 417 | Migrasi membuat akun 419 Pendapatan Katering bila belum ada (subgolongan sama dengan 417). Tagihan katering baru tidak lagi masuk 412 Uang Masuk. Rincian lama yang belum dibayar ikut pindah; jurnal tidak diubah. |
| Laba rugi mengabaikan jurnal penutup | Laba rugi, Beranda, dan realisasi anggaran tetap sama setelah tutup buku. |
| Batas beban = plafon tahunan | **Akun yang hanya punya anggaran bulanan tidak lagi ditolak saat melewati batas.** Plafon dihitung Juli–Juni. |
| Grafik kas | Terisi dari akun kas sekolah. |

Ikut juga dua commit domain (`943f1d4`, `7edab7d`, keputusan pengguna 10/12): Worker dipasang di `beesmartfinance.tech` dan `www`, CORS/CSRF backend pindah ke domain itu, dan cek pasca-deploy poller memakai `https://beesmartfinance.tech/login`. Poller di VPS bukan bagian dari arsip deploy, jadi salinannya diperbarui manual sebelum merge; tanpa itu cek frontend gagal ke alamat workers.dev lama yang sudah mati dan Worker dibangun ulang setiap 5 menit.

Verifikasi lokal 8/12: backend 217 tes, frontend 169 tes dan build (7/12, tidak berubah sejak itu), dan `makemigrations --check` lulus. Gladi migrasi di salinan UAT: maju dan mundur berhasil, isi jurnal identik (tabel jurnal dan rinciannya), akun 419 terbentuk dan dipakai katering. UAT tidak punya rincian tagihan katering, jadi pemindahan rincian hanya dibuktikan oleh tes otomatis.

## 0. Sebelum rilis

1. Keuangan tahu bahwa rilis membuat akun 419 Pendapatan Katering, jadi tidak perlu membuatnya sendiri.
2. Keuangan mengetahui perubahan batas beban di atas. Akun yang harus tetap dibatasi perlu plafon tahunan.
3. Pilih waktu saat tidak ada yang mencatat transaksi.

## 1. Cek read-only dan backup bernama (web console hPanel, satu blok)

```sh
cd /opt/beesmartfinance
echo "== SHA ter-deploy"; cat /home/deploy/.local/state/beesmartfinance/backend_sha /home/deploy/.local/state/beesmartfinance/frontend_sha
echo "== Container"; docker compose --env-file .env.vps -f docker-compose.production.yml ps --format 'table {{.Service}}\t{{.Status}}'
echo "== Disk"; df -h / | tail -1
echo "== GitHub"; curl -sS -o /dev/null -w "github %{http_code}\n" https://github.com
echo "== Database"
docker compose --env-file .env.vps -f docker-compose.production.yml exec -T db \
  sh -c 'psql -U beesmartfinance -d db_lebah_madu -At -v ON_ERROR_STOP=1' <<'SQL'
SET default_transaction_read_only = on;
SELECT 'migrasi terakhir', app, max(name) FROM django_migrations WHERE app IN ('accounting', 'accounts', 'operations') GROUP BY app ORDER BY app;
SELECT 'jurnal total / POSTED / VOID / belum POSTED', count(*), count(*) FILTER (WHERE status = 'POSTED'), count(*) FILTER (WHERE status = 'VOID'), count(*) FILTER (WHERE status IN ('DRAFT', 'PENDING')) FROM tr_jurnal WHERE NOT is_deleted;
SELECT 'tagihan / siswa aktif / COA', (SELECT count(*) FROM operations_tagihan WHERE NOT is_deleted), (SELECT count(*) FROM operations_siswa WHERE NOT is_deleted AND status = 'aktif'), (SELECT count(*) FROM ms_coa);
SELECT 'akun katering', kode_akun, nama_akun, is_active FROM ms_coa WHERE kode_akun IN ('412', '417', '419') ORDER BY kode_akun;
SELECT 'rule katering', event_code, akun_kredit, aktif FROM operations_mspostingrule WHERE komponen = 'KATERING';
SELECT 'rincian katering per akun: belum dibayar / sudah', d.akun_pendapatan, count(*) FILTER (WHERE a.id IS NULL), count(*) FILTER (WHERE a.id IS NOT NULL) FROM operations_tagihandetail d LEFT JOIN LATERAL (SELECT x.id FROM operations_alokasipembayarantagihan x WHERE x.detail_id = d.id LIMIT 1) a ON true WHERE d.komponen = 'KATERING' GROUP BY d.akun_pendapatan ORDER BY 2;
SELECT 'anggaran: plafon / tanpa periode / bulanan', count(*) FILTER (WHERE bulan IS NULL), count(*) FILTER (WHERE bulan IS NULL AND periode_id IS NULL), count(*) FILTER (WHERE bulan IS NOT NULL) FROM tr_anggaran;
WITH plafon AS (
  SELECT a.kode_akun, a.nominal_anggaran AS pagu, COALESCE(p.tgl_mulai, make_date(a.tahun_anggaran, 1, 1)) AS mulai, COALESCE(p.tgl_selesai, make_date(a.tahun_anggaran, 12, 31)) AS selesai
  FROM tr_anggaran a LEFT JOIN ms_periode_akuntansi p ON p.id = a.periode_id
  WHERE a.bulan IS NULL AND a.nominal_anggaran > 0 AND a.kode_akun LIKE '5%'
), pakai AS (
  SELECT f.kode_akun, f.pagu, COALESCE(sum(d.debit - d.kredit) FILTER (WHERE j.status = 'POSTED'), 0) AS posted, COALESCE(sum(d.debit) FILTER (WHERE j.status IN ('DRAFT', 'PENDING')), 0) AS antre
  FROM plafon f LEFT JOIN (tr_jurnal_detail d JOIN tr_jurnal j ON j.id = d.jurnal_id AND NOT j.is_deleted AND j.tipe_sumber IS DISTINCT FROM 'CLOSING' LEFT JOIN tr_jurnal o ON o.id = j.reversal_of_id)
    ON d.kode_akun = f.kode_akun AND j.tanggal BETWEEN f.mulai AND f.selesai AND o.tipe_sumber IS DISTINCT FROM 'CLOSING'
  GROUP BY f.kode_akun, f.pagu, f.mulai
)
SELECT 'plafon beban: total / sudah terlampaui / terlampaui bila antrean dicatat', count(*), count(*) FILTER (WHERE posted > pagu), count(*) FILTER (WHERE antre > 0 AND posted + antre > pagu) FROM pakai;
SELECT 'jurnal penutup', count(*) FROM tr_jurnal WHERE tipe_sumber = 'CLOSING' AND NOT is_deleted;
SELECT 'aturan plafon baru terpasang', pg_get_functiondef('fn_check_post_rules'::regproc) LIKE '%v_plafon%';
SQL
echo "== Backup bernama"
f=backups/db-$(date -u +%Y%m%dT%H%M%SZ)-before-batch14.dump
docker compose --env-file .env.vps -f docker-compose.production.yml exec -T db \
  sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -Fc -U beesmartfinance -d db_lebah_madu' > "$f" \
  && chmod 600 "$f" && ls -l "$f" \
  && docker compose --env-file .env.vps -f docker-compose.production.yml exec -T db pg_restore --list < "$f" | grep -c "TABLE DATA"
```

| Baris | Yang diharapkan | Bila tidak |
|---|---|---|
| SHA | `dbcfe48…` keduanya | Produksi berubah sejak Batch 13. Hentikan. |
| Container, GitHub | Up/healthy; `github 200` | Pulihkan atau tunda. |
| Disk | ±9% pada 11/11 | Hampir penuh: tunda, deploy perlu ruang untuk dump dan image. |
| Migrasi | `accounting 0003`, `accounts 0003`, `operations 0023` | Jangan merge. |
| Jurnal, tagihan, siswa, COA | Catat sebagai pembanding bagian 3 (11/11: jurnal 18/11/3/4; 4/108/206) | Tidak menghalangi. |
| Akun katering | 412 dan 417 aktif; 419 belum ada, atau bernama Pendapatan Katering dan aktif | 417 tidak ada: jangan merge, 419 tidak akan dibuat. **419 ada dengan nama lain: jangan merge**, katering akan masuk akun yang salah. |
| Rule katering | `TAGIHAN` → 412, atau tidak ada | **Rule ke akun lain (mis. 417): jangan merge.** Migrasi tidak menghapusnya, sehingga 419 tidak terpakai; migrasi perlu disesuaikan. |
| Rincian katering per akun | Catat. Boleh kosong. | "Sudah" di 412 > 0: tidak menghalangi; Keuangan meninjau koreksi lewat jurnal. |
| Anggaran | Catat. "Tanpa periode" = 0 | > 0: baris itu memakai tahun kalender, bukan Juli–Juni. Keuangan memeriksa. |
| Plafon beban | Kolom kedua dan ketiga 0 | > 0: pencatatan beban di akun itu akan ditolak. Beri tahu Keuangan sebelum merge. |
| Jurnal penutup | Catat | > 0: angka laba rugi periode itu akan berubah menjadi benar. Beri tahu Keuangan dan Kepsek. |
| Aturan plafon baru | `f` | `t`: migrasi sudah terpasang. Hentikan. |
| Backup | Ukuran wajar (11/11: 289 KB), `TABLE DATA` = 53 | 0 atau gagal: jangan merge. |

### Hasil — 10/12 (web console)

| Baris | Hasil | Status |
|---|---|---|
| SHA | `dbcfe48` keduanya | Sesuai |
| Container, disk, GitHub | backend, caddy, db Up 2 minggu (db healthy); disk 9%; `github 200` | Sesuai |
| Migrasi | `accounting 0003`, `accounts 0003`, `operations 0023` | Sesuai |
| Jurnal | 18 / 11 / 3 / 4 | Sama dengan 11/11 |
| Tagihan / siswa / COA | 4 / 108 / 206 | Sama dengan 11/11 |
| Akun katering | 412 dan 417 aktif, 419 belum ada | Sesuai; 419 dibuat migrasi |
| Rule katering | `TAGIHAN` → 412 | Sesuai; dihapus migrasi |
| Rincian katering | 412: belum dibayar 1, sudah 0 | Akan pindah ke 419; tidak ada yang perlu dikoreksi lewat jurnal |
| Anggaran | plafon 0, tanpa periode 0, bulanan 2 | **Setelah rilis tidak ada anggaran yang menolak beban.** Keuangan perlu tahu |
| Plafon beban | 0 / 0 / 0 | Sesuai |
| Jurnal penutup | 0 | Laba rugi tidak berubah |
| Aturan plafon baru | `f` | Sesuai |
| Backup | `backups/db-20261210T035607Z-before-batch14.dump`, 289.016 byte, 53 `TABLE DATA` | Sesuai. Ukurannya sama persis dengan backup 11/11, sejalan dengan hitungan yang juga tidak berubah |

Tidak ada yang menghalangi merge.

## 2. Rilis (hanya setelah keputusan rilis pengguna)

1. PR `codex/auto-deploy-fe-be` → `main`, lalu merge.
2. Tunggu poller. Skrip deploy membuat dump sendiri sebelum migrasi.
3. Cek dari luar: `/login` 200; API tanpa token 401.

## 3. Cek pasca-rilis

Ulangi blok bagian 1 **tanpa** bagian backup.

| Baris | Yang diharapkan |
|---|---|
| SHA | SHA merge yang baru, keduanya |
| Migrasi | `accounting 0004`, `accounts 0003`, `operations 0024` |
| Jurnal, tagihan, siswa | Sama dengan bagian 1 |
| COA | Bertambah 1 (tetap bila 419 sudah ada sebelum rilis) |
| Akun katering | 412, 417, dan 419 Pendapatan Katering, semua aktif |
| Rule katering | Tidak ada baris |
| Rincian katering | Yang belum dibayar pindah dari 412 ke 419; yang sudah dibayar tetap |
| Aturan plafon baru | `t` |

Smoke test (pengguna login; Claude hanya membaca):

1. Keuangan: Beranda menampilkan grafik kas; laba rugi terbuka dan angkanya sama seperti sebelum rilis (kecuali periode yang punya jurnal penutup).
2. Keuangan: laporan anggaran menampilkan plafon tanpa ditambah anggaran bulanan.
3. TU: rincian katering pada tagihan berikutnya yang memang diperlukan memakai 419. Jangan membuat tagihan percobaan di produksi.

### Hasil pasca-rilis — 10/12 (web console)

- PR #32 di-merge; SHA backend dan frontend `93b6cfc` keduanya. Poller VPS (`~/.local/bin/beesmartfinance-poll`) diperbarui ke cek `https://beesmartfinance.tech/login` sebelum merge; isinya identik dengan `scripts/poll_deploy_vps.sh` di branch, salinan lama `.bak-20261210`.
- Log: `accounting.0004` dan `operations.0024` OK. Satu `502` dari cek `/api/schema/` saat backend baru naik; cek diulang otomatis dan lulus (SHA backend tersimpan, frontend lanjut).
- Backend dibuat ulang, db healthy. Dari luar: `/login` 200 (apex dan `www`), API tanpa token 401, schema backend 200.
- Migrasi `accounting 0004`, `accounts 0003`, `operations 0024`. Jurnal 18 / 11 / 3 / 4, tagihan 4, siswa 108 (sama). COA 207 (+419 Pendapatan Katering, aktif). Rule katering tidak ada. Rincian katering yang belum dibayar pindah ke 419. Aturan plafon baru terpasang.
- Smoke test 10/12, peran Keuangan di `beesmartfinance.tech` (pengguna login; Claude hanya membaca): Beranda memuat grafik arus kas per bulan dan totalnya sama dengan kartu kas; neraca saldo seimbang; laba rugi menampilkan 419 Pendapatan Katering dan labanya sama dengan Beranda; posisi keuangan: selisihnya sama dengan laba berjalan (laba tidak ditambahkan otomatis ke ekuitas, perilaku lama); realisasi anggaran memakai jumlah anggaran bulanan karena belum ada plafon. Tidak ada error di console. Peran lain tidak diuji: perubahan rilis ini hanya di laporan Keuangan/Kepsek dan akun pendapatan.
- Catatan, bukan akibat rilis: saldo kas dan bank masih negatif karena saldo awal kas baru dicatat saat cut-over 31/12.
- **Batch 14 ditutup.**

## Rollback

- **Kode:** di `main`, revert commit 419 (lihat Isi rilis) lalu `cbcbb7c`, bukan merge commit, supaya pembersihan nama di `5aed504` tidak ikut batal.
- **Database tetap di versi baru.** Kode lama bisa berjalan di atasnya (nama kolom view sama). Skrip deploy tidak menghapus berkas lama di VPS, jadi migrasi yang dimundurkan akan terpasang lagi pada deploy berikutnya kecuali berkasnya juga dihapus dari `/opt/beesmartfinance`.
- Akun 419 tetap ada setelah rollback; tidak mengganggu.
- Setelah revert, katering baru kembali masuk 412. Keuangan menunda tagihan katering sampai diperbaiki.
- **Memulihkan backup** hanya bila data rusak: semua transaksi setelah backup hilang. Perlu keputusan terpisah.
