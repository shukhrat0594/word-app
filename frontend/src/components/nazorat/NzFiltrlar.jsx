// Global filtrlar (TZ FT-1.4): guruh, davr (tezkor tugmalar bilan), bo‘lim, holat, qidiruv.
// Qiymatlar URL’da saqlanadi — sahifa (pages/Nazorat.jsx) ularni o‘qiydi va yozadi.
import { useI18n } from "../../i18n";
import { HAMMASI, sanaTogrimi, tezkorDavrlar } from "./yordamchi";

const TEZKOR = [
  ["bugun", "nazorat_davr_bugun"],
  ["hafta", "nazorat_davr_hafta"],
  ["oy", "nazorat_davr_oy"],
  ["kun30", "nazorat_davr_30"],
];

export default function NzFiltrlar({ filtrlar, qiymat, qMatn, setQMatn, ozgartir, bugun }) {
  const { t } = useI18n();
  const davrlar = tezkorDavrlar(bugun);
  const sana = (kalit) => (e) => {
    if (sanaTogrimi(e.target.value)) ozgartir({ [kalit]: e.target.value });
  };
  return (
    <div className="karta nz-filtrlar">
      <div className="nz-filtr-qator">
        <label className="ht-filtr nz-filtr-guruh">
          <span>{t("nazorat_guruh")}</span>
          <select value={qiymat.guruhId} onChange={(e) => ozgartir({ guruh: e.target.value })}>
            {/* Matn-TZ 865: barcha guruhlar bo‘yicha umumiy ko‘rinish */}
            <option value={HAMMASI}>{t("nazorat_guruh_hammasi")}</option>
            {filtrlar.guruhlar.map((g) => (
              <option key={g.id} value={String(g.id)}>
                {g.nomi}
                {g.daraja ? ` · ${g.daraja.nomi}` : ""} ({g.talaba_soni})
              </option>
            ))}
          </select>
        </label>
        <label className="ht-filtr">
          <span>{t("nazorat_dan")}</span>
          <input type="date" value={qiymat.dan} max={bugun} onChange={sana("dan")} />
        </label>
        <label className="ht-filtr">
          <span>{t("nazorat_gacha")}</span>
          <input type="date" value={qiymat.gacha} max={bugun} onChange={sana("gacha")} />
        </label>
        <label className="ht-filtr">
          <span>{t("nazorat_bolim")}</span>
          <select value={qiymat.bolim} onChange={(e) => ozgartir({ bolim: e.target.value })}>
            {filtrlar.bolimlar.map((b) => (
              <option key={b} value={b}>{t(`nazorat_bolim_${b}`)}</option>
            ))}
          </select>
        </label>
        <label className="ht-filtr">
          <span>{t("nazorat_holat")}</span>
          <select
            value={qiymat.holat}
            disabled={qiymat.guruhId === HAMMASI}
            onChange={(e) => ozgartir({ holat: e.target.value })}
          >
            {filtrlar.holatlar.map((h) => (
              <option key={h} value={h}>{t(`nazorat_holat_${h}`)}</option>
            ))}
          </select>
        </label>
        <label className="ht-filtr ht-filtr-keng">
          <span>{t("nazorat_qidiruv")}</span>
          <input
            type="search"
            value={qMatn}
            placeholder={t("nazorat_qidiruv_izoh")}
            onChange={(e) => setQMatn(e.target.value)}
          />
        </label>
      </div>
      <div className="nz-tezkor" role="group" aria-label={t("nazorat_davr")}>
        {TEZKOR.map(([kalit, matn]) => {
          const d = davrlar[kalit];
          const aktiv = d.dan === qiymat.dan && d.gacha === qiymat.gacha;
          return (
            <button
              key={kalit}
              type="button"
              className={"nz-tezkor-tugma" + (aktiv ? " aktiv" : "")}
              aria-pressed={aktiv}
              onClick={() => ozgartir({ dan: d.dan, gacha: d.gacha })}
            >
              {t(matn)}
            </button>
          );
        })}
      </div>
    </div>
  );
}
