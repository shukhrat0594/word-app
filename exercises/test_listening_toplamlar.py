"""Listening trainer — Short Stories'dan keyingi to'plamlar (2026-12-16):
conversations, spelling-names, numbers. Umumiy audio endpoint va
buyruqlarning `--toplam` bayrog'i. Short Stories'ning o'z testlari —
test_listening_short_stories.py (o'zgarmagan)."""

import json
import shutil
import tempfile
from io import StringIO
from pathlib import Path

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User

from .listening_short_stories import TOPLAMLAR, audio_kaliti
from .test_listening_short_stories import PAROL, _namuna

TMP_MEDIA = tempfile.mkdtemp(prefix="lms_test_toplamlar_")


class _TmpPapka(TestCase):
    def setUp(self):
        cache.clear()
        self.tmp = Path(tempfile.mkdtemp(prefix="lms_tp_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)


class ToplamlarRoyxatiTest(TestCase):
    def test_soni_va_kalitlar(self):
        self.assertEqual(
            {k: v["soni"] for k, v in TOPLAMLAR.items()},
            {"short-stories": 289, "conversations": 100, "spelling-names": 6, "numbers": 9},
        )
        # Short Stories kaliti o'zgarmagan (R2'dagi fayllar qayta yuklanmaydi).
        self.assertEqual(audio_kaliti(7), "listening/short-stories/0007.mp3")
        self.assertEqual(audio_kaliti(3, "numbers"), "listening/numbers/0003.mp3")


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class ToplamAudioEndpointTest(_TmpPapka):
    def setUp(self):
        super().setUp()
        self.addCleanup(shutil.rmtree, TMP_MEDIA, True)
        self.talaba = User.objects.create_user(username="SINOV_tp_talaba", password=PAROL, role=User.Role.STUDENT)
        self.c = APIClient()
        default_storage.save(audio_kaliti(2, "numbers"), ContentFile(b"ID3" + b"\x01" * 100))
        default_storage.save(audio_kaliti(1), ContentFile(b"ID3" + b"\x02" * 100))

    def test_loginsiz_ruxsat_yoq(self):
        self.assertIn(self.c.get("/api/listening/numbers/2/audio/").status_code, (401, 403))

    def test_mavjud_fayl(self):
        self.c.force_authenticate(self.talaba)
        javob = self.c.get("/api/listening/numbers/2/audio/")
        self.assertEqual(javob.status_code, 200)
        self.assertEqual(javob["Content-Type"], "audio/mpeg")
        self.assertIn("private", javob["Cache-Control"])
        self.assertEqual(b"".join(javob.streaming_content), b"ID3" + b"\x01" * 100)
        javob.close()

    def test_short_stories_eski_va_umumiy_url(self):
        self.c.force_authenticate(self.talaba)
        for url in ("/api/listening/short-stories/1/audio/",):
            javob = self.c.get(url)
            self.assertEqual(javob.status_code, 200, url)
            self.assertEqual(b"".join(javob.streaming_content)[:4], b"ID3\x02")
            javob.close()

    def test_404lar(self):
        self.c.force_authenticate(self.talaba)
        for url in (
            "/api/listening/numbers/1/audio/",  # fayl yo'q
            "/api/listening/numbers/10/audio/",  # 9 tadan ortiq
            "/api/listening/numbers/0/audio/",
            "/api/listening/spelling-names/7/audio/",
            "/api/listening/conversations/101/audio/",
            "/api/listening/ielts/1/audio/",  # bunday to'plam yo'q
        ):
            self.assertEqual(self.c.get(url).status_code, 404, url)


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class ToplamAudioBuyrugiTest(_TmpPapka):
    def setUp(self):
        super().setUp()
        self.addCleanup(shutil.rmtree, TMP_MEDIA, True)
        for n in (1, 9, 10):
            (self.tmp / f"{n:04d}.mp3").write_bytes(b"ID3" + bytes([n]) * 50)

    def test_toplam_kaliti_va_oraligi(self):
        out = StringIO()
        call_command("listening_short_stories_audio", "--papka", str(self.tmp), "--toplam", "numbers", stdout=out)
        chiqish = out.getvalue()
        self.assertIn("E'tiborsiz qoldirildi: 0010.mp3", chiqish)  # numbers'da 9 ta dars
        self.assertIn("Yuklandi: 2, o'tkazildi (bor edi): 0, xato: 0.", chiqish)
        _, fayllar = default_storage.listdir("listening/numbers")
        self.assertEqual(sorted(fayllar), ["0001.mp3", "0009.mp3"])
        self.assertFalse(default_storage.exists(audio_kaliti(1)))  # short-stories'ga tushmadi


class ToplamImportBuyrugiTest(_TmpPapka):
    def setUp(self):
        super().setUp()
        self.manba = _namuna(self.tmp / "natija")
        self.chiqish = self.tmp / "chiqish"

    def _yurgiz(self, *qoshimcha):
        out = StringIO()
        call_command(
            "listening_short_stories_import", "--manba", str(self.manba), "--toplam", "spelling-names",
            "--chiqish", str(self.chiqish), *qoshimcha, stdout=out,
        )
        return out.getvalue()

    def test_toliqlik_toplam_soni_boyicha(self):
        with self.assertRaisesMessage(CommandError, "3 ta dars yetishmaydi (4, 5, 6)"):
            self._yurgiz()
        self.assertFalse(self.chiqish.exists())

    def test_bolim_va_daraja_null(self):
        index = json.loads((self.manba / "index.json").read_text(encoding="utf-8"))
        for yozuv in index:
            yozuv.update(daraja=None, bolim=None)
        (self.manba / "index.json").write_text(json.dumps(index), encoding="utf-8")
        for n in (1, 2, 3):
            yol = self.manba / "darslar" / f"{n:04d}.json"
            dars = json.loads(yol.read_text(encoding="utf-8"))
            dars["daraja"] = None
            yol.write_text(json.dumps(dars), encoding="utf-8")
        self.assertIn("Tayyor: 3 ta dars, 6 ta qism.", self._yurgiz("--qisman"))
        yozilgan = json.loads((self.chiqish / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(yozilgan[0], {"n": 1, "nom": "Story 1", "daraja": None, "bolim": None, "qismlar_soni": 2})

    def test_n_toplam_chegarasidan_tashqari(self):
        index = json.loads((self.manba / "index.json").read_text(encoding="utf-8"))
        index[2]["n"] = 7
        (self.manba / "index.json").write_text(json.dumps(index), encoding="utf-8")
        with self.assertRaisesMessage(CommandError, "`n` 1..6 oralig'idagi butun son bo'lishi kerak (7)"):
            self._yurgiz("--qisman")
