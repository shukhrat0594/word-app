import { Fragment, useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { api, mediaManzil, serverdaChiqish, tokenlarniTozala } from "../api";
import { useI18n } from "../i18n";
import { useProfil } from "../profilContext";
import { useTestRejimi } from "../testRejimiContext";
import Avatar from "./Avatar";
import IjtimoiyPanel from "./IjtimoiyPanel";
import QurilmaKalitiTaklifi from "./QurilmaKalitiTaklifi";

// 2026-07-27: "Namunaviy mashqlar" (eski "Mashqlar") bo'limi VAQTINCHA
// yopildi — hech bir rolga ko'rinmaydi. Kod, sahifa, marshrut va bazadagi
// mashqlar joyida qoladi; qayta ochish uchun shu bayroqni `true` qilish
// kifoya (App.jsx marshruti ham shu bayroqqa qaraydi).
export const NAMUNAVIY_MASHQLAR_OCHIQ = false;

// PANEL REESTRI (2026-08-09) — har panelning ikonkasi va tarjima kaliti
// BIR JOYDA. Avval bu ma'lumot beshta ro'yxatga tarqalgan edi
// (`TALABA_NAVLAR`, `OWNER_NAVLAR`, `navlarniOl` ning uch shoxi, ustiga
// `oddiy` uchun alohida filtr va owner uchun alohida qo'shimcha blok) —
// ya'ni bitta panelning ikonkasi to'rt joyda takrorlanardi.
const PANELLAR = {
  "/": { ikon: "▦", kalit: "nav_dashboard" },
  "/mashqlar": { ikon: "✎", kalit: "nav_mashqlar" },
  "/ielts-boshqarish": { ikon: "🎓", kalit: "nav_ielts_boshqarish" },
  "/ai-mashqlari": { ikon: "🤖", kalit: "nav_ai_mashqlari" },
  "/speaking-trainer": { ikon: "🎙", kalit: "nav_speaking_trainer" },
  "/grammar-coach": { ikon: "📘", kalit: "nav_grammar_coach" },
  "/listening-trainer": { ikon: "🎧", kalit: "nav_listening_trainer" },
  "/kurslar": { ikon: "📚", kalit: "nav_kurslar" },
  "/oyinlar": { ikon: "🎮", kalit: "nav_oyinlar" },
  "/reyting": { ikon: "🏆", kalit: "nav_reyting" },
  "/guruhlar": { ikon: "☰", kalit: "nav_guruhlar" },
  "/talabalar": { ikon: "🎒", kalit: "nav_talabalar" },
  "/xodimlar": { ikon: "🧑‍🏫", kalit: "nav_xodimlar" },
  "/markaz-sozlash": { ikon: "🏢", kalit: "nav_markaz_sozlama" },
  "/foydalanuvchilar": { ikon: "🧑‍🤝‍🧑", kalit: "nav_foydalanuvchilar" },
  "/qurilmalar": { ikon: "📱", kalit: "nav_qurilmalar" },
  "/hisobotlar": { ikon: "📊", kalit: "nav_hisobotlar" },
  "/profil": { ikon: "👤", kalit: "nav_profil" },
  // Matn-TZ 779: Head Teacher dashboard bo'limlari
  "/head-teacher": { ikon: "▦", kalit: "nav_ht_dashboard" },
  "/head-teacher/groups-students": { ikon: "🎒", kalit: "nav_ht_guruhlar" },
  "/head-teacher/punktuallik": { ikon: "⏱", kalit: "nav_ht_punktuallik" },
  // O‘qituvchi nazorat paneli (TZ FT-1.1, pages/Nazorat.jsx).
  "/nazorat": { ikon: "▤", kalit: "nav_nazorat" },
};

// HAR DOIM ko'rinadigan panellar (2026-08-09 qarori): foydalanuvchi
// kamida bitta sahifani ko'rishi va o'z profilini (parol, rasm)
// boshqarishi kerak. Bular "ko'rinadigan panellar" tanlovida CHIQMAYDI
// va hech qachon yashirilmaydi.
// "/head-teacher" — Head Teacher'ning bosh sahifasi (Matn-TZ 779).
// "/nazorat" — o‘qituvchining bosh sahifasi ("/" unga yo‘naltiradi). Bu ro‘yxat faqat
// rolning o‘z panellarini filtrlaydi, shuning uchun talaba va ota-onada paydo bo‘lmaydi.
export const MAJBURIY_PANELLAR = ["/", "/profil", "/head-teacher", "/nazorat"];

// ROL -> PANELLAR — QAT'IY jadval (2026-08-09, foydalanuvchi qarori:
// "rollar bo'yicha qaysi rolga qaysi panellar ko'rinishi qat'iy
// qoladi"). Bu YAGONA MANBA: menyu ham, "ko'rinadigan panellar"
// tanlovi ham shu yerdan o'qiydi.
//
// Nega kerak bo'ldi: avval tanlov ro'yxati rolga QARAMASDI — global 13
// panel chiqardi. Natijada masalan ota-onaga "Kurslar"ni belgilash
// mumkin edi, lekin ta'siri YO'Q edi (ota-ona rolida u panel umuman
// yo'q, kesishma bo'sh chiqardi) — ya'ni galochka yolg'on gapirardi.
//
// Tartib MUHIM — menyu aynan shu ketma-ketlikda chiziladi.
//
// DIQQAT: bu FAQAT navigatsiya. Backend ruxsatlari bunga tayanmaydi —
// talabaga mo'ljallangan sahifalar (Reyting, Tarix, O'yinlar) ownerga
// uning O'Z ma'lumotini ko'rsatadi, ya'ni odatda bo'sh bo'ladi.
// 2026-08-15: "/tarix" ALOHIDA panel sifatida olib tashlandi — talaba
// o'z natijalarini endi PROFIL sahifasida ko'radi (bir xil
// `NatijalarRoyxati` komponenti). "/davomat" ham olib tashlandi —
// u endi guruh ichida ochiladi (`Guruhlar.jsx`).
const TALABA_PANELLARI = [
  "/",
  ...(NAMUNAVIY_MASHQLAR_OCHIQ ? ["/mashqlar"] : []),
  "/ielts-boshqarish",
  "/ai-mashqlari",
  "/speaking-trainer",
  "/grammar-coach",
  "/listening-trainer",
  "/kurslar",
  "/oyinlar",
  "/reyting",
];

// 2026-08-21: owner menyusida shu sondan KEYINGI bandlar ("AI mashqlari"
// dan boshlab) "Qolgan bo'limlar" strelkasi ostiga yig'iladi.
// 2026-12-16: "/nazorat" qo‘shilgani uchun 9 (IELTS testlari yig‘ilmasin).
export const OWNER_ASOSIY_SONI = 9;

export const ROL_PANELLARI = {
  // 2026-08-08 talabi: "ownerga hamma panellar ko'rinsin". Avval owner
  // admin ro'yxatini olardi va Davomat/O'yinlar/Tarix/Reyting unga
  // ko'rinmasdi.
  // 2026-08-21, foydalanuvchi talabi: aniq ketma-ketlik. Birinchi 8 tasi
  // (Bosh sahifa...IELTS testlari) doim ko'rinadi, qolgan 4 tasi
  // (`OWNER_ASOSIY_SONI`dan keyingilari) menyudagi "Qolgan bo'limlar"
  // strelkasi bilan yig'iladi/ochiladi — qarang `Layout()` render qismi.
  owner: [
    "/", "/nazorat", "/hisobotlar", "/guruhlar", "/reyting", "/talabalar", "/xodimlar",
    "/kurslar", "/ielts-boshqarish",
    "/ai-mashqlari", "/speaking-trainer", "/grammar-coach", "/listening-trainer", "/oyinlar", "/foydalanuvchilar", "/qurilmalar",
    "/markaz-sozlash",
  ],
  // 2026-07-21: "Mashqlar boshqarish" (bo'lim o'zi ham yopiq), "Davomat"
  // (endi faqat o'qituvchida — u belgilaydi; hisoboti "Hisobotlar"ga
  // ko'chdi, faqat owner ko'radi) va "Markaz sozlamalari" (logo/ijtimoiy/
  // backup — 2026-08-15: backup FAQAT owner uchun bo'lgani sabab butun
  // sahifa ham owner-only qilib qoldirildi) adminda YO'Q. Sahifalari va
  // backendi joyida — kerak bo'lsa shu ro'yxatga qaytariladi.
  //
  // 2026-08-13: "/hisobotlar" adminga QO'SHILDI (foydalanuvchi talabi) —
  // lekin sahifaning o'zi (`Hisobotlar.jsx`) admin uchun FAQAT "Javobsiz
  // savollar" tabini ko'rsatadi, qolgan 3 tab (Davomat/Audit/Statistika)
  // hamon faqat owner uchun (backend ham 403 qaytaradi).
  admin: [
    "/", "/nazorat", "/guruhlar", "/talabalar", "/qurilmalar", "/xodimlar",
    "/ielts-boshqarish", "/ai-mashqlari", "/kurslar",
    "/hisobotlar",
  ],
  // Matn-TZ 861 (2026-12-17): o‘qituvchiga AI Speaking Trainer, AI Grammar Coach va
  // Listening trainer ham ochildi (backend ularni rolga qaramay har kirganga beradi).
  teacher: [
    "/", "/nazorat", "/ielts-boshqarish", "/ai-mashqlari",
    "/speaking-trainer", "/grammar-coach", "/listening-trainer", "/kurslar",
    "/guruhlar", "/talabalar",
  ],
  student: TALABA_PANELLARI,
  // "Oddiy foydalanuvchi" talaba ro'yxatidan farq qiladi: "IELTS
  // testlari" va "Kurslar" unga berilmaydi (2026-07-20 / 2026-07-21).
  // "AI mashqlari" esa OCHIQ (2026-07-27) — "Namunaviy mashqlar" yopilgach
  // unga hech qanday mashq qolmagandi; backendda ham shunday,
  // `korinadigan_testlar` unga faqat AI manbali testlarni qaytaradi.
  oddiy: TALABA_PANELLARI.filter(
    (y) => y !== "/ielts-boshqarish" && y !== "/kurslar"
  ),
  parent: ["/"],
  // Matn-TZ 759 (2026-11-25): Head Teacher — kuzatuvchi. Backend o'qish
  // so'rovlarida unga admin ma'lumotini beradi, o'zgartirishni yopadi
  // (accounts/authentication.py). Sahifalar `role === "admin"` bo'lmagani
  // uchun tahrirlash tugmalarini ko'rsatmaydi; CRM havolasi ham yo'q.
  // Matn-TZ 779 (2026-11-27): "/" o'rniga o'z dashboardi ("/" ham u yerga
  // yo'naltiradi — BoshSahifa.jsx), guruhlar/talabalar va punktuallik.
  head_teacher: [
    "/head-teacher", "/nazorat", "/head-teacher/groups-students", "/head-teacher/punktuallik",
    "/talabalar", "/kurslar", "/reyting", "/ielts-boshqarish",
    "/speaking-trainer", "/grammar-coach",
  ],
};

/** Shu foydalanuvchi roli ko'ra oladigan panellar (qat'iy jadvaldan).
 *
 * `is_owner` ROLDAN ustun: owner'ning `role` maydoni "admin" bo'lib
 * turadi (`FoydalanuvchiRolView` shunday yozadi), ya'ni rol bo'yicha
 * qaralsa owner admin ro'yxatini olib qolardi. */
// 2026-09-23 (video-TZ, Shuhrat qarori): talabalar, guruhlar va xodimlar
// CRM'ga ko'chdi — saytda faqat mashqlar qoladi. CRM yoqiq bo'lsa owner va
// admin menyusidan bu bo'limlar olib tashlanadi (ular CRM havolasi orqali
// ishlaydi). O'qituvchida QOLADI: u o'z guruhlari davomatini saytda
// belgilaydi. Sahifalar va backend joyida — CRM o'chirilsa menyu avtomatik
// avvalgi holiga qaytadi.
//
// "Talabalar" QAYTARILDI (2026-09-23, Shuhrat): unda CRM'da yo'q sayt
// amallari bor — qurilma tiklash/limiti, panel ruxsatlari, nomaqbul rasmni
// o'chirish. Talabani qo'shish va guruhga yozish baribir CRM'da.
const CRM_GA_KOCHGAN = ["/guruhlar", "/xodimlar"];

export function rolPanellariOl(role, ownerMi) {
  const kalit = ownerMi ? "owner" : role;
  const panellar = ROL_PANELLARI[kalit] || ROL_PANELLARI.student;
  if (import.meta.env.VITE_CRM === "1" && (kalit === "owner" || kalit === "admin")) {
    return panellar.filter((y) => !CRM_GA_KOCHGAN.includes(y));
  }
  return panellar;
}

/** "Ko'rinadigan panellar" tanlovida chiqadigan ro'yxat — shu rolning
 * panellari, majburiylari (Bosh sahifa/Profil) olib tashlangan holda.
 * Ya'ni ro'yxatda faqat HAQIQATAN ta'sir qiladigan panellar turadi. */
export function panelTanloviOl(role, ownerMi) {
  return rolPanellariOl(role, ownerMi)
    .filter((yol) => !MAJBURIY_PANELLAR.includes(yol))
    .map((yol) => ({ yol, kalit: PANELLAR[yol].kalit }));
}

/** Yo'l ro'yxatini menyu elementlariga aylantiradi (ikon + tarjima
 * kaliti reestrdan). Ota-onaning "Bosh sahifa" ikonkasi ATAYLAB
 * boshqacha (👪) — u yerda bu sahifa farzandlar ro'yxati. */
function menyuQur(yollar, role) {
  return yollar.map((yol) => ({
    yol,
    ikon: yol === "/" && role === "parent" ? "👪" : PANELLAR[yol].ikon,
    kalit: PANELLAR[yol].kalit,
  }));
}

/** Ilova ichidagi bildirishnomalar (2026-08-08). Manbalari: owner'ga
 * `CHANGELOG.md` relizlari (backend: `accounts/relizlar.py`), har kimga
 * — profil rasmi o'chirilgani haqidagi ogohlantirish (2026-08-09).
 *
 * Faqat sarlavhadagi qo'ng'iroq va ochiladigan ro'yxat; so'rov FAQAT
 * ochilganda va sahifa birinchi yuklanganda yuboriladi (davomiy so'rov
 * qilmaymiz — reliz kuniga bir marta ham chiqmaydi). */
/** CHANGELOG bo'limini bandlar ro'yxatiga aylantiradi.
 *
 * To'liq markdown kutubxonasi SHART EMAS: manba faqat bizning
 * `CHANGELOG.md` va u atigi ikki narsadan foydalanadi — "- " bandlari
 * va **qalin** ta'kid. Fayl 72 belgida qattiq o'raladi, shuning uchun
 * bandning davomi keyingi qatorlarda keladi — ularni birlashtiramiz,
 * aks holda matn tasodifiy joylarda uzilib ko'rinardi. */
function bandlarniAjrat(matn) {
  const bandlar = [];
  for (const qator of (matn || "").split("\n")) {
    const tozalangan = qator.trim().replace(/\*\*/g, "");
    if (!tozalangan) continue;
    if (tozalangan.startsWith("- ")) bandlar.push(tozalangan.slice(2));
    else if (bandlar.length) bandlar[bandlar.length - 1] += ` ${tozalangan}`;
    else bandlar.push(tozalangan);
  }
  return bandlar;
}

function Bildirishnomalar({ t }) {
  const [ochiq, setOchiq] = useState(false);
  const [malumot, setMalumot] = useState(null);
  const qutiRef = useRef(null);

  function yukla() {
    api("/api/bildirishnomalar/").then(setMalumot).catch(() => {});
  }

  useEffect(() => {
    yukla();
  }, []);

  // Tashqariga bosilsa yopilsin.
  useEffect(() => {
    if (!ochiq) return undefined;
    function tashqariga(e) {
      if (qutiRef.current && !qutiRef.current.contains(e.target)) setOchiq(false);
    }
    window.addEventListener("mousedown", tashqariga);
    return () => window.removeEventListener("mousedown", tashqariga);
  }, [ochiq]);

  async function hammasiniOqilganQil() {
    try {
      await api("/api/bildirishnomalar/", { method: "POST", body: { hammasi: true } });
      yukla();
    } catch {
      // Belgilash muvaffaqiyatsiz bo'lsa ham ro'yxat ko'rinib turadi —
      // bu faqat "o'qilgan" bayrog'i, muhim ma'lumot yo'qolmaydi.
    }
  }

  // Havolali bildirishnoma ustiga bosilsa: o'qilgan deb belgilanadi va o'sha sahifaga o'tiladi.
  // Faqat sayt ichidagi yo'l ("/..." — backend ham shunday beradi); CRM boshqa ilova, shuning
  // uchun u yerga to'liq sahifa yuklash bilan o'tiladi.
  async function ochish(b) {
    if (!b.havola || !b.havola.startsWith("/") || b.havola.startsWith("//")) return;
    if (!b.oqilgan) {
      try {
        await api("/api/bildirishnomalar/", { method: "POST", body: { id: b.id } });
      } catch {
        // belgilanmasa ham o'tish davom etadi
      }
    }
    window.location.href = b.havola;
  }

  const oqilmagan = malumot?.oqilmagan || 0;
  const royxat = malumot?.bildirishnomalar || [];

  return (
    <div ref={qutiRef} style={{ position: "relative" }}>
      <button
        className="tema-tugma"
        onClick={() => setOchiq((v) => !v)}
        aria-label={t("bildirishnomalar")}
        title={t("bildirishnomalar")}
      >
        🔔
        {oqilmagan > 0 && (
          <span
            style={{
              position: "absolute", top: 0, right: 0, minWidth: 16, height: 16,
              padding: "0 3px", borderRadius: 8, background: "var(--xato)",
              color: "#fff", fontSize: 10, lineHeight: "16px", fontWeight: 700,
            }}
          >
            {oqilmagan}
          </span>
        )}
      </button>
      {ochiq && (
        <div
          style={{
            position: "absolute", top: "100%", right: 0, marginTop: 6, width: 340,
            maxHeight: 420, overflowY: "auto", background: "var(--sirt)",
            border: "1px solid var(--chiziq)", borderRadius: 10, padding: 10,
            boxShadow: "0 6px 24px rgba(0,0,0,0.25)",
            // Kurslar sahifasidagi yuklash qoplamasi 1000 da — ustida tursin.
            zIndex: 1200,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 6 }}>
            <strong>{t("bildirishnomalar")}</strong>
            {oqilmagan > 0 && (
              <button className="tugma ikkinchi kichik" onClick={hammasiniOqilganQil}>
                {t("bildirishnoma_hammasi_oqildi")}
              </button>
            )}
          </div>
          {royxat.length === 0 ? (
            <div className="izoh">{t("bildirishnoma_yoq")}</div>
          ) : (
            royxat.map((b) => (
              <div
                key={b.id}
                onClick={b.havola ? () => ochish(b) : undefined}
                role={b.havola ? "link" : undefined}
                tabIndex={b.havola ? 0 : undefined}
                onKeyDown={b.havola ? (e) => { if (e.key === "Enter") ochish(b); } : undefined}
                title={b.havola ? t("bildirishnoma_ochish") : undefined}
                style={{
                  padding: "8px 0", borderTop: "1px solid var(--chiziq)",
                  opacity: b.oqilgan ? 0.6 : 1,
                  cursor: b.havola ? "pointer" : "default",
                }}
              >
                <div style={{ fontWeight: 700, marginBottom: 4 }}>
                  {b.oqilgan ? "" : "• "}{b.sarlavha}{b.havola ? " →" : ""}
                </div>
                <ul className="izoh" style={{ margin: 0, paddingLeft: 18 }}>
                  {bandlarniAjrat(b.matn).map((band, k) => (
                    <li key={k} style={{ marginBottom: 3 }}>{band}</li>
                  ))}
                </ul>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}

export default function Layout() {
  const { til, tilniQoy, t } = useI18n();
  const navigate = useNavigate();
  const { profil, yangila: profilniYangila, xato: profilXato } = useProfil();
  const { testFaol } = useTestRejimi();
  const [menyuOchiq, setMenyuOchiq] = useState(false);
  // 2026-08-21, foydalanuvchi talabi: owner menyusida birinchi 8 bandi
  // (Bosh sahifa...IELTS testlari) doim ko'rinadi, qolganlari
  // ("AI mashqlari"dan boshlab) shu holat bilan yig'ilgan/ochiq —
  // sarlavha panelini yopib-ochadigan strelka (`panel-yigish`) bilan
  // bir xil g'oyada, lekin bu FAQAT menyu bandlarining pastki qismini
  // yashiradi/ko'rsatadi.
  const [qolganPanellarOchiq, setQolganPanellarOchiq] = useState(false);
  // 2026-08-21, foydalanuvchi talabi: "Chiqish" bosilganda brauzerning
  // standart confirm() oynasi emas, saytning o'z ichidagi kichik modal
  // oynasi chiqsin — "Ha" saytdan chiqaradi, "Yo'q" oynani yopadi.
  const [chiqishTasdiqOchiq, setChiqishTasdiqOchiq] = useState(false);
  // 2026-08-18, foydalanuvchi talabi: yon panelni YIG'IB qo'yish (ekran
  // joyi kengaysin), keyin qaytarish uchun alohida tugma. Tanlov
  // localStorage'da saqlanadi — har sahifa yangilanganda qayta yig'ish
  // shart emas. Faqat KENG ekran uchun: mobil (<900px) da panel
  // allaqachon "☰" orqali chiqadi/yopiladi.
  const [panelYigilgan, setPanelYigilgan] = useState(
    () => localStorage.getItem("panel_yigilgan") === "1",
  );

  function panelniAlmashtir() {
    setPanelYigilgan((v) => {
      localStorage.setItem("panel_yigilgan", v ? "0" : "1");
      return !v;
    });
  }

  // 2026-08-19, foydalanuvchi talabi: uzun ism-familiya yon panelda 2
  // qatorga sig'sin, kerak bo'lsa shrift kichrayadi (avval har harfda
  // sinib, uch qatorga bo'linib ketardi — `overflow-wrap: anywhere`).
  const ismUzunmi = (profil?.ism || "").length > 16;
  const markazNomi = profil?.markaz?.name || "Utmost o'quv markazi";
  // Owner markazga biriktirilmagan (markaz=null) — shu holatda ham standart
  // logo ko'rsatiladi, umumiy "U" harfiga tushib qolmasin.
  const markazLogo = profil?.markaz?.logo_url
    ? mediaManzil(profil.markaz.logo_url)
    : "/logo.jpg";
  useEffect(() => {
    if (profil?.markaz?.brend_rang) {
      document.documentElement.style.setProperty("--sariq", profil.markaz.brend_rang);
    }
  }, [profil]);

  // Brauzer tab sarlavhasi va favicon — markaz nomi/logotipiga moslanadi.
  // 2026-08-19, foydalanuvchi talabi: sarlavhada FAQAT markaz nomi
  // chiqsin — avval "{nom} — IELTS platforma" qo'shimchasi bor edi.
  useEffect(() => {
    document.title = markazNomi;
    if (markazLogo) {
      let ikon = document.querySelector('link[rel="icon"]');
      if (!ikon) {
        ikon = document.createElement("link");
        ikon.rel = "icon";
        document.head.appendChild(ikon);
      }
      ikon.type = "";
      ikon.href = markazLogo;
    }
  }, [markazNomi, markazLogo, t]);

  // Menyu QAT'IY rol jadvalidan quriladi (`ROL_PANELLARI`) — "Markazlar"
  // bo'limi ataylab hech bir rolda yo'q (2026-07-21, sahifa/backend
  // joyida), "Faoliyat tarixi" esa alohida bo'lim emas, "Hisobotlar"
  // ichiga ko'chgan.
  // 2026-08-21, foydalanuvchi talabi: "Profil" endi ALOHIDA menyu
  // bandi sifatida chiqarilmaydi — chap panel yuqorisidagi ism-familiya
  // (avatar) allaqachon profilga olib boradi, ikkalasi ortiqcha edi.
  // Zaxira eslatmasi (2026-09-03) — faqat owner uchun, faqat yuklab
  // olinmagan zaxira bo'lsa. Yengil so'rov: bitta yozuv yoki `null`.
  const [zaxiraTasma, setZaxiraTasma] = useState(null);
  const [zaxiraBand, setZaxiraBand] = useState(false);

  useEffect(() => {
    if (!profil?.is_owner) {
      setZaxiraTasma(null);
      return;
    }
    api("/api/zaxiralar/holat/")
      .then((r) => setZaxiraTasma(r.yuklab_olinmagan || null))
      .catch(() => {});
  }, [profil?.is_owner]);

  async function zaxiraniYuklabOl() {
    if (!zaxiraTasma) return;
    setZaxiraBand(true);
    try {
      const { apiFayluniYuklab } = await import("../api");
      await apiFayluniYuklab(`/api/zaxiralar/${zaxiraTasma.id}/yuklab-olish/`);
      setZaxiraTasma(null);
    } catch {
      // Xato bo'lsa tasma joyida qoladi — owner qayta urinib ko'radi.
    } finally {
      setZaxiraBand(false);
    }
  }

  const navlar = menyuQur(rolPanellariOl(profil?.role, profil?.is_owner), profil?.role);

  // 2026-08-05, foydalanuvchi qarori: rolga QO'SHIMCHA cheklov — owner
  // yoki admin bu foydalanuvchiga "korinadigan_panellar" belgilagan
  // bo'lsa (backend ruxsat tekshiruvlari o'zgarmaydi, bu FAQAT
  // navigatsiyani qo'shimcha toraytiradi), faqat shu ro'yxatdagi
  // yo'llar ko'rsatiladi. Owner O'ZIGA bu cheklovni qo'llamaydi (aks
  // holda o'zini panellardan mahrum qilib qo'yishi mumkin edi).
  // `MAJBURIY_PANELLAR` har doim qoladi.
  const yakuniyNavlar =
    !profil?.is_owner && profil?.korinadigan_panellar
      ? navlar.filter(
          (n) =>
            MAJBURIY_PANELLAR.includes(n.yol) ||
            profil.korinadigan_panellar.includes(n.yol)
        )
      : navlar;

  /** Bitta menyu bandi (NavLink) — owner'ning yig'iladigan qolgan
   * qismida ham, oddiy ro'yxatda ham bir xil ishlatiladi. */
  // CRM / Moliya (2026-09-15) — ALOHIDA ilova (frontend/src-crm).
  // `NavLink` EMAS, oddiy <a>: boshqa bundle, to'liq sahifa yuklanishi
  // kerak. Menyuda Bosh sahifadan keyin turadi (2026-09-16).
  //
  // `import.meta.env.VITE_CRM` build PAYTIDA almashtiriladi: bayroq
  // `.env.development` va `.env.production` da 1 (2026-09-16 dan prodda
  // ham yoqiq). Railway'da VITE_CRM=0 qo'yilsa bu blok bundle'ga UMUMAN
  // kirmaydi (CSS bilan yashirilmaydi — mavjud bo'lmaydi).
  //
  // CRM butunlay olib tashlansa — shu blokni, `{crmHavola}` joyini va
  // i18n'dagi `nav_crm` satrini o'chirish yetarli.
  const crmHavola =
    import.meta.env.VITE_CRM === "1" &&
    (profil?.is_owner || profil?.role === "admin") ? (
      <a className="nav-tugma" href="/crm">
        <span className="nav-ikon">💰</span>
        {t("nav_crm")}
      </a>
    ) : null;

  function NavBandi({ n }) {
    return (
      <NavLink
        to={n.yol}
        end={n.yol === "/" || n.yol === "/head-teacher"}
        className={({ isActive }) =>
          "nav-tugma" + (isActive ? " aktiv" : "") + (testFaol ? " nofaol" : "")
        }
        title={testFaol ? t("test_faol_navigatsiya_yoq") : undefined}
        onClick={(e) => {
          // 2026-07-30 talabi: test yechilayotganda boshqa bo'limga
          // o'tish MUMKIN EMAS — havola DOM'da qoladi (fokusdan
          // chiqib ketmasin), lekin bosilganda hech qayerga
          // yubormaydi, faqat sababini tushuntiradi.
          if (testFaol) {
            e.preventDefault();
            window.alert(t("test_faol_navigatsiya_yoq"));
            return;
          }
          setMenyuOchiq(false);
        }}
      >
        <span className="nav-ikon">{n.ikon}</span>
        {t(n.kalit)}
      </NavLink>
    );
  }

  function temaAlmash() {
    const r = document.documentElement;
    const hozirgi =
      r.dataset.theme ||
      (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    r.dataset.theme = hozirgi === "dark" ? "light" : "dark";
    localStorage.setItem("tema", r.dataset.theme);
  }

  function chiqish() {
    if (testFaol) {
      window.alert(t("test_faol_navigatsiya_yoq"));
      return;
    }
    setChiqishTasdiqOchiq(true);
  }

  async function chiqishniTasdiqla() {
    // Avval serverga aytamiz (kalit bekor qilinadi), keyin mahalliy
    // tozalash. Server so'rovi muvaffaqiyatsiz bo'lsa ham chiqish
    // davom etadi — `serverdaChiqish` xatoni o'zi yutadi.
    await serverdaChiqish();
    tokenlarniTozala();
    navigate("/login");
  }

  return (
    <div className={"qobiq" + (panelYigilgan ? " panel-yigilgan" : "")}>
      <div
        className={"menyu-parda" + (menyuOchiq ? " ochiq" : "")}
        onClick={() => setMenyuOchiq(false)}
      />
      <nav className={"sidebar" + (menyuOchiq ? " ochiq" : "")}>
        {/* 2026-08-09 talabi: bu yerda markaz nomi/logotipi emas, FOYDALANUVCHINING
            o'zi ko'rinadi — profil rasmi va ism-familiyasi, ustiga bosilganda o'z
            profiliga o'tadi. Markaz nomi topbar sarlavhasida, logotipi esa brauzer
            tab ikonkasida qoladi (yuqoridagi `markazLogo` shu uchun saqlanadi). */}
        <div className="sidebar-bosh">
        <Link to="/profil" className="logo" onClick={() => setMenyuOchiq(false)}>
          <Avatar rasmUrl={profil?.rasm_url} olcham={38} sarlavha={t("nav_profil")} />
          <div className="logo-nom">
            {/* Ism-familiya alohida "qutida" 2 qatorga cheklanadi (ortig'i
                "..." bilan kesiladi) — rol yorlig'i (OWNER va h.k.) shu
                cheklovdan TASHQARIDA, doim to'liq ko'rinadi. */}
            <span className={"logo-nom-matn" + (ismUzunmi ? " logo-nom-kichik" : "")}>
              {profil?.ism || t("platforma")}
            </span>
            {/* 2026-07-29 talabi: foydalanuvchi qaysi rol nazari bilan
                ko'rayotganini aniqlash uchun — ayniqsa owner "Ko'rish
                rejimi"da bo'lganda, ekranda qaysi profilni sinab
                ko'rayotganini unutmasligi uchun. */}
            {profil && (
              <small className="rol-korsatkich">
                {profil.is_owner ? t("rol_owner") : t(`rol_${profil.role}`)}
              </small>
            )}
          </div>
        </Link>
        <button
          className="panel-yigish"
          onClick={panelniAlmashtir}
          title={t("panel_yigish")}
          aria-label={t("panel_yigish")}
        >
          «
        </button>
        </div>
        {yakuniyNavlar.map((n, i) => {
          // 2026-08-21, foydalanuvchi talabi: owner menyusida 8-banddan
          // (IELTS testlari) keyingilari strelka bilan yig'ilgan/ochiq
          // holatda turadi. Boshqa rollarda hammasi doim ko'rinadi.
          if (profil?.is_owner && i === OWNER_ASOSIY_SONI) {
            return (
              <div key="qolgan-panellar-blok">
                <button
                  className="nav-tugma nav-yigish-tugmasi"
                  onClick={() => setQolganPanellarOchiq((v) => !v)}
                >
                  <span className="nav-ikon">{qolganPanellarOchiq ? "▾" : "▸"}</span>
                  {t("nav_qolgan_bolimlar")}
                </button>
                {qolganPanellarOchiq && <NavBandi n={n} />}
              </div>
            );
          }
          if (profil?.is_owner && i > OWNER_ASOSIY_SONI && !qolganPanellarOchiq) {
            return null;
          }
          // CRM / Moliya — Bosh sahifadan KEYIN (2026-09-16, Shuhrat).
          if (i === 0) {
            return (
              <Fragment key={n.yol}>
                <NavBandi n={n} />
                {crmHavola}
              </Fragment>
            );
          }
          return <NavBandi key={n.yol} n={n} />;
        })}
        <div style={{ flex: 1 }} />
        <button className="nav-tugma" onClick={chiqish}>
          <span className="nav-ikon">⇥</span>
          {t("nav_chiqish")}
        </button>
      </nav>

      <div className="asosiy">
        <header className="topbar">
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <button
              className="menyu-tugma"
              onClick={() => setMenyuOchiq((v) => !v)}
              aria-label="Menyu"
            >
              ☰
            </button>
            {/* Yon panel yig'ilgan bo'lsa — uni qaytaradigan tugma. */}
            <button
              className="panel-ochish"
              onClick={panelniAlmashtir}
              title={t("panel_ochish")}
              aria-label={t("panel_ochish")}
            >
              »
            </button>
            <h1>{markazNomi}</h1>
          </div>
          <div className="topbar-ong">
            <div className="til-guruh" role="group" aria-label="Til">
              {["uz", "ru", "en"].map((t2) => (
                <button
                  key={t2}
                  className={til === t2 ? "aktiv" : ""}
                  onClick={() => tilniQoy(t2)}
                >
                  {t2.toUpperCase()}
                </button>
              ))}
            </div>
            {/* 2026-08-09: avval faqat owner'ga ko'rinardi (yagona manba
                reliz xabari edi). Endi har kimga — "Ogohlantirish" turi
                qo'shildi (profil rasmi o'chirilganda egasiga boradi). */}
            {profil && <Bildirishnomalar t={t} />}
            <button className="tema-tugma" onClick={temaAlmash} aria-label="Tema">
              ◐
            </button>
          </div>
        </header>
        <main className="kontent">
          {/* Zaxira eslatmasi — ATAYLAB bildirishnomalar qo'ng'irog'ida
              EMAS, alohida joyda (2026-09-03, foydalanuvchi talabi:
              "bu tavsiyani odatiy xabar chiqadigan joyda emas, alohida
              joy qilish kerak, owner hali beckupni yuklab olmagan
              bo'lsa ovnerga ko'rsatib tursin"). Yuklab olinmagan zaxira
              bo'lsa tasma turadi, yuklab olingach o'zi yo'qoladi. */}
          {zaxiraTasma && (
            <div className="zaxira-tasma">
              <span>
                <strong>{zaxiraTasma.sana}</strong> {t("zaxira_tasma")}
              </span>
              <button
                type="button"
                className="tugma kichik"
                disabled={zaxiraBand}
                onClick={zaxiraniYuklabOl}
              >
                {t("zaxira_tasma_tugma")}
              </button>
            </div>
          )}
          {!profil && profilXato && (
            <div className="karta parol-ogohlantirish">
              {t("profil_yuklanmadi")}{" "}
              <button type="button" className="tugma kichik" onClick={profilniYangila}>
                {t("qayta_urinish")}
              </button>
            </div>
          )}
          <QurilmaKalitiTaklifi />
          {profil && !profil.parol_bormi && (
            <div className="karta parol-ogohlantirish">
              {t("parol_ogohlantirish")}{" "}
              <NavLink to="/profil">{t("parol_qoy")}</NavLink>
            </div>
          )}
          <Outlet />
        </main>
        <IjtimoiyPanel havolalar={profil?.markaz?.ijtimoiy} />
      </div>
      {chiqishTasdiqOchiq && (
        <div className="oyin-modal-fon" onClick={() => setChiqishTasdiqOchiq(false)}>
          <div className="tasdiq-modal" onClick={(e) => e.stopPropagation()}>
            <p>{t("chiqish_tasdiq")}</p>
            <div style={{ display: "flex", gap: 10, justifyContent: "center" }}>
              <button className="tugma ikkinchi" onClick={() => setChiqishTasdiqOchiq(false)}>
                {t("yoq")}
              </button>
              <button className="tugma" onClick={chiqishniTasdiqla}>
                {t("ha")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
