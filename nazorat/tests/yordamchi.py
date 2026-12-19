"""Nazorat testlari uchun fixture quruvchilar. Hamma foydalanuvchi soxta (`SINOV_` prefiksi), haqiqiy
o‘quvchi ma’lumoti yo‘q. `crm` statik import qilinmaydi (`crm.tests.IzolyatsiyaTest` `nazorat`ni ham
tekshiradi) — CRM modellari `django.apps` orqali olinadi."""

from datetime import timedelta
from itertools import count

from django.apps import apps as django_apps
from django.utils import timezone
from rest_framework.test import APIClient

from academics.models import Guruh, GuruhAzoligi
from accounts.models import Markaz, User
from accounts.tests import qurilmali_kalit
from assessment.models import SpeakingTekshiruv, WritingTekshiruv
from courses.models import KursMashq, KursMashqYechim, KursTugun
from courses.unit_qurish import unit_ichki_tuzilmasini_yarat
from exercises.models import ImtihonTest, TestPapkasi, TestYechim

_raqam = count(1)


def hozir():
    return timezone.now()


def kun_oldin(kun, soat=0):
    return timezone.now() - timedelta(days=kun, hours=soat)


def markaz_yarat(nomi="SINOV markaz"):
    return Markaz.objects.create(name=nomi)


def user_yarat(rol, markaz=None, ism="", **qoshimcha):
    n = next(_raqam)
    # Parolsiz (`password=None` — yaroqsiz parol): PBKDF2 xeshi har foydalanuvchiga ~0,5 s olardi,
    # JWT bilan kirishga esa parol kerak emas.
    return User.objects.create_user(
        username=f"SINOV_{rol}_{n}", password=None, role=rol, markaz=markaz, first_name=ism or f"Ism{n}",
        **qoshimcha,
    )


def talaba_yarat(ism="", **qoshimcha):
    return user_yarat(User.Role.STUDENT, ism=ism, **qoshimcha)


def daraja_yarat(markaz, nomi="SINOV Beginner"):
    fan = KursTugun.objects.create(markaz=markaz, nomi="SINOV fan")
    return KursTugun.objects.create(markaz=markaz, nomi=nomi, parent=fan)


def unit_yarat(daraja, tartib, nomi=None):
    """Unit va uning ichki tuzilmasi (SB, WB, Vocabulary, Tests, Games). Qaytaradi (unit, {kalit: tugun})."""
    unit = KursTugun.objects.create(
        markaz=daraja.markaz, parent=daraja, nomi=nomi or f"Unit {tartib}", tartib=tartib, unit_darsi=True,
        kalit=f"unit{tartib}_{next(_raqam)}",
    )
    unit_ichki_tuzilmasini_yarat(unit)
    return unit, {b.kalit: b for b in unit.children.all()}


def mashq_yarat(tugun, savol_soni, tartib=0):
    return KursMashq.objects.create(
        tugun=tugun, tartib=tartib,
        savollar=[{"savol": f"S{i}", "togri": "a"} for i in range(savol_soni)],
    )


def vaqtni_qoy(obyekt, vaqt):
    type(obyekt).objects.filter(pk=obyekt.pk).update(created_at=vaqt)
    obyekt.created_at = vaqt
    return obyekt


def yechim(talaba, mashq, ball, jami=None, vaqt=None, bosh=False):
    """Kurs mashqi urinishi. `bosh=True` — hamma javob bo‘sh (ball 0)."""
    jami = len(mashq.savollar) if jami is None else jami
    if bosh:
        javoblar, ball = [""] * jami, 0
    else:
        javoblar = ["a"] * ball + ["b"] * (jami - ball)
    y = KursMashqYechim.objects.create(talaba=talaba, mashq=mashq, javoblar=javoblar, ball=ball, jami=jami,
                                       natijalar=[])
    return vaqtni_qoy(y, vaqt or kun_oldin(1))


def ielts_test_yarat(markaz, nomi="SINOV Reading", bolim="reading", papka=None):
    return ImtihonTest.objects.create(name=nomi, bolim=bolim, markaz=markaz, papka=papka)


def papka_yarat(markaz, nomi="Cambridge", parent=None, tartib=0):
    """«IELTS testlari» papkasi (Matn-TZ 944: «Cambridge», «IELTS CDI full mock» — matritsa vazifalari)."""
    return TestPapkasi.objects.create(markaz=markaz, nomi=nomi, parent=parent, tartib=tartib)


def test_yechim(talaba, test, ball, jami=40, vaqt=None, bosh=False, band=None):
    javoblar = [""] * jami if bosh else ["x"] * jami
    y = TestYechim.objects.create(talaba=talaba, test=test, javoblar=javoblar, ball=0 if bosh else ball,
                                  jami=jami, natijalar=[], band=band)
    return vaqtni_qoy(y, vaqt or kun_oldin(1))


def writing_yarat(talaba, band=6.0, vaqt=None, holat=WritingTekshiruv.Holat.TAYYOR):
    y = WritingTekshiruv.objects.create(talaba=talaba, matn="SINOV matn", holat=holat, overall_band=band)
    return vaqtni_qoy(y, vaqt or kun_oldin(1))


def speaking_yarat(talaba, band=6.0, vaqt=None):
    y = SpeakingTekshiruv.objects.create(talaba=talaba, rejim="matn", overall_band=band)
    return vaqtni_qoy(y, vaqt or kun_oldin(1))


def guruh_yarat(markaz, oqituvchi=None, daraja=None, nomi=None, faol=True):
    return Guruh.objects.create(name=nomi or f"SINOV G{next(_raqam)}", markaz=markaz, oqituvchi=oqituvchi,
                                daraja=daraja, faol=faol)


def azo_qil(guruh, talaba, kun=20, boshlanish_unit=None):
    a = GuruhAzoligi.objects.create(guruh=guruh, talaba=talaba, boshlanish_unit=boshlanish_unit)
    return vaqtni_qoy(a, kun_oldin(kun))


def yordamchi_qil(guruh, oqituvchi, turi="yordamchi"):
    GuruhOqituvchi = django_apps.get_model("crm", "GuruhOqituvchi")
    return GuruhOqituvchi.objects.create(guruh=guruh, oqituvchi=oqituvchi, turi=turi)


def mijoz(user):
    """Haqiqiy JWT bilan (autentifikatsiya qatlami ham ishlaydi)."""
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {qurilmali_kalit(user).access_token}")
    return c


def tez_mijoz(user):
    """`force_authenticate` — SQL soni testlari uchun: faqat view’ning o‘z so‘rovlari sanaladi."""
    c = APIClient()
    c.force_authenticate(user=user)
    return c


def matritsa_url(guruh, **params):
    url = f"/api/nazorat/guruhlar/{guruh.id}/matritsa/"
    if params:
        url += "?" + "&".join(f"{k}={v}" for k, v in params.items())
    return url


def karta_url(guruh, talaba, **params):
    url = f"/api/nazorat/guruhlar/{guruh.id}/talabalar/{talaba.id}/"
    if params:
        url += "?" + "&".join(f"{k}={v}" for k, v in params.items())
    return url
