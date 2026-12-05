"""Xodimlar davomati: QR + geolokatsiya (Matn-TZ 797)."""

import time as _soat_mod
from datetime import datetime, time
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.test import TestCase

from accounts.models import Bildirishnoma
from crm.models import (
    DavomatUrinishi, Filial, XodimDavomatPin, XodimIshJadvali, XodimKelishi, XodimProfil, XodimQurilmasi,
)
from crm.qrkod import qr_matritsa
from crm.test_api import ApiAsos
from crm.xodim_davomati import hms, ip_mosmi, ip_royxatini_tozala, masofa_m, pin_hash

TOSHKENT = ZoneInfo("Asia/Tashkent")
LAT, LNG = 41.311081, 69.240562
TELEFON = "telefon-kaliti-0123456789abcdef"
PIN, ADMIN_PIN = "4821", "1357"
SKAN = "/api/crm/xodim-davomati/skan/"
_YOQ = object()  # skan(): maydonni so'rovdan butunlay olib tashlash


def vaqt(soat, daqiqa=0, soniya=0, kun=7):
    """2026-12-07 — dushanba."""
    return datetime(2026, 12, kun, soat, daqiqa, soniya, 123456, tzinfo=TOSHKENT)


class HisobTest(TestCase):
    def test_haversine(self):
        # Kenglik bo'yicha 0.001° ≈ 111 m.
        self.assertAlmostEqual(masofa_m(LAT, LNG, LAT + 0.001, LNG), 111.2, delta=0.5)
        self.assertEqual(masofa_m(LAT, LNG, LAT, LNG), 0)

    def test_ip(self):
        self.assertTrue(ip_mosmi("84.54.70.15", ["84.54.70.0/24"]))
        self.assertTrue(ip_mosmi("10.0.0.1", ["yomon", "10.0.0.1"]))
        self.assertFalse(ip_mosmi("10.0.0.2", ["10.0.0.1"]))
        self.assertFalse(ip_mosmi("", ["10.0.0.1"]))
        self.assertEqual(ip_royxatini_tozala("1.2.3.4, 5.6.7.0/24\n1.2.3.4"), ["1.2.3.4", "5.6.7.0/24"])
        with self.assertRaises(ValueError):
            ip_royxatini_tozala("1.2.3.999")

    def test_qr_dekodlanadi(self):
        """O'z QR generatorimiz — haqiqiy dekoder (OpenCV) o'qiy olishi kerak, 1–10 versiyalar."""
        try:
            import cv2
            import numpy as np
        except ImportError:
            self.skipTest("OpenCV o'rnatilmagan")
        matnlar = ["A", "https://lms.utmost-academy.uz/attendance/scan?branch_id=12&token=" + "x" * 32]
        matnlar += ["https://e.uz/?t=" + ("Zq9-_" * 50)[:n] for n in range(10, 200, 15)]
        versiyalar = set()
        for matn in matnlar:
            m = np.pad(np.array(qr_matritsa(matn), dtype=np.uint8), 4)
            versiyalar.add((len(m) - 8 - 17) // 4)
            rasm = cv2.resize(((1 - m) * 255).astype(np.uint8), None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)
            self.assertEqual(cv2.QRCodeDetector().detectAndDecode(rasm)[0], matn)
        self.assertEqual(versiyalar, set(range(1, 11)))
        with self.assertRaises(ValueError):
            qr_matritsa("x" * 300)

    def test_hms(self):
        self.assertEqual(hms(134), "00:02:14")
        self.assertEqual(hms(3 * 3600 + 5), "03:00:05")


class SkanAsos(ApiAsos):
    def setUp(self):
        super().setUp()
        self.filial.kenglik, self.filial.uzunlik = LAT, LNG
        self.filial.qr_token = "sinov-qr-kaliti"
        self.filial.save()
        self.xodim = self.oqituvchi
        self.m = self.mijoz(self.xodim)  # CRM paneliga kira olmasligini tekshirish uchun
        # Matn-TZ 822: xodim CRM'ga kirmaydi — 4 xonali PIN bilan aniqlanadi.
        XodimDavomatPin.objects.create(xodim=self.xodim, pin_hash=pin_hash(PIN), oyna_boshi=vaqt(0))
        XodimDavomatPin.objects.create(xodim=self.admin, pin_hash=pin_hash(ADMIN_PIN), oyna_boshi=vaqt(0))

    def skan(self, mijoz=None, hozir=None, ip=None, **qoshimcha):
        d = {"branch_id": self.filial.id, "token": "sinov-qr-kaliti", "pin": PIN, "lat": LAT + 0.0001, "lng": LNG,
             "accuracy": 15, "device_token": TELEFON}
        d.update(qoshimcha)
        d = {k: v for k, v in d.items() if v is not _YOQ}
        sarlavha = {"HTTP_X_FORWARDED_FOR": ip} if ip else {}
        with patch("django.utils.timezone.now", return_value=hozir or vaqt(8, 55)):
            return (mijoz or self.mijoz()).post(SKAN, d, format="json", **sarlavha)


class SkanTest(SkanAsos):
    def test_kelish_gps(self):
        j = self.skan(hozir=vaqt(8, 55, 7))
        self.assertEqual(j.status_code, 200, j.content)
        self.assertEqual(j.data["amal"], "check_in")
        self.assertEqual(j.data["usul"], "gps")
        self.assertEqual(j.data["vaqt"], "2026-12-07 08:55:07")  # soniya aniqligida, server vaqti
        self.assertIn("no-store", j["Cache-Control"])
        y = XodimKelishi.objects.get()
        self.assertEqual(y.kelgan.microsecond, 0)
        self.assertLess(y.kelish_masofa, 40)
        # Matn-TZ 846: telefon biriktirilmaydi.
        self.assertFalse(XodimQurilmasi.objects.exists())
        self.assertTrue(DavomatUrinishi.objects.get().muvaffaqiyatli)

    def test_telefon_soati_inobatga_olinmaydi(self):
        j = self.skan(hozir=vaqt(9, 0, 1), vaqt="2026-12-07T08:00:00", timestamp=0)
        self.assertEqual(j.data["vaqt"], "2026-12-07 09:00:01")

    def test_qr_notogri_yoki_eski(self):
        j = self.skan(token="boshqa")
        self.assertEqual(j.status_code, 400)
        self.assertEqual(j.data["sabab"], "invalid_qr")
        # «QR-kodni yangilash» — eski kod darhol ishlamaydi.
        admin = self.mijoz(self.owner)
        yangi = admin.post(f"/api/crm/filiallar/{self.filial.id}/qr-yangilash/").data["qr_token"]
        self.assertNotEqual(yangi, "sinov-qr-kaliti")
        self.assertEqual(self.skan().data["sabab"], "invalid_qr")
        self.assertEqual(self.skan(token=yangi).status_code, 200)
        u = DavomatUrinishi.objects.filter(muvaffaqiyatli=False).first()
        self.assertEqual(u.filial_id, self.filial.id)

    def test_qr_buzilgan_qiymatlar_500_bermaydi(self):
        """Lotin bo'lmagan harfli kalit, matnli yoki juda katta filial raqami — 400 va jurnalda."""
        for qiymat in ({"token": "ёзув-калит"}, {"branch_id": "abc"}, {"branch_id": 10 ** 20}):
            j = self.skan(**qiymat)
            self.assertEqual(j.status_code, 400, (qiymat, j.content))
            self.assertEqual(j.data["sabab"], "invalid_qr")
        self.assertEqual(DavomatUrinishi.objects.filter(rad_sababi="invalid_qr").count(), 3)

    def test_radiusdan_tashqari_bloklanadi(self):
        j = self.skan(lat=LAT + 0.001)  # ~111 m
        self.assertEqual(j.status_code, 400)
        self.assertEqual(j.data["sabab"], "out_of_radius")
        self.assertFalse(XodimKelishi.objects.exists())
        u = DavomatUrinishi.objects.get()
        self.assertAlmostEqual(float(u.masofa_m), 111.2, delta=0.5)
        self.assertEqual(float(u.lat), LAT + 0.001)

    def test_wifi_ip_zaxirasi(self):
        self.filial.ruxsat_ip = ["127.0.0.1"]
        self.filial.save()
        j = self.skan(lat=LAT + 0.001)
        self.assertEqual(j.status_code, 200, j.content)
        self.assertEqual(j.data["usul"], "ip_fallback")
        self.assertEqual(XodimKelishi.objects.get().usul, "ip_fallback")

    def test_past_aniqlik(self):
        j = self.skan(accuracy=250)
        self.assertEqual(j.data["sabab"], "low_accuracy")

    def test_gps_ruxsat_berilmagan(self):
        j = self.skan(lat=None, lng=None, gps_xato="PERMISSION_DENIED")
        self.assertEqual(j.data["sabab"], "gps_denied")
        self.assertIn("GPS", j.data["detail"])

    def test_pin_bilan_xodim_aniqlanadi_loginsiz(self):
        """Matn-TZ 822: CRM'ga kirmagan telefon — faqat PIN; jurnalda PIN egasi."""
        j = self.skan()
        self.assertEqual(j.status_code, 200, j.content)
        self.assertEqual(XodimKelishi.objects.get().xodim, self.xodim)
        self.assertEqual(DavomatUrinishi.objects.get().xodim, self.xodim)
        # Telefonda eski / yaroqsiz kirish kaliti qolgan bo'lsa ham 401 emas.
        m = self.mijoz()
        m.credentials(HTTP_AUTHORIZATION="Bearer eskirgan.kalit.xxx")
        j = self.skan(mijoz=m, hozir=vaqt(18))
        self.assertEqual(j.status_code, 200, j.content)
        self.assertEqual(j.data["amal"], "check_out")

    def test_pin_notogri(self):
        for pin in ("0000", "", None, "12a4", "48210", 4821.0, True):
            j = self.skan(pin=pin)
            self.assertEqual(j.status_code, 400, (pin, j.content))
            self.assertEqual(j.data["sabab"], "invalid_pin")
            DavomatUrinishi.objects.all().delete()  # cheklovga yetmasin
        self.assertFalse(XodimKelishi.objects.exists())
        # Arxivdagi xodimning PIN'i ishlamaydi.
        self.xodim.is_active = False
        self.xodim.save()
        self.assertEqual(self.skan().data["sabab"], "invalid_pin")
        u = DavomatUrinishi.objects.get()
        self.assertIsNone(u.xodim)
        self.assertEqual(u.rad_sababi, "invalid_pin")

    def test_kop_notogri_pin_bloklanadi(self):
        """Matn-TZ 846: bitta IP'dan 15 daqiqada 10 ta noto'g'ri PIN — 15 daqiqa blok."""
        for _ in range(10):
            self.assertEqual(self.skan(pin="0000").data["sabab"], "invalid_pin")
        # 11-urinish — to'g'ri PIN bo'lsa ham shu IP'dan 15 daqiqa blok.
        j = self.skan()
        self.assertEqual(j.status_code, 429)
        self.assertEqual(j.data["sabab"], "too_many_pins")
        # 15 daqiqadan keyin (urinishlar 08:55 da edi) yana ishlaydi.
        j = self.skan(hozir=vaqt(9, 11))
        self.assertEqual(j.status_code, 200, j.content)

    def test_bloklangan_urinish_blokni_uzaytirmaydi(self):
        """Filial Wi-Fi (bitta IP) da notanish telefonlardan 10 noto'g'ri urinish — IP bloklanadi.
        Blok paytidagi urinishlar sanalmaydi: aks holda ertalabki oqimda blok cheksiz cho'zilib,
        butun filial davomat qila olmay qolardi."""
        U = DavomatUrinishi
        U.objects.bulk_create([U(filial=self.filial, ip="127.0.0.1", rad_sababi="invalid_pin", notanish=True)
                               for _ in range(10)])
        U.objects.update(vaqt=vaqt(8, 55))
        j = self.skan(hozir=vaqt(9, 5))  # boshqa telefon, to'g'ri PIN — IP bloklangan
        self.assertEqual(j.status_code, 429, j.content)
        U.objects.bulk_create([U(filial=self.filial, ip="127.0.0.1", rad_sababi="too_many_pins") for _ in range(25)])
        U.objects.filter(rad_sababi="too_many_pins").update(vaqt=vaqt(9, 5))
        # Noto'g'ri PIN'lardan 15 daqiqa o'tdi — blok ochiladi.
        j = self.skan(hozir=vaqt(9, 11))
        self.assertEqual(j.status_code, 200, j.content)

    def test_ip_ogohlantirishi_faqat_ownerga(self):
        """IP bloki haqidagi ogohlantirish faqat owner'ga (Matn-TZ 828: bo'lim faqat owner'ga)."""
        for _ in range(11):
            self.skan(pin="0000")
        self.assertTrue(Bildirishnoma.objects.filter(foydalanuvchi=self.owner, havola__contains="xodim-davomati").exists())
        self.assertFalse(Bildirishnoma.objects.filter(foydalanuvchi=self.admin).exists())

    def test_kelish_ketish_va_5_daqiqa(self):
        self.skan(hozir=vaqt(8, 50))
        j = self.skan(hozir=vaqt(8, 53))
        self.assertEqual(j.status_code, 409)
        self.assertEqual(j.data["sabab"], "too_soon")
        j = self.skan(hozir=vaqt(17, 0, 30))
        self.assertEqual(j.data["amal"], "check_out")
        self.assertEqual(j.data["yozuv"]["ishlangan"], "08:10:30")
        self.assertEqual(self.skan(hozir=vaqt(17, 30)).data["sabab"], "already_done")
        # Ertasi kuni yana kelish.
        self.assertEqual(self.skan(hozir=vaqt(9, 0, kun=8)).data["amal"], "check_in")

    def test_kechikish_va_erta_ketish_soniyada(self):
        XodimIshJadvali.objects.create(xodim=self.xodim, hafta_kuni=1, boshlanish=time(9), tugash=time(18))
        j = self.skan(hozir=vaqt(9, 2, 14))
        self.assertEqual(j.data["yozuv"]["kechikish"], "00:02:14")
        self.assertEqual(j.data["yozuv"]["holat"], "late")
        j = self.skan(hozir=vaqt(17, 59, 0))
        y = XodimKelishi.objects.get()
        self.assertEqual((y.kechikish_soniya, y.erta_ketish_soniya, y.holat), (134, 60, "late_and_early"))

    def test_qr_va_gps_boshqa_filialda(self):
        """TZ 2.5: QR — A filialniki, GPS — B filial hududida: qabul qilinmaydi (Wi-Fi IP mos bo'lsa ham)."""
        Filial.objects.create(markaz_id=self.filial.markaz_id, nomi="B filial", kenglik=LAT + 0.01, uzunlik=LNG)
        self.filial.ruxsat_ip = ["127.0.0.1"]
        self.filial.save()
        j = self.skan(lat=LAT + 0.01)
        self.assertEqual(j.status_code, 400, j.content)
        self.assertEqual(j.data["sabab"], "branch_mismatch")
        self.assertIn("B filial", j.data["detail"])
        self.assertFalse(XodimKelishi.objects.exists())
        self.assertEqual(DavomatUrinishi.objects.get().xodim, self.xodim)
        # A filial hududida — qabul.
        self.assertEqual(self.skan().status_code, 200)

    def test_boshqa_filialga_borgan(self):
        """TZ 2.6: o'z filiali A, B filial QR + B hududi — qabul, majburiy izoh avtomatik."""
        b = Filial.objects.create(markaz_id=self.filial.markaz_id, nomi="B filial", kenglik=LAT + 0.01, uzunlik=LNG,
                                  qr_token="b-qr-kaliti")
        XodimIshJadvali.objects.create(xodim=self.xodim, filial=self.filial, hafta_kuni=1,
                                       boshlanish=time(9), tugash=time(18))
        j = self.skan(branch_id=b.id, token="b-qr-kaliti", lat=LAT + 0.01)
        self.assertEqual(j.status_code, 200, j.content)
        y = XodimKelishi.objects.get()
        self.assertEqual(y.filial, b)
        self.assertTrue(y.boshqa_filial)
        self.assertIn(self.filial.nomi, y.filial_izoh)
        self.assertIn("B filial", y.filial_izoh)
        self.assertTrue(j.data["yozuv"]["boshqa_filial"])
        # Kunlik jadvalda belgi va izoh ko'rinadi.
        with patch("django.utils.timezone.now", return_value=vaqt(12)):
            r = self.mijoz(self.owner).get("/api/crm/xodim-davomati/?sana=2026-12-07")
        q = next(x for x in r.data["qatorlar"] if x["xodim_id"] == self.xodim.id)
        self.assertTrue(q["boshqa_filial"])
        self.assertEqual(q["filial_izoh"], y.filial_izoh)

    def test_oz_filialida_izoh_yoq(self):
        """Grafik filiali yo'q — profil filiallari asos; o'z filialida belgi oddiy."""
        profil = XodimProfil.objects.create(user=self.xodim)
        profil.filiallar.add(self.filial)
        self.assertEqual(self.skan().status_code, 200)
        y = XodimKelishi.objects.get()
        self.assertFalse(y.boshqa_filial)
        self.assertEqual(y.filial_izoh, "")

    def test_kechirimli_vaqt(self):
        XodimIshJadvali.objects.create(xodim=self.xodim, hafta_kuni=1, boshlanish=time(9), tugash=time(18),
                                       kechirim_soniya=300)
        self.skan(hozir=vaqt(9, 4))
        self.assertEqual(XodimKelishi.objects.get().holat, "on_time")


class PanelTest(SkanAsos):
    def test_kunlik_jadval_va_ruxsat(self):
        XodimIshJadvali.objects.create(xodim=self.admin, hafta_kuni=1, boshlanish=time(9), tugash=time(18))
        self.skan(hozir=vaqt(8, 59))
        with patch("django.utils.timezone.now", return_value=vaqt(12)):
            r = self.mijoz(self.owner).get("/api/crm/xodim-davomati/?sana=2026-12-07")
        self.assertEqual(r.status_code, 200)
        holatlar = {q["xodim_id"]: q["holat"] for q in r.data["qatorlar"]}
        self.assertEqual(holatlar, {self.xodim.id: "on_time", self.admin.id: "kelmagan"})
        # O'qituvchi CRM paneliga kira olmaydi.
        self.assertEqual(self.m.get("/api/crm/xodim-davomati/").status_code, 403)
        self.assertEqual(self.m.get(f"/api/crm/filiallar/{self.filial.id}/davomat-sozlama/").status_code, 403)

    def test_ketish_belgilanmagan(self):
        self.skan(hozir=vaqt(8, 59))
        with patch("django.utils.timezone.now", return_value=vaqt(10, kun=8)):
            r = self.mijoz(self.owner).get("/api/crm/xodim-davomati/?sana=2026-12-07&holat=missing_checkout")
        self.assertEqual(len(r.data["qatorlar"]), 1)

    def test_sabab_tasdiqlash(self):
        XodimIshJadvali.objects.create(xodim=self.xodim, hafta_kuni=1, boshlanish=time(9), tugash=time(18))
        j = self.skan(hozir=vaqt(9, 10))
        yid, kalit = j.data["yozuv"]["id"], j.data["sabab_kaliti"]
        # Matn-TZ 822: xodim CRM'ga kirmagan — skan javobidagi kalit bilan yozadi.
        anonim = self.mijoz()
        self.assertEqual(anonim.post(f"/api/crm/xodim-davomati/men/{yid}/sabab/", {"izoh": "x"},
                                     format="json").status_code, 401)
        self.assertEqual(anonim.post(f"/api/crm/xodim-davomati/men/{yid}/sabab/", {"izoh": "x", "kalit": "soxta"},
                                     format="json").status_code, 404)
        boshqa_id = XodimKelishi.objects.create(xodim=self.admin, sana=vaqt(9).date(), kelgan=vaqt(9)).id
        self.assertEqual(anonim.post(f"/api/crm/xodim-davomati/men/{boshqa_id}/sabab/", {"izoh": "x", "kalit": kalit},
                                     format="json").status_code, 404)
        r = anonim.post(f"/api/crm/xodim-davomati/men/{yid}/sabab/", {"izoh": "Tirbandlik", "kalit": kalit}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["sabab_holati"], "pending")
        # Kalit 12 soatdan keyin eskiradi.
        with patch("django.core.signing.time.time", return_value=_soat_mod.time() + 13 * 3600):
            self.assertEqual(anonim.post(f"/api/crm/xodim-davomati/men/{yid}/sabab/", {"izoh": "y", "kalit": kalit},
                                         format="json").status_code, 404)
        r = self.mijoz(self.owner).post(f"/api/crm/xodim-davomati/{yid}/sabab/", {"qaror": "approved"}, format="json")
        self.assertEqual(r.data["sabab_holati"], "approved")
        # Boshqa xodim birovning yozuviga sabab yoza olmaydi.
        r = self.mijoz(self.admin).post(f"/api/crm/xodim-davomati/men/{yid}/sabab/", {"izoh": "x"}, format="json")
        self.assertEqual(r.status_code, 404)

    def test_kechikkan_filtri_ikkalasini_ham_korsatadi(self):
        XodimIshJadvali.objects.create(xodim=self.xodim, hafta_kuni=1, boshlanish=time(9), tugash=time(18))
        self.skan(hozir=vaqt(9, 5))
        self.skan(hozir=vaqt(17))
        with patch("django.utils.timezone.now", return_value=vaqt(19)):
            r = self.mijoz(self.owner).get("/api/crm/xodim-davomati/?sana=2026-12-07&holat=late")
        self.assertEqual([q["holat"] for q in r.data["qatorlar"]], ["late_and_early"])

    def test_oylik_jadval(self):
        """Matn-TZ 816: oylik jadval QR yozuvlaridan; grafik bo'yicha kelmagan kun — «kelmagan»."""
        XodimIshJadvali.objects.create(xodim=self.xodim, hafta_kuni=1, boshlanish=time(9), tugash=time(18))
        XodimIshJadvali.objects.create(xodim=self.xodim, hafta_kuni=2, boshlanish=time(9), tugash=time(18))
        self.skan(hozir=vaqt(9, 2, 14))  # dushanba 07.12, kechikdi, ketish yo'q
        with patch("django.utils.timezone.now", return_value=vaqt(12, kun=9)):
            r = self.mijoz(self.owner).get("/api/crm/xodim-davomati/oylik/?oy=2026-12")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(len(r.data["kunlar"]), 31)
        q = next(x for x in r.data["xodimlar"] if x["id"] == self.xodim.id)
        self.assertEqual(q["kunlar"][6]["holat"], "missing_checkout")  # 07.12
        self.assertEqual(q["kunlar"][6]["kechikish"], "00:02:14")
        self.assertEqual(q["kunlar"][7]["holat"], "kelmagan")  # 08.12 seshanba, grafik bor
        self.assertEqual(q["kunlar"][0]["holat"], "kelmagan")  # 01.12 seshanba
        self.assertIsNone(q["kunlar"][2])  # 03.12 payshanba — grafik yo'q
        self.assertIsNone(q["kunlar"][14])  # 15.12 dushanba — kelajak
        self.assertEqual((q["jami"]["keldi"], q["jami"]["kechikdi"], q["jami"]["kech"]), (1, 1, "00:02:14"))
        self.assertEqual(q["jami"]["kelmadi"], 2)  # 01.12 va 08.12
        self.assertEqual(self.mijoz(self.owner).get("/api/crm/xodim-davomati/oylik/?oy=xato").status_code, 400)
        # O'qituvchi CRM paneliga kira olmaydi.
        self.assertEqual(self.m.get("/api/crm/xodim-davomati/oylik/").status_code, 403)

    def test_oylik_boshqa_filialda_kelgan_kelmagan_emas(self):
        """Grafik shu filialda, belgi boshqa filialda qo'yilgan — filial filtrida «kelmagan» emas."""
        XodimIshJadvali.objects.create(xodim=self.xodim, filial=self.filial, hafta_kuni=2,
                                       boshlanish=time(9), tugash=time(18))
        boshqa = Filial.objects.create(markaz_id=self.filial.markaz_id, nomi="Ikkinchi filial")
        XodimKelishi.objects.create(xodim=self.xodim, filial=boshqa, sana=vaqt(9, kun=8).date(),
                                    kelgan=vaqt(9, kun=8), ketgan=vaqt(18, kun=8))
        with patch("django.utils.timezone.now", return_value=vaqt(12, kun=9)):
            r = self.mijoz(self.owner).get(f"/api/crm/xodim-davomati/oylik/?oy=2026-12&filial={self.filial.id}")
        self.assertEqual(r.status_code, 200, r.content)
        q = next(x for x in r.data["xodimlar"] if x["id"] == self.xodim.id)
        self.assertIsNone(q["kunlar"][7])  # 08.12 — boshqa filialda kelgan
        self.assertEqual(q["kunlar"][0]["holat"], "kelmagan")  # 01.12 — hech qayerda belgi yo'q
        self.assertEqual(q["jami"]["kelmadi"], 1)

    def test_urinishlar_jurnali(self):
        self.skan(lat=LAT + 0.01)
        r = self.mijoz(self.owner).get("/api/crm/xodim-davomati/urinishlar/?dan=2026-12-01&gacha=2026-12-31&faqat_rad=1")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data[0]["rad_sababi"], "out_of_radius")

    def test_eksport_csv(self):
        XodimIshJadvali.objects.create(xodim=self.xodim, hafta_kuni=1, boshlanish=time(9), tugash=time(18))
        self.skan(hozir=vaqt(9, 2, 14))
        self.skan(hozir=vaqt(18, 0, 0))
        r = self.mijoz(self.owner).get("/api/crm/xodim-davomati/eksport/?dan=2026-12-01&gacha=2026-12-31&tur=csv")
        self.assertEqual(r.status_code, 200)
        matn = r.content.decode("utf-8-sig")
        self.assertIn("00:02:14", matn)
        self.assertIn("08:57:46", matn)
        r = self.mijoz(self.owner).get("/api/crm/xodim-davomati/eksport/?dan=2026-12-01&gacha=2026-12-31")
        self.assertEqual(r.status_code, 200)

    def test_filial_sozlama_va_grafik(self):
        admin = self.mijoz(self.owner)
        r = admin.patch(f"/api/crm/filiallar/{self.filial.id}/davomat-sozlama/",
                        {"kenglik": "41.3", "uzunlik": "69.2", "ruxsat_radius_m": 50, "ruxsat_ip": "1.2.3.4"},
                        format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.data["ruxsat_radius_m"], r.data["ruxsat_ip"]), (50, ["1.2.3.4"]))
        self.assertEqual(admin.patch(f"/api/crm/filiallar/{self.filial.id}/davomat-sozlama/",
                                     {"kenglik": 200}, format="json").status_code, 400)
        r = admin.put(f"/api/crm/xodimlar/{self.xodim.id}/davomat-sozlama/", {"jadval": [
            {"hafta_kuni": 1, "boshlanish": "09:00", "tugash": "18:00", "kechirim_soniya": 60},
            {"hafta_kuni": 2, "boshlanish": "09:00", "tugash": "13:00"},
        ]}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(len(r.data["jadval"]), 2)
        r = admin.put(f"/api/crm/xodimlar/{self.xodim.id}/davomat-sozlama/",
                      {"jadval": [{"hafta_kuni": 9, "boshlanish": "09:00", "tugash": "18:00"}]}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(XodimIshJadvali.objects.filter(xodim=self.xodim).count(), 2)

    def test_grafik_tabi_xodimlar_royxati_shakli(self):
        """«Ish grafigi va qurilma» tabi `/api/crm/xodimlar/` dan `{xodimlar: [...]}` oladi
        (massiv emas) — sahifa shu kalitni o'qiydi (Matn-TZ 809: oq ekran)."""
        r = self.mijoz(self.owner).get("/api/crm/xodimlar/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIsInstance(r.data, dict)
        self.assertIsInstance(r.data["xodimlar"], list)
        qator = next(x for x in r.data["xodimlar"] if x["id"] == self.xodim.id)
        self.assertTrue({"id", "ism", "lavozim"} <= set(qator))

    def test_qr_havola(self):
        admin = self.mijoz(self.owner)
        r = admin.get(f"/api/crm/filiallar/{self.filial.id}/qr/?baza=https://lms.utmost.uz")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["havola"],
                         f"https://lms.utmost.uz/attendance/scan?branch_id={self.filial.id}&token=sinov-qr-kaliti")
        self.assertTrue(r.data["svg"].startswith("<svg"))
        self.assertEqual(admin.get(f"/api/crm/filiallar/{self.filial.id}/qr/?baza=javascript:x").status_code, 400)

    def test_pin_ornatish(self):
        """Matn-TZ 822: admin xodimga 4 xonali PIN beradi — bir marta ko'rinadi, takrorlanmaydi."""
        admin = self.mijoz(self.owner)
        url = f"/api/crm/xodimlar/{self.xodim.id}/davomat-pin/"
        r = admin.post(url, {}, format="json")  # avtomatik
        self.assertEqual(r.status_code, 200, r.content)
        yangi = r.data["yangi_pin"]
        self.assertRegex(yangi, r"^\d{4}$")
        self.assertNotIn(yangi, (ADMIN_PIN,))
        self.assertIsNotNone(r.data["pin"])
        self.assertNotIn("yangi_pin", admin.get(f"/api/crm/xodimlar/{self.xodim.id}/davomat-sozlama/").data)
        self.assertEqual(self.skan(pin=yangi).status_code, 200)
        # Qo'lda: band PIN, noto'g'ri shakl.
        self.assertEqual(admin.post(url, {"pin": ADMIN_PIN}, format="json").status_code, 400)
        self.assertEqual(admin.post(url, {"pin": "12345"}, format="json").status_code, 400)
        self.assertEqual(admin.post(url, {"pin": "abcd"}, format="json").status_code, 400)
        r = admin.post(url, {"pin": "0909"}, format="json")
        self.assertEqual(r.data["yangi_pin"], "0909")
        self.assertEqual(XodimDavomatPin.objects.get(xodim=self.xodim).pin_hash, pin_hash("0909"))
        # O'chirish — PIN ishlamaydi.
        self.assertIsNone(admin.delete(url).data["pin"])
        self.assertEqual(self.skan(pin="0909", hozir=vaqt(18)).data["sabab"], "invalid_pin")
        # O'qituvchi (CRM ruxsati yo'q) PIN o'rnata olmaydi.
        self.assertEqual(self.m.post(url, {}, format="json").status_code, 403)


class FaqatOwnerTest(SkanAsos):
    """Matn-TZ 828: bo'lim faqat owner uchun; kunlik/oylik yozuvni owner o'chiradi."""

    def test_bolim_faqat_owner(self):
        admin = self.mijoz(self.admin)
        yid = self.skan(hozir=vaqt(8, 55)).data["yozuv"]["id"]
        f, x = self.filial.id, self.xodim.id
        for usul, url in [
            ("get", "/api/crm/xodim-davomati/"),
            ("get", "/api/crm/xodim-davomati/oylik/"),
            ("get", "/api/crm/xodim-davomati/urinishlar/"),
            ("get", "/api/crm/xodim-davomati/eksport/"),
            ("post", f"/api/crm/xodim-davomati/{yid}/sabab/"),
            ("delete", f"/api/crm/xodim-davomati/{yid}/"),
            ("get", f"/api/crm/filiallar/{f}/davomat-sozlama/"),
            ("get", f"/api/crm/filiallar/{f}/qr/?baza=https://lms.utmost.uz"),
            ("post", f"/api/crm/filiallar/{f}/qr-yangilash/"),
            ("get", f"/api/crm/xodimlar/{x}/davomat-sozlama/"),
            ("post", f"/api/crm/xodimlar/{x}/davomat-pin/"),
        ]:
            self.assertEqual(getattr(admin, usul)(url).status_code, 403, f"{usul} {url}")
        self.assertTrue(XodimKelishi.objects.filter(pk=yid).exists())
        self.assertEqual(self.mijoz(self.owner).get("/api/crm/xodim-davomati/").status_code, 200)
        # Xodimning o'z tomoni (skan) owner cheklovidan tashqarida.
        self.assertEqual(self.skan(hozir=vaqt(18)).status_code, 200)

    def test_owner_yozuvni_ochiradi(self):
        from audit.models import FaoliyatYozuvi

        XodimIshJadvali.objects.create(xodim=self.xodim, hafta_kuni=1, boshlanish=time(9), tugash=time(18))
        yid = self.skan(hozir=vaqt(9, 5)).data["yozuv"]["id"]
        owner = self.mijoz(self.owner)
        with patch("django.utils.timezone.now", return_value=vaqt(12, kun=8)):
            oylik = owner.get("/api/crm/xodim-davomati/oylik/?oy=2026-12").data
        q = next(x for x in oylik["xodimlar"] if x["id"] == self.xodim.id)
        self.assertEqual(q["kunlar"][6]["id"], yid)  # oylik katakda o'chirish uchun id bor
        r = owner.delete(f"/api/crm/xodim-davomati/{yid}/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(XodimKelishi.objects.filter(pk=yid).exists())
        self.assertTrue(FaoliyatYozuvi.objects.filter(obyekt_turi="Xodim davomati", harakat="ochirish").exists())
        # Urinishlar jurnali saqlanadi; o'tgan kun endi «kelmagan».
        self.assertTrue(DavomatUrinishi.objects.filter(muvaffaqiyatli=True).exists())
        with patch("django.utils.timezone.now", return_value=vaqt(12, kun=8)):
            r = owner.get("/api/crm/xodim-davomati/?sana=2026-12-07")
        self.assertEqual([q["holat"] for q in r.data["qatorlar"]], ["kelmagan"])
        self.assertEqual(owner.delete(f"/api/crm/xodim-davomati/{yid}/").status_code, 404)


class PinHimoyaTest(SkanAsos):
    """Matn-TZ 834 (TZ-1): PIN-kodni terib topishdan himoya. Matn-TZ 846: cheklov faqat IP bo'yicha."""

    def test_kalitni_almashtirish_ip_hisobini_nolga_tushirmaydi(self):
        for i in range(10):
            j = self.skan(pin="0000", device_token=f"yangi-telefon-kaliti-{i:06d}")
            self.assertEqual(j.status_code, 400, (i, j.content))
        j = self.skan(pin="0000", device_token="yangi-telefon-kaliti-999999")
        self.assertEqual(j.status_code, 429)
        self.assertEqual(j.data["sabab"], "too_many_pins")
        # To'g'ri PIN ham shu IP'dan o'tmaydi.
        self.assertEqual(self.skan().status_code, 429)
        # Chegara to'lgani haqida bitta ogohlantirish (IP bilan).
        b = Bildirishnoma.objects.filter(foydalanuvchi=self.owner)
        self.assertEqual(b.count(), 1)
        self.assertIn("127.0.0.1", b.get().matn)
        # Boshqa IP'ga ta'sir qilmaydi.
        self.assertEqual(self.skan(ip="10.1.1.1").status_code, 200)

    def test_sutkalik_chegara(self):
        U = DavomatUrinishi
        U.objects.bulk_create([U(ip="127.0.0.1", rad_sababi="invalid_pin", notanish=True) for _ in range(30)])
        U.objects.update(vaqt=vaqt(1))  # 15 daqiqadan oldin, lekin shu sutkada
        self.assertEqual(self.skan().status_code, 429)
        U.objects.filter(rad_sababi="invalid_pin").update(vaqt=vaqt(8, kun=6))  # 25 soat oldin
        self.assertEqual(self.skan(hozir=vaqt(9, 5)).status_code, 200)

    def test_json_obyekt_bolmagan_tana(self):
        for tana in ([], "matn", [1, 2]):
            j = self.mijoz().post(SKAN, tana, format="json")
            self.assertEqual(j.status_code, 400, (tana, j.content))
        r = self.mijoz().post("/api/crm/xodim-davomati/men/1/sabab/", [], format="json")
        self.assertEqual(r.status_code, 400, r.content)


class QurilmasizTest(SkanAsos):
    """Matn-TZ 846: telefon (qurilma) eslab qolinmaydi va tekshirilmaydi — xodim QR + PIN +
    geolokatsiya bilan aniqlanadi."""

    def test_telefon_biriktirilmaydi_va_tekshirilmaydi(self):
        # Birinchi davomat — telefon biriktirilmaydi.
        self.assertEqual(self.skan(hozir=vaqt(8, 55)).status_code, 200)
        self.assertFalse(XodimQurilmasi.objects.exists())
        # Ketish boshqa telefondan (boshqa kalit) — qabul qilinadi.
        j = self.skan(device_token="boshqa-telefon-kaliti-000000", hozir=vaqt(18))
        self.assertEqual(j.status_code, 200, j.content)
        self.assertEqual(j.data["amal"], "check_out")
        # Shu telefondan boshqa xodim o'z PIN'i bilan — qabul.
        j = self.skan(pin=ADMIN_PIN, hozir=vaqt(18, 1))
        self.assertEqual(j.status_code, 200, j.content)
        self.assertEqual(j.data["amal"], "check_in")
        self.assertTrue(XodimKelishi.objects.filter(xodim=self.admin).exists())
        self.assertFalse(XodimQurilmasi.objects.exists())
        self.assertFalse(DavomatUrinishi.objects.filter(muvaffaqiyatli=False).exists())
        self.assertFalse(Bildirishnoma.objects.exists())

    def test_kalitsiz_ham_ishlaydi(self):
        """device_token umuman yo'q yoki yaroqsiz — PIN to'g'ri bo'lsa qabul."""
        for i, kalit in enumerate((_YOQ, "", "qisqa")):
            j = self.skan(device_token=kalit, hozir=vaqt(9, kun=8 + i))
            self.assertEqual(j.status_code, 200, (kalit, j.content))
        self.assertEqual(XodimKelishi.objects.filter(xodim=self.xodim).count(), 3)

    def test_eski_biriktirish_toskinlik_qilmaydi(self):
        """Bazada qolgan eski bog'lama (telefon boshqa akkauntga biriktirilgan) va yopiq biriktirish
        oynasi davomatga ta'sir qilmaydi."""
        XodimQurilmasi.objects.create(xodim=self.admin, token_hash="x" * 64)
        XodimDavomatPin.objects.filter(xodim=self.xodim).update(oyna_boshi=vaqt(8, kun=1))
        j = self.skan(hozir=vaqt(8, 56))
        self.assertEqual(j.status_code, 200, j.content)
        self.assertEqual(XodimKelishi.objects.get().xodim, self.xodim)

    def test_qurilma_endpointlari_yoq(self):
        owner = self.mijoz(self.owner)
        r = owner.get(f"/api/crm/xodimlar/{self.xodim.id}/davomat-sozlama/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertNotIn("qurilma", r.data)
        self.assertNotIn("oyna_gacha", r.data)
        self.assertIsNotNone(r.data["pin"])
        self.assertEqual(owner.post(f"/api/crm/xodimlar/{self.xodim.id}/qurilma-uzish/").status_code, 404)
        self.assertEqual(owner.get("/api/crm/xodim-davomati/qurilmalar/").status_code, 404)
