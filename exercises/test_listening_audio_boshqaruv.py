"""Listening audiolari — «Saqlash» / «Yuklash» endpointlari (2026-12-16).
Faqat owner; ZIP qismlari, manifest, nom/raqam/mazmun himoyasi."""

import hashlib
import io
import json
import shutil
import tempfile
import zipfile
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import Markaz, User
from accounts.tests import PAROL, _kirish, _owner_yarat

from . import listening_audio_boshqaruv as lab
from .listening_short_stories import audio_kaliti

TMP_MEDIA = tempfile.mkdtemp(prefix="lms_test_audio_boshqaruv_")

MP3_ID3 = b"ID3\x04\x00" + b"\x11" * 200
MP3_FREYM = b"\xff\xfb\x90\x64" + b"\x22" * 200


def _mp3(n):
    return b"ID3\x04\x00" + bytes([n % 256]) * (100 + n)


def _zip(fayllar, toplam="numbers", manifest=True, nom=None):
    bufer = io.BytesIO()
    with zipfile.ZipFile(bufer, "w", zipfile.ZIP_STORED) as z:
        if manifest is True:
            z.writestr("manifest.json", json.dumps({"toplam": toplam}))
        elif manifest is not None:
            z.writestr("manifest.json", manifest)
        for ichki_nom, mazmun in fayllar.items():
            z.writestr(ichki_nom, mazmun)
    return SimpleUploadedFile(nom or f"{toplam}.zip", bufer.getvalue(), content_type="application/zip")


def _mp3_fayl(nom, mazmun):
    return SimpleUploadedFile(nom, mazmun, content_type="audio/mpeg")


def _oqi(kalit):
    with default_storage.open(kalit, "rb") as f:
        return f.read()


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class _Asos(TestCase):
    def setUp(self):
        cache.clear()
        shutil.rmtree(TMP_MEDIA, True)
        self.addCleanup(shutil.rmtree, TMP_MEDIA, True)
        Markaz.objects.create(name="Sinov markazi")
        self.owner = _owner_yarat("SINOV_lab_owner")
        self.c = APIClient()
        self.c.force_authenticate(self.owner)

    def _yukla(self, toplam, *fayllar, almashtirish=False):
        data = {"fayllar": list(fayllar)}
        if almashtirish:
            data["almashtirish"] = "1"
        return self.c.post(f"/api/listening-audio/{toplam}/yuklash/", data, format="multipart")


class RuxsatTest(_Asos):
    URLLAR = (
        ("get", "/api/listening-audio/holat/"),
        ("get", "/api/listening-audio/numbers/saqlash/1/"),
        ("post", "/api/listening-audio/numbers/yuklash/"),
        ("post", "/api/listening-audio/yuklash/"),
    )

    def setUp(self):
        super().setUp()
        default_storage.save(audio_kaliti(1, "numbers"), ContentFile(_mp3(1)))

    def _hammasi(self, client):
        javoblar = []
        for usul, url in self.URLLAR:
            if usul == "get":
                javoblar.append(getattr(client, usul)(url).status_code)
            else:
                javoblar.append(client.post(url, {"fayllar": [_mp3_fayl("0002.mp3", MP3_ID3)]}, format="multipart").status_code)
        return javoblar

    def test_loginsiz_rad(self):
        for kod in self._hammasi(APIClient()):
            self.assertIn(kod, (401, 403))

    def test_owner_emas_rollar_rad(self):
        for rol in (User.Role.STUDENT, User.Role.TEACHER, User.Role.ADMIN, User.Role.PARENT):
            u = User.objects.create_user(username=f"SINOV_lab_{rol}", password=PAROL, role=rol)
            c = APIClient()
            c.force_authenticate(u)
            self.assertEqual(self._hammasi(c), [403, 403, 403, 403], rol)
        self.assertFalse(default_storage.exists(audio_kaliti(2, "numbers")))

    def test_korish_rejimidagi_owner_rad_oddiy_owner_ruxsat(self):
        c = APIClient()
        _kirish(c, "SINOV_lab_owner", PAROL)
        self.assertEqual(c.get("/api/listening-audio/holat/").status_code, 200)

        self.owner.korish_rejimi = User.KorishRejimi.STUDENT
        self.owner.save(update_fields=["korish_rejimi"])
        self.assertEqual(self._hammasi(c), [403, 403, 403, 403])


class HolatVaSaqlashTest(_Asos):
    def setUp(self):
        super().setUp()
        for n in (1, 3):
            default_storage.save(audio_kaliti(n, "numbers"), ContentFile(_mp3(n)))
        # Begona fayllar hisobga kirmaydi.
        default_storage.save("listening/numbers/0010.mp3", ContentFile(MP3_ID3))  # chegaradan tashqari
        default_storage.save("listening/numbers/izoh.txt", ContentFile(b"x"))

    def test_holat(self):
        javob = self.c.get("/api/listening-audio/holat/")
        self.assertEqual(javob.status_code, 200)
        holat = {h["toplam"]: h for h in javob.data}
        self.assertEqual(set(holat), {"short-stories", "conversations", "spelling-names", "numbers"})
        num = holat["numbers"]
        self.assertEqual((num["jami"], num["bor"]), (9, 2))
        self.assertEqual(num["yetishmaydi"], [2, 4, 5, 6, 7, 8, 9])
        self.assertEqual(num["hajm"], len(_mp3(1)) + len(_mp3(3)))
        self.assertEqual(num["qismlar"], [{"nom": "numbers.zip", "soni": 2, "hajm": num["hajm"]}])
        conv = holat["conversations"]
        self.assertEqual((conv["bor"], len(conv["yetishmaydi"]), conv["qismlar"]), (0, 100, []))

    def test_saqlash_zip_tarkibi(self):
        javob = self.c.get("/api/listening-audio/numbers/saqlash/1/")
        self.assertEqual(javob.status_code, 200)
        self.assertIn('filename="numbers.zip"', javob["Content-Disposition"])
        z = zipfile.ZipFile(io.BytesIO(b"".join(javob.streaming_content)))
        self.assertEqual(z.namelist(), ["manifest.json", "0001.mp3", "0003.mp3"])
        self.assertTrue(all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist()))
        self.assertEqual(json.loads(z.read("manifest.json"))["toplam"], "numbers")
        self.assertEqual(z.read("0003.mp3"), _mp3(3))

    def test_saqlash_404(self):
        self.assertEqual(self.c.get("/api/listening-audio/numbers/saqlash/2/").status_code, 404)
        self.assertEqual(self.c.get("/api/listening-audio/numbers/saqlash/0/").status_code, 404)
        self.assertEqual(self.c.get("/api/listening-audio/conversations/saqlash/1/").status_code, 404)
        self.assertEqual(self.c.get("/api/listening-audio/yoq-toplam/saqlash/1/").status_code, 404)

    def test_qismlarga_bolish_barqaror(self):
        MB = lab.MB
        fayllar = {1: 30 * MB, 2: 15 * MB, 3: 10 * MB, 4: 50 * MB, 5: 1 * MB}
        self.assertEqual(lab.qismlarga_bol(fayllar), [[1], [2, 3], [4], [5]])
        self.assertEqual(lab.qismlarga_bol(dict(reversed(list(fayllar.items())))), [[1], [2, 3], [4], [5]])
        self.assertEqual(lab.qismlarga_bol({}), [])

    def test_katta_toplam_qismlarga_bolinadi(self):
        for n in range(1, 6):
            default_storage.save(audio_kaliti(n), ContentFile(_mp3(n)))
        with mock.patch.object(lab, "QISM_CHEGARASI", 2 * len(_mp3(5))):
            holat = {h["toplam"]: h for h in self.c.get("/api/listening-audio/holat/").data}
            qismlar = holat["short-stories"]["qismlar"]
            self.assertEqual([q["nom"] for q in qismlar], ["short-stories-1.zip", "short-stories-2.zip", "short-stories-3.zip"])
            self.assertEqual([q["soni"] for q in qismlar], [2, 2, 1])
            javob = self.c.get("/api/listening-audio/short-stories/saqlash/2/")
            self.assertIn('filename="short-stories-2.zip"', javob["Content-Disposition"])
            z = zipfile.ZipFile(io.BytesIO(b"".join(javob.streaming_content)))
            self.assertEqual(z.namelist(), ["manifest.json", "0003.mp3", "0004.mp3"])

    def test_r2_rejimi_bitta_royxat_sorovi(self):
        """R2 (S3Storage) shoxobchasi: har fayl uchun `exists` emas, bitta
        `objects.filter(Prefix=...)` ro'yxati (hajm bilan)."""
        obyektlar = [
            SimpleNamespace(key="listening/numbers/0002.mp3", size=111),
            SimpleNamespace(key="listening/numbers/0009.mp3", size=222),
            SimpleNamespace(key="listening/numbers/0010.mp3", size=333),
            SimpleNamespace(key="listening/numbers/ichki/0001.mp3", size=444),
        ]
        filtr = mock.Mock(return_value=obyektlar)
        soxta = SimpleNamespace(
            bucket_name="soxta",
            _normalize_name=lambda nom: nom,
            bucket=SimpleNamespace(objects=SimpleNamespace(filter=filtr)),
        )
        with mock.patch.object(lab, "default_storage", soxta):
            self.assertEqual(lab.toplam_fayllari("numbers"), {2: 111, 9: 222})
        filtr.assert_called_once_with(Prefix="listening/numbers/")


class YuklashTest(_Asos):
    def test_zip_yuklanadi(self):
        javob = self._yukla("numbers", _zip({"0001.mp3": _mp3(1), "0002.mp3": MP3_FREYM}))
        self.assertEqual(javob.status_code, 200, javob.data)
        self.assertEqual(javob.data, {"yuklandi": ["0001.mp3", "0002.mp3"], "otkazildi": [], "xato": []})
        self.assertEqual(_oqi(audio_kaliti(2, "numbers")), MP3_FREYM)

    def test_mp3_va_aralash(self):
        javob = self._yukla(
            "spelling-names",
            _mp3_fayl("0001.mp3", _mp3(1)),
            _mp3_fayl("0002.mp3", _mp3(2)),
            _zip({"0003.mp3": _mp3(3)}, toplam="spelling-names"),
        )
        self.assertEqual(sorted(javob.data["yuklandi"]), ["0001.mp3", "0002.mp3", "0003.mp3"])
        self.assertEqual(javob.data["xato"], [])
        self.assertEqual(_oqi(audio_kaliti(3, "spelling-names")), _mp3(3))

    def test_bori_otkaziladi_almashtirish_bilan_almashadi(self):
        self._yukla("numbers", _mp3_fayl("0001.mp3", _mp3(1)))
        javob = self._yukla("numbers", _mp3_fayl("0001.mp3", MP3_ID3))
        self.assertEqual(javob.data["otkazildi"], ["0001.mp3"])
        self.assertEqual(_oqi(audio_kaliti(1, "numbers")), _mp3(1))

        javob = self._yukla("numbers", _zip({"0001.mp3": MP3_ID3}), almashtirish=True)
        self.assertEqual(javob.data["yuklandi"], ["0001.mp3"])
        self.assertEqual(_oqi(audio_kaliti(1, "numbers")), MP3_ID3)
        _, fayllar = default_storage.listdir("listening/numbers")
        self.assertEqual(fayllar, ["0001.mp3"])  # "0001_abc123.mp3" nusxa qolmasin

    def test_almashtirishda_yaroqsiz_yangi_fayl_eskisini_ochirmaydi(self):
        self._yukla("numbers", _mp3_fayl("0001.mp3", _mp3(1)))
        for yomon in (b"", b"<html>bu mp3 emas</html>"):
            javob = self._yukla("numbers", _mp3_fayl("0001.mp3", yomon), almashtirish=True)
            self.assertEqual(len(javob.data["xato"]), 1)
            self.assertEqual(_oqi(audio_kaliti(1, "numbers")), _mp3(1))

    def test_yomon_nom_va_raqam(self):
        javob = self._yukla(
            "numbers",
            _mp3_fayl("abc.mp3", MP3_ID3),
            _mp3_fayl("0010.mp3", MP3_ID3),
            _mp3_fayl("0000.mp3", MP3_ID3),
            SimpleUploadedFile("0001.wav", MP3_ID3),
            _mp3_fayl("0003.mp3", MP3_ID3),
        )
        self.assertEqual(javob.status_code, 200)
        self.assertEqual(javob.data["yuklandi"], ["0003.mp3"])
        sabablar = {x["fayl"]: x["sabab"] for x in javob.data["xato"]}
        self.assertIn("NNNN.mp3", sabablar["abc.mp3"])
        self.assertIn("1..9", sabablar["0010.mp3"])
        self.assertIn("1..9", sabablar["0000.mp3"])
        self.assertIn(".zip yoki .mp3", sabablar["0001.wav"])

    def test_bosh_va_mp3_emas(self):
        javob = self._yukla("numbers", _mp3_fayl("0001.mp3", b""), _mp3_fayl("0002.mp3", b"RIFF....WAVEfmt "),
                            _zip({"0003.mp3": b"", "0004.mp3": b"%PDF-1.4"}))
        sabablar = {x["fayl"]: x["sabab"] for x in javob.data["xato"]}
        self.assertEqual(sabablar["0001.mp3"], "fayl bo'sh")
        self.assertEqual(sabablar["0002.mp3"], "MP3 emas")
        self.assertEqual(sabablar["numbers.zip: 0003.mp3"], "fayl bo'sh")
        self.assertEqual(sabablar["numbers.zip: 0004.mp3"], "MP3 emas")
        self.assertEqual(javob.data["yuklandi"], [])
        self.assertFalse(default_storage.exists("listening/numbers"))

    def test_buzuq_zip_500_emas(self):
        buzuq = SimpleUploadedFile("numbers.zip", b"PK\x03\x04" + b"\x00" * 50)
        javob = self._yukla("numbers", buzuq, _mp3_fayl("0001.mp3", MP3_ID3))
        self.assertEqual(javob.status_code, 200)
        self.assertEqual(javob.data["xato"], [{"fayl": "numbers.zip", "sabab": "fayl to'g'ri ZIP emas yoki buzilgan"}])
        self.assertEqual(javob.data["yuklandi"], ["0001.mp3"])  # bitta xato qolganini to'xtatmaydi

    def test_crc_buzilgan_yozuv(self):
        fayl = _zip({"0001.mp3": _mp3(1), "0002.mp3": _mp3(2)})
        xom = bytearray(fayl.read())
        joy = xom.find(_mp3(2))
        xom[joy + 50] ^= 0xFF
        javob = self._yukla("numbers", SimpleUploadedFile("numbers.zip", bytes(xom)))
        self.assertEqual(javob.data["yuklandi"], ["0001.mp3"])
        self.assertEqual(len(javob.data["xato"]), 1)
        self.assertIn("buzilgan", javob.data["xato"][0]["sabab"])
        self.assertFalse(default_storage.exists(audio_kaliti(2, "numbers")))

    def test_yol_va_papka_ishonilmaydi(self):
        javob = self._yukla("numbers", _zip({
            "../0001.mp3": MP3_ID3,
            "papka/0002.mp3": MP3_ID3,
            "..\\0003.mp3": MP3_ID3,
            "papka/": b"",
            "0004.mp3": MP3_ID3,
        }))
        self.assertEqual(javob.data["yuklandi"], ["0004.mp3"])
        self.assertEqual(len(javob.data["xato"]), 4)
        for x in javob.data["xato"]:
            self.assertIn("yo'l ruxsat etilmagan", x["sabab"])
        _, fayllar = default_storage.listdir("listening/numbers")
        self.assertEqual(fayllar, ["0004.mp3"])
        self.assertEqual(default_storage.listdir("listening")[0], ["numbers"])
        self.assertFalse((Path(TMP_MEDIA) / "0001.mp3").exists())

    def test_manifest_yoq_yoki_boshqa_toplam(self):
        javob = self._yukla("conversations", _zip({"0001.mp3": MP3_ID3}, toplam="conversations", manifest=None))
        self.assertIn("«Saqlash»", javob.data["xato"][0]["sabab"])

        javob = self._yukla("conversations", _zip({"0001.mp3": MP3_ID3}, toplam="numbers"))
        self.assertIn("boshqa to'plamniki ('numbers')", javob.data["xato"][0]["sabab"])

        javob = self._yukla("conversations", _zip({"0001.mp3": MP3_ID3}, toplam="conversations", manifest="{buzuq"))
        self.assertEqual(javob.data["xato"][0]["sabab"], "manifest o'qilmadi")
        self.assertFalse(default_storage.exists(audio_kaliti(1, "conversations")))

    def test_zip_bomba_chegaralari(self):
        # Yozuvlar soni (numbers: 9 ta dars + manifest).
        javob = self._yukla("numbers", _zip({f"x{i}.mp3": MP3_ID3 for i in range(11)}))
        self.assertIn("juda ko'p", javob.data["xato"][0]["sabab"])
        # Ochilgan jami hajm.
        with mock.patch.object(lab, "ZIP_OCHILGAN_CHEGARASI", 300):
            javob = self._yukla("numbers", _zip({"0001.mp3": MP3_ID3, "0002.mp3": MP3_ID3}))
        self.assertIn("MB dan katta", javob.data["xato"][0]["sabab"])
        # Bitta fayl.
        with mock.patch.object(lab, "BITTA_FAYL_CHEGARASI", 150):
            javob = self._yukla("numbers", _zip({"0001.mp3": MP3_ID3}), _mp3_fayl("0002.mp3", MP3_ID3))
        self.assertEqual(len(javob.data["xato"]), 2)
        self.assertFalse(default_storage.exists("listening/numbers"))

    def test_fayl_yoq_400_notogri_toplam_404(self):
        self.assertEqual(self.c.post("/api/listening-audio/numbers/yuklash/", {}, format="multipart").status_code, 400)
        self.assertEqual(self._yukla("yoq-toplam", _mp3_fayl("0001.mp3", MP3_ID3)).status_code, 404)


class AylanmaTest(_Asos):
    """Saqlash -> bo'sh ombor -> Yuklash: fayllar SHA-256 bo'yicha bir xil."""

    def test_aylanma(self):
        asl = {n: _mp3(n) * 3 for n in range(1, 8)}
        for n, mazmun in asl.items():
            default_storage.save(audio_kaliti(n), ContentFile(mazmun))
        with mock.patch.object(lab, "QISM_CHEGARASI", 700):
            qismlar = {h["toplam"]: h for h in self.c.get("/api/listening-audio/holat/").data}["short-stories"]["qismlar"]
            self.assertGreater(len(qismlar), 1)
            ziplar = []
            for i, q in enumerate(qismlar, start=1):
                javob = self.c.get(f"/api/listening-audio/short-stories/saqlash/{i}/")
                ziplar.append(SimpleUploadedFile(q["nom"], b"".join(javob.streaming_content)))
        shutil.rmtree(TMP_MEDIA)
        for z in ziplar:
            javob = self._yukla("short-stories", z)
            self.assertEqual(javob.data["xato"], [])
        for n, mazmun in asl.items():
            self.assertEqual(hashlib.sha256(_oqi(audio_kaliti(n))).hexdigest(), hashlib.sha256(mazmun).hexdigest())


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class BuyruqTartibiTest(TestCase):
    """`--qayta` bilan bo'sh manba fayl endi bor audioni O'CHIRMAYDI."""

    def setUp(self):
        shutil.rmtree(TMP_MEDIA, True)
        self.addCleanup(shutil.rmtree, TMP_MEDIA, True)
        self.tmp = Path(tempfile.mkdtemp(prefix="lms_lab_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_bosh_fayl_qayta_bilan_eskisini_saqlaydi(self):
        default_storage.save(audio_kaliti(1, "numbers"), ContentFile(_mp3(1)))
        (self.tmp / "0001.mp3").write_bytes(b"")
        with self.assertRaisesMessage(CommandError, "Yuklandi: 0, o'tkazildi (bor edi): 0, xato: 1."):
            call_command("listening_short_stories_audio", "--papka", str(self.tmp), "--toplam", "numbers",
                         "--qayta", stdout=StringIO())
        self.assertEqual(_oqi(audio_kaliti(1, "numbers")), _mp3(1))


class UmumiyYuklashTest(_Asos):
    """«Hammasini yuklash»: to'plam fayl nomidan emas, ZIP manifestidan olinadi."""

    URL = "/api/listening-audio/yuklash/"

    def _yukla_umumiy(self, *fayllar, almashtirish=False):
        data = {"fayllar": list(fayllar)}
        if almashtirish:
            data["almashtirish"] = "1"
        return self.c.post(self.URL, data, format="multipart")

    def test_bir_nechta_toplam_bir_sorovda(self):
        javob = self._yukla_umumiy(
            _zip({"0001.mp3": _mp3(1)}, toplam="numbers"),
            _zip({"0002.mp3": _mp3(2), "0003.mp3": _mp3(3)}, toplam="conversations"),
        )
        self.assertEqual(javob.status_code, 200, javob.data)
        self.assertEqual(javob.data["xato"], [])
        self.assertEqual(javob.data["toplamlar"]["numbers"]["yuklandi"], ["0001.mp3"])
        self.assertEqual(javob.data["toplamlar"]["conversations"]["yuklandi"], ["0002.mp3", "0003.mp3"])
        self.assertEqual(_oqi(audio_kaliti(3, "conversations")), _mp3(3))
        self.assertFalse(default_storage.exists(audio_kaliti(1, "conversations")))

    def test_nomi_ozgargan_zip_manifest_boyicha(self):
        javob = self._yukla_umumiy(
            _zip({"0004.mp3": _mp3(4)}, toplam="spelling-names", nom="numbers (1).zip"),
            _zip({"0005.mp3": _mp3(5)}, toplam="numbers", nom="butunlay-boshqa-nom.zip"),
        )
        self.assertEqual(javob.data["toplamlar"]["spelling-names"]["yuklandi"], ["0004.mp3"])
        self.assertEqual(javob.data["toplamlar"]["numbers"]["yuklandi"], ["0005.mp3"])
        self.assertTrue(default_storage.exists(audio_kaliti(4, "spelling-names")))
        self.assertFalse(default_storage.exists(audio_kaliti(4, "numbers")))

    def test_aralash_xatolar_qolganini_toxtatmaydi(self):
        javob = self._yukla_umumiy(
            SimpleUploadedFile("buzuq.zip", b"PK\x03\x04" + b"\x00" * 50),
            _zip({"0001.mp3": MP3_ID3}, manifest=None, nom="manifestsiz.zip"),
            _zip({"0001.mp3": MP3_ID3}, manifest=json.dumps({"toplam": "../yoq"}), nom="begona.zip"),
            _zip({"0001.mp3": MP3_ID3}, manifest="{buzuq", nom="manifest-buzuq.zip"),
            _mp3_fayl("0001.mp3", MP3_ID3),
            SimpleUploadedFile("izoh.txt", b"x"),
            _zip({"0002.mp3": MP3_ID3, "../0003.mp3": MP3_ID3}, toplam="numbers"),
        )
        self.assertEqual(javob.status_code, 200)
        sabablar = {x["fayl"]: x["sabab"] for x in javob.data["xato"]}
        self.assertEqual(sabablar["buzuq.zip"], "fayl to'g'ri ZIP emas yoki buzilgan")
        self.assertIn("«Saqlash»", sabablar["manifestsiz.zip"])
        self.assertIn("noma'lum", sabablar["begona.zip"])
        self.assertEqual(sabablar["manifest-buzuq.zip"], "manifest o'qilmadi")
        self.assertIn("yakka MP3", sabablar["0001.mp3"])
        self.assertEqual(sabablar["izoh.txt"], "faqat .zip")
        num = javob.data["toplamlar"]["numbers"]
        self.assertEqual(num["yuklandi"], ["0002.mp3"])
        self.assertEqual(len(num["xato"]), 1)
        self.assertEqual(list(javob.data["toplamlar"]), ["numbers"])
        _, fayllar = default_storage.listdir("listening/numbers")
        self.assertEqual(fayllar, ["0002.mp3"])

    def test_bori_otkaziladi_almashtirish_bilan_almashadi(self):
        self._yukla_umumiy(_zip({"0001.mp3": _mp3(1)}))
        javob = self._yukla_umumiy(_zip({"0001.mp3": MP3_ID3}))
        self.assertEqual(javob.data["toplamlar"]["numbers"]["otkazildi"], ["0001.mp3"])
        self.assertEqual(_oqi(audio_kaliti(1, "numbers")), _mp3(1))
        javob = self._yukla_umumiy(_zip({"0001.mp3": MP3_ID3}), almashtirish=True)
        self.assertEqual(javob.data["toplamlar"]["numbers"]["yuklandi"], ["0001.mp3"])
        self.assertEqual(_oqi(audio_kaliti(1, "numbers")), MP3_ID3)

    def test_fayl_yoq_400(self):
        self.assertEqual(self.c.post(self.URL, {}, format="multipart").status_code, 400)
