# Work log

| Tanggal | Yang dikerjakan | Skill/alat | Dasar | Hasil | Status |
|---|---|---|---|---|---|
| 2026-12-07 | Kerangka modul penggunaan aplikasi (per alur transaksi, satu bab teori, warna Lebah Madu, Word + PDF) | `grill-me`, `brainstorming` | Keputusan pengguna 7/12 | 12 bab, 3 lampiran | Disetujui |
| 2026-12-07 | Menjalankan skenario November-Desember 2026 pada database lokal terpisah berisi data rekaan, mengambil tangkapan layar | Playwright | Keputusan pengguna 7/12 | Database `bee_modul_demo3` (dua percobaan awal: `bee_modul_demo_20261207`, `bee_modul_demo2`) | Selesai |
| 2026-12-07 | Menulis dan menyusun modul | `antislop`, `antislop-copywriting`, `docx` | Perilaku aplikasi dan kode | `docs/modul/` | Menunggu nama penyusun |
| 2026-12-07 | Perbaikan: akun pendapatan katering (419/417), laba rugi mengabaikan jurnal penutup, batas beban hanya plafon tahunan, grafik arus kas | Plan mode, tes regresi | Temuan saat menyusun modul; keputusan pengguna 7/12 | Migrasi `accounting.0004`, `operations.0024`; backend 214 tes, frontend 169 tes lulus; migrasi 0004 diuji maju-mundur | Di branch kerja, belum dirilis |
| 2026-12-07 | Checklist rilis Batch 14; gladi migrasi di salinan UAT (salinan sudah dihapus) | `psql`, `manage.py migrate` | Permintaan pengguna 7/12; pola Batch 13 | `docs/reviews/2026-12-07-release-checklist-batch-14.md`; maju-mundur berhasil, jurnal identik | Menunggu cek produksi dan keputusan rilis |
| 2026-12-08 | Akun 419 Pendapatan Katering dibuat oleh migrasi `operations.0024` | Tes regresi, gladi di salinan UAT | Permintaan pengguna 8/12 | Backend 217 tes lulus; 419 terbentuk, jurnal identik | Di branch kerja, belum dirilis |
| 2026-12-10 | Cek read-only produksi dan backup bernama sebelum Batch 14 | Web console hPanel (dijalankan pengguna) | Checklist Batch 14 bagian 1 | Semua sesuai; backup 53 `TABLE DATA` | Menunggu keputusan rilis |
| 2026-12-10 | Rilis Batch 14 (PR #32, `93b6cfc`) termasuk domain beesmartfinance.tech; poller VPS diperbarui | `gh`, web console hPanel | Keputusan rilis pengguna 10/12 | Cek pasca-rilis sesuai; COA 207; smoke test Keuangan lulus | Selesai |

ASSUMPTION (perlu konfirmasi): nama di sampul "Sekolah Lebah Madu"; logo lebah dari aplikasi dianggap logo resmi sekolah.
