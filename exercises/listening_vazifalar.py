"""Listening trainer vazifalari va natijalari (Matn-TZ 901).

* `ListeningVazifalarView` — darajaga Listening trainer darsini biriktirish (owner va admin) va
  ro‘yxat. «O‘zlashtirish matritsasi» shu darajadagi guruhlarda har vazifani alohida ustun qiladi.
* `ListeningNatijaView` — talaba darsni oxirigacha o‘tganda natijasi saqlanadi; matritsada
  tegishli katakda ko‘rinadi (`nazorat.hisob`).
"""

from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from academics.models import Guruh
from accounts.models import User
from accounts.permissions import owner_mi
from courses.models import KursTugun

from .listening_short_stories import TOPLAMLAR
from .models import ListeningNatija, ListeningVazifa

MAKS_GAP = 500  # bitta darsdagi gaplar sonining yuqori chegarasi (himoya)


def biriktira_oladimi(user):
    return owner_mi(user) or user.role == User.Role.ADMIN


def _kora_oladimi(user):
    return biriktira_oladimi(user) or user.role in (User.Role.TEACHER, User.Role.HEAD_TEACHER)


def _butun(qiymat):
    if isinstance(qiymat, bool):
        return None
    try:
        return int(qiymat)
    except (TypeError, ValueError):
        return None


def _dars_xatosi(toplam, n):
    sozlama = TOPLAMLAR.get(toplam)
    if sozlama is None:
        return {"toplam": f"Ruxsat etilgan qiymatlar: {', '.join(TOPLAMLAR)}"}
    if n is None or not 1 <= n <= sozlama["soni"]:
        return {"n": f"1..{sozlama['soni']} oralig‘idagi butun son bo‘lishi kerak"}
    return None


def vazifa_dict(v):
    return {"id": v.id, "daraja_id": v.daraja_id, "toplam": v.toplam, "n": v.dars_n, "nomi": v.nomi}


class ListeningVazifalarView(APIView):
    """`GET /api/listening-vazifalar/` — guruhlarda ishlatilayotgan darajalar va biriktirilgan
    vazifalar; `POST {daraja_id, toplam, n, nomi}` — biriktirish (owner/admin)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _kora_oladimi(request.user):
            return Response({"detail": "Ruxsat yo‘q"}, status=403)
        daraja_idlar = set(
            Guruh.objects.filter(faol=True, daraja__isnull=False).values_list("daraja_id", flat=True)
        )
        vazifalar = list(ListeningVazifa.objects.all())
        daraja_idlar |= {v.daraja_id for v in vazifalar}
        darajalar = [
            {"id": d.id, "nomi": d.nomi}
            for d in KursTugun.objects.filter(id__in=daraja_idlar).order_by("tartib", "nomi", "id")
        ]
        return Response({
            "darajalar": darajalar,
            "vazifalar": [vazifa_dict(v) for v in vazifalar],
            "biriktira_oladi": biriktira_oladimi(request.user),
        })

    def post(self, request):
        if not biriktira_oladimi(request.user):
            return Response({"detail": "Ruxsat yo‘q"}, status=403)
        toplam = request.data.get("toplam")
        n = _butun(request.data.get("n"))
        xato = _dars_xatosi(toplam, n)
        if xato:
            return Response(xato, status=400)
        daraja = KursTugun.objects.filter(id=_butun(request.data.get("daraja_id"))).first()
        if daraja is None:
            return Response({"daraja_id": "Daraja topilmadi"}, status=400)
        nomi = str(request.data.get("nomi") or "").strip()[:200] or f"#{n}"
        v, yangi = ListeningVazifa.objects.get_or_create(
            daraja=daraja, toplam=toplam, dars_n=n, defaults={"nomi": nomi, "yaratgan": request.user},
        )
        return Response(vazifa_dict(v), status=201 if yangi else 200)


class ListeningVazifaDetailView(APIView):
    """`DELETE /api/listening-vazifalar/<id>/` — biriktirishni olib tashlash (natijalar qoladi)."""

    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        if not biriktira_oladimi(request.user):
            return Response({"detail": "Ruxsat yo‘q"}, status=403)
        get_object_or_404(ListeningVazifa, pk=pk).delete()
        return Response(status=204)


class ListeningNatijaView(APIView):
    """`POST /api/listening-natija/ {toplam, n, ball, jami, gaplar?, tugallangan?}` — talaba darsni
    tugatdi yoki (Matn-TZ 964) o‘rtasida chiqib ketdi (`tugallangan: false`).

    Matn-TZ 964: `gaplar` — har gap holati (`correct` | `wrong` | `revealed` | `skipped`). Berilsa,
    `jami` = gaplar soni, `ball` = `correct` lar soni (brauzer yuborgan `ball` e’tiborga olinmaydi):
    javobi ko‘rsatilgan gap hech qachon ball bermaydi."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role != User.Role.STUDENT:
            return Response({"detail": "Natija faqat talabalar uchun saqlanadi"}, status=403)
        toplam = request.data.get("toplam")
        n = _butun(request.data.get("n"))
        xato = _dars_xatosi(toplam, n)
        if xato:
            return Response(xato, status=400)
        gaplar = request.data.get("gaplar")
        if gaplar is not None:
            if (not isinstance(gaplar, list) or not 1 <= len(gaplar) <= MAKS_GAP
                    or any(g not in ListeningNatija.GAP_HOLATLARI for g in gaplar)):
                return Response({"gaplar": f"Gap holatlari ro‘yxati: {', '.join(ListeningNatija.GAP_HOLATLARI)}"},
                                status=400)
            ball, jami = gaplar.count("correct"), len(gaplar)
        else:
            ball = _butun(request.data.get("ball"))
            jami = _butun(request.data.get("jami"))
        if jami is None or ball is None or not 1 <= jami <= MAKS_GAP or not 0 <= ball <= jami:
            return Response({"ball": "0 ≤ ball ≤ jami, 1 ≤ jami bo‘lishi kerak"}, status=400)
        tugallangan = request.data.get("tugallangan", True) is not False
        r = ListeningNatija.objects.create(talaba=request.user, toplam=toplam, dars_n=n, ball=ball, jami=jami,
                                           gaplar=gaplar, tugallangan=tugallangan)
        return Response({"id": r.id, "ball": ball, "jami": jami, "tugallangan": tugallangan}, status=201)
