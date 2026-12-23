"""Matn-TZ 978: Elementary Unit 2 Vocabulary (va Games) so'zlari yangi
PDF ro'yxatiga almashtiriladi."""

from django.test import TestCase

from accounts.models import Markaz
from courses.elementary_u2_vocab import SOZLAR, almashtir
from courses.models import KursSoz, KursTugun


class ElementaryU2VocabTest(TestCase):
    def setUp(self):
        self.markaz = Markaz.objects.create(name="SINOV markaz")
        unit = KursTugun.objects.create(
            markaz=self.markaz, nomi="Unit 2", kalit="elementary_unit_2", unit_darsi=True
        )
        self.vocab = KursTugun.objects.create(
            markaz=self.markaz, nomi="Vocabulary", kalit="vocabulary", parent=unit
        )
        boshqa_unit = KursTugun.objects.create(
            markaz=self.markaz, nomi="Unit 3", kalit="elementary_unit_3", unit_darsi=True
        )
        self.boshqa = KursTugun.objects.create(
            markaz=self.markaz, nomi="Vocabulary", kalit="vocabulary", parent=boshqa_unit
        )
        KursSoz.objects.create(
            tugun=self.vocab, tartib=1, en="accountant", uz="buxgalter, hisobchi", ru="бухгалтер",
            turkum="n", misol="He's an accountant.", manba="wordlist",
            sinonimlar={"uz": ["hisobchi"]},
        )
        KursSoz.objects.create(tugun=self.vocab, tartib=2, en="lawyer", uz="advokat", ru="юрист", manba="wordlist")
        KursSoz.objects.create(tugun=self.boshqa, tartib=1, en="lawyer", uz="advokat", ru="юрист")

    def test_almashtiriladi_idempotent(self):
        almashtir(KursTugun, KursSoz)
        hisobot = almashtir(KursTugun, KursSoz)
        self.assertEqual(hisobot, [(self.vocab.id, 62, 0, 0)])

        sozlar = list(self.vocab.sozlar.order_by("tartib"))
        self.assertEqual(len(sozlar), 62)
        self.assertEqual([(s.en, s.uz, s.ru) for s in sozlar], SOZLAR)
        self.assertNotIn("lawyer", [s.en for s in sozlar])
        self.assertTrue(all(s.manba == "wordlist" for s in sozlar))

        # Mavjud so'zning turkumi, misoli, sinonimlari saqlanadi
        acc = sozlar[0]
        self.assertEqual((acc.en, acc.uz, acc.turkum), ("accountant", "buxgalter", "n"))
        self.assertEqual(acc.misol, "He's an accountant.")
        self.assertEqual(acc.sinonimlar, {"uz": ["hisobchi"]})

        # Boshqa Unit'ga tegilmaydi
        self.assertEqual(list(self.boshqa.sozlar.values_list("en", flat=True)), ["lawyer"])

    def test_pdf_ro_yxati(self):
        self.assertEqual(len(SOZLAR), 62)
        self.assertEqual(len({en.lower() for en, _, _ in SOZLAR}), 62)
        self.assertIn(("the USA", "AQSh", "США"), SOZLAR)
        self.assertIn(("wrong", "noto'g'ri, xato", "неправильный, неверный"), SOZLAR)
