"""Matn-TZ 944: Writing/Speaking tekshiruvi «IELTS testlari»dagi qaysi test qismidan kelgani."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("assessment", "0004_aitrenajyoryozuvi"),
        ("exercises", "0019_listening_standart_taqsimot"),
    ]

    operations = [
        migrations.AddField(
            model_name="writingtekshiruv",
            name="imtihon_qismi",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+",
                to="exercises.testqismi",
            ),
        ),
        migrations.AddField(
            model_name="speakingtekshiruv",
            name="imtihon_qismi",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+",
                to="exercises.testqismi",
            ),
        ),
    ]
