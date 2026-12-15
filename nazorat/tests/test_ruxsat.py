"""Doira va ruxsatlar (TZ 2-bo‘lim): QM-2.1 … QM-2.5, NFT-4, NFT-5."""

import json
from unittest import mock

from django.test import TestCase

from accounts.models import User

from . import yordamchi as y

TELEFON = "+998900000001"
OTA_ONA_TELEFON = "+998900000002"
TAQIQLANGAN_KALITLAR = ("telefon", "ota_ona", "tolov", "balans", "qarz", "parol", "email")


def _kalitlar(qiymat):
    if isinstance(qiymat, dict):
        for k, v in qiymat.items():
            yield k
            yield from _kalitlar(v)
    elif isinstance(qiymat, list):
        for v in qiymat:
            yield from _kalitlar(v)


class RuxsatTest(TestCase):
    def setUp(self):
        self.m1 = y.markaz_yarat("SINOV M1")
        self.m2 = y.markaz_yarat("SINOV M2")
        self.t1 = y.user_yarat(User.Role.TEACHER, self.m1)
        self.t2 = y.user_yarat(User.Role.TEACHER, self.m1)
        self.t3 = y.user_yarat(User.Role.TEACHER, self.m2)
        self.yordamchi = y.user_yarat(User.Role.TEACHER, self.m1)
        daraja = y.daraja_yarat(self.m1)
        self.g1 = y.guruh_yarat(self.m1, self.t1, daraja, nomi="SINOV A")
        self.g2 = y.guruh_yarat(self.m1, self.t2, daraja, nomi="SINOV B")
        self.g3 = y.guruh_yarat(self.m1, self.t1, daraja, nomi="SINOV C arxiv", faol=False)
        self.g4 = y.guruh_yarat(self.m2, self.t3, None, nomi="SINOV D")
        y.yordamchi_qil(self.g1, self.yordamchi)
        self.s1 = y.talaba_yarat("Ali", telefon=TELEFON, ota_ona_telefon=OTA_ONA_TELEFON)
        self.s2 = y.talaba_yarat("Vali")
        self.s3 = y.talaba_yarat("Arxivdagi")
        y.azo_qil(self.g1, self.s1)
        y.azo_qil(self.g2, self.s2)
        y.azo_qil(self.g3, self.s3)
        self.ota_ona = y.user_yarat(User.Role.PARENT)
        self.s1.ota_onalar.add(self.ota_ona)
        self.oddiy = y.user_yarat(User.Role.ODDIY)
        self.ht = y.user_yarat(User.Role.HEAD_TEACHER, self.m1)
        self.admin = y.user_yarat(User.Role.ADMIN, self.m1)
        self.admin_markazsiz = y.user_yarat(User.Role.ADMIN, None)
        self.owner = y.user_yarat(User.Role.ADMIN, None, is_superuser=True, is_staff=True)

    def a1(self, user):
        j = y.mijoz(user).get("/api/nazorat/filtrlar/")
        self.assertEqual(j.status_code, 200, j.data)
        return {g["id"]: (g["rol"], g["yoza_oladi"]) for g in j.data["guruhlar"]}

    def holat(self, user, url, metod="get"):
        return getattr(y.mijoz(user), metod)(url).status_code

    # QM-2.1
    def test_oqituvchi_faqat_oz_faol_guruhlari(self):
        self.assertEqual(self.a1(self.t1), {self.g1.id: ("asosiy", True)})
        self.assertEqual(self.a1(self.t3), {self.g4.id: ("asosiy", True)})

    def test_admin_owner_head_teacher(self):
        hammasi = {self.g1.id, self.g2.id, self.g4.id}
        self.assertEqual(self.a1(self.owner), {g: ("boshqaruv", True) for g in hammasi})
        # Markazli admin — o‘z markazi; markazsiz admin — hamma faol guruh (Shuhrat qarori)
        self.assertEqual(self.a1(self.admin), {g: ("boshqaruv", True) for g in (self.g1.id, self.g2.id)})
        self.assertEqual(self.a1(self.admin_markazsiz), {g: ("boshqaruv", True) for g in hammasi})
        self.assertEqual(self.a1(self.ht), {g: ("kuzatuvchi", False) for g in (self.g1.id, self.g2.id)})
        self.ht.markaz = None
        self.ht.save(update_fields=["markaz"])
        self.assertEqual(self.a1(self.ht), {g: ("kuzatuvchi", False) for g in hammasi})

    def test_owner_korish_rejimida(self):
        self.owner.korish_rejimi = User.KorishRejimi.TEACHER
        self.owner.save(update_fields=["korish_rejimi"])
        self.assertEqual(self.a1(self.owner), {})  # hech bir guruhning o‘qituvchisi emas (TZ 2.1)
        self.owner.korish_rejimi = User.KorishRejimi.ADMIN
        self.owner.save(update_fields=["korish_rejimi"])
        self.assertEqual(set(self.a1(self.owner)), {self.g1.id, self.g2.id, self.g4.id})
        self.owner.korish_rejimi = User.KorishRejimi.STUDENT
        self.owner.save(update_fields=["korish_rejimi"])
        self.assertEqual(self.holat(self.owner, "/api/nazorat/filtrlar/"), 403)

    # QM-2.2, QM-2.3
    def test_begona_va_arxiv_guruh_404(self):
        c = y.mijoz(self.t1)
        self.assertEqual(c.get(y.matritsa_url(self.g1)).status_code, 200)
        for g in (self.g2, self.g3, self.g4):
            j = c.get(y.matritsa_url(g))
            self.assertEqual(j.status_code, 404, g.name)
            self.assertEqual(j.data, {"detail": "Guruh topilmadi"})
        self.assertEqual(c.get("/api/nazorat/guruhlar/999999/matritsa/").status_code, 404)
        # Owner ham arxiv guruhni ko‘rmaydi (TQ-3)
        self.assertEqual(self.holat(self.owner, y.matritsa_url(self.g3)), 404)
        self.assertEqual(self.holat(self.admin, y.matritsa_url(self.g4)), 404)

    def test_begona_talaba_404(self):
        c = y.mijoz(self.t1)
        self.assertEqual(c.get(y.karta_url(self.g1, self.s1)).status_code, 200)
        j = c.get(y.karta_url(self.g1, self.s2))  # o‘z guruhi orqali boshqa guruh talabasi
        self.assertEqual((j.status_code, j.data), (404, {"detail": "Talaba topilmadi"}))
        self.assertEqual(c.get(y.karta_url(self.g2, self.s2)).status_code, 404)
        self.assertEqual(c.get(y.karta_url(self.g1, self.t1)).status_code, 404)  # talaba emas

    # QM-2.4
    def test_ruxsatsiz_rollar_403_anonim_401(self):
        urllar = ["/api/nazorat/filtrlar/", y.matritsa_url(self.g1), y.karta_url(self.g1, self.s1)]
        for user in (self.s1, self.ota_ona, self.oddiy):
            for url in urllar:
                j = y.mijoz(user).get(url)
                self.assertEqual((j.status_code, j.data), (403, {"detail": "Ruxsat yo‘q"}), (user.role, url))
        from rest_framework.test import APIClient

        for url in urllar:
            self.assertEqual(APIClient().get(url).status_code, 401, url)

    def test_head_teacher_oqiydi_yoza_olmaydi(self):
        self.assertEqual(self.holat(self.ht, y.matritsa_url(self.g1)), 200)
        self.assertEqual(self.holat(self.ht, y.karta_url(self.g1, self.s1)), 200)
        self.assertEqual(self.holat(self.ht, y.matritsa_url(self.g4)), 404)  # boshqa markaz
        for metod in ("post", "patch", "delete"):
            self.assertEqual(self.holat(self.ht, y.matritsa_url(self.g1), metod), 403, metod)

    # QM-2.5
    def test_yordamchi_faqat_oqiydi(self):
        self.assertEqual(self.a1(self.yordamchi), {self.g1.id: ("yordamchi", False)})
        self.assertEqual(self.holat(self.yordamchi, y.matritsa_url(self.g1)), 200)
        self.assertEqual(self.holat(self.yordamchi, y.karta_url(self.g1, self.s1)), 200)
        self.assertEqual(self.holat(self.yordamchi, y.matritsa_url(self.g2)), 404)

    def test_crm_dagi_asosiy_lekin_guruh_oqituvchisi_emas(self):
        """CRM’da `turi=asosiy`, lekin `Guruh.oqituvchi` boshqa — faqat o‘qiydi (10-band qarori)."""
        y.yordamchi_qil(self.g2, self.t1, turi="asosiy")
        self.assertEqual(self.a1(self.t1), {self.g1.id: ("asosiy", True), self.g2.id: ("yordamchi", False)})

    def test_crm_ornatilmagan_bolsa_yordamchi_doirasi_bosh(self):
        from django.apps import apps as django_apps

        asl = django_apps.is_installed
        with mock.patch("nazorat.ruxsat.django_apps.is_installed", side_effect=lambda n: n != "crm" and asl(n)):
            self.assertEqual(self.a1(self.yordamchi), {})
            self.assertEqual(self.holat(self.yordamchi, y.matritsa_url(self.g1)), 404)
            self.assertEqual(self.a1(self.t1), {self.g1.id: ("asosiy", True)})

    # NFT-5
    def test_shaxsiy_maydonlar_qaytmaydi(self):
        for url in (y.matritsa_url(self.g1), y.karta_url(self.g1, self.s1)):
            j = y.mijoz(self.t1).get(url)
            self.assertEqual(j.status_code, 200)
            matn = json.dumps(j.data, default=str)
            self.assertNotIn(TELEFON, matn)
            self.assertNotIn(OTA_ONA_TELEFON, matn)
            kalitlar = set(_kalitlar(j.data))
            for taqiq in TAQIQLANGAN_KALITLAR:
                self.assertFalse([k for k in kalitlar if taqiq in k], (url, taqiq, kalitlar))
