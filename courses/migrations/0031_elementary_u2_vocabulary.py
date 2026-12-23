"""Elementary Unit 2 Vocabulary (va u orqali Games) so'zlari va
tarjimalarini yangi ro'yxatga almashtiradi (2026-12-23, Matn-TZ 978).

Mantiq `courses/elementary_u2_vocab.py` da; IDEMPOTENT, `reverse` —
bo'sh amal.
"""

from django.db import migrations

from courses.elementary_u2_vocab import almashtir


def qolla(apps, schema_editor):
    hisobot = almashtir(apps.get_model("courses", "KursTugun"), apps.get_model("courses", "KursSoz"))
    for tugun_id, yangilandi, qoshildi, ochirildi in hisobot:
        print(
            f"  Elementary Unit 2 Vocabulary #{tugun_id}: "
            f"yangilandi {yangilandi}, qo'shildi {qoshildi}, o'chirildi {ochirildi}"
        )


class Migration(migrations.Migration):

    dependencies = [("courses", "0030_elementary_u1_sozlar")]

    operations = [migrations.RunPython(qolla, migrations.RunPython.noop)]
