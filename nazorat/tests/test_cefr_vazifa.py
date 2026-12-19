"""Matn-TZ 945: CEFR guruhi «O‘zlashtirish matritsasi» — o‘z rejimi («cefr»): «IELTS testlari»dagi
testlar ustun bo‘lmaydi (Listening/Reading/Writing/Speaking vazifalari keyin biriktiriladi), Listening
trainer vazifalari — Short Stories B2 va C1, «Spelling names», «Numbers»."""

import json
from importlib import import_module

from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.test import TestCase

from accounts.models import User
from courses.models import KursTugun
from exercises.listening_short_stories import TOPLAMLAR
from exercises.listening_taqsimot import taqsimla
from exercises.models import ListeningNatija, ListeningVazifa

from . import yordamchi as y

MENING_URL = "/api/nazorat/mening-matritsam/"


def _darslar(toplam, shart=lambda d: True):
    with open(TOPLAMLAR[toplam]["papka"] / "index.json", encoding="utf-8") as f:
        return [(toplam, d["n"]) for d in json.load(f) if shart(d.get("daraja"))]


def _kutilgan():
    return (_darslar("short-stories", lambda d: d == "B2") + _darslar("short-stories", lambda d: d == "C1")
            + _darslar("spelling-names") + _darslar("numbers"))


class CefrMatritsaTest(TestCase):
    def setUp(self):
        self.markaz = y.markaz_yarat()
        self.ustoz = y.user_yarat(User.Role.TEACHER, self.markaz)
        self.fan = KursTugun.objects.create(markaz=self.markaz, nomi="Ingliz tili", kalit="ingliz_tili")
        self.daraja = KursTugun.objects.create(markaz=self.markaz, nomi="CEFR", kalit="cefr", parent=self.fan)
        self.guruh = y.guruh_yarat(self.markaz, self.ustoz, self.daraja)
        self.t = y.talaba_yarat("Aziz")
        y.azo_qil(self.guruh, self.t)
        # «IELTS testlari»dagi Cambridge testi — CEFR matritsasiga kirmasligi kerak
        camb = y.papka_yarat(self.markaz, "Cambridge")
        self.r = y.ielts_test_yarat(self.markaz, "SINOV R", "reading", papka=camb)
        y.test_yechim(self.t, self.r, 30, 40, vaqt=y.kun_oldin(1), band=7.0)

    def matritsa(self, **params):
        j = y.mijoz(self.ustoz).get(y.matritsa_url(self.guruh, **params))
        self.assertEqual(j.status_code, 200, j.data)
        return j.data

    def test_rejim_va_testlar_yoq(self):
        data = self.matritsa()
        self.assertEqual(data["guruh"]["rejim"], "cefr")
        self.assertEqual(data["ustunlar"], [])
        self.assertEqual(self.matritsa(bolim="ws")["ustunlar"], [])

    def test_listening_trainer_b2_c1_spelling_numbers(self):
        taqsimla()
        kutilgan = _kutilgan()
        self.assertTrue(kutilgan)
        biriktirilgan = list(ListeningVazifa.objects.filter(daraja=self.daraja).order_by("created_at", "id")
                             .values_list("toplam", "dars_n"))
        self.assertEqual(biriktirilgan, kutilgan)
        data = self.matritsa()
        self.assertEqual([(u["toplam"], u["n"]) for u in data["ustunlar"]], kutilgan)
        self.assertEqual({u["tur"] for u in data["ustunlar"]}, {"lt"})
        # LT vazifalari «ielts» bo‘limida (IELTS rejimidagi kabi), «ws» da yo‘q
        self.assertTrue(self.matritsa(bolim="ielts")["ustunlar"])
        self.assertEqual(self.matritsa(bolim="ws")["ustunlar"], [])
        ListeningNatija.objects.create(talaba=self.t, toplam="numbers", dars_n=1, ball=7, jami=10)
        v = ListeningVazifa.objects.get(daraja=self.daraja, toplam="numbers", dars_n=1)
        qator = self.matritsa()["talabalar"][0]
        self.assertEqual(qator["kataklar"][f"lt:{v.id}"]["foiz"], 70)

    def test_talaba_oz_matritsasi(self):
        taqsimla()
        j = y.mijoz(self.t).get(MENING_URL)
        self.assertEqual(j.status_code, 200, j.data)
        g = j.data["guruhlar"][0]
        self.assertEqual(g["guruh"]["rejim"], "cefr")
        self.assertEqual({u["tur"] for u in g["ustunlar"]}, {"lt"})

    def test_karta_rejimi(self):
        j = y.mijoz(self.ustoz).get(y.karta_url(self.guruh, self.t))
        self.assertEqual(j.status_code, 200, j.data)
        self.assertEqual(j.data["guruh"]["rejim"], "cefr")

    def test_migratsiya_faqat_cefr_darajasiga(self):
        ielts = KursTugun.objects.create(markaz=self.markaz, nomi="IELTS", kalit="ielts", parent=self.fan)
        nomi = "0021_listening_cefr_taqsimot"
        apps = MigrationLoader(connection).project_state(("exercises", nomi)).apps
        import_module(f"exercises.migrations.{nomi}").oldinga(apps, None)
        self.assertFalse(ListeningVazifa.objects.filter(daraja=ielts).exists())
        self.assertEqual(ListeningVazifa.objects.filter(daraja=self.daraja).count(), len(_kutilgan()))
