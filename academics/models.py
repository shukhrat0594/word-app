from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Guruh(models.Model):
    """O'quv guruhi — bitta o'qituvchi va bir nechta talabani birlashtiradi."""

    name = models.CharField(max_length=200)
    markaz = models.ForeignKey(
        "accounts.Markaz", on_delete=models.CASCADE, related_name="guruhlar"
    )
    oqituvchi = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="oqituvchi_guruhlari",
        limit_choices_to={"role": "teacher"},
    )
    # `through="GuruhAzoligi"` (2026-08-02) — avval oddiy M2M edi, endi har
    # talaba uchun `boshlanish_unit` (qaysi Unit'dan boshlaydi) saqlanadi.
    talabalar = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="talaba_guruhlari",
        blank=True,
        limit_choices_to={"role": "student"},
        through="GuruhAzoligi",
    )
    # Fan/daraja (2026-08-02, foydalanuvchi talabi) — Kurslar bo'limidagi
    # daraxtdan olinadi (qattiq ro'yxat emas): `fan` — "Kurslar" ildizining
    # bevosita bolasi (masalan "Ingliz tili"), `daraja` — o'sha fanning
    # bolasi (masalan "Beginner", "IELTS", "CEFR"). Ikkisi ham ixtiyoriy —
    # eski guruhlar fan/darajasiz qolishi mumkin, keyin admin to'ldiradi.
    fan = models.ForeignKey(
        "courses.KursTugun", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="guruhlar_fan", help_text="Kurslar bo'limidagi fan (masalan Ingliz tili)",
    )
    daraja = models.ForeignKey(
        "courses.KursTugun", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="guruhlar_daraja", help_text="Tanlangan fan ichidagi daraja (masalan Beginner, IELTS)",
    )
    # Arxivlash (2026-08-02) — guruhni ro'yxatdan yashirish, lekin Davomat/
    # GuruhAzoligi tarixini saqlab qolish uchun. Butunlay o'chirish (hard
    # delete) ham mavjud (`GuruhDetailView.delete`) — bu ikkisi alohida:
    # arxivlash qaytariladigan, o'chirish qaytarilmaydigan amal.
    faol = models.BooleanField(default=True, help_text="False bo'lsa — arxivlangan, ro'yxatlarda ko'rinmaydi")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.markaz.name})"


class GuruhAzoligi(models.Model):
    """Guruh-talaba bog'lanishi (2026-08-02) — `Guruh.talabalar`ning
    `through` modeli. Oddiy M2M'dan farqi: `boshlanish_unit` — talaba
    guruhga (demak, guruhning `daraja`siga) qo'shilganda, Kurslar
    bo'limida QAYSI Unit'dan boshlashi kerakligini belgilaydi.

    Foydalanuvchi talabi: boshlanish_unit'dan OLDINGI barcha Unit'lar
    talaba uchun QULFSIZ bo'ladi (lekin "tugallangan" deb belgilanmaydi —
    faqat qulf yo'q, statistikaga ta'sir qilmaydi). boshlanish_unit va
    undan keyingilari ODATDAGI tartibda (oldingi Unit'ning 60%+ natijasi
    bilan) ochiladi. Qo'shilganda standart qiymat — o'sha darajaning
    BIRINCHI Unit'i (ya'ni cheklovsiz, oddiy tartib) — admin keyin
    o'zgartirishi mumkin.

    Matn-TZ 985 (2026-12-23): bu amaliyot bekor qilindi — guruh
    darajasining BARCHA Unit'lari a'zoga ochiq, `boshlanish_unit` qulfga
    endi ta'sir qilmaydi (`courses.views._guruh_darajasidami`). Maydon
    bazada qoldi."""

    guruh = models.ForeignKey(Guruh, on_delete=models.CASCADE)
    talaba = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, limit_choices_to={"role": "student"},
    )
    boshlanish_unit = models.ForeignKey(
        "courses.KursTugun", on_delete=models.SET_NULL, null=True, blank=True,
        help_text="Guruhning darajasi ichidagi Unit — talaba shundan boshlaydi, oldingilar qulfsiz",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("guruh", "talaba")
        verbose_name_plural = "Guruh a'zoliklari"


class Davomat(models.Model):
    """Kunlik yo'qlama — o'qituvchi guruh bo'yicha kim kelganini belgilaydi.

    Dars jadvali/kalendar yo'q (soddalashtirilgan): bitta yozuv = bitta
    talaba, bitta guruh, bitta sana, holat (Keldi/Kelmadi).
    """

    class Holat(models.TextChoices):
        KELDI = "keldi", "Keldi"
        KELMADI = "kelmadi", "Kelmadi"

    sana = models.DateField()
    guruh = models.ForeignKey(
        Guruh, on_delete=models.CASCADE, related_name="davomatlar"
    )
    talaba = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="davomatlar",
        limit_choices_to={"role": "student"},
    )
    holat = models.CharField(max_length=10, choices=Holat.choices)
    belgilagan = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="belgilagan_davomatlar",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["sana", "guruh", "talaba"], name="davomat_unikal"
            )
        ]
        ordering = ["-sana"]

    def clean(self):
        if self.guruh_id and self.talaba_id:
            if not self.guruh.talabalar.filter(pk=self.talaba_id).exists():
                raise ValidationError(
                    f"{self.talaba} bu guruhga ({self.guruh}) a'zo emas."
                )

    def __str__(self):
        return f"{self.sana} — {self.talaba} — {self.get_holat_display()}"


class DarsPunktualligi(models.Model):
    """Ustoz darsni o'z vaqtida boshladimi (Matn-TZ 779, Head Teacher
    dashboard, 4-bo'lim "Punktuallik nazorati").

    Bitta yozuv = bitta dars: rejadagi va amaliy boshlanish vaqti, sabab/
    izoh. Kechikish daqiqasi saqlanmaydi — ikkala vaqtdan hisoblanadi
    (bitta manba). Kiritadi/yangilaydi: Head Teacher, admin, owner;
    o'chirish API'da YO'Q (TZ: "Delete cheklanadi").
    """

    guruh = models.ForeignKey(Guruh, on_delete=models.CASCADE, related_name="punktuallik")
    # Ustoz guruhdan keyin almashishi mumkin — yozuv o'sha kundagi ustozga
    # tegishli bo'lib qolishi kerak, shuning uchun alohida saqlanadi.
    oqituvchi = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="dars_punktualligi",
    )
    sana = models.DateField()
    rejadagi_vaqt = models.TimeField()
    amaliy_vaqt = models.TimeField(null=True, blank=True, help_text="Bo'sh — hali kiritilmagan")
    sabab = models.CharField(max_length=300, blank=True)
    kim = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-sana", "-rejadagi_vaqt"]
        constraints = [
            models.UniqueConstraint(
                fields=["guruh", "sana", "rejadagi_vaqt"], name="dars_punktualligi_unikal"
            )
        ]
        verbose_name_plural = "Dars punktualligi"

    @property
    def kechikish_daqiqa(self):
        """Necha daqiqa kech boshlangan (erta/o'z vaqtida — 0); amaliy
        vaqt kiritilmagan bo'lsa `None`."""
        if self.amaliy_vaqt is None:
            return None
        farq = (
            (self.amaliy_vaqt.hour * 60 + self.amaliy_vaqt.minute)
            - (self.rejadagi_vaqt.hour * 60 + self.rejadagi_vaqt.minute)
        )
        return max(0, farq)

    def __str__(self):
        return f"{self.guruh.name} — {self.sana} {self.rejadagi_vaqt}"
