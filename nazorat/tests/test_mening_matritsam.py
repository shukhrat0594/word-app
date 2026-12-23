"""Matn-TZ 900: talaba bosh sahifasidagi o‘z matritsasi — `GET /api/nazorat/mening-matritsam/`."""

from django.test import TestCase

from accounts.models import User
from courses.models import KursSoz, KursTestOchilishi

from . import yordamchi as y

URL = "/api/nazorat/mening-matritsam/"


class MeningMatritsamTest(TestCase):
    def setUp(self):
        self.markaz = y.markaz_yarat()
        self.ustoz = y.user_yarat(User.Role.TEACHER, self.markaz)
        self.daraja = y.daraja_yarat(self.markaz)
        self.guruh = y.guruh_yarat(self.markaz, self.ustoz, self.daraja, nomi="SINOV A")
        self.unit1, b1 = y.unit_yarat(self.daraja, 1, "Unit 1")
        self.unit2, b2 = y.unit_yarat(self.daraja, 2, "Unit 2")
        self.m1 = y.mashq_yarat(b1["students_book"], 10, tartib=1)
        self.m2 = y.mashq_yarat(b1["workbook"], 10, tartib=2)
        self.m3 = y.mashq_yarat(b2["students_book"], 10, tartib=1)
        self.vocab = b1["vocabulary"]
        KursSoz.objects.create(tugun=self.vocab, tartib=0, en="w", uz="s")
        self.t = y.talaba_yarat("Aziz")
        self.boshqa = y.talaba_yarat("Botir")
        y.azo_qil(self.guruh, self.t)
        y.azo_qil(self.guruh, self.boshqa)
        y.yechim(self.t, self.m1, 8, vaqt=y.kun_oldin(2))
        # Boshqa talaba hammasini yechgan — uning natijasi Aziz kataklariga tushmasligi kerak.
        for m in (self.m1, self.m2, self.m3):
            y.yechim(self.boshqa, m, 10, vaqt=y.kun_oldin(1))

    def ol(self, user):
        j = y.mijoz(user).get(URL)
        return j

    def test_faqat_oz_qatori_havola_va_qulf(self):
        j = self.ol(self.t)
        self.assertEqual(j.status_code, 200, j.data)
        self.assertEqual(len(j.data["guruhlar"]), 1)
        g = j.data["guruhlar"][0]
        self.assertEqual(g["guruh"]["id"], self.guruh.id)
        self.assertNotIn("talabalar", g)
        k1 = g["kataklar"][f"unit:{self.unit1.id}"]
        # Faqat o‘zining natijasi: 1/2 yechilgan, 80%
        self.assertEqual((k1["bajarilgan"], k1["jami"], k1["togri"]), (1, 2, 80))
        # Birinchi bajarilmagan vazifa — m2 (Workbook tuguni)
        self.assertEqual(k1["havola"], {"tugun": self.m2.tugun_id, "mashq": self.m2.id})
        self.assertFalse(k1["qulflangan"])
        kv = g["kataklar"][f"vocab:{self.vocab.id}"]
        self.assertEqual((kv["holat"], kv["havola"]), ("boshlanmagan", {"tugun": self.vocab.id}))
        # Unit 2: Unit 1 hali o‘tilmagan (m2 yechilmagan), lekin Matn-TZ 985 bo‘yicha guruh
        # darajasining hamma Unit’i ochiq — qulf yo‘q, havola birinchi mashqqa.
        k2 = g["kataklar"][f"unit:{self.unit2.id}"]
        self.assertEqual((k2["qulflangan"], k2["havola"], k2["bajarilgan"]),
                         (False, {"tugun": self.m3.tugun_id, "mashq": self.m3.id}, 0))
        self.assertEqual(g["jami"], {"foiz": 80, "bajarilgan": 1, "jami": 4})

    def test_bajarilgan_katakda_havola_yoq_va_qulf_ochiladi(self):
        y.yechim(self.t, self.m2, 9, vaqt=y.kun_oldin(1))
        g = self.ol(self.t).data["guruhlar"][0]
        self.assertIsNone(g["kataklar"][f"unit:{self.unit1.id}"]["havola"])
        k2 = g["kataklar"][f"unit:{self.unit2.id}"]
        self.assertEqual((k2["qulflangan"], k2["havola"]), (False, {"tugun": self.m3.tugun_id, "mashq": self.m3.id}))

    def test_havola_kurslar_tartibida_avval_sb_keyin_wb(self):
        # SB 1-mashq (tartib 1) yechilgan; SB 2-mashq (tartib 3) WB mashqidan (tartib 2) keyin
        # tartiblanadi, lekin Kurslar daraxtida SB → WB: havola SB ning keyingi mashqiga.
        sb2 = y.mashq_yarat(self.m1.tugun, 10, tartib=3)
        k1 = self.ol(self.t).data["guruhlar"][0]["kataklar"][f"unit:{self.unit1.id}"]
        self.assertEqual(k1["havola"], {"tugun": self.m1.tugun_id, "mashq": sb2.id})

    def test_yopiq_unit_testida_havola_yoq(self):
        tests = self.unit1.children.get(kalit="tests")
        t1 = y.mashq_yarat(tests, 5, tartib=1)
        t2 = y.mashq_yarat(tests, 5, tartib=2)
        y.yechim(self.t, t1, 4, vaqt=y.kun_oldin(2))
        ustun = f"unittest:{tests.id}"
        # Guruhga ochilmagan (o‘zi yechgani uchun ustun bor) — Kurslar’da ko‘rinmaydi, havola yo‘q.
        k = self.ol(self.t).data["guruhlar"][0]["kataklar"][ustun]
        self.assertEqual((k["bajarilgan"], k["jami"], k["havola"]), (1, 2, None))
        # Guruhga ochildi — havola yechilmagan test mashqiga.
        KursTestOchilishi.objects.create(tugun=tests, guruh=self.guruh, ochilgan=y.hozir())
        k = self.ol(self.t).data["guruhlar"][0]["kataklar"][ustun]
        self.assertEqual(k["havola"], {"tugun": tests.id, "mashq": t2.id})

    def test_arxiv_guruh_kirmaydi(self):
        arxiv = y.guruh_yarat(self.markaz, self.ustoz, self.daraja, nomi="SINOV arxiv", faol=False)
        y.azo_qil(arxiv, self.t)
        ids = [g["guruh"]["id"] for g in self.ol(self.t).data["guruhlar"]]
        self.assertEqual(ids, [self.guruh.id])

    def test_talaba_bolmasa_403(self):
        self.assertEqual(self.ol(self.ustoz).status_code, 403)

    def test_anonim_401(self):
        from rest_framework.test import APIClient

        self.assertEqual(APIClient().get(URL).status_code, 401)
