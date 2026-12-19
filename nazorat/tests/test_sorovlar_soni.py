"""QM-2.13 / NFT-1: SQL so‘rovlar soni o‘quvchilar va ustunlar soniga bog‘liq emas.

`force_authenticate` ishlatiladi — faqat view’ning o‘z so‘rovlari sanaladi. Haqiqiy JWT bilan
autentifikatsiya qatlami (`KorishRejimliJWTAuthentication`: foydalanuvchi, `Markaz`, qurilma kaliti,
seans, faollik) bunga qo‘shimcha so‘rov beradi; u har endpointda bir xil va panelga bog‘liq emas.

`accounts.middleware` jarayonda daqiqada bir marta zaxira, audio va savat tekshiruvini qiladi (so‘rov
oqimida so‘rov va fon oqimi). U ham panelga tegishli emas — o‘lchash paytida o‘chiriladi."""

from contextlib import ExitStack
from unittest import mock

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from accounts.models import User
from courses.models import KursSozYechim, KursTestOchilishi

from . import yordamchi as y

A2_CHEGARA = 18
A3_CHEGARA = 20


class SorovlarSoniTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.markaz = y.markaz_yarat()
        cls.ustoz = y.user_yarat(User.Role.TEACHER, cls.markaz)
        cls.daraja = y.daraja_yarat(cls.markaz)
        cls.mashqlar = []
        for i in (1, 2, 3):
            unit, b = y.unit_yarat(cls.daraja, i)
            cls.mashqlar += [y.mashq_yarat(b["students_book"], 10), y.mashq_yarat(b["students_book"], 8),
                             y.mashq_yarat(b["workbook"], 10), y.mashq_yarat(b["tests"], 5)]
            cls.vocab = b["vocabulary"]
            cls.tests_tugun = b["tests"]
        cls.ielts_daraja = y.daraja_yarat(cls.markaz, "SINOV IELTS")
        cambridge = y.papka_yarat(cls.markaz)  # Matn-TZ 944: IELTS ustunlari — shu papka testlari
        cls.testlar = [y.ielts_test_yarat(cls.markaz, f"SINOV T{i}", bolim, papka=cambridge) for i, bolim in
                       enumerate(("reading", "listening", "reading"))]
        cls.guruhlar = {}
        for n in (5, 40):
            for rejim, daraja in (("kurs", cls.daraja), ("ielts", cls.ielts_daraja)):
                g = y.guruh_yarat(cls.markaz, cls.ustoz, daraja)
                KursTestOchilishi.objects.create(tugun=cls.tests_tugun, guruh=g, ochilgan=y.kun_oldin(5))
                talabalar = [cls._toldir(g, k) for k in range(n)]
                cls.guruhlar[(rejim, n)] = (g, talabalar)

    @classmethod
    def _toldir(cls, guruh, k):
        t = y.talaba_yarat()
        y.azo_qil(guruh, t, kun=40, boshlanish_unit=None)
        for i, m in enumerate(cls.mashqlar):
            if (i + k) % 5 == 0:
                y.yechim(t, m, 0, vaqt=y.kun_oldin(3), bosh=True)
            y.yechim(t, m, (i + k) % (len(m.savollar) + 1), vaqt=y.kun_oldin(2 + i % 3))
            if i % 2:
                y.yechim(t, m, len(m.savollar), vaqt=y.kun_oldin(1))
        for j, test in enumerate(cls.testlar):
            y.test_yechim(t, test, 10 + j + k % 7, 40, vaqt=y.kun_oldin(4 + j), band=5.5)
        y.test_yechim(t, cls.testlar[0], 0, 40, vaqt=y.kun_oldin(1), bosh=True)
        y.writing_yarat(t, vaqt=y.kun_oldin(6))
        y.speaking_yarat(t, vaqt=y.kun_oldin(7))
        y.vaqtni_qoy(KursSozYechim.objects.create(talaba=t, tugun=cls.vocab, ball=3, jami=5), y.kun_oldin(2))
        return t

    def sorovlar(self, url):
        c = y.tez_mijoz(self.ustoz)
        with ExitStack() as stack:
            for nom in ("accounts.zaxira.fonda_tekshir", "assessment.audio_tozalash.fonda_tekshir",
                        "accounts.savat.fonda_tekshir"):
                stack.enter_context(mock.patch(nom))
            with CaptureQueriesContext(connection) as q:
                j = c.get(url)
        self.assertEqual(j.status_code, 200, j.data)
        return len(q), j.data

    def test_a2_soni_bir_xil_va_chegarada(self):
        for rejim in ("kurs", "ielts"):
            kichik, d5 = self.sorovlar(y.matritsa_url(self.guruhlar[(rejim, 5)][0]))
            katta, d40 = self.sorovlar(y.matritsa_url(self.guruhlar[(rejim, 40)][0]))
            self.assertEqual(len(d5["talabalar"]), 5)
            self.assertEqual(len(d40["talabalar"]), 40)
            self.assertTrue(d40["ustunlar"])
            self.assertEqual(kichik, katta, f"A-2 {rejim}: 5 o‘quvchida {kichik}, 40 tasida {katta}")
            self.assertLessEqual(katta, A2_CHEGARA, f"A-2 {rejim}: {katta} so‘rov")

    def test_a3_soni_bir_xil_va_chegarada(self):
        for rejim in ("kurs", "ielts"):
            g5, t5 = self.guruhlar[(rejim, 5)]
            g40, t40 = self.guruhlar[(rejim, 40)]
            kichik, d5 = self.sorovlar(y.karta_url(g5, t5[0]))
            katta, d40 = self.sorovlar(y.karta_url(g40, t40[-1]))
            self.assertTrue(d40["tarix"])
            self.assertEqual(kichik, katta, f"A-3 {rejim}: {kichik} va {katta}")
            self.assertLessEqual(katta, A3_CHEGARA, f"A-3 {rejim}: {katta} so‘rov")

    def test_a1_bitta_sorov(self):
        soni, data = self.sorovlar("/api/nazorat/filtrlar/")
        self.assertEqual(len(data["guruhlar"]), 4)
        self.assertEqual(soni, 1)
