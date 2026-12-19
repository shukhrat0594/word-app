"""Matn-TZ 944: IELTS darajasiga Listening trainer vazifalari — Short Stories C1, «Spelling names»
va «Numbers» (`exercises.listening_taqsimot`, 0019 bilan bir xil mexanizm; bor vazifalarga tegmaydi).
Faqat IELTS darajasi: boshqa darajalarda 0019 dan keyin admin o‘chirgan vazifalar qayta yaratilmaydi."""

from django.db import migrations


def oldinga(apps, schema_editor):
    from exercises.listening_taqsimot import taqsimla

    try:
        taqsimla(apps.get_model("courses", "KursTugun"), apps.get_model("exercises", "ListeningVazifa"),
                 darajalar={"ielts"})
    except FileNotFoundError:
        # Dars ro‘yxatlari yo‘q muhit — keyin `manage.py listening_vazifalar_taqsimla` bilan.
        pass


class Migration(migrations.Migration):

    dependencies = [
        ("exercises", "0019_listening_standart_taqsimot"),
    ]

    operations = [
        migrations.RunPython(oldinga, migrations.RunPython.noop),
    ]
