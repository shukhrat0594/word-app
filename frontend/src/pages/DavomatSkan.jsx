// Xodim davomati: filial kirishidagi QR skanerlanganda ochiladigan sahifa (Matn-TZ 797).
// Havola: /attendance/scan?branch_id=<id>&token=<kalit>
//
// Matn-TZ 822: xodim CRM'ga KIRMAYDI — sahifada faqat 4 xonali shaxsiy PIN terish oynasi
// (boshqa menyu yoki ichki sahifa yo'q). Server PIN egasini topadi. Sahifa ochilishi bilan
// GPS so'raladi (PIN terilguncha tayyor bo'lsin — TZ 6: 3–5 soniya).
//
// Sahifa faqat PIN, GPS va qurilma kalitini yig'adi — vaqtni, masofani va qarorni SERVER
// belgilaydi (`crm/xodim_davomati.py`). Telefon soati hech qayerga yuborilmaydi.

import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { apiManzil } from "../api";

const GPS_XABARI = "Davomatdan o'tish uchun telefon joylashuvini (GPS) yoqing va brauzerga ruxsat bering";
const QURILMA_KALITI = "davomat_qurilma_kaliti";
const GPS_XATO_NOMLARI = { 1: "PERMISSION_DENIED", 2: "POSITION_UNAVAILABLE", 3: "TIMEOUT" };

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

/** GPS: {lat, lng, accuracy} yoki {xato: "PERMISSION_DENIED" | ...}. Hech qachon reject qilmaydi. */
function joylashuvOl() {
  return new Promise((resolve) => {
    if (!window.isSecureContext || !navigator.geolocation) {
      resolve({ xato: "INSECURE" });
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({ lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy }),
      (e) => resolve({ xato: GPS_XATO_NOMLARI[e?.code] || "GPS" }),
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
    );
  });
}

/** Kirish kalitisiz (Authorization yo'q) POST — eski seans 401/login'ga olib ketmasin. */
async function yubor(yol, body) {
  const res = await fetch(apiManzil(yol), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const e = new Error(data?.detail || `HTTP ${res.status}`);
    e.data = data;
    throw e;
  }
  return data;
}

function Qobiq({ children }) {
  return (
    <div className="login-qobiq">
      <div className="login-ekran" style={{ maxWidth: 420 }}>
        <div className="login-forma" style={{ display: "grid", gap: 14, textAlign: "center" }}>
          <h3 style={{ margin: 0 }}>Xodim davomati</h3>
          {children}
        </div>
      </div>
    </div>
  );
}

const TUGMALAR = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "", "0", "⌫"];

function PinKlaviatura({ pin, setPin, band }) {
  function bos(t) {
    if (band) return;
    if (t === "⌫") setPin(pin.slice(0, -1));
    else if (t && pin.length < 4) setPin(pin + t);
  }
  return (
    <>
      <div style={{ display: "flex", justifyContent: "center", gap: 14 }} aria-label="PIN-kod">
        {[0, 1, 2, 3].map((i) => (
          <span
            key={i}
            style={{
              width: 18, height: 18, borderRadius: "50%", border: "2px solid currentColor",
              background: i < pin.length ? "currentColor" : "transparent",
            }}
          />
        ))}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 10 }}>
        {TUGMALAR.map((t, i) => (
          t ? (
            <button
              key={i}
              type="button"
              className="tugma ikkinchi"
              style={{ fontSize: 24, padding: "14px 0" }}
              disabled={band}
              onClick={() => bos(t)}
              aria-label={t === "⌫" ? "O'chirish" : t}
            >
              {t}
            </button>
          ) : <span key={i} />
        ))}
      </div>
    </>
  );
}

function SababFormasi({ yozuv, kalit }) {
  const [izoh, setIzoh] = useState(yozuv.sabab_izoh || "");
  const [holat, setHolat] = useState(yozuv.sabab_holati);
  const [xato, setXato] = useState("");
  const [band, setBand] = useState(false);

  if (holat === "pending") return <p className="izoh">Sababingiz yuborildi — rahbar ko'rib chiqadi.</p>;
  if (holat === "approved" || holat === "rejected") return null;

  async function jonat(e) {
    e.preventDefault();
    setBand(true);
    setXato("");
    try {
      const d = await yubor(`/api/crm/xodim-davomati/men/${yozuv.id}/sabab/`, { izoh, kalit });
      setHolat(d.sabab_holati);
    } catch (err) {
      setXato(err.message);
    } finally {
      setBand(false);
    }
  }

  return (
    <form onSubmit={jonat} style={{ display: "grid", gap: 8, textAlign: "left" }}>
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
  const [pin, setPin] = useState("");
  const [holat, setHolat] = useState({ tur: "pin" });
  const [gpsXato, setGpsXato] = useState("");
  const gps = useRef(null); // joylashuv va'dasi — sahifa ochilishi bilan boshlanadi

  const gpsVaqti = useRef(0);

  const gpsBoshla = useCallback(() => {
    gpsVaqti.current = Date.now();
    gps.current = joylashuvOl().then((j) => {
      setGpsXato(j.xato ? (j.xato === "INSECURE" ? "Joylashuvni aniqlash faqat xavfsiz (https) sahifada ishlaydi." : GPS_XABARI) : "");
      return j;
    });
  }, []);

  useEffect(() => {
    if (branchId && token && !gps.current) gpsBoshla();
  }, [branchId, token, gpsBoshla]);

  const tekshir = useCallback(async (terilgan) => {
    setHolat({ tur: "kutilmoqda", matn: "Joylashuv aniqlanmoqda…" });
    // Sahifa uzoq ochiq turgan bo'lsa (qayta urinish) — joylashuv yangidan olinadi.
    if (!gps.current || Date.now() - gpsVaqti.current > 60000) gpsBoshla();
    let j = await gps.current;
    if (j?.xato && j.xato !== "INSECURE") {
      // Ruxsat keyinroq berilgan bo'lishi mumkin — yana bir bor so'raymiz.
      gpsBoshla();
      j = await gps.current;
    }
    setHolat({ tur: "kutilmoqda", matn: "Tekshirilmoqda…" });
    const asos = { branch_id: branchId, token, pin: terilgan, device_token: qurilmaKaliti() };
    // GPS berilmagan bo'lsa ham so'rov ketadi — rad etilgan urinish jurnalga tushsin (TZ 3).
    const joy = j?.xato ? { gps_xato: j.xato } : { lat: j.lat, lng: j.lng, accuracy: j.accuracy };
    try {
      const d = await yubor("/api/crm/xodim-davomati/skan/", { ...asos, ...joy });
      setHolat({ tur: "ok", d });
    } catch (e) {
      setHolat({ tur: "rad", matn: e.data?.detail || e.message, sabab: e.data?.sabab });
    } finally {
      setPin("");
    }
  }, [branchId, token, gpsBoshla]);

  useEffect(() => {
    if (pin.length === 4 && holat.tur === "pin") tekshir(pin);
  }, [pin, holat.tur, tekshir]);

  if (!branchId || !token) {
    return (
      <Qobiq>
        <div className="xato-xabar">QR havola to'liq emas. Filial kirishidagi QR-kodni qayta skanerlang.</div>
      </Qobiq>
    );
  }

  if (holat.tur === "pin") {
    return (
      <Qobiq>
        <p style={{ margin: 0 }}>4 xonali shaxsiy PIN-kodingizni tering</p>
        {gpsXato && <div className="xato-xabar">{gpsXato}</div>}
        <PinKlaviatura pin={pin} setPin={setPin} band={false} />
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
    const qaytaPin = !["already_done", "device_mismatch", "too_many_pins", "invalid_qr", "no_device"].includes(holat.sabab);
    return (
      <Qobiq>
        <div style={{ fontSize: 48 }}>⛔</div>
        <div className="xato-xabar">{holat.matn}</div>
        {qaytaPin && (
          <button type="button" className="tugma katta" onClick={() => setHolat({ tur: "pin" })}>
            Qayta urinish
          </button>
        )}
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
      {d.xodim && <div>{d.xodim}</div>}
      <div style={{ fontSize: 28, fontVariantNumeric: "tabular-nums" }}>{d.vaqt.slice(11)}</div>
      <div className="izoh">
        {d.vaqt.slice(0, 10)} · {d.filial}
        {d.usul === "ip_fallback" ? " · Wi-Fi orqali" : d.masofa_m != null ? ` · ${Math.round(d.masofa_m)} m` : ""}
      </div>
      {y.boshqa_filial && <div className="izoh">{y.filial_izoh}</div>}
      {kechikdi && (
        <div className="xato-xabar">
          {kelish ? `Kechikish: ${y.kechikish}` : `Erta ketish: ${y.erta_ketish}`}
        </div>
      )}
      {!kelish && y.ishlangan && <div className="izoh">Bugun ishlangan vaqt: {y.ishlangan}</div>}
      {kechikdi && <SababFormasi yozuv={y} kalit={d.sabab_kaliti} />}
    </Qobiq>
  );
}
