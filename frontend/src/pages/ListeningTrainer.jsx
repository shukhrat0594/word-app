import { useEffect, useRef, useState } from "react";
import { apiBlobUrl } from "../api";
import { useI18n } from "../i18n";
import { IMLO_OFF } from "../imlo";
import { DARAJALAR } from "../listeningMatnlar";

const TEZLIKLAR = [0.7, 0.85, 1];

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

/** Listening trainer (2026-11-12, TZ 712) — diktant: gap ovoz bilan
 * o'qiladi, talaba eshitganini yozadi va tekshiradi. Natija saqlanmaydi.
 *
 * Ikki manba (2026-12-14):
 *   * «Diktant» — `listeningMatnlar.js`dagi darslar, ovozni brauzer o'qiydi
 *     (speechSynthesis), backend so'rovi yo'q;
 *   * «Short Stories» — `listeningShortStories.js` (dinamik yuklanadi),
 *     haqiqiy audio: dars audiosi bir marta olinadi va har qism o'z
 *     `bosh`…`oxir` oralig'ida chalinadi. Audio yuklanmasa — brauzer ovozi.
 * Dars oynasi (`DarsOynasi`) va tekshirish (`gapniTekshir`) ikkalasiga umumiy. */
export default function ListeningTrainer() {
  const { t } = useI18n();
  const ovozBor = typeof window !== "undefined" && "speechSynthesis" in window;
  const [manba, setManba] = useState("diktant");
  const [darajaI, setDarajaI] = useState(0);
  const [dars, setDars] = useState(null);
  const [tezlik, setTezlik] = useState(0.85);
  const [ovozlar, setOvozlar] = useState([]);
  // Short Stories: modul (ro'yxat + yuklovchilar) birinchi tanlovda bir marta olinadi.
  const [ss, setSs] = useState(null);
  const [ssXato, setSsXato] = useState(false);
  const [ssDaraja, setSsDaraja] = useState(null);
  const [ssOchiqBolim, setSsOchiqBolim] = useState(null);
  const [ssOchilmoqda, setSsOchilmoqda] = useState(null);
  const ochishRef = useRef(0);

  const daraja = DARAJALAR[darajaI];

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

  useEffect(() => {
    if (manba !== "ss" || ss) return undefined;
    let bekor = false;
    setSsXato(false);
    import("../listeningShortStories")
      .then((m) => !bekor && setSs(m))
      .catch(() => !bekor && setSsXato(true));
    return () => {
      bekor = true;
    };
  }, [manba, ss]);

  function diktantniOch(i) {
    const d = daraja.darslar[i];
    setDars({ kalit: `d-${daraja.kalit}-${i}`, sarlavha: `${daraja.kalit} · ${d.nom}`, gaplar: d.gaplar });
  }

  async function ssDarsniOch(yozuv) {
    const raqam = ++ochishRef.current;
    setSsOchilmoqda(yozuv.n);
    setSsXato(false);
    try {
      const d = await ss.darsniYukla(yozuv.n);
      if (raqam !== ochishRef.current) return;
      setDars({
        kalit: `ss-${d.n}`,
        sarlavha: `${d.daraja ? `${d.daraja} · ` : ""}${d.n}. ${d.nom}`,
        gaplar: d.qismlar.map((q) => q.matn),
        vaqtlar: d.qismlar.map((q) => ({ bosh: q.bosh, oxir: q.oxir })),
        audioYol: ss.audioYoli(d.n),
      });
    } catch {
      if (raqam === ochishRef.current) setSsXato(true);
    } finally {
      if (raqam === ochishRef.current) setSsOchilmoqda(null);
    }
  }

  if (dars) {
    return (
      <DarsOynasi
        key={dars.kalit}
        dars={dars}
        ovozBor={ovozBor}
        ovozlar={ovozlar}
        tezlik={tezlik}
        setTezlik={setTezlik}
        onYop={() => setDars(null)}
      />
    );
  }

  return (
    <div className="karta">
      <h3>🎧 {t("nav_listening_trainer")}</h3>
      <p className="izoh" style={{ marginTop: 0 }}>{t("listening_izoh")}</p>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14 }}>
        {[["diktant", t("listening_manba_diktant")], ["ss", "Short Stories"]].map(([kalit, nom]) => (
          <button
            key={kalit}
            className={"tugma" + (manba === kalit ? "" : " ikkinchi")}
            onClick={() => setManba(kalit)}
          >
            {nom}
          </button>
        ))}
      </div>
      {manba === "diktant" ? (
        <>
          {!ovozBor && <div className="xato-xabar" style={{ marginBottom: 10 }}>{t("listening_ovoz_yoq")}</div>}
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14 }}>
            {DARAJALAR.map((d, i) => (
              <button
                key={d.kalit}
                className={"tugma kichik" + (i === darajaI ? "" : " ikkinchi")}
                onClick={() => setDarajaI(i)}
              >
                {d.nom}
              </button>
            ))}
          </div>
          <div style={{ display: "grid", gap: 8 }}>
            {daraja.darslar.map((d, i) => (
              <button
                key={d.nom}
                className="tugma ikkinchi"
                style={{ textAlign: "left" }}
                onClick={() => diktantniOch(i)}
              >
                {i + 1}. {d.nom} <span className="izoh">({d.gaplar.length} {t("listening_gap")})</span>
              </button>
            ))}
          </div>
        </>
      ) : (
        <ShortStoriesRoyxati
          ss={ss}
          xato={ssXato}
          daraja={ssDaraja}
          setDaraja={(d) => {
            setSsDaraja(d);
            setSsOchiqBolim(null);
          }}
          ochiqBolim={ssOchiqBolim}
          setOchiqBolim={setSsOchiqBolim}
          ochilmoqda={ssOchilmoqda}
          onOch={ssDarsniOch}
        />
      )}
    </div>
  );
}

/** Short Stories ro'yxati: daraja filtri va yig'iladigan bo'limlar
 * (saytdagidek 20 tadan; 289 ta dars bitta uzun ro'yxat bo'lib ekranni
 * to'ldirmasligi uchun bir vaqtda faqat bitta bo'lim ochiq). */
function ShortStoriesRoyxati({ ss, xato, daraja, setDaraja, ochiqBolim, setOchiqBolim, ochilmoqda, onOch }) {
  const { t } = useI18n();
  if (!ss) {
    return xato ? (
      <div className="xato-xabar">{t("listening_ss_xato")}</div>
    ) : (
      <p className="izoh">{t("yuklanmoqda")}</p>
    );
  }
  if (!ss.ROYXAT.length) return <p className="izoh">{t("listening_ss_bosh")}</p>;

  const korinadi = daraja ? ss.ROYXAT.filter((d) => d.daraja === daraja) : ss.ROYXAT;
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
        {[null, ...ss.SS_DARAJALAR].map((d) => (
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
                  {b.darslar.map((d) => (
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
                  ))}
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
function DarsOynasi({ dars, ovozBor, ovozlar, tezlik, setTezlik, onYop }) {
  const { t } = useI18n();
  const [gapI, setGapI] = useState(0);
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
  const brauzerOvozi = !audioTayyor && audioHolat !== "yuklanmoqda";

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
          brauzerdaOqi(dars.gaplar[i]);
        }
      });
  }

  function oqi(i = gapI) {
    if (audioTayyor) qismniChal(i);
    else if (brauzerOvozi && ovozBor && dars.gaplar[i]) brauzerdaOqi(dars.gaplar[i]);
    else return;
    inputRef.current?.focus();
  }

  function gapgaOt(i) {
    setGapI(i);
    setMatn("");
    setNatija(null);
    setOchildi(false);
    oqi(i);
  }

  function tekshir() {
    if (!matn.trim()) return;
    setNatija(gapniTekshir(gap, matn));
  }

  const hammasiTogri = natija && natija.every((x) => x.mos);
  const oxirgiGap = gapI === dars.gaplar.length - 1;

  return (
    <div className="karta">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        <h3 style={{ margin: 0 }}>🎧 {dars.sarlavha}</h3>
        <button className="tugma ikkinchi kichik" onClick={onYop}>
          ← {t("listening_darslar")}
        </button>
      </div>
      <p className="izoh">
        {t("listening_gap_raqami")} {gapI + 1} / {dars.gaplar.length}
      </p>
      {audioHolat === "xato" && (
        <p className="izoh" style={{ marginTop: 0 }}>{t("listening_audio_xato")}</p>
      )}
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
      <p className="izoh" style={{ marginTop: 4 }}>{t("listening_klavish")}</p>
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
        <button className="tugma ikkinchi" onClick={() => setOchildi(true)}>
          {t("listening_korsatish")}
        </button>
        <button className="tugma ikkinchi" disabled={gapI === 0} onClick={() => gapgaOt(gapI - 1)}>
          ← {t("listening_oldingi")}
        </button>
        {oxirgiGap ? (
          <button className="tugma ikkinchi" onClick={onYop}>
            ✓ {t("listening_tugatish")}
          </button>
        ) : (
          <button className="tugma ikkinchi" onClick={() => gapgaOt(gapI + 1)}>
            {t("listening_keyingi")} →
          </button>
        )}
      </div>
    </div>
  );
}
