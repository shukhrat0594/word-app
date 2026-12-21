// Afsona (TZ FT-2.5): rang 1-urinish ma’nosini bildiradi, chegaralar 70/50 (BR-1).
// Matn-TZ 970: ixcham — «Belgilar (?)» tugmasi ostiga yig‘iladi (jadvalga ko‘proq joy qoladi).
import { useI18n } from "../../i18n";

const BANDLAR = [
  { klass: "nz-k nz-k-yashil", belgi: "70%", kalit: "nazorat_afsona_yashil" },
  { klass: "nz-k nz-k-sariq", belgi: "60%", kalit: "nazorat_afsona_sariq" },
  { klass: "nz-k nz-k-qizil", belgi: "40%", kalit: "nazorat_afsona_qizil" },
  { klass: "nz-k nz-k-qizil", belgi: "45% → 82%", kalit: "nazorat_afsona_strelka" },
  { klass: "nz-k nz-k-neytral", belgi: "→ 95% 👁", kalit: "nazorat_afsona_ielts", ielts: true },
  { klass: "nz-k nz-k-bosh", belgi: "0%", kalit: "nazorat_afsona_bosh" },
  { klass: "nz-k nz-k-boshlanmagan", belgi: "—", kalit: "nazorat_afsona_boshlanmagan" },
  { klass: "nz-k nz-k-sariq nz-k-chala", belgi: "7/10", kalit: "nazorat_afsona_chala" },
  { klass: "nz-k nz-k-boshlangan", belgi: "1/15", kalit: "nazorat_afsona_boshlangan" },
  // Matn-TZ 964: Listening trainer holatlari (970: «jarayonda» — «boshlangan» bilan bir xil och ko‘k,
  // «javob ko‘p ko‘rilgan» — binafsha punktir).
  { klass: "nz-k nz-k-boshlangan nz-k-chala nz-k-jarayonda", belgi: "3/21", kalit: "nazorat_afsona_jarayonda" },
  { klass: "nz-k nz-k-korilgan", belgiKalit: "nazorat_afsona_korilgan_belgi", kalit: "nazorat_afsona_korilgan" },
];

export default function NzAfsona() {
  const { t } = useI18n();
  return (
    <details className="nz-afsona-blok">
      <summary className="nz-afsona-tugma">{t("nazorat_afsona")} (?)</summary>
      <ul className="nz-afsona" aria-label={t("nazorat_afsona")}>
        {BANDLAR.map((b) => (
          <li key={b.kalit}>
            <span className={`${b.klass} nz-afsona-namuna${b.ielts ? " nz-afsona-ielts" : ""}`} aria-hidden="true">
              {b.belgiKalit ? t(b.belgiKalit) : b.belgi}
            </span>
            {t(b.kalit)}
          </li>
        ))}
      </ul>
    </details>
  );
}
