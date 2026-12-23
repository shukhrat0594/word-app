"""Matn-TZ 976: Elementary Unit 1 Vocabulary (va Games) so'zlari tarjimalari
admin yuborgan PDF bo'yicha almashtiriladi."""

from django.test import TestCase

from accounts.models import Markaz
from courses.elementary_u1_sozlar import almashtir, yangi_royxat
from courses.models import KursSoz, KursSozYechim, KursTugun
from django.contrib.auth import get_user_model


class ElementaryU1SozlarTest(TestCase):
    def setUp(self):
        self.markaz = Markaz.objects.create(name="SINOV markaz")
        daraja = KursTugun.objects.create(markaz=self.markaz, nomi="Elementary", kalit="elementary")
        self.unit = KursTugun.objects.create(
            markaz=self.markaz, nomi="Unit 1", kalit="elementary_unit_1", parent=daraja, unit_darsi=True
        )
        self.vocab = KursTugun.objects.create(
            markaz=self.markaz, nomi="Vocabulary", kalit="vocabulary", parent=self.unit
        )

    def test_fixture_pdf_boyicha(self):
        royxat = yangi_royxat()
        self.assertEqual(len(royxat), 59)
        s = {x["en"]: x for x in royxat}
        self.assertEqual(s["attendant"]["uz"], "xizmatchi, kuzatuvchi")
        self.assertEqual(s["attendant"]["ru"], "сопровождающий, служитель")
        self.assertEqual(s["cousin"]["uz"], "amakivachcha, tog‘avachcha, xolavachcha, ammavachcha")
        self.assertEqual(s["old"]["ru"], "старый; ... лет (о возрасте)")
        self.assertEqual(royxat[0]["en"], "alphabetical")
        self.assertEqual(royxat[-1]["en"], "wife")
        # turkum va misol saqlangan
        self.assertTrue(all(x.get("turkum") and x.get("misol") for x in royxat))

    def test_almashtirish_idempotent(self):
        talaba = get_user_model().objects.create(username="sinov_talaba_976")
        KursSozYechim.objects.create(talaba=talaba, tugun=self.vocab, ball=1, jami=2)
        eski = KursSoz.objects.create(
            tugun=self.vocab, tartib=5, en="attendant", uz="xizmatchi, nazoratchi", ru="служитель",
            turkum="n", misol="The attendant ...", sinonimlar={"uz": ["qorovul"]}, manba="wordlist",
        )
        KursSoz.objects.create(tugun=self.vocab, tartib=1, en="banana", uz="banan", ru="банан")

        hisobot = almashtir(KursTugun, KursSoz)
        self.assertEqual(hisobot, [(self.vocab.pk, 1, 58, 1)])

        sozlar = list(KursSoz.objects.filter(tugun=self.vocab))
        self.assertEqual(len(sozlar), 59)
        self.assertEqual([x.en for x in sozlar], [x["en"] for x in yangi_royxat()])
        eski.refresh_from_db()
        self.assertEqual((eski.uz, eski.ru, eski.tartib), ("xizmatchi, kuzatuvchi", "сопровождающий, служитель", 2))
        self.assertEqual(eski.sinonimlar, {"uz": ["qorovul"]})
        self.assertEqual(eski.misol, "The attendant ...")
        self.assertEqual(KursSozYechim.objects.filter(tugun=self.vocab).count(), 1)

        self.assertEqual(almashtir(KursTugun, KursSoz), [(self.vocab.pk, 0, 0, 0)])

    def test_boshqa_unitga_tegilmaydi(self):
        unit2 = KursTugun.objects.create(
            markaz=self.markaz, nomi="Unit 2", kalit="elementary_unit_2", parent=self.unit.parent
        )
        vocab2 = KursTugun.objects.create(markaz=self.markaz, nomi="Vocabulary", kalit="vocabulary", parent=unit2)
        KursSoz.objects.create(tugun=vocab2, en="aunt", uz="SINOV", ru="SINOV")
        almashtir(KursTugun, KursSoz)
        self.assertEqual(KursSoz.objects.get(tugun=vocab2).uz, "SINOV")
