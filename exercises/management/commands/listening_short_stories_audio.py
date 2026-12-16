"""Short Stories audiolarini saqlash joyiga (default_storage) yuklaydi (2026-12-14).

    python manage.py listening_short_stories_audio --papka "D:\\...\\Dailydictation\\natija\\audio"

Papkadagi `0001.mp3` ... `0289.mp3` fayllari `listening/short-stories/NNNN.mp3`
kaliti bilan saqlanadi. Saqlash joyida bori qayta yuklanmaydi (`--qayta` —
majburan almashtirish). Oxirida: nechta yuklandi / o'tkazildi / xato.

Boshqa to'plamlar (2026-12-16): `--toplam conversations|spelling-names|numbers`
— kalit `listening/<to'plam>/NNNN.mp3`.

PROD (R2) uchun — buyruqni yurgizuvchi o'zi, shu shell'ning muhit
o'zgaruvchilarida (yoki loyiha ildizidagi git'ga tushmaydigan `.env`da) beradi:

    R2_BUCKET_NAME         bucket nomi (shu bo'lmasa — LOKAL DISKKA yoziladi!)
    R2_ACCESS_KEY_ID       R2 API token kaliti
    R2_SECRET_ACCESS_KEY   R2 API token maxfiy kaliti
    R2_ENDPOINT_URL        https://<ACCOUNT_ID>.r2.cloudflarestorage.com

Kalitlarni buyruq qatoriga, skriptga yoki repozitoriyga yozmang. Buyruq
boshida qaysi saqlash joyi faolligini chiqaradi — yuklashdan oldin
«R2 (S3Storage)» ekanini tekshiring.
"""

import re
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError

from exercises.listening_short_stories import STANDART_TOPLAM, TOPLAMLAR, audio_kaliti

FAYL_NOMI = re.compile(r"^(\d{4})\.mp3$")


def _saqlash_joyi():
    backend = settings.STORAGES["default"]["BACKEND"]
    if backend.endswith("S3Storage"):
        return f"R2 (S3Storage, bucket: {settings.R2_BUCKET_NAME})"
    return f"lokal disk ({backend}, {getattr(default_storage, 'location', '?')})"


class Command(BaseCommand):
    help = (
        "Listening trainer audiolarini (NNNN.mp3) default_storage'ga listening/<to'plam>/NNNN.mp3 "
        "kaliti bilan yuklaydi (--toplam, standart short-stories); borini o'tkazib yuboradi (--qayta bilan majburan). "
        "Prod (R2) uchun muhitda R2_BUCKET_NAME, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, "
        "R2_ENDPOINT_URL bo'lishi kerak — R2_BUCKET_NAME bo'lmasa fayllar LOKAL DISKKA (media/) yoziladi. "
        "Kalitlarni buyruq qatoriga yoki repozitoriyga yozmang."
    )

    def add_arguments(self, parser):
        parser.add_argument("--papka", required=True, help="NNNN.mp3 fayllari turgan papka (Dailydictation\\natija\\audio)")
        parser.add_argument("--qayta", action="store_true", help="Saqlash joyida bor fayllarni ham qayta yuklash")
        parser.add_argument(
            "--toplam", default=STANDART_TOPLAM, choices=sorted(TOPLAMLAR),
            help="To'plam (standart: short-stories); kalit listening/<to'plam>/NNNN.mp3",
        )

    def handle(self, *args, **opts):
        papka = Path(opts["papka"])
        if not papka.is_dir():
            raise CommandError(f"Papka topilmadi: {papka}")
        toplam = opts["toplam"]
        soni = TOPLAMLAR[toplam]["soni"]
        self.stdout.write(f"Saqlash joyi: {_saqlash_joyi()}")

        fayllar = []
        for yol in sorted(papka.iterdir()):
            mos = FAYL_NOMI.match(yol.name)
            n = int(mos.group(1)) if mos else 0
            if not yol.is_file() or not 1 <= n <= soni:
                self.stdout.write(self.style.WARNING(f"E'tiborsiz qoldirildi: {yol.name}"))
                continue
            fayllar.append((n, yol))

        yuklandi = otkazildi = xato = 0
        for n, yol in fayllar:
            kalit = audio_kaliti(n, toplam)
            try:
                if default_storage.exists(kalit):
                    if not opts["qayta"]:
                        otkazildi += 1
                        continue
                    # `file_overwrite=False` (R2) va FileSystemStorage bor
                    # nomga yangi nom (`_abc123` qo'shimchasi) yasaydi —
                    # shuning uchun avval o'chiriladi.
                    default_storage.delete(kalit)
                if yol.stat().st_size == 0:
                    raise ValueError("fayl bo'sh")
                with yol.open("rb") as f:
                    saqlangan = default_storage.save(kalit, File(f, name=yol.name))
                if saqlangan != kalit:
                    default_storage.delete(saqlangan)
                    raise ValueError(f"kutilmagan kalit bilan saqlandi: {saqlangan}")
                yuklandi += 1
                self.stdout.write(f"  yuklandi: {yol.name} -> {kalit}")
            except Exception as e:  # bitta fayl xatosi qolganlarini to'xtatmasin
                xato += 1
                self.stdout.write(self.style.ERROR(f"  XATO {yol.name}: {e}"))

        yakun = f"Yuklandi: {yuklandi}, o'tkazildi (bor edi): {otkazildi}, xato: {xato}."
        if xato:
            raise CommandError(yakun)
        self.stdout.write(self.style.SUCCESS(yakun))
