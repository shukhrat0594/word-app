"""QM-3.10 — Unit qulfi pariteti (BR-9.8, TQ-17) va QM-2.12 (drawer’dagi «Unit qulfi» qatori).

`nazorat.hisob.unit_qulflari` (xotiradagi nusxa) har o‘quvchi, har Unit va Unit ichidagi har xil
chuqurlikdagi tugun uchun saytning o‘z funksiyasi `courses.views._talaba_tugun_qulflanganmi` bilan
bir xil javob berishi shart. Sayt kodi chaqiriladi, natija qo‘lda yozilmaydi — ikki nusxa farqlansa
test yiqiladi. Qo‘lda kutilgan holatlar esa `KUTILGAN` jadvalida (nusxa ham, sayt ham ikkalasi
birdan xato bo‘lib qolmasligi uchun)."""

import random
from datetime import timedelta

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import User
from courses.models import KursTugun
from courses.views import _talaba_tugun_qulflanganmi
from nazorat import hisob

from . import yordamchi as y

SEED = 20261216


class QulfParitetiTest(TestCase):
    def setUp(self):
        self.vaqt = timezone.now() - timedelta(days=60)
        self.markaz = y.markaz_yarat()
        self.ustoz = y.user_yarat(User.Role.TEACHER, self.markaz)
        self.daraja = y.daraja_yarat(self.markaz)
        self.u = {}
        b = {}
        for i in range(1, 6):
            self.u[i], b[i] = y.unit_yarat(self.daraja, i)
        # U1: SB m11 (10), WB m12 (10), Tests t1 (10)
        self.m11 = y.mashq_yarat(b[1]["students_book"], 10)
        self.m12 = y.mashq_yarat(b[1]["workbook"], 10)
        self.t1 = y.mashq_yarat(b[1]["tests"], 10)
        # U2: SB m21 (10), SB ichidagi chuqur tugunda m22 (10), Tests t2 (5)
        self.chuqur = KursTugun.objects.create(markaz=self.markaz, parent=b[2]["students_book"], nomi="SINOV chuqur")
        self.m21 = y.mashq_yarat(b[2]["students_book"], 10)
        self.m22 = y.mashq_yarat(self.chuqur, 10)
        self.t2 = y.mashq_yarat(b[2]["tests"], 5)
        # U3: SB m31 (10) va savolsiz m32 — qulfda hisobga olinadi
        self.m31 = y.mashq_yarat(b[3]["students_book"], 10)
        self.m32 = y.mashq_yarat(b[3]["workbook"], 0)
        # U4: mashqsiz — keyingi Unit sayt qoidasida doim yopiq
        # U5: SB m51 (5)
        self.m51 = y.mashq_yarat(b[5]["students_book"], 5)
        self.bolimlar = b
        self.guruh = y.guruh_yarat(self.markaz, self.ustoz, self.daraja)
        self.arxiv = y.guruh_yarat(self.markaz, self.ustoz, self.daraja, faol=False)
        boshqa_daraja = y.daraja_yarat(self.markaz, "SINOV boshqa daraja")
        self.boshqa_unit, _ = y.unit_yarat(boshqa_daraja, 99)
        self.boshqa_guruh = y.guruh_yarat(self.markaz, self.ustoz, boshqa_daraja)
        self.talabalar = []

    # ── yordamchilar ──
    def yech(self, talaba, mashq, ball, bosh=False):
        self.vaqt += timedelta(minutes=1)  # vaqtlar har xil: sayt faqat `-created_at` bo‘yicha saralaydi
        y.yechim(talaba, mashq, ball, vaqt=self.vaqt, bosh=bosh)

    def talaba(self, ism, rol=User.Role.STUDENT, azo=False, **qoshimcha):
        """Matn-TZ 985: shu darajadagi guruh a’zosiga hamma Unit ochiq — ketma-ket qulf faqat
        o‘quvchining guruhi bo‘lmagan darajada qoladi. Shuning uchun qulf holatlari a’zo
        bo‘lmagan o‘quvchilarda tekshiriladi (`azo=False`)."""
        t = y.user_yarat(rol, ism=ism, **qoshimcha)
        if azo:
            y.azo_qil(self.guruh, t)
        self.talabalar.append(t)
        return t

    def tugunlar(self, i):
        """Unit, uning SB bolasi, chuqur tugun (U2) va Tests tuguni — sayt har biri uchun eng yaqin Unit’ni oladi."""
        natija = [self.u[i], self.bolimlar[i]["students_book"], self.bolimlar[i]["tests"]]
        if i == 2:
            natija.append(self.chuqur)
        return natija

    def nusxa(self):
        idlar = [t.id for t in self.talabalar]
        tuz = hisob.daraja_tuzilmasi(self.daraja.id)
        kurs_ur = hisob.kurs_urinishlari(idlar, tuz.mashq_idlari)
        return hisob.unit_qulflari(
            [(t.id, t.role, t.is_superuser) for t in self.talabalar],
            [(u["id"], u["tartib"]) for u in tuz.unitlar],
            tuz.unit_mashqlari,
            hisob._oxirgi_urinishlar(kurs_ur),
            hisob.darajadagi_azolar(idlar, self.daraja.id),
        )

    def paritetni_tekshir(self):
        nusxa = self.nusxa()
        tekshirildi = 0
        for t in self.talabalar:
            user = User.objects.get(pk=t.pk)  # toza obyekt: simulyatsiya belgilarisiz
            for i, unit in self.u.items():
                for tugun in self.tugunlar(i):
                    sayt = _talaba_tugun_qulflanganmi(user, tugun)
                    self.assertEqual(nusxa[(t.id, unit.id)], sayt,
                                     f"{t.first_name}: Unit {i}, tugun «{tugun.nomi}»: nusxa≠sayt")
                    tekshirildi += 1
        return nusxa, tekshirildi

    def kutilgan(self, nusxa, talaba, qulflar):
        """`qulflar` — U1..U5 uchun qo‘lda: True = qulflangan."""
        self.assertEqual([nusxa[(talaba.id, self.u[i].id)] for i in range(1, 6)], qulflar, talaba.first_name)

    # ── sanab chiqilgan holatlar ──
    def test_sanalgan_holatlar(self):
        hech = self.talaba("hech_narsa")
        chegara = self.talaba("roppa_rosa_60")  # U1: 6+6 = 12/20 = 60% → o‘tdi; Tests yechilmagan — to‘smaydi
        self.yech(chegara, self.m11, 6)
        self.yech(chegara, self.m12, 6)
        past = self.talaba("55_foiz")  # 11/20 = 55%
        self.yech(past, self.m11, 6)
        self.yech(past, self.m12, 5)
        chala = self.talaba("chala")  # m12 yechilmagan
        self.yech(chala, self.m11, 10)
        oxirgi = self.talaba("oxirgi_past")  # 1-urinishlar 100%, oxirgi m11 = 1/10 → 11/20 = 55%
        self.yech(oxirgi, self.m11, 10)
        self.yech(oxirgi, self.m12, 10)
        self.yech(oxirgi, self.m11, 1)
        bosh = self.talaba("oxirgisi_bosh")  # oxirgi urinish bo‘sh → 0 bo‘lib kiradi: 10/20 = 50%
        self.yech(bosh, self.m11, 10)
        self.yech(bosh, self.m12, 10)
        self.yech(bosh, self.m11, 0, bosh=True)
        testli = self.talaba("tests_tushiradi")  # U1: 7+7+0 = 14/30 = 46,7% → yopiq
        self.yech(testli, self.m11, 7)
        self.yech(testli, self.m12, 7)
        self.yech(testli, self.t1, 0)
        testli_ok = self.talaba("tests_bilan_otdi")  # 10+10+0 = 20/30 = 66,7% → ochiq
        self.yech(testli_ok, self.m11, 10)
        self.yech(testli_ok, self.m12, 10)
        self.yech(testli_ok, self.t1, 0)
        # U2 → U3: m21, m22 (chuqur tugun) va Tests t2; U3 → U4: savolsiz m32 ham yechilishi shart
        uzoq = self.talaba("U4_gacha")
        for m, ball in ((self.m11, 10), (self.m12, 10), (self.m21, 10), (self.m22, 6), (self.t2, 0),
                        (self.m31, 10), (self.m32, 0)):
            self.yech(uzoq, m, ball)  # U2: 16/25 = 64% ✓; U3: 10/10 (m32 0/0) ✓
        savolsiz = self.talaba("savolsiz_yechilmagan")
        for m, ball in ((self.m11, 10), (self.m12, 10), (self.m21, 10), (self.m22, 10), (self.m31, 10)):
            self.yech(savolsiz, m, ball)
        chuqur = self.talaba("chuqur_yechilmagan")  # m22 (chuqur tugun) yechilmagan — U3 yopiq
        for m in (self.m11, self.m12, self.m21):
            self.yech(chuqur, m, 10)
        # Matn-TZ 985: shu darajadagi guruh a’zosi — hech narsa yechmagan bo‘lsa ham hamma Unit ochiq;
        # eski `boshlanish_unit` (U2) endi ta’sir qilmaydi.
        azo = self.talaba("guruh_azosi", azo=True)
        azo.guruhazoligi_set.update(boshlanish_unit=self.u[2])
        arxiv_azo = self.talaba("arxiv_guruh_azosi")  # arxiv guruh ham shu daraja — hammasi ochiq
        y.azo_qil(self.arxiv, arxiv_azo)
        boshqa_azo = self.talaba("boshqa_daraja_azosi")  # boshqa daraja guruhi — bu darajada ketma-ket qulf
        y.azo_qil(self.boshqa_guruh, boshqa_azo, boshlanish_unit=self.boshqa_unit)
        oqituvchi_azo = self.talaba("oqituvchi_roli", rol=User.Role.TEACHER)  # talaba emas — hammasi ochiq
        owner_azo = self.talaba("owner_talaba_roli", is_superuser=True)  # haqiqiy owner — hammasi ochiq

        nusxa, soni = self.paritetni_tekshir()
        Y, O = True, False
        self.kutilgan(nusxa, hech, [O, Y, Y, Y, Y])
        self.kutilgan(nusxa, chegara, [O, O, Y, Y, Y])
        self.kutilgan(nusxa, past, [O, Y, Y, Y, Y])
        self.kutilgan(nusxa, chala, [O, Y, Y, Y, Y])
        self.kutilgan(nusxa, oxirgi, [O, Y, Y, Y, Y])
        self.kutilgan(nusxa, bosh, [O, Y, Y, Y, Y])
        self.kutilgan(nusxa, testli, [O, Y, Y, Y, Y])
        self.kutilgan(nusxa, testli_ok, [O, O, Y, Y, Y])
        self.kutilgan(nusxa, uzoq, [O, O, O, O, Y])  # U4 mashqsiz — U5 yopiq
        self.kutilgan(nusxa, savolsiz, [O, O, O, Y, Y])
        self.kutilgan(nusxa, chuqur, [O, O, Y, Y, Y])
        self.kutilgan(nusxa, azo, [O, O, O, O, O])
        self.kutilgan(nusxa, arxiv_azo, [O, O, O, O, O])
        self.kutilgan(nusxa, boshqa_azo, [O, Y, Y, Y, Y])
        self.kutilgan(nusxa, oqituvchi_azo, [O, O, O, O, O])
        self.kutilgan(nusxa, owner_azo, [O, O, O, O, O])
        self.assertEqual(soni, len(self.talabalar) * 16)

    def test_tasodifiy(self):
        """Seed’li tasodifiy ma’lumot: 30 o‘quvchi, 0–3 urinish, bo‘sh urinishlar, guruh a’zoligi."""
        rnd = random.Random(SEED)
        mashqlar = [(self.m11, 10), (self.m12, 10), (self.t1, 10), (self.m21, 10), (self.m22, 10),
                    (self.t2, 5), (self.m31, 10), (self.m32, 0), (self.m51, 5)]
        for n in range(30):
            t = self.talaba(f"tasodifiy_{n}")
            if rnd.random() < 0.2:
                y.azo_qil(rnd.choice((self.guruh, self.arxiv, self.boshqa_guruh)), t)
            for m, savol in mashqlar:
                for _ in range(rnd.choice((0, 0, 1, 1, 2, 3))):
                    if rnd.random() < 0.15:
                        self.yech(t, m, 0, bosh=True)
                    else:
                        # Ko‘proq 60% atrofida — chegara holatlari tez-tez chiqsin
                        self.yech(t, m, min(savol, max(0, round(rnd.gauss(0.62, 0.2) * savol))))
        nusxa, soni = self.paritetni_tekshir()
        self.assertEqual(soni, 30 * 16)
        # Test haqiqatan har xil holatni qamraydi (hammasi ochiq yoki hammasi yopiq emas)
        qiymatlar = [nusxa[(t.id, self.u[2].id)] for t in self.talabalar]
        self.assertIn(True, qiymatlar)
        self.assertIn(False, qiymatlar)

    def test_sorovlar_soni_oquvchilarga_bogliq_emas(self):
        for n in range(3):
            t = self.talaba(f"q{n}")
            self.yech(t, self.m11, 10)
        with CaptureQueriesContext(connection) as kichik:
            self.nusxa()
        for n in range(20):
            t = self.talaba(f"qq{n}")
            self.yech(t, self.m12, 5)
        with CaptureQueriesContext(connection) as katta:
            self.nusxa()
        self.assertEqual(len(kichik), len(katta))

    def test_drawer_unit_qulfi_sayt_bilan_bir_xil(self):
        """QM-2.12: A-3 dagi `unit_qulfi_ochiq` = sayt qoidasi (`_talaba_tugun_qulflanganmi` inkori)."""
        a = self.talaba("drawer_a", azo=True)
        for m, ball in ((self.m11, 6), (self.m12, 6), (self.m21, 10), (self.m22, 2), (self.t2, 0)):
            self.yech(a, m, ball)  # U1 60% ✓; U2 12/25 = 48% ✗ — lekin guruh a’zosi, qulf yo‘q
        b = self.talaba("drawer_b", azo=True)
        self.yech(b, self.m11, 10)
        c = y.mijoz(self.ustoz)
        for t in (a, b):
            j = c.get(y.karta_url(self.guruh, t))
            self.assertEqual(j.status_code, 200, j.data)
            user = User.objects.get(pk=t.pk)
            for qator in j.data["unitlar"]:
                unit = KursTugun.objects.get(pk=qator["id"])
                self.assertEqual(qator["unit_qulfi_ochiq"], not _talaba_tugun_qulflanganmi(user, unit), qator)
        j = c.get(y.karta_url(self.guruh, a))
        self.assertEqual([u["unit_qulfi_ochiq"] for u in j.data["unitlar"]], [True] * 5)
