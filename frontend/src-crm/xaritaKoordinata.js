// Google/Yandex xarita havolasidan yoki "41.311081, 69.240562" ko'rinishidagi matndan
// koordinatani ajratadi. Topilmasa null qaytaradi.
// Google: ".../place/...!3d<lat>!4d<lng>", ".../@<lat>,<lng>,17z", "?q=<lat>,<lng>".
// Yandex: "?whatshere[point]=<lng>,<lat>", "?pt=<lng>,<lat>", "?ll=<lng>,<lat>" (tartib teskari!).

function juft(kenglik, uzunlik) {
  const lat = Number(kenglik);
  const lng = Number(uzunlik);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;
  if (Math.abs(lat) > 90 || Math.abs(lng) > 180) return null;
  return { kenglik: lat, uzunlik: lng };
}

const SON = "(-?\\d{1,3}(?:\\.\\d+)?)";

export function koordinataAjrat(matn) {
  if (!matn) return null;
  let s = String(matn).trim();
  try {
    s = decodeURIComponent(s);
  } catch {
    // noto'g'ri %-kodlash — matnni o'zicha tekshiramiz
  }
  let m;
  // Google joy kartasi: aniq nuqta (@... esa faqat xarita markazi)
  if ((m = s.match(new RegExp(`!3d${SON}!4d${SON}`)))) return juft(m[1], m[2]);

  if (/yandex\.|ya\.ru/i.test(s)) {
    for (const kalit of ["whatshere\\[point\\]", "pt", "ll"]) {
      m = s.match(new RegExp(`[?&]${kalit}=${SON},\\s*${SON}`));
      if (m) return juft(m[2], m[1]);
    }
    return null;
  }

  m = s.match(new RegExp(`[?&](?:q|query|ll|destination|center)=(?:loc:)?${SON},\\s*${SON}`));
  if (m) return juft(m[1], m[2]);
  m = s.match(new RegExp(`@${SON},${SON}`));
  if (m) return juft(m[1], m[2]);
  m = s.match(new RegExp(`^${SON}\\s*[,;\\s]\\s*${SON}$`));
  if (m) return juft(m[1], m[2]);
  return null;
}

// Qisqa havola (maps.app.goo.gl, yandex.uz/maps/-/...) ichida koordinata yo'q —
// uni brauzer ochmasdan bilib bo'lmaydi.
export function qisqaHavolami(matn) {
  return /goo\.gl\/|yandex\.[a-z]+\/maps\/-\//i.test(String(matn || ""));
}

export const googleHavola = (lat, lng) => `https://www.google.com/maps?q=${lat},${lng}`;
export const yandexHavola = (lat, lng) => `https://yandex.uz/maps/?pt=${lng},${lat}&z=17&l=map`;
