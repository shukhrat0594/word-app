// Xodimlar davomati: QR-kod + geolokatsiya (Matn-TZ 797, TZ 5-bo'lim — boshqaruv paneli).
// Matn-TZ 816: yagona «Xodimlar davomati» bo'limi — «Xodimlar» sahifasidagi eski qo'lda
// belgilanadigan jadval shu yerga (oylik jadval tabi) almashtirildi.
//
// Tablar: kunlik jadval (filtr, sabablarni tasdiqlash, eksport), oylik jadval, urinishlar jurnali,
// filial joylashuvi va QR-kodi, xodim ish grafigi va qurilmasi. Xodimning o'zi belgini
// telefonda qo'yadi: LMS'dagi `/attendance/scan` sahifasi (Matn-TZ 822: CRM'ga kirmasdan,
// 4 xonali PIN bilan — PIN shu yerda, «Ish grafigi, PIN va qurilma» tabida beriladi).

import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { api, apiFayluniYuklab } from "../api.js";
import { useProfil, useRuxsat } from "../profilContext.jsx";
import { sorovSatri, useSorov } from "../soragich.js";
import XaritaTanlagich from "../XaritaTanlagich.jsx";
import { googleHavola, koordinataAjrat, qisqaHavolami, yandexHavola } from "../xaritaKoordinata.js";

const HOLATLAR = {
  on_time: "O'z vaqtida",
  late: "Kechikkan",
  early_leave: "Erta ketgan",
  late_and_early: "Kechikkan va erta ketgan",
  missing_checkout: "Ketish belgilanmagan",
  kelmagan: "Kelmagan",
};
const SABAB_HOLATI = { pending: "Ko'rib chiqilmoqda", approved: "Tasdiqlangan", rejected: "Rad etilgan" };
const LAVOZIMLAR = {
  admin: "Administrator", oqituvchi: "O'qituvchi", support: "Support teacher", kassir: "Kassir",
  marketolog: "Marketolog", watcher: "Kuzatuvchi", boshqa: "Boshqa",
};
const KUNLAR = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"];
const bugun = () => new Date().toLocaleDateString("sv-SE");

function useFiliallar() {
  const { malumot } = useSorov("/api/crm/filiallar/?faqat_faol=1");
  return malumot || [];
}

// Matn-TZ 828: kun yozuvini (kelish/ketish) o'chirish — faqat owner (bo'lim ham faqat owner'ga
// ochiq). Urinishlar jurnali saqlanadi; o'tgan kun grafik bo'yicha «kelmagan» bo'lib qoladi.
async function yozuvniOchir(ism, sana, id) {
  if (!window.confirm(`${ism} — ${sana} kungi davomat yozuvi o'chirilsinmi? Bu amalni qaytarib bo'lmaydi.`)) return false;
  await api(`/api/crm/xodim-davomati/${id}/`, { method: "DELETE" });
  return true;
}

function KunlikJadval() {
  const ruxsat = useRuxsat();
  const filiallar = useFiliallar();
  const [f, setF] = useState({ sana: bugun(), filial: "", lavozim: "", holat: "" });
  const [davr, setDavr] = useState({ dan: bugun().slice(0, 8) + "01", gacha: bugun() });
  const [xabar, setXabar] = useState("");
  const { malumot, yuklanmoqda, xato, yangila } = useSorov("/api/crm/xodim-davomati/" + sorovSatri(f));
  const qatorlar = malumot?.qatorlar || [];
  const ozgartir = (k) => (e) => setF({ ...f, [k]: e.target.value });

  // Real-time (TZ 5): bugungi jadval har 30 soniyada o'zi yangilanadi.
  useEffect(() => {
    if (f.sana !== bugun()) return undefined;
    const t = setInterval(yangila, 30000);
    return () => clearInterval(t);
  }, [f.sana, yangila]);

  async function qaror(id, q) {
    setXabar("");
    try {
      await api(`/api/crm/xodim-davomati/${id}/sabab/`, { method: "POST", body: { qaror: q } });
      yangila();
    } catch (e) {
      setXabar(e.message);
    }
  }

  async function ochir(q) {
    setXabar("");
    try {
      if (await yozuvniOchir(q.ism, String(q.sana), q.id)) yangila();
    } catch (e) {
      setXabar(e.message);
    }
  }

  async function eksport(tur) {
    setXabar("");
    try {
      await apiFayluniYuklab("/api/crm/xodim-davomati/eksport/" + sorovSatri({ ...davr, filial: f.filial, tur }));
    } catch (e) {
      setXabar(e.message);
    }
  }

  return (
    <>
      <div className="filtrlar">
        <input type="date" value={f.sana} onChange={ozgartir("sana")} />
        <select value={f.filial} onChange={ozgartir("filial")}>
          <option value="">Barcha filiallar</option>
          {filiallar.map((x) => <option key={x.id} value={x.id}>{x.nomi}</option>)}
        </select>
        <select value={f.lavozim} onChange={ozgartir("lavozim")}>
          <option value="">Barcha lavozimlar</option>
          {Object.entries(LAVOZIMLAR).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={f.holat} onChange={ozgartir("holat")}>
          <option value="">Barcha holatlar</option>
          {Object.entries(HOLATLAR).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <button className="tugma tugma-sokin" type="button" onClick={yangila}>Yangilash</button>
      </div>
      {(xato || xabar) && <div className="xato">{xato || xabar}</div>}
      {yuklanmoqda && !malumot && <p className="kichik">Yuklanmoqda…</p>}
      <div className="karta jadval-oram">
        <table>
          <thead>
            <tr>
              <th>Xodim</th><th>Lavozim</th><th>Filial</th><th>Kelgan</th><th>Ketgan</th>
              <th>Kechikish</th><th>Erta ketish</th><th>Holat</th><th>Usul</th><th>Sabab</th><th></th>
            </tr>
          </thead>
          <tbody>
            {qatorlar.map((q) => (
              <tr key={q.id ?? `k${q.xodim_id}`}>
                <td>{q.ism}</td>
                <td className="kichik">{LAVOZIMLAR[q.lavozim] || q.lavozim || "—"}</td>
                <td>
                  {q.filial || "—"}
                  {q.boshqa_filial && <div className="kichik rang-qisman" title={q.filial_izoh}>↪ boshqa filial: {q.filial_izoh}</div>}
                </td>
                <td className="nowrap">{q.kelgan ? q.kelgan.slice(11) : q.jadval ? `jadval: ${q.jadval}` : "—"}</td>
                <td className="nowrap">{q.ketgan ? q.ketgan.slice(11) : "—"}</td>
                <td className="nowrap">{q.kechikish_soniya ? q.kechikish : "—"}</td>
                <td className="nowrap">{q.erta_ketish_soniya ? q.erta_ketish : "—"}</td>
                <td>{HOLATLAR[q.holat] || q.holat}</td>
                <td className="kichik">
                  {q.usul === "ip_fallback" ? "Wi-Fi IP" : q.usul ? `GPS ${q.kelish_masofa != null ? Math.round(q.kelish_masofa) + " m" : ""}` : "—"}
                </td>
                <td className="kichik">
                  {q.sabab_izoh ? (
                    <>
                      «{q.sabab_izoh}» — {SABAB_HOLATI[q.sabab_holati] || ""}
                      {q.sabab_holati === "pending" && ruxsat("xodimlar.tahrirlash") && (
                        <span style={{ display: "inline-flex", gap: 4, marginLeft: 6 }}>
                          <button className="tugma kichik-tugma" type="button" onClick={() => qaror(q.id, "approved")}>Tasdiqlash</button>
                          <button className="tugma tugma-sokin kichik-tugma" type="button" onClick={() => qaror(q.id, "rejected")}>Rad etish</button>
                        </span>
                      )}
                    </>
                  ) : "—"}
                </td>
                <td>
                  {q.id && (
                    <button className="tugma tugma-sokin kichik-tugma" type="button" title="Yozuvni o'chirish" onClick={() => ochir(q)}>
                      🗑
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {!yuklanmoqda && qatorlar.length === 0 && (
              <tr><td colSpan={11} className="bosh">Yozuv yo'q</td></tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="filtrlar" style={{ marginTop: 16 }}>
        <strong>Hisobot (kechikish va ishlangan soatlar):</strong>
        <label className="yonma">dan<input type="date" value={davr.dan} onChange={(e) => setDavr({ ...davr, dan: e.target.value })} /></label>
        <label className="yonma">gacha<input type="date" value={davr.gacha} onChange={(e) => setDavr({ ...davr, gacha: e.target.value })} /></label>
        <button className="tugma" type="button" onClick={() => eksport("xlsx")}>Excel</button>
        <button className="tugma tugma-sokin" type="button" onClick={() => eksport("csv")}>CSV</button>
      </div>
    </>
  );
}

// Oylik jadval (Matn-TZ 816): «Xodimlar» sahifasidagi eski qo'lda belgilanadigan
// jadval o'rniga — har katak QR + GPS yozuvidan, qo'lda o'zgartirilmaydi.
const OY_BELGI = {
  on_time: ["✓", "davomat-keldi"],
  late: ["⏰", "davomat-kechikdi"],
  early_leave: ["↩", "davomat-kechikdi"],
  late_and_early: ["⏰↩", "davomat-kechikdi"],
  missing_checkout: ["✓?", "davomat-sababli"],
  kelmagan: ["✕", "davomat-kelmadi"],
};

function OylikJadval() {
  const filiallar = useFiliallar();
  const [f, setF] = useState({ oy: bugun().slice(0, 7), filial: "" });
  const { malumot, yuklanmoqda, xato, yangila } = useSorov("/api/crm/xodim-davomati/oylik/" + sorovSatri(f));
  const [xabar, setXabar] = useState("");
  const kunlar = malumot?.kunlar || [];
  const xodimlar = malumot?.xodimlar || [];

  async function ochir(x, kun, q) {
    setXabar("");
    try {
      if (await yozuvniOchir(x.ism, String(kun), q.id)) yangila();
    } catch (e) {
      setXabar(e.message);
    }
  }

  function siljit(qadam) {
    const [y, o] = f.oy.split("-").map(Number);
    const d = new Date(y, o - 1 + qadam, 1);
    setF({ ...f, oy: `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}` });
  }

  function izoh(q) {
    if (!q || q.holat === "kelmagan") return HOLATLAR[q?.holat] || "";
    let s = `${HOLATLAR[q.holat] || q.holat}: ${q.kelgan} – ${q.ketgan || "?"}`;
    if (q.kechikish !== "00:00:00") s += `, kechikish ${q.kechikish}`;
    if (q.erta_ketish !== "00:00:00") s += `, erta ketish ${q.erta_ketish}`;
    if (q.boshqa_filial) s += `\n${q.filial_izoh}`;
    return s;
  }

  return (
    <>
      <div className="filtrlar">
        <button className="tugma tugma-sokin" type="button" onClick={() => siljit(-1)}>‹</button>
        <input type="month" value={f.oy} onChange={(e) => e.target.value && setF({ ...f, oy: e.target.value })} />
        <button className="tugma tugma-sokin" type="button" onClick={() => siljit(1)}>›</button>
        <select value={f.filial} onChange={(e) => setF({ ...f, filial: e.target.value })}>
          <option value="">Barcha filiallar</option>
          {filiallar.map((x) => <option key={x.id} value={x.id}>{x.nomi}</option>)}
        </select>
      </div>
      <p className="kichik">
        ✓ o'z vaqtida · ⏰ kechikkan · ↩ erta ketgan · ✓? ketish belgilanmagan · ✕ kelmagan (grafik bo'yicha) ·
        ↪ boshqa filialda.
        Katak ustiga olib boring — kelish/ketish vaqti. Belgini faqat xodim QR-kod orqali qo'yadi.
        Yozuvni o'chirish — katakni bosing.
      </p>
      {(xato || xabar) && <div className="xato">{xato || xabar}</div>}
      {yuklanmoqda && !malumot && <p className="kichik">Yuklanmoqda…</p>}
      <div className="karta jadval-oram">
        <table className="davomat-jadval">
          <thead>
            <tr>
              <th>№</th><th>Xodim</th>
              {kunlar.map((k) => <th key={k} className="markazga">{String(k).slice(8, 10)}</th>)}
              <th className="ongga" title="Kelgan kunlar">✓</th>
              <th className="ongga" title="Kechikkan kunlar">⏰</th>
              <th className="ongga" title="Kelmagan kunlar">✕</th>
              <th className="ongga">Jami kechikish</th>
            </tr>
          </thead>
          <tbody>
            {xodimlar.map((x, i) => (
              <tr key={x.id}>
                <td>{i + 1}</td>
                <td className="nowrap">{x.ism}<div className="kichik">{LAVOZIMLAR[x.lavozim] || x.lavozim || ""}</div></td>
                {x.kunlar.map((q, j) => (
                  <td
                    key={kunlar[j]}
                    className={`markazga ${q ? OY_BELGI[q.holat]?.[1] || "" : "davomat-yoq"}`}
                    title={q?.id ? `${izoh(q)}\nBosing — yozuvni o'chirish` : izoh(q)}
                    style={q?.id ? { cursor: "pointer" } : undefined}
                    onClick={q?.id ? () => ochir(x, kunlar[j], q) : undefined}
                  >
                    {q ? OY_BELGI[q.holat]?.[0] || "?" : "·"}{q?.boshqa_filial ? "↪" : ""}
                  </td>
                ))}
                <td className="ongga rang-tolandi">{x.jami.keldi}</td>
                <td className="ongga rang-qisman">{x.jami.kechikdi}</td>
                <td className="ongga rang-qarzdor">{x.jami.kelmadi}</td>
                <td className="ongga nowrap">{x.jami.kech}</td>
              </tr>
            ))}
            {!yuklanmoqda && xodimlar.length === 0 && (
              <tr><td colSpan={kunlar.length + 6} className="bosh">Bu oyda yozuv yo'q</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Urinishlar() {
  const filiallar = useFiliallar();
  const [f, setF] = useState({ dan: bugun(), gacha: bugun(), filial: "", faqat_rad: "1" });
  const { malumot, yuklanmoqda, xato } = useSorov("/api/crm/xodim-davomati/urinishlar/" + sorovSatri(f));
  const ozgartir = (k) => (e) => setF({ ...f, [k]: e.target.value });
  return (
    <>
      <div className="filtrlar">
        <label className="yonma">dan<input type="date" value={f.dan} onChange={ozgartir("dan")} /></label>
        <label className="yonma">gacha<input type="date" value={f.gacha} onChange={ozgartir("gacha")} /></label>
        <select value={f.filial} onChange={ozgartir("filial")}>
          <option value="">Barcha filiallar</option>
          {filiallar.map((x) => <option key={x.id} value={x.id}>{x.nomi}</option>)}
        </select>
        <select value={f.faqat_rad} onChange={ozgartir("faqat_rad")}>
          <option value="1">Faqat rad etilganlar</option>
          <option value="">Hammasi</option>
        </select>
      </div>
      {xato && <div className="xato">{xato}</div>}
      <div className="karta jadval-oram">
        <table>
          <thead>
            <tr><th>Vaqt</th><th>Xodim</th><th>Filial</th><th>Natija</th><th>Koordinata</th><th>Aniqlik</th><th>Masofa</th><th>IP</th></tr>
          </thead>
          <tbody>
            {(malumot || []).map((u) => (
              <tr key={u.id}>
                <td className="nowrap">{u.vaqt}</td>
                <td>{u.xodim || "—"}</td>
                <td>{u.filial || "—"}</td>
                <td>{u.muvaffaqiyatli ? (u.amal === "check_out" ? "✅ Ketish" : "✅ Kelish") : `⛔ ${u.rad_sababi_nomi}`}</td>
                <td className="kichik">
                  {u.lat != null ? (
                    <a href={`https://maps.google.com/?q=${u.lat},${u.lng}`} target="_blank" rel="noreferrer">
                      {u.lat.toFixed(5)}, {u.lng.toFixed(5)}
                    </a>
                  ) : "—"}
                </td>
                <td className="nowrap">{u.aniqlik_m != null ? `${Math.round(u.aniqlik_m)} m` : "—"}</td>
                <td className="nowrap">{u.masofa_m != null ? `${Math.round(u.masofa_m)} m` : "—"}</td>
                <td className="kichik">{u.ip || "—"}</td>
              </tr>
            ))}
            {!yuklanmoqda && (malumot || []).length === 0 && <tr><td colSpan={8} className="bosh">Yozuv yo'q</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}

function qrniChopEt(filialNomi, svg, havola) {
  const oyna = window.open("", "_blank");
  if (!oyna) return;
  const xavfsiz = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  oyna.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>QR — ${xavfsiz(filialNomi)}</title>
<style>@page{size:A4;margin:15mm}body{font-family:sans-serif;text-align:center;margin:0}
h1{font-size:30pt;margin:10mm 0 4mm}p{font-size:15pt;margin:2mm 0}.qr svg{width:150mm;height:150mm}
.kichik{font-size:9pt;color:#666;word-break:break-all}</style></head><body>
<h1>Xodimlar davomati</h1><p><b>${xavfsiz(filialNomi)}</b></p>
<p>Kelganda va ketganda telefon kamerasi bilan skanerlang va 4 xonali PIN-kodingizni tering</p>
<div class="qr">${svg}</div><p class="kichik">${xavfsiz(havola)}</p>
<script>window.onload=function(){window.print()}</script></body></html>`);
  oyna.document.close();
}

function FilialSozlama() {
  const ruxsat = useRuxsat();
  const filiallar = useFiliallar();
  const [filialId, setFilialId] = useState("");
  const [forma, setForma] = useState(null);
  const [qr, setQr] = useState(null);
  const [xabar, setXabar] = useState("");
  const [band, setBand] = useState(false);
  const [havola, setHavola] = useState("");
  const [havolaXato, setHavolaXato] = useState("");
  const tanlangan = filialId || filiallar[0]?.id || "";

  useEffect(() => {
    if (!tanlangan) return undefined;
    let bekor = false;
    setXabar("");
    setHavola("");
    setHavolaXato("");
    (async () => {
      try {
        const d = await api(`/api/crm/filiallar/${tanlangan}/davomat-sozlama/`);
        const q = await api(`/api/crm/filiallar/${tanlangan}/qr/` + sorovSatri({ baza: window.location.origin }));
        if (bekor) return;
        setForma({ ...d, kenglik: d.kenglik ?? "", uzunlik: d.uzunlik ?? "", ruxsat_ip: (d.ruxsat_ip || []).join("\n") });
        setQr(q);
      } catch (e) {
        if (!bekor) setXabar(e.message);
      }
    })();
    return () => { bekor = true; };
  }, [tanlangan]);

  if (!ruxsat("sozlamalar.filiallar")) {
    return <p className="kichik">Filial joylashuvi va QR-kodni «Sozlamalar → Filiallar va xonalar» ruxsati bor xodim boshqaradi.</p>;
  }

  const ozgartir = (k) => (e) => setForma({ ...forma, [k]: e.target.value });

  async function saqla(e) {
    e.preventDefault();
    setBand(true);
    setXabar("");
    try {
      const d = await api(`/api/crm/filiallar/${tanlangan}/davomat-sozlama/`, {
        method: "PATCH",
        body: {
          kenglik: forma.kenglik, uzunlik: forma.uzunlik, ruxsat_radius_m: forma.ruxsat_radius_m,
          max_aniqlik_m: forma.max_aniqlik_m, ruxsat_ip: forma.ruxsat_ip,
        },
      });
      setForma({ ...d, kenglik: d.kenglik ?? "", uzunlik: d.uzunlik ?? "", ruxsat_ip: (d.ruxsat_ip || []).join("\n") });
      setXabar("Saqlandi");
    } catch (err) {
      setXabar(err.message);
    } finally {
      setBand(false);
    }
  }

  function joylashuvim() {
    if (!navigator.geolocation) return setXabar("Brauzer joylashuvni aniqlay olmaydi");
    navigator.geolocation.getCurrentPosition(
      (p) => setForma((x) => ({ ...x, kenglik: p.coords.latitude.toFixed(8), uzunlik: p.coords.longitude.toFixed(8) })),
      () => setXabar("Joylashuv olinmadi — brauzerga ruxsat bering"),
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
    );
  }

  function havolaQoy(matn) {
    setHavola(matn);
    if (!matn.trim()) return setHavolaXato("");
    const k = koordinataAjrat(matn);
    if (k) {
      setHavolaXato("");
      setForma((x) => ({ ...x, kenglik: k.kenglik.toFixed(8), uzunlik: k.uzunlik.toFixed(8) }));
    } else if (qisqaHavolami(matn)) {
      setHavolaXato("Qisqa havolada koordinata yo'q: uni brauzerda oching va manzil satridagi to'liq havolani qo'ying yoki koordinatani nusxalang.");
    } else {
      setHavolaXato("Havoladan koordinata topilmadi.");
    }
  }

  async function qrYangila() {
    if (!window.confirm("Eski QR-kod darhol ishlamay qoladi — yangisini chop etib ilish kerak bo'ladi. Davom etasizmi?")) return;
    try {
      await api(`/api/crm/filiallar/${tanlangan}/qr-yangilash/`, { method: "POST" });
      setQr(await api(`/api/crm/filiallar/${tanlangan}/qr/` + sorovSatri({ baza: window.location.origin })));
      setXabar("QR-kod yangilandi");
    } catch (e) {
      setXabar(e.message);
    }
  }

  const filialNomi = filiallar.find((x) => String(x.id) === String(tanlangan))?.nomi || "";
  return (
    <>
      <div className="filtrlar">
        <select value={tanlangan} onChange={(e) => { setFilialId(e.target.value); setForma(null); setQr(null); }}>
          {filiallar.map((x) => <option key={x.id} value={x.id}>{x.nomi}</option>)}
        </select>
      </div>
      {xabar && <div className={xabar === "Saqlandi" || xabar === "QR-kod yangilandi" ? "kichik" : "xato"}>{xabar}</div>}
      {forma && (
        <div style={{ display: "flex", gap: 24, flexWrap: "wrap", alignItems: "flex-start" }}>
          <form className="karta" onSubmit={saqla} style={{ display: "grid", gap: 10, minWidth: 320, width: "min(560px, 100%)", padding: 16 }}>
            <strong>Filial joylashuvi</strong>
            <label>Kenglik (latitude)<input value={forma.kenglik} onChange={ozgartir("kenglik")} placeholder="41.31108100" /></label>
            <label>Uzunlik (longitude)<input value={forma.uzunlik} onChange={ozgartir("uzunlik")} placeholder="69.24056200" /></label>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button className="tugma tugma-sokin" type="button" onClick={joylashuvim}>Hozirgi joylashuvim</button>
              {forma.kenglik !== "" && forma.uzunlik !== "" && (
                <>
                  <a className="tugma tugma-sokin" target="_blank" rel="noreferrer"
                    href={googleHavola(forma.kenglik, forma.uzunlik)}>Google xaritada</a>
                  <a className="tugma tugma-sokin" target="_blank" rel="noreferrer"
                    href={yandexHavola(forma.kenglik, forma.uzunlik)}>Yandex xaritada</a>
                </>
              )}
            </div>
            <span className="kichik">Xaritada filial binosini bosing — nuqta va radius shu yerga qo'yiladi (sudrab suring, +/− bilan kattalashtiring).</span>
            <XaritaTanlagich
              kenglik={forma.kenglik}
              uzunlik={forma.uzunlik}
              radius={forma.ruxsat_radius_m}
              onTanla={(kenglik, uzunlik) => setForma((x) => ({ ...x, kenglik, uzunlik }))}
            />
            <label>
              Google yoki Yandex xaritadan havola / koordinata
              <input
                value={havola}
                onChange={(e) => havolaQoy(e.target.value)}
                placeholder="https://www.google.com/maps/... yoki 41.311081, 69.240562"
              />
            </label>
            {havolaXato && <span className="xato">{havolaXato}</span>}
            <span className="kichik">
              Google xaritada nuqtani o'ng tugma bilan bosib koordinatani nusxalang (Yandex'da — nuqtani bosib
              «Поделиться»/koordinata) va shu yerga qo'ying.
            </span>
            <label>Ruxsat etilgan radius, metr<input type="number" min={5} max={5000} value={forma.ruxsat_radius_m} onChange={ozgartir("ruxsat_radius_m")} /></label>
            <label>GPS aniqligi chegarasi, metr<input type="number" min={5} max={5000} value={forma.max_aniqlik_m} onChange={ozgartir("max_aniqlik_m")} /></label>
            <label>
              Filial Wi-Fi statik IP-manzillari (har qatorda bittasi; GPS adashganda zaxira)
              <textarea rows={3} value={forma.ruxsat_ip} onChange={ozgartir("ruxsat_ip")} placeholder="84.54.70.15" />
            </label>
            <button className="tugma" type="submit" disabled={band}>Saqlash</button>
          </form>
          {qr && (
            <div className="karta" style={{ padding: 16, textAlign: "center", display: "grid", gap: 10 }}>
              <strong>Kirish uchun QR-kod</strong>
              {/* SVG serverda yasaladi (crm/qrkod.py), ichida faqat to'rtburchaklar. */}
              <div style={{ width: 240, margin: "0 auto" }} dangerouslySetInnerHTML={{ __html: qr.svg.replace(/width="\d+" height="\d+"/, 'width="240" height="240"') }} />
              <span className="kichik" style={{ maxWidth: 260, wordBreak: "break-all" }}>{qr.havola}</span>
              <button className="tugma" type="button" onClick={() => qrniChopEt(filialNomi, qr.svg, qr.havola)}>A4 chop etish</button>
              <button className="tugma tugma-sokin" type="button" onClick={qrYangila}>QR-kodni yangilash</button>
            </div>
          )}
        </div>
      )}
    </>
  );
}

// Matn-TZ 834: yangi telefon faqat PIN berilgan yoki «Qurilmani uzish» bosilgan paytdan
// 24 soat ichida biriktiriladi (`oyna` — server qaytargan `oyna_gacha`).
export function biriktirilmaganMatni(pin, oyna) {
  if (!pin) return "Biriktirilmagan — avval PIN-kod bering: shundan 24 soat ichidagi birinchi davomatdagi telefon biriktiriladi.";
  if (oyna) return `Biriktirilmagan — ${oyna} gacha birinchi davomatdagi telefon avtomatik biriktiriladi.`;
  return "Biriktirilmagan — telefon biriktirish muddati (24 soat) o'tgan. Xodim davomat qila olishi uchun "
    + "«Yangi telefonga ruxsat» tugmasini bosing yoki yangi PIN-kod bering.";
}

// Matn-TZ 822: xodim QR ochilganda CRM'ga kirmaydi — 4 xonali shaxsiy PIN teradi.
// PIN serverda xesh bo'lib saqlanadi: yangisi faqat o'rnatilgan paytda BIR MARTA ko'rinadi.
export function DavomatPin({ xodimId, pin, tahrir, onYangilandi }) {
  const [qolda, setQolda] = useState("");
  const [yangi, setYangi] = useState("");
  const [xabar, setXabar] = useState("");
  const [band, setBand] = useState(false);

  useEffect(() => { setYangi(""); setQolda(""); setXabar(""); }, [xodimId]);

  async function ornat(qiymat) {
    if (pin && !window.confirm("Eski PIN-kod darhol ishlamay qoladi. Davom etasizmi?")) return;
    setBand(true);
    setXabar("");
    try {
      const d = await api(`/api/crm/xodimlar/${xodimId}/davomat-pin/`, { method: "POST", body: qiymat ? { pin: qiymat } : {} });
      setYangi(d.yangi_pin);
      setQolda("");
      onYangilandi?.(d);
    } catch (e) {
      setXabar(e.message);
    } finally {
      setBand(false);
    }
  }

  async function ochir() {
    if (!window.confirm("PIN-kod o'chirilsinmi? Xodim yangi PIN berilguncha davomat qila olmaydi.")) return;
    setXabar("");
    try {
      const d = await api(`/api/crm/xodimlar/${xodimId}/davomat-pin/`, { method: "DELETE" });
      setYangi("");
      onYangilandi?.(d);
    } catch (e) {
      setXabar(e.message);
    }
  }

  return (
    <div style={{ display: "grid", gap: 8 }}>
      <span className="kichik">
        {pin ? `PIN-kod o'rnatilgan (${pin.ozgartirilgan}).` : "PIN-kod berilmagan — xodim davomatdan o'ta olmaydi."}
        {" "}QR skanerlanganda xodim faqat shu 4 xonali kodni teradi.
      </span>
      {yangi && (
        <div>
          Yangi PIN-kod: <strong style={{ fontSize: 22, letterSpacing: 4 }}>{yangi}</strong>
          <div className="kichik">Xodimga ayting — keyin qayta ko'rinmaydi (faqat yangisini berish mumkin).</div>
        </div>
      )}
      {tahrir && (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <button className="tugma" type="button" disabled={band} onClick={() => ornat("")}>
            {pin ? "Yangi PIN yaratish" : "PIN yaratish"}
          </button>
          <input
            value={qolda}
            onChange={(e) => setQolda(e.target.value.replace(/\D/g, "").slice(0, 4))}
            inputMode="numeric"
            placeholder="yoki 4 raqam"
            style={{ width: 110 }}
          />
          <button className="tugma tugma-sokin" type="button" disabled={band || qolda.length !== 4} onClick={() => ornat(qolda)}>
            Shu PIN'ni berish
          </button>
          {pin && <button className="tugma tugma-sokin" type="button" onClick={ochir}>PIN'ni o'chirish</button>}
        </div>
      )}
      {xabar && <span className="xato">{xabar}</span>}
    </div>
  );
}

// Matn-TZ 840: barcha akkauntlarga biriktirilgan telefonlar. Telefon boshqa xodimga (yoki owner
// akkauntiga) biriktirilgan bo'lsa, xodimning o'z sozlamasida «Biriktirilmagan» ko'rinadi-yu,
// skanda «bu telefon sizga biriktirilmagan» deb rad etiladi — shu ro'yxatda telefon kimniki
// ekani ko'rinadi, egasini almashtirish yoki o'chirish mumkin (faqat owner).
function Qurilmalar({ xodimlar, tahrir, yangilash, onOzgardi }) {
  const { malumot, xato, yangila } = useSorov("/api/crm/xodim-davomati/qurilmalar/");
  const [tanlov, setTanlov] = useState({});
  const [xabar, setXabar] = useState("");
  const qurilmalar = malumot || [];

  useEffect(() => { if (yangilash) yangila(); }, [yangilash, yangila]);

  async function ozgartir(q) {
    const yangiId = tanlov[q.id];
    const yangi = xodimlar.find((x) => String(x.id) === String(yangiId));
    if (!yangi || !window.confirm(`Telefon ${q.ism}dan olinib, ${yangi.ism}ga biriktirilsinmi?`)) return;
    setXabar("");
    try {
      await api(`/api/crm/xodim-davomati/qurilmalar/${q.id}/`, { method: "PATCH", body: { xodim_id: Number(yangiId) } });
      setTanlov({ ...tanlov, [q.id]: "" });
      yangila();
      onOzgardi?.();
    } catch (e) {
      setXabar(e.message);
    }
  }

  async function ochir(q) {
    if (!window.confirm(`${q.ism}ga biriktirilgan telefon o'chirilsinmi? Keyingi 24 soat ichida u qaysi telefondan `
      + "skanerlasa, o'sha biriktiriladi.")) return;
    setXabar("");
    try {
      await api(`/api/crm/xodim-davomati/qurilmalar/${q.id}/`, { method: "DELETE" });
      yangila();
      onOzgardi?.();
    } catch (e) {
      setXabar(e.message);
    }
  }

  return (
    <div className="karta" style={{ padding: 16, display: "grid", gap: 8 }}>
      <strong>Biriktirilgan qurilmalar (barcha akkauntlar)</strong>
      <span className="kichik">
        Bitta telefon faqat bitta akkauntga biriktiriladi. Xodim «bu telefon sizga biriktirilmagan» javobini olsa —
        telefon shu ro'yxatda boshqa akkauntga biriktirilgan bo'ladi: egasini almashtiring yoki o'chiring.
      </span>
      {(xato || xabar) && <div className="xato">{xato || xabar}</div>}
      <div className="jadval-oram">
        <table>
          <thead>
            <tr><th>Akkaunt</th><th>Lavozim</th><th>Biriktirilgan</th><th>Qurilma (brauzer)</th>{tahrir && <th>Amallar</th>}</tr>
          </thead>
          <tbody>
            {qurilmalar.map((q) => (
              <tr key={q.id}>
                <td>
                  {q.ism}
                  {q.owner && <span className="kichik"> (owner)</span>}
                  {!q.faol_xodim && <span className="kichik rang-qarzdor"> (arxivda)</span>}
                </td>
                <td className="kichik">{q.owner ? "Owner" : LAVOZIMLAR[q.lavozim] || q.lavozim || "—"}</td>
                <td className="nowrap">{q.biriktirilgan}</td>
                <td className="kichik" style={{ maxWidth: 320, wordBreak: "break-word" }}>{q.user_agent || "—"}</td>
                {tahrir && (
                  <td>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                      <select value={tanlov[q.id] || ""} onChange={(e) => setTanlov({ ...tanlov, [q.id]: e.target.value })}>
                        <option value="">Boshqa xodimga…</option>
                        {xodimlar.filter((x) => x.id !== q.xodim_id).map((x) => <option key={x.id} value={x.id}>{x.ism}</option>)}
                      </select>
                      <button className="tugma tugma-sokin kichik-tugma" type="button" disabled={!tanlov[q.id]} onClick={() => ozgartir(q)}>
                        O'zgartirish
                      </button>
                      <button className="tugma tugma-sokin kichik-tugma" type="button" title="O'chirish" onClick={() => ochir(q)}>🗑</button>
                    </div>
                  </td>
                )}
              </tr>
            ))}
            {malumot && qurilmalar.length === 0 && (
              <tr><td colSpan={tahrir ? 5 : 4} className="bosh">Hech bir akkauntga telefon biriktirilmagan</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function XodimSozlama() {
  const ruxsat = useRuxsat();
  const filiallar = useFiliallar();
  // API `{xodimlar: [...], soni, jami}` qaytaradi (massiv emas) — avval `.filter` obyektga
  // chaqirilib sahifa oq bo'lib qolardi (Matn-TZ 809).
  const { malumot } = useSorov("/api/crm/xodimlar/");
  const xodimlar = Array.isArray(malumot) ? malumot : malumot?.xodimlar || [];
  // «Xodimlar» sahifasidagi xodim oynasidan `?tab=xodimlar&xodim=<id>` bilan keladi.
  const [params] = useSearchParams();
  const [xodimId, setXodimId] = useState(() => params.get("xodim") || "");
  const [qatorlar, setQatorlar] = useState(null);
  const [qurilma, setQurilma] = useState(null);
  const [pin, setPin] = useState(null);
  const [oyna, setOyna] = useState(null); // Matn-TZ 834: yangi telefonni qachongacha biriktirish mumkin
  const [xabar, setXabar] = useState("");
  const [qv, setQv] = useState(0); // Matn-TZ 840: ro'yxatda telefon o'zgardi — xodim kartasi qayta yuklanadi
  // «Qurilmani uzish»dan keyin faqat ro'yxat yangilanadi: kartani qayta yuklash «Qurilma uzildi»
  // xabarini darhol o'chirib yuborardi (effekt `setXabar("")` qiladi).
  const [rv, setRv] = useState(0);
  const tahrir = ruxsat("xodimlar.tahrirlash");
  const tanlovXodimlar = xodimlar.filter((x) => x.lavozim !== "ceo");

  function yukla(d) {
    const kunlar = Object.fromEntries((d.jadval || []).map((j) => [j.hafta_kuni, j]));
    setQatorlar(KUNLAR.map((_, i) => {
      const j = kunlar[i + 1];
      return {
        bor: Boolean(j), boshlanish: j ? j.boshlanish : "09:00:00", tugash: j ? j.tugash : "18:00:00",
        kechirim: j ? Math.round(j.kechirim_soniya / 60) : 0, filial_id: j?.filial_id ?? "",
      };
    }));
    setQurilma(d.qurilma);
    setPin(d.pin);
    setOyna(d.oyna_gacha || null);
  }

  useEffect(() => {
    if (!xodimId) return undefined;
    let bekor = false;
    setXabar("");
    api(`/api/crm/xodimlar/${xodimId}/davomat-sozlama/`)
      .then((d) => { if (!bekor) yukla(d); })
      .catch((e) => { if (!bekor) setXabar(e.message); });
    return () => { bekor = true; };
  }, [xodimId, qv]);

  const ozgartir = (i, k, v) => setQatorlar(qatorlar.map((q, j) => (j === i ? { ...q, [k]: v } : q)));

  async function saqla() {
    setXabar("");
    try {
      const jadval = qatorlar
        .map((q, i) => ({ ...q, hafta_kuni: i + 1 }))
        .filter((q) => q.bor)
        .map((q) => ({
          hafta_kuni: q.hafta_kuni, boshlanish: q.boshlanish, tugash: q.tugash,
          kechirim_soniya: Number(q.kechirim || 0) * 60, filial_id: q.filial_id || null,
        }));
      yukla(await api(`/api/crm/xodimlar/${xodimId}/davomat-sozlama/`, { method: "PUT", body: { jadval } }));
      setXabar("Saqlandi");
    } catch (e) {
      setXabar(e.message);
    }
  }

  async function uzish() {
    // Matn-TZ 834: yangi telefon faqat 24 soat ichida biriktiriladi; telefoni yo'q xodimga ham
    // shu tugma biriktirish oynasini qayta ochadi.
    const savol = (qurilma ? "Telefon bog'lamasi bekor qilinadi. " : "")
      + "Xodim 24 soat ichida qaysi telefondan skanerlasa, o'sha biriktiriladi. Davom etasizmi?";
    if (!window.confirm(savol)) return;
    try {
      yukla(await api(`/api/crm/xodimlar/${xodimId}/qurilma-uzish/`, { method: "POST" }));
      setXabar(qurilma ? "Qurilma uzildi" : "Ruxsat berildi");
      if (qurilma) setRv((v) => v + 1);
    } catch (e) {
      setXabar(e.message);
    }
  }

  return (
    <>
      <div className="filtrlar">
        <select value={xodimId} onChange={(e) => { setXodimId(e.target.value); setQatorlar(null); }}>
          <option value="">Xodimni tanlang</option>
          {tanlovXodimlar.map((x) => <option key={x.id} value={x.id}>{x.ism}</option>)}
        </select>
      </div>
      {xabar && <div className={["Saqlandi", "Qurilma uzildi", "Ruxsat berildi"].includes(xabar) ? "kichik" : "xato"}>{xabar}</div>}
      {qatorlar && (
        <div style={{ display: "grid", gap: 16 }}>
          <div className="karta jadval-oram">
            <table>
              <thead>
                <tr><th>Ish kuni</th><th>Boshlanish</th><th>Tugash</th><th>Kechirimli vaqt, daq.</th><th>Filial</th></tr>
              </thead>
              <tbody>
                {qatorlar.map((q, i) => (
                  <tr key={KUNLAR[i]}>
                    <td><label className="yonma"><input type="checkbox" checked={q.bor} disabled={!tahrir} onChange={(e) => ozgartir(i, "bor", e.target.checked)} />{KUNLAR[i]}</label></td>
                    <td><input type="time" step={1} value={q.boshlanish} disabled={!tahrir || !q.bor} onChange={(e) => ozgartir(i, "boshlanish", e.target.value)} /></td>
                    <td><input type="time" step={1} value={q.tugash} disabled={!tahrir || !q.bor} onChange={(e) => ozgartir(i, "tugash", e.target.value)} /></td>
                    <td><input type="number" min={0} max={240} value={q.kechirim} disabled={!tahrir || !q.bor} onChange={(e) => ozgartir(i, "kechirim", e.target.value)} style={{ width: 80 }} /></td>
                    <td>
                      <select value={q.filial_id} disabled={!tahrir || !q.bor} onChange={(e) => ozgartir(i, "filial_id", e.target.value)}>
                        <option value="">—</option>
                        {filiallar.map((x) => <option key={x.id} value={x.id}>{x.nomi}</option>)}
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {tahrir && <div><button className="tugma" type="button" onClick={saqla}>Grafikni saqlash</button></div>}
          <div className="karta" style={{ padding: 16, display: "grid", gap: 8 }}>
            <strong>Davomat PIN-kodi (4 xonali)</strong>
            <DavomatPin xodimId={xodimId} pin={pin} tahrir={tahrir} onYangilandi={(d) => { setPin(d.pin); setOyna(d.oyna_gacha || null); }} />
          </div>
          <div className="karta" style={{ padding: 16, display: "grid", gap: 8 }}>
            <strong>Biriktirilgan telefon</strong>
            {qurilma ? (
              <>
                <span className="kichik">{qurilma.biriktirilgan} dan · {qurilma.user_agent || "—"}</span>
                {tahrir && <div><button className="tugma tugma-sokin" type="button" onClick={uzish}>Qurilmani uzish (Reset Device)</button></div>}
              </>
            ) : (
              <>
                <span className="kichik">{biriktirilmaganMatni(pin, oyna)}</span>
                {tahrir && pin && !oyna && (
                  <div><button className="tugma tugma-sokin" type="button" onClick={uzish}>Yangi telefonga ruxsat (24 soat)</button></div>
                )}
              </>
            )}
          </div>
        </div>
      )}
      <div style={{ marginTop: 16 }}>
        <Qurilmalar xodimlar={tanlovXodimlar} tahrir={tahrir} yangilash={rv} onOzgardi={() => setQv((v) => v + 1)} />
      </div>
    </>
  );
}

const TABLAR = [
  ["kunlik", "Kunlik jadval", KunlikJadval],
  ["oylik", "Oylik jadval", OylikJadval],
  ["urinishlar", "Urinishlar jurnali", Urinishlar],
  ["filiallar", "Filial va QR-kod", FilialSozlama],
  ["xodimlar", "Ish grafigi, PIN va qurilma", XodimSozlama],
];

export default function XodimDavomati() {
  const [params, setParams] = useSearchParams();
  const profil = useProfil();
  const tab = TABLAR.find(([k]) => k === params.get("tab")) || TABLAR[0];
  const Komponent = tab[2];
  // Matn-TZ 828: bo'lim faqat owner uchun (backend ham 403 beradi).
  if (!profil?.is_owner) {
    return (
      <section>
        <h1>Xodimlar davomati (QR + GPS)</h1>
        <p className="kichik">Bu bo'lim faqat owner uchun ochiq.</p>
      </section>
    );
  }
  return (
    <section>
      <h1>Xodimlar davomati (QR + GPS)</h1>
      <div className="tablar">
        {TABLAR.map(([k, nomi]) => (
          <button key={k} type="button" className={k === tab[0] ? "tab faol" : "tab"} onClick={() => setParams({ tab: k })}>
            {nomi}
          </button>
        ))}
      </div>
      <Komponent />
    </section>
  );
}
