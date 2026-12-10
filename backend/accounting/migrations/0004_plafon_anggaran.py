import re
from pathlib import Path

from django.db import migrations

_DIR = Path(__file__).resolve().parents[3] / "database" / "schemas"
_LAMA = (_DIR / "02_governance.sql").read_text(encoding="utf-8")
# Mundur = definisi lama, diambil dari berkas aslinya agar tidak disalin dua kali.
_REVERSE = "\n".join(
    re.search(pola, _LAMA, re.S).group(0)
    for pola in (
        r"CREATE OR REPLACE FUNCTION fn_check_post_rules\(\).*?LANGUAGE plpgsql;",
        r"DROP VIEW IF EXISTS v_realisasi_anggaran;.*?GROUP BY a\.kode_akun, c\.nama_akun, a\.tahun_anggaran;",
    )
)


class Migration(migrations.Migration):
    dependencies = [("accounting", "0003_opening_balance")]

    operations = [
        migrations.RunSQL((_DIR / "05_plafon_anggaran.sql").read_text(encoding="utf-8"), _REVERSE),
    ]
