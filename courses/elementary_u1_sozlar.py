"""Elementary Unit 1 Vocabulary so'zlari va tarjimalari (Matn-TZ 976,
2026-12-23): admin yuborgan «Elementary | Unit 1 | Vocabulary» PDF'idagi
59 ta so'z (inglizcha — o'zbekcha — ruscha) bilan almashtiriladi. Games
bo'limi o'z so'zini saqlamaydi — o'yinlar Vocabulary so'zlaridan olinadi,
shuning uchun u ham yangilanadi.

`courses/fixtures/headway_wordlist.json` ham shu ro'yxatga keltirilgan
(`headway_wordlist_yukla` qayta yurgizilsa eski tarjima qaytmasin).
Bu modul esa mavjud bazani (har markazning o'z daraxti bor) yangilaydi:
- inglizchasi mos so'z joyida qoladi — `uz`/`ru`/`tartib` almashadi,
  `turkum`, `misol`, `sinonimlar` saqlanadi;
- ro'yxatda yo'q so'z o'chiriladi, yetishmagani qo'shiladi
  (`manba=wordlist`, turkum/misol fixture'dan).
IDEMPOTENT — qayta yurgizilsa hech narsa o'zgarmaydi. Talaba natijalari
(`KursSozYechim`) tugunga bog'langan, so'zga emas — ularga tegilmaydi.
"""

import json
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "headway_wordlist.json"
UNIT_KALIT = "elementary_unit_1"


def yangi_royxat():
    """Fixture'dagi Elementary Unit 1 so'zlari (PDF tartibida)."""
    malumot = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return [s for s in malumot["elementary"] if s["unit"] == 1]


def _kalit(en):
    return " ".join(str(en or "").lower().split())


def almashtir(KursTugun, KursSoz):
    """Hisobot: [(tugun_id, yangilandi, qoshildi, ochirildi)]."""
    royxat = yangi_royxat()
    hisobot = []
    for vocab in KursTugun.objects.filter(parent__kalit=UNIT_KALIT, kalit="vocabulary"):
        mavjud = {}
        ortiqcha = []
        for soz in KursSoz.objects.filter(tugun=vocab).order_by("tartib", "id"):
            k = _kalit(soz.en)
            if k in mavjud:
                ortiqcha.append(soz.pk)  # dublikat
            else:
                mavjud[k] = soz
        kerakli = {_kalit(s["en"]) for s in royxat}
        ortiqcha += [soz.pk for k, soz in mavjud.items() if k not in kerakli]
        yangilandi = qoshildi = 0
        for tartib, s in enumerate(royxat, start=1):
            soz = mavjud.get(_kalit(s["en"]))
            if soz is None:
                KursSoz.objects.create(
                    tugun=vocab, tartib=tartib, en=s["en"], uz=s["uz"], ru=s["ru"],
                    turkum=s.get("turkum", ""), misol=s.get("misol", ""), manba="wordlist",
                )
                qoshildi += 1
            elif (soz.en, soz.uz, soz.ru, soz.tartib) != (s["en"], s["uz"], s["ru"], tartib):
                soz.en, soz.uz, soz.ru, soz.tartib = s["en"], s["uz"], s["ru"], tartib
                soz.save(update_fields=["en", "uz", "ru", "tartib"])
                yangilandi += 1
        if ortiqcha:
            KursSoz.objects.filter(pk__in=ortiqcha).delete()
        hisobot.append((vocab.pk, yangilandi, qoshildi, len(ortiqcha)))
    return hisobot
