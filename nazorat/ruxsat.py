"""Nazorat paneli doirasi: kim qaysi guruhni ko‘radi va kim yoza oladi (TZ 2-bo‘lim).

Qoidalar:

- Owner va Administrator — `boshqaruv`: markaz belgilangan bo‘lsa shu markazning, belgilanmagan
  bo‘lsa (masalan Owner «Ko‘rish rejimi»da administrator bo‘lib turganda) hamma faol guruhlar.
  Yoza oladi.
- Head Teacher — `kuzatuvchi`: xuddi shu doira, faqat o‘qiydi (Q-4). Yozish so‘rovlarini mavjud
  `accounts.authentication.head_teacher_rolini_qol` o‘zi 403 bilan to‘xtatadi (BR-11.4).
- O‘qituvchi — `Guruh.oqituvchi` bo‘lgan faol guruhlarida `asosiy` (yoza oladi); CRM’da shu guruhga
  biriktirilgan, lekin `Guruh.oqituvchi` bo‘lmagan guruhlarida `yordamchi` (faqat o‘qiydi, Q-3).
  CRM ilovasi o‘rnatilmagan bo‘lsa yordamchi doirasi bo‘sh.
- Talaba, ota-ona, oddiy foydalanuvchi — 403. Doiradan tashqaridagi yoki arxiv guruh — 404 (TQ-2, TQ-3).

`crm` modeli faqat runtime’da olinadi (`django.apps`) — statik import yo‘q (NFT-8).
"""

from django.apps import apps as django_apps
from django.db.models import Case, CharField, Count, Exists, OuterRef, Q, Value, When
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated

from academics.models import Guruh, GuruhAzoligi
from accounts.models import User
from accounts.permissions import owner_mi
from courses.models import KursTugun

ROL_ASOSIY = "asosiy"
ROL_YORDAMCHI = "yordamchi"
ROL_BOSHQARUV = "boshqaruv"
ROL_KUZATUVCHI = "kuzatuvchi"
YOZA_OLADIGAN_ROLLAR = (ROL_ASOSIY, ROL_BOSHQARUV)

RUXSAT_YOQ = "Ruxsat yo‘q"
GURUH_TOPILMADI = "Guruh topilmadi"
TALABA_TOPILMADI = "Talaba topilmadi"


def panel_turi(user):
    """Foydalanuvchining paneldagi umumiy turi yoki `None` (panelga kira olmaydi).

    `owner_mi` simulyatsiyaga bo‘ysunadi: Owner «Ko‘rish rejimi»da o‘qituvchi bo‘lsa — o‘qituvchi
    (hech bir guruhning o‘qituvchisi emas, ro‘yxat bo‘sh — TZ 2.1)."""
    if owner_mi(user) or user.role == User.Role.ADMIN:
        return ROL_BOSHQARUV
    if user.role == User.Role.HEAD_TEACHER:
        return ROL_KUZATUVCHI
    if user.role == User.Role.TEACHER:
        return User.Role.TEACHER
    return None


def yoza_oladimi(rol):
    return rol in YOZA_OLADIGAN_ROLLAR


class PanelRuxsati(IsAuthenticated):
    """Anonim — 401 (DRF, JWT sarlavhasi bilan); panel roli yo‘q — 403 `{"detail":"Ruxsat yo‘q"}`."""

    message = RUXSAT_YOQ

    def has_permission(self, request, view):
        return super().has_permission(request, view) and panel_turi(request.user) is not None


def _yordamchi_guruh_idlari(user):
    """CRM’da o‘qituvchi sifatida biriktirilgan guruhlar (`crm.GuruhOqituvchi`, turidan qat’i
    nazar) — subquery. CRM o‘rnatilmagan bo‘lsa `None`."""
    if not django_apps.is_installed("crm"):
        return None
    GuruhOqituvchi = django_apps.get_model("crm", "GuruhOqituvchi")
    return GuruhOqituvchi.objects.filter(oqituvchi_id=user.pk).values("guruh_id")


def doiradagi_guruhlar(user):
    """Foydalanuvchi doirasidagi FAOL guruhlar, har biriga `panel_rol` annotatsiyasi bilan.

    Bitta SQL so‘rovi (yordamchi subquery ichida)."""
    turi = panel_turi(user)
    qs = Guruh.objects.filter(faol=True)
    if turi in (ROL_BOSHQARUV, ROL_KUZATUVCHI):
        if user.markaz_id:
            qs = qs.filter(markaz_id=user.markaz_id)
        return qs.annotate(panel_rol=Value(turi, output_field=CharField()))
    if turi == User.Role.TEACHER:
        shart = Q(oqituvchi_id=user.pk)
        yordamchi = _yordamchi_guruh_idlari(user)
        if yordamchi is not None:
            shart |= Q(id__in=yordamchi)
        return qs.filter(shart).annotate(panel_rol=Case(
            When(oqituvchi_id=user.pk, then=Value(ROL_ASOSIY)),
            default=Value(ROL_YORDAMCHI),
            output_field=CharField(),
        ))
    return qs.none().annotate(panel_rol=Value("", output_field=CharField()))


def filtr_guruhlari(user):
    """A-1 uchun: doiradagi guruhlar daraja, rejim va faol talabalar soni bilan (bitta so‘rov)."""
    unitli = KursTugun.objects.filter(parent_id=OuterRef("daraja_id"), unit_darsi=True)
    return (
        doiradagi_guruhlar(user)
        .select_related("daraja")
        .annotate(
            unitli=Exists(unitli),
            talaba_soni=Count(
                "guruhazoligi",
                filter=Q(guruhazoligi__talaba__is_active=True,
                         guruhazoligi__talaba__role=User.Role.STUDENT),
                distinct=True,
            ),
        )
        .order_by("name", "id")
    )


def guruh_ol_yoki_404(user, guruh_id):
    """Doiradagi faol guruh (daraja bilan) yoki 404 — begona, arxiv yoki mavjud bo‘lmagan guruh
    farqlanmaydi (TZ 2.3)."""
    guruh = doiradagi_guruhlar(user).select_related("daraja").filter(pk=guruh_id).first()
    if guruh is None:
        raise NotFound(GURUH_TOPILMADI)
    return guruh


def azolik_ol_yoki_404(guruh, talaba_id):
    """Talabaning shu guruhdagi joriy a’zoligi (faol talaba) yoki 404 — boshqa guruh talabasi ham
    404 (TZ 2.3, QM-2.3)."""
    azolik = (
        GuruhAzoligi.objects.filter(
            guruh=guruh, talaba_id=talaba_id,
            talaba__is_active=True, talaba__role=User.Role.STUDENT,
        )
        .select_related("talaba")
        .first()
    )
    if azolik is None:
        raise NotFound(TALABA_TOPILMADI)
    return azolik
