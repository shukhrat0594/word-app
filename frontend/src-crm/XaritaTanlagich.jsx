// Filial nuqtasini xaritadan bosib tanlash. Tashqi kutubxonasiz: OpenStreetMap
// plitkalari Web Mercator bo'yicha joylanadi. Sudrab surish, +/− va g'ildirak bilan
// kattalashtirish; bir marta bosish — nuqtani tanlash. Radius aylana bilan ko'rsatiladi.
import { useEffect, useRef, useState } from "react";

const PLITKA = 256;
const BALANDLIK = 320;
const MIN_Z = 3;
const MAX_Z = 19;
const TOSHKENT = { lat: 41.311081, lng: 69.240562 };

function pikselga(lat, lng, z) {
  const n = PLITKA * 2 ** z;
  const s = Math.sin((Math.max(-85.05, Math.min(85.05, lat)) * Math.PI) / 180);
  return {
    x: ((lng + 180) / 360) * n,
    y: (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * n,
  };
}

function koordinataga(x, y, z) {
  const n = PLITKA * 2 ** z;
  const lng = (x / n) * 360 - 180;
  const lat = (Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / n))) * 180) / Math.PI;
  return { lat, lng: ((((lng + 180) % 360) + 360) % 360) - 180 };
}

function raqam(v) {
  const n = Number(v);
  return v !== "" && v !== null && v !== undefined && Number.isFinite(n) ? n : null;
}

export default function XaritaTanlagich({ kenglik, uzunlik, radius, onTanla }) {
  const lat = raqam(kenglik);
  const lng = raqam(uzunlik);
  const bor = lat !== null && lng !== null && Math.abs(lat) <= 90 && Math.abs(lng) <= 180;

  const [markaz, setMarkaz] = useState(bor ? { lat, lng } : TOSHKENT);
  const [z, setZ] = useState(bor ? 17 : 12);
  const [kenglikPx, setKenglikPx] = useState(480);
  const quti = useRef(null);
  const sudrash = useRef(null);
  const oxirgiTanlov = useRef(null);

  // Konteyner kengligi
  useEffect(() => {
    const el = quti.current;
    if (!el) return undefined;
    const olch = () => setKenglikPx(el.clientWidth || 480);
    olch();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(olch) : null;
    ro?.observe(el);
    return () => ro?.disconnect();
  }, []);

  // Koordinata tashqaridan o'zgarsa (qo'lda yozildi, "Hozirgi joylashuvim", havola) —
  // xaritani o'sha nuqtaga suramiz. Xaritaning o'zida bosilgan nuqtada surmaymiz.
  useEffect(() => {
    if (!bor) return;
    const kalit = `${lat},${lng}`;
    if (oxirgiTanlov.current === kalit) return;
    setMarkaz({ lat, lng });
  }, [bor, lat, lng]);

  // G'ildirak bilan kattalashtirish (sahifa aylanmasligi uchun passive: false).
  // Noutbukning sensorli paneli bitta surishda o'nlab hodisa yuboradi — har 250 ms da
  // ko'pi bilan bir pog'ona; gorizontal surish (deltaY = 0) masshtabga tegmaydi.
  useEffect(() => {
    const el = quti.current;
    if (!el) return undefined;
    let oxirgi = 0;
    const g = (e) => {
      e.preventDefault();
      if (!e.deltaY) return;
      const hozir = Date.now();
      if (hozir - oxirgi < 250) return;
      oxirgi = hozir;
      setZ((x) => Math.max(MIN_Z, Math.min(MAX_Z, x + (e.deltaY < 0 ? 1 : -1))));
    };
    el.addEventListener("wheel", g, { passive: false });
    return () => el.removeEventListener("wheel", g);
  }, []);

  const w = kenglikPx;
  const h = BALANDLIK;
  const m = pikselga(markaz.lat, markaz.lng, z);
  const chap = m.x - w / 2;
  const tepa = m.y - h / 2;
  const soni = 2 ** z;

  const plitkalar = [];
  for (let tx = Math.floor(chap / PLITKA); tx <= Math.floor((chap + w) / PLITKA); tx++) {
    for (let ty = Math.floor(tepa / PLITKA); ty <= Math.floor((tepa + h) / PLITKA); ty++) {
      if (ty < 0 || ty >= soni) continue;
      const x = ((tx % soni) + soni) % soni;
      plitkalar.push(
        <img
          key={`${z}/${tx}/${ty}`}
          src={`https://tile.openstreetmap.org/${z}/${x}/${ty}.png`}
          alt=""
          draggable={false}
          style={{ position: "absolute", left: tx * PLITKA - chap, top: ty * PLITKA - tepa, width: PLITKA, height: PLITKA, userSelect: "none" }}
        />
      );
    }
  }

  function bosildi(e) {
    const r = quti.current.getBoundingClientRect();
    const k = koordinataga(chap + e.clientX - r.left, tepa + e.clientY - r.top, z);
    const yangi = { kenglik: k.lat.toFixed(8), uzunlik: k.lng.toFixed(8) };
    oxirgiTanlov.current = `${Number(yangi.kenglik)},${Number(yangi.uzunlik)}`;
    onTanla(yangi.kenglik, yangi.uzunlik);
  }

  function pastga(e) {
    if (e.button !== 0) return;
    sudrash.current = { x: e.clientX, y: e.clientY, mx: m.x, my: m.y, surildi: false };
    e.currentTarget.setPointerCapture?.(e.pointerId);
  }

  function harakat(e) {
    const s = sudrash.current;
    if (!s) return;
    const dx = e.clientX - s.x;
    const dy = e.clientY - s.y;
    if (!s.surildi && Math.hypot(dx, dy) < 4) return;
    s.surildi = true;
    const k = koordinataga(s.mx - dx, s.my - dy, z);
    setMarkaz({ lat: k.lat, lng: k.lng });
  }

  function yuqoriga(e) {
    const s = sudrash.current;
    sudrash.current = null;
    if (s && !s.surildi) bosildi(e);
  }

  let belgi = null;
  if (bor) {
    const p = pikselga(lat, lng, z);
    let x = p.x - chap;
    const dunyo = PLITKA * soni;
    if (x < -dunyo / 2) x += dunyo;
    if (x > dunyo / 2) x -= dunyo;
    const y = p.y - tepa;
    const metrPx = (156543.03392 * Math.cos((lat * Math.PI) / 180)) / soni;
    const r = raqam(radius) ? raqam(radius) / metrPx : 0;
    belgi = (
      <>
        {r > 0 && (
          <div style={{
            position: "absolute", left: x - r, top: y - r, width: 2 * r, height: 2 * r, borderRadius: "50%",
            background: "rgba(79,70,229,0.15)", border: "2px solid rgba(79,70,229,0.8)", pointerEvents: "none",
          }} />
        )}
        <div style={{
          position: "absolute", left: x - 8, top: y - 8, width: 16, height: 16, borderRadius: "50%",
          background: "#dc2626", border: "3px solid #fff", boxShadow: "0 0 4px rgba(0,0,0,.5)", pointerEvents: "none",
        }} />
      </>
    );
  }

  const tugma = {
    width: 30, height: 30, border: "1px solid #ccc", background: "#fff", borderRadius: 4,
    fontSize: 18, lineHeight: "26px", cursor: "pointer", padding: 0,
  };

  return (
    <div
      ref={quti}
      onPointerDown={pastga}
      onPointerMove={harakat}
      onPointerUp={yuqoriga}
      onPointerCancel={() => { sudrash.current = null; }}
      style={{
        position: "relative", width: "100%", height: h, overflow: "hidden", borderRadius: 8,
        border: "1px solid #ddd", background: "#e5e7eb", cursor: "crosshair", touchAction: "none",
      }}
    >
      {plitkalar}
      {belgi}
      <div
        style={{ position: "absolute", right: 8, top: 8, display: "grid", gap: 4 }}
        onPointerDown={(e) => e.stopPropagation()}
        onPointerUp={(e) => e.stopPropagation()}
      >
        <button type="button" style={tugma} aria-label="Kattalashtirish" onClick={() => setZ((x) => Math.min(MAX_Z, x + 1))}>+</button>
        <button type="button" style={tugma} aria-label="Kichiklashtirish" onClick={() => setZ((x) => Math.max(MIN_Z, x - 1))}>−</button>
      </div>
      <div
        style={{ position: "absolute", right: 0, bottom: 0, background: "rgba(255,255,255,.8)", fontSize: 11, padding: "1px 4px" }}
        onPointerDown={(e) => e.stopPropagation()}
        onPointerUp={(e) => e.stopPropagation()}
      >
        © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a>
      </div>
    </div>
  );
}
