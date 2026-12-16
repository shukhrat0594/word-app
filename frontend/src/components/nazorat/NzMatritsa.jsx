// O‘zlashtirish matritsasi (TZ FT-2.2 … FT-2.4): o‘quvchilar × Unit / Unit testi / IELTS testi.
// Ism ustuni va sarlavha qatori yopishqoq; jadval faqat o‘z ichida aylanadi (FT-9.3).
// Katak ustida (sichqoncha) yoki bosilganda (telefon) tooltip chiqadi; ism bosilsa — o‘quvchi kartasi.
import { useEffect, useRef, useState } from "react";
import Avatar from "../Avatar";
import { useI18n } from "../../i18n";
import NzKatak, { NzHolat } from "./NzKatak";
import { bandMatn, foizMatn, katakKlassi, kunFarqi, toldir, toshkentBugun, ustunNomi } from "./yordamchi";

function oxirgiMatn(sana, bugun, t) {
  if (!sana) return t("nazorat_natija_yoq");
  const farq = kunFarqi(sana, bugun);
  if (farq <= 0) return t("nazorat_bugun");
  return toldir(t("nazorat_kun_oldin"), { n: farq });
}

/** Tooltip qatorlari: 1-urinish, eng yaxshi, urinishlar, bo‘sh urinishlar (FT-2.4). */
function tavsif(katak, ustun, t) {
  const q = [];
  if (!katak || katak.holat === "boshlanmagan") {
    q.push([t("nazorat_holati"), t("nazorat_boshlanmagan")]);
    return q;
  }
  if (ustun.tur === "test") {
    const band = (b) => (b != null ? ` · ${t("nazorat_band")} ${bandMatn(b)}` : "");
    q.push([t("nazorat_tt_birinchi"), `${foizMatn(katak.foiz)}${band(katak.band)}`]);
    q.push([t("nazorat_tt_eng_yaxshi"), `${foizMatn(katak.eng_yaxshi)}${band(katak.eng_yaxshi_band)}`]);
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
  return (
    <div className="nz-tooltip" style={uslub} role="tooltip">
      <div className="nz-tooltip-sarlavha">{tt.ism} · {ustunNomi(tt.ustun, t)}</div>
      {tavsif(tt.katak, tt.ustun, t).map(([k, v]) => (
        <div key={k} className="nz-tooltip-qator"><span>{k}</span><b>{v}</b></div>
      ))}
      {ielts && <div className="nz-tooltip-izoh">👁 {t("nazorat_javob_korsatilgan")}</div>}
    </div>
  );
}

export default function NzMatritsa({ ustunlar, talabalar, onTalaba }) {
  const { t } = useI18n();
  const [tt, setTt] = useState(null);
  const ishora = useRef("mouse");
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

  return (
    <div className="nz-matritsa-wrap">
      <table className="nz-matritsa">
        <thead>
          <tr>
            <th className="nz-ism-ustun" scope="col">{t("nazorat_ustun_oquvchi")}</th>
            {ustunlar.map((u) => (
              <th key={u.id} scope="col" className="nz-ustun" title={ustunNomi(u, t)}>
                <span className="nz-ustun-nom">{ustunNomi(u, t)}</span>
                <span className="nz-ustun-ost">
                  {u.tur === "test"
                    ? (u.bolim ? u.bolim.charAt(0).toUpperCase() + u.bolim.slice(1) : "")
                    : toldir(t("nazorat_mashq_soni"), { n: u.elementlar })}
                </span>
              </th>
            ))}
            <th scope="col" className="nz-holat-ustun">{t("nazorat_ustun_holat")}</th>
          </tr>
        </thead>
        <tbody>
          {talabalar.map((tl) => (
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
              {ustunlar.map((u) => {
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
                        if (ishora.current !== "mouse" && tt?.kalit === kalit) setTt(null);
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
  );
}
