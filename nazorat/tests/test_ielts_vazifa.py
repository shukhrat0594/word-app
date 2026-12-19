"""Matn-TZ 944: IELTS guruhi «O‘zlashtirish matritsasi» — «Cambridge» va «IELTS CDI full mock»
papkalaridagi testlar vazifa sifatida, Writing/Speaking natijasi, Listening trainer (C1, Spelling
names, Numbers) va bo‘sh katak havolasi."""

import json
from unittest import mock

from django.test import TestCase

from accounts.models import User
from assessment.models import SpeakingTekshiruv, WritingTekshiruv
from courses.models import KursTugun
from exercises.listening_short_stories import TOPLAMLAR
from exercises.listening_taqsimot import taqsimla
from exercises.models import ListeningNatija, ListeningVazifa, TestQismi

from . import yordamchi as y

MENING_URL = "/api/nazorat/mening-matritsam/"


def _darslar(toplam, shart=lambda d: True):
    with open(TOPLAMLAR[toplam]["papka"] / "index.json", encoding="utf-8") as f:
        return [(toplam, d["n"]) for d in json.load(f) if shart(d.get("daraja"))]


class _IeltsAsos(TestCase):
    def setUp(self):
        self.markaz = y.markaz_yarat()
        self.ustoz = y.user_yarat(User.Role.TEACHER, self.markaz)
        fan = KursTugun.objects.create(markaz=self.markaz, nomi="Ingliz tili", kalit="ingliz_tili")
        self.daraja = KursTugun.objects.create(markaz=self.markaz, nomi="IELTS", kalit="ielts", parent=fan)
        self.guruh = y.guruh_yarat(self.markaz, self.ustoz, self.daraja)
        self.t = y.talaba_yarat("Aziz")
        self.b = y.talaba_yarat("Botir")
        y.azo_qil(self.guruh, self.t)
        y.azo_qil(self.guruh, self.b)
        # Papkalar: CDI (tartib 0), Cambridge › Cambridge 17 › Test 1 (tartib 1), boshqa papka — kirmaydi.
        cdi = y.papka_yarat(self.markaz, "IELTS CDI full mock", tartib=0)
        camb = y.papka_yarat(self.markaz, "Cambridge", tartib=1)
        c17 = y.papka_yarat(self.markaz, "Cambridge 17", parent=camb)
        t1 = y.papka_yarat(self.markaz, "Test 1", parent=c17)
        boshqa = y.papka_yarat(self.markaz, "Namunaviy", tartib=2)
        # Ataylab teskari tartibda yaratiladi — ustunlar bo‘lim tartibida (L, R, W, S) bo‘lishi kerak.
        self.s = y.ielts_test_yarat(self.markaz, "SINOV S", "speaking", papka=t1)
        self.w = y.ielts_test_yarat(self.markaz, "SINOV W", "writing", papka=t1)
        self.r = y.ielts_test_yarat(self.markaz, "SINOV R", "reading", papka=t1)
        self.l = y.ielts_test_yarat(self.markaz, "SINOV L", "listening", papka=t1)
        self.cdi_r = y.ielts_test_yarat(self.markaz, "SINOV CDI R", "reading", papka=cdi)
        y.ielts_test_yarat(self.markaz, "SINOV boshqa", "reading", papka=boshqa)
        self.task1 = TestQismi.objects.create(test=self.w, tartib=1, tur="task1")
        self.task2 = TestQismi.objects.create(test=self.w, tartib=2, tur="task2")
        self.part1 = TestQismi.objects.create(test=self.s, tartib=1, tur="part1")

    def matritsa(self, **params):
        j = y.mijoz(self.ustoz).get(y.matritsa_url(self.guruh, **params))
        self.assertEqual(j.status_code, 200, j.data)
        return j.data

    def qator(self, data, talaba):
        return next(r for r in data["talabalar"] if r["id"] == talaba.id)

    def writing(self, talaba, qism, band, kun):
        w = WritingTekshiruv.objects.create(talaba=talaba, matn="SINOV", overall_band=band, imtihon_qismi=qism)
        return y.vaqtni_qoy(w, y.kun_oldin(kun))


class IeltsUstunlarTest(_IeltsAsos):
    def test_papkalar_testlari_tartibda(self):
        data = self.matritsa()
        self.assertEqual(data["guruh"]["rejim"], "ielts")
        ustunlar = [u for u in data["ustunlar"] if u["tur"] != "lt"]
        self.assertEqual([u["id"] for u in ustunlar], [
            f"test:{self.cdi_r.id}",
            f"test:{self.l.id}", f"test:{self.r.id}", f"ws:{self.w.id}", f"ws:{self.s.id}",
        ])
        self.assertEqual(ustunlar[1]["papka"], "Cambridge › Cambridge 17 › Test 1")
        self.assertEqual((ustunlar[1]["bolim"], ustunlar[3]["bolim"]), ("listening", "writing"))
        self.assertEqual(ustunlar[3]["elementlar"], 2)  # Writing: Task 1 va Task 2
        # Hech kim yechmagan test ham ustun — katak bo‘sh
        self.assertEqual(self.qator(data, self.t)["kataklar"][f"test:{self.l.id}"]["holat"], "boshlanmagan")

    def test_bolim_parametri(self):
        self.assertEqual({u["tur"] for u in self.matritsa(bolim="ielts")["ustunlar"]}, {"test"})
        self.assertEqual({u["tur"] for u in self.matritsa(bolim="ws")["ustunlar"]}, {"ws"})
        self.assertEqual(self.matritsa(bolim="kurs")["ustunlar"], [])

    def test_writing_band_va_qamrov(self):
        self.writing(self.t, self.task1, 6.0, 3)
        self.writing(self.t, self.task2, 7.0, 2)
        self.writing(self.t, self.task1, 8.0, 1)  # qayta — rangga kirmaydi
        self.writing(self.b, self.task1, 5.0, 2)
        # Imtihon qismisiz (Mashqlar bo‘limi) tekshiruv katakka tushmaydi
        y.writing_yarat(self.b, band=9.0)
        data = self.matritsa()
        k = self.qator(data, self.t)["kataklar"][f"ws:{self.w.id}"]
        # 1-tekshiruvlar (6 + 7) / 2 = 6.5 → yashil; eng yaxshisi (8 + 7) / 2 = 7.5
        self.assertEqual((k["band"], k["holat"], k["eng_yaxshi_band"]), (6.5, "yashil", 7.5))
        self.assertEqual((k["bajarilgan"], k["jami"], k["chala"], k["urinishlar"]), (2, 2, False, 2))
        kb = self.qator(data, self.b)["kataklar"][f"ws:{self.w.id}"]
        self.assertEqual((kb["band"], kb["holat"], kb["bajarilgan"], kb["chala"]), (5.0, "qizil", 1, True))
        # «Jami» qamrovi: 5 test ustunidan 1 tasi (W) bajarilgan; foiz faqat L/R’dan — yo‘q
        self.assertEqual(self.qator(data, self.t)["jami"], {"foiz": None, "bajarilgan": 1, "jami": 5})

    def test_speaking_va_reading(self):
        SpeakingTekshiruv.objects.create(talaba=self.t, rejim="matn", overall_band=5.5, imtihon_qismi=self.part1)
        y.test_yechim(self.t, self.r, 30, 40, vaqt=y.kun_oldin(1), band=7.0)
        r = self.qator(self.matritsa(), self.t)
        self.assertEqual((r["kataklar"][f"ws:{self.s.id}"]["band"], r["kataklar"][f"ws:{self.s.id}"]["holat"]),
                         (5.5, "sariq"))
        self.assertEqual((r["kataklar"][f"test:{self.r.id}"]["foiz"], r["kataklar"][f"test:{self.r.id}"]["holat"]),
                         (75, "yashil"))
        self.assertEqual(r["jami"], {"foiz": 75, "bajarilgan": 2, "jami": 5})


class IeltsListeningTrainerTest(_IeltsAsos):
    def test_taqsimot_c1_spelling_numbers(self):
        taqsimla()
        kutilgan = (_darslar("short-stories", lambda d: d == "C1") + _darslar("spelling-names")
                    + _darslar("numbers"))
        self.assertEqual(len(kutilgan), 19 + 6 + 9)
        biriktirilgan = list(ListeningVazifa.objects.filter(daraja=self.daraja).order_by("created_at", "id")
                             .values_list("toplam", "dars_n"))
        self.assertEqual(biriktirilgan, kutilgan)
        data = self.matritsa()
        lt = [(u["toplam"], u["n"]) for u in data["ustunlar"] if u["tur"] == "lt"]
        self.assertEqual(lt, kutilgan)
        # IELTS rejimida «ielts» bo‘limida ham bor, «ws» da yo‘q
        self.assertTrue(any(u["tur"] == "lt" for u in self.matritsa(bolim="ielts")["ustunlar"]))
        self.assertFalse(any(u["tur"] == "lt" for u in self.matritsa(bolim="ws")["ustunlar"]))
        # Natija katakda
        ListeningNatija.objects.create(talaba=self.t, toplam="numbers", dars_n=1, ball=7, jami=10)
        v = ListeningVazifa.objects.get(daraja=self.daraja, toplam="numbers", dars_n=1)
        k = self.qator(self.matritsa(), self.t)["kataklar"][f"lt:{v.id}"]
        self.assertEqual((k["foiz"], k["ball"], k["jami"]), (70, 7, 10))

    def test_migratsiya_faqat_ielts_darajasiga(self):
        # 0019 dan keyin admin boshqa darajadan o‘chirgan vazifalar 0020 da qayta yaratilmasin
        from importlib import import_module

        from django.db import connection
        from django.db.migrations.loader import MigrationLoader

        beginner = KursTugun.objects.create(markaz=self.markaz, nomi="Beginner", kalit="beginner",
                                            parent=self.daraja.parent)
        nomi = "0020_listening_ielts_taqsimot"
        apps = MigrationLoader(connection).project_state(("exercises", nomi)).apps
        import_module(f"exercises.migrations.{nomi}").oldinga(apps, None)
        self.assertFalse(ListeningVazifa.objects.filter(daraja=beginner).exists())
        self.assertEqual(ListeningVazifa.objects.filter(daraja=self.daraja).count(), 19 + 6 + 9)


class _SoxtaProvider:
    def speaking_matn_baholash(self, matn, savol_matni=None, tur=None):
        return {"natija": {"overall_band_no_pronunciation": 6.0, "part_type": tur}, "provider": "sinov",
                "model": "sinov", "input_tokens": 1, "output_tokens": 1}


class IeltsTekshiruvQismiTest(_IeltsAsos):
    def test_yozgap_tekshiruv_qismni_saqlaydi(self):
        with mock.patch("assessment.providers.provider_tanla", return_value=_SoxtaProvider()):
            j = y.mijoz(self.t).post(f"/api/imtihon/testlar/{self.s.id}/yozgap-tekshirish/",
                                     {"javoblar": {str(self.part1.id): "SINOV javob matni"}}, format="json")
        self.assertEqual(j.status_code, 200, j.data)
        tek = SpeakingTekshiruv.objects.get(talaba=self.t)
        self.assertEqual(tek.imtihon_qismi_id, self.part1.id)
        k = self.qator(self.matritsa(), self.t)["kataklar"][f"ws:{self.s.id}"]
        self.assertEqual((k["band"], k["bajarilgan"], k["jami"]), (6.0, 1, 1))


class IeltsOzMatritsaTest(_IeltsAsos):
    def test_bosh_katak_havolasi(self):
        y.test_yechim(self.t, self.r, 30, 40, vaqt=y.kun_oldin(1))
        self.writing(self.t, self.task1, 6.0, 1)
        j = y.mijoz(self.t).get(MENING_URL)
        self.assertEqual(j.status_code, 200, j.data)
        g = j.data["guruhlar"][0]
        k = g["kataklar"]
        self.assertEqual(k[f"test:{self.l.id}"]["havola"], {"test": self.l.id, "bolim": "listening"})
        self.assertIsNone(k[f"test:{self.r.id}"]["havola"])  # yechilgan — natija katakda
        self.assertEqual(k[f"test:{self.r.id}"]["foiz"], 75)
        self.assertIsNone(k[f"ws:{self.w.id}"]["havola"])
        self.assertEqual(k[f"ws:{self.s.id}"]["havola"], {"test": self.s.id, "bolim": "speaking"})
        self.assertEqual(k[f"ws:{self.w.id}"]["band"], 6.0)
