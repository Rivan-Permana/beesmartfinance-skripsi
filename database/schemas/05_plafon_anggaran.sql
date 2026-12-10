-- Yang menolak pencatatan beban hanya plafon tahunan (baris anggaran tanpa bulan).
-- Anggaran bulanan adalah rincian plafon, jadi tidak dijumlahkan lagi dengannya.
-- Plafon berlaku selama tahun pelajarannya; baris lama tanpa periode memakai tahun kalender.
-- Jurnal penutup (dan pembaliknya) bukan pengeluaran, jadi tidak mengurangi realisasi.

CREATE OR REPLACE FUNCTION fn_check_post_rules() RETURNS TRIGGER AS $$
DECLARE
    rec         RECORD;
    v_plafon    RECORD;
    v_realisasi NUMERIC(18,2);
    v_periode   RECORD;
BEGIN
    IF NEW.status = 'POSTED' AND OLD.status IS DISTINCT FROM 'POSTED' THEN
        -- a) tolak posting ke periode yang sudah CLOSED
        SELECT * INTO v_periode FROM ms_periode_akuntansi
        WHERE NEW.tanggal BETWEEN tgl_mulai AND tgl_selesai
        ORDER BY tgl_mulai DESC LIMIT 1;
        IF FOUND AND v_periode.status = 'CLOSED' THEN
            RAISE EXCEPTION 'Periode % sudah CLOSED, posting ditolak (tanggal=%).',
                v_periode.kode, NEW.tanggal;
        END IF;

        -- b) hard-block bila beban melampaui plafon tahunan
        FOR rec IN
            SELECT d.kode_akun, SUM(d.debit) AS debit_baru
            FROM tr_jurnal_detail d
            WHERE d.jurnal_id = NEW.id AND substring(d.kode_akun FROM 1 FOR 1) = '5'
            GROUP BY d.kode_akun
        LOOP
            -- FOR UPDATE: posting bersamaan atas akun yang sama menunggu giliran
            FOR v_plafon IN
                SELECT a.nominal_anggaran,
                       COALESCE(p.tgl_mulai, make_date(a.tahun_anggaran, 1, 1))    AS mulai,
                       COALESCE(p.tgl_selesai, make_date(a.tahun_anggaran, 12, 31)) AS selesai
                FROM tr_anggaran a
                LEFT JOIN ms_periode_akuntansi p ON p.id = a.periode_id
                WHERE a.kode_akun = rec.kode_akun AND a.bulan IS NULL AND a.nominal_anggaran > 0
                FOR UPDATE OF a
            LOOP
                CONTINUE WHEN NEW.tanggal NOT BETWEEN v_plafon.mulai AND v_plafon.selesai;

                SELECT COALESCE(SUM(d.debit - d.kredit), 0) INTO v_realisasi
                FROM tr_jurnal_detail d
                JOIN tr_jurnal j ON j.id = d.jurnal_id
                LEFT JOIN tr_jurnal asal ON asal.id = j.reversal_of_id
                WHERE d.kode_akun = rec.kode_akun
                  AND j.status = 'POSTED' AND NOT j.is_deleted
                  AND j.tipe_sumber IS DISTINCT FROM 'CLOSING'
                  AND asal.tipe_sumber IS DISTINCT FROM 'CLOSING'
                  AND j.tanggal BETWEEN v_plafon.mulai AND v_plafon.selesai;

                IF (v_realisasi + rec.debit_baru) > v_plafon.nominal_anggaran THEN
                    RAISE EXCEPTION
                        'Pagu anggaran terlampaui akun % (% s.d. %): pagu=%, realisasi=%, tambahan=%',
                        rec.kode_akun, v_plafon.mulai, v_plafon.selesai,
                        v_plafon.nominal_anggaran, v_realisasi, rec.debit_baru;
                END IF;
            END LOOP;
        END LOOP;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Pagu = plafon bila ada; bila akun belum punya plafon, jumlah anggaran bulanannya.
DROP VIEW IF EXISTS v_realisasi_anggaran;
CREATE VIEW v_realisasi_anggaran AS
WITH efektif AS (
    SELECT a.kode_akun, a.tahun_anggaran, a.nominal_anggaran AS pagu, a.bulan IS NULL AS plafon,
           COALESCE(p.tgl_mulai, make_date(a.tahun_anggaran, 1, 1))    AS mulai,
           COALESCE(p.tgl_selesai, make_date(a.tahun_anggaran, 12, 31)) AS selesai
    FROM tr_anggaran a
    LEFT JOIN ms_periode_akuntansi p ON p.id = a.periode_id AND a.bulan IS NULL
    -- anggaran bulanan yang sudah tercakup plafon tahun pelajarannya tidak dihitung lagi
    WHERE a.bulan IS NULL OR NOT EXISTS (
        SELECT 1 FROM tr_anggaran x
        WHERE x.kode_akun = a.kode_akun AND x.bulan IS NULL AND x.periode_id = a.periode_id
    )
), pagu AS (
    SELECT kode_akun, tahun_anggaran,
           COALESCE(SUM(pagu) FILTER (WHERE plafon), SUM(pagu))          AS pagu,
           COALESCE(MIN(mulai) FILTER (WHERE plafon), MIN(mulai))        AS mulai,
           COALESCE(MAX(selesai) FILTER (WHERE plafon), MAX(selesai))    AS selesai
    FROM efektif GROUP BY kode_akun, tahun_anggaran
), hasil AS (
    SELECT g.kode_akun, g.tahun_anggaran, g.pagu,
           COALESCE((
               SELECT SUM(d.debit - d.kredit)
               FROM tr_jurnal_detail d
               JOIN tr_jurnal j ON j.id = d.jurnal_id
               LEFT JOIN tr_jurnal asal ON asal.id = j.reversal_of_id
               WHERE d.kode_akun = g.kode_akun AND j.status = 'POSTED' AND NOT j.is_deleted
                 AND j.tipe_sumber IS DISTINCT FROM 'CLOSING'
                 AND asal.tipe_sumber IS DISTINCT FROM 'CLOSING'
                 AND j.tanggal BETWEEN g.mulai AND g.selesai
           ), 0) AS realisasi
    FROM pagu g
)
SELECT h.kode_akun, c.nama_akun, h.tahun_anggaran, h.pagu, h.realisasi, h.pagu - h.realisasi AS sisa_pagu
FROM hasil h JOIN ms_coa c ON c.kode_akun = h.kode_akun;
