"""Listening trainer darslarining darajalarga standart taqsimoti (Matn-TZ 888).

Talab (Isroil, 2026-12-17): Listening trainer mashqlari quyidagi tartibda barcha darajadagi
guruhlarga vazifa sifatida biriktirilsin, natijasi «O‘zlashtirish matritsasi»ning «Listening
trainer» bo‘limida ko‘rinsin; trainerdagi darslarning joylashuvi o‘zgarmaydi.

Short Stories:  A1 → Beginner, A2 → Elementary, B1 (1–7-bo‘lim) → Pre-Intermediate,
                B1 (8–15-bo‘lim) va B2 → Intermediate.
Conversations:  A1 1-bo‘lim → Beginner, A1 qolgan bo‘limlari → Elementary,
                A2 → Pre-Intermediate, B1 → Intermediate.

Darajaning darslari trainer ro‘yxatidagi `daraja` va `bolim` maydonlaridan olinadi
(`frontend/src/shortStories/index.json`, `frontend/src/listeningToplamlar/conversations/index.json`).
Vazifa Matn-TZ 901 dagi `ListeningVazifa` sifatida yaratiladi — qo‘lda biriktirilganlar va
natijalar saqlanib qoladi, takror ishga tushirish yangi nusxa yaratmaydi.
"""

import json
from functools import lru_cache

from .listening_short_stories import TOPLAMLAR

# (to‘plam, trainerdagi daraja, bo‘limlar (None — hammasi), kurs darajasining `kalit`i)
QOIDALAR = (
    ("short-stories", "A1", None, "beginner"),
    ("short-stories", "A2", None, "elementary"),
    ("short-stories", "B1", range(1, 8), "pre_intermediate"),
    ("short-stories", "B1", range(8, 16), "intermediate"),
    ("short-stories", "B2", None, "intermediate"),
    ("conversations", "A1", {1}, "beginner"),
    # TZ’da «A1 2-, 3-, 4-bo‘lim»; ro‘yxatda A1 ning bo‘limlari 1, 2, 3 va 5 — 1-dan boshqasi hammasi.
    ("conversations", "A1", "1-dan-boshqa", "elementary"),
    ("conversations", "A2", None, "pre_intermediate"),
    ("conversations", "B1", None, "intermediate"),
    # Matn-TZ 944 (Isroil, 2026-12-19): IELTS guruhlariga — Short Stories’ning barcha C1 darslari,
    # «Spelling names» va «Numbers» to‘plamlarining hamma darslari (ularda trainer darajasi yo‘q).
    ("short-stories", "C1", None, "ielts"),
    ("spelling-names", "*", None, "ielts"),
    ("numbers", "*", None, "ielts"),
    # Matn-TZ 945 (Isroil, 2026-12-19): CEFR guruhlariga — Short Stories’ning B2 va C1 darslari,
    # «Spelling names» va «Numbers» to‘plamlarining hamma darslari.
    ("short-stories", "B2", None, "cefr"),
    ("short-stories", "C1", None, "cefr"),
    ("spelling-names", "*", None, "cefr"),
    ("numbers", "*", None, "cefr"),
)

HAR_QANDAY_DARAJA = "*"  # QOIDALAR’da: trainer darajasidan qat’i nazar (null ham)

FAN_KALITI = "ingliz_tili"  # kurs darajalarining ota-tuguni (`kurslar_urugla`)


def _royxat(toplam):
    with open(TOPLAMLAR[toplam]["papka"] / "index.json", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=None)
def darslar_malumoti(toplam):
    """Matn-TZ 964: `{n: {"nom", "gaplar", "bolim", "daraja"}}` — matritsa sarlavhasi uchun (dars
    nomi va gaplar soni). Fayl yo‘q yoki buzuq bo‘lsa — bo‘sh lug‘at."""
    if toplam not in TOPLAMLAR:
        return {}
    try:
        royxat = _royxat(toplam)
    except (OSError, ValueError):
        return {}
    return {y["n"]: {"nom": y.get("nom"), "gaplar": y.get("qismlar_soni"), "bolim": y.get("bolim"),
                     "daraja": y.get("daraja")} for y in royxat if "n" in y}


def _mos(yozuv, daraja, bolimlar):
    if daraja != HAR_QANDAY_DARAJA and yozuv.get("daraja") != daraja:
        return False
    if bolimlar is None:
        return True
    if bolimlar == "1-dan-boshqa":
        return yozuv.get("bolim") != 1
    return yozuv.get("bolim") in bolimlar


def standart_taqsimot():
    """`{daraja_kaliti: [(toplam, n, nomi), ...]}` — trainer ro‘yxati tartibida."""
    royxatlar = {}
    natija = {}
    for toplam, daraja, bolimlar, kalit in QOIDALAR:
        if toplam not in royxatlar:
            royxatlar[toplam] = _royxat(toplam)
        natija.setdefault(kalit, []).extend(
            (toplam, y["n"], (y.get("nom") or f"#{y['n']}")[:200])
            for y in royxatlar[toplam]
            if _mos(y, daraja, bolimlar)
        )
    return natija


def taqsimla(kurs_tugun_model=None, vazifa_model=None, yaratgan=None, darajalar=None):
    """Har markazning Ingliz tili darajalariga standart vazifalarni biriktiradi (bor bo‘lsa
    tegmaydi). Migratsiyadan tarixiy modellar bilan ham chaqiriladi. `darajalar` — faqat shu
    kalitli darajalar (None — hammasi): keyingi migratsiyalar boshqa darajalarda admin o‘chirgan
    vazifalarni qayta yaratmasligi uchun. Qaytaradi: yaratilganlar soni."""
    if kurs_tugun_model is None or vazifa_model is None:
        from courses.models import KursTugun
        from .models import ListeningVazifa
        kurs_tugun_model = kurs_tugun_model or KursTugun
        vazifa_model = vazifa_model or ListeningVazifa
    taqsimot = standart_taqsimot()
    if darajalar is not None:
        taqsimot = {k: v for k, v in taqsimot.items() if k in darajalar}
    darajalar = kurs_tugun_model.objects.filter(kalit__in=taqsimot, parent__kalit=FAN_KALITI).order_by("id")
    yangilar = []
    for daraja in darajalar:
        bor = set(vazifa_model.objects.filter(daraja=daraja).values_list("toplam", "dars_n"))
        for toplam, n, nomi in taqsimot[daraja.kalit]:
            if (toplam, n) not in bor:
                bor.add((toplam, n))
                yangilar.append(vazifa_model(daraja=daraja, toplam=toplam, dars_n=n, nomi=nomi, yaratgan=yaratgan))
    vazifa_model.objects.bulk_create(yangilar, batch_size=500)
    return len(yangilar)
