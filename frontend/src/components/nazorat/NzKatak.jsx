// Matritsa katagi mazmuni va o‘quvchi holati belgisi (TZ FT-2.3, FT-2.4, BR-4, BR-5, BR-7).
// Rang `holat` dan (server, 1-urinish bo‘yicha); rang yonida doim matn turadi (NFT-6).
import { useI18n } from "../../i18n";
import { bandMatn, foizMatn } from "./yordamchi";

/** Katak ichi: asosiy raqam — 1-urinish; qayta urinishdagi eng yaxshisi yuqori bo‘lsa «→ N%»
 * katakning o‘zida (BR-2.1). Ostida — Unit’da `bajarilgan/jami`, testda band va `×k`. */
export default function NzKatak({ katak, tur }) {
  const { t } = useI18n();
  if (!katak || katak.holat === "boshlanmagan") {
    return <span className="nz-k-asosiy">—</span>;
  }
  if (katak.holat === "bosh") {
    return <span className="nz-k-asosiy">{t("nazorat_katak_bosh")}</span>;
  }
  if (tur === "test") {
    const yaxshiroq = katak.eng_yaxshi != null && katak.foiz != null && katak.eng_yaxshi > katak.foiz;
    const ost = [
      katak.band != null ? bandMatn(katak.band) : null,
      katak.urinishlar > 1 ? `×${katak.urinishlar}` : null,
    ].filter(Boolean).join(" · ");
    return (
      <>
        <span className="nz-k-asosiy">
          {foizMatn(katak.foiz)}
          {yaxshiroq && (
            <span className="nz-k-strelka nz-k-strelka-ielts" title={t("nazorat_javob_korsatilgan")}>
              {" → "}{katak.eng_yaxshi}%<span className="nz-k-koz" aria-hidden="true">👁</span>
            </span>
          )}
        </span>
        {ost && <span className="nz-k-ost">{ost}</span>}
      </>
    );
  }
  const yaxshiroq = katak.eng_yaxshi != null && katak.togri != null && katak.eng_yaxshi > katak.togri;
  return (
    <>
      <span className="nz-k-asosiy">
        {foizMatn(katak.togri)}
        {yaxshiroq && <span className="nz-k-strelka">{" → "}{katak.eng_yaxshi}%</span>}
      </span>
      <span className="nz-k-ost">{katak.bajarilgan}/{katak.jami}</span>
    </>
  );
}

/** O‘quvchi holati (BR-7): Barqaror / E’tibor talab / Ma’lumot yo‘q, sabablar bilan. */
export function NzHolat({ holat, sabablar = [], sabablarBilan = false }) {
  const { t } = useI18n();
  return (
    <span className="nz-holat-blok">
      <span className={`nz-holat nz-holat-${holat}`}>{t(`nazorat_holat_${holat}`)}</span>
      {sabablarBilan && sabablar.length > 0 && (
        <span className="nz-sabablar">{sabablar.map((s) => t(`nazorat_sabab_${s}`)).join(", ")}</span>
      )}
    </span>
  );
}
