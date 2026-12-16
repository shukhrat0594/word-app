import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { tokenOl } from "./api";
import ErrorBoundary from "./components/ErrorBoundary";
import Layout, { NAMUNAVIY_MASHQLAR_OCHIQ } from "./components/Layout";
import BoshSahifa from "./pages/BoshSahifa";
import DavomatSkan from "./pages/DavomatSkan";
import Foydalanuvchilar from "./pages/Foydalanuvchilar";
import Qurilmalar from "./pages/Qurilmalar";
import Guruhlar from "./pages/Guruhlar";
import Hisobotlar from "./pages/Hisobotlar";
import ImtihonBoshqarish from "./pages/ImtihonBoshqarish";
import Kurslar from "./pages/Kurslar";
import Leaderboard from "./pages/Leaderboard";
import ListeningTrainer from "./pages/ListeningTrainer";
import Login from "./pages/Login";
import Mashqlar from "./pages/Mashqlar";
import MashqlarBoshqarish from "./pages/MashqlarBoshqarish";
import MarkazSozlash from "./pages/MarkazSozlash";
import Markazlar from "./pages/Markazlar";
import Oyinlar from "./pages/Oyinlar";
import GrammarCoach from "./pages/GrammarCoach";
import {
  HeadTeacherDashboard,
  HeadTeacherGuruhlarTalabalar,
  HeadTeacherPunktuallik,
  HeadTeacherTalabaProfil,
} from "./pages/HeadTeacher";
import Nazorat from "./pages/Nazorat";
import Profil from "./pages/Profil";
import SpeakingTrainer from "./pages/SpeakingTrainer";
import Talabalar from "./pages/Talabalar";
import Xodimlar from "./pages/Xodimlar";

function Himoyalangan({ children }) {
  return tokenOl() ? children : <Navigate to="/login" replace />;
}

export default function App() {
  return (
    <ErrorBoundary>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          {/* Matn-TZ 797: filial QR-kodi — xodim davomati. Menyusiz, telefon uchun alohida
              sahifa. Matn-TZ 822: login shart emas — xodim 4 xonali PIN teradi. */}
          <Route path="/attendance/scan" element={<DavomatSkan />} />
          <Route
            path="/"
            element={
              <Himoyalangan>
                <Layout />
              </Himoyalangan>
            }
          >
            <Route index element={<BoshSahifa />} />
            {/* 2026-07-27: "Namunaviy mashqlar" vaqtincha yopiq — bayroq
                `Layout.jsx`da, uni `true` qilish bilan bo'lim to'liq (mashqlari
                bilan) qaytadi. Yopiq holatda marshrut o'chirilmaydi, balki bosh
                sahifaga yo'naltiradi: marshrut butunlay olib tashlansa, eski
                xatcho'p yoki havola bo'sh oq sahifa berardi (sinovda shunday
                chiqdi — na nav, na kontent). */}
            <Route
              path="mashqlar"
              element={NAMUNAVIY_MASHQLAR_OCHIQ ? <Mashqlar /> : <Navigate to="/" replace />}
            />
            <Route path="mashqlar-boshqarish" element={<MashqlarBoshqarish />} />
            <Route path="ielts-boshqarish" element={<ImtihonBoshqarish manba="admin" />} />
            <Route path="ai-mashqlari" element={<ImtihonBoshqarish manba="ai" />} />
            <Route path="speaking-trainer" element={<SpeakingTrainer />} />
            <Route path="grammar-coach" element={<GrammarCoach />} />
            <Route path="listening-trainer" element={<ListeningTrainer />} />
            <Route path="kurslar" element={<Kurslar />} />
            <Route path="reyting" element={<Leaderboard />} />
            <Route path="oyinlar" element={<Oyinlar />} />
            {/* 2026-08-15: "Tarix" alohida sahifa sifatida olib tashlandi
                (natijalar endi Profil sahifasida), "Davomat" esa guruh
                ichiga ko'chdi. Marshrutlar O'CHIRILMAYDI, balki yangi
                joyga yo'naltiradi — aks holda eski xatcho'p/havola bo'sh
                oq sahifa berardi (xuddi "/mashqlar" holatidagidek). */}
            <Route path="tarix" element={<Navigate to="/profil" replace />} />
            <Route path="guruhlar" element={<Guruhlar />} />
            <Route path="davomat" element={<Navigate to="/guruhlar" replace />} />
            <Route path="hisobotlar" element={<Hisobotlar />} />
            <Route path="markazlar" element={<Markazlar />} />
            <Route path="xodimlar" element={<Xodimlar />} />
            <Route path="talabalar" element={<Talabalar />} />
            <Route path="markaz-sozlash" element={<MarkazSozlash />} />
            <Route path="foydalanuvchilar" element={<Foydalanuvchilar />} />
            {/* 2026-10-29: qurilmalar limiti, 2-tizim — hammasi bitta oynada. Eski bildirishnomalar
                "/qurilma-sorovlari"ga olib keladi — o'sha joyga yo'naltiriladi. */}
            <Route path="qurilmalar" element={<Qurilmalar />} />
            <Route path="qurilma-sorovlari" element={<Navigate to="/qurilmalar?holat=kutilmoqda" replace />} />
            <Route path="profil" element={<Profil />} />
            {/* Matn-TZ 779: Head Teacher dashboard (pages/HeadTeacher.jsx). */}
            <Route path="head-teacher" element={<HeadTeacherDashboard />} />
            <Route path="head-teacher/groups-students" element={<HeadTeacherGuruhlarTalabalar />} />
            <Route path="head-teacher/talaba/:id" element={<HeadTeacherTalabaProfil />} />
            <Route path="head-teacher/punktuallik" element={<HeadTeacherPunktuallik />} />
            {/* O‘qituvchi nazorat paneli (TZ FT-1.2). "Vazifalar" va "AI tahlil" tablari keyingi
                bosqichlarda — hozircha ularning manzili matritsaga yo‘naltiradi. */}
            <Route path="nazorat" element={<Nazorat />} />
            <Route path="nazorat/vazifalar" element={<Navigate to="/nazorat" replace />} />
            <Route path="nazorat/ai" element={<Navigate to="/nazorat" replace />} />
          </Route>
          {/* 2026-10-29: noma'lum manzil bosh sahifaga — avval butunlay oq sahifa chiqardi
              (talaba telefonida eski havola shunday ochilgan). */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </ErrorBoundary>
  );
}
