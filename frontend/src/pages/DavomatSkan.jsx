// Xodim davomati: filial kirishidagi QR skanerlanganda ochiladigan sahifa (Matn-TZ 797).
// Havola: /attendance/scan?branch_id=<id>&token=<kalit>
//
// Sahifa faqat GPS va qurilma kalitini yig'adi — vaqtni, masofani va qarorni SERVER
// belgilaydi (`crm/xodim_davomati.py`). Telefon soati hech qayerga yuborilmaydi.

import { useCallback, useEffect, useRef, useState } from "react";
import { Navigate, useSearchParams } from "react-router-dom";

import { api, tokenOl } from "../api";

const GPS_XABARI = "Davomatdan o'tish uchun telefon joylashuvini (GPS) yoqing va brauzerga ruxsat bering";
const QURILMA_KALITI = "davomat_qurilma_kaliti";

/** Shu telefondagi brauzerga xos doimiy kalit (birinchi davomatda xodimga biriktiriladi). */
function qurilmaKaliti() {
  try {
    let k = localStorage.getItem(QURILMA_KALITI);
    if (!k) {
      const b = crypto.getRandomValues(new Uint8Array(24));
      k = Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
      localStorage.setItem(QURILMA_KALITI, k);
    }
    return k;
  } catch {
    return "";
  }
}

function joylashuvOl() {
  return new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(resolve, reject, {
      enableHighAccuracy: true,
      timeout: 15000,
      maximumAge: 0,
    });
  });
}

const GPS_XATO_NOMLARI = { 1: "PERMISSION_DENIED", 2: "POSITION_UNAVAILABLE", 3: "TIMEOUT" };

function Qobiq({ children }) {
  return (
    <div className="login-qobiq">
      <div className="login-ekran" style={{ maxWidth: 460 }}>
        <div className="login-forma" style={{ display: "grid", gap: 14, textAlign: "center" }}>
          <h3 style={{ margin: 0 }}>Xodim davomati</h3>
          {children}
        </div>
      </div>
    </div>
  );
}

function SababFormasi({ yozuv }) {
  const [izoh, setIzoh] = useState(yozuv.sabab_izoh || "");
  const [holat, setHolat] = useState(yozuv.sabab_holati);
  const [xato, setXato] = useState("");
  const [band, setBand] = useState(false);

  if (holat === "pending") return <p className="izoh">Sababingiz yuborildi — rahbar ko'rib chiqadi.</p>;
  if (holat === "approved" || holat === "rejected") return null;

  async function yubor(e) {
    e.preventDefault();
    setBand(true);
    setXato("");
    try {
      const d = await api(`/api/crm/xodim-davomati/men/${yozuv.id}/sabab/`, { method: "POST", body: { izoh } });
      setHolat(d.sabab_holati);
    } catch (err) {
      setXato(err.message);
    } finally {
      setBand(false);
    }
  }

  return (
    <form onSubmit={yubor} style={{ display: "grid", gap: 8, textAlign: "left" }}>
      <label htmlFor="sabab">Kechikish / erta ketish sababi (ixtiyoriy):</label>
      <textarea id="sabab" rows={3} value={izoh} onChange={(e) => setIzoh(e.target.value)} maxLength={2000} />
      {xato && <div className="xato-xabar">{xato}</div>}
      <button type="submit" className="tugma ikkinchi" disabled={band || !izoh.trim()}>
        Sababni yuborish
      </button>
    </form>
  );
}

export default function DavomatSkan() {
  const [params] = useSearchParams();
  const branchId = params.get("branch_id");
  const token = params.get("token");
  const [holat, setHolat] = useState({ tur: "kutilmoqda", matn: "Joylashuv aniqlanmoqda…" });
  const boshlandi = useRef(false);
  const kirgan = Boolean(tokenOl());

  const skanerla = useCallback(async () => {
    setHolat({ tur: "kutilmoqda", matn: "Joylashuv aniqlanmoqda…" });
    try {
      // Seans tugagan bo'lsa `api()` /login'ga o'tkazadi — kirgach shu yerga qaytish uchun.
      sessionStorage.setItem("kirgach_qaytish", `/attendance/scan?${params.toString()}`);
    } catch {
      // sessionStorage yopiq
    }
    const asos = { branch_id: branchId, token, device_token: qurilmaKaliti() };
    const yubor = async (qoshimcha) => {
      try {
        const d = await api("/api/crm/xodim-davomati/skan/", { method: "POST", body: { ...asos, ...qoshimcha } });
        setHolat({ tur: "ok", d });
      } catch (e) {
        if (e.message === "401") return; // /login'ga o'tilmoqda
        setHolat({ tur: "rad", matn: e.data?.detail || e.message, sabab: e.data?.sabab });
      }
      try {
        sessionStorage.removeItem("kirgach_qaytish"); // javob olindi — keyingi oddiy kirishga ta'sir qilmasin
      } catch {
        // sessionStorage yopiq
      }
    };
    if (!window.isSecureContext || !navigator.geolocation) {
      setHolat({ tur: "rad", matn: "Joylashuvni aniqlash faqat xavfsiz (https) sahifada ishlaydi." });
      return;
    }
    try {
      const p = await joylashuvOl();
      setHolat({ tur: "kutilmoqda", matn: "Tekshirilmoqda…" });
      await yubor({ lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy });
    } catch (e) {
      if (e && typeof e.code === "number") {
        // Rad etilgan urinish ham jurnalga tushsin (TZ 3: GPS o'chirilgani). Server
        // shu xabarni qaytaradi; QR yaroqsiz bo'lsa — o'sha sababni.
        setHolat({ tur: "rad", matn: GPS_XABARI, sabab: "gps_denied" });
        await yubor({ gps_xato: GPS_XATO_NOMLARI[e.code] || "GPS" });
      } else {
        setHolat({ tur: "rad", matn: e?.message || "Xato" });
      }
    }
  }, [branchId, token, params]);

  useEffect(() => {
    if (!kirgan || !branchId || !token || boshlandi.current) return;
    boshlandi.current = true; // React StrictMode ikki marta chaqirmasin
    skanerla();
  }, [kirgan, branchId, token, skanerla]);

  if (!kirgan) {
    try {
      sessionStorage.setItem("kirgach_qaytish", `/attendance/scan?${params.toString()}`);
    } catch {
      // sessionStorage yopiq — kirgach bosh sahifaga tushadi
    }
    return <Navigate to="/login" replace />;
  }

  if (!branchId || !token) {
    return (
      <Qobiq>
        <div className="xato-xabar">QR havola to'liq emas. Filial kirishidagi QR-kodni qayta skanerlang.</div>
      </Qobiq>
    );
  }

  if (holat.tur === "kutilmoqda") {
    return (
      <Qobiq>
        <p>{holat.matn}</p>
      </Qobiq>
    );
  }

  if (holat.tur === "rad") {
    return (
      <Qobiq>
        <div style={{ fontSize: 48 }}>⛔</div>
        <div className="xato-xabar">{holat.matn}</div>
        {holat.sabab !== "already_done" && holat.sabab !== "device_mismatch" && (
          <button type="button" className="tugma katta" onClick={skanerla}>
            Qayta urinish
          </button>
        )}
        <a className="tugma ikkinchi" href="/">Bosh sahifa</a>
      </Qobiq>
    );
  }

  const { d } = holat;
  const y = d.yozuv;
  const kelish = d.amal === "check_in";
  const kechikdi = kelish ? y.kechikish_soniya > 0 : y.erta_ketish_soniya > 0;
  return (
    <Qobiq>
      <div style={{ fontSize: 48 }}>✅</div>
      <strong style={{ fontSize: 20 }}>{kelish ? "Kelish qayd etildi" : "Ketish qayd etildi"}</strong>
      <div style={{ fontSize: 28, fontVariantNumeric: "tabular-nums" }}>{d.vaqt.slice(11)}</div>
      <div className="izoh">
        {d.vaqt.slice(0, 10)} · {d.filial}
        {d.usul === "ip_fallback" ? " · Wi-Fi orqali" : d.masofa_m != null ? ` · ${Math.round(d.masofa_m)} m` : ""}
      </div>
      {kechikdi && (
        <div className="xato-xabar">
          {kelish ? `Kechikish: ${y.kechikish}` : `Erta ketish: ${y.erta_ketish}`}
        </div>
      )}
      {!kelish && y.ishlangan && <div className="izoh">Bugun ishlangan vaqt: {y.ishlangan}</div>}
      {kechikdi && <SababFormasi yozuv={y} />}
      <a className="tugma ikkinchi" href="/">Bosh sahifa</a>
    </Qobiq>
  );
}
