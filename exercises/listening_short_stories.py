"""Listening trainer — «Short Stories» diktanti (2026-12-14).

289 ta dars (dailydictation.com «Short Stories», kontentdan foydalanishga
ruxsat olingan), har darsda butun hikoyaning bitta audiosi va qismlarga
bo'lingan matni (har qismning audiodagi `bosh`/`oxir` vaqti bilan).

Ma'lumot qayerda:
  * Matnlar — repozitoriyda, frontend ichida (`SHORT_STORIES_PAPKA`):
    `index.json` (ro'yxat) va `darslar/NNNN.json` (har dars). Frontend
    ularni `import.meta.glob` orqali alohida bo'laklar (chunk) qilib, faqat
    kerak bo'lganda yuklaydi — asosiy JS bundle'ga tushmaydi. Yozuvchi:
    `manage.py listening_short_stories_import`.
  * Audio — `default_storage`da (`audio_kaliti(n)`; prod'da yopiq R2,
    lokalda disk). Yuklovchi: `manage.py listening_short_stories_audio`.
    Talabaga faqat `ListeningAudioView` (autentifikatsiyalangan
    endpoint) orqali beriladi — `.url` ishlatilmaydi (settings.py, B3.2).

Bo'lim hozirgi Listening trainer kabi ishlaydi. Matn-TZ 901 dan beri dars
tugatilganda natija saqlanadi (`listening_vazifalar.py`).

2026-12-16: shu sxema bo'yicha yana uch to'plam (`TOPLAMLAR`) — dailydictation
«Conversations» (100), «Spelling names» (6), «Numbers» (9). Har biri o'z
papkasida (`frontend/src/listeningToplamlar/<to'plam>/`) va o'z audio kalitida
(`listening/<to'plam>/NNNN.mp3`). Short Stories'ning papkasi, kaliti va URL'i
o'zgarmagan.
"""

import json
import math
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

DARSLAR_SONI = 289
DARAJALAR = ("A1", "A2", "B1", "B2", "C1")

# Frontend shu papkadan o'qiydi (frontend/src/listeningShortStories.js).
SHORT_STORIES_PAPKA = Path(settings.BASE_DIR) / "frontend" / "src" / "shortStories"
_TOPLAMLAR_PAPKA = Path(settings.BASE_DIR) / "frontend" / "src" / "listeningToplamlar"

# To'plam -> darslar soni va matnlar papkasi (frontend/src/listeningToplamlar.js
# bilan bir xil ro'yxat). Kalit URL'da va audio kalitida ishlatiladi.
TOPLAMLAR = {
    "short-stories": {"soni": DARSLAR_SONI, "papka": SHORT_STORIES_PAPKA},
    "conversations": {"soni": 100, "papka": _TOPLAMLAR_PAPKA / "conversations"},
    "spelling-names": {"soni": 6, "papka": _TOPLAMLAR_PAPKA / "spelling-names"},
    "numbers": {"soni": 9, "papka": _TOPLAMLAR_PAPKA / "numbers"},
}
STANDART_TOPLAM = "short-stories"

# Ma'lumot tayyorlash invarianti: qo'shni qismlar 0.05 s gacha ustma-ust
# tushishi mumkin; vaqtlar 2 xonagacha yaxlitlangani uchun davomiylikka
# ham shuncha joy qoldiriladi.
USTMA_UST_CHEGARA = 0.05


def audio_kaliti(n, toplam=STANDART_TOPLAM):
    """Saqlash joyidagi kalit: `listening/short-stories/0001.mp3`,
    `listening/numbers/0003.mp3`."""
    return f"listening/{toplam}/{n:04d}.mp3"


def mp3_mi(bosh):
    """Fayl boshidagi baytlar MP3'ga o'xshaydimi: ID3 teg yoki MPEG
    audio freym sinxroni (11 ta 1-bit: `FF Ex`)."""
    if bosh[:3] == b"ID3":
        return True
    return len(bosh) >= 2 and bosh[0] == 0xFF and (bosh[1] & 0xE0) == 0xE0


def audio_faylni_saqla(n, toplam, fayl, *, almashtir=False):
    """Bitta dars audiosini `audio_kaliti(n, toplam)` kaliti bilan
    `default_storage`ga yozadi (2026-12-16: buyruq va «Yuklash» endpointi
    uchun umumiy). `fayl` — o'qiladigan, `seek` qilinadigan binar obyekt.

    Qaytaradi: "yuklandi" yoki "otkazildi" (bori bor va `almashtir`
    o'chiq). Xatoda `ValueError` yoki saqlash joyining xatosi ko'tariladi.

    Bor faylni almashtirishda eski fayl yangisi tekshiruvdan (bo'sh emas)
    o'tgandan KEYIN o'chiriladi: `file_overwrite=False` (R2) va
    FileSystemStorage bor nomga yangi nom (`_abc123` qo'shimchasi)
    yasaydi, shuning uchun saqlashdan oldin o'chirish shart."""
    kalit = audio_kaliti(n, toplam)
    bor = default_storage.exists(kalit)
    if bor and not almashtir:
        return "otkazildi"
    fayl.seek(0, 2)
    hajm = fayl.tell()
    fayl.seek(0)
    if hajm == 0:
        raise ValueError("fayl bo'sh")
    if bor:
        default_storage.delete(kalit)
    saqlangan = default_storage.save(kalit, File(fayl, name=f"{n:04d}.mp3"))
    if saqlangan != kalit:
        default_storage.delete(saqlangan)
        raise ValueError(f"kutilmagan kalit bilan saqlandi: {saqlangan}")
    return "yuklandi"


class ListeningAudioView(APIView):
    """Dars audiosi — autentifikatsiyalangan stream (MashqAudioView bilan
    bir xil usul: `FileResponse` faylni bo'laklab o'qiydi, R2'da esa
    `max_memory_size` tufayli katta fayl RAM'ga emas, diskka tushadi).

    Ruxsat Listening trainer sahifasi bilan bir xil: sahifa har qanday
    tizimga kirgan foydalanuvchiga ochiq («ko'rinadigan panellar» faqat
    menyuni toraytiradi, backend ruxsatiga ta'sir qilmaydi).

    `Cache-Control: private` — bir darsni qayta ochganda brauzer audioni
    o'z keshidan oladi, umumiy (proxy/CDN) keshlarga esa tushmaydi."""

    permission_classes = [IsAuthenticated]

    def get(self, request, n, toplam=STANDART_TOPLAM):
        sozlama = TOPLAMLAR.get(toplam)
        if sozlama is None or not 1 <= n <= sozlama["soni"]:
            raise Http404
        kalit = audio_kaliti(n, toplam)
        if not default_storage.exists(kalit):
            raise Http404
        javob = FileResponse(default_storage.open(kalit, "rb"), content_type="audio/mpeg")
        javob["Content-Disposition"] = "inline"
        javob["Cache-Control"] = "private, max-age=604800"
        return javob


# ── Import (matnlar) uchun tekshiruv ──────────────────────────────────


class MalumotXatosi(Exception):
    """Manba ma'lumoti formatga mos emas — xabar aniq qaysi fayl/qism
    ekanini aytadi."""


def _son(qiymat):
    return isinstance(qiymat, (int, float)) and not isinstance(qiymat, bool) and math.isfinite(qiymat)


def _json_oqi(yol):
    try:
        return json.loads(Path(yol).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise MalumotXatosi(f"{yol}: fayl topilmadi")
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise MalumotXatosi(f"{yol}: JSON o'qilmadi ({e})")


def _index_yozuvini_tekshir(i, yozuv, soni):
    joy = f"index.json[{i}]"
    if not isinstance(yozuv, dict):
        raise MalumotXatosi(f"{joy}: obyekt bo'lishi kerak")
    n = yozuv.get("n")
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= soni:
        raise MalumotXatosi(f"{joy}: `n` 1..{soni} oralig'idagi butun son bo'lishi kerak ({n!r})")
    joy = f"index.json (n={n})"
    nom = yozuv.get("nom")
    if not isinstance(nom, str) or not nom.strip():
        raise MalumotXatosi(f"{joy}: `nom` bo'sh")
    daraja = yozuv.get("daraja")
    if daraja is not None and daraja not in DARAJALAR:
        raise MalumotXatosi(f"{joy}: `daraja` {'|'.join(DARAJALAR)} yoki null bo'lishi kerak ({daraja!r})")
    bolim = yozuv.get("bolim")
    if bolim is not None and (not isinstance(bolim, int) or isinstance(bolim, bool) or bolim < 1):
        raise MalumotXatosi(f"{joy}: `bolim` musbat butun son yoki null bo'lishi kerak ({bolim!r})")
    qsoni = yozuv.get("qismlar_soni")
    if not isinstance(qsoni, int) or isinstance(qsoni, bool) or qsoni < 1:
        raise MalumotXatosi(f"{joy}: `qismlar_soni` musbat butun son bo'lishi kerak ({qsoni!r})")
    return n


def _darsni_tekshir(yol, dars, yozuv, ogohlar):
    """Dars faylini tekshiradi. Pleyer ishlamaydigan holatlar — xato;
    ma'lumot tayyorlash invariantining yumshoq buzilishi (ustma-ust qism,
    davomiylikdan oshgan `oxir`) — ogohlantirish: bunday dars baribir
    ishlaydi, ma'lumot tomonida esa u «shubhali» deb belgilangan bo'ladi."""
    n = yozuv["n"]
    joy = f"darslar/{n:04d}.json"
    if not isinstance(dars, dict):
        raise MalumotXatosi(f"{joy}: obyekt bo'lishi kerak")
    if dars.get("n") != n:
        raise MalumotXatosi(f"{joy}: `n` {dars.get('n')!r}, kutilgan {n}")
    for maydon in ("nom", "daraja"):
        if dars.get(maydon) != yozuv.get(maydon):
            raise MalumotXatosi(
                f"{joy}: `{maydon}` index.json bilan mos emas ({dars.get(maydon)!r} != {yozuv.get(maydon)!r})"
            )
    davomiylik = dars.get("davomiylik")
    if not _son(davomiylik) or davomiylik <= 0:
        raise MalumotXatosi(f"{joy}: `davomiylik` musbat son bo'lishi kerak ({davomiylik!r})")
    qismlar = dars.get("qismlar")
    if not isinstance(qismlar, list) or not qismlar:
        raise MalumotXatosi(f"{joy}: `qismlar` bo'sh bo'lmagan ro'yxat bo'lishi kerak")
    if len(qismlar) != yozuv["qismlar_soni"]:
        raise MalumotXatosi(
            f"{joy}: qismlar soni {len(qismlar)}, index.json'da {yozuv['qismlar_soni']}"
        )
    natija = []
    oldingi = None
    for i, q in enumerate(qismlar, start=1):
        qjoy = f"{joy}, {i}-qism"
        if not isinstance(q, dict):
            raise MalumotXatosi(f"{qjoy}: obyekt bo'lishi kerak")
        matn = q.get("matn")
        if not isinstance(matn, str) or not matn.strip():
            raise MalumotXatosi(f"{qjoy}: matn bo'sh")
        bosh, oxir = q.get("bosh"), q.get("oxir")
        if not _son(bosh) or not _son(oxir):
            raise MalumotXatosi(f"{qjoy}: `bosh`/`oxir` son bo'lishi kerak ({bosh!r}, {oxir!r})")
        if bosh < 0:
            raise MalumotXatosi(f"{qjoy}: `bosh` manfiy ({bosh})")
        if not bosh < oxir:
            raise MalumotXatosi(f"{qjoy}: `bosh` < `oxir` bo'lishi kerak ({bosh} >= {oxir})")
        if oldingi is not None:
            if bosh <= oldingi["bosh"]:
                raise MalumotXatosi(
                    f"{qjoy}: tartib buzilgan — `bosh` ({bosh}) oldingi qismnikidan ({oldingi['bosh']}) katta emas"
                )
            if oldingi["oxir"] > bosh + USTMA_UST_CHEGARA:
                ogohlar.append(f"{qjoy}: oldingi qism bilan ustma-ust ({oldingi['oxir']} > {bosh})")
        if oxir > davomiylik + USTMA_UST_CHEGARA:
            ogohlar.append(f"{qjoy}: `oxir` ({oxir}) davomiylikdan ({davomiylik}) katta")
        oldingi = {"matn": matn.strip(), "bosh": bosh, "oxir": oxir}
        natija.append(oldingi)
    return natija


def malumotni_tayyorla(manba, *, qisman=False, toplam=STANDART_TOPLAM):
    """`manba` (Dailydictation\\natija) papkasini tekshiradi va frontend
    uchun ma'lumotni qaytaradi: `(index, {n: dars}, ogohlar)`.

    `qisman=False` (standart) bo'lsa to'plamning barcha darslari (Short
    Stories'da 1..289) bo'lishi shart — chala ma'lumot tasodifan
    repozitoriyga tushmasin."""
    soni = TOPLAMLAR[toplam]["soni"]
    manba = Path(manba)
    index_xom = _json_oqi(manba / "index.json")
    if not isinstance(index_xom, list) or not index_xom:
        raise MalumotXatosi("index.json: bo'sh bo'lmagan ro'yxat bo'lishi kerak")

    ogohlar = []
    index = []
    darslar = {}
    oldingi_n = 0
    for i, yozuv in enumerate(index_xom):
        n = _index_yozuvini_tekshir(i, yozuv, soni)
        if n <= oldingi_n:
            raise MalumotXatosi(f"index.json: tartib buzilgan yoki takror — n={n} n={oldingi_n}dan keyin keldi")
        oldingi_n = n
        dars_yoli = manba / "darslar" / f"{n:04d}.json"
        qismlar = _darsni_tekshir(dars_yoli, _json_oqi(dars_yoli), yozuv, ogohlar)
        index.append({
            "n": n,
            "nom": yozuv["nom"].strip(),
            "daraja": yozuv["daraja"],
            "bolim": yozuv["bolim"],
            "qismlar_soni": len(qismlar),
        })
        darslar[n] = {"n": n, "nom": yozuv["nom"].strip(), "daraja": yozuv["daraja"], "qismlar": qismlar}

    if not qisman:
        yetishmaydi = sorted(set(range(1, soni + 1)) - set(darslar))
        if yetishmaydi:
            korinish = ", ".join(map(str, yetishmaydi[:20])) + (" ..." if len(yetishmaydi) > 20 else "")
            raise MalumotXatosi(
                f"index.json: {len(yetishmaydi)} ta dars yetishmaydi ({korinish}). "
                f"Chala ma'lumotni ataylab kiritish uchun --qisman."
            )
    return index, darslar, ogohlar


def json_matn(qiymat):
    """Barqaror (idempotent) JSON: kalitlar tartibi o'zgarmaydi, oxirida
    yangi qator — qayta yurgizilganda fayl bayt-ma-bayt bir xil chiqadi."""
    return json.dumps(qiymat, ensure_ascii=False, indent=1) + "\n"
