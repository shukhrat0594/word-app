"""Matn-TZ 888: Listening trainer darslarining darajalarga standart taqsimoti va matritsadagi ustunlari."""

import json
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from accounts.models import User
from courses.models import KursTugun
from exercises.listening_short_stories import TOPLAMLAR
from exercises.listening_taqsimot import taqsimla
from exercises.models import ListeningVazifa

from . import yordamchi as y


def _darslar(toplam, shart):
    with open(TOPLAMLAR[toplam]["papka"] / "index.json", encoding="utf-8") as f:
        return {(toplam, d["n"]) for d in json.load(f) if shart(d.get("daraja"), d.get("bolim"))}


KUTILGAN = {
    "beginner": _darslar("short-stories", lambda d, b: d == "A1")
    | _darslar("conversations", lambda d, b: d == "A1" and b == 1),
    "elementary": _darslar("short-stories", lambda d, b: d == "A2")
    | _darslar("conversations", lambda d, b: d == "A1" and b != 1),
    "pre_intermediate": _darslar("short-stories", lambda d, b: d == "B1" and 1 <= b <= 7)
    | _darslar("conversations", lambda d, b: d == "A2"),
    "intermediate": _darslar("short-stories", lambda d, b: (d == "B1" and 8 <= b <= 15) or d == "B2")
    | _darslar("conversations", lambda d, b: d == "B1"),
}


class ListeningTaqsimotTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.markaz = y.markaz_yarat()
        cls.ustoz = y.user_yarat(User.Role.TEACHER, cls.markaz)
        fan = KursTugun.objects.create(markaz=cls.markaz, nomi="Ingliz tili", kalit="ingliz_tili")
        cls.darajalar = {
            k: KursTugun.objects.create(markaz=cls.markaz, nomi=k, kalit=k, parent=fan, tartib=i)
            for i, k in enumerate(["beginner", "elementary", "pre_intermediate", "intermediate",
                                   "upper_intermediate"])
        }
        boshqa_fan = KursTugun.objects.create(markaz=cls.markaz, nomi="Rus tili", kalit="rus_tili")
        cls.boshqa = KursTugun.objects.create(markaz=cls.markaz, nomi="Beginner", kalit="beginner",
                                              parent=boshqa_fan)

    def biriktirilgan(self, kalit):
        return set(ListeningVazifa.objects.filter(daraja=self.darajalar[kalit]).values_list("toplam", "dars_n"))

    def test_darajalar_tz_tartibida(self):
        taqsimla()
        for kalit, kutilgan in KUTILGAN.items():
            self.assertTrue(kutilgan)
            self.assertEqual(self.biriktirilgan(kalit), kutilgan, kalit)
        # TZ’da yo‘q daraja va boshqa fandagi «Beginner» — biriktirilmaydi
        self.assertFalse(self.biriktirilgan("upper_intermediate"))
        self.assertFalse(ListeningVazifa.objects.filter(daraja=self.boshqa).exists())
        # Short Stories C1 va sanalgan to‘plamlar (Numbers, Spelling names) — hech qayerda
        self.assertFalse(ListeningVazifa.objects.exclude(toplam__in=["short-stories", "conversations"]).exists())

    def test_takror_ishga_tushirish_va_qolda_biriktirilgan_saqlanadi(self):
        qolda = ListeningVazifa.objects.create(daraja=self.darajalar["beginner"], toplam="numbers", dars_n=1,
                                               nomi="Qo‘lda")
        jami = sum(len(v) for v in KUTILGAN.values())
        self.assertEqual(taqsimla(), jami)
        call_command("listening_vazifalar_taqsimla", stdout=StringIO())
        self.assertEqual(ListeningVazifa.objects.count(), jami + 1)
        self.assertTrue(ListeningVazifa.objects.filter(id=qolda.id).exists())

    def test_migratsiya_tarixiy_modellar_bilan(self):
        from django.db import connection
        from django.db.migrations.loader import MigrationLoader

        apps = MigrationLoader(connection).project_state(("exercises", "0019_listening_standart_taqsimot")).apps
        oldinga = __import__("exercises.migrations.0019_listening_standart_taqsimot", fromlist=["oldinga"]).oldinga
        oldinga(apps, None)
        self.assertEqual(self.biriktirilgan("intermediate"), KUTILGAN["intermediate"])

    def test_matritsada_darajaning_vazifalari(self):
        taqsimla()
        guruh = y.guruh_yarat(self.markaz, self.ustoz, self.darajalar["beginner"])
        y.azo_qil(guruh, y.talaba_yarat("SINOV A"))
        j = y.tez_mijoz(self.ustoz).get(y.matritsa_url(guruh))
        self.assertEqual(j.status_code, 200, j.data)
        lt = [(u["toplam"], u["n"]) for u in j.data["ustunlar"] if u["tur"] == "lt"]
        self.assertEqual(set(lt), KUTILGAN["beginner"])
        # Trainer ro‘yxati tartibida: avval Short Stories, keyin Conversations
        self.assertEqual(lt[0], ("short-stories", min(n for t, n in KUTILGAN["beginner"] if t == "short-stories")))
