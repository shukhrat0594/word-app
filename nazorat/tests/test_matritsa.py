"""A-2 matritsa va A-3 karta: TZ formulalari (BR-2, BR-3, BR-4, BR-5, BR-7, BR-8) API orqali.

Kutilgan sonlar qo‘lda hisoblangan — har birining yonida hisob yozilgan."""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from accounts.models import User

from . import yordamchi as y


def _sana(vaqt):
    return timezone.localtime(vaqt).date().isoformat()


class _Asos(TestCase):
    def setUp(self):
        self.markaz = y.markaz_yarat()
        self.ustoz = y.user_yarat(User.Role.TEACHER, self.markaz)
        self.daraja = y.daraja_yarat(self.markaz)
        self.guruh = y.guruh_yarat(self.markaz, self.ustoz, self.daraja)
        self.c = y.mijoz(self.ustoz)

    def matritsa(self, **params):
        j = self.c.get(y.matritsa_url(self.guruh, **params))
        self.assertEqual(j.status_code, 200, j.data)
        return j.data

    def qator(self, data, talaba):
        return next(r for r in data["talabalar"] if r["id"] == talaba.id)


class UnitKatagiMisolTest(_Asos):
    """QM-2.7 (BR-4 raqamli misoli), QM-2.8 (1-urinish, «→», urinishlar), QM-2.12 qismi."""

    def setUp(self):
        super().setUp()
        self.unit, b = y.unit_yarat(self.daraja, 1, "Unit 3")
        self.unit2, _ = y.unit_yarat(self.daraja, 2, "Unit 4")
        # 10 element, jami 100 savol: SB 10,10,10,10,10; WB 10,8,12,10,10.
        soni = [10, 10, 10, 10, 10, 10, 8, 12, 10, 10]
        self.e = [y.mashq_yarat(b["students_book"] if i < 5 else b["workbook"], s, tartib=i)
                  for i, s in enumerate(soni)]
        self.a = y.talaba_yarat("Aziz")
        self.b = y.talaba_yarat("Botir")
        y.azo_qil(self.guruh, self.a)
        y.azo_qil(self.guruh, self.b)
        # A, 1-qadam (10 kun oldin): e1..e7 = 4,9,9,9,9,8,6 → 54/68; e8 faqat bo‘sh.
        for m, ball in zip(self.e[:7], [4, 9, 9, 9, 9, 8, 6]):
            y.yechim(self.a, m, ball, vaqt=y.kun_oldin(10))
        y.yechim(self.a, self.e[7], 0, vaqt=y.kun_oldin(10), bosh=True)
        # A, 2-qadam (5 kun oldin): e8..e10 = 8/12, 8/10, 8/10 → 24/32.
        for m, ball in zip(self.e[7:], [8, 8, 8]):
            y.yechim(self.a, m, ball, vaqt=y.kun_oldin(5))
        # A, 3-qadam (3 kun oldin): e1 qayta 10/10.
        y.yechim(self.a, self.e[0], 10, vaqt=y.kun_oldin(3))
        # B: 1-urinishlar 45/100, keyin hammasi qayta 82/100.
        for m, b1, b2 in zip(self.e, [4, 4, 4, 4, 4, 4, 4, 5, 6, 6], [8, 8, 8, 8, 8, 8, 7, 10, 9, 8]):
            y.yechim(self.b, m, b1, vaqt=y.kun_oldin(10))
            y.yechim(self.b, m, b2, vaqt=y.kun_oldin(6))

    def katak(self, talaba, gacha=None):
        params = {"gacha": _sana(gacha)} if gacha else {}
        return self.qator(self.matritsa(**params), talaba)["kataklar"][f"unit:{self.unit.id}"]

    def test_1_qadam_79_foiz_7_10_punktir(self):
        k = self.katak(self.a, gacha=y.kun_oldin(8))
        # 54/68 = 79,4 → 79; 7 element bajarilgan; e8 bo‘sh urinishi bajarilgan emas
        self.assertEqual((k["togri"], k["bajarilgan"], k["jami"]), (79, 7, 10))
        # Matn-TZ 855: qamrov 70% ≥ 50% — rang 1-urinish baliga qarab (79% — yashil), chala punktir
        self.assertEqual((k["holat"], k["chala"], k["bosh"], k["bosh_elementlar"]), ("yashil", True, 1, 1))
        self.assertEqual(k["eng_yaxshi"], 79)  # hali qayta urinish yo‘q

    def test_2_qadam_78_foiz_10_10_yashil(self):
        k = self.katak(self.a, gacha=y.kun_oldin(4))
        # (54+24)/(68+32) = 78/100
        self.assertEqual((k["togri"], k["bajarilgan"], k["holat"], k["chala"]), (78, 10, "yashil", False))

    def test_3_qadam_78_dan_84_ga(self):
        k = self.katak(self.a)
        # e1 1-urinish 4/10 qoladi; eng yaxshisi (78 − 4 + 10)/100 = 84
        self.assertEqual((k["togri"], k["eng_yaxshi"], k["holat"]), (78, 84, "yashil"))
        self.assertEqual(k["urinishlar"], 2)  # QM-2.8: e1 ikki marta yechilgan

    def test_4_misol_45_dan_82_ga_qizil_va_qulf_ochiq(self):
        k = self.katak(self.b)
        self.assertEqual((k["togri"], k["eng_yaxshi"], k["bajarilgan"], k["holat"]), (45, 82, 10, "qizil"))
        # Drawer: keyingi Unit qulfi — sayt qoidasi (oxirgi urinishlar 82/100 ≥ 60%) bo‘yicha ochiq.
        j = self.c.get(y.karta_url(self.guruh, self.b))
        self.assertEqual(j.status_code, 200, j.data)
        unitlar = {u["id"]: u for u in j.data["unitlar"]}
        self.assertTrue(unitlar[self.unit2.id]["unit_qulfi_ochiq"])
        self.assertEqual((unitlar[self.unit.id]["togri"], unitlar[self.unit.id]["holat"]), (45, "qizil"))


class VocabVaJamiTest(_Asos):
    """Matn-TZ 855: Unit Vocabulary ustuni, qisqa kod (U2), «Jami» ustuni (o‘rtacha va qamrov)."""

    def setUp(self):
        from courses.models import KursSoz, KursSozYechim

        super().setUp()
        self.unit, b = y.unit_yarat(self.daraja, 1, "Unit 2 — Work and family life")
        self.m1 = y.mashq_yarat(b["students_book"], 10, tartib=1)
        self.m2 = y.mashq_yarat(b["workbook"], 10, tartib=2)
        self.vocab = b["vocabulary"]
        for i in range(63):
            KursSoz.objects.create(tugun=self.vocab, tartib=i, en=f"w{i}", uz=f"s{i}")
        self.t = y.talaba_yarat("Aziz")
        y.azo_qil(self.guruh, self.t)
        y.yechim(self.t, self.m1, 6, vaqt=y.kun_oldin(5))
        # Vocabulary: 1-urinish 48/63 (76%), keyin 60/63
        for ball, kun in ((48, 4), (60, 2)):
            y.vaqtni_qoy(KursSozYechim.objects.create(talaba=self.t, tugun=self.vocab, ball=ball, jami=63),
                         y.kun_oldin(kun))

    def test_vocab_ustuni_va_jami(self):
        data = self.matritsa()
        ustunlar = {u["id"]: u for u in data["ustunlar"]}
        self.assertEqual(list(ustunlar), [f"unit:{self.unit.id}", f"vocab:{self.vocab.id}"])
        v = ustunlar[f"vocab:{self.vocab.id}"]
        self.assertEqual((v["tur"], v["kod"], v["elementlar"]), ("vocab", "U2", 63))
        self.assertEqual(ustunlar[f"unit:{self.unit.id}"]["kod"], "U2")
        r = self.qator(data, self.t)
        k = r["kataklar"][f"vocab:{self.vocab.id}"]
        self.assertEqual((k["foiz"], k["ball"], k["jami"], k["eng_yaxshi"], k["holat"]), (76, 48, 63, 95, "yashil"))
        # Jami: elementlar m1, m2, vocab = 3; bajarilgan m1 va vocab; (6+48)/(10+63) = 54/73 = 74%
        self.assertEqual(r["jami"], {"foiz": 74, "bajarilgan": 2, "jami": 3})
        # SB/WB: 1/2 = 50% qamrov, 60% — sariq
        self.assertEqual(r["kataklar"][f"unit:{self.unit.id}"]["holat"], "sariq")

    def test_vocab_eng_yaxshi_soni_va_eski_royxat(self):
        """Matn-TZ 970: qayta urinishda katak ostida eng yaxshi urinishdagi so‘zlar (60/63, 1-urinish
        48/63 emas); urinish vaqtidagi so‘zlar soni (52) hozirgi ro‘yxatdan (63) farq qilsa — `sozlar`."""
        from courses.models import KursSozYechim

        k = self.qator(self.matritsa(), self.t)["kataklar"][f"vocab:{self.vocab.id}"]
        self.assertEqual((k["eng_yaxshi_ball"], k["eng_yaxshi_jami"], k["sozlar"]), (60, 63, 63))

        t2 = y.talaba_yarat("SINOV Bek")
        y.azo_qil(self.guruh, t2)
        for ball, kun in ((0, 4), (49, 2)):  # eski ro‘yxat: 52 so‘z
            y.vaqtni_qoy(KursSozYechim.objects.create(talaba=t2, tugun=self.vocab, ball=ball, jami=52),
                         y.kun_oldin(kun))
        k = self.qator(self.matritsa(), t2)["kataklar"][f"vocab:{self.vocab.id}"]
        self.assertEqual((k["foiz"], k["ball"], k["eng_yaxshi"]), (0, 0, 94))
        self.assertEqual((k["eng_yaxshi_ball"], k["eng_yaxshi_jami"], k["sozlar"]), (49, 52, 63))

    def test_vocab_kpi_ga_kirmaydi(self):
        # Vocabulary KPI o‘rtachasiga qo‘shilmaydi: faqat m1 6/10
        self.assertEqual(self.matritsa()["kpi"]["ortacha"]["foiz"], 60)


class IeltsKatakTest(_Asos):
    """QM-2.8 (IELTS testi), BR-5, FT-2.2 IELTS rejimi."""

    def setUp(self):
        super().setUp()
        self.daraja.children.all().delete()  # Unit yo‘q — IELTS rejimi
        self.t = y.talaba_yarat()
        y.azo_qil(self.guruh, self.t)
        self.test = y.ielts_test_yarat(self.markaz, papka=y.papka_yarat(self.markaz))  # Matn-TZ 944
        y.test_yechim(self.t, self.test, 20, 40, vaqt=y.kun_oldin(3), band=5.0)
        y.test_yechim(self.t, self.test, 36, 40, vaqt=y.kun_oldin(2), band=8.0)

    def test_birinchi_urinish_rang_eng_yaxshisi_strelkada(self):
        data = self.matritsa()
        self.assertEqual(data["guruh"]["rejim"], "ielts")
        self.assertEqual([u["id"] for u in data["ustunlar"]], [f"test:{self.test.id}"])
        k = self.qator(data, self.t)["kataklar"][f"test:{self.test.id}"]
        # 1-urinish 20/40 = 50% → sariq; eng yaxshisi 36/40 = 90%, rangga kirmaydi
        self.assertEqual((k["foiz"], k["holat"], k["band"]), (50, "sariq", 5.0))
        self.assertEqual((k["eng_yaxshi"], k["eng_yaxshi_band"], k["urinishlar"]), (90, 8.0, 2))
        self.assertTrue(k["javob_korsatilgan"])

    def test_papkadan_tashqari_test_ustun_emas(self):
        # Matn-TZ 944: ustunlar — faqat «Cambridge» / «IELTS CDI full mock» testlari (12 ta chegara yo‘q)
        boshqa = y.ielts_test_yarat(self.markaz, nomi="SINOV boshqa")
        y.test_yechim(self.t, boshqa, 10, 40, vaqt=y.kun_oldin(1))
        self.assertEqual([u["id"] for u in self.matritsa()["ustunlar"]], [f"test:{self.test.id}"])


class KpiTest(_Asos):
    """QM-2.6 (BR-8), QM-2.9 (bo‘sh urinish), QM-2.11 (filtrlar KPI’ni o‘zgartirmaydi)."""

    def setUp(self):
        super().setUp()
        self.unit, b = y.unit_yarat(self.daraja, 1)
        self.m1 = y.mashq_yarat(b["students_book"], 10, tartib=1)
        self.m2 = y.mashq_yarat(b["students_book"], 10, tartib=2)
        self.r = y.ielts_test_yarat(self.markaz)
        self.s1, self.s2, self.s3, self.s4 = (y.talaba_yarat(ism) for ism in ("Anvar", "Bahrom", "Sardor", "Dilshod"))
        for s in (self.s1, self.s2, self.s3, self.s4):
            y.azo_qil(self.guruh, s, kun=20)
        y.yechim(self.s1, self.m1, 8, vaqt=y.kun_oldin(2))
        y.test_yechim(self.s1, self.r, 30, 40, vaqt=y.kun_oldin(2))
        y.yechim(self.s2, self.m1, 4, vaqt=y.kun_oldin(3))
        y.yechim(self.s2, self.m1, 10, vaqt=y.kun_oldin(2))  # qayta urinish — K-2 ga kirmaydi
        y.yechim(self.s2, self.m2, 0, vaqt=y.kun_oldin(2), bosh=True)
        # s3 — natija yo‘q, 20 kun oldin qo‘shilgan → «faolsiz»
        y.yechim(self.s4, self.m1, 6, vaqt=y.kun_oldin(40))  # davrdan oldin
        y.writing_yarat(self.s4, vaqt=y.kun_oldin(2))

    def test_kpi_hamma_bolim(self):
        k = self.matritsa()["kpi"]
        # K-1: s1, s2, s4 (Writing) faol → 3/4 = 75%
        self.assertEqual(k["faollik"], {"foiz": 75, "faol": 3, "jami": 4})
        # K-2: (8 + 30 + 4) / (10 + 40 + 10) = 42/60 = 70%; s2 ning bo‘sh urinishi chiqarildi (1 ta)
        self.assertEqual(k["ortacha"], {"foiz": 70, "bosh_chiqarildi": 1})
        self.assertIsNone(k["bajarilish"])  # vazifalar PR-3 da
        self.assertEqual(k["etibor"], {"soni": 1, "sabablar": {"muddat_otdi": 0, "past_natija": 0, "faolsiz": 1}})

    def test_kpi_bolim_boyicha(self):
        kurs = self.matritsa(bolim="kurs")["kpi"]
        # Kurs: (8 + 4)/(10 + 10) = 60%; faol: s1, s2 → 2/4
        self.assertEqual(kurs["ortacha"], {"foiz": 60, "bosh_chiqarildi": 1})
        self.assertEqual(kurs["faollik"], {"foiz": 50, "faol": 2, "jami": 4})
        ielts = self.matritsa(bolim="ielts")["kpi"]
        self.assertEqual(ielts["ortacha"], {"foiz": 75, "bosh_chiqarildi": 0})  # 30/40
        self.assertEqual(ielts["faollik"], {"foiz": 25, "faol": 1, "jami": 4})
        ws = self.matritsa(bolim="ws")
        self.assertEqual(ws["kpi"]["ortacha"], {"foiz": None, "bosh_chiqarildi": 0})  # W/S band — K-2 ga kirmaydi
        self.assertEqual(ws["kpi"]["faollik"], {"foiz": 25, "faol": 1, "jami": 4})
        self.assertEqual(ws["ustunlar"], [])  # FT-1.5: ustunsiz bo‘lim

    def test_holatlar_va_bosh_katak(self):
        data = self.matritsa()
        holatlar = {r["id"]: (r["holat"], r["sabablar"]) for r in data["talabalar"]}
        self.assertEqual(holatlar[self.s1.id], ("barqaror", []))
        self.assertEqual(holatlar[self.s2.id], ("barqaror", []))
        self.assertEqual(holatlar[self.s3.id], ("etibor", ["faolsiz"]))
        self.assertEqual(holatlar[self.s4.id], ("barqaror", []))
        k = self.qator(data, self.s2)["kataklar"][f"unit:{self.unit.id}"]
        # m1 1-urinish 4/10 (bo‘sh m2 bajarilgan emas, o‘rtachani tushirmaydi): 40%, 1/2, chala, qizil
        self.assertEqual((k["togri"], k["bajarilgan"], k["chala"], k["holat"]), (40, 1, True, "qizil"))
        self.assertEqual((k["eng_yaxshi"], k["bosh"], k["urinishlar"]), (100, 1, 2))
        self.assertEqual(self.qator(data, self.s4)["oxirgi_natija"], _sana(y.kun_oldin(2)))

    def test_faqat_bosh_urinish_katakda_bosh(self):
        """QM-2.9: hamma javobi bo‘sh urinish o‘rtachaga kirmaydi, katakda «bo‘sh»."""
        t = y.talaba_yarat()
        y.azo_qil(self.guruh, t, kun=2)  # yangi o‘quvchi: «faolsiz» emas, «Ma’lumot yo‘q» bo‘lishi kerak
        y.yechim(t, self.m1, 0, vaqt=y.kun_oldin(1), bosh=True)
        data = self.matritsa()
        k = self.qator(data, t)["kataklar"][f"unit:{self.unit.id}"]
        self.assertEqual((k["holat"], k["togri"], k["bajarilgan"], k["bosh"]), ("bosh", None, 0, 1))
        # K-2 o‘zgarmadi (42/60), bo‘sh urinishlar 2 ta
        self.assertEqual(data["kpi"]["ortacha"], {"foiz": 70, "bosh_chiqarildi": 2})
        self.assertEqual(self.qator(data, t)["holat"], "malumot_yoq")  # bo‘sh urinish natija emas

    def test_filtrlar_kpi_ni_ozgartirmaydi(self):
        """QM-2.11 (FT-2.8)."""
        toliq = self.matritsa()
        etibor = self.matritsa(holat="etibor")
        self.assertEqual([r["id"] for r in etibor["talabalar"]], [self.s3.id])
        self.assertEqual(etibor["kpi"], toliq["kpi"])
        qidiruv = self.matritsa(q="anv")
        self.assertEqual([r["id"] for r in qidiruv["talabalar"]], [self.s1.id])
        self.assertEqual(qidiruv["kpi"], toliq["kpi"])
        login = self.matritsa(q=self.s2.username.upper())
        self.assertEqual([r["id"] for r in login["talabalar"]], [self.s2.id])

    def test_notogri_parametrlar(self):
        self.assertEqual(self.c.get(y.matritsa_url(self.guruh, bolim="mock")).status_code, 400)
        j = self.c.get(y.matritsa_url(self.guruh, holat="yomon"))
        self.assertEqual(j.status_code, 400)
        self.assertIn("holat", j.data)
        # Sana xato — standart davr (Head Teacher naqshi)
        data = self.matritsa(dan="2026-13-40", gacha="xato")
        self.assertEqual(data["davr"]["gacha"], timezone.localdate().isoformat())

    def test_karta_statistikasi_va_tarix(self):
        j = self.c.get(y.karta_url(self.guruh, self.s2))
        self.assertEqual(j.status_code, 200, j.data)
        s = j.data["statistika"]
        # K-2 shu o‘quvchi uchun: m1 1-urinishi 4/10 = 40%; bo‘sh 1 ta; boshlanmagan: ochiq Unit 1 da
        # m2 (faqat bo‘sh) — 1 ta
        self.assertEqual((s["ortacha"], s["bosh"], s["boshlanmagan"]), (40, 1, 1))
        tarix = j.data["tarix"]
        self.assertEqual(len(tarix), 3)
        # Yangisi yuqorida; m1 ning 2-urinishi; bo‘sh belgisi
        self.assertEqual({(r["urinish"], r["bosh"], r["ball"]) for r in tarix},
                         {(1, False, 4), (2, False, 10), (1, True, 0)})
        self.assertGreaterEqual(tarix[0]["sana"], tarix[-1]["sana"])
        self.assertEqual(j.data["vazifalar"], [])
        self.assertEqual(j.data["izohlar"], [])


class HolatTest(_Asos):
    """QM-2.10 (yangi o‘quvchi, faolsiz), QM-2.10a (E2), BR-12 (`gacha` dan keyingi natija)."""

    def setUp(self):
        super().setUp()
        self.unit, b = y.unit_yarat(self.daraja, 1)
        self.m = [y.mashq_yarat(b["students_book"], 20, tartib=i) for i in range(4)]

    def holat(self, talaba, **params):
        r = self.qator(self.matritsa(**params), talaba)
        return r["holat"], r["sabablar"]

    def test_yangi_va_eski_natijasiz(self):
        yangi = y.talaba_yarat()
        y.azo_qil(self.guruh, yangi, kun=2)
        eski = y.talaba_yarat()
        y.azo_qil(self.guruh, eski, kun=10)
        self.assertEqual(self.holat(yangi), ("malumot_yoq", []))
        self.assertEqual(self.holat(eski), ("etibor", ["faolsiz"]))

    def test_faolsiz_7_kun(self):
        t = y.talaba_yarat()
        y.azo_qil(self.guruh, t, kun=30)
        y.yechim(t, self.m[0], 18, vaqt=y.kun_oldin(8))
        self.assertEqual(self.holat(t), ("etibor", ["faolsiz"]))  # oxirgi natija 8 kun oldin
        y.yechim(t, self.m[1], 18, vaqt=y.kun_oldin(3))
        self.assertEqual(self.holat(t), ("barqaror", []))

    def test_gacha_dan_keyingi_natija_kirmaydi(self):
        t = y.talaba_yarat()
        y.azo_qil(self.guruh, t, kun=30)
        y.yechim(t, self.m[0], 18, vaqt=y.kun_oldin(1))
        gacha = _sana(y.kun_oldin(10))
        self.assertEqual(self.holat(t, gacha=gacha), ("etibor", ["faolsiz"]))
        r = self.qator(self.matritsa(gacha=gacha), t)
        self.assertIsNone(r["oxirgi_natija"])
        self.assertEqual(r["kataklar"][f"unit:{self.unit.id}"]["holat"], "boshlanmagan")

    def test_e2_misoli(self):
        t = y.talaba_yarat()
        y.azo_qil(self.guruh, t, kun=30)
        # 1-urinishlar: 6/20=30%, 8/20=40%, 9/20=45%, 12/20=60%
        for m, ball in zip(self.m, [6, 8, 9, 12]):
            y.yechim(t, m, ball, vaqt=y.kun_oldin(6))
        y.yechim(t, self.m[1], 16, vaqt=y.kun_oldin(5))  # 40% li qayta 80% → chiqariladi
        y.yechim(t, self.m[0], 15, vaqt=y.kun_oldin(2))  # 30% li qayta 75%
        # 5 kun oldingi holat: qolgan 3 ta — (6+9+12)/60 = 45% < 50 → E2
        self.assertEqual(self.holat(t, gacha=_sana(y.kun_oldin(4))), ("etibor", ["past_natija"]))
        # Bugun: 2 ta element qoldi (< 3) → E2 yo‘q
        self.assertEqual(self.holat(t), ("barqaror", []))

    def test_davrdan_oldingi_past_natija_e2_ga_kirmaydi(self):
        t = y.talaba_yarat()
        y.azo_qil(self.guruh, t, kun=60)
        for m in self.m[:3]:
            y.yechim(t, m, 2, vaqt=y.kun_oldin(40))  # 10% — lekin standart 30 kunlik davrdan oldin
        holat, sabablar = self.holat(t)
        self.assertNotIn("past_natija", sabablar)
        self.assertEqual((holat, sabablar), ("etibor", ["faolsiz"]))
        # Davr 40 kun oldingi kunni o‘z ichiga olsa — E2 bor (6/60 = 10%)
        _, sabablar = self.holat(t, dan=_sana(y.kun_oldin(45)))
        self.assertIn("past_natija", sabablar)


class FiltrlarJavobiTest(_Asos):
    def test_a1_tarkibi(self):
        y.unit_yarat(self.daraja, 1)
        t = y.talaba_yarat()
        y.azo_qil(self.guruh, t)
        nofaol = y.talaba_yarat(is_active=False)
        y.azo_qil(self.guruh, nofaol)
        j = self.c.get("/api/nazorat/filtrlar/")
        self.assertEqual(j.status_code, 200, j.data)
        self.assertEqual(j.data["guruhlar"], [{
            "id": self.guruh.id, "nomi": self.guruh.name,
            "daraja": {"id": self.daraja.id, "nomi": self.daraja.nomi},
            "rejim": "kurs", "talaba_soni": 1, "rol": "asosiy", "yoza_oladi": True,
        }])
        self.assertEqual(j.data["bolimlar"], ["all", "kurs", "ielts", "ws"])
        bugun = timezone.localdate()
        self.assertEqual(j.data["standart_davr"]["gacha"], bugun.isoformat())
        self.assertEqual(j.data["standart_davr"]["dan"], (bugun - timedelta(days=29)).isoformat())
