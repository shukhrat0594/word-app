// KPI kartalari (TZ FT-2.1, BR-8). Hamma qiymat butun guruh bo‘yicha (holat filtri va qidiruvdan
// qat’i nazar) — serverda hisoblanadi. «Vazifa bajarilishi» vazifalar paydo bo‘lgach to‘ladi.
import { useI18n } from "../../i18n";
import { foizMatn, toldir } from "./yordamchi";

// Matn-TZ 865: `onEtibor` berilsa «E’tibor talab» kartasi tugma bo‘ladi (bosilganda ro‘yxat ochiladi).
export default function NzKpi({ kpi, onEtibor, etiborOchiq = false }) {
  const { t } = useI18n();
  const { faollik, ortacha, bajarilish, etibor } = kpi;
  const sabablar = Object.entries(etibor.sabablar || {})
    .filter(([, n]) => n > 0)
    .map(([s, n]) => `${t(`nazorat_sabab_${s}`)}: ${n}`);
  const etiborIchi = (
    <>
      <div className="nom">{t("nazorat_kpi_etibor")}</div>
      <div className="qiymat">
        {etibor.soni} <small>{t("nazorat_oquvchi")}</small>
      </div>
      <div className="izoh">{sabablar.length ? sabablar.join(" · ") : t("nazorat_sabab_yoq")}</div>
    </>
  );
  return (
    <div className="stat-qator nz-kpi">
      <div className="stat">
        <div className="nom">{t("nazorat_kpi_faollik")}</div>
        <div className="qiymat">
          {faollik.faol} / {faollik.jami} <small>{t("nazorat_oquvchi")}</small>
        </div>
        <div className="izoh">{foizMatn(faollik.foiz)} · {t("nazorat_kpi_faollik_izoh")}</div>
      </div>
      <div className="stat">
        <div className="nom">{t("nazorat_kpi_ortacha")}</div>
        <div className="qiymat">{foizMatn(ortacha.foiz)}</div>
        <div className="izoh">{toldir(t("nazorat_bosh_yuborilgan"), { n: ortacha.bosh_chiqarildi ?? 0 })}</div>
      </div>
      <div className="stat">
        <div className="nom">{t("nazorat_kpi_bajarilish")}</div>
        <div className="qiymat">{bajarilish ? foizMatn(bajarilish.foiz) : "—"}</div>
        <div className="izoh">
          {bajarilish ? t("nazorat_kpi_bajarilish_izoh") : t("nazorat_vazifa_yoq")}
        </div>
      </div>
      {onEtibor ? (
        <button
          type="button"
          className={"stat nz-kpi-tugma" + (etiborOchiq ? " aktiv" : "")}
          aria-expanded={etiborOchiq}
          title={t("nazorat_etibor_royxat_ochish")}
          onClick={onEtibor}
        >
          {etiborIchi}
        </button>
      ) : (
        <div className="stat">{etiborIchi}</div>
      )}
    </div>
  );
}
