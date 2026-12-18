"""Nazorat paneli o‘qish API’si (TZ 5.4: A-1, A-2, A-3).

Hamma raqamlar `nazorat.hisob` dan, doira `nazorat.ruxsat` dan olinadi. Yozish amallari
(vazifa, izoh) keyingi PR’larda."""

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from academics.models import GuruhAzoligi
from accounts.models import User

from . import hisob
from .ruxsat import (
    RUXSAT_YOQ, PanelRuxsati, azolik_ol_yoki_404, doiradagi_guruhlar, filtr_guruhlari, guruh_ol_yoki_404, yoza_oladimi,
)


class FiltrlarView(APIView):
    """A-1 `GET /api/nazorat/filtrlar/` — doiradagi faol guruhlar va standart davr."""

    permission_classes = [PanelRuxsati]

    def get(self, request):
        guruhlar = [
            {
                "id": g.id,
                "nomi": g.name,
                "daraja": {"id": g.daraja_id, "nomi": g.daraja.nomi} if g.daraja_id else None,
                "rejim": "kurs" if g.unitli else "ielts",
                "talaba_soni": g.talaba_soni,
                "rol": g.panel_rol,
                "yoza_oladi": yoza_oladimi(g.panel_rol),
            }
            for g in filtr_guruhlari(request.user)
        ]
        return Response({
            "guruhlar": guruhlar,
            "bolimlar": list(hisob.BOLIMLAR),
            "holatlar": list(hisob.HOLAT_FILTRLARI),
            "standart_davr": hisob.standart_davr(),
        })


def _parametr(request, nomi, qiymatlar):
    """Ruxsat etilgan qiymat yoki xato matni (400)."""
    qiymat = request.query_params.get(nomi) or "all"
    if qiymat not in qiymatlar:
        return None, {nomi: f"Ruxsat etilgan qiymatlar: {', '.join(qiymatlar)}"}
    return qiymat, None


class MatritsaView(APIView):
    """A-2 `GET /api/nazorat/guruhlar/{g}/matritsa/?dan=&gacha=&bolim=&holat=&q=`."""

    permission_classes = [PanelRuxsati]

    def get(self, request, guruh_id):
        guruh = guruh_ol_yoki_404(request.user, guruh_id)
        bolim, xato = _parametr(request, "bolim", hisob.BOLIMLAR)
        if xato:
            return Response(xato, status=400)
        holat, xato = _parametr(request, "holat", hisob.HOLAT_FILTRLARI)
        if xato:
            return Response(xato, status=400)
        return Response(hisob.guruh_matritsasi(
            guruh, hisob.davr_ol(request), bolim=bolim, holat=holat, q=request.query_params.get("q", ""),
        ))


class HammasiView(APIView):
    """Matn-TZ 865 `GET /api/nazorat/hammasi/?dan=&gacha=&bolim=&q=` — doiradagi barcha faol
    guruhlar bo‘yicha KPI va «E’tibor talab» o‘quvchilar ro‘yxati."""

    permission_classes = [PanelRuxsati]

    def get(self, request):
        bolim, xato = _parametr(request, "bolim", hisob.BOLIMLAR)
        if xato:
            return Response(xato, status=400)
        guruhlar = doiradagi_guruhlar(request.user).select_related("daraja").order_by("name", "id")
        return Response(hisob.hammasi_paneli(
            guruhlar, hisob.davr_ol(request), bolim=bolim, q=request.query_params.get("q", ""),
        ))


class MeningMatritsamView(APIView):
    """Matn-TZ 900 `GET /api/nazorat/mening-matritsam/` — talaba bosh sahifasi uchun: har faol
    guruhi bo‘yicha o‘zlashtirish matritsasining faqat o‘ziga tegishli qatori. Faqat talaba."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        if user.role != User.Role.STUDENT:
            return Response({"detail": RUXSAT_YOQ}, status=403)
        davr = hisob.davr_ol(request)
        azoliklar = (
            GuruhAzoligi.objects.filter(talaba=user, guruh__faol=True)
            .select_related("guruh__daraja", "talaba").order_by("guruh__name", "guruh_id")
        )
        return Response({
            "davr": davr.dict(),
            "guruhlar": [hisob.talaba_oz_matritsasi(a.guruh, a, davr) for a in azoliklar],
        })


class TalabaKartasiView(APIView):
    """A-3 `GET /api/nazorat/guruhlar/{g}/talabalar/{t}/?dan=&gacha=` — o‘quvchi kartasi."""

    permission_classes = [PanelRuxsati]

    def get(self, request, guruh_id, talaba_id):
        guruh = guruh_ol_yoki_404(request.user, guruh_id)
        azolik = azolik_ol_yoki_404(guruh, talaba_id)
        return Response(hisob.talaba_kartasi(guruh, azolik, hisob.davr_ol(request)))
