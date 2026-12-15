"""Short Stories matnlarini repozitoriyga kiritadi (2026-12-14).

    python manage.py listening_short_stories_import --manba "D:\\...\\Dailydictation\\natija"

Manba: `index.json` + `darslar/NNNN.json` (Dailydictation\\natija formati).
Avval HAMMASI tekshiriladi (format, `bosh < oxir`, qismlar tartibi, bo'sh
matn yo'q, index bilan moslik, 1..289 to'liqligi) — biror xato bo'lsa hech
narsa yozilmaydi. Keyin frontend o'qiydigan papkaga yoziladi:

    frontend/src/shortStories/index.json         # ro'yxat
    frontend/src/shortStories/darslar/NNNN.json  # har dars matni va vaqtlari

Boshqa to'plamlar (2026-12-16): `--toplam conversations|spelling-names|numbers`
— standart papka `frontend/src/listeningToplamlar/<to'plam>/`:

    python manage.py listening_short_stories_import --toplam numbers --manba "D:\\...\\Dailydictation\\numbers\\natija"

Idempotent: bir xil manbadan qayta yurgizilsa fayllar bayt-ma-bayt bir xil
qoladi (o'zgarmagan fayl qayta yozilmaydi), manbada yo'q eski dars fayllari
o'chiriladi. Natijani git'da ko'rib, commit qilish kerak.
"""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from exercises.listening_short_stories import (
    STANDART_TOPLAM,
    TOPLAMLAR,
    MalumotXatosi,
    json_matn,
    malumotni_tayyorla,
)


def _yoz(yol, matn):
    """O'zgargan bo'lsagina yozadi; yozilgan bo'lsa True."""
    if yol.exists() and yol.read_text(encoding="utf-8") == matn:
        return False
    yol.write_bytes(matn.encode("utf-8"))
    return True


class Command(BaseCommand):
    help = (
        "Short Stories diktant matnlarini (index.json + darslar/NNNN.json) tekshirib, "
        "frontend/src/shortStories/ ga yozadi. Xato bo'lsa hech narsa yozilmaydi."
    )

    def add_arguments(self, parser):
        parser.add_argument("--manba", required=True, help="Dailydictation\\natija papkasi (index.json va darslar/ bor joy)")
        parser.add_argument(
            "--toplam", default=STANDART_TOPLAM, choices=sorted(TOPLAMLAR),
            help="To'plam (standart: short-stories)",
        )
        parser.add_argument(
            "--chiqish",
            help="Yoziladigan papka (standart: to'plamniki — frontend/src/shortStories yoki "
                 "frontend/src/listeningToplamlar/<to'plam>)",
        )
        parser.add_argument(
            "--qisman", action="store_true",
            help="To'plamdagidan (Short Stories'da 289) kam darsga ruxsat (sinov/namuna uchun; prod ma'lumoti uchun ishlatmang)",
        )

    def handle(self, *args, **opts):
        manba = Path(opts["manba"])
        toplam = opts["toplam"]
        chiqish = Path(opts["chiqish"] or TOPLAMLAR[toplam]["papka"])
        if not manba.is_dir():
            raise CommandError(f"Manba papka topilmadi: {manba}")
        try:
            index, darslar, ogohlar = malumotni_tayyorla(manba, qisman=opts["qisman"], toplam=toplam)
        except MalumotXatosi as e:
            raise CommandError(f"Ma'lumot xatosi: {e}")

        for ogoh in ogohlar:
            self.stdout.write(self.style.WARNING(f"Ogohlantirish: {ogoh}"))

        darslar_papka = chiqish / "darslar"
        darslar_papka.mkdir(parents=True, exist_ok=True)
        yozildi = 0
        kerakli = set()
        for n, dars in darslar.items():
            nom = f"{n:04d}.json"
            kerakli.add(nom)
            yozildi += _yoz(darslar_papka / nom, json_matn(dars))
        ochirildi = 0
        for eski in sorted(darslar_papka.glob("*.json")):
            if eski.name not in kerakli:
                eski.unlink()
                ochirildi += 1
        yozildi += _yoz(chiqish / "index.json", json_matn(index))

        self.stdout.write(self.style.SUCCESS(
            f"Tayyor: {len(index)} ta dars, {sum(d['qismlar_soni'] for d in index)} ta qism. "
            f"Yozilgan fayl: {yozildi}, o'zgarmagan: {len(darslar) + 1 - yozildi}, "
            f"o'chirilgan eski fayl: {ochirildi}, ogohlantirish: {len(ogohlar)}. Papka: {chiqish}"
        ))
