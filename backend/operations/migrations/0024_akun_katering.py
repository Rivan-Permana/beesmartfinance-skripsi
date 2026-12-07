from django.db import migrations


def pindahkan_katering(apps, schema_editor):
    """Katering dulu tercatat di 412 Uang Masuk. Jurnal yang sudah ada tidak diubah."""
    MsCoa = apps.get_model("accounting", "MsCoa")
    MsPostingRule = apps.get_model("operations", "MsPostingRule")
    TagihanDetail = apps.get_model("operations", "TagihanDetail")

    # Tanpa rule, akun mengikuti urutan 419 lalu 417 di coa_resolve, termasuk bila 419 baru dibuat nanti.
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
