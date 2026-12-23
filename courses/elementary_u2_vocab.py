"""Elementary Unit 2 Vocabulary so'zlarini yangi ro'yxatga almashtiradi
(2026-12-23, Matn-TZ 978).

Manba — guruhdan kelgan `ElementaryUnit2Vocabulary.pdf` (62 so'z,
inglizcha — o'zbekcha — ruscha, Quizlet). Games bo'limi o'z so'zini
saqlamaydi, Unit'ning Vocabulary so'zlaridan foydalanadi — shuning
uchun shu almashtirish ikkala bo'limni ham yangilaydi.

Mavjud so'z (en bo'yicha, katta-kichik harfsiz) joyida yangilanadi —
`turkum`, `misol`, `sinonimlar` saqlanadi; ro'yxatda yo'q so'zlar
o'chiriladi, yangilari `manba=wordlist` bilan qo'shiladi. IDEMPOTENT.
"""

# (en, uz, ru) — PDF tartibida. O'zbekcha apostrof boshqa Unit'lar
# bilan bir xil ko'rinishi uchun ' (tekshiruv baribir variantlarni
# tenglashtiradi — `courses.views` 2083-qator atrofida).
SOZLAR = [
    ("accountant", "buxgalter", "бухгалтер"),
    ("actress", "aktrisa", "актриса"),
    ("American", "Amerikalik", "американец, американский"),
    ("architect", "arxitektor", "архитектор"),
    ("arrow", "kamon o'qi", "стрела"),
    ("ballet dancer", "balet raqqosi", "артист балета"),
    ("board game", "stol o'yini", "настольная игра"),
    ("bow", "kamon", "лук (оружие)"),
    ("Brazilian", "Braziliyalik", "бразилец, бразильский"),
    ("capital", "poytaxt", "столица"),
    ("clean", "tozalash, tozalamoq", "чистить, убирать"),
    ("conservation", "tabiatni muhofaza qilish", "сохранение природы"),
    ("degree", "ilmiy daraja, diplom", "учёная степень, диплом"),
    ("dentist", "stomatolog, tish shifokori", "стоматолог"),
    ("design", "loyihalashtirmoq, chizmoq", "проектировать, создавать дизайн"),
    ("do the washing", "kir yuvish", "стирать бельё"),
    ("electricity", "elektr energiyasi", "электричество"),
    ("England", "Angliya", "Англия"),
    ("exactly", "aniq, aynan", "точно, именно"),
    ("farm", "ferma", "ферма"),
    ("film director", "kinorejissyor", "кинорежиссёр"),
    ("fire engine", "o't o'chirish mashinasi", "пожарная машина"),
    ("fireman", "o't o'chiruvchi", "пожарный"),
    ("fire station", "o't o'chirish binosi", "пожарная станция"),
    ("firm", "firma, korxona", "фирма, компания"),
    ("French", "fransuz tili, fransuzcha", "французский язык, французский"),
    ("German", "nemis tili, nemischa", "немецкий язык, немецкий"),
    ("Germany", "Germaniya", "Германия"),
    ("go ice-skating", "konkida uchishga bormoq", "кататься на коньках"),
    ("gym", "sport zal", "тренажёрный зал"),
    ("hairdresser", "sartarosh (ayollar uchun)", "парикмахер"),
    ("Hebrew", "ibroniy tili (ivrit)", "иврит"),
    ("hunt", "ov qilmoq", "охотиться"),
    ("interpreter", "tarjimon (og'zaki)", "переводчик (устный)"),
    ("Israel", "Isroil", "Израиль"),
    ("Italian", "Italiyalik, italyancha", "итальянец, итальянский"),
    ("journalist", "jurnalist", "журналист"),
    ("law firm", "yuridik firma", "юридическая фирма"),
    ("look after", "g'amxo'rlik qilmoq, qarab turmoq", "присматривать, заботиться"),
    ("monkey", "maymun", "обезьяна"),
    ("nurse", "hamshira", "медсестра, медбрат"),
    ("outside", "tashqarida, ko'chada", "снаружи, на улице"),
    ("pet", "uy hayvoni", "домашнее животное"),
    ("physics", "fizika", "физика"),
    ("pilot", "uchuvchi", "пилот"),
    ("psychology", "psixologiya", "психология"),
    ("rainforest", "tropik o'rmon", "тропический лес"),
    ("receptionist", "qabulxona xodimi", "администратор (на ресепшене)"),
    ("Scotland", "Shotlandiya", "Шотландия"),
    ("smile", "tabassum qilmoq", "улыбаться"),
    ("snooker", "bilyard o'yini (snuker)", "снукер (вид бильярда)"),
    ("Spain", "Ispaniya", "Испания"),
    ("Spanish", "ispan tili, ispancha", "испанский язык, испанский"),
    ("taxi driver", "taksi haydovchisi", "водитель такси"),
    ("teeth", "tishlar", "зубы"),
    ("the USA", "AQSh", "США"),
    ("vegetarian", "vegetarian", "вегетарианец"),
    ("Wales", "Uels", "Уэльс"),
    ("walk your dog", "itni aylantirmoq", "выгуливать собаку"),
    ("wolf", "bo'ri", "волк"),
    ("wrong", "noto'g'ri, xato", "неправильный, неверный"),
    ("zoologist", "zoolog", "зоолог"),
]


def almashtir(KursTugun, KursSoz):
    """Har markazdagi Elementary Unit 2 Vocabulary tugunini yangilaydi.
    Qaytaradi: [(tugun_id, yangilandi, qoshildi, ochirildi), ...]."""
    hisobot = []
    vocablar = KursTugun.objects.filter(parent__kalit="elementary_unit_2", kalit="vocabulary")
    for vocab in vocablar:
        eskilar = {}
        for s in vocab.sozlar.all().order_by("tartib", "id"):
            eskilar.setdefault(s.en.strip().lower(), []).append(s)
        yangilandi = qoshildi = 0
        saqlanadi = set()
        for tartib, (en, uz, ru) in enumerate(SOZLAR, start=1):
            mos = eskilar.get(en.lower())
            if mos:
                s = mos[0]
                # manba=wordlist — ro'yxat endi tayyor, kitob yuklashlari
                # unga so'z qo'shmasin (`KursSoz.wordlist_bormi`).
                s.en, s.uz, s.ru, s.tartib, s.manba = en, uz, ru, tartib, "wordlist"
                s.save(update_fields=["en", "uz", "ru", "tartib", "manba"])
                saqlanadi.add(s.id)
                yangilandi += 1
            else:
                s = KursSoz.objects.create(
                    tugun=vocab, tartib=tartib, en=en, uz=uz, ru=ru, manba="wordlist",
                )
                saqlanadi.add(s.id)
                qoshildi += 1
        ortiqcha = vocab.sozlar.exclude(id__in=saqlanadi)
        ochirildi = ortiqcha.count()
        ortiqcha.delete()
        hisobot.append((vocab.id, yangilandi, qoshildi, ochirildi))
    return hisobot
