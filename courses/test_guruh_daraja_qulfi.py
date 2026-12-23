"""Matn-TZ 985 (2026-12-23): guruhga «boshlanish uniti» belgilash va qolgan
Unit'larni qulflash bekor qilindi. Talaba a'zo bo'lgan guruh darajasining
BARCHA Unit'lari ochiq; guruh boshqa darajaga o'tkazilsa (Beginner ->
Elementary) yangi darajaning Unit'lari ham darhol ochiq. Talabaning guruhi
bo'lmagan darajada eski ketma-ket (60%) qulf qoladi."""

from academics.models import Guruh, GuruhAzoligi
from courses.models import KursMashq, KursTugun
from courses.test_asos import KursApiAsos


class GuruhDarajasiQulfiTest(KursApiAsos):
    def setUp(self):
        super().setUp()
        GuruhAzoligi.objects.create(guruh=self.guruh, talaba=self.talaba)
        self.unitlar = self.unitlar_yarat(self.daraja)
        self.keyingi = KursTugun.objects.create(
            markaz=self.markaz, nomi="Elementary", parent=self.daraja.parent, tartib=1,
        )
        self.keyingi_unitlar = self.unitlar_yarat(self.keyingi)

    def unitlar_yarat(self, daraja):
        unitlar = []
        for i in range(3):
            unit = KursTugun.objects.create(
                markaz=self.markaz, nomi=f"Unit {i + 1}", parent=daraja, unit_darsi=True, tartib=i,
            )
            sb = KursTugun.objects.create(markaz=self.markaz, nomi="SB", parent=unit, tartib=0)
            KursMashq.objects.create(
                tugun=sb, savollar=[{"savol": "1", "variantlar": ["a", "b"], "togri": "a"}],
            )
            unitlar.append(unit)
        return unitlar

    def kod(self, unit):
        return self.mijoz(self.talaba).get(f"/api/kurslar/{unit.id}/mashqlar/").status_code

    def test_guruh_darajasining_hamma_uniti_ochiq(self):
        # Hech narsa yechilmagan, eski `boshlanish_unit` (Unit 1) qolgan — baribir hammasi ochiq.
        GuruhAzoligi.objects.filter(talaba=self.talaba).update(boshlanish_unit=self.unitlar[0])
        for unit in self.unitlar:
            self.assertNotEqual(self.kod(unit), 403, unit.nomi)

    def test_guruhsiz_darajada_ketma_ket_qulf_qoladi(self):
        self.assertNotEqual(self.kod(self.keyingi_unitlar[0]), 403)
        self.assertEqual(self.kod(self.keyingi_unitlar[1]), 403)
        self.assertEqual(self.kod(self.keyingi_unitlar[2]), 403)

    def test_guruh_boshqa_darajaga_otkazilsa_yangi_daraja_ochiladi(self):
        Guruh.objects.filter(pk=self.guruh.pk).update(daraja=self.keyingi)
        for unit in self.keyingi_unitlar:
            self.assertNotEqual(self.kod(unit), 403, unit.nomi)
