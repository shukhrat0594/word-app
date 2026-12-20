// Matn-TZ 900: talaba bosh sahifasida «O‘zlashtirish matritsasi»ning faqat o‘ziga tegishli qatori
// (`GET /api/nazorat/mening-matritsam/`, har faol guruh — alohida jadval). Kataklar o‘qituvchi
// panelidagi bilan bir xil (`NzKatak`). Bajarilmagan vazifasi bor katak bosilsa — Kurslar
// sahifasida o‘sha vazifa ochiladi (`/kurslar?tugun=&mashq=`); qaytib kelganda sahifa qayta
// yuklanadi va natija katakda ko‘rinadi. Qulflangan Unit katagi bosilmaydi.
// Matn-TZ 931: tepada bo‘lim filtri (Hammasi, SB/WB, Vocabulary, Unit testlari, Listening trainer) —
// o‘qituvchi matritsasidagi kabi faqat ustunlarni yashiradi, so‘rov yubormaydi.
// Matn-TZ 944: IELTS guruhida — Cambridge / IELTS CDI full mock testlari va Listening trainer vazifalari;
// bo‘sh test katagi bosilsa test «IELTS testlari»da ochiladi (`/ielts-boshqarish?bolim=&test=`).
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useI18n } from "../../i18n";
import NzKatak from "./NzKatak";
import {
  foizMatn, katakKlassi, ltManzil, testManzil, ustunFiltrlari, ustunHajmi, ustunKodi, ustunNomi, useNzMalumot,
} from "./yordamchi";

function havolaYoli(h) {
  if (h.toplam) return ltManzil(h); // Matn-TZ 901: Listening trainer vazifasi
  if (h.test) return testManzil(h); // Matn-TZ 944: «IELTS testlari»dagi test
  return `/kurslar?tugun=${h.tugun}${h.mashq ? `&mashq=${h.mashq}` : ""}`;
}

function GuruhMatritsasi({ g, bittami, mos }) {
  const { t } = useI18n();
  const navigate = useNavigate();
  const ustunlar = mos ? g.ustunlar.filter(mos) : g.ustunlar;
  return (
    <>
      {!bittami && <div className="izoh" style={{ fontWeight: 600, margin: "8px 0 4px" }}>{g.guruh.nomi}</div>}
      {ustunlar.length === 0 ? <div className="nz-bosh-holat">{t("oz_matritsa_bolim_bosh")}</div> : (
      <div className="nz-matritsa-wrap">
        <table className="nz-matritsa">
          <thead>
            <tr>
              <th className="nz-jami-ustun" scope="col" title={t("nazorat_jami_izoh")}>
                {t("nazorat_ustun_jami")}
                {/* Matn-TZ 964: «Jami» — filtrdan qat’i nazar barcha bo‘limlar bo‘yicha. */}
                <span className="nz-ustun-ost nz-ustun-ost-qisqa">{t("nazorat_jami_barcha")}</span>
              </th>
              {ustunlar.map((u) => (
                <th key={u.id} scope="col" className="nz-ustun" title={ustunNomi(u, t)}>
                  <span className="nz-ustun-nom">{ustunKodi(u, t)}</span>
                  <span className="nz-ustun-ost">{ustunHajmi(u, t)}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <td className="nz-jami-ustun">
                <span className="nz-jami-katak">
                  <span className="nz-k-asosiy">{foizMatn(g.jami?.foiz)}</span>
                  <span className="nz-k-ost">{g.jami ? `${g.jami.bajarilgan}/${g.jami.jami}` : ""}</span>
                </span>
              </td>
              {ustunlar.map((u) => {
                const katak = g.kataklar[u.id];
                const nomi = ustunNomi(u, t);
                if (katak?.qulflangan) {
                  return (
                    <td key={u.id} className="nz-katak-td">
                      <span className={katakKlassi(katak)} title={`${nomi} — ${t("oz_matritsa_qulf")}`}>
                        <span className="nz-k-asosiy" aria-label={t("oz_matritsa_qulf")}>🔒</span>
                      </span>
                    </td>
                  );
                }
                const havola = katak?.havola;
                return (
                  <td key={u.id} className="nz-katak-td">
                    {havola ? (
                      <button
                        type="button"
                        className={`${katakKlassi(katak)} nz-k-havola`}
                        title={`${nomi} — ${t("oz_matritsa_ochish")}`}
                        aria-label={`${nomi}, ${t("oz_matritsa_ochish")}`}
                        onClick={() => navigate(havolaYoli(havola))}
                      >
                        <NzKatak katak={katak} tur={u.tur} />
                      </button>
                    ) : (
                      <span className={katakKlassi(katak)} title={nomi}>
                        <NzKatak katak={katak} tur={u.tur} />
                      </span>
                    )}
                  </td>
                );
              })}
            </tr>
          </tbody>
        </table>
      </div>
      )}
    </>
  );
}

export default function NzOzMatritsam() {
  const { t } = useI18n();
  const [filtr, setFiltr] = useState("all");
  const { malumot } = useNzMalumot("/api/nazorat/mening-matritsam/");
  const guruhlar = (malumot?.guruhlar || []).filter((g) => g.ustunlar.length > 0);
  // Guruhi yo‘q yoki ustunsiz talabaga blok ko‘rsatilmaydi (xato ham — bosh sahifaning qolgani ishlasin).
  if (!guruhlar.length) return null;
  // O‘qituvchi matritsasidagi kabi: Kurs guruhida SB/WB, Vocabulary, Unit testlari, Listening trainer;
  // IELTS guruhida (Matn-TZ 944) Listening, Reading, Writing, Speaking, Listening Trainer. Talaba ikkala
  // turdagi guruhda bo‘lsa — Kurs tugmalari (IELTS ustunlari «Hammasi»da ko‘rinadi). CEFR guruhida
  // (Matn-TZ 945) — IELTS’dagi tugmalar, L/R/W/S hozircha bo‘sh.
  const filtrlar = ustunFiltrlari(guruhlar.flatMap((g) => g.ustunlar), guruhlar.map((g) => g.guruh.rejim));
  const tanlangan = (filtrlar && filtrlar.find((f) => f.kalit === filtr)) || null;
  const faol = tanlangan?.kalit ?? "all";
  return (
    <div className="karta nz-oz">
      <h3>{t("nazorat_tab_matritsa")}</h3>
      {/* Matn-TZ 931: bo‘lim filtri — faqat ustunlarni yashiradi («Jami» o‘zgarmaydi). */}
      {filtrlar && (
        <div className="nz-uf" role="group" aria-label={t("nazorat_ustun_filtri")} style={{ margin: "4px 0 8px" }}>
          {filtrlar.map((f) => (
            <button
              key={f.kalit}
              type="button"
              className={"nz-tezkor-tugma" + (faol === f.kalit ? " aktiv" : "")}
              aria-pressed={faol === f.kalit}
              onClick={() => setFiltr(f.kalit)}
            >
              {f.nom ?? t(f.matn)}
            </button>
          ))}
        </div>
      )}
      <div className="izoh" style={{ marginBottom: 8 }}>{t("oz_matritsa_izoh")}</div>
      {guruhlar.map((g) => (
        <GuruhMatritsasi key={g.guruh.id} g={g} bittami={guruhlar.length === 1} mos={tanlangan?.mos} />
      ))}
    </div>
  );
}
