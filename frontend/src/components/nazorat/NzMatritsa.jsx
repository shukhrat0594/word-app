// O‘zlashtirish matritsasi (TZ FT-2.2 … FT-2.4, Matn-TZ 855): o‘quvchilar × Unit bo‘limlari
// (SB/WB, Vocabulary, Unit testi) / IELTS testi.
// Sarlavha qatori, «O‘quvchi», «Bajarildi» va «Jami» ustunlari yopishqoq; jadval faqat o‘z ichida aylanadi (FT-9.3).
// «Bajarildi» (Matn-TZ 883) — tanlangan bo‘lim filtriga qarab qamrov foizi (to‘lib boruvchi chiziq).
// Katak ustida (sichqoncha) yoki bosilganda (telefon) tooltip chiqadi; ism bosilsa — o‘quvchi kartasi.
// «Jami» sarlavhasi bosilsa — o‘quvchilar saralanadi (kamayish → o‘sish → asl tartib).
// Tepadagi bo‘lim filtri faqat ustunlarni yashiradi (so‘rov yubormaydi; «Jami» o‘zgarmaydi).
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import Avatar from "../Avatar";
import { useI18n } from "../../i18n";
import NzKatak, { NzHolat } from "./NzKatak";
import {
  bandMatn, foizMatn, katakKlassi, kunFarqi, ltManzil, testManzil, toldir, toshkentBugun, ustunFiltrlari, ustunHajmi,
  ustunKodi, ustunNomi,
} from "./yordamchi";

// Bo‘lim filtri (Matn-TZ 855 §4, 944): Kurs guruhida — SB/WB, Vocabulary, Unit testlari, Listening trainer;
// IELTS guruhida — Listening, Reading, Writing, Speaking, Listening Trainer (`yordamchi.ustunFiltrlari`).
// «Grammatika» bo‘limi olib tashlandi (Matn-TZ 937): natijalari saytda saqlanmaydi.

const boshmi = (katak) => !katak || katak.holat === "boshlanmagan";

/** Matn-TZ 901: Listening trainer vazifasining bo‘sh katagi bosilsa — vazifa ochiladi.
 * Matn-TZ 964: «jarayonda» va «bo‘sh tashlab ketilgan» katak bosilganda — tooltip (gap holatlari
 * soni), vazifa ochilmaydi (IELTS testining «bo‘sh» katagi bilan bir xil). */
function ltBoshmi(ustun, katak) {
  return ustun.tur === "lt" && boshmi(katak);
}

/** Matn-TZ 964: Listening trainer gap holatlari — «To‘g‘ri: 12 · Xato: 3 · Javob ko‘rilgan: 4 · O‘tkazilgan: 2». */
function ltSonlari(katak, t) {
  return [
    ["nazorat_tt_togri", katak.togri],
    ["nazorat_tt_xato", katak.xato],
    ["nazorat_tt_korilgan", katak.korilgan],
    ["nazorat_tt_otkazilgan", katak.otkazilgan],
  ].filter(([, v]) => v != null).map(([k, v]) => [t(k), v]);
}

/** Matn-TZ 944: IELTS testining bo‘sh katagi bosilsa — test «IELTS testlari»da ochiladi. */
function testBoshmi(ustun, katak) {
  return (ustun.tur === "test" || ustun.tur === "ws") && boshmi(katak);
}

/** Bo‘sh katak bosilganda ochiladigan manzil yoki null. */
function boshKatakManzili(ustun, katak) {
  if (ltBoshmi(ustun, katak)) return ltManzil(ustun);
  if (testBoshmi(ustun, katak)) return testManzil({ test: ustun.id.split(":")[1], bolim: ustun.bolim });
  return null;
}

function oxirgiMatn(sana, bugun, t) {
  if (!sana) return t("nazorat_natija_yoq");
  const farq = kunFarqi(sana, bugun);
  if (farq <= 0) return t("nazorat_bugun");
  return toldir(t("nazorat_kun_oldin"), { n: farq });
}

/** Matn-TZ 970: Vocabulary katagida qayta urinishdagi eng yaxshi natija 1-urinishdan yuqori. */
function vocabEngYaxshimi(katak) {
  return katak.eng_yaxshi != null && katak.foiz != null && katak.eng_yaxshi > katak.foiz
    && katak.eng_yaxshi_ball != null;
}

/** Matn-TZ 970: tooltipda ko‘ringan urinishlardagi (katakdagi, qayta urinishda 1-urinish ham) so‘zlar
 * soni hozirgi ro‘yxatdan farq qilsa — o‘sha son («eski ro‘yxat: 52 so‘z»), aks holda null.
 * Masalan, 1-urinish eski ro‘yxatda (0/52), eng yaxshisi yangisida (46/59) — izoh 0/52 ni tushuntiradi. */
function vocabEskiRoyxat(katak, ustun) {
  if (ustun.tur !== "vocab" || !katak || katak.holat === "boshlanmagan" || katak.sozlar == null) return null;
  const jamilar = vocabEngYaxshimi(katak) ? [katak.eng_yaxshi_jami, katak.jami] : [katak.jami];
  return jamilar.find((j) => j != null && j !== katak.sozlar) ?? null;
}

/** Tooltip qatorlari: 1-urinish, eng yaxshi, urinishlar, bo‘sh urinishlar (FT-2.4). */
function tavsif(katak, ustun, t) {
  const q = [];
  if (!katak || katak.holat === "boshlanmagan") {
    q.push([t("nazorat_holati"), t("nazorat_boshlanmagan")]);
    return q;
  }
  if (ustun.tur === "lt") {
    if (katak.jarayonda) {
      q.push([t("nazorat_holati"), t("nazorat_katak_jarayonda")]);
    } else if (katak.holat === "bosh") {
      q.push([t("nazorat_holati"), t("nazorat_afsona_bosh_lt")]);
    } else {
      q.push([t("nazorat_tt_birinchi"), foizMatn(katak.foiz)]);
      q.push([t("nazorat_tt_eng_yaxshi"), foizMatn(katak.eng_yaxshi)]);
      q.push([t("nazorat_tt_gaplar"), `${katak.ball}/${katak.jami}`]);
    }
    if (katak.xato != null) q.push(...ltSonlari(katak, t)); // Matn-TZ 964 (eski natijalarda yo‘q)
    q.push([t("nazorat_tt_urinishlar"), katak.urinishlar ?? 0]);
    return q;
  }
  if (ustun.tur === "ws") {
    q.push([t("nazorat_tt_birinchi"), `${t("nazorat_band")} ${bandMatn(katak.band)}`]);
    q.push([t("nazorat_tt_eng_yaxshi"), `${t("nazorat_band")} ${bandMatn(katak.eng_yaxshi_band)}`]);
    q.push([t("nazorat_tt_qismlar"), `${katak.bajarilgan}/${katak.jami}`]);
    q.push([t("nazorat_tt_urinishlar"), katak.urinishlar ?? 0]);
    return q;
  }
  if (ustun.tur === "test") {
    const band = (b) => (b != null ? ` · ${t("nazorat_band")} ${bandMatn(b)}` : "");
    q.push([t("nazorat_tt_birinchi"), `${foizMatn(katak.foiz)}${band(katak.band)}`]);
    q.push([t("nazorat_tt_eng_yaxshi"), `${foizMatn(katak.eng_yaxshi)}${band(katak.eng_yaxshi_band)}`]);
  } else if (ustun.tur === "vocab") {
    q.push([t("nazorat_tt_birinchi"), foizMatn(katak.foiz)]);
    q.push([t("nazorat_tt_eng_yaxshi"), foizMatn(katak.eng_yaxshi)]);
    // Matn-TZ 970: qayta urinishda — 1-urinish va eng yaxshi urinishdagi so‘zlar (0/52 → 49/52).
    const sozlar = vocabEngYaxshimi(katak)
      ? `${katak.ball}/${katak.jami} → ${katak.eng_yaxshi_ball}/${katak.eng_yaxshi_jami}`
      : `${katak.ball}/${katak.jami}`;
    q.push([t("nazorat_tt_sozlar"), sozlar]);
    q.push([t("nazorat_tt_urinishlar"), katak.urinishlar ?? 0]);
    return q;
  } else {
    q.push([t("nazorat_tt_birinchi"), foizMatn(katak.togri)]);
    q.push([t("nazorat_tt_eng_yaxshi"), foizMatn(katak.eng_yaxshi)]);
    q.push([t("nazorat_tt_bajarilgan"), `${katak.bajarilgan}/${katak.jami}`]);
  }
  q.push([t("nazorat_tt_urinishlar"), katak.urinishlar ?? 0]);
  q.push([t("nazorat_tt_bosh"), katak.bosh ?? 0]);
  return q;
}

function Tooltip({ tt, t }) {
  const kenglik = 240;
  const chap = Math.max(8, Math.min(tt.x - kenglik / 2, window.innerWidth - kenglik - 8));
  const pastga = tt.past + 190 < window.innerHeight;
  const uslub = pastga
    ? { left: chap, top: tt.past + 6, width: kenglik }
    : { left: chap, top: tt.tepa - 6, width: kenglik, transform: "translateY(-100%)" };
  const ielts = tt.ustun.tur === "test" && tt.katak?.eng_yaxshi > tt.katak?.foiz;
  const eski = vocabEskiRoyxat(tt.katak, tt.ustun);
  return (
    <div className="nz-tooltip" style={uslub} role="tooltip">
      <div className="nz-tooltip-sarlavha">{tt.ism} · {ustunNomi(tt.ustun, t)}</div>
      {tavsif(tt.katak, tt.ustun, t).map(([k, v]) => (
        <div key={k} className="nz-tooltip-qator"><span>{k}</span><b>{v}</b></div>
      ))}
      {ltBoshmi(tt.ustun, tt.katak) && <div className="nz-tooltip-izoh">🎧 {t("nazorat_lt_och")}</div>}
      {testBoshmi(tt.ustun, tt.katak) && <div className="nz-tooltip-izoh">📝 {t("nazorat_test_och")}</div>}
      {ielts && <div className="nz-tooltip-izoh">👁 {t("nazorat_javob_korsatilgan")}</div>}
      {eski != null && (
        <div className="nz-tooltip-izoh">
          📋 {toldir(t("nazorat_eski_royxat"), { n: eski })} · {toldir(t("nazorat_hozirgi_royxat"), { n: tt.katak.sozlar })}
        </div>
      )}
    </div>
  );
}

/** Matn-TZ 883, «Bajarildi» ustuni: ko‘rinib turgan ustunlardagi vazifalarning kamida 1 marta
 * bajarilgani (`jami_katagi` sanog‘i bilan bir xil): Unit / Unit testi — har mashq, Vocabulary va
 * IELTS testi — har ustun bitta vazifa. Ustun yo‘q bo‘lsa — null. Foiz pastga yaxlitlanadi:
 * 100% — faqat hammasi bajarilganda (200 tadan 199 tasi «100%» bo‘lib ko‘rinmasin). */
function qamrovHisobla(kataklar, ustunlar) {
  let bajarilgan = 0;
  let jami = 0;
  for (const u of ustunlar) {
    const k = kataklar?.[u.id];
    if (u.tur === "unit" || u.tur === "unit_test") {
      jami += k?.jami ?? u.elementlar ?? 0;
      bajarilgan += k?.bajarilgan ?? 0;
    } else {
      jami += 1;
      // Matn-TZ 964: Listening trainer «jarayonda» (tugallanmagan) dars bajarilgan sanalmaydi.
      if (k && k.holat !== "boshlanmagan" && k.holat !== "bosh" && !k.jarayonda) bajarilgan += 1;
    }
  }
  if (!jami) return null;
  return { bajarilgan, jami, foiz: Math.floor((100 * bajarilgan) / jami) };
}

/** Matn-TZ 970: chiziq rangi matritsa kataklari bilan bir tizimda — ≥70% yashil, 50–69% sariq,
 * <50% yumshoq qizil (#ef4444; avvalgi silliq o‘tishda past foiz to‘q jigarrang bo‘lib qolardi). */
function qamrovRang(foiz) {
  if (foiz >= 70) return "var(--yaxshi)";
  if (foiz >= 50) return "var(--ogoh)";
  return "#ef4444";
}

/** Katak ichida chapdan to‘lib boruvchi chiziq, o‘rtada foiz. */
function NzQamrov({ q, t }) {
  if (!q) return <span className="nz-qamrov nz-qamrov-yoq">—</span>;
  return (
    <span
      className="nz-qamrov"
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={q.foiz}
      aria-label={t("nazorat_ustun_qamrov")}
      title={`${q.bajarilgan}/${q.jami}`}
    >
      <span className="nz-qamrov-tola" style={{ width: `${q.foiz}%`, background: qamrovRang(q.foiz) }} />
      <span className="nz-qamrov-son">{q.foiz}%</span>
    </span>
  );
}

/** «Jami» bo‘yicha saralash: natijasi yo‘qlar doim oxirida, tenglikda asl tartib saqlanadi. */
function saralangan(talabalar, yonalish) {
  if (!yonalish) return talabalar;
  const k = yonalish === "osish" ? 1 : -1;
  return talabalar
    .map((tl, i) => [tl, i])
    .sort(([a, i], [b, j]) => {
      const fa = a.jami?.foiz;
      const fb = b.jami?.foiz;
      if (fa == null && fb == null) return i - j;
      if (fa == null) return 1;
      if (fb == null) return -1;
      return (fa - fb) * k || i - j;
    })
    .map(([tl]) => tl);
}

export default function NzMatritsa({ ustunlar, talabalar, onTalaba, rejim }) {
  const { t } = useI18n();
  const [tt, setTt] = useState(null);
  const [filtr, setFiltr] = useState("all");
  const [yonalish, setYonalish] = useState(null); // null | "kamayish" | "osish"
  const ishora = useRef("mouse");
  const navigate = useNavigate();
  const bugun = toshkentBugun();

  useEffect(() => {
    if (!tt) return undefined;
    const yop = () => setTt(null);
    const tashqi = (e) => {
      if (!e.target.closest?.(".nz-k")) setTt(null);
    };
    const esc = (e) => {
      if (e.key === "Escape") setTt(null);
    };
    window.addEventListener("scroll", yop, true);
    window.addEventListener("resize", yop);
    document.addEventListener("pointerdown", tashqi);
    document.addEventListener("keydown", esc);
    return () => {
      window.removeEventListener("scroll", yop, true);
      window.removeEventListener("resize", yop);
      document.removeEventListener("pointerdown", tashqi);
      document.removeEventListener("keydown", esc);
    };
  }, [tt]);

  function korsat(el, kalit, katak, ustun, ism) {
    const r = el.getBoundingClientRect();
    setTt({ kalit, katak, ustun, ism, x: r.left + r.width / 2, past: r.bottom, tepa: r.top });
  }

  // Bo‘lim filtri Kurs rejimida (Unit ustunlari), IELTS rejimida (test ustunlari) va CEFR guruhida
  // (Matn-TZ 945) ko‘rinadi.
  const filtrlar = ustunFiltrlari(ustunlar, rejim ? [rejim] : []);
  const tanlangan = (filtrlar && filtrlar.find((f) => f.kalit === filtr)) || null;
  const korinadigan = tanlangan?.mos ? ustunlar.filter(tanlangan.mos) : ustunlar;
  const qatorlar = saralangan(talabalar, yonalish);
  const saralashBelgisi = yonalish === "kamayish" ? " ▼" : yonalish === "osish" ? " ▲" : "";

  return (
    <>
      {filtrlar && (
        <div className="nz-uf" role="group" aria-label={t("nazorat_ustun_filtri")}>
          {filtrlar.map((f) => (
            <button
              key={f.kalit}
              type="button"
              className={"nz-tezkor-tugma" + ((tanlangan?.kalit ?? "all") === f.kalit ? " aktiv" : "")}
              aria-pressed={(tanlangan?.kalit ?? "all") === f.kalit}
              onClick={() => setFiltr(f.kalit)}
            >
              {f.nom ?? t(f.matn)}
            </button>
          ))}
        </div>
      )}
      {filtrlar && tanlangan?.kalit === "lt" && korinadigan.length === 0 && (
        <div className="nz-bosh-holat">{t("nazorat_lt_biriktirilmagan")}</div>
      )}
      {rejim === "cefr" && tanlangan?.mos && tanlangan.kalit !== "lt" && korinadigan.length === 0 && (
        <div className="nz-bosh-holat">{t("nazorat_bolim_vazifasiz")}</div>
      )}
      <div className="nz-matritsa-wrap">
        <table className="nz-matritsa">
          <thead>
            <tr>
              <th className="nz-ism-ustun" scope="col">{t("nazorat_ustun_oquvchi")}</th>
              {/* Matn-TZ 964: sarlavhada qaysi bo‘limga tegishli ekani — «Bajarildi» tanlangan filtr
                  bo‘yicha, «Jami» esa doim barcha bo‘limlar bo‘yicha. */}
              <th className="nz-qamrov-ustun" scope="col" title={t("nazorat_qamrov_izoh")}>
                <span className="nz-ustun-nom">{t("nazorat_ustun_qamrov")}</span>
                <span className="nz-ustun-ost nz-ustun-ost-qisqa">
                  {tanlangan ? (tanlangan.nom ?? t(tanlangan.matn)) : t("nazorat_uf_all")}
                </span>
              </th>
              <th
                className="nz-jami-ustun"
                scope="col"
                aria-sort={yonalish === "osish" ? "ascending" : yonalish === "kamayish" ? "descending" : "none"}
              >
                <button
                  type="button"
                  className="nz-saralash"
                  title={t("nazorat_jami_izoh")}
                  onClick={() => setYonalish((y) => (y === null ? "kamayish" : y === "kamayish" ? "osish" : null))}
                >
                  {t("nazorat_ustun_jami")}{saralashBelgisi}
                </button>
                <span className="nz-ustun-ost nz-ustun-ost-qisqa">{t("nazorat_jami_barcha")}</span>
              </th>
              {korinadigan.map((u) => (
                <th key={u.id} scope="col" className="nz-ustun" title={ustunNomi(u, t)}>
                  <span className="nz-ustun-nom">{ustunKodi(u, t)}</span>
                  <span className="nz-ustun-ost">{ustunHajmi(u, t)}</span>
                </th>
              ))}
              <th scope="col" className="nz-holat-ustun">{t("nazorat_ustun_holat")}</th>
            </tr>
          </thead>
          <tbody>
            {qatorlar.map((tl) => (
              <tr key={tl.id}>
                <th scope="row" className="nz-ism-ustun">
                  <button type="button" className="nz-ism" onClick={() => onTalaba(tl.id)}>
                    <span className="nz-avatar"><Avatar rasmUrl={tl.rasm_url} olcham={28} /></span>
                    <span className="nz-ism-matn">
                      <b>{tl.ism}</b>
                      <span className="nz-ism-ost">{oxirgiMatn(tl.oxirgi_natija, bugun, t)} · {tl.xp} XP</span>
                    </span>
                  </button>
                </th>
                <td className="nz-qamrov-ustun">
                  <NzQamrov q={qamrovHisobla(tl.kataklar, korinadigan)} t={t} />
                </td>
                <td className="nz-jami-ustun">
                  <span className="nz-jami-katak">
                    <span className="nz-k-asosiy">{foizMatn(tl.jami?.foiz)}</span>
                    <span className="nz-k-ost">{tl.jami ? `${tl.jami.bajarilgan}/${tl.jami.jami}` : ""}</span>
                  </span>
                </td>
                {korinadigan.map((u) => {
                  const katak = tl.kataklar[u.id];
                  const kalit = `${tl.id}:${u.id}`;
                  return (
                    <td key={u.id} className="nz-katak-td">
                      <button
                        type="button"
                        className={katakKlassi(katak)}
                        aria-label={`${tl.ism}, ${ustunNomi(u, t)}`}
                        aria-expanded={tt?.kalit === kalit}
                        onPointerDown={(e) => {
                          ishora.current = e.pointerType;
                        }}
                        onPointerEnter={(e) => {
                          if (e.pointerType === "mouse") korsat(e.currentTarget, kalit, katak, u, tl.ism);
                        }}
                        onPointerLeave={(e) => {
                          if (e.pointerType === "mouse") setTt(null);
                        }}
                        onClick={(e) => {
                          const manzil = boshKatakManzili(u, katak);
                          if (manzil) {
                            setTt(null);
                            navigate(manzil);
                          } else if (ishora.current !== "mouse" && tt?.kalit === kalit) setTt(null);
                          else korsat(e.currentTarget, kalit, katak, u, tl.ism);
                        }}
                      >
                        <NzKatak katak={katak} tur={u.tur} />
                      </button>
                    </td>
                  );
                })}
                <td className="nz-holat-ustun">
                  <NzHolat holat={tl.holat} sabablar={tl.sabablar} sabablarBilan />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {tt && <Tooltip tt={tt} t={t} />}
      </div>
    </>
  );
}
