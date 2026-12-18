"""Listening trainer darslarini Ingliz tili darajalariga standart tartibda biriktiradi (Matn-TZ 888).

Bor biriktirishlarga tegmaydi — takror ishga tushirish xavfsiz (masalan yangi markaz qo‘shilganda).
Tartib: `exercises/listening_taqsimot.py`.
"""

from django.core.management.base import BaseCommand

from exercises.listening_taqsimot import taqsimla


class Command(BaseCommand):
    help = "Listening trainer darslarini darajalarga standart tartibda vazifa qilib biriktiradi"

    def handle(self, *args, **options):
        soni = taqsimla()
        self.stdout.write(self.style.SUCCESS(f"Yangi biriktirilgan vazifalar: {soni}"))
