"""Bo'sh urinish XP bermaydi va «birinchi urinish» o'rnini band qilmaydi (2026-12-15, PR-0; TZ BR-10.2,
QM-10.1…10.4).

Muammo: o'quvchi mashqni birinchi marta bo'sh yuborsa, XP yozuvi 0 bilan band bo'lardi va keyin to'g'ri
yechsa ham XP ololmasdi. Haqiqiy javobli 0 ball esa avvalgidek «birinchi urinish» bo'lib qoladi."""

from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import Markaz, User
from courses.models import KursMashq, KursMashqYechim, KursTugun
from exercises.models import ImtihonTest, Mashq, MashqYechim, TestYechim
from gamification.models import XPYozuv, jami_xp
from gamification.views import oy_boshi

BOSH_10 = [""] * 10
TOGRI_10 = ["a"] * 10


class BoshJavoblarmiTest(TestCase):
    """`bosh_javoblarmi` — TZ BR-3 ta'rifi (rekursiv)."""

    def bosh(self, javoblar):
        from exercises.models import bosh_javoblarmi

        return bosh_javoblarmi(javoblar)

    def test_bosh_qiymatlar(self):
        for qiymat in (None, "", "   ", "\n\t", [], {}, ["", "  "], [None, ""], [["", " "], ""],
                       {"1": "", "2": None}, [[], {}], [{"a": [" "]}]):
            with self.subTest(qiymat=qiymat):
                self.assertTrue(self.bosh(qiymat))

    def test_bosh_emas_qiymatlar(self):
        for qiymat in ("a", [" a "], ["", "b"], [["", "x"]], {"1": "", "2": "c"}, 0, False, [0], [False],
                       ["", 0], 1.5, [["", ["", "z"]]]):
            with self.subTest(qiymat=qiymat):
                self.assertFalse(self.bosh(qiymat))


class Asos(TestCase):
    def setUp(self):
        self.markaz = Markaz.objects.create()
        fan = KursTugun.objects.create(markaz=self.markaz, nomi="Ingliz tili", kalit="ingliz", tartib=1)
        unit = KursTugun.objects.create(parent=fan, markaz=self.markaz, nomi="Unit 1", kalit="u1", tartib=1)
        self.kmashq = KursMashq.objects.create(tugun=unit)
        self.test_r = ImtihonTest.objects.create(name="Reading 1", bolim="reading", markaz=self.markaz)
        self.ali = User.objects.create_user(username="ali", password="x", role=User.Role.STUDENT)

    def kurs(self, ball, javoblar, jami=10):
        return KursMashqYechim.objects.create(talaba=self.ali, mashq=self.kmashq, javoblar=javoblar, ball=ball,
                                              jami=jami, natijalar=[])

    def imtihon(self, javoblar, band, ball=20):
        return TestYechim.objects.create(talaba=self.ali, test=self.test_r, javoblar=javoblar, ball=ball, jami=40,
                                         natijalar=[], band=band)

    def yozuvlar(self, sabab):
        return XPYozuv.objects.filter(talaba=self.ali, sabab=sabab)

    def eski_yozuv(self, sabab, manba_id, miqdor):
        """PR-0 dan oldingi kod bo'sh urinishdan qoldirgan yozuv (o'tgan oyga surilgan)."""
        y = XPYozuv.objects.create(talaba=self.ali, sabab=sabab, manba_id=manba_id, miqdor=miqdor,
                                   tur="kurs" if sabab == "kurs_mashq" else "ielts")
        XPYozuv.objects.filter(pk=y.pk).update(created_at=oy_boshi() - timedelta(days=3))
        return y


class KursMashqBoshUrinishTest(Asos):
    def test_qm_10_1_bosh_urinish_yozuv_yaratmaydi_keyingi_togri_xp_oladi(self):
        self.kurs(0, BOSH_10)
        self.assertFalse(XPYozuv.objects.filter(talaba=self.ali).exists())
        self.kurs(10, TOGRI_10)
        self.assertEqual(self.yozuvlar("kurs_mashq").get().miqdor, 10)
        self.assertEqual(self.yozuvlar("kurs_mukammal").get().miqdor, 5)
        self.assertEqual(jami_xp(self.ali), 15)

    def test_qm_10_1_api_orqali(self):
        self.kmashq.savollar = [{"savol": f"q{i}", "togri": "a"} for i in range(10)]
        self.kmashq.save()
        c = APIClient()
        c.force_authenticate(self.ali)
        url = f"/api/kurslar/mashq/{self.kmashq.id}/yechish/"
        self.assertEqual(c.post(url, {"javoblar": BOSH_10}, format="json").status_code, 200)
        self.assertEqual(jami_xp(self.ali), 0)
        self.assertEqual(c.post(url, {"javoblar": TOGRI_10}, format="json").status_code, 200)
        self.assertEqual(jami_xp(self.ali), 15)

    def test_qm_10_2_haqiqiy_nol_keyin_togri_xp_bermaydi(self):
        self.kurs(0, ["x"] * 10)
        self.kurs(10, TOGRI_10)
        self.assertEqual(self.yozuvlar("kurs_mashq").get().miqdor, 0)
        self.assertFalse(self.yozuvlar("kurs_mukammal").exists())
        self.assertEqual(jami_xp(self.ali), 0)

    def test_qm_10_2_bosh_haqiqiy_nol_keyin_togri_xp_bermaydi(self):
        self.kurs(0, BOSH_10)
        self.kurs(0, ["x"] * 10)  # birinchi haqiqiy urinish — 0 ball, yozuv 0
        self.kurs(10, TOGRI_10)
        self.assertEqual(jami_xp(self.ali), 0)

    def test_qm_10_3_eski_bosh_yozuv_7_ga_yangilanadi(self):
        self.kurs(0, BOSH_10)
        eski = self.eski_yozuv("kurs_mashq", self.kmashq.id, 0)
        yechim = self.kurs(7, ["a"] * 7 + ["x"] * 3)
        y = self.yozuvlar("kurs_mashq").get()
        self.assertEqual((y.pk, y.miqdor), (eski.pk, 7))
        self.assertEqual(y.created_at, yechim.created_at)  # XP haqiqiy yechilgan oyga o'tadi
        self.assertFalse(self.yozuvlar("kurs_mukammal").exists())

    def test_qm_10_3_eski_bosh_yozuv_10_ga_va_bonus(self):
        self.kurs(0, BOSH_10)
        self.eski_yozuv("kurs_mashq", self.kmashq.id, 0)
        self.kurs(10, TOGRI_10)
        self.assertEqual(self.yozuvlar("kurs_mashq").get().miqdor, 10)
        self.assertEqual(self.yozuvlar("kurs_mukammal").get().miqdor, 5)
        self.assertEqual(XPYozuv.objects.filter(talaba=self.ali).count(), 2)  # yangi asosiy yozuv qo'shilmadi

    def test_qm_10_3_yangilangandan_keyin_keyingi_urinish_xp_bermaydi(self):
        self.kurs(0, BOSH_10)
        self.eski_yozuv("kurs_mashq", self.kmashq.id, 0)
        self.kurs(4, ["a"] * 4 + ["x"] * 6)
        self.kurs(10, TOGRI_10)
        self.assertEqual(jami_xp(self.ali), 4)

    def test_yangilangan_xp_shu_oy_reytingiga_tushadi(self):
        self.kurs(0, BOSH_10)
        self.eski_yozuv("kurs_mashq", self.kmashq.id, 0)
        self.kurs(7, ["a"] * 7 + ["x"] * 3)
        self.assertEqual(XPYozuv.objects.filter(talaba=self.ali, created_at__gte=oy_boshi()).count(), 1)

    def test_ball_bor_bosh_javoblar_bosh_urinish_emas(self):
        # Frontend javoblarni boshqa shaklda yuborsa ham ball > 0 bo'lgan urinish XP'dan mahrum qilmaydi.
        self.kurs(3, [])
        self.assertEqual(self.yozuvlar("kurs_mashq").get().miqdor, 3)


class TestBoshUrinishTest(Asos):
    def test_qm_10_4_bosh_urinish_xp_bermaydi(self):
        self.imtihon([""] * 40, Decimal("2.0"), ball=0)
        self.assertFalse(XPYozuv.objects.filter(talaba=self.ali).exists())
        self.imtihon(["a"] * 40, Decimal("6.5"))
        self.assertEqual(self.yozuvlar("test_yechildi").get().miqdor, 10 + 26)

    def test_qm_10_4_eski_bosh_yozuv_qayta_hisoblanadi(self):
        self.imtihon([""] * 40, Decimal("2.0"), ball=0)
        eski = self.eski_yozuv("test_yechildi", self.test_r.id, 18)  # 10 + 2.0 x 4
        yechim = self.imtihon(["a"] * 40, Decimal("6.5"))
        y = self.yozuvlar("test_yechildi").get()
        self.assertEqual((y.pk, y.miqdor, y.created_at), (eski.pk, 36, yechim.created_at))

    def test_qm_10_4_haqiqiy_past_urinishdan_keyin_xp_yoq(self):
        self.imtihon(["x"] * 40, Decimal("2.0"), ball=0)
        self.imtihon(["a"] * 40, Decimal("8.0"))
        self.assertEqual(self.yozuvlar("test_yechildi").get().miqdor, 18)


class NamunaviyMashqBoshUrinishTest(Asos):
    def setUp(self):
        super().setUp()
        self.mashq = Mashq.objects.create(name="M", bolim="reading", tur="multiple_choice", markaz=self.markaz,
                                          korinish="public", savollar=[{"savol": "q", "togri": "a"}])

    def yech(self, javob):
        return MashqYechim.yechish(self.ali, self.mashq, [javob])

    def test_bosh_urinish_xp_bermaydi_keyingisi_beradi(self):
        self.yech("")
        self.assertEqual(jami_xp(self.ali), 0)
        self.yech("a")
        self.assertEqual(jami_xp(self.ali), 15)

    def test_haqiqiy_xato_urinishdan_keyin_xp_yoq(self):
        self.yech("b")
        self.yech("a")
        self.assertEqual(jami_xp(self.ali), 10)
