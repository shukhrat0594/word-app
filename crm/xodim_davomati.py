"""Xodimlar davomati: QR-kod + geolokatsiya (Matn-TZ 797, «O'quv markazi CRM davomat moduli»).

Ish tartibi (TZ 2-bo'lim):
  1. Filial kirishida statik QR: `/attendance/scan?branch_id=<id>&token=<qr_token>`.
  2. Sahifa (LMS frontend, `pages/DavomatSkan.jsx`) PIN va GPS oladi va shu yerdagi
     `SkanView`ga yuboradi: filial, token, PIN, koordinata, aniqlik, qurilma kaliti.
  3. Server tekshiradi: QR kaliti → PIN egasi (xodim) → qurilma → GPS (Haversine, radius, aniqlik)
     yoki filial Wi-Fi IP zaxirasi → kelish/ketish. Vaqt — FAQAT server vaqti.
  4. Har urinish (rad etilgani ham) `DavomatUrinishi` jurnaliga yoziladi.

Matn-TZ 822 (yangilangan PDF):
  * Xodim CRM'ga KIRMAYDI: QR ochilganda faqat 4 xonali shaxsiy PIN teriladi, server PIN
    egasini topadi (`XodimDavomatPin`). Noto'g'ri PIN — `invalid_pin`; telefon/IP bo'yicha
    ko'p noto'g'ri urinish vaqtincha bloklanadi (4 xonani terib topib bo'lmasin).
  * QR bir filialniki, GPS esa boshqa filial hududida — `branch_mismatch`, qabul qilinmaydi.
  * Xodim o'z filialida emas, boshqa filialda belgi qo'ysa — qabul qilinadi, yozuvga
    `boshqa_filial` belgisi va avtomatik izoh (`filial_izoh`) yoziladi.

Matn-TZ 834 (TZ-1, PIN'ni terib topishdan himoya):
  * Biriktirilgan telefon — o'z kaliti bo'yicha cheklov (15 daqiqada 5), IP bloki ta'sir qilmaydi.
  * Notanish telefon (kalit yo'q ham) — IP bo'yicha cheklov (15 daqiqada 10, sutkada 30), kalit
    PIN'dan oldin tekshiriladi, rad javoblari bir xil (PIN to'g'riligi oshkor bo'lmaydi).
  * Yangi telefon faqat admin PIN bergan / «Qurilmani uzish»dan keyin 24 soat ichida biriktiriladi.
  * Ogohlantirishlar: bir xodim (yoki IP) + bir sabab — 15 daqiqada bitta.
  * IP to'g'ri aniqlanishi uchun serverda `NUM_PROXIES` qo'yilishi SHART (`.env.example`).

Qo'lda belgilanadigan `XodimDavomat` (keldi/kelmadi jadvali) bunga tegilmagan — u alohida.
"""

import calendar
import csv
import hashlib
import hmac
import ipaddress
import math
import re
import secrets
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from io import StringIO
from urllib.parse import quote

from django.conf import settings
from django.core import signing
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from openpyxl import Workbook
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle
from rest_framework.views import APIView

from accounts.models import Bildirishnoma, User
from audit.models import FaoliyatYozuvi
from audit.utils import logla

from .boshqaruv import _ism, _xodimlar_qs
from .eksport import _varaq_yoz, javob_qil
from .filial import filial_korinadimi, xodim_korinadimi
from .models import DavomatUrinishi, Filial, XodimDavomatPin, XodimIshJadvali, XodimKelishi, XodimQurilmasi
from .permissions import CrmRuxsati, CrmView, FaqatOwner
from .qrkod import qr_svg
from .ruxsatlar import _lavozim
from .views import _ruxsatsiz, _sana, _xato

QAYTA_BELGI_ORALIGI = timedelta(minutes=5)  # TZ 2.6: check-out oxirgi belgidan kamida 5 daqiqa keyin
YER_RADIUSI_M = 6371008.8
GPS_XABARI = "Davomatdan o'tish uchun telefon joylashuvini (GPS) yoqing va brauzerga ruxsat bering"
# Noto'g'ri PIN cheklovi: 4 xona = 10 000 variant, terib topib bo'lmasin.
# Matn-TZ 834 (TZ-1): biriktirilgan va notanish telefon alohida cheklanadi.
PIN_ORALIQ = timedelta(minutes=15)
PIN_QURILMA_CHEGARA = 5  # biriktirilgan telefon: o'z kaliti bo'yicha 15 daqiqada (IP bloki unga ta'sir qilmaydi)
PIN_IP_CHEGARA = 10  # notanish telefonlar: bitta IP'dan 15 daqiqada (kalitni almashtirish hisobni nolga tushirmaydi)
PIN_IP_SUTKA_CHEGARA = 30  # notanish telefonlar: bitta IP'dan sutkada
BIRIKTIRISH_OYNASI = timedelta(hours=24)  # admin PIN bergan / «Qurilmani uzish»dan keyin
OGOHLANTIRISH_ORALIGI = timedelta(minutes=15)  # bir xodim + bir sabab — ko'pi bilan bitta bildirishnoma
# Notanish telefonda noto'g'ri PIN va «PIN to'g'ri, lekin telefon boshqaga biriktirilgan / oyna
# yopiq» tashqaridan farqlanmaydi — bir xil sabab, matn va status. Farq faqat jurnalda.
NOTANISH_RAD_MATNI = ("PIN-kod noto'g'ri yoki bu telefon sizga biriktirilmagan. PIN-kodni tekshirib qayta "
                      "tering; telefon almashgan bo'lsa — administratorga murojaat qiling.")
# IP cheklovi sanaydigan rad sabablari (notanish telefondan, PIN/qurilma bosqichida).
_NOTANISH_SABABLAR = ("invalid_pin", "device_mismatch", "bind_window_closed", "no_device")
SABAB_KALITI_MUDDATI = 12 * 3600  # PIN bilan belgi qo'ygach, sabab yozish uchun kalit (soniya)
_PIN_QOLIPI = re.compile(r"^\d{4}$")
R = DavomatUrinishi.RadSababi
H = XodimKelishi.Holat


# ── Yordamchi hisoblar ───────────────────────────────────────────────


def masofa_m(lat1, lng1, lat2, lng2):
    """Ikki nuqta orasidagi masofa, metrda (Haversine formulasi, TZ 2.5)."""
    f1, f2 = math.radians(float(lat1)), math.radians(float(lat2))
    df = f2 - f1
    dl = math.radians(float(lng2) - float(lng1))
    a = math.sin(df / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(dl / 2) ** 2
    return 2 * YER_RADIUSI_M * math.asin(min(1.0, math.sqrt(a)))


def ip_mosmi(ip, royxat):
    """IP filialning Wi-Fi ro'yxatidami. Ro'yxatda alohida IP ham, tarmoq ham
    (`84.54.70.0/24`) bo'lishi mumkin; noto'g'ri yozuv shunchaki o'tkazib yuboriladi."""
    if not ip or not royxat:
        return False
    try:
        manzil = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for yozuv in royxat:
        try:
            if manzil in ipaddress.ip_network(str(yozuv).strip(), strict=False):
                return True
        except ValueError:
            continue
    return False


def ip_royxatini_tozala(qiymat):
    """Admin kiritgan IP ro'yxati (vergul/qator bilan matn yoki ro'yxat) -> toza ro'yxat.
    Noto'g'ri yozuv bo'lsa ValueError."""
    if isinstance(qiymat, str):
        qismlar = qiymat.replace(",", "\n").split()
    elif isinstance(qiymat, (list, tuple)):
        qismlar = [str(x).strip() for x in qiymat]
    elif qiymat is None:
        qismlar = []
    else:
        raise ValueError("IP ro'yxati noto'g'ri")
    natija = []
    for q in qismlar:
        if not q:
            continue
        try:
            ipaddress.ip_network(q, strict=False)
        except ValueError:
            raise ValueError(f"Noto'g'ri IP-manzil: {q}")
        if q not in natija:
            natija.append(q)
    return natija


def _son(qiymat, chegara=None, musbat=False):
    """So'rovdagi raqam -> Decimal yoki None (bo'sh, matn, NaN, chegaradan tashqari)."""
    if qiymat in (None, ""):
        return None
    try:
        d = Decimal(str(qiymat))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not d.is_finite():
        return None
    if chegara is not None and abs(d) > chegara:
        return None
    if musbat and d < 0:
        return None
    return d


def qurilma_hash(token):
    return hashlib.sha256(str(token).encode()).hexdigest()


def pin_hash(pin):
    """4 xonali PIN -> HMAC-SHA256 (kalit — SECRET_KEY). Bir xil PIN — bir xil xesh,
    shuning uchun egasini xesh bo'yicha topamiz va takrorlanmasligini baza tekshiradi."""
    return hmac.new(settings.SECRET_KEY.encode(), f"xodim-davomat-pin:{pin}".encode(), hashlib.sha256).hexdigest()


def pin_tozami(pin):
    return isinstance(pin, str) and bool(_PIN_QOLIPI.match(pin))


def uy_filiallari(xodim, sana):
    """Xodim biriktirilgan asosiy filial(lar): shu kungi ish grafigidagi filial, bo'lmasa —
    xodim profilidagi filiallar. Hech biri bo'lmasa — bo'sh (boshqa filial aniqlanmaydi)."""
    jadval = jadval_ol(xodim.id, sana)
    if jadval and jadval.filial_id:
        return {jadval.filial_id}
    profil = getattr(xodim, "crm_xodim", None)
    if profil is None:
        return set()
    return set(profil.filiallar.values_list("id", flat=True))


def _filial_nomlari(idlar):
    return ", ".join(Filial.objects.filter(id__in=idlar).order_by("nomi").values_list("nomi", flat=True)) or "—"


def hms(soniya):
    """Soniya -> «soat:daqiqa:soniya» (TZ 5: masalan 00:02:14)."""
    soniya = int(soniya or 0)
    return f"{soniya // 3600:02d}:{soniya % 3600 // 60:02d}:{soniya % 60:02d}"


def _mahalliy(vaqt):
    return timezone.localtime(vaqt).strftime("%Y-%m-%d %H:%M:%S") if vaqt else None


def _soat(vaqt):
    return timezone.localtime(vaqt).strftime("%H:%M:%S") if vaqt else None


def jadval_ol(xodim_id, sana):
    return XodimIshJadvali.objects.filter(xodim_id=xodim_id, hafta_kuni=sana.isoweekday()).first()


def kechikishni_hisobla(yozuv, jadval=None):
    """TZ 2.7: kelgan > boshlanish — kechikish, ketgan < tugash — erta ketish (soniyada).

    Kechirimli vaqt (`kechirim_soniya`) ichida kelgan xodim kechikkan sanalmaydi; undan
    oshsa — kechikish boshlanish vaqtidan to'liq hisoblanadi. Grafigi yo'q kun — 0."""
    jadval = jadval if jadval is not None else jadval_ol(yozuv.xodim_id, yozuv.sana)
    kech = erta = 0
    if jadval:
        tz = timezone.get_current_timezone()
        bosh = timezone.make_aware(datetime.combine(yozuv.sana, jadval.boshlanish), tz)
        tug = timezone.make_aware(datetime.combine(yozuv.sana, jadval.tugash), tz)
        if tug <= bosh:  # tungi smena — ertasi kuni tugaydi
            tug += timedelta(days=1)
        if yozuv.kelgan > bosh + timedelta(seconds=jadval.kechirim_soniya):
            kech = int((yozuv.kelgan - bosh).total_seconds())
        if yozuv.ketgan and yozuv.ketgan < tug:
            erta = int((tug - yozuv.ketgan).total_seconds())
    yozuv.kechikish_soniya = kech
    yozuv.erta_ketish_soniya = erta
    if kech and erta:
        yozuv.holat = H.IKKALASI
    elif kech:
        yozuv.holat = H.KECHIKDI
    elif erta:
        yozuv.holat = H.ERTA_KETDI
    else:
        yozuv.holat = H.OZ_VAQTIDA


def korinish_holati(yozuv, bugun=None):
    """Ko'rsatiladigan holat: o'tgan kunda ketish belgilanmagan bo'lsa — `missing_checkout`."""
    bugun = bugun or timezone.localdate()
    if yozuv.ketgan is None and yozuv.sana < bugun:
        return H.KETISH_YOQ
    return yozuv.holat


def _adminlarga_ogohlantir(xodim, filial, matn, sabab="device_mismatch", sarlavha=None, obyekt=None):
    """TZ 2.3: begona qurilmadan urinish — ogohlantirish (sayt ichidagi bildirishnoma).
    Matn-TZ 828: bo'lim (havola — urinishlar jurnali) faqat owner'ga ochiq, shuning uchun
    bildirishnoma ham faqat owner'ga; administrator ocholmaydigan havola olmasin.

    Matn-TZ 834: bir obyekt (xodim yoki IP) + bir sabab bo'yicha 15 daqiqada ko'pi bilan bitta
    bildirishnoma — terib topish urinishlari owner'ni xabar bilan to'ldirmasin."""
    hozir = timezone.now()
    obyekt = obyekt or f"x{xodim.id}"
    prefiks = f"xodim-davomati:{sabab}:{obyekt}:"
    if Bildirishnoma.objects.filter(kalit__startswith=prefiks, created_at__gte=hozir - OGOHLANTIRISH_ORALIGI).exists():
        return
    qabul = User.objects.filter(is_active=True, is_superuser=True)
    Bildirishnoma.objects.bulk_create(
        [
            Bildirishnoma(
                foydalanuvchi=u,
                turi=Bildirishnoma.Turi.OGOHLANTIRISH,
                kalit=f"{prefiks}{hozir.isoformat()}"[:200],
                sarlavha=(sarlavha or f"Davomat: begona qurilma — {_ism(xodim)}")[:300],
                matn=f"{matn}\nFilial: {filial.nomi if filial else '—'}\nVaqt: {_mahalliy(hozir)}",
                havola="/crm/xodim-davomati?tab=urinishlar",
            )
            for u in qabul
        ],
        ignore_conflicts=True,
    )


class _Rad(Exception):
    """`sabab` — jurnalga yoziladi; `tashqi` — javobda ko'rsatiladigan sabab (bo'lmasa `sabab`)."""

    def __init__(self, sabab, matn, kod=400, tashqi=None):
        super().__init__(matn)
        self.sabab, self.matn, self.kod, self.tashqi = sabab, matn, kod, tashqi or sabab


# ── Xodim tomoni: QR skanerlash ──────────────────────────────────────


class _XodimView(APIView):
    """Xodimning o'zi uchun (CRM ruxsati shart emas — o'qituvchi CRM'ga kirmaydi).
    Javob hech qachon keshlanmaydi (TZ 3: No-Cache)."""

    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        if not getattr(settings, "CRM_YOQILGAN", False):
            raise Http404("CRM yoqilmagan")
        super().initial(request, *args, **kwargs)

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response["Pragma"] = "no-cache"
        response["Expires"] = "0"
        return response


class SkanView(_XodimView):
    """POST: {branch_id, token, pin, lat, lng, accuracy, device_token, gps_xato?}.

    Matn-TZ 822: CRM akkauntisiz — xodimni 4 xonali PIN aniqlaydi. Telefonda eski/yaroqsiz
    JWT qolgan bo'lsa ham 401 bo'lmasin — autentifikatsiya umuman o'qilmaydi."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        d = request.data
        if not isinstance(d, dict):  # Matn-TZ 834: `[]` yoki satr — 500 emas, 400
            return Response({"detail": "So'rov tanasi JSON obyekt bo'lishi kerak"}, status=400)
        jurnal = {"xodim": None, "ip": (BaseThrottle().get_ident(request) or "")[:45]}
        try:
            natija = self._tekshir(request, d, jurnal)
        except _Rad as r:
            DavomatUrinishi.objects.create(**jurnal, muvaffaqiyatli=False, rad_sababi=r.sabab)
            return Response({"natija": "rad", "sabab": r.tashqi, "detail": r.matn}, status=r.kod)
        DavomatUrinishi.objects.create(**jurnal, muvaffaqiyatli=True, amal=natija["amal"], usul=natija["usul"])
        return Response(natija)

    @staticmethod
    def _kop_urinish():
        return _Rad(R.KOP_URINISH, "PIN-kod ko'p marta noto'g'ri terildi. 15 daqiqadan keyin qayta urinib ko'ring "
                                   "yoki administratorga murojaat qiling.", kod=429)

    def _qurilma_chegarasi(self, jurnal):
        """Biriktirilgan telefon: faqat o'z kaliti bo'yicha 15 daqiqada 5 ta noto'g'ri urinish.
        IP bloki unga ta'sir qilmaydi — filial Wi-Fi'idagi halol xodimlar bloklanmasin."""
        n = DavomatUrinishi.objects.filter(
            vaqt__gte=timezone.now() - PIN_ORALIQ, notanish=False, qurilma_hash=jurnal["qurilma_hash"],
            rad_sababi__in=(R.PIN_NOTOGRI, R.BEGONA_QURILMA),
        ).count()
        if n >= PIN_QURILMA_CHEGARA:
            raise self._kop_urinish()

    def _ip_chegarasi(self, jurnal):
        """Notanish telefon (kaliti biriktirilmagan yoki umuman yo'q): IP bo'yicha 15 daqiqada 10 ta,
        sutkada 30 ta noto'g'ri urinish. Kalit hisobga kirmaydi — har so'rovda yangi kalit yuborib
        hisobni nolga tushirib bo'lmaydi. Bloklangan urinish (`too_many_pins`) sanalmaydi."""
        hozir = timezone.now()
        qs = DavomatUrinishi.objects.filter(
            vaqt__gte=hozir - timedelta(days=1), ip=jurnal["ip"], notanish=True, rad_sababi__in=_NOTANISH_SABABLAR,
        )
        if qs.filter(vaqt__gte=hozir - PIN_ORALIQ).count() >= PIN_IP_CHEGARA or qs.count() >= PIN_IP_SUTKA_CHEGARA:
            filial = jurnal.get("filial")
            _adminlarga_ogohlantir(
                None, filial,
                f"Filial {filial.nomi if filial else '—'}: PIN terib topishga urinish, IP {jurnal['ip'] or '—'}. "
                "Biriktirilmagan telefonlardan noto'g'ri urinishlar chegarasi to'ldi — bu IP vaqtincha bloklandi.",
                sabab=R.KOP_URINISH, sarlavha="Davomat: PIN terib topishga urinish", obyekt=f"ip{jurnal['ip']}",
            )
            raise self._kop_urinish()

    @staticmethod
    def _pin_egasi(d):
        """TZ 2.2: PIN bo'yicha xodimni topish (faqat faol xodim). Topilmasa — None."""
        pin = d.get("pin")
        pin = str(pin) if isinstance(pin, (str, int)) and not isinstance(pin, bool) else ""
        if not pin_tozami(pin):
            return None
        yozuv = XodimDavomatPin.objects.filter(pin_hash=pin_hash(pin)).select_related("xodim").first()
        if yozuv and _xodimlar_qs().filter(pk=yozuv.xodim_id, is_active=True).exists():
            return yozuv
        return None

    def _xodimni_aniqla(self, request, d, jurnal, h):
        """Qurilma + PIN -> (xodim, uning faol telefoni yoki None).

        Matn-TZ 834 (TZ-1): kaliti faol `XodimQurilmasi`da bor telefon — «biriktirilgan»; qolgani
        (kalit yo'q ham) — «notanish». Notanish telefonda kalit PIN'dan OLDIN tekshiriladi va
        barcha rad javoblari bir xil — javobdan PIN to'g'riligini bilib bo'lmaydi."""
        bogliq = XodimQurilmasi.objects.filter(token_hash=h, faol=True).select_related("xodim").first() if h else None
        jurnal["notanish"] = bogliq is None

        if bogliq is not None:
            self._qurilma_chegarasi(jurnal)
            pin_yozuvi = self._pin_egasi(d)
            if pin_yozuvi is None:
                raise _Rad(R.PIN_NOTOGRI, "PIN-kod noto'g'ri. Sizga berilgan 4 xonali PIN-kodni tering.")
            user = pin_yozuvi.xodim
            jurnal["xodim"] = user
            if user.id != bogliq.xodim_id:
                _adminlarga_ogohlantir(
                    user, jurnal["filial"],
                    f"{_ism(bogliq.xodim)}ga biriktirilgan telefondan {_ism(user)}ning PIN-kodi terildi (davomat rad etildi).",
                )
                raise _Rad(
                    R.BEGONA_QURILMA,
                    "Bu telefon sizga biriktirilmagan. Davomat faqat biriktirilgan telefondan qilinadi — "
                    "telefon almashgan bo'lsa, administratorga «Qurilmani uzish»ni so'rang.",
                    kod=403,
                )
            return user, bogliq

        # Notanish telefon: avval IP cheklovi, keyin kalit, keyin PIN.
        self._ip_chegarasi(jurnal)
        if not h:
            raise _Rad(R.QURILMA_YOQ, "Qurilmani aniqlab bo'lmadi. Sahifani oddiy brauzerda (Chrome/Safari) oching.")
        pin_yozuvi = self._pin_egasi(d)
        if pin_yozuvi is None:
            raise _Rad(R.PIN_NOTOGRI, NOTANISH_RAD_MATNI, tashqi=R.PIN_NOTOGRI)
        user = pin_yozuvi.xodim
        jurnal["xodim"] = user
        if XodimQurilmasi.objects.filter(xodim=user, faol=True).exists():
            _adminlarga_ogohlantir(
                user, jurnal["filial"],
                f"{_ism(user)}ning PIN-kodi unga biriktirilmagan boshqa qurilmadan terildi (davomat rad etildi).",
            )
            raise _Rad(R.BEGONA_QURILMA, NOTANISH_RAD_MATNI, tashqi=R.PIN_NOTOGRI)
        boshi = pin_yozuvi.oyna_boshi
        if boshi is None or timezone.now() > boshi + BIRIKTIRISH_OYNASI:
            _adminlarga_ogohlantir(
                user, jurnal["filial"],
                f"{_ism(user)}ning PIN-kodi yangi telefondan terildi, lekin telefon biriktirish muddati (24 soat) "
                "o'tgan — davomat rad etildi. Xodimga yangi PIN bering yoki uning sozlamasida "
                "«Yangi telefonga ruxsat (24 soat)» tugmasini bosing.",
                sabab=R.OYNA_YOPIQ, sarlavha=f"Davomat: telefon biriktirish muddati o'tgan — {_ism(user)}",
            )
            raise _Rad(R.OYNA_YOPIQ, NOTANISH_RAD_MATNI, tashqi=R.PIN_NOTOGRI)
        return user, None

    def _tekshir(self, request, d, jurnal):
        # 1. QR kaliti (eski — yangilangan — QR darhol ishlamaydi).
        try:
            filial_id = int(d.get("branch_id"))
        except (TypeError, ValueError):
            filial_id = None
        filial = Filial.objects.filter(pk=filial_id, faol=True).first() if filial_id else None
        jurnal["filial"] = filial
        token = str(d.get("token") or "")
        # Baytlar bilan: `compare_digest` lotin bo'lmagan harfli matnda TypeError (500) beradi
        # va urinish jurnalga tushmay qolardi.
        if not filial or not filial.qr_token or not hmac.compare_digest(filial.qr_token.encode(), token.encode()):
            raise _Rad(R.QR_NOTOGRI, "QR-kod yaroqsiz yoki eskirgan. Filial kirishidagi amaldagi QR-kodni skanerlang.")

        # 2–4. Qurilma kaliti va 4 xonali PIN (egasi faqat faol xodim). Xodimga bitta telefon,
        # telefonga bitta xodim; yangi telefon faqat biriktirish oynasida (Matn-TZ 834).
        qt = str(d.get("device_token") or "").strip()
        h = qurilma_hash(qt) if 16 <= len(qt) <= 200 else ""
        jurnal["qurilma_hash"] = h
        user, meniki = self._xodimni_aniqla(request, d, jurnal, h)

        # 5. GPS.
        lat, lng = _son(d.get("lat"), 90), _son(d.get("lng"), 180)
        aniqlik = _son(d.get("accuracy"), musbat=True)
        if aniqlik is not None:
            aniqlik = min(aniqlik, Decimal("99999999")).quantize(Decimal("0.01"))
        if d.get("gps_xato") or lat is None or lng is None:
            raise _Rad(R.GPS_YOQ, GPS_XABARI)
        jurnal.update(lat=lat.quantize(Decimal("1e-8")), lng=lng.quantize(Decimal("1e-8")), aniqlik_m=aniqlik)

        # 6. Masofa + aniqlik, aks holda filial Wi-Fi IP zaxirasi.
        masofa = None
        if filial.kenglik is not None and filial.uzunlik is not None:
            masofa = Decimal(str(round(masofa_m(lat, lng, filial.kenglik, filial.uzunlik), 2)))
            jurnal["masofa_m"] = masofa
        aniq_yaxshi = aniqlik is not None and aniqlik <= filial.max_aniqlik_m
        if masofa is not None and masofa <= filial.ruxsat_radius_m and aniq_yaxshi:
            usul = XodimKelishi.Usul.GPS
        elif (boshqa := self._joylashuv_filiali(filial, lat, lng, aniqlik)) is not None:
            # TZ 2.5: QR — A filialniki, GPS esa B filial hududida — qabul qilinmaydi
            # (A filial Wi-Fi IP'si mos kelsa ham: joylashuv aniq boshqa filialni ko'rsatyapti).
            raise _Rad(
                R.FILIAL_MOS_EMAS,
                f"Siz «{boshqa.nomi}» filiali hududidasiz, QR-kod esa «{filial.nomi}» filialiniki. "
                "Turgan filialingiz kirishidagi QR-kodni skanerlang.",
            )
        elif ip_mosmi(jurnal["ip"], filial.ruxsat_ip):
            usul = XodimKelishi.Usul.IP
        elif masofa is None:
            raise _Rad(R.RADIUSDAN_TASHQARI, "Filial joylashuvi hali sozlanmagan — administratorga murojaat qiling.")
        elif not aniq_yaxshi:
            raise _Rad(
                R.PAST_ANIQLIK,
                f"GPS aniqligi past ({aniqlik or '?'} m, ruxsat: {filial.max_aniqlik_m} m). "
                "Bir necha soniya kutib, qayta urinib ko'ring.",
            )
        else:
            raise _Rad(
                R.RADIUSDAN_TASHQARI,
                f"Siz filialdan {masofa:.0f} m uzoqdasiz (ruxsat etilgan: {filial.ruxsat_radius_m} m).",
            )

        # 7. Kelish / ketish — server vaqti bilan, soniya aniqligida.
        hozir = timezone.now().replace(microsecond=0)
        bugun = timezone.localtime(hozir).date()
        uy = uy_filiallari(user, bugun)
        begona_filial = bool(uy) and filial.id not in uy
        with transaction.atomic():
            yozuv = XodimKelishi.objects.select_for_update().filter(xodim=user, sana=bugun).first()
            if yozuv is None:
                yozuv = XodimKelishi(
                    xodim=user, filial=filial, sana=bugun, kelgan=hozir, usul=usul,
                    kelish_lat=jurnal["lat"], kelish_lng=jurnal["lng"], kelish_masofa=masofa,
                )
                if begona_filial:  # TZ 2.6: majburiy izoh avtomatik
                    yozuv.boshqa_filial = True
                    yozuv.filial_izoh = (f"Xodim o'z filialida ({_filial_nomlari(uy)}) emas — "
                                         f"«{filial.nomi}» filialiga borgan. Kelish: {_soat(hozir)}.")
                amal = "check_in"
            elif yozuv.ketgan is None:
                if hozir - yozuv.kelgan < QAYTA_BELGI_ORALIGI:
                    raise _Rad(R.TEZ_TAKROR, f"Kelishingiz {_soat(yozuv.kelgan)} da qayd etilgan. "
                                             "Ketishni kamida 5 daqiqadan keyin belgilash mumkin.", kod=409)
                yozuv.ketgan = hozir
                yozuv.ketish_usuli = usul
                yozuv.ketish_lat, yozuv.ketish_lng, yozuv.ketish_masofa = jurnal["lat"], jurnal["lng"], masofa
                if filial.id != yozuv.filial_id:
                    # Kelish bir filialda, ketish boshqasida — izohda qoladi.
                    if begona_filial and not yozuv.boshqa_filial:
                        yozuv.boshqa_filial = True
                        yozuv.filial_izoh = f"Xodim o'z filialida ({_filial_nomlari(uy)}) emas."
                    qism = f"Ketish «{filial.nomi}» filialida qayd etildi: {_soat(hozir)}."
                    yozuv.filial_izoh = f"{yozuv.filial_izoh} {qism}".strip()
                amal = "check_out"
            else:
                raise _Rad(R.KUN_YOPIQ, f"Bugun kelish ({_soat(yozuv.kelgan)}) va ketish ({_soat(yozuv.ketgan)}) "
                                        "allaqachon qayd etilgan.", kod=409)
            kechikishni_hisobla(yozuv)
            try:
                with transaction.atomic():
                    yozuv.save()
                    if meniki is None:  # birinchi davomat — telefon avtomatik biriktiriladi
                        XodimQurilmasi.objects.create(
                            xodim=user, token_hash=h, user_agent=request.META.get("HTTP_USER_AGENT", "")[:1000]
                        )
            except IntegrityError:
                # Parallel ikkinchi so'rov (ikki marta bosildi) — birinchisi allaqachon yozdi.
                raise _Rad(R.TEZ_TAKROR, "Belgi allaqachon qayd etildi — sahifani yangilamang.", kod=409)
        return {
            "natija": "ok",
            "amal": amal,
            "usul": usul,
            "vaqt": _mahalliy(hozir),
            "filial": filial.nomi,
            "masofa_m": float(masofa) if masofa is not None else None,
            "xodim": _ism(user),
            "yozuv": _yozuv_dict(yozuv, bugun),
            # Xodim CRM'ga kirmagan — kechikish sababini shu kalit bilan yozadi (12 soat).
            "sabab_kaliti": signing.dumps(yozuv.id, salt=SABAB_TUZI),
        }

    @staticmethod
    def _joylashuv_filiali(qr_filial, lat, lng, aniqlik):
        """GPS (yaxshi aniqlik bilan) boshqa faol filial radiusi ichidami — o'sha filial."""
        for f in Filial.objects.filter(faol=True, kenglik__isnull=False, uzunlik__isnull=False).exclude(pk=qr_filial.pk):
            if aniqlik is None or aniqlik > f.max_aniqlik_m:
                continue
            if masofa_m(lat, lng, f.kenglik, f.uzunlik) <= f.ruxsat_radius_m:
                return f
        return None


SABAB_TUZI = "crm.xodim-davomati.sabab"


def _yozuv_dict(y, bugun=None, xodim_bilan=False):
    ishlangan = int((y.ketgan - y.kelgan).total_seconds()) if y.ketgan else None
    d = {
        "id": y.id,
        "sana": y.sana,
        "filial": y.filial.nomi if y.filial_id else None,
        "filial_id": y.filial_id,
        "kelgan": _mahalliy(y.kelgan),
        "ketgan": _mahalliy(y.ketgan),
        "usul": y.usul,
        "ketish_usuli": y.ketish_usuli,
        "kelish_masofa": float(y.kelish_masofa) if y.kelish_masofa is not None else None,
        "ketish_masofa": float(y.ketish_masofa) if y.ketish_masofa is not None else None,
        "kechikish_soniya": y.kechikish_soniya,
        "kechikish": hms(y.kechikish_soniya),
        "erta_ketish_soniya": y.erta_ketish_soniya,
        "erta_ketish": hms(y.erta_ketish_soniya),
        "ishlangan": hms(ishlangan) if ishlangan is not None else None,
        "holat": korinish_holati(y, bugun),
        "sabab_izoh": y.sabab_izoh,
        "sabab_holati": y.sabab_holati,
        "boshqa_filial": y.boshqa_filial,
        "filial_izoh": y.filial_izoh,
    }
    if xodim_bilan:
        profil = getattr(y.xodim, "crm_xodim", None)
        d.update(xodim_id=y.xodim_id, ism=_ism(y.xodim), lavozim=_lavozim(y.xodim, profil))
    return d


class MeningDavomatimView(_XodimView):
    """Xodimning o'z yozuvlari (oxirgi 31 kun) — skan sahifasida ko'rsatiladi."""

    def get(self, request):
        bugun = timezone.localdate()
        qs = XodimKelishi.objects.filter(xodim=request.user).select_related("filial")[:31]
        return Response([_yozuv_dict(y, bugun) for y in qs])


class MeningSababimView(_XodimView):
    """Kechikish / erta ketish sababini yozish (TZ 4.4 `excuse_note`) — faqat o'z yozuviga.

    Matn-TZ 822: xodim CRM'ga kirmaydi — skan javobidagi `sabab_kaliti` (imzolangan, 12 soat)
    bilan yozadi. Kirgan foydalanuvchi esa avvalgidek o'z yozuviga."""

    # CrmView emas — filial tekshiruvi o'rniga yozuv `xodim=request.user` yoki imzolangan
    # kalit bilan olinadi (begonasi 404). E'lon `crm.test_filial` qo'riqchi testi uchun.
    pk_turi = "xodim_kelishi"
    permission_classes = [AllowAny]

    def post(self, request, pk):
        if not isinstance(request.data, dict):  # Matn-TZ 834: `[]` yoki satr — 500 emas, 400
            return _xato("So'rov tanasi JSON obyekt bo'lishi kerak")
        kalit = request.data.get("kalit")
        if kalit:
            try:
                kalit_id = signing.loads(str(kalit), salt=SABAB_TUZI, max_age=SABAB_KALITI_MUDDATI)
            except signing.BadSignature:  # SignatureExpired ham shu
                raise Http404
            if kalit_id != pk:
                raise Http404
            yozuv = get_object_or_404(XodimKelishi, pk=pk)
        elif request.user.is_authenticated:
            yozuv = get_object_or_404(XodimKelishi, pk=pk, xodim=request.user)
        else:
            return Response({"detail": "Kirish talab qilinadi"}, status=401)
        if not (yozuv.kechikish_soniya or yozuv.erta_ketish_soniya or korinish_holati(yozuv) == H.KETISH_YOQ):
            return _xato("Bu kunda kechikish yoki erta ketish yo'q")
        if yozuv.sabab_holati in (XodimKelishi.SababHolati.TASDIQLANDI, XodimKelishi.SababHolati.RAD):
            return _xato("Sabab allaqachon ko'rib chiqilgan")
        izoh = (request.data.get("izoh") or "").strip()
        if not izoh:
            return _xato("Sababni yozing")
        yozuv.sabab_izoh = izoh[:2000]
        yozuv.sabab_holati = XodimKelishi.SababHolati.KUTILMOQDA
        yozuv.save(update_fields=["sabab_izoh", "sabab_holati"])
        return Response(_yozuv_dict(yozuv))


# ── Boshqaruv paneli (CRM, «Xodimlar davomati» bo'limi) ──────────────


class _OwnerView(CrmView):
    """Matn-TZ 828: «Xodimlar davomati» bo'limi (jadvallar, jurnal, eksport, filial QR,
    ish grafigi, PIN, qurilma) — FAQAT owner. Boshqa har qanday xodim (administrator
    ham) — 403. Xodimning o'z tomoni (skan, sabab yozish) bunga kirmaydi."""

    permission_classes = [IsAuthenticated, CrmRuxsati, FaqatOwner]


def _filial_param(request):
    f = request.query_params.get("filial")
    return int(f) if f not in (None, "") else None


class KunlikDavomatView(_OwnerView):
    """Kunlik jadval (TZ 5): ?sana=&filial=&lavozim=&holat=. Grafigi bor-u, kelmagan
    xodim ham ko'rinadi (`holat: "kelmagan"`)."""

    bolim = "xodimlar"

    def get(self, request):
        try:
            sana = _sana(request.query_params.get("sana"), "sana", majburiy=False) or timezone.localdate()
            filial_id = _filial_param(request)
        except ValueError as e:
            return _xato(str(e))
        bugun = timezone.localdate()
        lavozim_f = request.query_params.get("lavozim") or ""
        holat_f = request.query_params.get("holat") or ""
        qatorlar = []
        # Boshqa filialda belgi qo'ygan xodim «kelmagan» bo'lib chiqmasin — filtrsiz.
        bor = set(XodimKelishi.objects.filter(sana=sana).values_list("xodim_id", flat=True))
        qs = XodimKelishi.objects.filter(sana=sana).select_related(
            "xodim", "xodim__crm_xodim", "filial").prefetch_related("xodim__crm_xodim__filiallar")
        if filial_id:
            qs = qs.filter(filial_id=filial_id)
        for y in qs.order_by("kelgan"):
            if not (filial_korinadimi(request.user, y.filial_id) and xodim_korinadimi(request.user, y.xodim)):
                continue
            qatorlar.append(_yozuv_dict(y, bugun, xodim_bilan=True))
        if sana <= bugun:
            jadvallar = XodimIshJadvali.objects.filter(hafta_kuni=sana.isoweekday()).exclude(xodim_id__in=bor)
            if filial_id:
                jadvallar = jadvallar.filter(filial_id=filial_id)
            xodimlar = {u.id: u for u in _xodimlar_qs().filter(is_active=True, id__in=jadvallar.values("xodim_id"))}
            for j in jadvallar.select_related("filial"):
                u = xodimlar.get(j.xodim_id)
                if u is None or not xodim_korinadimi(request.user, u) or not filial_korinadimi(request.user, j.filial_id):
                    continue
                qatorlar.append({
                    "id": None, "xodim_id": u.id, "ism": _ism(u), "lavozim": _lavozim(u, getattr(u, "crm_xodim", None)),
                    "sana": sana, "filial": j.filial.nomi if j.filial_id else None, "filial_id": j.filial_id,
                    "kelgan": None, "ketgan": None, "holat": "kelmagan",
                    "jadval": f"{j.boshlanish:%H:%M}–{j.tugash:%H:%M}",
                })
        if lavozim_f:
            qatorlar = [q for q in qatorlar if q["lavozim"] == lavozim_f]
        if holat_f:
            # «Kechikkan» / «Erta ketgan» filtri ikkalasi birga bo'lgan kunni ham ko'rsatadi.
            mos = {holat_f, H.IKKALASI} if holat_f in (H.KECHIKDI, H.ERTA_KETDI) else {holat_f}
            qatorlar = [q for q in qatorlar if q["holat"] in mos]
        return Response({"sana": sana, "qatorlar": qatorlar})


class OylikDavomatView(_OwnerView):
    """Oylik jadval (Matn-TZ 816): ?oy=YYYY-MM&filial= — har xodim, har kun QR + GPS
    yozuvidan holat. Grafigi bor-u, o'tgan kunda belgi qo'ymagan — «kelmagan».
    Qo'lda belgilash yo'q: vaqtni faqat server qayd etadi (TZ 2.6)."""

    bolim = "xodimlar"

    def get(self, request):
        try:
            oy = datetime.strptime(request.query_params.get("oy") or timezone.localdate().strftime("%Y-%m"), "%Y-%m").date()
            filial_id = _filial_param(request)
        except ValueError:
            return _xato("oy: YYYY-MM ko'rinishida bo'lsin")
        oxiri = oy.replace(day=calendar.monthrange(oy.year, oy.month)[1])
        kunlar = [oy + timedelta(days=i) for i in range((oxiri - oy).days + 1)]
        bugun = timezone.localdate()

        yozuvlar = XodimKelishi.objects.filter(sana__range=(oy, oxiri))
        # Boshqa filialda belgi qo'ygan kun «kelmagan» bo'lib chiqmasin — filtrsiz
        # (kunlik jadvaldagi kabi).
        belgili = set(yozuvlar.values_list("xodim_id", "sana"))
        jadvallar = XodimIshJadvali.objects.all()
        if filial_id:
            yozuvlar = yozuvlar.filter(filial_id=filial_id)
            jadvallar = jadvallar.filter(filial_id=filial_id)
        kunlik = {}
        for y in yozuvlar:
            if filial_korinadimi(request.user, y.filial_id):
                kunlik[(y.xodim_id, y.sana)] = y
        grafik = {}
        for j in jadvallar:
            if filial_korinadimi(request.user, j.filial_id):
                grafik.setdefault(j.xodim_id, set()).add(j.hafta_kuni)
        idlar = {x for x, _ in kunlik} | set(grafik)
        yozuvi_bor = {x for x, _ in kunlik}

        natija = []
        for u in _xodimlar_qs().filter(id__in=idlar):
            if not xodim_korinadimi(request.user, u):
                continue
            # Arxivdagi xodim — faqat shu oyda yozuvi bo'lsa ko'rinadi.
            if not u.is_active and u.id not in yozuvi_bor:
                continue
            jami = {"keldi": 0, "kechikdi": 0, "kelmadi": 0, "ketish_yoq": 0, "kech_soniya": 0}
            qator = []
            for k in kunlar:
                y = kunlik.get((u.id, k))
                if y is not None:
                    holat = korinish_holati(y, bugun)
                    jami["keldi"] += 1
                    jami["kechikdi"] += 1 if y.kechikish_soniya else 0
                    jami["ketish_yoq"] += 1 if holat == H.KETISH_YOQ else 0
                    jami["kech_soniya"] += y.kechikish_soniya
                    qator.append({"id": y.id, "holat": holat, "kelgan": _soat(y.kelgan), "ketgan": _soat(y.ketgan),
                                  "kechikish": hms(y.kechikish_soniya), "erta_ketish": hms(y.erta_ketish_soniya),
                                  "boshqa_filial": y.boshqa_filial, "filial_izoh": y.filial_izoh})
                elif (u.is_active and k < bugun and (u.id, k) not in belgili
                      and k.isoweekday() in grafik.get(u.id, ())):
                    jami["kelmadi"] += 1
                    qator.append({"holat": "kelmagan"})
                else:
                    qator.append(None)
            jami["kech"] = hms(jami["kech_soniya"])
            natija.append({"id": u.id, "ism": _ism(u), "lavozim": _lavozim(u, getattr(u, "crm_xodim", None)),
                           "kunlar": qator, "jami": jami})
        natija.sort(key=lambda x: x["ism"].lower())
        return Response({"oy": oy.strftime("%Y-%m"), "kunlar": kunlar, "xodimlar": natija})


class UrinishlarView(_OwnerView):
    """Barcha urinishlar jurnali (TZ 3 / 4.5): ?dan=&gacha=&filial=&faqat_rad=1."""

    bolim = "xodimlar"

    def get(self, request):
        p = request.query_params
        try:
            bugun = timezone.localdate()
            dan = _sana(p.get("dan"), "dan", majburiy=False) or bugun
            gacha = _sana(p.get("gacha"), "gacha", majburiy=False) or bugun
            filial_id = _filial_param(request)
        except ValueError as e:
            return _xato(str(e))
        qs = DavomatUrinishi.objects.filter(vaqt__date__range=(dan, gacha)).select_related(
            "xodim", "xodim__crm_xodim", "filial").prefetch_related("xodim__crm_xodim__filiallar")
        if filial_id:
            qs = qs.filter(filial_id=filial_id)
        if p.get("faqat_rad") == "1":
            qs = qs.filter(muvaffaqiyatli=False)
        natija = []
        for u in qs[:500]:
            if not filial_korinadimi(request.user, u.filial_id):
                continue
            if u.xodim_id and not xodim_korinadimi(request.user, u.xodim):
                continue
            natija.append({
                "id": u.id, "vaqt": _mahalliy(u.vaqt), "xodim": _ism(u.xodim) if u.xodim_id else None,
                "filial": u.filial.nomi if u.filial_id else None, "muvaffaqiyatli": u.muvaffaqiyatli,
                "rad_sababi": u.rad_sababi, "rad_sababi_nomi": u.get_rad_sababi_display() if u.rad_sababi else "",
                "amal": u.amal, "usul": u.usul,
                "lat": float(u.lat) if u.lat is not None else None,
                "lng": float(u.lng) if u.lng is not None else None,
                "aniqlik_m": float(u.aniqlik_m) if u.aniqlik_m is not None else None,
                "masofa_m": float(u.masofa_m) if u.masofa_m is not None else None,
                "ip": u.ip,
            })
        return Response(natija)


class SababQarorView(_OwnerView):
    """«Tasdiqlash» / «Rad etish» (TZ 5): {qaror: "approved" | "rejected"}."""

    bolim = "xodimlar"
    pk_turi = "xodim_kelishi"

    def post(self, request, pk):
        if xato := _ruxsatsiz(request, "xodimlar.tahrirlash"):
            return xato
        yozuv = get_object_or_404(XodimKelishi.objects.select_related("xodim", "filial"), pk=pk)
        if not (filial_korinadimi(request.user, yozuv.filial_id) and xodim_korinadimi(request.user, yozuv.xodim)):
            raise Http404
        qaror = request.data.get("qaror")
        if qaror not in (XodimKelishi.SababHolati.TASDIQLANDI, XodimKelishi.SababHolati.RAD):
            return _xato("Qaror noto'g'ri")
        if not yozuv.sabab_izoh:
            return _xato("Xodim sabab yozmagan")
        yozuv.sabab_holati = qaror
        yozuv.sabab_kim = request.user
        yozuv.save(update_fields=["sabab_holati", "sabab_kim"])
        return Response(_yozuv_dict(yozuv, xodim_bilan=True))


class DavomatYozuviView(_OwnerView):
    """DELETE — kunlik/oylik jadvaldagi bitta kun yozuvini (kelish/ketish) o'chirish
    (Matn-TZ 828, faqat owner). Harakatlar tarixiga yoziladi. O'chirilgach xodim shu kuni
    qayta belgi qo'ya oladi; grafigi bor o'tgan kun jadvalda «kelmagan» bo'lib qoladi.
    Urinishlar jurnali (`DavomatUrinishi`) o'zgarmaydi — u nazorat izi."""

    pk_turi = "xodim_kelishi"

    def delete(self, request, pk):
        yozuv = get_object_or_404(XodimKelishi.objects.select_related("xodim", "filial"), pk=pk)
        if not (filial_korinadimi(request.user, yozuv.filial_id) and xodim_korinadimi(request.user, yozuv.xodim)):
            raise Http404
        snapshot = {
            "xodim": _ism(yozuv.xodim), "sana": str(yozuv.sana),
            "filial": yozuv.filial.nomi if yozuv.filial_id else None,
            "kelgan": _mahalliy(yozuv.kelgan), "ketgan": _mahalliy(yozuv.ketgan),
            "holat": yozuv.holat, "sabab_izoh": yozuv.sabab_izoh,
        }
        yozuv.delete()
        logla(
            foydalanuvchi=request.user,
            harakat=FaoliyatYozuvi.Harakat.OCHIRISH,
            obyekt=yozuv.xodim,
            obyekt_turi="Xodim davomati",
            obyekt_nomi=f"{snapshot['xodim']} — {snapshot['sana']}",
            snapshot=snapshot,
        )
        return Response({"detail": "O'chirildi"})


class DavomatEksportView(_OwnerView):
    """Davr bo'yicha jamlanma (TZ 5): ?dan=&gacha=&tur=xlsx|csv&filial=."""

    bolim = "xodimlar"

    def get(self, request):
        p = request.query_params
        try:
            bugun = timezone.localdate()
            dan = _sana(p.get("dan"), "dan", majburiy=False) or bugun.replace(day=1)
            gacha = _sana(p.get("gacha"), "gacha", majburiy=False) or bugun
            filial_id = _filial_param(request)
        except ValueError as e:
            return _xato(str(e))
        if dan > gacha:
            return _xato("Davr noto'g'ri: «dan» «gacha»dan keyin")
        qs = XodimKelishi.objects.filter(sana__range=(dan, gacha)).select_related(
            "xodim", "xodim__crm_xodim").prefetch_related("xodim__crm_xodim__filiallar")
        if filial_id:
            qs = qs.filter(filial_id=filial_id)
        jam = {}
        for y in qs:
            if not (filial_korinadimi(request.user, y.filial_id) and xodim_korinadimi(request.user, y.xodim)):
                continue
            j = jam.setdefault(y.xodim_id, {"ism": _ism(y.xodim), "lavozim": _lavozim(y.xodim, getattr(y.xodim, "crm_xodim", None)),
                                            "kun": 0, "kech_kun": 0, "kech": 0, "erta": 0, "ish": 0, "ketish_yoq": 0, "sababli": 0,
                                            "boshqa": 0})
            j["kun"] += 1
            j["boshqa"] += 1 if y.boshqa_filial else 0
            j["kech_kun"] += 1 if y.kechikish_soniya else 0
            j["kech"] += y.kechikish_soniya
            j["erta"] += y.erta_ketish_soniya
            if y.ketgan:
                j["ish"] += int((y.ketgan - y.kelgan).total_seconds())
            elif y.sana < bugun:
                j["ketish_yoq"] += 1
            if y.sabab_holati == XodimKelishi.SababHolati.TASDIQLANDI:
                j["sababli"] += 1
        sarlavhalar = ["Xodim", "Lavozim", "Kelgan kunlar", "Kechikkan kunlar", "Jami kechikish",
                       "Jami erta ketish", "Ishlangan vaqt", "Ketish belgilanmagan", "Sababi tasdiqlangan",
                   "Boshqa filialda (kun)"]
        qatorlar = [
            [j["ism"], j["lavozim"] or "", j["kun"], j["kech_kun"], hms(j["kech"]), hms(j["erta"]), hms(j["ish"]),
             j["ketish_yoq"], j["sababli"], j["boshqa"]]
            for j in sorted(jam.values(), key=lambda x: x["ism"].lower())
        ]
        fayl = f"xodimlar_davomati_{dan:%Y-%m-%d}_{gacha:%Y-%m-%d}"
        # `?format=` emas — DRF uni renderer tanlash uchun ushlaydi (404 beradi).
        if p.get("tur") == "csv":
            oqim = StringIO()
            yozgich = csv.writer(oqim, delimiter=";")
            yozgich.writerow(sarlavhalar)
            yozgich.writerows(qatorlar)
            javob = HttpResponse("﻿" + oqim.getvalue(), content_type="text/csv; charset=utf-8")
            javob["Content-Disposition"] = f"attachment; filename=\"davomat.csv\"; filename*=UTF-8''{quote(fayl + '.csv')}"
            return javob
        kitob = Workbook()
        ws = kitob.active
        ws.title = "Xodimlar davomati"
        _varaq_yoz(ws, sarlavhalar, qatorlar)
        return javob_qil(kitob, fayl + ".xlsx")


# ── Filial: joylashuv, radius, Wi-Fi IP, QR ─────────────────────────


def _filial_sozlama_dict(f):
    return {
        "id": f.id, "nomi": f.nomi,
        "kenglik": float(f.kenglik) if f.kenglik is not None else None,
        "uzunlik": float(f.uzunlik) if f.uzunlik is not None else None,
        "ruxsat_radius_m": f.ruxsat_radius_m, "max_aniqlik_m": f.max_aniqlik_m,
        "ruxsat_ip": f.ruxsat_ip or [], "qr_token": f.qr_token,
    }


def yangi_qr_token():
    return secrets.token_urlsafe(24)


class FilialDavomatSozlamaView(_OwnerView):
    """GET/PATCH filialning davomat sozlamalari. QR kaliti maxfiy — ko'rish ham faqat
    «Filiallar va xonalar» ruxsati bilan."""

    bolim = "sozlamalar"
    pk_turi = "filial"

    def _filial(self, request, pk):
        if xato := _ruxsatsiz(request, "sozlamalar.filiallar"):
            return None, xato
        filial = get_object_or_404(Filial, pk=pk)
        if not filial_korinadimi(request.user, filial.id):
            raise Http404
        return filial, None

    def get(self, request, pk):
        filial, xato = self._filial(request, pk)
        if xato:
            return xato
        if not filial.qr_token:
            filial.qr_token = yangi_qr_token()
            filial.save(update_fields=["qr_token"])
        return Response(_filial_sozlama_dict(filial))

    def patch(self, request, pk):
        filial, xato = self._filial(request, pk)
        if xato:
            return xato
        d = request.data
        for maydon, chegara in (("kenglik", 90), ("uzunlik", 180)):
            if maydon in d:
                if d[maydon] in (None, ""):
                    setattr(filial, maydon, None)
                    continue
                q = _son(d[maydon], chegara)
                if q is None:
                    return _xato(f"{maydon}: koordinata noto'g'ri")
                setattr(filial, maydon, q.quantize(Decimal("1e-8")))
        for maydon, eng_kam, eng_kop in (("ruxsat_radius_m", 5, 5000), ("max_aniqlik_m", 5, 5000)):
            if maydon in d:
                try:
                    q = int(d[maydon])
                except (TypeError, ValueError):
                    return _xato(f"{maydon}: butun son kerak")
                if not eng_kam <= q <= eng_kop:
                    return _xato(f"{maydon}: {eng_kam}–{eng_kop} metr oralig'ida bo'lsin")
                setattr(filial, maydon, q)
        if "ruxsat_ip" in d:
            try:
                filial.ruxsat_ip = ip_royxatini_tozala(d["ruxsat_ip"])
            except ValueError as e:
                return _xato(str(e))
        filial.save()
        return Response(_filial_sozlama_dict(filial))


class QrYangilashView(FilialDavomatSozlamaView):
    """«QR-kodni yangilash»: yangi kalit, eski QR darhol bekor (TZ 3)."""

    http_method_names = ["post", "options"]

    def post(self, request, pk):
        filial, xato = self._filial(request, pk)
        if xato:
            return xato
        filial.qr_token = yangi_qr_token()
        filial.save(update_fields=["qr_token"])
        return Response(_filial_sozlama_dict(filial))


_BAZA_QOLIPI = re.compile(r"^https?://[A-Za-z0-9.\-]+(:\d{1,5})?$")


class QrKodView(FilialDavomatSozlamaView):
    """GET ?baza=<sayt manzili> -> {havola, svg}: chop etiladigan QR.

    Sayt (frontend) manzili backendga ma'lum emas (prod'da alohida domen) — uni
    sahifa o'zi (`window.location.origin`) yuboradi; faqat «sxema://host[:port]»."""

    http_method_names = ["get", "options"]

    def get(self, request, pk):
        filial, xato = self._filial(request, pk)
        if xato:
            return xato
        baza = (request.query_params.get("baza") or "").rstrip("/")
        if not _BAZA_QOLIPI.match(baza):
            return _xato("baza: sayt manzili noto'g'ri")
        if not filial.qr_token:
            filial.qr_token = yangi_qr_token()
            filial.save(update_fields=["qr_token"])
        havola = f"{baza}/attendance/scan?branch_id={filial.id}&token={filial.qr_token}"
        return Response({"havola": havola, "svg": qr_svg(havola)})


# ── Xodim: ish grafigi va qurilma ────────────────────────────────────


def _xodim_ol(request, pk):
    xodim = get_object_or_404(_xodimlar_qs(), pk=pk)
    if not xodim_korinadimi(request.user, xodim):
        raise Http404
    return xodim


def _xodim_sozlama_dict(xodim):
    qurilma = XodimQurilmasi.objects.filter(xodim=xodim, faol=True).first()
    pin = XodimDavomatPin.objects.filter(xodim=xodim).first()
    # Matn-TZ 834: telefon biriktirilmagan bo'lsa — yangi telefonni qachongacha biriktirish mumkin.
    # None — oyna yopiq: admin yangi PIN beradi yoki «Qurilmani uzish» bilan oynani qayta ochadi.
    oyna = pin.oyna_boshi + BIRIKTIRISH_OYNASI if pin and pin.oyna_boshi and not qurilma else None
    return {
        "id": xodim.id,
        "ism": _ism(xodim),
        "jadval": [
            {"hafta_kuni": j.hafta_kuni, "boshlanish": j.boshlanish.strftime("%H:%M:%S"),
             "tugash": j.tugash.strftime("%H:%M:%S"), "kechirim_soniya": j.kechirim_soniya, "filial_id": j.filial_id}
            for j in XodimIshJadvali.objects.filter(xodim=xodim)
        ],
        "qurilma": {"user_agent": qurilma.user_agent, "biriktirilgan": _mahalliy(qurilma.biriktirilgan)} if qurilma else None,
        # PIN o'zi ko'rsatilmaydi (xesh saqlanadi) — faqat bor-yo'qligi; yangisi o'rnatilganda bir marta.
        "pin": {"ozgartirilgan": _mahalliy(pin.ozgartirilgan)} if pin else None,
        "oyna_gacha": _mahalliy(oyna) if oyna and oyna > timezone.now() else None,
    }


def _vaqt_ol(qiymat):
    from datetime import time

    try:
        return time.fromisoformat(str(qiymat))
    except ValueError:
        raise ValueError(f"Vaqt noto'g'ri: {qiymat} (HH:MM yoki HH:MM:SS)")


class XodimDavomatSozlamaView(_OwnerView):
    """GET — grafik va biriktirilgan qurilma; PUT {jadval: [...]} — grafikni almashtiradi."""

    bolim = "xodimlar"
    pk_turi = "xodim"

    def get(self, request, pk):
        return Response(_xodim_sozlama_dict(_xodim_ol(request, pk)))

    def put(self, request, pk):
        if xato := _ruxsatsiz(request, "xodimlar.tahrirlash"):
            return xato
        xodim = _xodim_ol(request, pk)
        royxat = request.data.get("jadval")
        if not isinstance(royxat, list):
            return _xato("jadval: ro'yxat kerak")
        yangilar, kunlar = [], set()
        try:
            for q in royxat:
                kun = int(q.get("hafta_kuni"))
                if not 1 <= kun <= 7 or kun in kunlar:
                    raise ValueError("Hafta kuni noto'g'ri yoki takrorlangan")
                kunlar.add(kun)
                bosh, tug = _vaqt_ol(q.get("boshlanish")), _vaqt_ol(q.get("tugash"))
                if bosh == tug:
                    raise ValueError("Boshlanish va tugash vaqti bir xil bo'lmasin")
                kechirim = int(q.get("kechirim_soniya") or 0)
                if not 0 <= kechirim <= 4 * 3600:
                    raise ValueError("Kechirimli vaqt 0–4 soat oralig'ida bo'lsin")
                filial_id = q.get("filial_id") or None
                if filial_id is not None:
                    filial_id = int(filial_id)
                    if not Filial.objects.filter(pk=filial_id).exists() or not filial_korinadimi(request.user, filial_id):
                        raise ValueError("Filial topilmadi")
                yangilar.append(XodimIshJadvali(xodim=xodim, hafta_kuni=kun, boshlanish=bosh, tugash=tug,
                                                kechirim_soniya=kechirim, filial_id=filial_id))
        except (TypeError, ValueError, AttributeError) as e:
            return _xato(str(e) or "Grafik noto'g'ri")
        with transaction.atomic():
            XodimIshJadvali.objects.filter(xodim=xodim).delete()
            XodimIshJadvali.objects.bulk_create(yangilar)
        return Response(_xodim_sozlama_dict(xodim))


class QurilmaUzishView(_OwnerView):
    """«Qurilmani uzish (Reset Device)» — 24 soat ichidagi keyingi skanerlashdagi telefon biriktiriladi.
    Matn-TZ 834: telefoni biriktirilmagan xodimga ham ishlaydi — biriktirish oynasini qayta ochadi."""

    bolim = "xodimlar"
    pk_turi = "xodim"

    def post(self, request, pk):
        if xato := _ruxsatsiz(request, "xodimlar.tahrirlash"):
            return xato
        xodim = _xodim_ol(request, pk)
        hozir = timezone.now()
        XodimQurilmasi.objects.filter(xodim=xodim, faol=True).update(faol=False, uzilgan=hozir)
        # Matn-TZ 834: yangi telefon shu paytdan 24 soat ichida biriktiriladi.
        XodimDavomatPin.objects.filter(xodim=xodim).update(oyna_boshi=hozir)
        return Response(_xodim_sozlama_dict(xodim))


def _qurilma_dict(q):
    u = q.xodim
    return {
        "id": q.id, "xodim_id": u.id, "ism": _ism(u), "lavozim": _lavozim(u, getattr(u, "crm_xodim", None)),
        "faol_xodim": u.is_active, "owner": u.is_superuser,
        "user_agent": q.user_agent, "biriktirilgan": _mahalliy(q.biriktirilgan),
    }


class QurilmalarView(_OwnerView):
    """Matn-TZ 840: barcha akkauntlarga biriktirilgan telefonlar (faqat owner).

    Sabab: telefon bir xodimga (yoki owner/arxivdagi akkauntga) biriktirilgan bo'lsa, boshqa
    xodim undan davomat qilganda «bu telefon sizga biriktirilmagan» rad javobini oladi, uning
    o'z sozlamasida esa «Biriktirilmagan» ko'rinadi — telefon kimniki ekani hech qayerda
    ko'rinmasdi. Ro'yxat xodimlar ro'yxatidan tashqaridagi akkauntlarni ham ko'rsatadi."""

    bolim = "xodimlar"

    def get(self, request):
        qs = XodimQurilmasi.objects.filter(faol=True).select_related("xodim", "xodim__crm_xodim")
        return Response([_qurilma_dict(q) for q in qs])


class QurilmaView(_OwnerView):
    """Matn-TZ 840: bitta biriktirilgan telefon (faqat owner).

    PATCH {xodim_id} — telefonni boshqa xodimga o'tkazish. Yangi egasida faol telefon bo'lsa —
    xato (avval o'shanisini o'chirish kerak). DELETE — bog'lamani bekor qilish.
    Ikkalasida ham avvalgi egasiga «Qurilmani uzish»dagi kabi 24 soatlik biriktirish oynasi
    ochiladi: u o'z telefonidan skanerlasa, o'sha biriktiriladi."""

    bolim = "xodimlar"
    pk_turi = "xodim_qurilmasi"

    def _ol(self, pk):
        q = get_object_or_404(XodimQurilmasi.objects.select_related("xodim", "xodim__crm_xodim"), pk=pk, faol=True)
        if not xodim_korinadimi(self.request.user, q.xodim):
            raise Http404
        return q

    @staticmethod
    def _logla(request, q, harakat, nomi, **qolgan):
        logla(foydalanuvchi=request.user, harakat=harakat, obyekt=q.xodim, obyekt_turi="Davomat qurilmasi",
              obyekt_nomi=nomi, **qolgan)

    def patch(self, request, pk):
        if xato := _ruxsatsiz(request, "xodimlar.tahrirlash"):
            return xato
        if not isinstance(request.data, dict):
            return _xato("So'rov tanasi JSON obyekt bo'lishi kerak")
        q = self._ol(pk)
        try:
            yangi_id = int(request.data.get("xodim_id"))
        except (TypeError, ValueError):
            return _xato("Xodimni tanlang")
        yangi = _xodimlar_qs().filter(pk=yangi_id, is_active=True).first()
        if yangi is None or not xodim_korinadimi(request.user, yangi):
            return _xato("Xodim topilmadi")
        if yangi.id == q.xodim_id:
            return Response(_qurilma_dict(q))
        if XodimQurilmasi.objects.filter(xodim=yangi, faol=True).exists():
            return _xato(f"{_ism(yangi)}ga boshqa telefon biriktirilgan — avval uni ro'yxatdan o'chiring")
        eski = q.xodim
        hozir = timezone.now()
        try:
            with transaction.atomic():
                q.xodim = yangi
                q.save(update_fields=["xodim"])
                XodimDavomatPin.objects.filter(xodim=eski).update(oyna_boshi=hozir)
        except IntegrityError:  # parallel so'rov shu xodimga telefon biriktirdi
            return _xato(f"{_ism(yangi)}ga boshqa telefon biriktirilgan — sahifani yangilang")
        self._logla(request, q, FaoliyatYozuvi.Harakat.OZGARTIRISH, _ism(yangi),
                    eski_qiymatlar={"xodim": _ism(eski)}, yangi_qiymatlar={"xodim": _ism(yangi)})
        return Response(_qurilma_dict(q))

    def delete(self, request, pk):
        if xato := _ruxsatsiz(request, "xodimlar.tahrirlash"):
            return xato
        q = self._ol(pk)
        hozir = timezone.now()
        with transaction.atomic():
            XodimQurilmasi.objects.filter(pk=q.pk).update(faol=False, uzilgan=hozir)
            XodimDavomatPin.objects.filter(xodim=q.xodim).update(oyna_boshi=hozir)
        self._logla(request, q, FaoliyatYozuvi.Harakat.OCHIRISH, _ism(q.xodim),
                    snapshot={"xodim": _ism(q.xodim), "user_agent": q.user_agent,
                              "biriktirilgan": _mahalliy(q.biriktirilgan)})
        return Response({"detail": "O'chirildi"})


class DavomatPinView(_OwnerView):
    """Xodimning 4 xonali davomat PIN-kodi (Matn-TZ 822, TZ 2.2: «oldindan biriktirilgan»).

    POST {pin?: "1234"} — berilgan PIN'ni o'rnatadi, bo'lmasa tasodifiy takrorlanmas PIN
    yaratadi. Javobda PIN BIR MARTA qaytadi (xodimga aytish uchun) — keyin faqat xeshi qoladi.
    DELETE — PIN'ni o'chiradi (xodim davomat qila olmaydi)."""

    bolim = "xodimlar"
    pk_turi = "xodim"

    def post(self, request, pk):
        if xato := _ruxsatsiz(request, "xodimlar.tahrirlash"):
            return xato
        xodim = _xodim_ol(request, pk)
        if not xodim.is_active:
            return _xato("Arxivdagi xodimga PIN berilmaydi")
        pin = request.data.get("pin")
        if pin not in (None, ""):
            pin = str(pin).strip()
            if not pin_tozami(pin):
                return _xato("PIN-kod 4 ta raqamdan iborat bo'lsin")
            band = XodimDavomatPin.objects.filter(pin_hash=pin_hash(pin)).exclude(xodim=xodim).exists()
            if band:
                return _xato("Bu PIN-kod band — boshqasini tanlang yoki avtomatik yarating")
        else:
            band = set(XodimDavomatPin.objects.exclude(xodim=xodim).values_list("pin_hash", flat=True))
            for _ in range(200):
                pin = f"{secrets.randbelow(10000):04d}"
                if pin_hash(pin) not in band:
                    break
            else:
                return _xato("Bo'sh PIN-kod topilmadi — qo'lda kiriting")
        try:
            with transaction.atomic():
                # Matn-TZ 834: PIN berilgan paytdan 24 soat — yangi telefonni biriktirish oynasi.
                XodimDavomatPin.objects.update_or_create(
                    xodim=xodim, defaults={"pin_hash": pin_hash(pin), "oyna_boshi": timezone.now()}
                )
        except IntegrityError:  # parallel so'rov xuddi shu PIN'ni oldi
            return _xato("Bu PIN-kod band — qayta urinib ko'ring")
        return Response({**_xodim_sozlama_dict(xodim), "yangi_pin": pin})

    def delete(self, request, pk):
        if xato := _ruxsatsiz(request, "xodimlar.tahrirlash"):
            return xato
        xodim = _xodim_ol(request, pk)
        XodimDavomatPin.objects.filter(xodim=xodim).delete()
        return Response(_xodim_sozlama_dict(xodim))
