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
 *
 * «Hammasini yuklash» — hamma ZIP birdan tanlanadi, to'plamni server ZIP
 * ichidagi manifestdan oladi (fayl nomi o'zgargan bo'lishi mumkin). Fayl
 * nomidan to'plam aniqlansa va u to'plamda hamma audio bo'lsa, ZIP umuman
 * yuborilmaydi («Borini almashtirish» o'chiq bo'lsa).
 *
 * Joyi — Listening trainer sahifasi, faqat owner uchun render qilinadi.
 * Sukut bo'yicha yig'ilgan; holat birinchi ochilganda so'raladi. `yashirin`
 * (dars ochiq) — ko'rinmaydi, lekin komponent o'chirilmaydi; jarayon
 * ketayotgan bo'lsa u ko'rinib turadi va yig'ib bo'lmaydi.
 */

const NOMLAR = {
  "short-stories": "Short Stories",
  conversations: "Conversations",
  "spelling-names": "Spelling names",
  numbers: "Numbers",
};
const TARTIB = Object.keys(NOMLAR);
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
  return TARTIB.find((k) => kichik.startsWith(k)) || null;
}

const MB = (b) => (b / 1e6).toFixed(1);

/** Natija: { toplamlar: { <to'plam>: { yuklandi, otkazildi, xato, yuborilmagan } }, xato } */
function yangiNatija() {
  const natija = { toplamlar: {}, xato: [] };
  natija.tp = (k) =>
    (natija.toplamlar[k] ||= { yuklandi: [], otkazildi: [], xato: [], yuborilmagan: [] });
  return natija;
}

export default function ListeningAudiolari({ yashirin = false }) {
  const { t } = useI18n();
  const [ochiq, setOchiq] = useState(false);
  const [holat, setHolat] = useState(null);
  const [xato, setXato] = useState("");
  const [xabar, setXabar] = useState("");
  const [band, setBand] = useState(null); // { toplam?, turi, joriy, jami, nom }
  const [natija, setNatija] = useState(null);
  const [almashtir, setAlmashtir] = useState(false);
  const inputlar = useRef({});
  const hammasiInput = useRef(null);

  function holatniYukla() {
    return api("/api/listening-audio/holat/")
      .then(setHolat)
      .catch((e) => setXato(e.data?.detail || e.message || t("xato_yuz_berdi")));
  }

  // Holat birinchi ochilganda bir marta so'raladi (keyin yuklash/saqlashdan so'ng yangilanadi).
  const soralgan = useRef(false);
  useEffect(() => {
    if (!ochiq || soralgan.current) return;
    soralgan.current = true;
    holatniYukla();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ochiq]);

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

  function tozala() {
    setXato("");
    setXabar("");
    setNatija(null);
  }

  /** `qismlar` — [{ toplam, qism, nom }]: navbat bilan yuklab olinadi. */
  async function saqla(qismlar) {
    tozala();
    try {
      for (let i = 0; i < qismlar.length; i++) {
        const q = qismlar[i];
        setBand({ toplam: q.toplam, turi: "saqlash", joriy: i + 1, jami: qismlar.length, nom: q.nom });
        await apiFayluniYuklab(`/api/listening-audio/${q.toplam}/saqlash/${q.qism}/`);
      }
      const jami = qismlar.length;
      setXabar(`${t("la_saqlandi")}: ${jami} ZIP${jami > 1 ? ` — ${t("la_kop_fayl")}` : ""}`);
    } catch (e) {
      setXato(e.data?.detail || e.message || t("xato_yuz_berdi"));
    } finally {
      setBand(null);
    }
  }

  const toplamQismlari = (h) => h.qismlar.map((q, i) => ({ toplam: h.toplam, qism: i + 1, nom: q.nom }));

  /** So'rovlarni navbat bilan yuboradi; har so'rov natijasini `qosh` yig'adi. */
  async function yubor(yol, sorovlar, yig, qosh, toplam) {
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
          qosh(await apiForm(yol, { formData: fd }));
        } catch (e) {
          // So'rov butunlay o'tmadi (tarmoq, 413, 500) — shu paketdagi har fayl xato, qolganlari davom etadi.
          const sabab = e.data?.detail || e.message || t("xato_yuz_berdi");
          paket.forEach((f) => (toplam ? yig.tp(toplam).xato : yig.xato).push({ fayl: f.name, sabab }));
        }
      }
    } finally {
      setBand(null);
      setNatija(yig);
      holatniYukla();
    }
  }

  async function yukla(toplam, tanlangan) {
    tozala();
    const fayllar = [...tanlangan];
    if (!fayllar.length) return;

    const yig = yangiNatija();
    const bu = yig.tp(toplam);
    const ziplar = [];
    const mp3lar = [];
    for (const f of fayllar) {
      const nom = f.name.toLowerCase();
      if (nom.endsWith(".zip")) {
        const boshqa = zipToplami(f.name);
        if (boshqa && boshqa !== toplam) {
          bu.xato.push({ fayl: f.name, sabab: t("la_boshqa_toplam").replace("{nom}", NOMLAR[boshqa]) });
        } else {
          ziplar.push(f);
        }
      } else if (nom.endsWith(".mp3")) {
        mp3lar.push(f);
      } else {
        bu.xato.push({ fayl: f.name, sabab: t("la_faqat_zip_mp3") });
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

    await yubor(`/api/listening-audio/${toplam}/yuklash/`, sorovlar, yig, (j) => {
      bu.yuklandi.push(...j.yuklandi);
      bu.otkazildi.push(...j.otkazildi);
      bu.xato.push(...j.xato);
    }, toplam);
  }

  /** «Hammasini yuklash»: har so'rovda bitta ZIP, kichigi birinchi; to'plamni server manifestdan oladi. */
  async function hammasiniYukla(tanlangan) {
    tozala();
    const fayllar = [...tanlangan];
    if (!fayllar.length) return;

    const yig = yangiNatija();
    const toliq = new Set((holat || []).filter((h) => h.bor === h.jami).map((h) => h.toplam));
    const ziplar = [];
    for (const f of fayllar) {
      const nom = f.name.toLowerCase();
      if (!nom.endsWith(".zip")) {
        yig.xato.push({ fayl: f.name, sabab: nom.endsWith(".mp3") ? t("la_mp3_bu_yerda_emas") : t("la_faqat_zip") });
        continue;
      }
      const k = zipToplami(f.name);
      if (!almashtir && k && toliq.has(k)) {
        yig.tp(k).yuborilmagan.push(f.name); // to'plam to'liq — tarmoqqa chiqmaydi
      } else {
        ziplar.push(f);
      }
    }
    ziplar.sort((a, b) => a.size - b.size);

    await yubor("/api/listening-audio/yuklash/", ziplar.map((f) => [f]), yig, (j) => {
      for (const [k, v] of Object.entries(j.toplamlar)) {
        const tp = yig.tp(k);
        tp.yuklandi.push(...v.yuklandi);
        tp.otkazildi.push(...v.otkazildi);
        tp.xato.push(...v.xato);
      }
      yig.xato.push(...j.xato);
    });
  }

  const hammaQismlar = (holat || []).flatMap(toplamQismlari);

  // Jarayon ketayotganda bo'lim yashirilmaydi va yig'ilmaydi.
  const korinadi = ochiq || !!band;
  const uslub = { display: yashirin && !band ? "none" : undefined };
  const ochishTugmasi = (
    <button
      type="button"
      className="tugma ikkinchi kichik"
      onClick={() => setOchiq((o) => !o)}
      disabled={!!band}
      aria-expanded={korinadi}
    >
      ⚙ {t("la_boshqarish")} {korinadi ? "▴" : "▾"}
    </button>
  );
  if (!korinadi) return <div className="karta" style={uslub}>{ochishTugmasi}</div>;

  return (
    <div className="karta" style={uslub}>
      {ochishTugmasi}
      <h3 style={{ marginTop: 14 }}>{t("la_sarlavha")}</h3>
      <p className="izoh">{t("la_izoh")}</p>

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", margin: "4px 0" }}>
        <button
          type="button"
          className="tugma ikkinchi"
          onClick={() => saqla(hammaQismlar)}
          disabled={!!band || !hammaQismlar.length}
        >
          {t("la_hammasini_saqlash")}
        </button>
        <button
          type="button"
          className="tugma"
          onClick={() => hammasiInput.current?.click()}
          disabled={!!band || !holat}
        >
          {t("la_hammasini_yuklash")}
        </button>
        <input
          ref={hammasiInput}
          type="file"
          accept=".zip"
          multiple
          hidden
          onChange={(e) => {
            const tanlangan = e.target.files;
            hammasiniYukla(tanlangan).finally(() => { e.target.value = ""; });
          }}
        />
      </div>
      <div className="izoh">{t("la_hammasi_izoh")}</div>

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
                  onClick={() => saqla(toplamQismlari(h))}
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
            {band.turi === "saqlash" ? t("la_saqlanmoqda") : t("la_yuklanmoqda")}
            {band.toplam && `: ${NOMLAR[band.toplam]}`} · {band.joriy} / {band.jami}
          </strong>
          <div style={{ overflowWrap: "anywhere" }}>{band.nom}</div>
          <div>⚠ {t("la_chiqmang")}</div>
        </div>
      )}

      {natija && (
        <div style={{ marginTop: 10, display: "grid", gap: 8 }}>
          <strong>{t("la_natija")}</strong>
          {Object.entries(natija.toplamlar)
            .sort(([a], [b]) => TARTIB.indexOf(a) - TARTIB.indexOf(b))
            .map(([k, v]) => (
              <div key={k} style={{ display: "grid", gap: 2 }}>
                <span>
                  <strong>{NOMLAR[k] || k}</strong>
                  <span className="izoh">
                    {" "}· {t("la_yuklandi")}: {v.yuklandi.length} · {t("la_otkazildi")}: {v.otkazildi.length} ·{" "}
                    {t("la_xatolar")}: {v.xato.length}
                  </span>
                </span>
                {v.yuborilmagan.length > 0 && (
                  <span className="izoh" style={{ overflowWrap: "anywhere" }}>
                    {t("la_zip_yuborilmadi")}: {v.yuborilmagan.join(", ")}
                  </span>
                )}
                {v.xato.length > 0 && (
                  <ul style={{ margin: 0, paddingLeft: 18, maxHeight: 220, overflowY: "auto" }}>
                    {v.xato.map((x, i) => (
                      <li key={i} className="xato-xabar" style={{ overflowWrap: "anywhere" }}>
                        {x.fayl}: {x.sabab}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          {natija.xato.length > 0 && (
            <div style={{ display: "grid", gap: 2 }}>
              <strong>{t("la_nomalum")}</strong>
              <ul style={{ margin: 0, paddingLeft: 18, maxHeight: 220, overflowY: "auto" }}>
                {natija.xato.map((x, i) => (
                  <li key={i} className="xato-xabar" style={{ overflowWrap: "anywhere" }}>
                    {x.fayl}: {x.sabab}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {xato && <div className="xato-xabar" style={{ marginTop: 8 }}>{xato}</div>}
      {xabar && <div className="izoh" style={{ marginTop: 8 }}>{xabar}</div>}
    </div>
  );
}
