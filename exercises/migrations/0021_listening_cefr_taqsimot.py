"""Matn-TZ 945: CEFR darajasiga Listening trainer vazifalari — Short Stories B2 va C1, «Spelling names»
va «Numbers» (`exercises.listening_taqsimot`, 0019/0020 bilan bir xil mexanizm; bor vazifalarga tegmaydi).
Faqat CEFR darajasi: boshqa darajalarda admin o‘chirgan vazifalar qayta yaratilmaydi."""

from django.db import migrations


def oldinga(apps, schema_editor):
    from exercises.listening_taqsimot import taqsimla

    try:
        taqsimla(apps.get_model("courses", "KursTugun"), apps.get_model("exercises", "ListeningVazifa"),
                 darajalar={"cefr"})
    except FileNotFoundError:
        # Dars ro‘yxatlari yo‘q muhit — keyin `manage.py listening_vazifalar_taqsimla` bilan.
        pass


class Migration(migrations.Migration):

    dependencies = [
        ("exercises", "0020_listening_ielts_taqsimot"),
    ]

    operations = [
        migrations.RunPython(oldinga, migrations.RunPython.noop),
    ]
