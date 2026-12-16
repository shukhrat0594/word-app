// 2026-08-15: tarmoq xatosida (.catch) "abadiy yuklanmoqda" holatidan
// chiqish uchun umumiy komponent — xabar + qayta urinish tugmasi.
// 2026-12-16: ixtiyoriy `tugma` — tugma matni (tarjima qilingan sahifalar uchun); berilmasa avvalgidek.
export default function XatolikHolati({ xabar, qaytaUrin, tugma }) {
  return (
    <div className="yuklanmoqda" style={{ textAlign: "center" }}>
      <p>{xabar || "Ma'lumot yuklanmadi"}</p>
      <button className="tugma" onClick={qaytaUrin}>
        {tugma || "Qayta urinish"}
      </button>
    </div>
  );
}
