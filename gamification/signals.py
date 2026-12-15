"""XP hodisalari — mavjud modellarga signal orqali ulanadi (B7).

Boshqa applar gamification haqida bilmaydi — bog'liqlik bir tomonlama.
"""

from django.db.models.signals import post_save
from django.dispatch import receiver

from academics.models import Davomat
from assessment.models import SpeakingTekshiruv, WritingTekshiruv
from courses.models import KursMashqYechim
from exercises.models import MashqYechim, TestYechim, bosh_javoblarmi

from .models import TEST_BAND_KOEFFITSIENT, XP_QOIDALARI, XPYozuv, badgelarni_tekshir, xp_ber


def test_xp_miqdori(band):
    """IELTS Reading/Listening testi XP'si: asos + band x 4 (band yo'q bo'lsa — faqat asos)."""
    return XP_QOIDALARI["test_yechildi"] + (round(float(band) * TEST_BAND_KOEFFITSIENT) if band is not None else 0)


def kurs_xp_miqdorlari(ball, jami):
    """Kurslar mashqi (birinchi urinish): (asosiy XP, bonus XP). Asosiy = to'g'ri javoblar soni."""
    bonus = XP_QOIDALARI["kurs_mukammal"] if jami and ball == jami else 0
    return ball, bonus


def bosh_urinishmi(yechim):
    """Bo'sh yuborilgan urinish (2026-12-15, TZ BR-10.2): XP bermaydi va «birinchi urinish» o'rnini
    band qilmaydi. Ball > 0 bo'lsa — javob bor deb olinadi (javoblar shakli boshqacha bo'lsa ham
    o'quvchi XP'dan mahrum bo'lmasin)."""
    return not yechim.ball and bosh_javoblarmi(yechim.javoblar)


def _birinchi_xp(yechim, sabab, manba_id, miqdor, oldingilar):
    """Mashq/test bo'yicha manbasi bitta XP yozuvi (kurs mashqi, R/L testi) — TZ BR-10.2 uch holati.

    Qaytaradi: XP shu urinish bo'yicha yozildimi (1- yoki 2-holat)."""
    yozuv = XPYozuv.objects.filter(talaba=yechim.talaba, sabab=sabab, manba_id=manba_id).first()
    if yozuv is None:  # 1-holat: odatdagidek
        return xp_ber(yechim.talaba, sabab, manba_id=manba_id, miqdor=miqdor)
    # Yozuv bor: oldingi urinishlar faqat shu yerda o'qiladi — birinchi urinish sekinlashmaydi.
    oldingi = list(oldingilar.exclude(pk=yechim.pk))
    if not oldingi or not all(bosh_urinishmi(y) for y in oldingi):
        return False  # 3-holat: haqiqiy qayta urinish XP olmaydi
    # 2-holat: PR-0 dan oldin bo'sh urinish qoldirgan yozuv shu urinish bo'yicha qayta hisoblanadi.
    # Vaqti ham shu urinishga o'tadi — XP haqiqatan yechilgan oyning reytingiga tushsin.
    XPYozuv.objects.filter(pk=yozuv.pk).update(miqdor=miqdor, created_at=yechim.created_at)
    badgelarni_tekshir(yechim.talaba)
    return True


@receiver(post_save, sender=MashqYechim)
def mashq_uchun_xp(sender, instance, created, raw=False, **kwargs):
    # 2026-08-15: `raw=True` — `loaddata` (fixture/backup tiklash) orqali
    # saqlanayotganda Django shu bayroqni beradi. Bunda signalni ishga
    # tushirmaymiz — aks holda dump'dagi ASL XPYozuv yozuvi bilan
    # to'qnashib, `UniqueConstraint` xatosi beradi (backup tiklashda
    # aniqlangan haqiqiy bug, 2026-08-15).
    if raw or not created or bosh_urinishmi(instance):
        return
    # 2026-11-09: faqat BIRINCHI urinish XP beradi (test va kurs mashqi kabi). Avval har
    # yechim alohida manba edi — bitta mashqni qayta-qayta yuborib reytingni cheksiz
    # oshirish mumkin edi. Manba yechim id'si bo'lib qoladi (eski yozuvlar bilan to'qnashmasin).
    # 2026-12-15 (TZ BR-10.2): bo'sh urinishlar hisobga olinmaydi.
    boshqalar = MashqYechim.objects.filter(talaba=instance.talaba, mashq=instance.mashq).exclude(pk=instance.pk)
    if any(not bosh_urinishmi(y) for y in boshqalar.only("ball", "javoblar")):
        return
    xp_ber(instance.talaba, "mashq_yechildi", manba_id=instance.id)
    if instance.jami and instance.ball == instance.jami:
        xp_ber(instance.talaba, "mashq_mukammal", manba_id=instance.id)


# Writing/Speaking: XP tekshiruv TAYYOR bo'lganda beriladi (2026-11-09). Yozuv AI chaqiruvidan
# OLDIN "kutilmoqda" holatida yaratiladi — avval XP o'sha paytda, AI xato bersa ham berilardi.
# `xp_ber` manba bo'yicha takror bermaydi, shuning uchun keyingi saqlashlar xavfsiz.
@receiver(post_save, sender=WritingTekshiruv)
def writing_uchun_xp(sender, instance, created, raw=False, **kwargs):
    if not raw and instance.holat == WritingTekshiruv.Holat.TAYYOR:
        xp_ber(instance.talaba, "writing_tekshiruv", manba_id=instance.id)


@receiver(post_save, sender=SpeakingTekshiruv)
def speaking_uchun_xp(sender, instance, created, raw=False, **kwargs):
    if not raw and instance.holat == SpeakingTekshiruv.Holat.TAYYOR:
        xp_ber(instance.talaba, "speaking_tekshiruv", manba_id=instance.id)


@receiver(post_save, sender=TestYechim)
def test_uchun_xp(sender, instance, created, raw=False, **kwargs):
    """Faqat Reading/Listening testlari (Writing/Speaking o'z tekshiruvi orqali XP oladi).
    Manba = test id: bir talaba bir testdan FAQAT BIR MARTA XP oladi (qayta yechish XP bermaydi).
    Bo'sh urinish XP bermaydi (2026-12-15, TZ BR-10.2)."""
    if raw or not created or instance.test.bolim not in ("reading", "listening") or bosh_urinishmi(instance):
        return
    oldingilar = TestYechim.objects.filter(talaba=instance.talaba, test_id=instance.test_id).only("ball", "javoblar")
    _birinchi_xp(instance, "test_yechildi", instance.test_id, test_xp_miqdori(instance.band), oldingilar)


@receiver(post_save, sender=KursMashqYechim)
def kurs_mashq_uchun_xp(sender, instance, created, raw=False, **kwargs):
    """Kurslar reytingi: mashqning BIRINCHI urinishi (manba = mashq id) — to'g'ri javoblar soni XP,
    100% bo'lsa bonus. Keyingi urinishlar XP bermaydi. Bo'sh urinish hisobga olinmaydi (2026-12-15, TZ BR-10.2)."""
    if raw or not created or bosh_urinishmi(instance):
        return
    asosiy, bonus = kurs_xp_miqdorlari(instance.ball, instance.jami)
    oldingilar = KursMashqYechim.objects.filter(talaba=instance.talaba, mashq_id=instance.mashq_id) \
        .only("ball", "javoblar")
    if _birinchi_xp(instance, "kurs_mashq", instance.mashq_id, asosiy, oldingilar) and bonus:
        xp_ber(instance.talaba, "kurs_mukammal", manba_id=instance.mashq_id, miqdor=bonus)


@receiver(post_save, sender=Davomat)
def davomat_uchun_xp(sender, instance, created, raw=False, **kwargs):
    # `created` shart emas (2026-11-09): avval "kelmadi" deb belgilanib, keyin "keldi"ga
    # tuzatilgan talaba XP olmay qolardi. Takror berilmaydi (`xp_ber` manba bo'yicha).
    if not raw and instance.holat == "keldi":
        xp_ber(instance.talaba, "davomat_keldi", manba_id=instance.id)
