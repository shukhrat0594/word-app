// Xodimlar va rollar (video-TZ, 2026-09-23) — SoffCRM "Sozlamalar ->
// Xodimlar": lavozim tablari, "Xodim qo'shish" oynasi (filial, rol,
// foiz ulushi, oylik) va "Yangi rol yaratish" (ruxsatlar daraxti).

import { useState } from "react";
import { Link } from "react-router-dom";

import { api, apiFayluniYuklab } from "../api.js";
import { useFilial } from "../filialContext.jsx";
import { pul, sana } from "../format.js";
import { useI18n } from "../i18n.jsx";
import { useProfil, useRuxsat } from "../profilContext.jsx";
import { sorovSatri, useSorov } from "../soragich.js";
import { DavomatPin, biriktirilmaganMatni } from "./XodimDavomati.jsx";

const LAVOZIMLAR = ["admin", "ceo", "oqituvchi", "support", "kassir", "marketolog", "watcher", "boshqa"];
// CEO — saytdagi owner (2026-09-23): tab va ro'yxatda bor, lekin xodimga berilmaydi.
const BERILADIGAN_LAVOZIMLAR = LAVOZIMLAR.filter((l) => l !== "ceo");

// ── Parol ko'rsatish (bir marta) ────────────────────────────────────

function ParolXabari({ malumot, onYopish }) {
  const { t } = useI18n();
  return (
    <div className="oyna-fon" role="dialog" aria-modal="true">
      <div className="karta oyna">
        <h2>{malumot.ism}</h2>
        <p className="kichik">{t("login_parol_eslatma")}</p>
        <div className="qator"><span className="kichik">{t("login")}</span><code>{malumot.username}</code></div>
        <div className="qator"><span className="kichik">{t("parol")}</span><code>{malumot.parol}</code></div>
        <div className="oyna-tugmalar">
          <button className="tugma" type="button" onClick={onYopish}>{t("yopish")}</button>
        </div>
      </div>
    </div>
  );
}

// ── Xodim oynasi ────────────────────────────────────────────────────

function XodimOynasi({ xodim, rollar, onYopish, onSaqlandi, onYangiRol }) {
  const { t } = useI18n();
  const profil = useProfil();
  const ruxsat = useRuxsat();
  // Oylik/ulush yashirin bo'lsa (`null`) — ular formada ko'rinmaydi va
  // YUBORILMAYDI: aks holda bo'sh qiymat oylikni 0 ga tushirardi.
  const oylikKorinadi = ruxsat("xodimlar.oylik");
  // Maxsus rolni faqat rollarni boshqaradigan beradi (backend ham tekshiradi).
  const rolBeradi = ruxsat("sozlamalar.rollar");
  const { filiallar } = useFilial();
  const [f, setF] = useState(() => ({
    ism: xodim?.ism || "",
    telefon: xodim?.telefon || "+998",
    tugilgan_sana: xodim?.tugilgan_sana || "",
    // Bugungi sana — faqat YANGI xodimga. Tahrirda bo'sh sana bo'sh qoladi,
    // aks holda saqlash unga jimgina bugungi sanani yozib yuborardi.
    ishga_olingan_sana: xodim ? xodim.ishga_olingan_sana || "" : new Date().toISOString().slice(0, 10),
    filial_idlar: xodim?.filial_idlar ?? [],
    lavozim: xodim?.lavozim || "oqituvchi",
    rol_id: xodim?.rol_id ?? "",
    foiz_ulushi: xodim?.foiz_ulushi ?? 0,
    oylik: xodim?.oylik ?? "",
    jins: xodim?.jins || "erkak",
    login: "",
    parol: "",
  }));
  const [xato, setXato] = useState("");
  const [band, setBand] = useState(false);
  const qiymat = (k) => ({ value: f[k] ?? "", onChange: (e) => setF((x) => ({ ...x, [k]: e.target.value })) });
  // Lavozimni faqat owner yoki administrator beradi/o'zgartiradi (backend ham).
  const lavozimBeradi = profil?.is_owner || profil?.role === "admin";
  // Administrator/CEO'ni faqat owner beradi (backend ham tekshiradi).
  const lavozimlar = BERILADIGAN_LAVOZIMLAR.filter((l) => profil?.is_owner || l !== "admin" || l === xodim?.lavozim);

  async function saqla() {
    setXato("");
    setBand(true);
    try {
      const body = { ...f, rol_id: f.rol_id || null };
      if (!oylikKorinadi) {
        delete body.oylik;
        delete body.foiz_ulushi;
      }
      if (!rolBeradi) delete body.rol_id;
      if (xodim) {
        delete body.login;
        if (!body.parol) delete body.parol;
      }
      const javob = await api(xodim ? `/api/crm/xodimlar/${xodim.id}/` : "/api/crm/xodimlar/", {
        method: xodim ? "PATCH" : "POST",
        body,
      });
      onSaqlandi(javob);
    } catch (e) {
      setXato(e.message);
    } finally {
      setBand(false);
    }
  }

  return (
    <div className="oyna-fon" role="dialog" aria-modal="true">
      <div className="karta oyna oyna-keng">
        <h2>{xodim ? t("xodim_tahrirlash") : t("xodim_qoshish")}</h2>
        <label>{t("ism_familiya")}<input {...qiymat("ism")} autoFocus /></label>
        <div className="ikki-ustun">
          <label>{t("telefon")}<input {...qiymat("telefon")} /></label>
          <label>{t("tugilgan_sana")}<input type="date" {...qiymat("tugilgan_sana")} /></label>
        </div>
        <div className="ikki-ustun">
          <label>{t("ishga_olingan_sana")}<input type="date" {...qiymat("ishga_olingan_sana")} /></label>
          {/* Bir nechta filial (2026-09-23). Hech biri belgilanmasa — xodim
              CRM'da hamma filialni ko'radi; belgilansa — faqat shularni. */}
          <fieldset className="radio-qator">
            <legend className="kichik">{t("filiallar")}</legend>
            {filiallar.map((x) => (
              <label key={x.id} className="yonma">
                <input type="checkbox" checked={f.filial_idlar.includes(x.id)}
                       onChange={(e) => setF((y) => ({
                         ...y,
                         filial_idlar: e.target.checked
                           ? [...y.filial_idlar, x.id]
                           : y.filial_idlar.filter((id) => id !== x.id),
                       }))} />
                {x.nomi}
              </label>
            ))}
            {f.filial_idlar.length === 0 && <span className="kichik">{t("filialsiz_izoh")}</span>}
          </fieldset>
        </div>
        <div className="ikki-ustun">
          <label>{t("lavozim")}
            <select {...qiymat("lavozim")} disabled={!lavozimBeradi}>
              {lavozimlar.map((l) => <option key={l} value={l}>{t(`lavozim_${l}`)}</option>)}
            </select>
          </label>
          <label>{t("rol")}
            <select value={f.rol_id ?? ""} disabled={!rolBeradi} onChange={(e) => {
              if (e.target.value === "__yangi") { onYangiRol(); return; }
              setF((x) => ({ ...x, rol_id: e.target.value }));
            }}>
              <option value="">{t("lavozim_boyicha")}</option>
              {/* Lavozim rollari bu ro'yxatda yo'q — ular lavozimning o'zi bilan keladi. */}
              {rollar.filter((r) => r.faol && !r.lavozim).map((r) => <option key={r.id} value={r.id}>{r.nomi}</option>)}
              {rolBeradi && <option value="__yangi">+ {t("yangi_rol_yaratish")}</option>}
            </select>
          </label>
        </div>
        {oylikKorinadi && (
          <div className="ikki-ustun">
            <label>{t("foiz_ulushi")} (%)<input type="number" min="0" max="100" {...qiymat("foiz_ulushi")} /></label>
            <label>{t("oylik_ish_haqi")}<input type="number" min="0" step="100000" {...qiymat("oylik")} /></label>
          </div>
        )}
        <fieldset className="radio-qator">
          <legend className="kichik">{t("jinsi")}</legend>
          {["erkak", "ayol"].map((j) => (
            <label key={j} className="yonma">
              <input type="radio" name="jins" checked={f.jins === j} onChange={() => setF((x) => ({ ...x, jins: j }))} />
              {t(`jins_${j}`)}
            </label>
          ))}
        </fieldset>
        {!xodim && (
          <div className="ikki-ustun">
            <label>{t("login")}<input {...qiymat("login")} placeholder={t("avtomatik")} /></label>
            <label>{t("parol")}<input {...qiymat("parol")} placeholder={t("avtomatik")} /></label>
          </div>
        )}
        {xodim && (
          <label>{t("yangi_parol")}<input {...qiymat("parol")} placeholder={t("ozgarmasin_bosh")} /></label>
        )}
        {/* Matn-TZ 828: davomat (telefon, PIN, grafik) — faqat owner (backend ham). */}
        {xodim && profil?.is_owner && <DavomatQurilmasi xodimId={xodim.id} />}
        {xato && <div className="xato">{xato}</div>}
        <div className="oyna-tugmalar">
          <button className="tugma tugma-sokin" type="button" onClick={onYopish}>{t("bekor")}</button>
          <button className="tugma" type="button" onClick={saqla} disabled={band}>{t("saqlash")}</button>
        </div>
      </div>
    </div>
  );
}

// ── Rol oynasi (ruxsatlar daraxti) ──────────────────────────────────

function RolOynasi({ rol, onYopish, onSaqlandi }) {
  const { t } = useI18n();
  const profil = useProfil();
  const daraxt = profil?.ruxsat_daraxti || [];
  // Tizim roli (lavozim: kassir, marketolog...) — faqat ruxsatlari tahrirlanadi.
  const tizim = Boolean(rol?.lavozim);
  const [nomi, setNomi] = useState(rol?.nomi || "");
  const [faol, setFaol] = useState(rol?.faol ?? true);
  // Faqat AMAL kalitlari. Eski rolda bo'lim kaliti bo'lsa (u bo'limning hamma
  // amalini bergan) — amallarga yoyiladi, oyna haqiqiy holatni ko'rsatsin.
  const [tanlangan, setTanlangan] = useState(() => {
    const s = new Set(rol?.ruxsatlar || []);
    daraxt.forEach((b) => { if (s.has(b.kalit)) b.bolalar.forEach((x) => s.add(x.kalit)); });
    daraxt.forEach((b) => s.delete(b.kalit));
    return s;
  });
  const [ochiq, setOchiq] = useState(null);
  const dashboard = daraxt.find((b) => b.kalit === "bosh_sahifa");
  const [rolTab, setRolTab] = useState("dashboard");
  const [xato, setXato] = useState("");
  const [band, setBand] = useState(false);

  function almashtir(kalitlar, yoq) {
    const yangi = new Set(tanlangan);
    kalitlar.forEach((k) => (yoq ? yangi.add(k) : yangi.delete(k)));
    setTanlangan(yangi);
  }

  async function saqla() {
    setXato("");
    setBand(true);
    try {
      await api(rol ? `/api/crm/rollar/${rol.id}/` : "/api/crm/rollar/", {
        method: rol ? "PATCH" : "POST",
        body: tizim ? { ruxsatlar: [...tanlangan] } : { nomi, faol, ruxsatlar: [...tanlangan] },
      });
      onSaqlandi();
      onYopish();
    } catch (e) {
      setXato(e.message);
    } finally {
      setBand(false);
    }
  }

  const komponentSoni = daraxt.reduce((s, b) => s + b.bolalar.filter((x) => tanlangan.has(x.kalit)).length, 0);
  const bolimSoni = daraxt.filter((b) => b.bolalar.some((x) => tanlangan.has(x.kalit))).length;

  return (
    <div className="oyna-fon" role="dialog" aria-modal="true">
      <div className="karta oyna oyna-keng">
        <h2>{rol ? t("rolni_tahrirlash") : t("yangi_rol_yaratish")}</h2>
        {tizim && <p className="kichik">{t("lavozim_roli_izoh")}</p>}
        <div className="ikki-ustun">
          <label>{t("rol_nomi")}<input value={nomi} onChange={(e) => setNomi(e.target.value)} autoFocus disabled={tizim} /></label>
          <label className="yonma">
            <input type="checkbox" checked={faol} onChange={(e) => setFaol(e.target.checked)} disabled={tizim} /> {t("faol")}
          </label>
        </div>
        <h3>{t("joriy_ruxsatlar")}</h3>
        {/* Bosh sahifa (Dashboard) — alohida tab: har kartochka/bo'lim
            ochiq ro'yxat bo'lib ko'rinadi (TZ #490, 2026-10-22). */}
        <div className="tablar">
          {["dashboard", "bolimlar"].map((x) => (
            <button key={x} type="button" className={rolTab === x ? "tab faol" : "tab"} onClick={() => setRolTab(x)}>
              {t(`rol_tab_${x}`)}
            </button>
          ))}
        </div>
        {rolTab === "dashboard" && dashboard && (() => {
          const bolaKalitlari = dashboard.bolalar.map((x) => x.kalit);
          const nechta = bolaKalitlari.filter((k) => tanlangan.has(k)).length;
          const hammasi = nechta === bolaKalitlari.length;
          return (
            <div className="ruxsat-daraxt">
              <div className="ruxsat-bolim">
                <div className="ruxsat-bolim-bosh">
                  <label className="yonma">
                    <input type="checkbox" checked={hammasi}
                           ref={(el) => { if (el) el.indeterminate = nechta > 0 && !hammasi; }}
                           onChange={(e) => almashtir(bolaKalitlari, e.target.checked)} />
                    <b>{t("hammasi")}</b>
                  </label>
                  <span className="kichik">{nechta} {t("ta_korinadi")}</span>
                </div>
                <div className="ruxsat-bolalar">
                  {dashboard.bolalar.map((x) => (
                    <label key={x.kalit} className="yonma">
                      <input type="checkbox" checked={tanlangan.has(x.kalit)}
                             onChange={(e) => almashtir([x.kalit], e.target.checked)} />
                      {x.nomi}
                    </label>
                  ))}
                </div>
              </div>
            </div>
          );
        })()}
        {rolTab === "bolimlar" && (
        <div className="ruxsat-daraxt">
          {daraxt.filter((b) => b !== dashboard).map((b) => {
            const bolaKalitlari = b.bolalar.map((x) => x.kalit);
            const nechta = bolaKalitlari.filter((k) => tanlangan.has(k)).length;
            const hammasi = nechta === bolaKalitlari.length;
            return (
              <div key={b.kalit} className="ruxsat-bolim">
                <div className="ruxsat-bolim-bosh">
                  <label className="yonma">
                    <input type="checkbox" checked={hammasi}
                           ref={(el) => { if (el) el.indeterminate = nechta > 0 && !hammasi; }}
                           onChange={(e) => almashtir(bolaKalitlari, e.target.checked)} />
                    <b>{b.nomi}</b>
                  </label>
                  <span className="kichik">{nechta} {t("ta_korinadi")}</span>
                  <button className="havola" type="button" onClick={() => setOchiq(ochiq === b.kalit ? null : b.kalit)}>
                    {ochiq === b.kalit ? "▾" : "▸"}
                  </button>
                </div>
                {ochiq === b.kalit && (
                  <div className="ruxsat-bolalar">
                    {b.bolalar.map((x) => (
                      <label key={x.kalit} className="yonma">
                        <input type="checkbox" checked={tanlangan.has(x.kalit)}
                               onChange={(e) => almashtir([x.kalit], e.target.checked)} />
                        {x.nomi}
                      </label>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
        )}
        <p className="kichik">{t("jami")}: {bolimSoni} {t("ta_bolim")}, {komponentSoni} {t("ta_komponent")}</p>
        {xato && <div className="xato">{xato}</div>}
        <div className="oyna-tugmalar">
          <button className="tugma tugma-sokin" type="button" onClick={onYopish}>{t("bekor")}</button>
          <button className="tugma" type="button" onClick={saqla} disabled={band || !nomi.trim()}>{t("saqlash")}</button>
        </div>
      </div>
    </div>
  );
}

// ── Davomat telefoni (Matn-TZ 816, TZ 5: «Xodim profilida Qurilmani uzish») ──
// Eski qo'lda belgilanadigan «Xodimlar davomati» jadvali olib tashlandi: davomat endi
// faqat QR + GPS orqali, «Xodimlar davomati» bo'limida (`/xodim-davomati`).

function DavomatQurilmasi({ xodimId }) {
  const ruxsat = useRuxsat();
  const { malumot, xato, yangila } = useSorov(`/api/crm/xodimlar/${xodimId}/davomat-sozlama/`);
  const [xabar, setXabar] = useState("");
  const qurilma = malumot?.qurilma;

  async function uzish() {
    // Matn-TZ 834: yangi telefon faqat 24 soat ichida biriktiriladi; telefoni yo'q xodimga ham
    // shu tugma biriktirish oynasini qayta ochadi.
    const savol = (qurilma ? "Telefon bog'lamasi bekor qilinadi. " : "")
      + "Xodim 24 soat ichida qaysi telefondan skanerlasa, o'sha biriktiriladi. Davom etasizmi?";
    if (!window.confirm(savol)) return;
    setXabar("");
    try {
      await api(`/api/crm/xodimlar/${xodimId}/qurilma-uzish/`, { method: "POST" });
      await yangila();
      setXabar(qurilma ? "Qurilma uzildi" : "Ruxsat berildi");
    } catch (e) {
      setXabar(e.message);
    }
  }

  return (
    <fieldset className="radio-qator">
      <legend className="kichik">Davomat (QR + GPS): biriktirilgan telefon va PIN-kod</legend>
      {xato && <span className="xato">{xato}</span>}
      {malumot && (qurilma
        ? <span className="kichik">{qurilma.biriktirilgan} dan · {qurilma.user_agent || "—"}</span>
        : <span className="kichik">{biriktirilmaganMatni(malumot.pin, malumot.oyna_gacha)}</span>)}
      {qurilma && ruxsat("xodimlar.tahrirlash") && (
        <button className="tugma tugma-sokin" type="button" onClick={uzish}>Qurilmani uzish (Reset Device)</button>
      )}
      {malumot && !qurilma && malumot.pin && !malumot.oyna_gacha && ruxsat("xodimlar.tahrirlash") && (
        <button className="tugma tugma-sokin" type="button" onClick={uzish}>Yangi telefonga ruxsat (24 soat)</button>
      )}
      <Link className="havola" to={`/xodim-davomati?tab=xodimlar&xodim=${xodimId}`}>Ish grafigi →</Link>
      {xabar && <span className={["Qurilma uzildi", "Ruxsat berildi"].includes(xabar) ? "kichik" : "xato"}>{xabar}</span>}
      {/* Matn-TZ 822: QR ochilganda xodim CRM'ga kirmaydi — 4 xonali PIN teradi. */}
      {malumot && (
        <div style={{ flexBasis: "100%" }}>
          <DavomatPin xodimId={xodimId} pin={malumot.pin} tahrir={ruxsat("xodimlar.tahrirlash")} onYangilandi={yangila} />
        </div>
      )}
    </fieldset>
  );
}

// ── Sahifa ──────────────────────────────────────────────────────────

export default function Xodimlar() {
  const { t } = useI18n();
  const ruxsat = useRuxsat();
  const [lavozim, setLavozim] = useState("");
  const [arxiv, setArxiv] = useState(false);
  const [qidiruv, setQidiruv] = useState("");
  const [tahrir, setTahrir] = useState(undefined); // undefined yopiq, null yangi, obyekt tahrir
  const [rolOyna, setRolOyna] = useState(undefined);
  const [parol, setParol] = useState(null);
  const [amalXato, setAmalXato] = useState("");
  const profil = useProfil();
  // Boshqa xodimning parolini tiklash va xodim qo'shish — faqat owner yoki
  // administrator (backend ham tekshiradi).
  const ownerYokiAdmin = profil?.is_owner || profil?.role === "admin";

  const sorov = useSorov("/api/crm/xodimlar/" + sorovSatri({ lavozim, arxiv: arxiv ? 1 : "", q: qidiruv }));
  const rollar = useSorov("/api/crm/rollar/");
  const xodimlar = sorov.malumot?.xodimlar || [];
  const soni = sorov.malumot?.soni || {};

  async function faolAlmashtir(x) {
    setAmalXato("");
    try {
      await api(`/api/crm/xodimlar/${x.id}/`, { method: "PATCH", body: { faol: !x.faol } });
      sorov.yangila();
    } catch (e) {
      setAmalXato(e.message);
    }
  }

  async function parolTiklash(x) {
    if (!window.confirm(t("parol_tiklash_tasdiq"))) return;
    setAmalXato("");
    try {
      const javob = await api(`/api/crm/xodimlar/${x.id}/`, { method: "PATCH", body: { parol_tiklash: 1 } });
      setParol(javob);
    } catch (e) {
      setAmalXato(e.message);
    }
  }

  return (
    <section>
      <div className="karta-sarlavha">
        <h1>{t("xodimlar")}</h1>
        <div className="tezkor-amallar">
          <button className="tugma tugma-sokin" type="button"
                  onClick={() => apiFayluniYuklab("/api/crm/xodimlar/eksport/" + sorovSatri({ arxiv: arxiv ? 1 : "" }))}>
            ⬇ Excel
          </button>
          {/* Matn-TZ 816: yagona «Xodimlar davomati» bo'limi (QR + GPS). */}
          {profil?.is_owner && <Link className="tugma tugma-sokin" to="/xodim-davomati">📍 {t("xodimlar_davomati")}</Link>}
          {ruxsat("sozlamalar.rollar") && (
            <button className="tugma tugma-sokin" type="button" onClick={() => setRolOyna(null)}>+ {t("yangi_rol_yaratish")}</button>
          )}
          {/* Xodimni faqat owner yoki administrator qo'shadi (backend ham). */}
          {ruxsat("xodimlar.qoshish") && ownerYokiAdmin && (
            <button className="tugma" type="button" onClick={() => setTahrir(null)}>+ {t("yangi_qoshish")}</button>
          )}
        </div>
      </div>

      <div className="tablar">
        <button type="button" className={!lavozim ? "tab faol" : "tab"} onClick={() => setLavozim("")}>
          {t("barchasi")} — {sorov.malumot?.jami ?? 0}
        </button>
        {LAVOZIMLAR.map((l) => (
          <button key={l} type="button" className={lavozim === l ? "tab faol" : "tab"} onClick={() => setLavozim(l)}>
            {t(`lavozim_${l}`)} — {soni[l] || 0}
          </button>
        ))}
      </div>

      <div className="filtrlar">
        <input placeholder={t("xodim_qidirish")} value={qidiruv} onChange={(e) => setQidiruv(e.target.value)} />
        <label className="yonma">
          <input type="checkbox" checked={arxiv} onChange={(e) => setArxiv(e.target.checked)} /> {t("arxiv")}
        </label>
      </div>

      {(sorov.xato || amalXato) && <div className="xato">{sorov.xato || amalXato}</div>}
      <div className="karta jadval-oram">
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>{t("ism_familiya")}</th>
              <th>{t("telefon")}</th>
              <th className="ongga">{t("doimiy_oylik")}</th>
              <th className="ongga">{t("foiz_ulushi")}</th>
              <th>{t("kasbi")}</th>
              <th>{t("filial")}</th>
              <th>{t("ishga_olingan_sana")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {xodimlar.map((x, i) => (
              <tr key={x.id} className={x.faol ? "" : "qator-sokin"}>
                <td>{i + 1}</td>
                <td>{x.ism}<div className="kichik">{x.username}</div></td>
                <td>{x.telefon || "—"}</td>
                <td className="ongga">{x.oylik === null ? "•••" : `${pul(x.oylik)} UZS`}</td>
                <td className="ongga">{x.foiz_ulushi === null ? "•••" : `${Number(x.foiz_ulushi)} %`}</td>
                <td>{t(`lavozim_${x.lavozim}`)}{x.rol ? <div className="kichik">{x.rol}</div> : null}</td>
                <td>{x.filial || "—"}</td>
                <td className="nowrap">{sana(x.ishga_olingan_sana)}</td>
                <td className="amallar">
                  {/* Owner (CEO) CRM'dan tahrirlanmaydi. */}
                  {ruxsat("xodimlar.tahrirlash") && !x.owner && (
                    <>
                      <button className="havola" type="button" title={t("tahrirlash")} onClick={() => setTahrir(x)}>✎</button>
                      {ownerYokiAdmin && (
                        <button className="havola" type="button" title={t("parol_tiklash")} onClick={() => parolTiklash(x)}>🔑</button>
                      )}
                      <button className="havola" type="button" onClick={() => faolAlmashtir(x)}>
                        {x.faol ? t("arxivlash") : t("faollashtirish")}
                      </button>
                    </>
                  )}
                </td>
              </tr>
            ))}
            {!sorov.yuklanmoqda && xodimlar.length === 0 && (
              <tr><td colSpan={9} className="bosh">{t("yozuv_yoq")}</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="karta">
        <h2>{t("rollar")}</h2>
        <table>
          <thead>
            <tr><th>{t("rol_nomi")}</th><th>{t("holat")}</th><th className="ongga">{t("xodimlar")}</th><th className="ongga">{t("ruxsatlar_soni")}</th><th /></tr>
          </thead>
          <tbody>
            {(rollar.malumot || []).map((r) => (
              <tr key={r.id}>
                <td>{r.nomi}{r.lavozim && <span className="belgi"> {t("lavozim_roli")}</span>}</td>
                <td>{r.faol ? t("faol") : t("nofaol")}</td>
                <td className="ongga">{r.xodimlar_soni ?? 0}</td>
                <td className="ongga">{r.ruxsatlar.length}</td>
                <td className="amallar">
                  {ruxsat("sozlamalar.rollar") && (
                    <button className="havola" type="button" onClick={() => setRolOyna(r)}>✎</button>
                  )}
                </td>
              </tr>
            ))}
            {(rollar.malumot || []).length === 0 && (
              <tr><td colSpan={5} className="bosh">{t("rol_yoq_izoh")}</td></tr>
            )}
          </tbody>
        </table>
      </div>

      {tahrir !== undefined && (
        <XodimOynasi
          xodim={tahrir}
          rollar={rollar.malumot || []}
          onYopish={() => setTahrir(undefined)}
          onYangiRol={() => setRolOyna(null)}
          onSaqlandi={(javob) => {
            setTahrir(undefined);
            sorov.yangila();
            if (javob?.parol) setParol(javob);
          }}
        />
      )}
      {rolOyna !== undefined && (
        <RolOynasi rol={rolOyna} onYopish={() => setRolOyna(undefined)} onSaqlandi={rollar.yangila} />
      )}
      {parol && <ParolXabari malumot={parol} onYopish={() => setParol(null)} />}
    </section>
  );
}
