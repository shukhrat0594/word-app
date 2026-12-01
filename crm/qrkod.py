"""QR-kod generatori (Matn-TZ 797: filial kirishiga ilinadigan A4 QR).

Loyihada QR kutubxonasi yo'q (requirements.txt) — yangi paket qo'shmaslik uchun kichik o'z
generatorimiz: bayt rejimi, xatolikni tuzatish darajasi M, versiya 1–10 (213 baytgacha;
davomat havolasi ~100 belgi). Algoritm ISO/IEC 18004 bo'yicha. Testda OpenCV bilan
dekodlab tekshiriladi (`crm/test_xodim_davomati.py`).
"""

# versiya -> (blokdagi EC kodso'zlar, [(bloklar soni, blokdagi ma'lumot kodso'zlari), ...])
_JADVAL_M = {
    1: (10, [(1, 16)]),
    2: (16, [(1, 28)]),
    3: (26, [(1, 44)]),
    4: (18, [(2, 32)]),
    5: (24, [(2, 43)]),
    6: (16, [(4, 27)]),
    7: (18, [(4, 31)]),
    8: (22, [(2, 38), (2, 39)]),
    9: (22, [(3, 36), (2, 37)]),
    10: (26, [(4, 43), (1, 44)]),
}
_TEKISLASH = {
    1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30],
    6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50],
}

# GF(256), modul 0x11D
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _kop(a, b):
    return _EXP[_LOG[a] + _LOG[b]] if a and b else 0


def _rs_qoldiq(malumot, daraja):
    gen = [1]
    for i in range(daraja):
        yangi = [0] * (len(gen) + 1)
        for j, g in enumerate(gen):
            yangi[j] ^= g
            yangi[j + 1] ^= _kop(g, _EXP[i])
        gen = yangi
    q = [0] * daraja
    for b in malumot:
        k = b ^ q.pop(0)
        q.append(0)
        for i in range(daraja):
            q[i] ^= _kop(gen[i + 1], k)
    return q


def _bit(son, i):
    return (son >> i) & 1 == 1


def _kodsozlar(baytlar):
    versiya = None
    for v in range(1, 11):
        sigim = sum(n * k for n, k in _JADVAL_M[v][1])
        if 4 + (8 if v < 10 else 16) + len(baytlar) * 8 <= sigim * 8:
            versiya = v
            break
    if versiya is None:
        raise ValueError("QR uchun matn juda uzun")
    ec, guruhlar = _JADVAL_M[versiya]
    sigim = sum(n * k for n, k in guruhlar)

    bitlar = []

    def qosh(qiymat, uzunlik):
        bitlar.extend((qiymat >> i) & 1 for i in range(uzunlik - 1, -1, -1))

    qosh(0b0100, 4)
    qosh(len(baytlar), 8 if versiya < 10 else 16)
    for b in baytlar:
        qosh(b, 8)
    qosh(0, min(4, sigim * 8 - len(bitlar)))
    qosh(0, (8 - len(bitlar) % 8) % 8)
    malumot = [int("".join(map(str, bitlar[i:i + 8])), 2) for i in range(0, len(bitlar), 8)]
    pad = 0xEC
    while len(malumot) < sigim:
        malumot.append(pad)
        pad ^= 0xEC ^ 0x11

    bloklar, joy = [], 0
    for n, k in guruhlar:
        for _ in range(n):
            blok = malumot[joy:joy + k]
            joy += k
            bloklar.append((blok, _rs_qoldiq(blok, ec)))
    natija = []
    for i in range(max(len(b) for b, _ in bloklar)):
        natija.extend(b[i] for b, _ in bloklar if i < len(b))
    for i in range(ec):
        natija.extend(e[i] for _, e in bloklar)
    return versiya, natija


_NIQOBLAR = [
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: (x * y) % 2 + (x * y) % 3 == 0,
    lambda x, y: ((x * y) % 2 + (x * y) % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + (x * y) % 3) % 2 == 0,
]


def _format_yoz(qoy, n, niqob):
    """Format bitlari (daraja M = 00 + niqob raqami), ikki nusxada."""
    q = niqob
    for _ in range(10):
        q = (q << 1) ^ ((q >> 9) * 0x537)
    b = ((niqob << 10) | q) ^ 0x5412
    for i in range(6):
        qoy(8, i, _bit(b, i))
    qoy(8, 7, _bit(b, 6))
    qoy(8, 8, _bit(b, 7))
    qoy(7, 8, _bit(b, 8))
    for i in range(9, 15):
        qoy(14 - i, 8, _bit(b, i))
    for i in range(8):
        qoy(n - 1 - i, 8, _bit(b, i))
    for i in range(8, 15):
        qoy(8, n - 15 + i, _bit(b, i))
    qoy(8, n - 8, True)


def _jarima(m):
    n = len(m)
    ball = 0
    for a in range(n):
        for chiziq in (m[a], [m[b][a] for b in range(n)]):
            uz = 1
            for b in range(1, n):
                if chiziq[b] == chiziq[b - 1]:
                    uz += 1
                    if uz == 5:
                        ball += 3
                    elif uz > 5:
                        ball += 1
                else:
                    uz = 1
    for y in range(1, n):
        for x in range(1, n):
            if m[y][x] == m[y - 1][x] == m[y][x - 1] == m[y - 1][x - 1]:
                ball += 3
    qora = sum(sum(q) for q in m)
    ball += abs(qora * 20 - n * n * 10) // (n * n) * 10
    return ball


def qr_matritsa(matn):
    """Matn -> modullar matritsasi (True = qora), `m[y][x]`."""
    versiya, natija = _kodsozlar(matn.encode("utf-8"))
    n = 17 + versiya * 4
    m = [[False] * n for _ in range(n)]
    fn = [[False] * n for _ in range(n)]

    def qoy(x, y, qiymat):
        m[y][x] = qiymat
        fn[y][x] = True

    for i in range(n):
        qoy(6, i, i % 2 == 0)
        qoy(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < n and 0 <= y < n:
                    d = max(abs(dx), abs(dy))
                    qoy(x, y, d not in (2, 4))
    pos = _TEKISLASH[versiya]
    oxiri = len(pos) - 1
    for i, px in enumerate(pos):
        for j, py in enumerate(pos):
            if (i, j) in ((0, 0), (0, oxiri), (oxiri, 0)):
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    qoy(px + dx, py + dy, max(abs(dx), abs(dy)) != 1)
    _format_yoz(qoy, n, 0)  # joyni band qilish; haqiqiy niqob pastda yoziladi
    if versiya >= 7:
        q = versiya
        for _ in range(12):
            q = (q << 1) ^ ((q >> 11) * 0x1F25)
        b = (versiya << 12) | q
        for i in range(18):
            a, c = n - 11 + i % 3, i // 3
            qoy(a, c, _bit(b, i))
            qoy(c, a, _bit(b, i))

    i = 0
    ong = n - 1
    while ong >= 1:
        if ong == 6:
            ong = 5
        for v in range(n):
            for j in range(2):
                x = ong - j
                y = n - 1 - v if (ong + 1) & 2 == 0 else v
                if not fn[y][x] and i < len(natija) * 8:
                    m[y][x] = _bit(natija[i >> 3], 7 - (i & 7))
                    i += 1
        ong -= 2

    eng = None
    for k, niqob in enumerate(_NIQOBLAR):
        nusxa = [[q if fn[y][x] else q != niqob(x, y) for x, q in enumerate(qator)] for y, qator in enumerate(m)]

        def qoy_n(x, y, q, nusxa=nusxa):
            nusxa[y][x] = q

        _format_yoz(qoy_n, n, k)
        ball = _jarima(nusxa)
        if eng is None or ball < eng[0]:
            eng = (ball, nusxa)
    return eng[1]


def qr_svg(matn, olcham=320):
    """Matn -> SVG (atrofida 4 modullik oq hoshiya)."""
    m = qr_matritsa(matn)
    n = len(m) + 8
    yol = "".join(f"M{x + 4},{y + 4}h1v1h-1z" for y, qator in enumerate(m) for x, q in enumerate(qator) if q)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{olcham}" height="{olcham}" '
        f'shape-rendering="crispEdges"><rect width="{n}" height="{n}" fill="#fff"/><path d="{yol}" fill="#000"/></svg>'
    )
