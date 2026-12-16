import { useEffect, useRef, useState } from "react";
import { api, apiFayluniYuklab, apiForm } from "../api";
import { useI18n } from "../i18n";

/**
 * Listening audiolari — «Saqlash» / «Yuklash» (2026-12-16, faqat owner;
 * backend: `exercises/listening_audio_boshqaruv.py`).
 *
 * Audiolarni R2 kalitlarisiz bir saytdan ikkinchisiga ko'chirish: lokal
 * saytda «Saqlash» to'plamni ZIP qilib kompyuterga oladi (katta to'plam
 * 40 MB lik qismlarga bo'linadi), asosiy saytda «Yuklash» o'sha ZIP'larni
 * qabul qiladi. Har so'rovda bitta ZIP yoki 10 tagacha MP3 yuboriladi —
 * so'rovlar qisqa qoladi (Railway proksisi 15 daqiqada uzadi), bitta
 * so'rov xatosi qolganini to'xtatmaydi.
 */

const NOMLAR = {
  "short-stories": "Short Stories",
  conversations: "Conversations",
  "spelling-names": "Spelling names",
  numbers: "Numbers",
};
const MP3_PAKET = 10;

/** [2, 4, 5, 6, 9] -> "2, 4–6, 9" */
function oraliqlar(sonlar) {
  const qismlar = [];
  for (let i = 0; i < sonlar.length; i++) {
    const bosh = sonlar[i];
    while (i + 1 < sonlar.length && sonlar[i + 1] === sonlar[i] + 1) i++;
    qismlar.push(bosh === sonlar[i] ? String(bosh) : `${bosh}–${sonlar[i]}`);
  }
  return qismlar.join(", ");
}

/** ZIP nomi qaysi to'plamniki (`short-stories-2.zip`, `numbers (1).zip`) — bilinmasa null. */
function zipToplami(nom) {
  const kichik = nom.toLowerCase();
  return Object.keys(NOMLAR).find((k) => kichik.startsWith(k)) || null;
}

const MB = (b) => (b / 1e6).toFixed(1);

export default function ListeningAudiolari() {
  const { t } = useI18n();
  const [holat, setHolat] = useState(null);
  const [xato, setXato] = useState("");
  const [xabar, setXabar] = useState("");
  const [band, setBand] = useState(null); // { toplam, turi, joriy, jami, nom }
  const [natija, setNatija] = useState(null); // { toplam, yuklandi, otkazildi, xato }
  const [almashtir, setAlmashtir] = useState(false);
  const inputlar = useRef({});

  function holatniYukla() {
    return api("/api/listening-audio/holat/")
      .then(setHolat)
      .catch((e) => setXato(e.data?.detail || e.message || t("xato_yuz_berdi")));
  }

  useEffect(() => {
    holatniYukla();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Jarayon ketayotganda sahifani yopish / yangilashdan ogohlantirish.
  useEffect(() => {
    if (!band) return undefined;
    const ogohlantir = (e) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", ogohlantir);
    return () => window.removeEventListener("beforeunload", ogohlantir);
  }, [band]);

  async function saqla(h) {
    setXato("");
    setXabar("");
    setNatija(null);
    const jami = h.qismlar.length;
    try {
      for (let i = 1; i <= jami; i++) {
        setBand({ toplam: h.toplam, turi: "saqlash", joriy: i, jami, nom: h.qismlar[i - 1].nom });
        await apiFayluniYuklab(`/api/listening-audio/${h.toplam}/saqlash/${i}/`);
      }
      setXabar(`${t("la_saqlandi")}: ${jami} ZIP${jami > 1 ? ` — ${t("la_kop_fayl")}` : ""}`);
    } catch (e) {
      setXato(e.data?.detail || e.message || t("xato_yuz_berdi"));
    } finally {
      setBand(null);
    }
  }

  async function yukla(toplam, tanlangan) {
    setXato("");
    setXabar("");
    setNatija(null);
    const fayllar = [...tanlangan];
    if (!fayllar.length) return;

    const yigindi = { toplam, yuklandi: [], otkazildi: [], xato: [] };
    const ziplar = [];
    const mp3lar = [];
    for (const f of fayllar) {
      const nom = f.name.toLowerCase();
      if (nom.endsWith(".zip")) {
        const boshqa = zipToplami(f.name);
        if (boshqa && boshqa !== toplam) {
          yigindi.xato.push({ fayl: f.name, sabab: t("la_boshqa_toplam").replace("{nom}", NOMLAR[boshqa]) });
        } else {
          ziplar.push(f);
        }
      } else if (nom.endsWith(".mp3")) {
        mp3lar.push(f);
      } else {
        yigindi.xato.push({ fayl: f.name, sabab: t("la_faqat_zip_mp3") });
      }
    }
    if (
      mp3lar.length &&
      !window.confirm(t("la_mp3_tasdiq").replace("{soni}", mp3lar.length).replace("{nom}", NOMLAR[toplam]))
    ) {
      mp3lar.length = 0;
    }

    const sorovlar = ziplar.map((f) => [f]);
    for (let i = 0; i < mp3lar.length; i += MP3_PAKET) sorovlar.push(mp3lar.slice(i, i + MP3_PAKET));

    try {
      for (let i = 0; i < sorovlar.length; i++) {
        const paket = sorovlar[i];
        setBand({
          toplam, turi: "yuklash", joriy: i + 1, jami: sorovlar.length,
          nom: paket.length === 1 ? paket[0].name : `${paket.length} MP3`,
        });
        const fd = new FormData();
        paket.forEach((f) => fd.append("fayllar", f));
        if (almashtir) fd.append("almashtirish", "1");
        try {
          const javob = await apiForm(`/api/listening-audio/${toplam}/yuklash/`, { formData: fd });
          yigindi.yuklandi.push(...javob.yuklandi);
          yigindi.otkazildi.push(...javob.otkazildi);
          yigindi.xato.push(...javob.xato);
        } catch (e) {
          // So'rov butunlay o'tmadi (tarmoq, 413, 500) — shu paketdagi har fayl xato, qolganlari davom etadi.
          const sabab = e.data?.detail || e.message || t("xato_yuz_berdi");
          paket.forEach((f) => yigindi.xato.push({ fayl: f.name, sabab }));
        }
      }
    } finally {
      setBand(null);
      setNatija(yigindi);
      holatniYukla();
    }
  }

  return (
    <div className="karta">
      <h3>{t("la_sarlavha")}</h3>
      <p className="izoh">{t("la_izoh")}</p>

      <label style={{ display: "flex", alignItems: "center", gap: 8, margin: "8px 0" }}>
        <input
          type="checkbox"
          checked={almashtir}
          onChange={(e) => setAlmashtir(e.target.checked)}
          disabled={!!band}
        />
        {t("la_almashtirish")}
      </label>

      {!holat && !xato && <div className="izoh">{t("yuklanmoqda")}</div>}

      {holat && (
        <div style={{ display: "grid", gap: 6 }}>
          {holat.map((h) => (
            <div
              key={h.toplam}
              style={{
                display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap",
                borderTop: "1px solid var(--chiziq)", paddingTop: 8,
              }}
            >
              <div style={{ flex: "1 1 220px", minWidth: 0 }}>
                <strong>{NOMLAR[h.toplam] || h.toplam}</strong>{" "}
                <span className="izoh">
                  {h.bor} / {h.jami} · {MB(h.hajm)} MB
                  {h.qismlar.length > 1 && ` · ${h.qismlar.length} ZIP`}
                </span>
                <div className="izoh" style={{ overflowWrap: "anywhere" }}>
                  {h.yetishmaydi.length
                    ? `${t("la_yetishmaydi")}: ${oraliqlar(h.yetishmaydi)}`
                    : `✓ ${t("la_hammasi_bor")}`}
                </div>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  type="button"
                  className="tugma ikkinchi kichik"
                  onClick={() => saqla(h)}
                  disabled={!!band || h.bor === 0}
                >
                  {t("la_saqlash")}
                </button>
                <button
                  type="button"
                  className="tugma kichik"
                  onClick={() => inputlar.current[h.toplam]?.click()}
                  disabled={!!band}
                >
                  {t("la_yuklash")}
                </button>
                <input
                  ref={(el) => { inputlar.current[h.toplam] = el; }}
                  type="file"
                  accept=".zip,.mp3"
                  multiple
                  hidden
                  onChange={(e) => {
                    const tanlangan = e.target.files;
                    yukla(h.toplam, tanlangan).finally(() => { e.target.value = ""; });
                  }}
                />
              </div>
            </div>
          ))}
        </div>
      )}

      {band && (
        <div className="izoh" style={{ marginTop: 10 }}>
          <strong>
            {band.turi === "saqlash" ? t("la_saqlanmoqda") : t("la_yuklanmoqda")}: {NOMLAR[band.toplam]} · {band.joriy} / {band.jami}
          </strong>
          <div style={{ overflowWrap: "anywhere" }}>{band.nom}</div>
          <div>⚠ {t("la_chiqmang")}</div>
        </div>
      )}

      {natija && (
        <div style={{ marginTop: 10, display: "grid", gap: 4 }}>
          <strong>{t("la_natija")}: {NOMLAR[natija.toplam]}</strong>
          <span className="izoh">
            {t("la_yuklandi")}: {natija.yuklandi.length} · {t("la_otkazildi")}: {natija.otkazildi.length} ·{" "}
            {t("la_xatolar")}: {natija.xato.length}
          </span>
          {natija.xato.length > 0 && (
            <ul style={{ margin: 0, paddingLeft: 18, maxHeight: 220, overflowY: "auto" }}>
              {natija.xato.map((x, i) => (
                <li key={i} className="xato-xabar" style={{ overflowWrap: "anywhere" }}>
                  {x.fayl}: {x.sabab}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {xato && <div className="xato-xabar" style={{ marginTop: 8 }}>{xato}</div>}
      {xabar && <div className="izoh" style={{ marginTop: 8 }}>{xabar}</div>}
    </div>
  );
}
