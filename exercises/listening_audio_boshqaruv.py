"""Listening trainer audiolari — «Saqlash» va «Yuklash» (2026-12-16, faqat owner).

Maqsad: audiolarni R2 kalitlari bilan ishlamasdan bir saytdan ikkinchisiga
(lokal -> asosiy sayt) ko'chirish. Lokal saytda «Saqlash» to'plam audiolarini
ZIP qilib beradi, asosiy saytda «Yuklash» shu ZIP'ni qabul qilib, fayllarni
`default_storage`ga (prod'da R2) `audio_kaliti(n, toplam)` kaliti bilan qo'yadi.

  GET  /api/listening-audio/holat/                     to'rt to'plam: jami / bor / yetishmaydi / ZIP qismlari
  GET  /api/listening-audio/<toplam>/saqlash/<qism>/   bitta ZIP qismi
  POST /api/listening-audio/<toplam>/yuklash/          multipart `fayllar` (.zip / .mp3), `almashtirish=1`
  POST /api/listening-audio/yuklash/                   «Hammasini yuklash»: ZIP'lar, to'plam manifestdan

ZIP QISMLARGA BO'LINADI (`QISM_CHEGARASI`, 40 MB): Short Stories ~326 MB.
Bitta katta ZIP'ni yuklash sekin internetda Railway proksisining 15 daqiqalik
chegarasidan oshishi mumkin (`accounts/zaxira_media.py` izohi), shu so'rov
ichida server har faylni R2'ga ham yozadi. Bo'linish dars raqami bo'yicha
ketma-ket — fayllar o'zgarmasa, qismlar har safar bir xil chiqadi.

Har ZIP ichida `manifest.json` (to'plam nomi): fayl nomlari hamma to'plamda
bir xil (`0001.mp3`), adashib boshqa to'plamga yuklansa audiolar aralashib
ketardi. Manifestsiz yoki boshqa to'plamning ZIP'i rad etiladi.

Himoya: ZIP ichidagi nomga ishonilmaydi — faqat `NNNN.mp3` (papkasiz) va
to'plam chegarasidagi raqam; kalit faqat `audio_kaliti`dan yasaladi. Bitta
fayl, ochilgan jami hajm va yozuvlar soni chegaralangan (ZIP-bomba). Bo'sh va
MP3 bo'lmagan mazmun rad etiladi. Bitta fayl xatosi qolganini to'xtatmaydi.
"""

import json
import re
import shutil
import tempfile
import zipfile

from django.core.files.storage import default_storage
from django.http import FileResponse, Http404
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import owner_mi

from .listening_short_stories import TOPLAMLAR, audio_faylni_saqla, audio_kaliti, mp3_mi

MB = 1024 * 1024
QISM_CHEGARASI = 40 * MB          # bitta ZIP qismi (undan katta bitta fayl alohida qism bo'ladi)
BITTA_FAYL_CHEGARASI = 50 * MB    # bitta MP3 (eng kattasi hozir ~5 MB)
ZIP_OCHILGAN_CHEGARASI = 500 * MB  # bitta ZIP ichidagi fayllar jami (ochilgan holda)
MANIFEST_CHEGARASI = 4096
MANIFEST = "manifest.json"
FAYL_NOMI = re.compile(r"^(\d{4})\.mp3$")
MANIFESTSIZ = "ZIP ichida manifest yo'q — shu saytdagi «Saqlash» tugmasi bilan olingan ZIP kerak"


def _ruxsat_yoq(request):
    if not owner_mi(request.user):
        return Response({"detail": "Faqat owner uchun"}, status=403)
    return None


def _toplam(toplam):
    sozlama = TOPLAMLAR.get(toplam)
    if sozlama is None:
        raise Http404
    return sozlama


def toplam_fayllari(toplam):
    """Saqlash joyidagi to'plam audiolari: `{n: hajm}`.

    R2'da har fayl uchun alohida `exists`/`size` so'rovi sekin (400+ so'rov),
    shuning uchun bitta ro'yxat so'rovi (sahifalab) ishlatiladi — u hajmni
    ham beradi. Lokal diskda `listdir` + `size` (tez, so'rov yo'q)."""
    soni = TOPLAMLAR[toplam]["soni"]
    papka = f"listening/{toplam}"
    xom = {}
    if getattr(default_storage, "bucket_name", None):
        prefiks = default_storage._normalize_name(papka) + "/"
        for obj in default_storage.bucket.objects.filter(Prefix=prefiks):
            nom = obj.key[len(prefiks):]
            if "/" not in nom:
                xom[nom] = obj.size
    else:
        try:
            _, nomlar = default_storage.listdir(papka)
        except FileNotFoundError:
            nomlar = []
        for nom in nomlar:
            xom[nom] = default_storage.size(f"{papka}/{nom}")
    natija = {}
    for nom, hajm in xom.items():
        mos = FAYL_NOMI.match(nom)
        if mos and 1 <= int(mos.group(1)) <= soni:
            natija[int(mos.group(1))] = hajm
    return natija


def qismlarga_bol(fayllar):
    """`{n: hajm}` -> `[[n, ...], ...]`: dars raqami tartibida, har qism
    `QISM_CHEGARASI`dan oshmaydi (undan katta bitta fayl — alohida qism)."""
    qismlar, joriy, joriy_hajm = [], [], 0
    for n in sorted(fayllar):
        hajm = fayllar[n]
        if joriy and joriy_hajm + hajm > QISM_CHEGARASI:
            qismlar.append(joriy)
            joriy, joriy_hajm = [], 0
        joriy.append(n)
        joriy_hajm += hajm
    if joriy:
        qismlar.append(joriy)
    return qismlar


def zip_nomi(toplam, i, jami):
    return f"{toplam}.zip" if jami == 1 else f"{toplam}-{i}.zip"


class ListeningAudioHolatView(APIView):
    """GET — to'rt to'plam bo'yicha: jami, bor, yetishmayotgan dars raqamlari,
    jami hajm va «Saqlash» beradigan ZIP qismlari."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        if rad := _ruxsat_yoq(request):
            return rad
        natija = []
        for toplam, sozlama in TOPLAMLAR.items():
            fayllar = toplam_fayllari(toplam)
            qismlar = qismlarga_bol(fayllar)
            natija.append({
                "toplam": toplam,
                "jami": sozlama["soni"],
                "bor": len(fayllar),
                "yetishmaydi": [n for n in range(1, sozlama["soni"] + 1) if n not in fayllar],
                "hajm": sum(fayllar.values()),
                "qismlar": [
                    {
                        "nom": zip_nomi(toplam, i, len(qismlar)),
                        "soni": len(q),
                        "hajm": sum(fayllar[n] for n in q),
                    }
                    for i, q in enumerate(qismlar, start=1)
                ],
            })
        return Response(natija)


class ListeningAudioSaqlashView(APIView):
    """GET — to'plamning `qism`-ZIP'i (1 dan). Ichida `NNNN.mp3` va
    `manifest.json`. ZIP `SpooledTemporaryFile`da yig'iladi — 8 MB dan
    kattasi diskka o'tadi (Railway'da RAM cheklangan, `config/settings.py`
    dagi R2 `max_memory_size` izohi); MP3 allaqachon siqilgan — `ZIP_STORED`."""

    permission_classes = [IsAuthenticated]

    def get(self, request, toplam, qism):
        if rad := _ruxsat_yoq(request):
            return rad
        _toplam(toplam)
        fayllar = toplam_fayllari(toplam)
        qismlar = qismlarga_bol(fayllar)
        if not 1 <= qism <= len(qismlar):
            return Response({"detail": "Bunday qism yo'q — holatni yangilang"}, status=404)
        nomi = zip_nomi(toplam, qism, len(qismlar))
        bufer = tempfile.SpooledTemporaryFile(max_size=8 * MB)
        with zipfile.ZipFile(bufer, "w", zipfile.ZIP_STORED) as z:
            z.writestr(MANIFEST, json.dumps({
                "toplam": toplam,
                "qism": qism,
                "qismlar": len(qismlar),
                "darslar": qismlar[qism - 1],
            }))
            for n in qismlar[qism - 1]:
                with default_storage.open(audio_kaliti(n, toplam), "rb") as manba, \
                        z.open(f"{n:04d}.mp3", "w") as maqsad:
                    shutil.copyfileobj(manba, maqsad, MB)
        bufer.seek(0)
        return FileResponse(bufer, as_attachment=True, filename=nomi, content_type="application/zip")


class _Natija:
    def __init__(self):
        self.yuklandi, self.otkazildi, self.xato = [], [], []

    def qosh(self, holat, nom):
        (self.yuklandi if holat == "yuklandi" else self.otkazildi).append(nom)

    def xatolik(self, nom, sabab):
        self.xato.append({"fayl": nom, "sabab": sabab})

    def dict(self):
        return {"yuklandi": self.yuklandi, "otkazildi": self.otkazildi, "xato": self.xato}


def _dars_raqami(nom, soni):
    mos = FAYL_NOMI.match(nom)
    if not mos:
        raise ValueError("nom NNNN.mp3 ko'rinishida bo'lishi kerak")
    n = int(mos.group(1))
    if not 1 <= n <= soni:
        raise ValueError(f"dars raqami 1..{soni} oralig'ida emas")
    return n


def _tekshirib_saqla(n, toplam, fayl, almashtir):
    fayl.seek(0)
    bosh = fayl.read(4)
    fayl.seek(0)
    if not bosh:
        raise ValueError("fayl bo'sh")
    if not mp3_mi(bosh):
        raise ValueError("MP3 emas")
    return audio_faylni_saqla(n, toplam, fayl, almashtir=almashtir)


def _mp3ni_ishla(fayl, toplam, almashtir, natija):
    nom = fayl.name
    try:
        n = _dars_raqami(nom, TOPLAMLAR[toplam]["soni"])
        if fayl.size > BITTA_FAYL_CHEGARASI:
            raise ValueError(f"fayl {BITTA_FAYL_CHEGARASI // MB} MB dan katta")
        natija.qosh(_tekshirib_saqla(n, toplam, fayl, almashtir), nom)
    except Exception as e:  # noqa: BLE001 — bitta fayl xatosi qolganini to'xtatmasin
        natija.xatolik(nom, str(e))


def _manifest_xatosi(z, toplam):
    """Manifest yo'q / o'qilmaydi / boshqa to'plamniki bo'lsa — sabab, aks holda None."""
    try:
        info = z.getinfo(MANIFEST)
    except KeyError:
        return MANIFESTSIZ
    if info.file_size > MANIFEST_CHEGARASI:
        return "manifest o'qilmadi"
    try:
        manifest = json.loads(z.read(info).decode("utf-8"))
    except Exception:  # noqa: BLE001
        return "manifest o'qilmadi"
    boshqa = manifest.get("toplam") if isinstance(manifest, dict) else None
    if boshqa != toplam:
        return f"bu ZIP boshqa to'plamniki ({boshqa!r}) — bu yerga {toplam} kerak"
    return None


def _zip_yozuvini_ishla(z, info, toplam, almashtir, natija, zip_nom):
    joy = f"{zip_nom}: {info.filename}"
    try:
        nom = info.filename
        if info.is_dir() or "/" in nom or "\\" in nom or ".." in nom:
            raise ValueError("papka yoki yo'l ruxsat etilmagan — faqat NNNN.mp3")
        n = _dars_raqami(nom, TOPLAMLAR[toplam]["soni"])
        if info.flag_bits & 0x1:
            raise ValueError("shifrlangan fayl")
        if info.file_size > BITTA_FAYL_CHEGARASI:
            raise ValueError(f"fayl {BITTA_FAYL_CHEGARASI // MB} MB dan katta")
        with z.open(info) as manba, tempfile.SpooledTemporaryFile(max_size=2 * MB) as vaqtinchalik:
            oqildi = 0
            while bolak := manba.read(MB):
                oqildi += len(bolak)
                if oqildi > info.file_size:
                    raise ValueError("fayl hajmi ZIP'da yozilganidan katta")
                vaqtinchalik.write(bolak)
            natija.qosh(_tekshirib_saqla(n, toplam, vaqtinchalik, almashtir), nom)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError, OSError) as e:
        natija.xatolik(joy, f"ZIP ichidagi fayl buzilgan ({e})")
    except Exception as e:  # noqa: BLE001
        natija.xatolik(joy, str(e))


def _zipni_ishla(fayl, toplam, almashtir, natija):
    zip_nom = fayl.name
    soni = TOPLAMLAR[toplam]["soni"]
    try:
        with zipfile.ZipFile(fayl) as z:
            infolar = z.infolist()
            if len(infolar) > soni + 1:
                natija.xatolik(zip_nom, f"ZIP ichida fayl juda ko'p ({len(infolar)}, ko'pi bilan {soni + 1})")
                return
            if sum(i.file_size for i in infolar) > ZIP_OCHILGAN_CHEGARASI:
                natija.xatolik(zip_nom, f"ZIP ochilganda {ZIP_OCHILGAN_CHEGARASI // MB} MB dan katta")
                return
            if sabab := _manifest_xatosi(z, toplam):
                natija.xatolik(zip_nom, sabab)
                return
            for info in infolar:
                if info.filename != MANIFEST:
                    _zip_yozuvini_ishla(z, info, toplam, almashtir, natija, zip_nom)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError, OSError, ValueError):
        natija.xatolik(zip_nom, "fayl to'g'ri ZIP emas yoki buzilgan")


def _zip_toplami(fayl):
    """ZIP qaysi to'plamniki — faqat manifestdan (fayl nomiga ishonilmaydi:
    `numbers (1).zip` yoki butunlay boshqa nom bo'lishi mumkin).
    Aniqlab bo'lmasa `ValueError` (sababi bilan)."""
    try:
        with zipfile.ZipFile(fayl) as z:
            try:
                info = z.getinfo(MANIFEST)
            except KeyError:
                raise ValueError(MANIFESTSIZ)
            if info.file_size > MANIFEST_CHEGARASI:
                raise ValueError("manifest o'qilmadi")
            try:
                manifest = json.loads(z.read(info).decode("utf-8"))
            except Exception:  # noqa: BLE001
                raise ValueError("manifest o'qilmadi")
    except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError, OSError):
        raise ValueError("fayl to'g'ri ZIP emas yoki buzilgan")
    finally:
        fayl.seek(0)
    toplam = manifest.get("toplam") if isinstance(manifest, dict) else None
    if toplam not in TOPLAMLAR:
        raise ValueError(f"manifestdagi to'plam noma'lum ({toplam!r})")
    return toplam


class ListeningAudioUmumiyYuklashView(APIView):
    """POST /api/listening-audio/yuklash/ — «Hammasini yuklash» (2026-12-16).

    `fayllar` — bir yoki bir nechta ZIP; har birining to'plami ZIP ichidagi
    manifestdan olinadi, so'ng to'plamli yuklash bilan bir xil ishlanadi.
    Frontend bu yerga ham har so'rovda bitta ZIP yuboradi (15 daqiqalik
    chegara). Yakka MP3 qabul qilinmaydi: qaysi to'plamniki ekani noma'lum.

    Javob: `{toplamlar: {<to'plam>: {yuklandi, otkazildi, xato}}, xato: [{fayl, sabab}]}`
    — `xato` — to'plami aniqlanmagan fayllar."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser]

    def post(self, request):
        if rad := _ruxsat_yoq(request):
            return rad
        fayllar = request.FILES.getlist("fayllar")
        if not fayllar:
            return Response({"detail": "Fayl yuborilmadi"}, status=400)
        almashtir = request.data.get("almashtirish") in ("1", "true", "HA")
        toplamlar, xato = {}, []
        for fayl in fayllar:
            nom = fayl.name.lower()
            if nom.endswith(".mp3"):
                xato.append({"fayl": fayl.name, "sabab": "yakka MP3 bu yerda qabul qilinmaydi — to'plami noma'lum"})
                continue
            if not nom.endswith(".zip"):
                xato.append({"fayl": fayl.name, "sabab": "faqat .zip"})
                continue
            try:
                toplam = _zip_toplami(fayl)
            except ValueError as e:
                xato.append({"fayl": fayl.name, "sabab": str(e)})
                continue
            _zipni_ishla(fayl, toplam, almashtir, toplamlar.setdefault(toplam, _Natija()))
        return Response({"toplamlar": {k: v.dict() for k, v in toplamlar.items()}, "xato": xato})


class ListeningAudioYuklashView(APIView):
    """POST — `fayllar` (bir yoki bir nechta `.zip` / `.mp3`). Bori
    o'tkaziladi; `almashtirish=1` bo'lsa almashtiriladi (yangi fayl
    tekshiruvdan o'tgandan keyin eski o'chiriladi). Javob:
    `{yuklandi: [...], otkazildi: [...], xato: [{fayl, sabab}]}` — fayl
    darajasidagi xatolar 200 javob ichida, so'rovni to'xtatmaydi.

    Frontend bitta so'rovda bitta ZIP yoki 10 tagacha MP3 yuboradi:
    Django standart holatda so'rovdagi fayllar sonini 100 bilan cheklaydi
    (`DATA_UPLOAD_MAX_NUMBER_FILES`), so'rovlar esa qisqa qoladi."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser]

    def post(self, request, toplam):
        if rad := _ruxsat_yoq(request):
            return rad
        _toplam(toplam)
        fayllar = request.FILES.getlist("fayllar")
        if not fayllar:
            return Response({"detail": "Fayl yuborilmadi"}, status=400)
        almashtir = request.data.get("almashtirish") in ("1", "true", "HA")
        natija = _Natija()
        for fayl in fayllar:
            nom = fayl.name.lower()
            if nom.endswith(".zip"):
                _zipni_ishla(fayl, toplam, almashtir, natija)
            elif nom.endswith(".mp3"):
                _mp3ni_ishla(fayl, toplam, almashtir, natija)
            else:
                natija.xatolik(fayl.name, "faqat .zip yoki .mp3")
        return Response(natija.dict())
