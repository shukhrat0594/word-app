"""`nazorat.hisob` ning kichik qoidalari: yaxlitlash, bo‘sh urinish, 1-urinish, davr chegarasi.

Kutilgan sonlar qo‘lda hisoblangan (izohlarda), servisning o‘zidan olinmaydi."""

from datetime import date, datetime, timedelta
from types import SimpleNamespace

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from gamification.signals import bosh_urinishmi as pr0_bosh_urinishmi
from nazorat import hisob
from nazorat.hisob import Urinish, davr_yarat, element_natijasi, foiz, unit_katagi

from . import yordamchi as y


def _vaqt(kun, soat=12):
    return timezone.make_aware(datetime(2026, 12, kun, soat))


class FoizTest(SimpleTestCase):
    def test_yarmi_yuqoriga(self):
        self.assertEqual(foiz(54, 68), 79)  # 79,41
        self.assertEqual(foiz(1, 8), 13)  # 12,5 -> 13 (bankir yaxlitlashi 12 berardi)
        self.assertEqual(foiz(157, 200), 79)  # 78,5 -> 79
        self.assertEqual(foiz(0, 10), 0)
        self.assertIsNone(foiz(0, 0))


class BoshUrinishTest(SimpleTestCase):
    """BR-3: PR-0 qoidasi (`gamification.signals.bosh_urinishmi`) bilan bir xil."""

    HOLATLAR = [
        (0, ["", "  "], True),
        (0, [["", ""], {"a": " "}], True),
        (0, None, True),
        (0, ["a", ""], False),
        (0, [0], False),  # son — javob
        (3, ["", ""], False),  # ball > 0 — javob bor deb olinadi (PR-0)
    ]

    def test_pr0_bilan_bir_xil(self):
        for ball, javoblar, kutilgan in self.HOLATLAR:
            with self.subTest(ball=ball, javoblar=javoblar):
                self.assertEqual(hisob.bosh_urinishmi(ball, javoblar), kutilgan)
                self.assertEqual(pr0_bosh_urinishmi(SimpleNamespace(ball=ball, javoblar=javoblar)), kutilgan)


class ElementNatijasiTest(SimpleTestCase):
    def setUp(self):
        self.davr = davr_yarat(date(2026, 12, 1), date(2026, 12, 10), hozir=_vaqt(15))

    def test_birinchi_bosh_bolmagan_urinish_eng_yaxshi_oxirgi(self):
        ur = [
            Urinish(_vaqt(2), 1, 0, 10, True),  # bo‘sh — 1-urinish emas
            Urinish(_vaqt(3), 2, 4, 10, False),
            Urinish(_vaqt(4), 3, 9, 10, False),
            Urinish(_vaqt(5), 4, 6, 10, False),
            Urinish(_vaqt(12), 5, 10, 10, False),  # `gacha` dan keyin — kirmaydi (BR-12)
        ]
        n = element_natijasi(ur, self.davr)
        self.assertEqual(n.birinchi.id, 2)
        self.assertEqual(n.eng_yaxshi.id, 3)
        self.assertEqual(n.oxirgi.id, 4)
        self.assertEqual((n.soni, n.bosh_soni, n.bosh_davrda), (3, 1, 1))
        self.assertTrue(n.qayta_otdi)  # 9/10 = 90% ≥ 70

    def test_qayta_otish_chegarasi(self):
        ur = [Urinish(_vaqt(3), 1, 2, 10, False), Urinish(_vaqt(4), 2, 13, 20, False)]  # 65%
        self.assertFalse(element_natijasi(ur, self.davr).qayta_otdi)
        ur.append(Urinish(_vaqt(5), 3, 14, 20, False))  # 70% — chegarada
        self.assertTrue(element_natijasi(ur, self.davr).qayta_otdi)

    def test_davrdan_oldingi_bosh_urinish_davrdagi_songa_kirmaydi(self):
        ur = [Urinish(_vaqt(1) - timedelta(days=3), 1, 0, 10, True), Urinish(_vaqt(3), 2, 0, 10, True)]
        n = element_natijasi(ur, self.davr)
        self.assertEqual((n.bosh_soni, n.bosh_davrda), (2, 1))
        self.assertIsNone(n.birinchi)


class UnitKatagiFormulaTest(SimpleTestCase):
    """BR-4 jadvali — sof funksiya darajasida (API darajasidagi misol: test_matritsa)."""

    def _n(self, ball, jami, eng=None):
        return hisob.ElementNatijasi(
            birinchi=Urinish(_vaqt(3), 1, ball, jami, False),
            eng_yaxshi=Urinish(_vaqt(3), 1, eng if eng is not None else ball, jami, False), soni=1)

    def test_holatlar(self):
        el = [1, 2]
        self.assertEqual(unit_katagi(el, {})["holat"], "boshlanmagan")
        self.assertEqual(unit_katagi(el, {1: hisob.ElementNatijasi(bosh_soni=1)})["holat"], "bosh")
        # Matn-TZ 855: 1/2 bajarilgan (qamrov 50%), 8/10 = 80% — rang 1-urinish baliga qarab, yashil
        # (chala — punktir bilan alohida belgilanadi)
        k = unit_katagi(el, {1: self._n(8, 10)})
        self.assertEqual((k["holat"], k["togri"], k["chala"], k["bajarilgan_foiz"]), ("yashil", 80, True, 50))
        # to‘liq, (7+7)/20 = 70% — yashil
        self.assertEqual(unit_katagi(el, {1: self._n(7, 10), 2: self._n(7, 10)})["holat"], "yashil")
        # to‘liq, (7+6)/20 = 65% — sariq
        self.assertEqual(unit_katagi(el, {1: self._n(7, 10), 2: self._n(6, 10)})["holat"], "sariq")
        # (5+4)/20 = 45% — qizil
        self.assertEqual(unit_katagi(el, {1: self._n(5, 10), 2: self._n(4, 10)})["holat"], "qizil")

    def test_kam_qamrov_boshlangan(self):
        """Matn-TZ 855: 1/15 bajarib 100% olgan — rangsiz «boshlangan», katta yashil 100% emas."""
        el = list(range(1, 16))
        k = unit_katagi(el, {1: self._n(10, 10)})
        self.assertEqual((k["holat"], k["togri"], k["bajarilgan"], k["jami"]), ("boshlangan", 100, 1, 15))
        # 7/15 = 46,7% < 50% — hali «boshlangan»; 8/15 = 53% — rang balga qarab
        self.assertEqual(unit_katagi(el, {i: self._n(10, 10) for i in range(1, 8)})["holat"], "boshlangan")
        self.assertEqual(unit_katagi(el, {i: self._n(10, 10) for i in range(1, 9)})["holat"], "yashil")
        # Faqat bo‘sh yuborilgan elementlar soni alohida
        k = unit_katagi(el, {1: hisob.ElementNatijasi(bosh_soni=2), 2: hisob.ElementNatijasi(bosh_soni=1)})
        self.assertEqual((k["holat"], k["bosh"], k["bosh_elementlar"]), ("bosh", 3, 2))


class UnitKodiTest(SimpleTestCase):
    def test_kod(self):
        self.assertEqual(hisob.unit_kodi("Unit 2 — Work and family life", 5), "U2")
        self.assertEqual(hisob.unit_kodi("Kirish", 3), "U3")


class BoshTekshiruvSorovTest(TestCase):
    """`BOSH_TEKSHIRUV` (Case): javoblar faqat ball 0 bo‘lgan urinishda o‘qiladi, natija to‘g‘ri."""

    def test_bazadan_bosh_urinish_ajratiladi(self):
        markaz = y.markaz_yarat()
        daraja = y.daraja_yarat(markaz)
        _, b = y.unit_yarat(daraja, 1)
        m = y.mashq_yarat(b["students_book"], 3)
        t = y.talaba_yarat()
        y.yechim(t, m, 0, vaqt=y.kun_oldin(3), bosh=True)
        y.yechim(t, m, 0, vaqt=y.kun_oldin(2))  # haqiqiy 0: javob yozilgan, hammasi xato
        y.yechim(t, m, 2, vaqt=y.kun_oldin(1))
        ur = hisob.kurs_urinishlari([t.id], [m.id])[(t.id, m.id)]
        self.assertEqual([u.bosh for u in ur], [True, False, False])
        self.assertEqual([u.ball for u in ur], [0, 0, 2])
