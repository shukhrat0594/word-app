"""Listening trainer — «Short Stories» (2026-12-14): audio endpoint, audio
yuklash buyrug'i va matn import buyrug'i."""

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

from .listening_short_stories import audio_kaliti

PAROL = "Sinov!Parol2026"
TMP_MEDIA = tempfile.mkdtemp(prefix="lms_test_short_stories_")


def _namuna(papka, soni=3):
    """Dailydictation\\natija formatidagi kichik namuna."""
    papka = Path(papka)
    (papka / "darslar").mkdir(parents=True)
    index = []
    for n in range(1, soni + 1):
        qismlar = [
            {"matn": f"Story {n}, part one.", "bosh": 0.42, "oxir": 2.31},
            {"matn": f"Story {n}, part two.", "bosh": 2.4, "oxir": 4.0},
        ]
        index.append({
            "n": n, "sayt_raqami": n, "nom": f"Story {n}", "daraja": ["A1", None, "C1"][n % 3],
            "bolim": 1, "qismlar_soni": len(qismlar), "davomiylik": 4.5, "ishonch": "yaxshi",
        })
        dars = {"n": n, "nom": f"Story {n}", "daraja": index[-1]["daraja"], "davomiylik": 4.5, "qismlar": qismlar}
        (papka / "darslar" / f"{n:04d}.json").write_text(json.dumps(dars), encoding="utf-8")
    (papka / "index.json").write_text(json.dumps(index), encoding="utf-8")
    return papka


class _TmpPapka(TestCase):
    def setUp(self):
        cache.clear()
        self.tmp = Path(tempfile.mkdtemp(prefix="lms_ss_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class AudioEndpointTest(_TmpPapka):
    def setUp(self):
        super().setUp()
        self.addCleanup(shutil.rmtree, TMP_MEDIA, True)
        self.talaba = User.objects.create_user(username="SINOV_ss_talaba", password=PAROL, role=User.Role.STUDENT)
        self.c = APIClient()
        default_storage.save(audio_kaliti(1), ContentFile(b"ID3" + b"\x00" * 5000))

    def test_loginsiz_ruxsat_yoq(self):
        javob = self.c.get("/api/listening/short-stories/1/audio/")
        self.assertIn(javob.status_code, (401, 403))

    def test_mavjud_fayl_audio_mpeg(self):
        self.c.force_authenticate(self.talaba)
        javob = self.c.get("/api/listening/short-stories/1/audio/")
        self.assertEqual(javob.status_code, 200)
        self.assertEqual(javob["Content-Type"], "audio/mpeg")
        self.assertIn("private", javob["Cache-Control"])
        self.assertEqual(b"".join(javob.streaming_content)[:3], b"ID3")
        javob.close()

    def test_yoq_fayl_404(self):
        self.c.force_authenticate(self.talaba)
        self.assertEqual(self.c.get("/api/listening/short-stories/2/audio/").status_code, 404)

    def test_notogri_n_404(self):
        self.c.force_authenticate(self.talaba)
        for n in (0, 290, 10000):
            self.assertEqual(self.c.get(f"/api/listening/short-stories/{n}/audio/").status_code, 404, n)
        self.assertEqual(self.c.get("/api/listening/short-stories/abc/audio/").status_code, 404)


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class AudioYuklashBuyrugiTest(_TmpPapka):
    def setUp(self):
        super().setUp()
        self.addCleanup(shutil.rmtree, TMP_MEDIA, True)
        for n in (1, 2):
            (self.tmp / f"{n:04d}.mp3").write_bytes(b"ID3" + bytes([n]) * 100)
        (self.tmp / "0290.mp3").write_bytes(b"ID3")  # oraliqdan tashqari — e'tiborsiz
        (self.tmp / "izoh.txt").write_text("x")

    def _yurgiz(self, *qoshimcha):
        out = StringIO()
        call_command("listening_short_stories_audio", "--papka", str(self.tmp), *qoshimcha, stdout=out)
        return out.getvalue()

    def test_yuklaydi_va_qayta_yurgizilganda_otkazadi(self):
        chiqish = self._yurgiz()
        self.assertIn("Yuklandi: 2, o'tkazildi (bor edi): 0, xato: 0.", chiqish)
        with default_storage.open(audio_kaliti(2), "rb") as f:
            self.assertEqual(f.read(), b"ID3" + b"\x02" * 100)
        self.assertFalse(default_storage.exists("listening/short-stories/0290.mp3"))

        chiqish = self._yurgiz()
        self.assertIn("Yuklandi: 0, o'tkazildi (bor edi): 2, xato: 0.", chiqish)

    def test_qayta_bayrogi_almashtiradi_nomini_ozgartirmaydi(self):
        self._yurgiz()
        (self.tmp / "0001.mp3").write_bytes(b"ID3yangi")
        chiqish = self._yurgiz("--qayta")
        self.assertIn("Yuklandi: 2, o'tkazildi (bor edi): 0, xato: 0.", chiqish)
        with default_storage.open(audio_kaliti(1), "rb") as f:
            self.assertEqual(f.read(), b"ID3yangi")
        # Eski fayl yonida "0001_abc123.mp3" kabi nusxa qolmasin.
        _, fayllar = default_storage.listdir("listening/short-stories")
        self.assertEqual(sorted(fayllar), ["0001.mp3", "0002.mp3"])

    def test_bosh_fayl_xato_hisoblanadi(self):
        (self.tmp / "0003.mp3").write_bytes(b"")
        with self.assertRaisesMessage(CommandError, "Yuklandi: 2, o'tkazildi (bor edi): 0, xato: 1."):
            self._yurgiz()


class ImportBuyrugiTest(_TmpPapka):
    def setUp(self):
        super().setUp()
        self.manba = _namuna(self.tmp / "natija")
        self.chiqish = self.tmp / "chiqish"

    def _yurgiz(self, *qoshimcha):
        out = StringIO()
        call_command(
            "listening_short_stories_import", "--manba", str(self.manba),
            "--chiqish", str(self.chiqish), *qoshimcha, stdout=out,
        )
        return out.getvalue()

    def _dars_ozgartir(self, n, ozgartir):
        yol = self.manba / "darslar" / f"{n:04d}.json"
        dars = json.loads(yol.read_text(encoding="utf-8"))
        ozgartir(dars)
        yol.write_text(json.dumps(dars), encoding="utf-8")

    def _fayllar(self):
        return {p.relative_to(self.chiqish).as_posix(): p.read_bytes() for p in self.chiqish.rglob("*.json")}

    def test_togri_malumot_yoziladi_va_idempotent(self):
        chiqish = self._yurgiz("--qisman")
        self.assertIn("Tayyor: 3 ta dars, 6 ta qism.", chiqish)
        index = json.loads((self.chiqish / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(
            index[0], {"n": 1, "nom": "Story 1", "daraja": None, "bolim": 1, "qismlar_soni": 2},
        )
        dars = json.loads((self.chiqish / "darslar" / "0002.json").read_text(encoding="utf-8"))
        self.assertEqual(dars["qismlar"][0], {"matn": "Story 2, part one.", "bosh": 0.42, "oxir": 2.31})

        oldin = self._fayllar()
        (self.chiqish / "darslar" / "0099.json").write_text("{}")  # eski, manbada yo'q
        chiqish = self._yurgiz("--qisman")
        self.assertIn("Yozilgan fayl: 0", chiqish)
        self.assertEqual(self._fayllar(), oldin)

    def test_qisman_bolmasa_289_talab_qilinadi(self):
        with self.assertRaisesMessage(CommandError, "286 ta dars yetishmaydi (4, 5, 6"):
            self._yurgiz()
        self.assertFalse(self.chiqish.exists())

    def _xato_kutiladi(self, xabar):
        with self.assertRaisesMessage(CommandError, xabar):
            self._yurgiz("--qisman")
        self.assertFalse((self.chiqish / "index.json").exists(), "xato bo'lsa hech narsa yozilmasligi kerak")

    def test_bosh_oxirdan_katta(self):
        self._dars_ozgartir(2, lambda d: d["qismlar"][1].update(bosh=4.0, oxir=3.0))
        self._xato_kutiladi("darslar/0002.json, 2-qism: `bosh` < `oxir` bo'lishi kerak")

    def test_tartib_buzilgan(self):
        self._dars_ozgartir(1, lambda d: d["qismlar"].reverse())
        self._xato_kutiladi("darslar/0001.json, 2-qism: tartib buzilgan")

    def test_bosh_matn(self):
        self._dars_ozgartir(3, lambda d: d["qismlar"][0].update(matn="   "))
        self._xato_kutiladi("darslar/0003.json, 1-qism: matn bo'sh")

    def test_dars_fayli_yoq(self):
        (self.manba / "darslar" / "0002.json").unlink()
        self._xato_kutiladi("0002.json: fayl topilmadi")

    def test_buzuq_json(self):
        (self.manba / "darslar" / "0001.json").write_text("{buzuq", encoding="utf-8")
        self._xato_kutiladi("0001.json: JSON o'qilmadi")

    def test_notogri_daraja(self):
        index = json.loads((self.manba / "index.json").read_text(encoding="utf-8"))
        index[0]["daraja"] = "D1"
        (self.manba / "index.json").write_text(json.dumps(index), encoding="utf-8")
        self._xato_kutiladi("index.json (n=1): `daraja`")

    def test_qismlar_soni_mos_emas(self):
        self._dars_ozgartir(1, lambda d: d["qismlar"].pop())
        self._xato_kutiladi("darslar/0001.json: qismlar soni 1, index.json'da 2")

    def test_ustma_ust_qism_faqat_ogohlantirish(self):
        self._dars_ozgartir(1, lambda d: d["qismlar"][1].update(bosh=2.0))
        chiqish = self._yurgiz("--qisman")
        self.assertIn("Ogohlantirish: darslar/0001.json, 2-qism: oldingi qism bilan ustma-ust", chiqish)
        self.assertTrue((self.chiqish / "index.json").exists())
