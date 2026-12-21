// O‘qituvchi nazorat paneli — umumiy yordamchilar (TZ FT-1, FT-2, FT-9).
// Sanalar Toshkent vaqti bo‘yicha: server ham davrni shu mintaqada hisoblaydi (BR-12).
import { useEffect, useState } from "react";
import { api } from "../../api";

const SANA_RE = /^\d{4}-\d{2}-\d{2}$/;

/** Matn-TZ 865: guruh filtridagi «Hammasi» (barcha guruhlar) qiymati — URL’da `guruh=hammasi`. */
export const HAMMASI = "hammasi";

/** `YYYY-MM-DD` ko‘rinishidagi haqiqiy sanami (masalan 2026-02-30 emas). */
export function sanaTogrimi(s) {
  if (!SANA_RE.test(s || "")) return false;
  const d = new Date(`${s}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === s;
}

/** Bugungi sana Toshkent vaqtida, `YYYY-MM-DD` (en-CA shu formatni beradi). */
export function toshkentBugun(hozir = new Date()) {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Tashkent", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(hozir);
}

/** Sanaga kun qo‘shadi (manfiy ham bo‘ladi). Hisob UTC’da — mintaqa siljimaydi. */
function kunQosh(s, kun) {
  const d = new Date(`${s}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + kun);
  return d.toISOString().slice(0, 10);
}

/** Davr tezkor tugmalari (FT-1.4): bugun / shu hafta (dushanbadan) / shu oy / 30 kun. */
export function tezkorDavrlar(bugun) {
  const hafta = (new Date(`${bugun}T00:00:00Z`).getUTCDay() + 6) % 7;
  return {
    bugun: { dan: bugun, gacha: bugun },
    hafta: { dan: kunQosh(bugun, -hafta), gacha: bugun },
    oy: { dan: `${bugun.slice(0, 8)}01`, gacha: bugun },
    kun30: { dan: kunQosh(bugun, -29), gacha: bugun },
  };
}

/** Ikki sana orasidagi kunlar (b − a). */
export function kunFarqi(a, b) {
  return Math.round((new Date(`${b}T00:00:00Z`) - new Date(`${a}T00:00:00Z`)) / 86400000);
}

/** "2026-12-14" → "14.12.2026". */
export function sanaKorinishi(s) {
  if (!s) return "—";
  const [y, m, d] = s.slice(0, 10).split("-");
  return `${d}.${m}.${y}`;
}

/** Server Toshkent vaqti bilan beradi ("2026-12-14T15:47:00+05:00") — matndan olinadi,
 * brauzer mintaqasiga o‘girilmaydi. */
export function vaqtKorinishi(s) {
  if (!s) return "—";
  return `${sanaKorinishi(s)} ${s.slice(11, 16)}`;
}

export function soatKorinishi(s) {
  return s ? s.slice(11, 16) : "—";
}

export function foizMatn(v) {
  return v == null ? "—" : `${v}%`;
}

/** Band: 6 → "6.0", 6.5 → "6.5". */
export function bandMatn(v) {
  return v == null ? "—" : Number(v).toFixed(1);
}

/** Katak klassi: rang, «bo‘sh», «boshlanmagan» va chala (punktir) holati. */
export function katakKlassi(katak) {
  const holat = katak?.holat || "boshlanmagan";
  // Matn-TZ 964: Listening trainer — javob ko'p ko'rilgan bo'lsa punktir (ogohlantirish; 970 — binafsha).
  return `nz-k nz-k-${holat}${katak?.chala ? " nz-k-chala" : ""}${katak?.korilgan_kop ? " nz-k-korilgan" : ""}`
    + (katak?.jarayonda ? " nz-k-jarayonda" : "");
}

/** Ustunning to‘liq nomi (sarlavha tooltipi, katak tooltipi). «Unit 3 · Test» → «Unit 3 · <tarjima>».
 * Unit nomi — kontent, tarjima qilinmaydi. SB/WB ustuniga bo‘lim nomi qo‘shiladi (Matn-TZ 855). */
export function ustunNomi(ustun, t) {
  if (ustun.tur === "unit_test") return `${ustun.nomi.replace(/ · Test$/, "")} · ${t("nazorat_test")}`;
  if (ustun.tur === "unit") return `${ustun.nomi} · Student's Book / Workbook`;
  // Matn-TZ 944: IELTS testi — papka yo‘li bilan («Cambridge › Cambridge 17 › Test 1 · Reading»).
  if ((ustun.tur === "test" || ustun.tur === "ws") && ustun.papka) return `${ustun.papka} · ${ustun.nomi}`;
  // Matn-TZ 964: «SS #14 · First snowfall».
  if (ustun.tur === "lt") return `${ltQisqa(ustun)} · ${ustun.dars ?? ustun.nomi}`;
  return ustun.nomi;
}

const bolimMi = (tur, bolim) => (u) => u.tur === tur && u.bolim === bolim;

// Bo‘lim filtri (Matn-TZ 855 §4, 931, 937). `mos` — shu bo‘limga kiradigan ustun.
export const KURS_FILTRLARI = [
  { kalit: "all", matn: "nazorat_uf_all" },
  { kalit: "unit", matn: "nazorat_uf_unit", mos: (u) => u.tur === "unit" },
  { kalit: "vocab", matn: "nazorat_uf_vocab", mos: (u) => u.tur === "vocab" },
  { kalit: "unit_test", matn: "nazorat_uf_unit_test", mos: (u) => u.tur === "unit_test" },
  { kalit: "lt", matn: "nazorat_uf_lt", mos: (u) => u.tur === "lt" },
];

// Matn-TZ 944: IELTS guruhi — «IELTS testlari» bo‘limlari va Listening trainer (bo‘lim nomlari
// inglizcha, tarjima qilinmaydi).
export const IELTS_FILTRLARI = [
  { kalit: "all", matn: "nazorat_uf_all" },
  { kalit: "listening", nom: "Listening", mos: bolimMi("test", "listening") },
  { kalit: "reading", nom: "Reading", mos: bolimMi("test", "reading") },
  { kalit: "writing", nom: "Writing", mos: bolimMi("ws", "writing") },
  { kalit: "speaking", nom: "Speaking", mos: bolimMi("ws", "speaking") },
  { kalit: "lt", nom: "Listening Trainer", mos: (u) => u.tur === "lt" },
];

const KURS_TURLARI = ["unit", "vocab", "unit_test"];
const IELTS_TURLARI = ["test", "ws"];

/** Ustunlarga mos filtr tugmalari: Kurs rejimi (Unit ustunlari bor) yoki IELTS rejimi (test
 * ustunlari bor); boshqa holatda — null (tugmalar chiqmaydi). Matn-TZ 945: CEFR guruhi (`rejimlar`da
 * «cefr») — IELTS’dagi tugmalar; Listening/Reading/Writing/Speaking vazifalari hozircha yo‘q. */
export function ustunFiltrlari(ustunlar, rejimlar = []) {
  if (ustunlar.some((u) => KURS_TURLARI.includes(u.tur))) return KURS_FILTRLARI;
  if (ustunlar.some((u) => IELTS_TURLARI.includes(u.tur)) || rejimlar.includes("cefr")) return IELTS_FILTRLARI;
  return null;
}

/** Matn-TZ 944: «IELTS testlari» sahifasida testni ochuvchi manzil (`ImtihonBoshqarish` o‘qiydi). */
export function testManzil({ test, bolim }) {
  return `/ielts-boshqarish?bolim=${encodeURIComponent(bolim)}&test=${test}`;
}

/** Sarlavhaning 1-qatori — qisqa kod va bo‘lim turi: «U2 · SB/WB», «U2 · Vocab», «U2 · Test» (Matn-TZ 855). */
export function ustunKodi(ustun, t) {
  if (ustun.tur === "unit") return `${ustun.kod} · SB/WB`;
  if (ustun.tur === "vocab") return `${ustun.kod} · Vocab`;
  if (ustun.tur === "unit_test") return `${ustun.kod} · ${t("nazorat_test")}`;
  // Matn-TZ 964: har ustunda takrorlanadigan «Listening» o'rniga dars nomi (qisqa; to'liqi — title).
  if (ustun.tur === "lt") return ustun.dars ?? ltQisqa(ustun);
  return ustun.nomi;
}

// Matn-TZ 901: Listening trainer to‘plamining qisqa nomi (ustun sarlavhasining 2-qatori).
const LT_QISQA = { "short-stories": "SS", conversations: "Conv", "spelling-names": "Names", numbers: "Numbers" };

/** «SS #14» — to'plamning qisqa nomi va dars raqami. */
function ltQisqa(ustun) {
  return `${LT_QISQA[ustun.toplam] ?? ustun.toplam} #${ustun.n}`;
}

/** Matn-TZ 901: Listening trainer darsini ochuvchi manzil (`ListeningTrainer` o‘qiydi). */
export function ltManzil({ toplam, n }) {
  return `/listening-trainer?toplam=${encodeURIComponent(toplam)}&n=${n}`;
}

/** Sarlavhaning 2-qatori — hajmi: «15 ta mashq», «63 so‘z», «1 ta test»; IELTS testida — bo‘lim. */
export function ustunHajmi(ustun, t) {
  if (ustun.tur === "unit") return toldir(t("nazorat_mashq_soni"), { n: ustun.elementlar });
  if (ustun.tur === "vocab") return toldir(t("nazorat_soz_soni"), { n: ustun.elementlar });
  if (ustun.tur === "unit_test") return toldir(t("nazorat_test_soni"), { n: ustun.elementlar });
  if (ustun.tur === "lt") {
    // Matn-TZ 964: «SS #14 · 21 gap».
    return ustun.gaplar ? `${ltQisqa(ustun)} · ${toldir(t("nazorat_gap_soni"), { n: ustun.gaplar })}` : ltQisqa(ustun);
  }
  if (ustun.tur === "test" || ustun.tur === "ws") {
    // Matn-TZ 944: test nomi bir xil bo‘lishi mumkin («Test 1») — bo‘lim oldida papka nomi.
    const papka = (ustun.papka || "").split(" › ").pop();
    const bolim = ustun.bolim ? ustun.bolim.charAt(0).toUpperCase() + ustun.bolim.slice(1) : "";
    return [papka, bolim].filter(Boolean).join(" · ");
  }
  return ustun.bolim ? ustun.bolim.charAt(0).toUpperCase() + ustun.bolim.slice(1) : "";
}

/** Tarix qatori nomidagi «Mashq #4» — server qo‘shgan so‘z, joriy tilga o‘giriladi. */
export function tarixNomi(nomi, t) {
  return (nomi || "").replace(/Mashq #(\d+)$/, (_, n) => `${t("nazorat_mashq")} #${n}`);
}

/** Lug‘atdagi `{n}` kabi joylarni to‘ldiradi. */
export function toldir(matn, qiymatlar) {
  return Object.entries(qiymatlar).reduce((m, [k, v]) => m.split(`{${k}}`).join(String(v)), matn);
}

/** Qiymat `ms` davomida o‘zgarmay tursa qaytaradi (qidiruv uchun). */
export function useKechiktirilgan(qiymat, ms = 300) {
  const [k, setK] = useState(qiymat);
  useEffect(() => {
    const id = setTimeout(() => setK(qiymat), ms);
    return () => clearTimeout(id);
  }, [qiymat, ms]);
  return k;
}

const asos = (yol) => (yol || "").split("?")[0];

/** GET so‘rovi holati. `yol` null bo‘lsa so‘rov yuborilmaydi.
 *
 * Filtr tez-tez o‘zgarganda eski so‘rov bekor qilinadi (AbortController) va uning javobi
 * yangisini bosib ketmaydi (`bekor` belgisi). Faqat so‘rov qatori o‘zgarsa eski ma’lumot xira
 * ko‘rinib turadi; manzilning o‘zi (masalan boshqa guruh) o‘zgarsa — tozalanadi. */
export function useNzMalumot(yol) {
  const [holat, setHolat] = useState({ yol: null, malumot: null, xato: null, tayyor: false });
  const [qayta, setQayta] = useState(0);
  useEffect(() => {
    if (!yol) return undefined;
    const ctrl = new AbortController();
    let bekor = false;
    api(yol, { signal: ctrl.signal })
      .then((m) => {
        if (!bekor) setHolat({ yol, malumot: m, xato: null, tayyor: true });
      })
      .catch((e) => {
        if (bekor) return;
        setHolat({ yol, malumot: null, xato: { status: e.status || 0, detail: e.data?.detail || "" }, tayyor: true });
      });
    return () => {
      bekor = true;
      ctrl.abort();
    };
  }, [yol, qayta]);

  const joriy = holat.yol === yol;
  const mos = holat.yol != null && asos(holat.yol) === asos(yol);
  return {
    malumot: mos ? holat.malumot : null,
    xato: joriy ? holat.xato : null,
    yuklanmoqda: !!yol && (!joriy || !holat.tayyor),
    qaytaYukla: () => {
      setHolat((h) => ({ ...h, xato: null, tayyor: false }));
      setQayta((q) => q + 1);
    },
  };
}
