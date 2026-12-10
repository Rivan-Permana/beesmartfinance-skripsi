from django.db import migrations


def pindahkan_katering(apps, schema_editor):
    """Katering dulu tercatat di 412 Uang Masuk. Jurnal yang sudah ada tidak diubah."""
    MsCoa = apps.get_model("accounting", "MsCoa")
    MsPostingRule = apps.get_model("operations", "MsPostingRule")
    TagihanDetail = apps.get_model("operations", "TagihanDetail")

    # SQL karena model akun versi migrasi tidak memuat sub_golongan. Basis data yang belum
    # memuat COA dilewati; akun 419 yang sudah ada tidak diubah.
    schema_editor.connection.cursor().execute("""
        INSERT INTO ms_coa (kode_akun, sub_golongan_id, nama_akun, posisi_normal, is_active, saldo_awal, created_at)
        SELECT '419', sub_golongan_id, 'Pendapatan Katering', 'K', TRUE, 0, CURRENT_TIMESTAMP
        FROM ms_coa WHERE kode_akun = '417'
        ON CONFLICT (kode_akun) DO NOTHING
    """)

    # Tanpa rule, akun mengikuti urutan 419 lalu 417 di coa_resolve.
    MsPostingRule.objects.filter(event_code="TAGIHAN", komponen="KATERING", akun_kredit_id="412").delete()
    tujuan = (MsCoa.objects.filter(kode_akun__in=("419", "417"), is_active=True)
              .order_by("-kode_akun").values_list("kode_akun", flat=True).first())
    if tujuan:
        TagihanDetail.objects.filter(
            komponen="KATERING", akun_pendapatan_id="412", alokasi__isnull=True,
        ).update(akun_pendapatan_id=tujuan)


class Migration(migrations.Migration):
    dependencies = [
        ("operations", "0023_lsu"),
        ("accounting", "0003_opening_balance"),
    ]

    operations = [migrations.RunPython(pindahkan_katering, migrations.RunPython.noop)]
