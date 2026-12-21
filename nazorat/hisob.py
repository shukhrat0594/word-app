"""Nazorat panelining yagona hisob servisi (TZ BR-11.1).

Panel, eksport (PR-6), ota-ona (PR-7) va Head Teacher (PR-8) raqamlari shu yerdan olinadi.

Asosiy qoidalar:

- **Bilim ko‘rsatkichi — birinchi bo‘sh bo‘lmagan urinish** (BR-2, Q-1). Eng yaxshi va oxirgi
  urinish faqat ma’lumot uchun qaytadi, rang va KPI’ga kirmaydi.
- **Bo‘sh urinish** (BR-3) — PR-0 dagi qoida bilan bir xil (`gamification.signals.bosh_urinishmi`):
  ball 0 va hamma javob bo‘sh. Ball > 0 bo‘lsa javob bor deb olinadi.
- **Davr** (BR-12): kataklar `gacha` kunining oxirigacha kumulyativ; KPI va holat — `[dan, gacha]`
  ichida. `gacha` o‘tgan sana bo‘lsa, undan keyingi natijalar hech qayerga kirmaydi.
- **Unit qulfi** (BR-9.8, TQ-17) — `courses.views._talaba_tugun_qulflanganmi` ning xotiradagi
  nusxasi (`unit_qulflari`). Moslikni `nazorat.tests.test_qulf_pariteti` kafolatlaydi.

SQL so‘rovlar soni o‘quvchilar va ustunlar soniga bog‘liq emas (NFT-1): urinishlar bitta so‘rov
bilan olinadi, qolgani xotirada hisoblanadi.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from django.db.models import Case, Count, F, JSONField, Max, Q, Sum, When
from django.utils import timezone

from academics.head_teacher import STANDART_DAVR_KUN
from academics.head_teacher import _davr as _ht_davr
from academics.models import GuruhAzoligi
from accounts.models import User
from assessment.models import SpeakingTekshiruv, WritingTekshiruv
from courses.models import KursMashq, KursMashqYechim, KursSoz, KursSozYechim, KursTestOchilishi, KursTugun
from courses.views import OTISH_FOIZ, _talabaga_test_yopiqmi
from exercises.listening_taqsimot import darslar_malumoti
from exercises.models import (
    ImtihonTest, ListeningNatija, ListeningVazifa, Manba, TestPapkasi, TestYechim, bosh_javoblarmi,
)
from gamification.models import TalabaBadge, XPYozuv

# ── Konstantalar (BR-1, BR-7) ────────────────────────────────────────

OTISH_CHEGARASI = 70  # BR-1: «1-urinishda ≥70%» — yashil
SARIQ_CHEGARASI = 50  # BR-1: 50–69% sariq, <50% qizil
E2_MIN_ELEMENT = 3  # BR-7 E2: kamida shuncha element qolsa
E2_CHEGARA = 50  # BR-7 E2: 1-urinishlar o‘rtachasi shundan past bo‘lsa
E2_QAYTA_OTISH = 70  # BR-7 E2: qayta urinishda shuncha olingan Kurs elementi chiqariladi
FAOLSIZ_KUN = 7  # BR-7 E3: oxirgi natija shundan eski
YANGI_AZO_KUN = 7  # BR-7 E3: guruhga qo‘shilganiga kamida shuncha kun
# Matn-TZ 944: IELTS rejimida ustunlar — «IELTS testlari»dagi shu nomli asosiy papkalar (butun ichi)
# testlari. Nom kichik harfda shu so‘zni o‘z ichiga olsa mos («Cambridge», «IELTS CDI full mock»).
IELTS_VAZIFA_PAPKALARI = ("cambridge", "cdi")
IELTS_BOLIM_TARTIBI = {"listening": 0, "reading": 1, "writing": 2, "speaking": 3}
WS_BOLIMLARI = ("writing", "speaking")
# Matn-TZ 944: Writing/Speaking test katagi rangi band bo‘yicha — L/R’dagi 70% / 50% chegaralariga
# yaqin bandlar (40 savoldan 28 ≈ 6.5, 20 ≈ 5.5).
BAND_YASHIL = 6.5
BAND_SARIQ = 5.5
# Matn-TZ 945: CEFR darajasidagi guruh — o‘z rejimi: IELTS testlari ustun bo‘lmaydi (Listening,
# Reading, Writing, Speaking vazifalari keyin biriktiriladi), faqat Listening trainer vazifalari.
CEFR_KALITI = "cefr"

KITOB_KALITLARI = ("students_book", "workbook")  # BR-4: Unit katagi elementlari
TESTS_KALITI = "tests"
VOCAB_KALITI = "vocabulary"  # Matn-TZ 855: Unit Vocabulary testi — alohida ustun
QAMROV_CHEGARASI = 50  # Matn-TZ 855: bajarilgan/jami shundan kam bo‘lsa — «boshlangan» (rangsiz)
LR_BOLIMLARI = ("reading", "listening")  # BR-5

BOLIMLAR = ("all", "kurs", "ielts", "ws")
HOLAT_FILTRLARI = ("all", "barqaror", "etibor", "malumot_yoq")
# «Bo‘lim» filtri faollik (K-1) manbalariga qanday ta’sir qiladi.
BOLIM_FAOLLIK = {"all": {"kurs", "ielts", "ws"}, "kurs": {"kurs"}, "ielts": {"ielts"}, "ws": {"ws"}}

HOLAT_BARQAROR = "barqaror"
HOLAT_ETIBOR = "etibor"
HOLAT_MALUMOT_YOQ = "malumot_yoq"
SABAB_MUDDAT = "muddat_otdi"  # E1 — vazifalar PR-3 da
SABAB_PAST = "past_natija"  # E2
SABAB_FAOLSIZ = "faolsiz"  # E3


# ── Kichik yordamchilar ──────────────────────────────────────────────


def foiz(ball, jami):
    """Butun foiz, yarmi yuqoriga yaxlitlanadi (79,5 → 80). `jami` 0 bo‘lsa — None.

    Python `round()` «bankir» yaxlitlashi (78,5 → 78) ishlatilmaydi."""
    if not jami:
        return None
    return (200 * ball + jami) // (2 * jami)


def bosh_urinishmi(ball, javoblar):
    """BR-3, PR-0 qoidasi bilan aynan bir xil (`gamification.signals.bosh_urinishmi`)."""
    return not ball and bosh_javoblarmi(javoblar)


# `javoblar` JSON’i faqat ball 0 bo‘lgan urinishlarda kerak (ball > 0 — bo‘sh emas). Shunda katta
# hajmdagi javoblar bazadan o‘qilmaydi (NFT-2).
BOSH_TEKSHIRUV = Case(When(ball=0, then=F("javoblar")), default=None, output_field=JSONField())


def _yaxshiroqmi(a, b):
    """`a` urinishning ball/jami nisbati `b` nikidan kattami (jami 0 — nisbat 0). Butun sonlar bilan
    solishtiriladi: `Fraction` 25 000 urinishda sezilarli sekin edi (NFT-2)."""
    if not a.jami:
        return False
    if not b.jami:
        return a.ball > 0
    return a.ball * b.jami > b.ball * a.jami


def _rang(f):
    """BR-1 / BR-4: rang 1-urinish foizidan (Matn-TZ 855: Unit katagida qamrov ≥ 50% bo‘lsa ham
    chala bajarilgani rangga ta’sir qilmaydi — u punktir chegara bilan belgilanadi)."""
    if f is None:
        f = 0
    if f >= OTISH_CHEGARASI:
        return "yashil"
    if f >= SARIQ_CHEGARASI:
        return "sariq"
    return "qizil"


def _mahalliy(vaqt):
    return timezone.localtime(vaqt).isoformat(timespec="seconds") if vaqt else None


def _mahalliy_sana(vaqt):
    return timezone.localtime(vaqt).date().isoformat() if vaqt else None


def _ism(user):
    return user.get_full_name() or user.username


# ── Davr (BR-12) ─────────────────────────────────────────────────────


@dataclass(frozen=True)
class Davr:
    dan: date
    gacha: date
    boshi: datetime  # `dan` 00:00, Toshkent
    oxiri: datetime  # `gacha` dan keyingi kun 00:00, Toshkent — o‘zi kirmaydi
    hozir: datetime

    @property
    def chegara(self):
        """Holat hisobining «hozir»i: `gacha` o‘tgan bo‘lsa — uning oxiri (BR-7 E3)."""
        return min(self.hozir, self.oxiri)

    def ichida(self, vaqt):
        return self.boshi <= vaqt < self.oxiri

    def dict(self):
        return {"dan": self.dan.isoformat(), "gacha": self.gacha.isoformat()}


def davr_yarat(dan, gacha, hozir=None):
    tz = timezone.get_current_timezone()
    return Davr(
        dan=dan,
        gacha=gacha,
        boshi=timezone.make_aware(datetime.combine(dan, time.min), tz),
        oxiri=timezone.make_aware(datetime.combine(gacha + timedelta(days=1), time.min), tz),
        hozir=hozir or timezone.now(),
    )


def davr_ol(request):
    """`?dan=&gacha=` — Head Teacher bilan bir xil qoida: standart oxirgi 30 kun, xato format
    standartga tushadi, teskari tartib almashtiriladi (`academics.head_teacher._davr`)."""
    return davr_yarat(*_ht_davr(request))


def standart_davr():
    gacha = timezone.localdate()
    return {"dan": (gacha - timedelta(days=STANDART_DAVR_KUN - 1)).isoformat(), "gacha": gacha.isoformat()}


# ── Urinish va element natijasi (BR-2, BR-3) ─────────────────────────


@dataclass(frozen=True)
class Urinish:
    vaqt: datetime
    id: int
    ball: int
    jami: int
    bosh: bool
    band: object = None  # IELTS testi
    tafsil: object = None  # Listening trainer (Matn-TZ 964): {"correct", "wrong", "revealed", "skipped"} soni
    jarayonda: bool = False  # Listening trainer: dars o‘rtasida chiqib ketilgan (Matn-TZ 964)

    @property
    def foiz(self):
        return foiz(self.ball, self.jami)


@dataclass
class ElementNatijasi:
    """Bitta element (Kurs mashqi yoki IELTS testi) bo‘yicha bitta o‘quvchi natijasi."""

    birinchi: Urinish = None  # 1-bo‘sh bo‘lmagan urinish — bilim ko‘rsatkichi
    eng_yaxshi: Urinish = None
    oxirgi: Urinish = None  # oxirgi bo‘sh bo‘lmagan urinish
    soni: int = 0  # bo‘sh bo‘lmagan urinishlar
    bosh_soni: int = 0  # bo‘sh urinishlar (`oxiri` gacha)
    bosh_davrda: int = 0  # bo‘sh urinishlar davr ichida (K-2 ostidagi «bo‘sh yuborilgan»)
    qayta_otdi: bool = False  # 1-urinishdan keyingi urinishlardan biri ≥ 70% (BR-7 E2)
    jarayon: Urinish = None  # Listening trainer: oxirgi tugallanmagan urinish (Matn-TZ 964)
    oxirgi_bosh: Urinish = None  # Listening trainer: oxirgi bo‘sh tashlab ketilgan urinish (Matn-TZ 964)


def element_natijasi(urinishlar, davr):
    """`urinishlar` — (vaqt, id) tartibida. `davr.oxiri` dan keyingilari hisobga olinmaydi."""
    n = ElementNatijasi()
    for u in urinishlar:
        if u.vaqt >= davr.oxiri:
            break
        if u.bosh:
            n.bosh_soni += 1
            if u.vaqt >= davr.boshi:
                n.bosh_davrda += 1
            continue
        n.soni += 1
        if n.birinchi is None:
            n.birinchi = u
        elif u.jami and 100 * u.ball >= E2_QAYTA_OTISH * u.jami:
            n.qayta_otdi = True
        if n.eng_yaxshi is None or _yaxshiroqmi(u, n.eng_yaxshi):
            n.eng_yaxshi = u
        n.oxirgi = u
    return n


# ── Kataklar (BR-4, BR-5) ────────────────────────────────────────────


def unit_katagi(elementlar, natijalar):
    """BR-4. `elementlar` — Unit (yoki Unit Tests) shoxidagi savolli mashqlar; `natijalar` —
    {mashq_id: ElementNatijasi}. `togri` — faqat bajarilgan elementlar bo‘yicha Σball/Σjami.

    Matn-TZ 855 (qamrov): bajarilgan/jami < 50% bo‘lsa katak rangsiz — `boshlangan` (1/15 ni
    yechib 100% olgan o‘quvchi «yashil 100%» bo‘lib ko‘rinmaydi); ≥ 50% — rang 1-urinish baliga
    qarab. `bosh_elementlar` — faqat bo‘sh yuborilgan elementlar soni."""
    jami = len(elementlar)
    bajarilgan = bosh = urinishlar = bosh_elementlar = 0
    b = j = eb = ej = 0
    for m in elementlar:
        n = natijalar.get(m)
        if n is None:
            continue
        bosh += n.bosh_soni
        urinishlar = max(urinishlar, n.soni)
        if n.birinchi is None:
            if n.bosh_soni:
                bosh_elementlar += 1
            continue
        bajarilgan += 1
        b += n.birinchi.ball
        j += n.birinchi.jami
        eb += n.eng_yaxshi.ball
        ej += n.eng_yaxshi.jami
    togri = foiz(b, j) if bajarilgan else None
    if not bajarilgan:
        holat = "bosh" if bosh else "boshlanmagan"
    elif 100 * bajarilgan < QAMROV_CHEGARASI * jami:
        holat = "boshlangan"
    else:
        holat = _rang(togri)
    return {
        "holat": holat,
        "togri": togri,
        "eng_yaxshi": foiz(eb, ej) if bajarilgan else None,
        "bajarilgan": bajarilgan,
        "jami": jami,
        "bajarilgan_foiz": foiz(bajarilgan, jami),
        "chala": 0 < bajarilgan < jami,
        "urinishlar": urinishlar,  # bitta elementdagi eng ko‘p bo‘sh bo‘lmagan urinish
        "bosh": bosh,  # bo‘sh urinishlar soni
        "bosh_elementlar": bosh_elementlar,
    }


def vocab_katagi(n, sozlar=None):
    """Matn-TZ 855: Unit Vocabulary testi (`KursSozYechim`). Bitta element: 1-urinish foizi va
    to‘g‘ri so‘zlar soni (48/63). Javoblar saqlanmaydi — bo‘sh urinishni ajratib bo‘lmaydi (TQ-9).
    Matn-TZ 970: `eng_yaxshi_ball`/`eng_yaxshi_jami` — eng yaxshi urinishdagi to‘g‘ri so‘zlar
    (qayta urinishda katak ostida shu ko‘rinadi); `sozlar` — ro‘yxatdagi hozirgi so‘zlar soni
    (urinish vaqtidagi `jami` undan farq qilsa, tooltipda «eski ro‘yxat»)."""
    if n is None or n.birinchi is None:
        return {"holat": "boshlanmagan", "foiz": None, "ball": None, "jami": None, "eng_yaxshi": None,
                "eng_yaxshi_ball": None, "eng_yaxshi_jami": None, "sozlar": sozlar, "urinishlar": 0, "bosh": 0}
    f = n.birinchi.foiz
    return {
        "holat": _rang(f),
        "foiz": f,
        "ball": n.birinchi.ball,
        "jami": n.birinchi.jami,
        "eng_yaxshi": n.eng_yaxshi.foiz,
        "eng_yaxshi_ball": n.eng_yaxshi.ball,
        "eng_yaxshi_jami": n.eng_yaxshi.jami,
        "sozlar": sozlar,
        "urinishlar": n.soni,
        "bosh": 0,
    }


LT_KORILGAN_CHEGARASI = 20  # % — shundan ko‘p gapda javob ko‘rilgan bo‘lsa katakda ogohlantirish (Matn-TZ 964)


def _lt_sonlar(u):
    """Gap holatlari soni (eski yozuvlarda faqat to‘g‘rilar soni ma’lum)."""
    if u.tafsil is None:
        return {"togri": u.ball, "xato": None, "korilgan": None, "otkazilgan": None}
    return {"togri": u.tafsil["correct"], "xato": u.tafsil["wrong"], "korilgan": u.tafsil["revealed"],
            "otkazilgan": u.tafsil["skipped"]}


def lt_katagi(n):
    """Matn-TZ 964: Listening trainer darsi katagi. Rang — 1-urinish (tugallangan) foizi bo‘yicha
    (≥70 / 50–69 / <50, `_rang`). Tugallangan urinish yo‘q bo‘lsa: dars o‘rtasida chiqib ketilgan —
    «boshlangan» (3/21 · jarayonda, punktir), hech narsa yozmay tugatilgan — «bosh» (0% · bo‘sh · 0/15);
    ikkalasi ham bo‘lsa — eng oxirgisi.
    `korilgan_kop` — 1-urinishda javobi ko‘rilgan gaplar ≥ `LT_KORILGAN_CHEGARASI` %."""
    if n is None or (n.birinchi is None and n.jarayon is None and n.oxirgi_bosh is None):
        return vocab_katagi(None)
    if n.birinchi is not None:
        k = vocab_katagi(n)
        k.update(_lt_sonlar(n.birinchi))
        k["korilgan_kop"] = bool(k["korilgan"]) and 100 * k["korilgan"] >= LT_KORILGAN_CHEGARASI * n.birinchi.jami
        return k
    if n.jarayon is not None and (n.oxirgi_bosh is None
                                  or (n.jarayon.vaqt, n.jarayon.id) > (n.oxirgi_bosh.vaqt, n.oxirgi_bosh.id)):
        u = n.jarayon
        sonlar = _lt_sonlar(u)
        bajarilgan = u.jami - sonlar["otkazilgan"] if sonlar["otkazilgan"] is not None else u.ball
        return {"holat": "boshlangan", "jarayonda": True, "chala": True, "foiz": None, "ball": u.ball,
                "jami": u.jami, "bajarilgan": bajarilgan, "eng_yaxshi": None, "urinishlar": 0,
                "bosh": n.bosh_soni, **sonlar}
    u = n.oxirgi_bosh
    return {"holat": "bosh", "foiz": 0, "ball": 0, "jami": u.jami, "eng_yaxshi": None, "urinishlar": 0,
            "bosh": n.bosh_soni, **_lt_sonlar(u)}


def _band(u):
    return float(u.band) if u is not None and u.band is not None else None


def test_katagi(n):
    """BR-5: IELTS Reading/Listening testi. Eng yaxshisi «javob ko‘rsatilgandan keyin» belgisi bilan."""
    if n is None or n.birinchi is None:
        return {"holat": "bosh" if n is not None and n.bosh_soni else "boshlanmagan",
                "foiz": None, "band": None, "eng_yaxshi": None, "eng_yaxshi_band": None,
                "urinishlar": 0, "bosh": n.bosh_soni if n is not None else 0, "javob_korsatilgan": True}
    f = n.birinchi.foiz
    return {
        "holat": _rang(f),
        "foiz": f,
        "band": _band(n.birinchi),
        "eng_yaxshi": n.eng_yaxshi.foiz,
        "eng_yaxshi_band": _band(n.eng_yaxshi),
        "urinishlar": n.soni,
        "bosh": n.bosh_soni,
        "javob_korsatilgan": True,
    }


def _band_rang(band):
    if band is None:
        return "boshlangan"  # AI band qaytarmagan — rangsiz
    if band >= BAND_YASHIL:
        return "yashil"
    if band >= BAND_SARIQ:
        return "sariq"
    return "qizil"


def ws_katagi(qismlar, qism_soni):
    """Matn-TZ 944: «IELTS testlari»dagi Writing/Speaking testi. `qismlar` — {qism_id: [(vaqt, id,
    band)]} (vaqt bo‘yicha). Band — har qismning 1-tekshiruvi bandlari o‘rtachasi, 0.5 ga yaxlitlangan
    (test sahifasidagi «umumiy band» kabi); hamma qism tekshirilmagan bo‘lsa — punktir (`chala`)."""
    if not qismlar:
        return {"holat": "boshlanmagan", "band": None, "eng_yaxshi_band": None, "bajarilgan": 0,
                "jami": qism_soni, "urinishlar": 0, "chala": False}

    def ortacha_band(bandlar):
        bandlar = [b for b in bandlar if b is not None]
        return round(sum(bandlar) / len(bandlar) * 2) / 2 if bandlar else None

    birinchi = ortacha_band([ur[0][2] for ur in qismlar.values()])
    eng_yaxshi = ortacha_band([max((b for _, _, b in ur if b is not None), default=None) for ur in qismlar.values()])
    return {
        "holat": _band_rang(birinchi),
        "band": birinchi,
        "eng_yaxshi_band": eng_yaxshi,
        "bajarilgan": len(qismlar),
        "jami": max(qism_soni, len(qismlar)),
        "urinishlar": max(len(ur) for ur in qismlar.values()),
        "chala": len(qismlar) < qism_soni,
    }


# ── Unit qulfi (BR-9.8 — sayt qoidasining nusxasi) ──────────────────


def unit_qulflari(talabalar, unitlar, unit_mashqlari, oxirgi_urinishlar, boshlanish_tartibi):
    """`courses.views._talaba_tugun_qulflanganmi` ning siklsiz, xotiradagi nusxasi.

    - `talabalar` — [(talaba_id, role, is_superuser)];
    - `unitlar` — [(unit_id, tartib)], bitta darajaning `unit_darsi=True` farzandlari;
    - `unit_mashqlari` — {unit_id: [(mashq_id, tests_mi)]}: Unit shoxidagi BARCHA mashqlar (savolsizlari
      ham), `tests_mi` — mashq tugunining o‘z kaliti `tests`;
    - `oxirgi_urinishlar` — {(talaba_id, mashq_id): (ball, jami)}: eng yangi urinish (bo‘shi ham), vaqt
      chegarasisiz — qulf «hozirgi» holat;
    - `boshlanish_tartibi` — {talaba_id: tartib}: shu darajadagi guruh a’zoligining (eng kichik `pk`
      lisi, arxiv guruh ham) `boshlanish_unit` tartibi.

    Qaytaradi {(talaba_id, unit_id): qulflanganmi}.

    Sayt qoidasi bilan bir xil bo‘lishi shart (`courses/views.py:143-262`): bevosita oldingi Unit
    (tartibi kichik eng kattasi; tenglikda eng kichik id) o‘tilmagan bo‘lsa — qulflangan; «o‘tilgan» —
    Tests’dan boshqa hamma mashq yechilgan va oxirgi urinishlar Σball/Σjami ≥ `OTISH_FOIZ`; yechilmagan
    Tests to‘smaydi; mashqsiz oldingi Unit — o‘tilmagan. Owner va talaba bo‘lmagan rol uchun hammasi
    ochiq; `boshlanish_unit` gacha (unga teng) — ochiq."""
    oldingi = {}
    for uid, tartib in unitlar:
        kichiklar = [(t, i) for i, t in unitlar if t < tartib]
        if kichiklar:
            eng_katta = max(t for t, _ in kichiklar)
            oldingi[uid] = min(i for t, i in kichiklar if t == eng_katta)
        else:
            oldingi[uid] = None

    def otildimi(talaba_id, unit_id):
        mashqlar = unit_mashqlari.get(unit_id) or []
        if not mashqlar:
            return False
        jami_ball = 0
        jami_savol = 0
        for mashq_id, tests_mi in mashqlar:
            yechim = oxirgi_urinishlar.get((talaba_id, mashq_id))
            if not yechim and tests_mi:
                continue
            if not yechim:
                return False
            ball, jami = yechim
            jami_ball += ball
            jami_savol += jami
        return jami_savol > 0 and (jami_ball / jami_savol) >= OTISH_FOIZ

    natija = {}
    for talaba_id, role, superuser in talabalar:
        otish_keshi = {}
        bt = boshlanish_tartibi.get(talaba_id)
        for uid, tartib in unitlar:
            if superuser or role != User.Role.STUDENT:
                qulf = False
            elif bt is not None and tartib <= bt:
                qulf = False
            elif oldingi[uid] is None:
                qulf = False
            else:
                old = oldingi[uid]
                if old not in otish_keshi:
                    otish_keshi[old] = otildimi(talaba_id, old)
                qulf = not otish_keshi[old]
            natija[(talaba_id, uid)] = qulf
    return natija


# ── Ma’lumot yuklash (so‘rovlar) ─────────────────────────────────────


@dataclass
class DarajaTuzilmasi:
    unitlar: list = field(default_factory=list)  # [{"id","nomi","tartib"}], tartib bo‘yicha
    unit_mashqlari: dict = field(default_factory=dict)  # qulf uchun: {unit_id: [(mashq_id, tests_mi)]}
    kitob_elementlari: dict = field(default_factory=dict)  # BR-4: {unit_id: [mashq_id]} SB/WB, savolli
    test_elementlari: dict = field(default_factory=dict)  # {unit_id: [mashq_id]} Tests shoxi, savolli
    tests_tugunlari: dict = field(default_factory=dict)  # {unit_id: tests tuguni id}
    vocab_tugunlari: dict = field(default_factory=dict)  # {unit_id: vocabulary tuguni id} (Matn-TZ 855)
    vocab_sozlar: dict = field(default_factory=dict)  # {vocabulary tuguni id: so‘zlar soni}
    mashq_tugunlari: dict = field(default_factory=dict)  # {mashq_id: tugun_id} (Matn-TZ 900: havola)
    kalit: str = ""  # darajaning kaliti — faqat Unit’siz darajada olinadi (Matn-TZ 945: CEFR)

    @property
    def kurs_rejimi(self):
        return bool(self.unitlar)

    @property
    def ielts_rejimi(self):
        """Unit’siz daraja (CEFR’dan boshqa) — ustunlar «IELTS testlari»dan (Matn-TZ 944)."""
        return not self.unitlar and self.kalit != CEFR_KALITI

    @property
    def rejim(self):
        """Javobdagi `guruh.rejim`: «kurs», «ielts» yoki «cefr» (Matn-TZ 945)."""
        if self.unitlar:
            return "kurs"
        return "cefr" if self.kalit == CEFR_KALITI else "ielts"

    @property
    def mashq_idlari(self):
        return [m for ml in self.unit_mashqlari.values() for m, _ in ml]

    @property
    def kitob_idlari(self):
        return [m for ml in self.kitob_elementlari.values() for m in ml]

    @property
    def unit_test_idlari(self):
        return [m for ml in self.test_elementlari.values() for m in ml]


def daraja_tuzilmasi(daraja_id):
    """Darajaning Unit’lari va ularning butun shoxi. So‘rovlar: Unit’lar 1 ta, shox — qatlam
    boshiga 1 ta (oxirgi bo‘sh qatlam bilan; `crm.views.unit_natijalari` naqshi), mashqlar 1 ta."""
    tuz = DarajaTuzilmasi()
    if not daraja_id:
        return tuz
    tuz.unitlar = list(
        KursTugun.objects.filter(parent_id=daraja_id, unit_darsi=True)
        .order_by("tartib", "id").values("id", "nomi", "tartib")
    )
    if not tuz.unitlar:
        tuz.kalit = KursTugun.objects.filter(pk=daraja_id).values_list("kalit", flat=True).first() or ""
        return tuz
    # tugun_id ->(unit_id, bo‘lim kaliti — Unit’ning bevosita farzandi kaliti, o‘z kaliti)
    tugunlar = {u["id"]: (u["id"], None, "") for u in tuz.unitlar}
    # Matn-TZ 900: tugunning daraxtdagi o‘rni ((tartib, id), ...) — mashqlar Kurslar sahifasidagi
    # ko‘rinish tartibida yig‘iladi (SB → WB), «birinchi bajarilmagan» havolasi shunga tayanadi.
    orni = {u["id"]: () for u in tuz.unitlar}
    joriy = list(tugunlar)
    while joriy:
        bolalar = list(
            KursTugun.objects.filter(parent_id__in=joriy).values_list("id", "parent_id", "kalit", "tartib"))
        for tid, pid, kalit, tartib in bolalar:
            unit_id, bolim, _ = tugunlar[pid]
            tugunlar[tid] = (unit_id, kalit if bolim is None else bolim, kalit)
            orni[tid] = orni[pid] + ((tartib, tid),)
            if bolim is None and kalit == TESTS_KALITI:
                tuz.tests_tugunlari.setdefault(unit_id, tid)
            if bolim is None and kalit == VOCAB_KALITI:
                tuz.vocab_tugunlari.setdefault(unit_id, tid)
        joriy = [b[0] for b in bolalar]
    if tuz.vocab_tugunlari:
        tuz.vocab_sozlar = dict(
            KursSoz.objects.filter(tugun_id__in=list(tuz.vocab_tugunlari.values())).order_by()
            .values("tugun_id").annotate(s=Count("id")).values_list("tugun_id", "s")
        )
    for u in tuz.unitlar:
        tuz.unit_mashqlari[u["id"]] = []
        tuz.kitob_elementlari[u["id"]] = []
        tuz.test_elementlari[u["id"]] = []
    mashqlar = KursMashq.objects.filter(tugun_id__in=list(tugunlar)).order_by("tartib", "id")
    # Barqaror saralash: tugun ichida (tartib, id) tartibi saqlanadi.
    for mid, tid, savollar in sorted(mashqlar.values_list("id", "tugun_id", "savollar"), key=lambda r: orni[r[1]]):
        unit_id, bolim, kalit = tugunlar[tid]
        tuz.mashq_tugunlari[mid] = tid
        tuz.unit_mashqlari[unit_id].append((mid, kalit == TESTS_KALITI))
        if not (isinstance(savollar, list) and savollar):
            continue  # BR-4: savolsiz mashq element emas (qulfda esa hisobga olinadi)
        if bolim in KITOB_KALITLARI:
            tuz.kitob_elementlari[unit_id].append(mid)
        elif bolim == TESTS_KALITI:
            tuz.test_elementlari[unit_id].append(mid)
    return tuz


def kurs_urinishlari(talaba_idlar, mashq_idlar):
    """{(talaba_id, mashq_id): [Urinish]} — bitta so‘rov, vaqt chegarasisiz (qulf hozirgi holatga
    qaraydi; kataklar `element_natijasi` da `oxiri` bilan kesiladi)."""
    natija = defaultdict(list)
    if not talaba_idlar or not mashq_idlar:
        return natija
    qs = (
        KursMashqYechim.objects.filter(talaba_id__in=talaba_idlar, mashq_id__in=mashq_idlar)
        .annotate(_javob=BOSH_TEKSHIRUV)
        .order_by("created_at", "id")
        .values_list("talaba_id", "mashq_id", "ball", "jami", "created_at", "id", "_javob")
    )
    for t, m, ball, jami, vaqt, pk, javob in qs:
        natija[(t, m)].append(Urinish(vaqt, pk, ball, jami, bosh_urinishmi(ball, javob)))
    return natija


def vocab_urinishlari(talaba_idlar, tugun_idlar, davr):
    """Matn-TZ 855: {(talaba_id, vocabulary tuguni id): [Urinish]} — `oxiri` gacha, bitta so‘rov.
    Vocabulary’da javoblar saqlanmaydi, shuning uchun urinish bo‘sh deb belgilanmaydi."""
    natija = defaultdict(list)
    if not talaba_idlar or not tugun_idlar:
        return natija
    qs = (
        KursSozYechim.objects.filter(talaba_id__in=talaba_idlar, tugun_id__in=tugun_idlar, created_at__lt=davr.oxiri)
        .order_by("created_at", "id").values_list("talaba_id", "tugun_id", "ball", "jami", "created_at", "id")
    )
    for t, tugun, ball, jami, vaqt, pk in qs:
        natija[(t, tugun)].append(Urinish(vaqt, pk, ball, jami, False))
    return natija


def lt_vazifalari(daraja_id):
    """Matn-TZ 901: darajaga biriktirilgan Listening trainer vazifalari (biriktirilish tartibida)."""
    if not daraja_id:
        return []
    return list(ListeningVazifa.objects.filter(daraja_id=daraja_id).order_by("created_at", "id"))


def lt_urinishlari(talaba_idlar, vazifalar, davr):
    """Matn-TZ 901: {(talaba_id, vazifa_id): [Urinish]} — `oxiri` gacha, bitta so‘rov. Dars
    oxirigacha o‘tilganda saqlanadi, shuning uchun urinish bo‘sh deb belgilanmaydi."""
    natija = defaultdict(list)
    if not talaba_idlar or not vazifalar:
        return natija
    darslar = defaultdict(list)
    for v in vazifalar:
        darslar[(v.toplam, v.dars_n)].append(v.id)
    qs = (
        ListeningNatija.objects.filter(
            talaba_id__in=talaba_idlar, toplam__in={v.toplam for v in vazifalar},
            dars_n__in={v.dars_n for v in vazifalar}, created_at__lt=davr.oxiri,
        )
        .order_by("created_at", "id")
        .values_list("talaba_id", "toplam", "dars_n", "ball", "jami", "created_at", "id", "gaplar", "tugallangan")
    )
    for t, toplam, n, ball, jami, vaqt, pk, gaplar, tugallangan in qs:
        # Matn-TZ 964: gap holatlari soni; hech bir gap yozilmay/ko‘rilmay tugatilgan dars — bo‘sh urinish.
        tafsil = ({h: gaplar.count(h) for h in ListeningNatija.GAP_HOLATLARI}
                  if isinstance(gaplar, list) else None)
        bosh = bool(tugallangan and tafsil and tafsil["skipped"] == len(gaplar))
        u = Urinish(vaqt, pk, ball, jami, bosh, tafsil=tafsil, jarayonda=not tugallangan)
        for vid in darslar.get((toplam, n), ()):
            natija[(t, vid)].append(u)
    return natija


def lt_element_natijasi(urinishlar, davr):
    """Matn-TZ 964: tugallangan urinishlar — `element_natijasi` qoidasi bilan (1-urinish, eng yaxshi);
    tugallanmaganidan oxirgisi — `jarayon`, bo‘sh tashlab ketilganidan oxirgisi — `oxirgi_bosh`."""
    davrdagi = [u for u in urinishlar if u.vaqt < davr.oxiri]
    n = element_natijasi([u for u in davrdagi if not u.jarayonda], davr)
    n.jarayon = next((u for u in reversed(davrdagi) if u.jarayonda), None)
    n.oxirgi_bosh = next((u for u in reversed(davrdagi) if u.bosh), None)
    return n


def test_urinishlari(talaba_idlar, davr):
    """IELTS Reading/Listening (BR-5). Qaytaradi ({(talaba_id, test_id): [Urinish]},
    {test_id: (nomi, bolim)}) — `oxiri` gacha, bitta so‘rov."""
    urinishlar = defaultdict(list)
    testlar = {}
    if not talaba_idlar:
        return urinishlar, testlar
    qs = (
        TestYechim.objects.filter(
            talaba_id__in=talaba_idlar, created_at__lt=davr.oxiri, test__bolim__in=LR_BOLIMLARI)
        .annotate(_javob=BOSH_TEKSHIRUV)
        .order_by("created_at", "id")
        .values_list("talaba_id", "test_id", "test__name", "test__bolim", "ball", "jami", "band",
                     "created_at", "id", "_javob")
    )
    for t, test_id, nomi, bolim, ball, jami, band, vaqt, pk, javob in qs:
        testlar[test_id] = (nomi, bolim)
        urinishlar[(t, test_id)].append(Urinish(vaqt, pk, ball, jami, bosh_urinishmi(ball, javob), band))
    return urinishlar, testlar


def ielts_vazifa_testlari():
    """Matn-TZ 944: «IELTS testlari» (admin) bo‘limidagi «Cambridge» va «IELTS CDI full mock» asosiy
    papkalari (ichki papkalari bilan) testlari — IELTS guruhlari matritsasidagi vazifalar. Tartib:
    papkalar daraxti (sahifadagi kabi `tartib`, `nomi`), papka ichida Listening → Reading → Writing →
    Speaking. Qaytaradi [{"id","nomi","bolim","papka","qismlar"}]; 2 ta so‘rov."""
    bolalar = defaultdict(list)
    for pid, nomi, ota, tartib in TestPapkasi.objects.filter(manba=Manba.ADMIN).values_list(
            "id", "nomi", "parent_id", "tartib"):
        bolalar[ota].append((tartib, nomi.casefold(), pid, nomi))
    for v in bolalar.values():
        v.sort()
    yollar = {}  # papka_id -> ((o‘rni, ...), "Cambridge › Cambridge 17 › Test 1")

    def yur(papka, orni, yol):
        _, _, pid, nomi = papka
        yollar[pid] = (orni, f"{yol} › {nomi}" if yol else nomi)
        for i, bola in enumerate(bolalar.get(pid, ())):
            if bola[2] not in yollar:  # sikldan himoya
                yur(bola, orni + (i,), yollar[pid][1])

    ildizlar = [p for p in bolalar.get(None, ()) if any(b in p[1] for b in IELTS_VAZIFA_PAPKALARI)]
    for i, papka in enumerate(ildizlar):
        yur(papka, (i,), "")
    if not yollar:
        return []
    testlar = (
        ImtihonTest.objects.filter(manba=Manba.ADMIN, papka_id__in=list(yollar))
        .annotate(_qismlar=Count("qismlar")).values_list("id", "name", "bolim", "papka_id", "_qismlar")
    )
    testlar = sorted(testlar, key=lambda r: (yollar[r[3]][0], IELTS_BOLIM_TARTIBI.get(r[2], 9), r[1].casefold(), r[0]))
    return [{"id": tid, "nomi": nomi, "bolim": bolim, "papka": yollar[pid][1], "qismlar": qsoni}
            for tid, nomi, bolim, pid, qsoni in testlar]


def ws_urinishlari(talaba_idlar, test_idlar, davr):
    """Matn-TZ 944: {(talaba_id, test_id): {qism_id: [(vaqt, id, band)]}} — «IELTS testlari»dagi
    Writing/Speaking tekshiruvlari (tayyorlari), `oxiri` gacha. 2 ta so‘rov."""
    natija = defaultdict(dict)
    if not talaba_idlar or not test_idlar:
        return natija
    for model in (WritingTekshiruv, SpeakingTekshiruv):
        qs = (
            model.objects.filter(talaba_id__in=talaba_idlar, holat=model.Holat.TAYYOR,
                                 imtihon_qismi__test_id__in=test_idlar, created_at__lt=davr.oxiri)
            .order_by("created_at", "id")
            .values_list("talaba_id", "imtihon_qismi__test_id", "imtihon_qismi_id", "overall_band", "created_at", "id")
        )
        for t, test_id, qism_id, band, vaqt, pk in qs:
            natija[(t, test_id)].setdefault(qism_id, []).append((vaqt, pk, band))
    return natija


@dataclass
class Faollik:
    """Faollik (K-1, E3, `oxirgi_natija`): har qanday darajadagi bo‘sh bo‘lmagan Kurs mashqi,
    IELTS L/R testi va tayyor Writing/Speaking tekshiruvi. Vocabulary va namunaviy mashqlar kirmaydi."""

    oxirgi: datetime = None  # oxirgi bo‘sh bo‘lmagan natija (`oxiri` gacha)
    davrda: set = field(default_factory=set)  # davrda natijasi bor bo‘limlar: kurs / ielts / ws

    def qosh(self, bolim, vaqt, davr):
        if vaqt is None or vaqt >= davr.oxiri:
            return
        if self.oxirgi is None or vaqt > self.oxirgi:
            self.oxirgi = vaqt
        if vaqt >= davr.boshi:
            self.davrda.add(bolim)


def _ws_yigmasi(model, talaba_idlar, davr):
    return (
        model.objects.filter(talaba_id__in=talaba_idlar, holat=model.Holat.TAYYOR, created_at__lt=davr.oxiri)
        .order_by().values("talaba_id")
        .annotate(oxirgi=Max("created_at"), davrda=Max("created_at", filter=Q(created_at__gte=davr.boshi)))
    )


def faollik_yukla(talaba_idlar, davr, test_ur):
    """Guruh uchun (A-2): 4 ta yig‘ma so‘rov. Ball > 0 urinish — doim bo‘sh emas; ball 0 lilari
    javoblari bilan alohida o‘qiladi (odatda kam)."""
    natija = defaultdict(Faollik)
    if not talaba_idlar:
        return natija
    kurs = KursMashqYechim.objects.filter(talaba_id__in=talaba_idlar, created_at__lt=davr.oxiri)
    for r in (kurs.filter(ball__gt=0).order_by().values("talaba_id")
              .annotate(oxirgi=Max("created_at"), davrda=Max("created_at", filter=Q(created_at__gte=davr.boshi)))):
        natija[r["talaba_id"]].qosh("kurs", r["oxirgi"], davr)
        natija[r["talaba_id"]].qosh("kurs", r["davrda"], davr)
    for t, vaqt, javob in kurs.filter(ball=0).order_by().values_list("talaba_id", "created_at", "javoblar"):
        if not bosh_javoblarmi(javob):
            natija[t].qosh("kurs", vaqt, davr)
    for (t, _), urinishlar in test_ur.items():
        for u in urinishlar:
            if not u.bosh:
                natija[t].qosh("ielts", u.vaqt, davr)
    for model in (WritingTekshiruv, SpeakingTekshiruv):
        for r in _ws_yigmasi(model, talaba_idlar, davr):
            natija[r["talaba_id"]].qosh("ws", r["oxirgi"], davr)
            natija[r["talaba_id"]].qosh("ws", r["davrda"], davr)
    return natija


def xp_yukla(talaba_idlar):
    """Jami XP — ikkala reyting, hamma vaqt (BR-10.3, `gamification.models.jami_xp`)."""
    return dict(
        XPYozuv.objects.filter(talaba_id__in=talaba_idlar).order_by()
        .values("talaba_id").annotate(s=Sum("miqdor")).values_list("talaba_id", "s")
    )


def boshlanish_tartiblari(talaba_idlar, daraja_id):
    """{talaba_id: boshlanish_unit tartibi} — `courses.views._boshlanish_unitdan_oldinmi` kabi:
    shu darajadagi istalgan (arxiv ham) guruh a’zoligi, birinchisi `pk` bo‘yicha."""
    natija = {}
    qs = (
        GuruhAzoligi.objects.filter(
            talaba_id__in=talaba_idlar, guruh__daraja_id=daraja_id, boshlanish_unit__isnull=False)
        .order_by("pk").values_list("talaba_id", "boshlanish_unit__tartib")
    )
    for t, tartib in qs:
        natija.setdefault(t, tartib)
    return natija


def _oxirgi_urinishlar(kurs_ur):
    return {kalit: (ur[-1].ball, ur[-1].jami) for kalit, ur in kurs_ur.items() if ur}


# ── Talaba hisobi, holat (BR-7) va KPI (BR-8) ────────────────────────


@dataclass
class TalabaHisobi:
    azolik: object
    kitob: dict  # {mashq_id: ElementNatijasi} — SB/WB
    unit_test: dict  # {mashq_id: ElementNatijasi} — Unit Tests
    ielts: dict  # {test_id: ElementNatijasi} — IELTS L/R
    faollik: Faollik
    holat: str = ""
    sabablar: list = field(default_factory=list)
    # {vocabulary tuguni id: ElementNatijasi} — faqat matritsa ustuni va «Jami» uchun (Matn-TZ 855);
    # KPI, holat va faollikka kirmaydi (Faollik izohiga qarang).
    vocab: dict = field(default_factory=dict)
    # {ListeningVazifa id: ElementNatijasi} — Listening trainer vazifalari (Matn-TZ 901); faqat
    # matritsa ustuni va «Jami» uchun, vocab kabi KPI, holat va faollikka kirmaydi.
    lt: dict = field(default_factory=dict)
    # {test_id: {qism_id: [(vaqt, id, band)]}} — IELTS rejimidagi Writing/Speaking test ustunlari
    # (Matn-TZ 944); faqat matritsa uchun — KPI va holat avvalgidek WritingTekshiruv/SpeakingTekshiruv’dan.
    ws: dict = field(default_factory=dict)

    @property
    def talaba(self):
        return self.azolik.talaba

    def k2_elementlari(self, bolim):
        """K-2 va E2 elementlari: Kurs (guruh darajasidagi SB/WB va Unit Tests) va IELTS L/R."""
        natijalar = []
        if bolim in ("all", "kurs"):
            natijalar += list(self.kitob.values()) + list(self.unit_test.values())
        if bolim in ("all", "ielts"):
            natijalar += list(self.ielts.values())
        return natijalar


def talaba_hisobi(azolik, tuz, kurs_ur, test_ur, faollik, davr, vocab_ur=None):
    t = azolik.talaba_id
    return TalabaHisobi(
        azolik=azolik,
        kitob={m: element_natijasi(kurs_ur.get((t, m), ()), davr) for m in tuz.kitob_idlari},
        unit_test={m: element_natijasi(kurs_ur.get((t, m), ()), davr) for m in tuz.unit_test_idlari},
        ielts={test_id: element_natijasi(ur, davr) for (tt, test_id), ur in test_ur.items() if tt == t},
        faollik=faollik.get(t) or Faollik(),
        vocab={tugun: element_natijasi(ur, davr) for (tt, tugun), ur in (vocab_ur or {}).items() if tt == t},
    )


def talaba_holati(h, davr):
    """BR-7 (Q-2). E1 (muddati o‘tgan vazifa) — PR-3 da qo‘shiladi.

    E2: 1-urinishi davrga tushgan elementlar; qayta urinishda ≥ 70% olingan Student’s Book /
    Workbook mashqlari chiqariladi (Unit testlari va IELTS testlari chiqarilmaydi); ≥ 3 element va
    Σball/Σjami < 50% bo‘lsa.
    E3: oxirgi natija `chegara` dan 7 kundan eski yoki yo‘q va guruhga qo‘shilganiga ≥ 7 kun."""
    sabablar = []
    b = j = soni = 0
    for nat in h.kitob.values():
        if nat.birinchi and davr.ichida(nat.birinchi.vaqt) and not nat.qayta_otdi:
            soni += 1
            b += nat.birinchi.ball
            j += nat.birinchi.jami
    for nat in list(h.unit_test.values()) + list(h.ielts.values()):
        if nat.birinchi and davr.ichida(nat.birinchi.vaqt):
            soni += 1
            b += nat.birinchi.ball
            j += nat.birinchi.jami
    if soni >= E2_MIN_ELEMENT and j and 100 * b < E2_CHEGARA * j:
        sabablar.append(SABAB_PAST)
    chegara = davr.chegara
    eski = h.faollik.oxirgi is None or h.faollik.oxirgi < chegara - timedelta(days=FAOLSIZ_KUN)
    if eski and h.azolik.created_at <= chegara - timedelta(days=YANGI_AZO_KUN):
        sabablar.append(SABAB_FAOLSIZ)
    if sabablar:
        holat = HOLAT_ETIBOR
    elif not h.faollik.davrda:
        holat = HOLAT_MALUMOT_YOQ
    else:
        holat = HOLAT_BARQAROR
    h.holat, h.sabablar = holat, sabablar
    return holat, sabablar


def ortacha(hisoblar, bolim, davr):
    """K-2: Σball/Σjami — 1-urinishi davrga tushgan elementlar; bo‘sh urinishlar chiqariladi va
    alohida sanaladi. Qaytaradi (foiz, bo‘sh_soni)."""
    b = j = bosh = 0
    for h in hisoblar:
        for nat in h.k2_elementlari(bolim):
            bosh += nat.bosh_davrda
            if nat.birinchi and davr.ichida(nat.birinchi.vaqt):
                b += nat.birinchi.ball
                j += nat.birinchi.jami
    return foiz(b, j), bosh


def kpi(hisoblar, bolim, davr):
    """BR-8 — guruhning BARCHA joriy a’zolari bo‘yicha (holat filtri va qidiruvdan qat’i nazar).
    K-3 (vazifa bajarilishi) — PR-3 da; hozircha `None`."""
    jami = len(hisoblar)
    manbalar = BOLIM_FAOLLIK[bolim]
    faol = sum(1 for h in hisoblar if h.faollik.davrda & manbalar)
    ort, bosh = ortacha(hisoblar, bolim, davr)
    sabablar = {SABAB_MUDDAT: 0, SABAB_PAST: 0, SABAB_FAOLSIZ: 0}
    for h in hisoblar:
        for s in h.sabablar:
            sabablar[s] += 1
    return {
        "faollik": {"foiz": foiz(faol, jami), "faol": faol, "jami": jami},
        "ortacha": {"foiz": ort, "bosh_chiqarildi": bosh},
        "bajarilish": None,
        "etibor": {"soni": sum(1 for h in hisoblar if h.holat == HOLAT_ETIBOR), "sabablar": sabablar},
    }


# ── A-2: guruh matritsasi ────────────────────────────────────────────


def guruh_azolari(guruh):
    """Guruhning joriy, faol talabalari (1 ta so‘rov)."""
    return list(
        GuruhAzoligi.objects.filter(guruh=guruh, talaba__is_active=True, talaba__role=User.Role.STUDENT)
        .select_related("talaba").order_by("talaba__first_name", "talaba__last_name", "talaba__username")
    )


def _rasm_url(talaba):
    return f"/api/foydalanuvchilar/{talaba.id}/rasm/" if talaba.rasm else None


def unit_kodi(nomi, tartib_raqami):
    """«Unit 2 — Work and family life» → «U2» (Matn-TZ 855: ustunning qisqa kodi). Nomda raqam
    bo‘lmasa — Unit’ning darajadagi o‘rni (1 dan)."""
    m = re.search(r"\d+", nomi or "")
    return f"U{m.group(0) if m else tartib_raqami}"


def _ustunlar(guruh, tuz, kurs_ur, test_ur, testlar, davr, bolim, ielts_testlari=None):
    """FT-2.2. Kurs rejimida har Unit uchun: SB/WB, Vocabulary (so‘zlari bo‘lsa, Matn-TZ 855) va
    «Unit N · Test» (guruhga ochilgan yoki a’zolarda urinish bor bo‘lsa); `kod` — qisqa «U2».
    IELTS rejimida (Matn-TZ 944): «Cambridge» va «IELTS CDI full mock» papkalaridagi barcha testlar
    vazifa sifatida (`ielts_vazifa_testlari`): Listening/Reading — «test», Writing/Speaking — «ws»
    (`ielts` bo‘limida L/R, `ws` bo‘limida W/S). `testlar_ws` — oldindan olingan ro‘yxat (bo‘lmasa
    shu yerda olinadi)."""
    ustunlar = []
    if tuz.kurs_rejimi:
        if bolim not in ("all", "kurs"):
            return ustunlar
        urinilgan = {m for (_, m), ur in kurs_ur.items() if ur and ur[0].vaqt < davr.oxiri}
        tugunlar = [tid for uid, tid in tuz.tests_tugunlari.items() if tuz.test_elementlari.get(uid)]
        ochilgan = set(
            KursTestOchilishi.objects.filter(guruh=guruh, tugun_id__in=tugunlar).values_list("tugun_id", flat=True)
        ) if tugunlar else set()
        for i, u in enumerate(tuz.unitlar, start=1):
            kod = unit_kodi(u["nomi"], i)
            kitob = tuz.kitob_elementlari[u["id"]]
            if kitob:
                ustunlar.append({"id": f"unit:{u['id']}", "tur": "unit", "nomi": u["nomi"], "kod": kod,
                                 "unit_id": u["id"], "elementlar": len(kitob), "_elementlar": kitob})
            vocab = tuz.vocab_tugunlari.get(u["id"])
            if vocab and tuz.vocab_sozlar.get(vocab):
                ustunlar.append({"id": f"vocab:{vocab}", "tur": "vocab", "nomi": f"{u['nomi']} · Vocabulary",
                                 "kod": kod, "unit_id": u["id"], "elementlar": tuz.vocab_sozlar[vocab],
                                 "_tugun": vocab})
            testel = tuz.test_elementlari[u["id"]]
            tugun = tuz.tests_tugunlari.get(u["id"])
            if testel and (tugun in ochilgan or urinilgan.intersection(testel)):
                ustunlar.append({"id": f"unittest:{tugun}", "tur": "unit_test", "nomi": f"{u['nomi']} · Test",
                                 "kod": kod, "unit_id": u["id"], "elementlar": len(testel), "_elementlar": testel})
        return ustunlar
    if not tuz.ielts_rejimi or bolim not in ("all", "ielts", "ws"):  # CEFR — hozircha testsiz (Matn-TZ 945)
        return ustunlar
    for t in (ielts_testlari if ielts_testlari is not None else ielts_vazifa_testlari()):
        asos = {"nomi": t["nomi"], "bolim": t["bolim"], "papka": t["papka"], "_test": t["id"]}
        if t["bolim"] in LR_BOLIMLARI and bolim in ("all", "ielts"):
            ustunlar.append({"id": f"test:{t['id']}", "tur": "test", **asos})
        elif t["bolim"] in WS_BOLIMLARI and bolim in ("all", "ws"):
            ustunlar.append({"id": f"ws:{t['id']}", "tur": "ws", "elementlar": t["qismlar"], **asos})
    return ustunlar


def ielts_ws_qosh(hisoblar, ielts_testlari, davr):
    """Matn-TZ 944: IELTS rejimida Writing/Speaking test natijalarini hisoblarga (`h.ws`) yuklaydi."""
    ws_idlar = [t["id"] for t in ielts_testlari if t["bolim"] in WS_BOLIMLARI]
    urinishlar = ws_urinishlari([h.azolik.talaba_id for h in hisoblar], ws_idlar, davr)
    for h in hisoblar:
        h.ws = {tid: urinishlar[(h.azolik.talaba_id, tid)] for tid in ws_idlar
                if (h.azolik.talaba_id, tid) in urinishlar}


def _katak(ustun, h):
    if ustun["tur"] == "unit":
        return unit_katagi(ustun["_elementlar"], h.kitob)
    if ustun["tur"] == "unit_test":
        return unit_katagi(ustun["_elementlar"], h.unit_test)
    if ustun["tur"] == "vocab":
        return vocab_katagi(h.vocab.get(ustun["_tugun"]), ustun["elementlar"])
    if ustun["tur"] == "lt":
        return lt_katagi(h.lt.get(ustun["_vazifa"]))  # bitta element: 1-urinish foizi va gaplar soni
    if ustun["tur"] == "ws":
        return ws_katagi(h.ws.get(ustun["_test"]), ustun["elementlar"])
    return test_katagi(h.ielts.get(ustun["_test"]))


def _ustun_natijalari(ustun, h):
    """Ustundagi har element natijasi (yechilmagani — None)."""
    if ustun["tur"] == "unit":
        return [h.kitob.get(m) for m in ustun["_elementlar"]]
    if ustun["tur"] == "unit_test":
        return [h.unit_test.get(m) for m in ustun["_elementlar"]]
    if ustun["tur"] == "vocab":
        return [h.vocab.get(ustun["_tugun"])]
    if ustun["tur"] == "lt":
        return [h.lt.get(ustun["_vazifa"])]
    return [h.ielts.get(ustun["_test"])]


def lt_ustunlari(vazifalar):
    """Matn-TZ 901: har biriktirilgan Listening trainer vazifasi — alohida ustun. `toplam` va `n`
    — bo‘sh katak bosilganda vazifani ochish uchun.

    Matn-TZ 964: `dars` — dars nomi (vazifa nomi), `gaplar` — darsdagi gaplar soni, `trainer_bolim` —
    trainer ro‘yxatidagi bo‘lim (sarlavhada «SS #14 · 21 gap», «Listening» so‘zi takrorlanmaydi)."""
    nomlar = dict(ListeningVazifa._meta.get_field("toplam").choices)
    ustunlar = []
    for v in vazifalar:
        malumot = darslar_malumoti(v.toplam).get(v.dars_n, {})
        ustunlar.append({
            "id": f"lt:{v.id}", "tur": "lt", "nomi": f"{nomlar.get(v.toplam, v.toplam)} · {v.nomi}", "kod": "LT",
            "toplam": v.toplam, "n": v.dars_n, "dars": v.nomi, "gaplar": malumot.get("gaplar"),
            "trainer_bolim": malumot.get("bolim"), "_vazifa": v.id,
        })
    return ustunlar


def lt_qosh(guruh, hisoblar, davr):
    """Matn-TZ 901: guruh darajasiga biriktirilgan Listening trainer vazifalari natijasini
    hisoblarga (`h.lt`) yuklaydi va ustunlarini qaytaradi. Holat va KPI’ga kirmaydi, shuning uchun
    «Hammasi» paneliga (`_guruh_hisoblari`) emas, faqat matritsalarga qo‘shiladi."""
    vazifalar = lt_vazifalari(guruh.daraja_id)
    urinishlar = lt_urinishlari([h.azolik.talaba_id for h in hisoblar], vazifalar, davr)
    for h in hisoblar:
        h.lt = {v.id: lt_element_natijasi(urinishlar.get((h.azolik.talaba_id, v.id), ()), davr) for v in vazifalar}
    return lt_ustunlari(vazifalar)


def jami_katagi(ustunlar, h):
    """Matn-TZ 855, «Jami» ustuni: matritsadagi hamma ustun elementlari (mashq, Unit testi mashqi,
    Vocabulary testi, IELTS testi — har biri bitta element). `foiz` — bo‘sh yuborilmagan (yakunlangan)
    elementlarning 1-urinishlari Σball/Σjami; `bajarilgan`/`jami` — umumiy qamrov (49/61)."""
    jami = bajarilgan = b = j = 0
    for u in ustunlar:
        if u["tur"] == "ws":  # Matn-TZ 944: Writing/Speaking testi — qamrovga kiradi, foiz (band) emas
            jami += 1
            bajarilgan += 1 if h.ws.get(u["_test"]) else 0
            continue
        for n in _ustun_natijalari(u, h):
            jami += 1
            if n is not None and n.birinchi is not None:
                bajarilgan += 1
                b += n.birinchi.ball
                j += n.birinchi.jami
    return {"foiz": foiz(b, j) if bajarilgan else None, "bajarilgan": bajarilgan, "jami": jami}


def _qidiruvga_mosmi(talaba, q):
    q = q.casefold()
    return any(q in (qiymat or "").casefold()
               for qiymat in (talaba.first_name, talaba.last_name, talaba.username, talaba.get_full_name()))


def _guruh_hisoblari(guruh, davr):
    """Guruh a’zolarining hisoblari (holati bilan) va matritsa ustunlari uchun xom ma’lumot."""
    azolar = guruh_azolari(guruh)
    idlar = [a.talaba_id for a in azolar]
    tuz = daraja_tuzilmasi(guruh.daraja_id)
    kurs_ur = kurs_urinishlari(idlar, tuz.kitob_idlari + tuz.unit_test_idlari) if tuz.kurs_rejimi else {}
    test_ur, testlar = test_urinishlari(idlar, davr)
    vocab_ur = vocab_urinishlari(idlar, list(tuz.vocab_sozlar), davr) if tuz.kurs_rejimi else {}
    faollik = faollik_yukla(idlar, davr, test_ur)
    hisoblar = [talaba_hisobi(a, tuz, kurs_ur, test_ur, faollik, davr, vocab_ur) for a in azolar]
    for h in hisoblar:
        talaba_holati(h, davr)
    return hisoblar, tuz, kurs_ur, test_ur, testlar


def guruh_matritsasi(guruh, davr, bolim="all", holat="all", q=""):
    """A-2 javobi (TZ 5.4). So‘rovlar: a’zolar, daraja tuzilmasi, urinishlar, testlar, faollik, XP,
    test ochilishi — o‘quvchilar va ustunlar soniga bog‘liq emas (NFT-1)."""
    hisoblar, tuz, kurs_ur, test_ur, testlar = _guruh_hisoblari(guruh, davr)
    idlar = [h.azolik.talaba_id for h in hisoblar]
    xp = xp_yukla(idlar) if idlar else {}
    ielts_testlari = None
    if tuz.ielts_rejimi and bolim in ("all", "ielts", "ws"):  # Matn-TZ 944
        ielts_testlari = ielts_vazifa_testlari()
        ielts_ws_qosh(hisoblar, ielts_testlari, davr)
    ustunlar = _ustunlar(guruh, tuz, kurs_ur, test_ur, testlar, davr, bolim, ielts_testlari or [])
    # Matn-TZ 901: Listening trainer vazifalari Kurs rejimida «Kurs» bo‘limiga, IELTS va CEFR rejimida
    # (Matn-TZ 944, 945) «IELTS» bo‘limiga tegishli.
    if bolim in ("all", "kurs" if tuz.kurs_rejimi else "ielts"):
        ustunlar += lt_qosh(guruh, hisoblar, davr)

    q = (q or "").strip()
    talabalar = []
    for h in hisoblar:
        if holat != "all" and h.holat != holat:
            continue
        if q and not _qidiruvga_mosmi(h.talaba, q):
            continue
        talabalar.append({
            "id": h.talaba.id,
            "ism": _ism(h.talaba),
            "rasm_url": _rasm_url(h.talaba),
            "xp": xp.get(h.talaba.id) or 0,
            "oxirgi_natija": _mahalliy_sana(h.faollik.oxirgi),
            "holat": h.holat,
            "sabablar": h.sabablar,
            "kataklar": {u["id"]: _katak(u, h) for u in ustunlar},
            "jami": jami_katagi(ustunlar, h),
        })
    return {
        "guruh": {"id": guruh.id, "nomi": guruh.name, "rejim": tuz.rejim},
        "davr": davr.dict(),
        "yangilangan": _mahalliy(davr.hozir),
        "kpi": kpi(hisoblar, bolim, davr),
        "ustunlar": [{k: v for k, v in u.items() if not k.startswith("_")} for u in ustunlar],
        "talabalar": talabalar,
    }


def hammasi_paneli(guruhlar, davr, bolim="all", q=""):
    """Matn-TZ 865: «Hammasi» — doiradagi barcha guruhlar bo‘yicha KPI va «E’tibor talab»
    o‘quvchilar ro‘yxati. Har a’zolik alohida sanaladi (ikki guruhdagi o‘quvchi — ikki qator,
    har biri o‘z guruhi bilan); holat qoidalari guruh matritsasidagi bilan bir xil."""
    hammasi = []
    talabalar = []
    q = (q or "").strip()
    guruhlar = list(guruhlar)
    for guruh in guruhlar:
        hisoblar = _guruh_hisoblari(guruh, davr)[0]
        hammasi += hisoblar
        for h in hisoblar:
            if h.holat != HOLAT_ETIBOR or (q and not _qidiruvga_mosmi(h.talaba, q)):
                continue
            talabalar.append({
                "id": h.talaba.id,
                "ism": _ism(h.talaba),
                "rasm_url": _rasm_url(h.talaba),
                "guruh": {"id": guruh.id, "nomi": guruh.name},
                "oxirgi_natija": _mahalliy_sana(h.faollik.oxirgi),
                "sabablar": h.sabablar,
            })
    talabalar.sort(key=lambda r: (r["ism"].casefold(), r["guruh"]["nomi"].casefold(), r["guruh"]["id"]))
    return {
        "davr": davr.dict(),
        "yangilangan": _mahalliy(davr.hozir),
        "guruhlar_soni": len(guruhlar),
        "kpi": kpi(hammasi, bolim, davr),
        "talabalar": talabalar,
    }


# ── Matn-TZ 900: talabaning o‘z matritsasi (bosh sahifa) ─────────────


def _havola(ustun, h, tuz):
    """Katakdagi birinchi bajarilmagan vazifa: `{"tugun": id, "mashq": id}` (Unit / Unit testi —
    ro‘yxatdagi birinchi 1-urinishsiz mashq), `{"tugun": id}` (Vocabulary) yoki `{"toplam", "n"}`
    (Listening trainer vazifasi, Matn-TZ 901) yoki `{"test", "bolim"}` (IELTS testi, Matn-TZ 944).
    Hammasi bajarilgan — None."""
    if ustun["tur"] in ("unit", "unit_test"):
        natijalar = h.kitob if ustun["tur"] == "unit" else h.unit_test
        for m in ustun["_elementlar"]:
            n = natijalar.get(m)
            if n is None or n.birinchi is None:
                return {"tugun": tuz.mashq_tugunlari[m], "mashq": m}
        return None
    if ustun["tur"] == "vocab":
        n = h.vocab.get(ustun["_tugun"])
        return {"tugun": ustun["_tugun"]} if n is None or n.birinchi is None else None
    if ustun["tur"] == "lt":  # Matn-TZ 901: Listening trainer darsi (`/listening-trainer?toplam=&n=`)
        n = h.lt.get(ustun["_vazifa"])
        return {"toplam": ustun["toplam"], "n": ustun["n"]} if n is None or n.birinchi is None else None
    if ustun["tur"] == "test":  # Matn-TZ 944: «IELTS testlari»da shu test (`/ielts-boshqarish?bolim=&test=`)
        n = h.ielts.get(ustun["_test"])
        return {"test": ustun["_test"], "bolim": ustun["bolim"]} if n is None or n.birinchi is None else None
    if ustun["tur"] == "ws":
        return None if h.ws.get(ustun["_test"]) else {"test": ustun["_test"], "bolim": ustun["bolim"]}
    return None


def talaba_oz_matritsasi(guruh, azolik, davr):
    """Matn-TZ 900: guruh matritsasining shu o‘quvchiga tegishli qatori — o‘qituvchi panelidagi
    kataklar bilan bir xil qoidalar. Ustunlar faqat o‘quvchining o‘zidan (Unit testi — guruhga
    ochilgan yoki o‘zi yechgan; IELTS — «Cambridge» va «IELTS CDI full mock» testlari, Matn-TZ 944).
    Har katakda `havola` (birinchi
    bajarilmagan vazifa) va `qulflangan` (Unit hali ochilmagan — saytdagi qulf qoidasi)."""
    talaba = azolik.talaba
    t = talaba.id
    tuz = daraja_tuzilmasi(guruh.daraja_id)
    # Qulf uchun savolsiz mashqlar ham kerak — shuning uchun Unit’ning hamma mashqlari.
    kurs_ur = kurs_urinishlari([t], tuz.mashq_idlari) if tuz.kurs_rejimi else {}
    test_ur, testlar = test_urinishlari([t], davr)
    vocab_ur = vocab_urinishlari([t], list(tuz.vocab_sozlar), davr) if tuz.kurs_rejimi else {}
    h = talaba_hisobi(azolik, tuz, kurs_ur, test_ur, {}, davr, vocab_ur)
    ielts_testlari = []
    if tuz.ielts_rejimi:  # Matn-TZ 944
        ielts_testlari = ielts_vazifa_testlari()
        ielts_ws_qosh([h], ielts_testlari, davr)
    ustunlar = (_ustunlar(guruh, tuz, kurs_ur, test_ur, testlar, davr, "all", ielts_testlari)
                + lt_qosh(guruh, [h], davr))
    qulflar = {}
    if tuz.kurs_rejimi:
        qulflar = unit_qulflari(
            [(t, talaba.role, talaba.is_superuser)],
            [(u["id"], u["tartib"]) for u in tuz.unitlar],
            tuz.unit_mashqlari,
            _oxirgi_urinishlar(kurs_ur),
            boshlanish_tartiblari([t], guruh.daraja_id),
        )
    kataklar = {}
    for u in ustunlar:
        qulf = bool(u.get("unit_id")) and qulflar.get((t, u["unit_id"]), False)
        havola = None if qulf else _havola(u, h, tuz)
        if havola and u["tur"] == "unit_test" and _talabaga_test_yopiqmi(
                talaba, KursTugun.objects.only("id", "kalit").get(pk=tuz.tests_tugunlari[u["unit_id"]])):
            # Yopiq Unit testi (guruhga ochilmagan yoki ochilgandan beri yechib bo‘lingan) Kurslar
            # daraxtida ko‘rinmaydi — havola talabani hech qayerga olib bormasdi (sayt qoidasi).
            havola = None
        kataklar[u["id"]] = {**_katak(u, h), "qulflangan": qulf, "havola": havola}
    return {
        "guruh": {"id": guruh.id, "nomi": guruh.name, "rejim": tuz.rejim},
        "ustunlar": [{k: v for k, v in u.items() if not k.startswith("_")} for u in ustunlar],
        "kataklar": kataklar,
        "jami": jami_katagi(ustunlar, h),
    }


# ── A-3: o‘quvchi kartasi ────────────────────────────────────────────


def _tarix_qatori(tur, nomi, u, urinish, **qoshimcha):
    return {"tur": tur, "nomi": nomi, "sana": _mahalliy(u.vaqt), "ball": u.ball, "jami": u.jami,
            "urinish": urinish, "bosh": u.bosh, **qoshimcha, "_vaqt": u.vaqt, "_id": u.id}


def talaba_kartasi(guruh, azolik, davr):
    """A-3 javobi (FT-2.6). Vazifalar (PR-3) va izohlar (PR-4) hozircha bo‘sh ro‘yxat."""
    talaba = azolik.talaba
    t = talaba.id
    tuz = daraja_tuzilmasi(guruh.daraja_id)

    # Kurs: o‘quvchining HAMMA darajadagi urinishlari, vaqt chegarasisiz — matritsa, qulf, faollik
    # va tarix shu bitta ro‘yxatdan.
    kurs_ur = defaultdict(list)
    qs = (
        KursMashqYechim.objects.filter(talaba_id=t).annotate(_javob=BOSH_TEKSHIRUV)
        .order_by("created_at", "id").values_list("mashq_id", "ball", "jami", "created_at", "id", "_javob")
    )
    for m, ball, jami, vaqt, pk, javob in qs:
        kurs_ur[(t, m)].append(Urinish(vaqt, pk, ball, jami, bosh_urinishmi(ball, javob)))
    test_ur, testlar = test_urinishlari([t], davr)
    ws = {
        "writing": list(WritingTekshiruv.objects.filter(
            talaba_id=t, holat=WritingTekshiruv.Holat.TAYYOR, created_at__lt=davr.oxiri)
            .order_by("created_at", "id").values_list("id", "created_at", "overall_band", "task_type")),
        "speaking": list(SpeakingTekshiruv.objects.filter(
            talaba_id=t, holat=SpeakingTekshiruv.Holat.TAYYOR, created_at__lt=davr.oxiri)
            .order_by("created_at", "id").values_list("id", "created_at", "overall_band", "part_type")),
    }

    faollik = Faollik()
    for ur in kurs_ur.values():
        for u in ur:
            if not u.bosh:
                faollik.qosh("kurs", u.vaqt, davr)
    for ur in test_ur.values():
        for u in ur:
            if not u.bosh:
                faollik.qosh("ielts", u.vaqt, davr)
    for qatorlar in ws.values():
        for _, vaqt, _, _ in qatorlar:
            faollik.qosh("ws", vaqt, davr)

    h = talaba_hisobi(azolik, tuz, kurs_ur, test_ur, {t: faollik}, davr)
    talaba_holati(h, davr)
    ort, bosh = ortacha([h], "all", davr)

    # Unit qulfi — sayt qoidasi, hozirgi holat (BR-11.2).
    qulflar = {}
    if tuz.kurs_rejimi:
        daraja_mashqlari = set(tuz.mashq_idlari)
        qulflar = unit_qulflari(
            [(t, talaba.role, talaba.is_superuser)],
            [(u["id"], u["tartib"]) for u in tuz.unitlar],
            tuz.unit_mashqlari,
            _oxirgi_urinishlar({k: v for k, v in kurs_ur.items() if k[1] in daraja_mashqlari}),
            boshlanish_tartiblari([t], guruh.daraja_id),
        )
    unitlar = []
    boshlanmagan = 0 if tuz.kurs_rejimi else None
    for u in tuz.unitlar:
        elementlar = tuz.kitob_elementlari[u["id"]]
        katak = unit_katagi(elementlar, h.kitob)
        ochiq = not qulflar.get((t, u["id"]), False)
        if ochiq:
            boshlanmagan += katak["jami"] - katak["bajarilgan"]
        unitlar.append({"id": u["id"], "nomi": u["nomi"], **{k: katak[k] for k in (
            "holat", "togri", "eng_yaxshi", "bajarilgan", "jami", "chala", "bosh_elementlar")},
            "unit_qulfi_ochiq": ochiq})

    # Tarix: davrdagi yuborishlar, yangisi yuqorida (FT-2.6.4). Urinish raqami — shu elementga
    # hamma vaqtdagi yuborishlar ichida (bo‘shi ham).
    tarix = []
    davr_mashqlari = {m for (_, m), ur in kurs_ur.items() if any(davr.ichida(u.vaqt) for u in ur)}
    nomlar = {}
    if davr_mashqlari:
        for mid, tartib, tugun_nomi, ota_nomi in KursMashq.objects.filter(id__in=davr_mashqlari).values_list(
                "id", "tartib", "tugun__nomi", "tugun__parent__nomi"):
            nomlar[mid] = ", ".join(x for x in (ota_nomi, tugun_nomi, f"Mashq #{tartib}") if x)
    for (_, m), ur in kurs_ur.items():
        for i, u in enumerate(ur, start=1):
            if davr.ichida(u.vaqt):
                tarix.append(_tarix_qatori("kurs", nomlar.get(m, ""), u, i))
    for (_, test_id), ur in test_ur.items():
        for i, u in enumerate(ur, start=1):
            if davr.ichida(u.vaqt):
                nomi, bolim = testlar[test_id]
                tarix.append(_tarix_qatori("test", nomi, u, i, bolim=bolim, band=_band(u)))
    sozlar = defaultdict(list)
    for pk, tugun_id, unit_nomi, ball, jami, vaqt in (
            KursSozYechim.objects.filter(talaba_id=t, created_at__lt=davr.oxiri).order_by("created_at", "id")
            .values_list("id", "tugun_id", "tugun__parent__nomi", "ball", "jami", "created_at")):
        sozlar[tugun_id].append((pk, unit_nomi, ball, jami, vaqt))
    for qatorlar in sozlar.values():
        for i, (pk, unit_nomi, ball, jami, vaqt) in enumerate(qatorlar, start=1):
            if davr.ichida(vaqt):
                # Vocabulary’da javoblar saqlanmaydi — bo‘shligini aniqlab bo‘lmaydi (TQ-9).
                u = Urinish(vaqt, pk, ball, jami, None)
                tarix.append(_tarix_qatori("vocabulary", ", ".join(x for x in (unit_nomi, "Vocabulary") if x), u, i))
    for tur, qatorlar in ws.items():
        for i, (pk, vaqt, band, turi) in enumerate(qatorlar, start=1):
            if davr.ichida(vaqt):
                tarix.append({"tur": tur, "nomi": tur.capitalize() + (f" {turi}" if turi else ""),
                              "sana": _mahalliy(vaqt), "ball": None, "jami": None, "urinish": i, "bosh": False,
                              "band": band, "_vaqt": vaqt, "_id": pk})
    tarix.sort(key=lambda r: (r["_vaqt"], r["_id"]), reverse=True)
    for r in tarix:
        del r["_vaqt"], r["_id"]

    return {
        "talaba": {
            "id": t, "ism": _ism(talaba), "rasm_url": _rasm_url(talaba),
            "xp": xp_yukla([t]).get(t) or 0,
            "badgelar": list(TalabaBadge.objects.filter(talaba_id=t).order_by("created_at", "id")
                             .values_list("kod", flat=True)),
        },
        "guruh": {"id": guruh.id, "nomi": guruh.name, "rejim": tuz.rejim},
        "davr": davr.dict(),
        "statistika": {
            "ortacha": ort,
            "oxirgi_natija": _mahalliy_sana(faollik.oxirgi),
            "oxirgi_faollik": _mahalliy(talaba.oxirgi_faollik),
            "bosh": bosh,
            "boshlanmagan": boshlanmagan,
        },
        "holat": h.holat,
        "sabablar": h.sabablar,
        "tarix": tarix,
        "unitlar": unitlar,
        "vazifalar": [],
        "izohlar": [],
    }
