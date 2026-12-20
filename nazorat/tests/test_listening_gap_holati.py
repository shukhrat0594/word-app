"""Matn-TZ 964: Listening trainer — har gap holati (correct / wrong / revealed / skipped), tugallanmagan
(«jarayonda») va bo‘sh tashlab ketilgan darslar, matritsa katagi va ustun sarlavhasi ma’lumoti."""

from django.test import TestCase

from accounts.models import User
from exercises.models import ListeningNatija, ListeningVazifa

from . import yordamchi as y

C, W, R, S = "correct", "wrong", "revealed", "skipped"


class ListeningGapHolatiTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.markaz = y.markaz_yarat()
        cls.ustoz = y.user_yarat(User.Role.TEACHER, cls.markaz)
        cls.daraja = y.daraja_yarat(cls.markaz)
        cls.guruh = y.guruh_yarat(cls.markaz, cls.ustoz, cls.daraja)
        cls.t1 = y.talaba_yarat("SINOV A")
        y.azo_qil(cls.guruh, cls.t1)
        cls.v = ListeningVazifa.objects.create(daraja=cls.daraja, toplam="short-stories", dars_n=1,
                                               nomi="First snowfall")

    def yubor(self, **qiymatlar):
        data = {"toplam": "short-stories", "n": 1}
        data.update(qiymatlar)
        return y.tez_mijoz(self.t1).post("/api/listening-natija/", data, format="json")

    def katak(self):
        j = y.tez_mijoz(self.ustoz).get(y.matritsa_url(self.guruh))
        self.assertEqual(j.status_code, 200, j.data)
        return next(t for t in j.data["talabalar"] if t["id"] == self.t1.id)["kataklar"][f"lt:{self.v.id}"]

    # ── API ──

    def test_gap_holatlari_saqlanadi_ball_serverda_sanaladi(self):
        gaplar = [C] * 12 + [W] * 3 + [R] * 4 + [S] * 2
        # brauzer yuborgan ball (21) e’tiborga olinmaydi: javobi ko‘rilgan gap ball bermaydi
        j = self.yubor(gaplar=gaplar, ball=21, jami=21)
        self.assertEqual(j.status_code, 201, j.data)
        r = ListeningNatija.objects.get()
        self.assertEqual((r.ball, r.jami, r.tugallangan, r.gaplar), (12, 21, True, gaplar))

    def test_notogri_gap_holati_rad_etiladi(self):
        self.assertEqual(self.yubor(gaplar=[C, "aldash"]).status_code, 400)
        self.assertEqual(self.yubor(gaplar=[]).status_code, 400)
        self.assertEqual(self.yubor(gaplar="correct").status_code, 400)
        self.assertFalse(ListeningNatija.objects.exists())

    def test_tugallanmagan_urinish_saqlanadi(self):
        self.assertEqual(self.yubor(gaplar=[C, W, R] + [S] * 18, tugallangan=False).status_code, 201)
        self.assertFalse(ListeningNatija.objects.get().tugallangan)

    # ── Matritsa katagi ──

    def test_tugallangan_dars_katagi_va_sonlar(self):
        self.yubor(gaplar=[C] * 12 + [W] * 3 + [R] * 4 + [S] * 2)
        k = self.katak()
        self.assertEqual((k["holat"], k["foiz"], k["ball"], k["jami"]), ("sariq", 57, 12, 21))
        self.assertEqual((k["togri"], k["xato"], k["korilgan"], k["otkazilgan"]), (12, 3, 4, 2))
        self.assertFalse(k["korilgan_kop"])  # 4/21 < 20%

    def test_javob_kop_korilgan_ogohlantirish(self):
        self.yubor(gaplar=[C] * 13 + [R] * 5 + [W] * 3)
        k = self.katak()
        self.assertEqual((k["holat"], k["foiz"], k["korilgan"]), ("sariq", 62, 5))
        self.assertTrue(k["korilgan_kop"])

    def test_jarayonda_katagi(self):
        self.yubor(gaplar=[C, W, R] + [S] * 18, tugallangan=False)
        k = self.katak()
        self.assertEqual((k["holat"], k["bajarilgan"], k["jami"], k["chala"], k["jarayonda"]),
                         ("boshlangan", 3, 21, True, True))
        self.assertIsNone(k["foiz"])

    def test_bosh_tashlab_ketilgan_katagi(self):
        self.yubor(gaplar=[S] * 15)
        k = self.katak()
        self.assertEqual((k["holat"], k["foiz"], k["ball"], k["jami"]), ("bosh", 0, 0, 15))

    def test_tugallangan_urinish_jarayondagidan_ustun(self):
        y.vaqtni_qoy(ListeningNatija.objects.create(talaba=self.t1, toplam="short-stories", dars_n=1, ball=18,
                                                    jami=21, gaplar=[C] * 18 + [W] * 3), y.kun_oldin(2))
        y.vaqtni_qoy(ListeningNatija.objects.create(talaba=self.t1, toplam="short-stories", dars_n=1, ball=1,
                                                    jami=21, gaplar=[C] + [S] * 20, tugallangan=False),
                     y.kun_oldin(1))
        k = self.katak()
        self.assertEqual((k["holat"], k["foiz"], k["ball"], k["urinishlar"]), ("yashil", 86, 18, 1))

    def test_jarayonda_va_bosh_eng_oxirgisi_korinadi(self):
        jarayon = ListeningNatija.objects.create(talaba=self.t1, toplam="short-stories", dars_n=1, ball=1, jami=21,
                                                 gaplar=[C, W, R] + [S] * 18, tugallangan=False)
        bosh = ListeningNatija.objects.create(talaba=self.t1, toplam="short-stories", dars_n=1, ball=0, jami=21,
                                              gaplar=[S] * 21)
        y.vaqtni_qoy(jarayon, y.kun_oldin(2))
        y.vaqtni_qoy(bosh, y.kun_oldin(1))
        self.assertEqual((self.katak()["holat"], self.katak()["jami"]), ("bosh", 21))
        y.vaqtni_qoy(jarayon, y.kun_oldin(0, soat=1))
        k = self.katak()
        self.assertEqual((k["holat"], k["jarayonda"], k["bajarilgan"]), ("boshlangan", True, 3))

    def test_eski_yozuv_gaplarsiz(self):
        ListeningNatija.objects.create(talaba=self.t1, toplam="short-stories", dars_n=1, ball=7, jami=10)
        k = self.katak()
        self.assertEqual((k["holat"], k["foiz"], k["togri"], k["xato"]), ("yashil", 70, 7, None))

    # ── Ustun sarlavhasi ──

    def test_ustunda_dars_nomi_va_gaplar_soni(self):
        j = y.tez_mijoz(self.ustoz).get(y.matritsa_url(self.guruh))
        u = next(u for u in j.data["ustunlar"] if u["id"] == f"lt:{self.v.id}")
        self.assertEqual((u["dars"], u["gaplar"], u["trainer_bolim"]), ("First snowfall", 21, 1))
