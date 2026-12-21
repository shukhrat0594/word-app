// Matritsa katagi mazmuni va o‘quvchi holati belgisi (TZ FT-2.3, FT-2.4, BR-4, BR-5, BR-7).
// Rang `holat` dan (server, 1-urinish bo‘yicha); rang yonida doim matn turadi (NFT-6).
import { useI18n } from "../../i18n";
import { bandMatn, foizMatn, toldir } from "./yordamchi";

/** Katak ichi: asosiy raqam — 1-urinish; qayta urinishdagi eng yaxshisi yuqori bo‘lsa «→ N%»
 * katakning o‘zida (BR-2.1). Ostida — Unit’da `bajarilgan/jami`, testda band va `×k`,
 * Vocabulary’da to‘g‘ri so‘zlar (48/63).
 * Matn-TZ 855: qamrov < 50% («boshlangan») — yuqorida qamrov (1/15), pastida «o‘rtacha 100%»;
 * bo‘sh yuborilgan — «0%» va «bo‘sh · 1/13».
 * Matn-TZ 964 (Listening trainer): jarayonda — «3/21 · jarayonda», bo‘sh tashlab ketilgan —
 * «0% · bo‘sh · 0/15», javob ko‘p ko‘rilgan — «62% · 5 ko‘rilgan». */
export default function NzKatak({ katak, tur }) {
  const { t } = useI18n();
  const unitli = tur === "unit" || tur === "unit_test";
  if (!katak || katak.holat === "boshlanmagan") {
    return <span className="nz-k-asosiy">—</span>;
  }
  if (tur === "ws") {
    // Matn-TZ 944: IELTS Writing/Speaking testi — 1-tekshiruv bandi, ostida tekshirilgan qismlar.
    const yaxshiroq = katak.eng_yaxshi_band != null && katak.band != null && katak.eng_yaxshi_band > katak.band;
    const ost = [`${katak.bajarilgan}/${katak.jami}`, katak.urinishlar > 1 ? `×${katak.urinishlar}` : null]
      .filter(Boolean).join(" · ");
    return (
      <>
        <span className="nz-k-asosiy">
          {bandMatn(katak.band)}
          {yaxshiroq && <span className="nz-k-strelka">{" → "}{bandMatn(katak.eng_yaxshi_band)}</span>}
        </span>
        <span className="nz-k-ost">{ost}</span>
      </>
    );
  }
  if (katak.holat === "bosh") {
    return (
      <>
        <span className="nz-k-asosiy">0%</span>
        <span className="nz-k-ost">
          {t("nazorat_katak_bosh")}
          {unitli ? ` · ${katak.bosh_elementlar ?? 0}/${katak.jami}` : ""}
          {tur === "lt" && katak.jami ? ` · 0/${katak.jami}` : ""}
        </span>
      </>
    );
  }
  if (tur === "lt" && katak.jarayonda) {
    // Matn-TZ 964: dars o'rtasida chiqib ketilgan — yozilgan gaplar / jami, ostida «jarayonda».
    return (
      <>
        <span className="nz-k-asosiy">{katak.bajarilgan}/{katak.jami}</span>
        <span className="nz-k-ost">{t("nazorat_katak_jarayonda")}</span>
      </>
    );
  }
  if (katak.holat === "boshlangan") {
    return (
      <>
        <span className="nz-k-asosiy">{katak.bajarilgan}/{katak.jami}</span>
        <span className="nz-k-ost">{toldir(t("nazorat_ortacha_qisqa"), { f: foizMatn(katak.togri) })}</span>
      </>
    );
  }
  if (tur === "vocab" || tur === "lt") {
    const yaxshiroq = katak.eng_yaxshi != null && katak.foiz != null && katak.eng_yaxshi > katak.foiz;
    // Matn-TZ 970: Vocabulary qayta urinilgan bo‘lsa — ostida eng yaxshi urinishdagi so‘zlar (46/63).
    const sozlar = tur === "vocab" && yaxshiroq && katak.eng_yaxshi_ball != null
      ? `${katak.eng_yaxshi_ball}/${katak.eng_yaxshi_jami}`
      : `${katak.ball}/${katak.jami}`;
    return (
      <>
        <span className="nz-k-asosiy">
          {foizMatn(katak.foiz)}
          {yaxshiroq && <span className="nz-k-strelka">{" → "}{katak.eng_yaxshi}%</span>}
        </span>
        <span className="nz-k-ost">
          {/* Matn-TZ 964: javob ko'p ko'rilgan bo'lsa — «5 ko'rilgan» (ogohlantirish). */}
          {katak.korilgan_kop
            ? toldir(t("nazorat_katak_korilgan"), { n: katak.korilgan })
            : sozlar}
        </span>
      </>
    );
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
