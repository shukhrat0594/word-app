"""Matn-TZ 901: darajaga biriktirilgan Listening trainer vazifalari — biriktirish, natija saqlash
va «O‘zlashtirish matritsasi»dagi alohida ustunlar (o‘qituvchi paneli va talabaning o‘z matritsasi)."""

from django.test import TestCase

from accounts.models import User
from exercises.models import ListeningNatija, ListeningVazifa

from . import yordamchi as y


class ListeningVazifaTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.markaz = y.markaz_yarat()
        cls.ustoz = y.user_yarat(User.Role.TEACHER, cls.markaz)
        cls.admin = y.user_yarat(User.Role.ADMIN, cls.markaz)
        cls.daraja = y.daraja_yarat(cls.markaz)
        _, b = y.unit_yarat(cls.daraja, 1)
        y.mashq_yarat(b["students_book"], 4)
        cls.boshqa_daraja = y.daraja_yarat(cls.markaz, "SINOV Elementary")
        cls.guruh = y.guruh_yarat(cls.markaz, cls.ustoz, cls.daraja)
        cls.t1 = y.talaba_yarat("SINOV A")
        cls.t2 = y.talaba_yarat("SINOV B")
        y.azo_qil(cls.guruh, cls.t1)
        y.azo_qil(cls.guruh, cls.t2)

    def biriktir(self, user, **qiymatlar):
        data = {"daraja_id": self.daraja.id, "toplam": "conversations", "n": 3, "nomi": "SINOV dars"}
        data.update(qiymatlar)
        return y.tez_mijoz(user).post("/api/listening-vazifalar/", data, format="json")

    # ── Biriktirish ──

    def test_admin_biriktiradi_takror_yaratilmaydi(self):
        self.assertEqual(self.biriktir(self.admin).status_code, 201)
        self.assertEqual(self.biriktir(self.admin).status_code, 200)
        self.assertEqual(ListeningVazifa.objects.count(), 1)

    def test_oqituvchi_va_talaba_biriktira_olmaydi(self):
        self.assertEqual(self.biriktir(self.ustoz).status_code, 403)
        self.assertEqual(self.biriktir(self.t1).status_code, 403)
        self.assertFalse(ListeningVazifa.objects.exists())

    def test_notogri_toplam_va_raqam_rad_etiladi(self):
        self.assertEqual(self.biriktir(self.admin, toplam="yoq").status_code, 400)
        self.assertEqual(self.biriktir(self.admin, n=0).status_code, 400)
        self.assertEqual(self.biriktir(self.admin, n=101).status_code, 400)
        self.assertEqual(self.biriktir(self.admin, daraja_id=999999).status_code, 400)

    def test_royxat_va_olib_tashlash(self):
        v = self.biriktir(self.admin).data
        j = y.tez_mijoz(self.ustoz).get("/api/listening-vazifalar/")
        self.assertEqual(j.status_code, 200)
        self.assertFalse(j.data["biriktira_oladi"])
        self.assertIn(self.daraja.id, [d["id"] for d in j.data["darajalar"]])
        self.assertEqual([x["id"] for x in j.data["vazifalar"]], [v["id"]])
        self.assertEqual(y.tez_mijoz(self.t1).get("/api/listening-vazifalar/").status_code, 403)
        self.assertEqual(y.tez_mijoz(self.ustoz).delete(f"/api/listening-vazifalar/{v['id']}/").status_code, 403)
        self.assertEqual(y.tez_mijoz(self.admin).delete(f"/api/listening-vazifalar/{v['id']}/").status_code, 204)
        self.assertFalse(ListeningVazifa.objects.exists())

    # ── Natija ──

    def natija(self, user, **qiymatlar):
        data = {"toplam": "conversations", "n": 3, "ball": 7, "jami": 10}
        data.update(qiymatlar)
        return y.tez_mijoz(user).post("/api/listening-natija/", data, format="json")

    def test_talaba_natijasi_saqlanadi(self):
        self.assertEqual(self.natija(self.t1).status_code, 201)
        r = ListeningNatija.objects.get()
        self.assertEqual((r.talaba_id, r.toplam, r.dars_n, r.ball, r.jami), (self.t1.id, "conversations", 3, 7, 10))

    def test_natija_tekshiruvi(self):
        self.assertEqual(self.natija(self.t1, ball=11).status_code, 400)
        self.assertEqual(self.natija(self.t1, jami=0, ball=0).status_code, 400)
        self.assertEqual(self.natija(self.t1, ball=-1).status_code, 400)
        self.assertEqual(self.natija(self.ustoz).status_code, 403)
        self.assertFalse(ListeningNatija.objects.exists())

    # ── O‘qituvchi matritsasi ──

    def matritsa(self, **params):
        j = y.tez_mijoz(self.ustoz).get(y.matritsa_url(self.guruh, **params))
        self.assertEqual(j.status_code, 200, j.data)
        return j.data

    def test_matritsada_har_vazifa_alohida_ustun(self):
        v1 = ListeningVazifa.objects.create(daraja=self.daraja, toplam="conversations", dars_n=3, nomi="Dars 3")
        v2 = ListeningVazifa.objects.create(daraja=self.daraja, toplam="short-stories", dars_n=12, nomi="Dars 12")
        ListeningVazifa.objects.create(daraja=self.boshqa_daraja, toplam="numbers", dars_n=1, nomi="Boshqa")
        d = self.matritsa()
        lt = [u for u in d["ustunlar"] if u["tur"] == "lt"]
        self.assertEqual([u["id"] for u in lt], [f"lt:{v1.id}", f"lt:{v2.id}"])
        self.assertEqual((lt[0]["toplam"], lt[0]["n"]), ("conversations", 3))
        self.assertEqual(lt[1]["nomi"], "Short Stories · Dars 12")
        for t in d["talabalar"]:
            self.assertEqual(t["kataklar"][f"lt:{v1.id}"]["holat"], "boshlanmagan")

    def test_bajarilgach_natija_katakda(self):
        v = ListeningVazifa.objects.create(daraja=self.daraja, toplam="conversations", dars_n=3, nomi="Dars 3")
        y.vaqtni_qoy(ListeningNatija.objects.create(talaba=self.t1, toplam="conversations", dars_n=3, ball=4,
                                                    jami=10), y.kun_oldin(2))
        y.vaqtni_qoy(ListeningNatija.objects.create(talaba=self.t1, toplam="conversations", dars_n=3, ball=9,
                                                    jami=10), y.kun_oldin(1))
        # boshqa dars natijasi bu ustunga tushmaydi
        ListeningNatija.objects.create(talaba=self.t2, toplam="conversations", dars_n=4, ball=10, jami=10)
        d = self.matritsa()
        kataklar = {t["id"]: t["kataklar"][f"lt:{v.id}"] for t in d["talabalar"]}
        k1 = kataklar[self.t1.id]
        self.assertEqual((k1["foiz"], k1["ball"], k1["jami"], k1["eng_yaxshi"], k1["urinishlar"]), (40, 4, 10, 90, 2))
        self.assertEqual(k1["holat"], "qizil")
        self.assertEqual(kataklar[self.t2.id]["holat"], "boshlanmagan")
        # «Jami» qamroviga ham kiradi: SB mashqi (yechilmagan) + LT vazifasi
        jami1 = next(t["jami"] for t in d["talabalar"] if t["id"] == self.t1.id)
        self.assertEqual((jami1["bajarilgan"], jami1["jami"]), (1, 2))

    def test_ielts_bolimida_lt_ustuni_yoq(self):
        ListeningVazifa.objects.create(daraja=self.daraja, toplam="conversations", dars_n=3, nomi="Dars 3")
        d = self.matritsa(bolim="ielts")
        self.assertFalse([u for u in d["ustunlar"] if u["tur"] == "lt"])

    # ── Talabaning o‘z matritsasi (bosh sahifa, Matn-TZ 900) ──

    def test_oz_matritsada_bosh_katak_vazifaga_olib_boradi(self):
        v1 = ListeningVazifa.objects.create(daraja=self.daraja, toplam="conversations", dars_n=3, nomi="Dars 3")
        v2 = ListeningVazifa.objects.create(daraja=self.daraja, toplam="short-stories", dars_n=12, nomi="Dars 12")
        y.vaqtni_qoy(ListeningNatija.objects.create(talaba=self.t1, toplam="conversations", dars_n=3, ball=7,
                                                    jami=10), y.kun_oldin(1))
        # boshqa talabaning natijasi t1 katagiga tushmaydi
        ListeningNatija.objects.create(talaba=self.t2, toplam="short-stories", dars_n=12, ball=5, jami=5)
        j = y.tez_mijoz(self.t1).get("/api/nazorat/mening-matritsam/")
        self.assertEqual(j.status_code, 200, j.data)
        g = j.data["guruhlar"][0]
        self.assertIn(f"lt:{v1.id}", [u["id"] for u in g["ustunlar"]])
        bajarilgan = g["kataklar"][f"lt:{v1.id}"]
        self.assertEqual((bajarilgan["foiz"], bajarilgan["ball"], bajarilgan["jami"]), (70, 7, 10))
        self.assertIsNone(bajarilgan["havola"])
        bosh = g["kataklar"][f"lt:{v2.id}"]
        self.assertEqual(bosh["holat"], "boshlanmagan")
        self.assertEqual(bosh["havola"], {"toplam": "short-stories", "n": 12})
        self.assertFalse(bosh["qulflangan"])
