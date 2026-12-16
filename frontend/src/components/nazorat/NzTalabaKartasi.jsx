// O‘quvchi kartasi — drawer (TZ FT-2.6), faqat o‘qish. Vazifalar va izohlar keyingi bosqichlarda.
// Kompyuterda o‘ng tomondan chiqadi, telefonda (<768px) — to‘liq ekran. Esc yoki fon bosilsa yopiladi.
import { useEffect, useRef, useState } from "react";
import Avatar from "../Avatar";
import XatolikHolati from "../XatolikHolati";
import { useI18n } from "../../i18n";
import NzKatak, { NzHolat } from "./NzKatak";
import {
  bandMatn, foizMatn, katakKlassi, sanaKorinishi, tarixNomi, toldir, useNzMalumot, vaqtKorinishi,
} from "./yordamchi";

const TARIX_QADAM = 50;

function natijaMatn(r, t) {
  if (r.band != null) return `${t("nazorat_band")} ${bandMatn(r.band)}`;
  if (r.ball == null || !r.jami) return "—";
  return `${r.ball}/${r.jami} · ${Math.round((r.ball * 100) / r.jami)}%`;
}

export default function NzTalabaKartasi({ guruhId, talabaId, dan, gacha, onYop, onTopilmadi }) {
  const { t } = useI18n();
  const yol = `/api/nazorat/guruhlar/${guruhId}/talabalar/${talabaId}/?dan=${dan}&gacha=${gacha}`;
  const h = useNzMalumot(yol);
  const d = h.malumot;
  const [tarixSoni, setTarixSoni] = useState(TARIX_QADAM);
  const yopishRef = useRef(null);

  useEffect(() => {
    if (h.xato?.status === 404) onTopilmadi();
  }, [h.xato, onTopilmadi]);

  useEffect(() => {
    yopishRef.current?.focus();
    const esc = (e) => {
      if (e.key === "Escape") onYop();
    };
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [onYop]);

  return (
    <div className="nz-drawer-fon" onClick={onYop}>
      <aside
        className="nz-drawer"
        role="dialog"
        aria-modal="true"
        aria-label={d?.talaba?.ism || t("nazorat_karta")}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="nz-drawer-bosh">
          {d && <Avatar rasmUrl={d.talaba.rasm_url} olcham={44} />}
          <div className="nz-drawer-nom">
            <h3>{d ? d.talaba.ism : t("nazorat_karta")}</h3>
            {d && (
              <div className="izoh">
                {d.guruh.nomi} · {d.talaba.xp} XP
              </div>
            )}
          </div>
          <button ref={yopishRef} type="button" className="nz-yopish" onClick={onYop} aria-label={t("nazorat_yopish")}>
            ✕
          </button>
        </div>

        {h.xato && h.xato.status !== 404 && (
          <XatolikHolati xabar={t("nazorat_xato")} qaytaUrin={h.qaytaYukla} tugma={t("nazorat_qayta")} />
        )}
        {!d && !h.xato && <div className="yuklanmoqda">{t("nazorat_yuklanmoqda")}</div>}

        {d && (
          <div className="nz-drawer-ichi" style={{ opacity: h.yuklanmoqda ? 0.6 : 1 }}>
            <div className="nz-drawer-statlar">
              <div className="stat">
                <div className="nom">{t("nazorat_karta_ortacha")}</div>
                <div className="qiymat">{foizMatn(d.statistika.ortacha)}</div>
              </div>
              <div className="stat">
                <div className="nom">{t("nazorat_karta_oxirgi")}</div>
                <div className="qiymat nz-qiymat-kichik">{sanaKorinishi(d.statistika.oxirgi_natija)}</div>
              </div>
              <div className="stat">
                <div className="nom">{t("nazorat_karta_bosh_boshlanmagan")}</div>
                <div className="qiymat">
                  {d.statistika.bosh} / {d.statistika.boshlanmagan ?? "—"}
                </div>
              </div>
            </div>
            <div className="izoh">
              {t("nazorat_karta_faollik")}: {vaqtKorinishi(d.statistika.oxirgi_faollik)} ·{" "}
              {t("nazorat_davr")}: {sanaKorinishi(d.davr.dan)} – {sanaKorinishi(d.davr.gacha)}
            </div>

            <div className="nz-drawer-blok">
              <NzHolat holat={d.holat} />
              {d.sabablar.length > 0 && (
                <ul className="nz-sabab-royxat">
                  {d.sabablar.map((s) => (
                    <li key={s}>{t(`nazorat_sabab_${s}_batafsil`)}</li>
                  ))}
                </ul>
              )}
            </div>

            {d.unitlar.length > 0 && (
              <div className="nz-drawer-blok">
                <h4>{t("nazorat_unitlar")}</h4>
                <p className="izoh">{t("nazorat_unit_qulfi_izoh")}</p>
                <ul className="nz-unit-royxat">
                  {d.unitlar.map((u) => (
                    <li key={u.id}>
                      <span className="nz-unit-nom">{u.nomi}</span>
                      <span className={`${katakKlassi(u)} nz-k-kichik`}>
                        <NzKatak katak={u} tur="unit" />
                      </span>
                      <span className={"nz-qulf" + (u.unit_qulfi_ochiq ? " ochiq" : "")}>
                        {u.unit_qulfi_ochiq ? `🔓 ${t("nazorat_unit_qulfi_ochiq")}` : `🔒 ${t("nazorat_unit_qulfi_yopiq")}`}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="nz-drawer-blok">
              <h4>{t("nazorat_tarix")}</h4>
              {d.tarix.length === 0 && <p className="izoh">{t("nazorat_tarix_yoq")}</p>}
              <ul className="nz-tarix">
                {d.tarix.slice(0, tarixSoni).map((r, i) => (
                  <li key={`${r.tur}-${r.sana}-${i}`}>
                    <span className={`nz-tur nz-tur-${r.tur}`}>{t(`nazorat_tur_${r.tur}`)}</span>
                    <span className="nz-tarix-nom">
                      {tarixNomi(r.nomi, t)}
                      <span className="izoh">
                        {" "}· {toldir(t("nazorat_urinish"), { n: r.urinish })}
                        {r.bosh && <span className="nz-bosh-teg">{t("nazorat_katak_bosh")}</span>}
                      </span>
                    </span>
                    <span className="nz-tarix-natija">{natijaMatn(r, t)}</span>
                    <span className="nz-tarix-sana izoh">{vaqtKorinishi(r.sana)}</span>
                  </li>
                ))}
              </ul>
              {d.tarix.length > tarixSoni && (
                <button type="button" className="tugma ikkinchi kichik" onClick={() => setTarixSoni((n) => n + TARIX_QADAM)}>
                  {t("nazorat_yana")} ({d.tarix.length - tarixSoni})
                </button>
              )}
            </div>
          </div>
        )}
      </aside>
    </div>
  );
}
