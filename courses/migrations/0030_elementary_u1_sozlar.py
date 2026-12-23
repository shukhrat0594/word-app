"""Elementary Unit 1 Vocabulary so'zlari tarjimalarini almashtiradi
(Matn-TZ 976, 2026-12-23). Mantiq `courses/elementary_u1_sozlar.py` da;
IDEMPOTENT, `reverse` — bo'sh amal.
"""

from django.db import migrations

from courses.elementary_u1_sozlar import almashtir


def qolla(apps, schema_editor):
    for tugun_id, yangilandi, qoshildi, ochirildi in almashtir(
        apps.get_model("courses", "KursTugun"), apps.get_model("courses", "KursSoz")
    ):
        print(
            f"  Elementary Unit 1 Vocabulary #{tugun_id}: yangilandi {yangilandi}, "
            f"qo'shildi {qoshildi}, o'chirildi {ochirildi}"
        )


class Migration(migrations.Migration):

    dependencies = [("courses", "0029_kurssoz_sinonimlar")]

    operations = [migrations.RunPython(qolla, migrations.RunPython.noop)]
