"""Matn-TZ 865: «Hammasi» — o‘qituvchining barcha guruhlari bo‘yicha «E’tibor talab» soni va ro‘yxati."""

from django.test import TestCase

from accounts.models import User

from . import yordamchi as y

URL = "/api/nazorat/hammasi/"


class HammasiTest(TestCase):
    def setUp(self):
        self.markaz = y.markaz_yarat()
        self.ustoz = y.user_yarat(User.Role.TEACHER, self.markaz)
        daraja = y.daraja_yarat(self.markaz)
        _, b = y.unit_yarat(daraja, 1)
        mashq = y.mashq_yarat(b["students_book"], 10, tartib=1)
        self.g1 = y.guruh_yarat(self.markaz, self.ustoz, daraja, nomi="SINOV A")
        self.g2 = y.guruh_yarat(self.markaz, self.ustoz, daraja, nomi="SINOV B")
        begona = y.guruh_yarat(self.markaz, y.user_yarat(User.Role.TEACHER, self.markaz), daraja)
        self.s1, self.s2, self.s3, self.s4 = (y.talaba_yarat(ism) for ism in ("Anvar", "Bahrom", "Sardor", "Dilshod"))
        # s1 (g1) va s3 (g2) — natijasi yo‘q, 20 kun oldin qo‘shilgan → «faolsiz»
        y.azo_qil(self.g1, self.s1, kun=20)
        y.azo_qil(self.g1, self.s2, kun=20)
        y.yechim(self.s2, mashq, 9, vaqt=y.kun_oldin(1))  # faol, yaxshi natija — barqaror
        y.azo_qil(self.g2, self.s3, kun=20)
        y.azo_qil(begona, self.s4, kun=20)  # boshqa o‘qituvchining guruhi — kirmaydi
        self.c = y.mijoz(self.ustoz)

    def ol(self, **params):
        j = self.c.get(URL, params)
        self.assertEqual(j.status_code, 200, j.data)
        return j.data

    def test_barcha_guruhlar_etibor_soni_va_royxati(self):
        d = self.ol()
        self.assertEqual(d["guruhlar_soni"], 2)
        self.assertEqual(d["kpi"]["etibor"]["soni"], 2)
        self.assertEqual(d["kpi"]["etibor"]["sabablar"]["faolsiz"], 2)
        self.assertEqual(d["kpi"]["faollik"], {"foiz": 33, "faol": 1, "jami": 3})
        self.assertEqual(
            [(r["id"], r["guruh"]["id"], r["sabablar"]) for r in d["talabalar"]],
            [(self.s1.id, self.g1.id, ["faolsiz"]), (self.s3.id, self.g2.id, ["faolsiz"])],
        )
        self.assertEqual(d["talabalar"][0]["guruh"]["nomi"], "SINOV A")
        self.assertIsNone(d["talabalar"][0]["oxirgi_natija"])

    def test_qidiruv_royxatni_toraytiradi_kpi_ozgarmaydi(self):
        d = self.ol(q="sard")
        self.assertEqual([r["id"] for r in d["talabalar"]], [self.s3.id])
        self.assertEqual(d["kpi"]["etibor"]["soni"], 2)

    def test_notogri_bolim_400(self):
        self.assertEqual(self.c.get(URL, {"bolim": "xyz"}).status_code, 400)

    def test_talabaga_ruxsat_yoq(self):
        self.assertEqual(y.mijoz(self.s1).get(URL).status_code, 403)
