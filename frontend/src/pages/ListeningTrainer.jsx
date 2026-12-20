import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, apiBlobUrl } from "../api";
import ListeningAudiolari from "../components/ListeningAudiolari";
import { useI18n } from "../i18n";
import { IMLO_OFF } from "../imlo";
import { useProfil } from "../profilContext";

const TEZLIKLAR = [0.7, 0.85, 1];

// Manba tanlovi: [kalit, nom]. «Diktant» (brauzer ovozli darslar) 2026-12-17
// TZ 871 bo'yicha olib tashlandi.
const MANBALAR = [
  ["ss", "Short Stories"],
  ["conversations", "Conversations"],
  ["spelling-names", "Spelling names"],
  ["numbers", "Numbers"],
];

// Matn-TZ 901: sahifadagi manba kaliti -> serverdagi to'plam kaliti (vazifa va natija uchun).
const SERVER_TOPLAM = { ss: "short-stories" };
const serverToplam = (manba) => SERVER_TOPLAM[manba] ?? manba;
const manbaKaliti = (toplam) =>
  Object.keys(SERVER_TOPLAM).find((k) => SERVER_TOPLAM[k] === toplam) ?? toplam;

/** Taqqoslash uchun so'z: kichik harf, tinish belgilarisiz, egri apostrof
 * to'g'risiga almashtirilgan ("Don’t," == "don't"), urg'u belgisi olingan
 * ("café" == "cafe" — aks holda é kesilib "caf" qolardi va "cafe" xato
 * chiqardi). */
function sozTozala(s) {
  return s
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[’‘`]/g, "'")
    .replace(/[^a-z0-9']/g, "");
}

function sozlarga(matn) {
  return matn.split(/\s+/).map(sozTozala).filter(Boolean);
}

/** Har bir to'g'ri so'z uchun: talaba shu o'rinda to'g'ri yozdimi.
 * Joyma-joy taqqoslanadi (dailydictation'dagidek oddiy usul) — so'z
 * tushib qolsa, undan keyingilari ham xato ko'rinadi, bu talabaga
 * "qayerdan adashganini" ko'rsatadi. */
export function gapniTekshir(asl, yozilgan) {
  // Faqat tinish belgisidan iborat bo'lak ("—") so'z emas: uni hech kim
  // "to'g'ri" yoza olmasdi.
  const togri = asl.split(/\s+/).filter((s) => sozTozala(s));
  const yozSozlar = sozlarga(yozilgan);
  const natija = togri.map((soz, i) => ({ soz, mos: sozTozala(soz) === (yozSozlar[i] ?? null) }));
  // Ortiqcha yozilgan so'zlar ham xato — aks holda "I go to bed at ten
  // o'clock" ham "To'g'ri!" chiqardi.
  for (const soz of yozSozlar.slice(togri.length)) natija.push({ soz, mos: false, ortiqcha: true });
  return natija;
}

/** «Ixcham» taqqoslash uchun satr (Spelling names, Numbers — 2026-12-16):
 * bo'shliq, qavs, chiziqcha, vergul (ming ajratgichi) va nuqta olib
 * tashlanadi — "(797) 285-6959" = "797 285 6959" = "7972856959",
 * "A K U H P" = "AKUHP", "9,803" = "9803". Ma'noni o'zgartiradigan belgilar
 * saqlanadi: raqamlar orasidagi nuqta (o'nlik kasr: "3.5" ≠ "35"), foiz,
 * son oldidagi minus ("-5" ≠ "5"). Hozirgi ma'lumotda ular yo'q, lekin
 * kelajakda qo'shilsa noto'g'ri javob "to'g'ri" chiqmasin. */
function ixchamTozala(s) {
  return s
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[−–]/g, "-")
    .replace(/(^|[\s(])-(?=\d)/g, "$1~")
    .replace(/(\d)\.(?=\d)/g, "$1·")
    .replace(/[^a-z0-9·%~]/g, "");
}

/** Javob bitta butun satr sifatida tekshiriladi (`ixchamTozala`). Natija
 * `gapniTekshir` bilan bir xil ko'rinishda — bitta "so'z" (butun javob). */
function ixchamTekshir(asl, yozilgan) {
  return [{ soz: asl, mos: ixchamTozala(asl) === ixchamTozala(yozilgan) }];
}

/** Matn-TZ 943: gap natijasini yozadi. `natijalar` — {gap: to'g'rimi}, `korildi` — javobi
 * ko'rsatilgan gaplar. Javob ko'rsatilmasdan oldin bir marta to'g'ri yozilgan gap to'g'ri bo'lib
 * qoladi; javob ko'rsatilgandan keyingi to'g'ri tekshiruv sanalmaydi. */
export function gapNatijasiniYoz(natijalar, korildi, i, togrimi) {
  natijalar[i] = Boolean(natijalar[i]) || (togrimi && !korildi.has(i));
}

/** Matn-TZ 964: har gap holati — `correct` (javob ko'rsatilmasdan to'g'ri yozilgan), `revealed`
 * («Javobni ko'rsatish» bosilgan — qulflanadi, keyin ko'chirib yozilsa ham ball yo'q), `wrong`
 * (tekshirildi, lekin xato), `skipped` (hech narsa yozilmagan). */
export function gapHolatlari(soni, natijalar, korildi, tekshirilgan) {
  return Array.from({ length: soni }, (_, i) => {
    if (natijalar[i]) return "correct";
    if (korildi.has(i)) return "revealed";
    if (tekshirilgan.has(i)) return "wrong";
    return "skipped";
  });
}

/** Listening trainer (2026-11-12, TZ 712) — diktant: gap ovoz bilan
 * o'qiladi, talaba eshitganini yozadi va tekshiradi.
 *
 * Matn-TZ 901: talaba darsni «Darsni tugatish» bilan yakunlasa natijasi (javob ko'rsatilmasdan
 * to'g'ri yozilgan gaplar / jami, Matn-TZ 943) saqlanadi va «O'zlashtirish matritsasi»da, dars darajaga
 * biriktirilgan bo'lsa, o'z ustunida ko'rinadi. `?toplam=...&n=...` havolasi darsni darhol ochadi.
 *
 * Manbalar («Diktant» 2026-12-17 da, TZ 871, olib tashlangan):
 *   * «Short Stories» — `listeningShortStories.js` (dinamik yuklanadi),
 *     haqiqiy audio: dars audiosi bir marta olinadi va har qism o'z
 *     `bosh`…`oxir` oralig'ida chalinadi. Audio yuklanmasa — brauzer ovozi.
 *   * 2026-12-16: «Conversations», «Spelling names», «Numbers» —
 *     `listeningToplamlar.js`, Short Stories bilan bir xil sxema. Ismlar va
 *     raqamlarda javob butun satr bo'lib tekshiriladi (`ixchamTekshir`),
 *     audio bo'lmasa brauzer ovozi o'qimaydi.
 * Dars oynasi (`DarsOynasi`) hamma manbaga umumiy. */
export default function ListeningTrainer() {
  const { t } = useI18n();
  // Audiolarni saqlash/yuklash bo'limi — faqat owner (Ko'rish rejimida `is_owner` yolg'on,
  // so'rov ham ketmaydi). Dars ochilganda o'chirilmaydi, faqat yashiriladi: ikkala
  // ko'rinishda ham Fragment'ning birinchi bolasi, shuning uchun holati va jarayoni saqlanadi.
  const { profil } = useProfil();
  const audioBoshqaruvi = (yashirin) => profil?.is_owner && <ListeningAudiolari yashirin={yashirin} />;
  const ovozBor = typeof window !== "undefined" && "speechSynthesis" in window;
  // Matn-TZ 901: matritsadan kelgan havola (`?toplam=...&n=...`) — shu dars to'g'ridan-to'g'ri ochiladi.
  const [searchParams, setSearchParams] = useSearchParams();
  const [havola, setHavola] = useState(() => {
    const m = manbaKaliti(searchParams.get("toplam"));
    const n = Number(searchParams.get("n"));
    return MANBALAR.some(([k]) => k === m) && Number.isInteger(n) && n > 0 ? { manba: m, n } : null;
  });
  const [manba, setManba] = useState(havola?.manba ?? "ss");
  // Talaba darsni tugatganda natija saqlanadi (Matn-TZ 901); boshqa rollar uchun — yo'q.
  const talabami = profil?.role === "student" && !profil?.is_owner;
  const [saqlanganNatija, setSaqlanganNatija] = useState(null);
  // Darajaga biriktirish (owner/admin) va biriktirilganlar ro'yxati (xodimlarga ko'rinadi).
  const [vazifalar, setVazifalar] = useState(null);
  const xodimmi = profil?.is_owner || ["admin", "teacher", "head_teacher"].includes(profil?.role);
  useEffect(() => {
    if (!xodimmi) return undefined;
    let bekor = false;
    api("/api/listening-vazifalar/")
      .then((d) => !bekor && setVazifalar(d))
      .catch(() => {});
    return () => {
      bekor = true;
    };
  }, [xodimmi]);
  const [dars, setDars] = useState(null);
  const [tezlik, setTezlik] = useState(1);
  const [ovozlar, setOvozlar] = useState([]);
  // Audioli to'plamlar (Short Stories va boshqalar): har birining moduli
  // (ro'yxat + yuklovchilar) birinchi tanlovda bir marta olinadi.
  const [toplamlar, setToplamlar] = useState({});
  const [tXato, setTXato] = useState(false);
  const [tDaraja, setTDaraja] = useState(null);
  const [tOchiqBolim, setTOchiqBolim] = useState(null);
  const [tOchilmoqda, setTOchilmoqda] = useState(null);
  const ochishRef = useRef(0);

  // Brauzer ovozlar ro'yxatini kech yuklaydi (Chrome) — tayyor bo'lganda olamiz.
  useEffect(() => {
    if (!ovozBor) return undefined;
    const ol = () => setOvozlar(window.speechSynthesis.getVoices());
    ol();
    window.speechSynthesis.addEventListener("voiceschanged", ol);
    return () => {
      window.speechSynthesis.removeEventListener("voiceschanged", ol);
      window.speechSynthesis.cancel();
    };
  }, [ovozBor]);

  const toplam = toplamlar[manba];

  useEffect(() => {
    if (toplam) return undefined;
    let bekor = false;
    setTXato(false);
    const yukla =
      manba === "ss"
        ? import("../listeningShortStories").then((m) => ({
            ROYXAT: m.ROYXAT,
            darajalar: m.SS_DARAJALAR,
            darsniYukla: m.darsniYukla,
            audioYoli: m.audioYoli,
            tekshiruv: "soz",
            brauzerOvozi: true,
          }))
        : import("../listeningToplamlar").then((m) => m.toplamniYukla(manba));
    yukla
      .then((t) => !bekor && setToplamlar((eski) => ({ ...eski, [manba]: t })))
      .catch(() => !bekor && setTXato(true));
    return () => {
      bekor = true;
    };
  }, [manba, toplam]);

  function manbaniTanla(kalit) {
    setManba(kalit);
    setTDaraja(null);
    setTOchiqBolim(null);
    setTXato(false);
  }

  async function toplamDarsiniOch(yozuv) {
    const raqam = ++ochishRef.current;
    const t = toplam;
    setTOchilmoqda(yozuv.n);
    setTXato(false);
    try {
      const d = await t.darsniYukla(yozuv.n);
      if (raqam !== ochishRef.current) return;
      setSaqlanganNatija(null);
      setDars({
        kalit: `${manba}-${d.n}`,
        toplam: serverToplam(manba),
        n: d.n,
        nom: d.nom,
        sarlavha: `${d.daraja ? `${d.daraja} · ` : ""}${d.n}. ${d.nom}`,
        gaplar: d.qismlar.map((q) => q.matn),
        vaqtlar: d.qismlar.map((q) => ({ bosh: q.bosh, oxir: q.oxir })),
        audioYol: t.audioYoli(d.n),
        tekshiruv: t.tekshiruv,
        brauzerOvozi: t.brauzerOvozi,
      });
    } catch {
      if (raqam === ochishRef.current) setTXato(true);
    } finally {
      if (raqam === ochishRef.current) setTOchilmoqda(null);
    }
  }

  // Havoladagi dars to'plam ro'yxati yuklangach bir marta ochiladi, manzil esa tozalanadi.
  useEffect(() => {
    if (!havola || !toplam || havola.manba !== manba) return;
    setHavola(null);
    setSearchParams({}, { replace: true });
    toplamDarsiniOch({ n: havola.n });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [havola, toplam, manba]);

  if (dars) {
    return (<>
      {audioBoshqaruvi(true)}
      <DarsOynasi
        key={dars.kalit}
        dars={dars}
        ovozBor={ovozBor}
        ovozlar={ovozlar}
        tezlik={tezlik}
        setTezlik={setTezlik}
        onYop={() => setDars(null)}
        onNatija={
          talabami
            ? (gaplar, tugallangan) => {
                // Matn-TZ 964: har gap holati yuboriladi; ball (to'g'rilar soni) serverda ham sanaladi.
                const ball = gaplar.filter((h) => h === "correct").length;
                const jami = gaplar.length;
                setSaqlanganNatija({ ball, jami, holat: "saqlanmoqda" });
                api("/api/listening-natija/", {
                  method: "POST",
                  body: { toplam: dars.toplam, n: dars.n, ball, jami, gaplar, tugallangan },
                })
                  .then(() => setSaqlanganNatija({ ball, jami, holat: "saqlandi" }))
                  .catch(() => setSaqlanganNatija({ ball, jami, holat: "xato" }));
              }
            : null
        }
        biriktirish={
          vazifalar && <DarajagaBiriktirish dars={dars} malumot={vazifalar} setMalumot={setVazifalar} />
        }
      />
    </>);
  }

  return (<>
    {audioBoshqaruvi(false)}
    <div className="karta">
      <h3>🎧 {t("nav_listening_trainer")}</h3>
      <p className="izoh" style={{ marginTop: 0 }}>{t("listening_izoh")}</p>
      {saqlanganNatija && (
        <div
          className={saqlanganNatija.holat === "xato" ? "xato-xabar" : "izoh"}
          style={{ marginBottom: 10, fontWeight: 600 }}
        >
          {t(
            saqlanganNatija.holat === "xato"
              ? "listening_natija_xato"
              : saqlanganNatija.holat === "saqlandi"
                ? "listening_natija_saqlandi"
                : "listening_natija_saqlanmoqda",
          )
            .replace("{ball}", saqlanganNatija.ball)
            .replace("{jami}", saqlanganNatija.jami)}
        </div>
      )}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14 }}>
        {MANBALAR.map(([kalit, nom]) => (
          <button
            key={kalit}
            className={"tugma" + (manba === kalit ? "" : " ikkinchi")}
            onClick={() => manbaniTanla(kalit)}
          >
            {nom}
          </button>
        ))}
      </div>
      <ToplamRoyxati
        toplam={toplam}
        boshXabar={manba === "ss" ? t("listening_ss_bosh") : t("listening_toplam_bosh")}
        xato={tXato}
        daraja={tDaraja}
        setDaraja={(d) => {
          setTDaraja(d);
          setTOchiqBolim(null);
        }}
        ochiqBolim={tOchiqBolim}
        setOchiqBolim={setTOchiqBolim}
        ochilmoqda={tOchilmoqda}
        onOch={toplamDarsiniOch}
      />
    </div>
  </>);
}

/** Audioli to'plam ro'yxati: daraja filtri va yig'iladigan bo'limlar
 * (saytdagidek 20 tadan; 289 ta dars bitta uzun ro'yxat bo'lib ekranni
 * to'ldirmasligi uchun bir vaqtda faqat bitta bo'lim ochiq). Darajasi va
 * bo'limi yo'q to'plam (Spelling names, Numbers) — filtrsiz oddiy ro'yxat. */
function ToplamRoyxati({ toplam, boshXabar, xato, daraja, setDaraja, ochiqBolim, setOchiqBolim, ochilmoqda, onOch }) {
  const { t } = useI18n();
  if (!toplam) {
    return xato ? (
      <div className="xato-xabar">{t("listening_ss_xato")}</div>
    ) : (
      <p className="izoh">{t("yuklanmoqda")}</p>
    );
  }
  if (!toplam.ROYXAT.length) return <p className="izoh">{boshXabar}</p>;

  const darsTugmasi = (d) => (
    <button
      key={d.n}
      className="tugma ikkinchi"
      style={{ textAlign: "left" }}
      disabled={ochilmoqda !== null}
      onClick={() => onOch(d)}
    >
      {d.n}. {d.nom}{" "}
      <span className="izoh">
        ({d.qismlar_soni} {t("listening_gap")}
        {!daraja && d.daraja ? ` · ${d.daraja}` : ""})
        {ochilmoqda === d.n ? ` — ${t("yuklanmoqda")}` : ""}
      </span>
    </button>
  );

  if (toplam.ROYXAT.every((d) => d.bolim == null && d.daraja == null)) {
    return (
      <>
        {xato && <div className="xato-xabar" style={{ marginBottom: 10 }}>{t("listening_ss_xato")}</div>}
        <div style={{ display: "grid", gap: 8 }}>{toplam.ROYXAT.map(darsTugmasi)}</div>
      </>
    );
  }

  const korinadi = daraja ? toplam.ROYXAT.filter((d) => d.daraja === daraja) : toplam.ROYXAT;
  const bolimlar = [];
  for (const d of korinadi) {
    const kalit = d.bolim ?? "boshqa";
    let b = bolimlar.find((x) => x.kalit === kalit);
    if (!b) bolimlar.push((b = { kalit, darslar: [] }));
    b.darslar.push(d);
  }
  // Bo'limi noma'lum darslar ro'yxat oxirida.
  bolimlar.sort((a, b) => (a.kalit === "boshqa") - (b.kalit === "boshqa"));

  return (
    <>
      {xato && <div className="xato-xabar" style={{ marginBottom: 10 }}>{t("listening_ss_xato")}</div>}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14 }}>
        {[null, ...toplam.darajalar].map((d) => (
          <button
            key={d ?? "hammasi"}
            className={"tugma kichik" + (d === daraja ? "" : " ikkinchi")}
            onClick={() => setDaraja(d)}
          >
            {d ?? t("listening_hammasi")}
          </button>
        ))}
      </div>
      {!bolimlar.length && <p className="izoh">{t("listening_ss_daraja_bosh")}</p>}
      <div style={{ display: "grid", gap: 8 }}>
        {bolimlar.map((b) => {
          const ochiq = ochiqBolim === b.kalit;
          return (
            <div key={b.kalit}>
              <button
                className={"tugma" + (ochiq ? "" : " ikkinchi")}
                style={{ width: "100%", textAlign: "left" }}
                aria-expanded={ochiq}
                onClick={() => setOchiqBolim(ochiq ? null : b.kalit)}
              >
                {ochiq ? "▾" : "▸"}{" "}
                {b.kalit === "boshqa" ? t("listening_boshqa_bolim") : t("listening_bolim").replace("{n}", b.kalit)}{" "}
                <span className="izoh">({b.darslar.length})</span>
              </button>
              {ochiq && (
                <div style={{ display: "grid", gap: 8, marginTop: 8, paddingLeft: 12 }}>
                  {b.darslar.map(darsTugmasi)}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </>
  );
}

/** Bitta dars: eshitish, tezlik, yozish, tekshirish, ko'rsatish,
 * oldingi/keyingi, Enter / Ctrl. Ovoz manbai: `dars.audioYol` bo'lsa —
 * dars audiosining qism oralig'i, aks holda (yoki audio yuklanmasa) —
 * brauzer ovozi. */
function DarsOynasi({ dars, ovozBor, ovozlar, tezlik, setTezlik, onYop, onNatija, biriktirish }) {
  const { t } = useI18n();
  const [gapI, setGapI] = useState(0);
  // Matn-TZ 901: har gap to'g'ri yozildimi (javob ko'rsatilgandan keyingisi — yo'q). Dars oxirida «Darsni tugatish» bosilganda natija (to'g'ri gaplar / jami gaplar) saqlanadi.
  // Matn-TZ 943: gap «to'g'ri» — javob ko'rsatilmasdan OLDIN biror tekshiruvda xatosiz yozilgan
  // bo'lsa (avval faqat birinchi tekshiruv sanalardi: talaba xatosini tuzatib, gapni to'liq
  // to'g'ri yozsa ham 0% chiqardi). Yozilib, lekin «Tekshirish» bosilmay «Keyingi»/«Darsni
  // tugatish»ga o'tilgan gap ham avtomatik tekshiriladi (avval umuman xato sanalardi).
  const birinchiRef = useRef({});
  const korildiRef = useRef(new Set()); // javobi ko'rsatilgan gaplar
  const tekshirilganRef = useRef(new Set()); // Matn-TZ 964: kamida bir marta tekshirilgan gaplar
  // Matn-TZ 964: «Darsni tugatish» — natija har doim saqlanadi (hech narsa yozilmagan bo'lsa matritsada
  // «bo'sh · 0/15»). Dars o'rtasida «← Darslar» bilan chiqilsa — biror gap yozilgan/ko'rilgan bo'lsa
  // tugallanmagan urinish («jarayonda») saqlanadi.
  const tekshirildiRef = useRef(false);
  const [matn, setMatn] = useState("");
  const [natija, setNatija] = useState(null);
  const [ochildi, setOchildi] = useState(false);
  // Audio holati: null (audiosiz dars) | "yuklanmoqda" | "tayyor" | "xato".
  const [audioHolat, setAudioHolat] = useState(dars.audioYol ? "yuklanmoqda" : null);
  const inputRef = useRef(null);
  const audioRef = useRef(null);
  const oxirRef = useRef(null);
  const kuzatRef = useRef(0);

  const gap = dars.gaplar[gapI];
  const audioTayyor = audioHolat === "tayyor";
  // Ismlar va raqamlarda (dars.brauzerOvozi === false) audio bo'lmasa
  // brauzer ovozi ishlatilmaydi — «audio hali yuklanmagan» xabari chiqadi.
  const brauzerOvozi = !audioTayyor && audioHolat !== "yuklanmoqda" && dars.brauzerOvozi !== false;

  // Dars audiosi bir marta (auth sarlavhasi bilan) blob qilib olinadi.
  // Dars yopilganda / almashtirilganda: to'xtatiladi, object URL bo'shatiladi.
  useEffect(() => {
    if (!dars.audioYol) return undefined;
    let bekor = false;
    let url = null;
    let a = null;
    const toxtat = () => {
      if (oxirRef.current !== null && a && a.currentTime >= oxirRef.current) {
        a.pause();
        oxirRef.current = null;
      }
    };
    const xato = () => !bekor && setAudioHolat("xato");
    apiBlobUrl(dars.audioYol)
      .then((u) => {
        if (bekor) {
          URL.revokeObjectURL(u);
          return;
        }
        url = u;
        a = new Audio();
        a.preload = "auto";
        // rAF fon vkladkasida to'xtaydi — `timeupdate` (~250 ms) zaxira to'xtatuvchi.
        a.addEventListener("timeupdate", toxtat);
        a.addEventListener("error", xato);
        a.src = u;
        audioRef.current = a;
        setAudioHolat("tayyor");
      })
      .catch(xato);
    return () => {
      bekor = true;
      cancelAnimationFrame(kuzatRef.current);
      if (a) {
        a.pause();
        a.removeEventListener("timeupdate", toxtat);
        a.removeEventListener("error", xato);
        a.removeAttribute("src");
        a.load();
      }
      audioRef.current = null;
      if (url) URL.revokeObjectURL(url);
    };
  }, [dars.audioYol]);

  function brauzerdaOqi(s) {
    if (!ovozBor || !s) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(s);
    u.lang = "en-US";
    const ovoz =
      ovozlar.find((v) => v.lang === "en-US") || ovozlar.find((v) => v.lang?.startsWith("en"));
    if (ovoz) u.voice = ovoz;
    u.rate = tezlik;
    window.speechSynthesis.speak(u);
  }

  /** Qismni `bosh`dan chaladi va `oxir`da aniq to'xtatadi (har kadrda
   * tekshiriladi). Qayta bosilsa — yana boshidan. */
  function qismniChal(i) {
    const a = audioRef.current;
    const { bosh, oxir } = dars.vaqtlar[i];
    cancelAnimationFrame(kuzatRef.current);
    a.pause();
    oxirRef.current = oxir;
    a.currentTime = bosh;
    a.playbackRate = tezlik;
    const kuzat = () => {
      if (a.paused || oxirRef.current !== oxir) return;
      if (a.currentTime >= oxir) {
        a.pause();
        oxirRef.current = null;
        return;
      }
      kuzatRef.current = requestAnimationFrame(kuzat);
    };
    a.play()
      .then(() => {
        kuzatRef.current = requestAnimationFrame(kuzat);
      })
      .catch((e) => {
        // AbortError — chalish yangi bosish bilan to'xtatildi (normal holat).
        // Fayl dekodlanmasa — shu qismni brauzer ovozi o'qiydi.
        if (e?.name === "NotSupportedError" && audioRef.current === a) {
          setAudioHolat("xato");
          if (dars.brauzerOvozi !== false) brauzerdaOqi(dars.gaplar[i]);
        }
      });
  }

  function oqi(i = gapI) {
    if (audioTayyor) qismniChal(i);
    else if (brauzerOvozi && ovozBor && dars.gaplar[i]) brauzerdaOqi(dars.gaplar[i]);
    else return;
    inputRef.current?.focus();
  }

  function gapniTekshirVaYoz(i, yozilgan) {
    const n = dars.tekshiruv === "ixcham" ? ixchamTekshir(dars.gaplar[i], yozilgan) : gapniTekshir(dars.gaplar[i], yozilgan);
    tekshirildiRef.current = true;
    tekshirilganRef.current.add(i);
    gapNatijasiniYoz(birinchiRef.current, korildiRef.current, i, n.every((x) => x.mos));
    return n;
  }

  // Yozilgan, lekin tekshirilmagan javob gapdan chiqishda (Keyingi/Oldingi/Tugatish) hisobga olinadi.
  function tekshirilmaganiniYoz() {
    if (matn.trim() && !natija) gapniTekshirVaYoz(gapI, matn);
  }

  function gapgaOt(i) {
    tekshirilmaganiniYoz();
    setGapI(i);
    setMatn("");
    setNatija(null);
    setOchildi(false);
    oqi(i);
  }

  function tekshir() {
    if (!matn.trim()) return;
    setNatija(gapniTekshirVaYoz(gapI, matn));
  }

  function javobniKorsat() {
    korildiRef.current.add(gapI);
    if (!(gapI in birinchiRef.current)) birinchiRef.current[gapI] = false;
    setOchildi(true);
  }

  function holatlar() {
    return gapHolatlari(dars.gaplar.length, birinchiRef.current, korildiRef.current, tekshirilganRef.current);
  }

  function tugat() {
    tekshirilmaganiniYoz();
    if (onNatija) onNatija(holatlar(), true);
    onYop();
  }

  // Matn-TZ 964: dars o'rtasida chiqish — biror gap yozilgan yoki javobi ko'rilgan bo'lsa «jarayonda».
  function chiq() {
    tekshirilmaganiniYoz();
    if (onNatija && (tekshirildiRef.current || korildiRef.current.size)) onNatija(holatlar(), false);
    onYop();
  }

  const hammasiTogri = natija && natija.every((x) => x.mos);
  const oxirgiGap = gapI === dars.gaplar.length - 1;

  return (
    <div className="karta">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        <h3 style={{ margin: 0 }}>🎧 {dars.sarlavha}</h3>
        <button className="tugma ikkinchi kichik" onClick={chiq}>
          ← {t("listening_darslar")}
        </button>
      </div>
      <p className="izoh">
        {t("listening_gap_raqami")} {gapI + 1} / {dars.gaplar.length}
      </p>
      {audioHolat === "xato" &&
        (dars.brauzerOvozi === false ? (
          <div className="xato-xabar" style={{ marginBottom: 10 }}>{t("listening_audio_yoq")}</div>
        ) : (
          <p className="izoh" style={{ marginTop: 0 }}>{t("listening_audio_xato")}</p>
        ))}
      {brauzerOvozi && !ovozBor && (
        <div className="xato-xabar" style={{ marginBottom: 10 }}>{t("listening_ovoz_yoq")}</div>
      )}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", marginBottom: 10 }}>
        <button className="tugma" onClick={() => oqi()} disabled={!audioTayyor && !(brauzerOvozi && ovozBor)}>
          ▶ {t("listening_eshitish")}
        </button>
        <label className="izoh">{t("listening_tezlik")}:</label>
        <select value={tezlik} onChange={(e) => setTezlik(Number(e.target.value))}>
          {TEZLIKLAR.map((x) => (
            <option key={x} value={x}>{x}x</option>
          ))}
        </select>
        {audioHolat === "yuklanmoqda" && <span className="izoh">{t("audio_yuklanmoqda")}</span>}
      </div>
      <textarea
        {...IMLO_OFF}
        ref={inputRef}
        rows={2}
        maxLength={500}
        style={{ width: "100%" }}
        value={matn}
        onChange={(e) => {
          setMatn(e.target.value);
          setNatija(null);
        }}
        onKeyDown={(e) => {
          // Enter — tekshirish, Ctrl (yoki Cmd) — gapni qayta eshitish.
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            tekshir();
          } else if ((e.key === "Control" || e.key === "Meta") && !e.repeat) {
            // Bosib turilganda keydown takrorlanadi — har safar boshidan
            // o'qib, gap umuman eshitilmasdi.
            oqi();
          }
        }}
        placeholder={t("listening_yozing")}
      />
      <p className="izoh" style={{ marginTop: 4 }}>
        {t("listening_klavish")}
        {dars.tekshiruv === "ixcham" && <> {t("listening_ixcham_izoh")}</>}
      </p>
      {natija && (
        <div style={{ margin: "10px 0", fontSize: 18, lineHeight: 1.6 }}>
          {natija.map((x, i) => (
            <span
              key={i}
              style={{ color: x.mos ? "var(--yaxshi)" : "var(--xato)", marginRight: 6 }}
            >
              {x.ortiqcha ? <s>{x.soz}</s> : x.mos || ochildi ? x.soz : "*".repeat(Math.max(3, sozTozala(x.soz).length))}
            </span>
          ))}
          {hammasiTogri && <div style={{ color: "var(--yaxshi)", fontWeight: 700 }}>✓ {t("listening_togri")}</div>}
        </div>
      )}
      {ochildi && !natija && (
        <div style={{ margin: "10px 0", fontSize: 18 }}>{gap}</div>
      )}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 10 }}>
        <button className="tugma" disabled={!matn.trim()} onClick={tekshir}>
          {t("listening_tekshirish")}
        </button>
        <button className="tugma ikkinchi" onClick={javobniKorsat}>
          {t("listening_korsatish")}
        </button>
        <button className="tugma ikkinchi" disabled={gapI === 0} onClick={() => gapgaOt(gapI - 1)}>
          ← {t("listening_oldingi")}
        </button>
        {oxirgiGap ? (
          <button className="tugma ikkinchi" onClick={tugat}>
            ✓ {t("listening_tugatish")}
          </button>
        ) : (
          <button className="tugma ikkinchi" onClick={() => gapgaOt(gapI + 1)}>
            {t("listening_keyingi")} →
          </button>
        )}
      </div>
      {biriktirish}
    </div>
  );
}

/** Matn-TZ 901: ochiq darsni kurs darajasiga biriktirish (owner/admin) — biriktirilgan dars
 * shu darajadagi guruhlarning «O'zlashtirish matritsasi»da alohida ustun bo'ladi. O'qituvchi
 * faqat qaysi darajalarga biriktirilganini ko'radi. */
function DarajagaBiriktirish({ dars, malumot, setMalumot }) {
  const { t } = useI18n();
  const [tanlov, setTanlov] = useState("");
  const [band, setBand] = useState(false);
  const [xato, setXato] = useState(false);
  const shuDars = malumot.vazifalar.filter((v) => v.toplam === dars.toplam && v.n === dars.n);
  const nomi = (id) => malumot.darajalar.find((d) => d.id === id)?.nomi ?? `#${id}`;
  const bosh = malumot.darajalar.filter((d) => !shuDars.some((v) => v.daraja_id === d.id));

  async function bajar(amal) {
    setBand(true);
    setXato(false);
    try {
      await amal();
      setMalumot(await api("/api/listening-vazifalar/"));
    } catch {
      setXato(true);
    } finally {
      setBand(false);
    }
  }

  if (!malumot.biriktira_oladi && !shuDars.length) return null;
  return (
    <div style={{ marginTop: 16, paddingTop: 12, borderTop: "1px solid var(--chegara, #ddd)" }}>
      <p className="izoh" style={{ marginTop: 0 }}>
        <b>{t("listening_biriktirilgan")}:</b>{" "}
        {shuDars.length ? "" : t("listening_biriktirilmagan")}
      </p>
      {shuDars.length > 0 && (
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 8 }}>
          {shuDars.map((v) => (
            <span key={v.id} className="tugma ikkinchi kichik" style={{ cursor: "default" }}>
              {nomi(v.daraja_id)}
              {malumot.biriktira_oladi && (
                <button
                  type="button"
                  className="tugma kichik ikkinchi"
                  style={{ marginLeft: 6, padding: "0 6px" }}
                  disabled={band}
                  aria-label={t("listening_biriktirish_olib")}
                  title={t("listening_biriktirish_olib")}
                  onClick={() => bajar(() => api(`/api/listening-vazifalar/${v.id}/`, { method: "DELETE" }))}
                >
                  ✕
                </button>
              )}
            </span>
          ))}
        </div>
      )}
      {malumot.biriktira_oladi && bosh.length > 0 && (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <select value={tanlov} onChange={(e) => setTanlov(e.target.value)} disabled={band}>
            <option value="">{t("listening_daraja_tanlang")}</option>
            {bosh.map((d) => (
              <option key={d.id} value={d.id}>{d.nomi}</option>
            ))}
          </select>
          <button
            className="tugma kichik"
            disabled={!tanlov || band}
            onClick={() =>
              bajar(async () => {
                await api("/api/listening-vazifalar/", {
                  method: "POST",
                  body: { daraja_id: Number(tanlov), toplam: dars.toplam, n: dars.n, nomi: dars.nom },
                });
                setTanlov("");
              })
            }
          >
            {t("listening_biriktirish")}
          </button>
        </div>
      )}
      {xato && <div className="xato-xabar" style={{ marginTop: 8 }}>{t("listening_biriktirish_xato")}</div>}
    </div>
  );
}
