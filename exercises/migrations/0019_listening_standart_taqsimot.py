"""Matn-TZ 888: Listening trainer darslarini Ingliz tili darajalariga standart tartibda biriktirish
(`exercises.listening_taqsimot`). Qo‘lda biriktirilganlar va natijalar o‘zgarmaydi."""

from django.db import migrations


def oldinga(apps, schema_editor):
    from exercises.listening_taqsimot import taqsimla

    try:
        taqsimla(apps.get_model("courses", "KursTugun"), apps.get_model("exercises", "ListeningVazifa"))
    except FileNotFoundError:
        # Dars ro‘yxatlari yo‘q muhit — keyin `manage.py listening_vazifalar_taqsimla` bilan.
        pass


class Migration(migrations.Migration):

    dependencies = [
        ("exercises", "0018_listening_vazifa_natija"),
    ]

    operations = [
        migrations.RunPython(oldinga, migrations.RunPython.noop),
    ]
