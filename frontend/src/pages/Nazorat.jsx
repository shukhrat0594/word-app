// O‘qituvchi nazorat paneli (TZ: design/oqituvchi_panel/TZ.md, FT-1, FT-2, FT-9) — faqat o‘qish.
// Backend: nazorat/views.py — /api/nazorat/filtrlar/, .../guruhlar/{g}/matritsa/,
// .../guruhlar/{g}/talabalar/{t}/. Hamma raqam serverda hisoblanadi; bu sahifa faqat ko‘rsatadi.
//
// Filtrlar URL’da: guruh, dan, gacha, bolim, holat, q va ochiq karta uchun talaba —
// havolani ulashish va F5 dan keyin holat saqlanadi. Noto‘g‘ri qiymat URL’dan olib tashlanadi
// (standart ishlaydi). Guruh almashsa talaba tozalanadi.
import { useCallback, useEffect, useRef, useState } from "react";
import { Navigate, useSearchParams } from "react-router-dom";
import XatolikHolati from "../components/XatolikHolati";
import NzAfsona from "../components/nazorat/NzAfsona";
import NzEtiborRoyxati from "../components/nazorat/NzEtiborRoyxati";
import NzFiltrlar from "../components/nazorat/NzFiltrlar";
import NzKpi from "../components/nazorat/NzKpi";
import NzMatritsa from "../components/nazorat/NzMatritsa";
import NzTalabaKartasi from "../components/nazorat/NzTalabaKartasi";
import {
  HAMMASI, sanaKorinishi, sanaTogrimi, soatKorinishi, toldir, toshkentBugun, useKechiktirilgan, useNzMalumot,
} from "../components/nazorat/yordamchi";
import { useI18n } from "../i18n";
import { useProfil } from "../profilContext";

// Panelni ko‘radigan rollar (TZ 2.1). Owner — `is_owner` bilan. Qolganlar "/" ga qaytadi
// (ularning "/" i panelga yo‘naltirmaydi — sikl yo‘q).
const PANEL_ROLLARI = ["admin", "teacher", "head_teacher"];

export default function Nazorat() {
  const { profil } = useProfil();
  if (!profil) return null;
  if (!profil.is_owner && !PANEL_ROLLARI.includes(profil.role)) return <Navigate to="/" replace />;
  return <NazoratPaneli oqituvchi={profil.role === "teacher"} />;
}

function NazoratPaneli({ oqituvchi }) {
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const f = useNzMalumot("/api/nazorat/filtrlar/");
  const filtrlar = f.malumot;
  const [xabar, setXabar] = useState("");
  const bugun = toshkentBugun();

  const p = (k) => params.get(k) || "";
  const guruhlar = filtrlar?.guruhlar || [];
  const guruhTogri = p("guruh") === HAMMASI || guruhlar.some((g) => String(g.id) === p("guruh"));
  const qiymat = filtrlar && {
    guruhId: guruhTogri ? p("guruh") : guruhlar[0] ? String(guruhlar[0].id) : "",
    dan: sanaTogrimi(p("dan")) ? p("dan") : filtrlar.standart_davr.dan,
    gacha: sanaTogrimi(p("gacha")) ? p("gacha") : filtrlar.standart_davr.gacha,
    bolim: filtrlar.bolimlar.includes(p("bolim")) ? p("bolim") : "all",
    holat: filtrlar.holatlar.includes(p("holat")) ? p("holat") : "all",
  };
  const q = p("q");
  const talabaId = /^\d+$/.test(p("talaba")) ? p("talaba") : "";

  /** URL parametrlarini o‘zgartiradi: bo‘sh yoki standart qiymat — o‘chiriladi. */
  const ozgartir = useCallback((yangilar) => {
    setParams((oldingi) => {
      const n = new URLSearchParams(oldingi);
      Object.entries(yangilar).forEach(([k, v]) => {
        if (v === "" || v == null || ((k === "bolim" || k === "holat") && v === "all")) n.delete(k);
        else n.set(k, v);
      });
      if ("guruh" in yangilar && !("talaba" in yangilar)) n.delete("talaba");
      return n;
    }, { replace: true });
  }, [setParams]);

  // Noto‘g‘ri guruh / bo‘lim / holat / sana / talaba — URL’dan olib tashlanadi, standart ishlaydi.
  useEffect(() => {
    if (!filtrlar) return;
    const ol = (k) => params.get(k);
    const notogri = [];
    if (ol("guruh") && ol("guruh") !== HAMMASI && !filtrlar.guruhlar.some((g) => String(g.id) === ol("guruh"))) {
      notogri.push("guruh", "talaba");
    }
    if (ol("bolim") && !filtrlar.bolimlar.includes(ol("bolim"))) notogri.push("bolim");
    if (ol("holat") && !filtrlar.holatlar.includes(ol("holat"))) notogri.push("holat");
    if (ol("dan") && !sanaTogrimi(ol("dan"))) notogri.push("dan");
    if (ol("gacha") && !sanaTogrimi(ol("gacha"))) notogri.push("gacha");
    if (ol("talaba") && !/^\d+$/.test(ol("talaba"))) notogri.push("talaba");
    if (notogri.length) {
      setParams((oldingi) => {
        const n = new URLSearchParams(oldingi);
        notogri.forEach((k) => n.delete(k));
        return n;
      }, { replace: true });
    }
  }, [filtrlar, params, setParams]);

  // Qidiruv: maydon darhol yangilanadi, URL va so‘rov — 300 ms dan keyin.
  const [qMatn, setQMatn] = useState(q);
  const kechQ = useKechiktirilgan(qMatn, 300);
  const oldingiKechQ = useRef(kechQ);
  useEffect(() => {
    if (oldingiKechQ.current === kechQ) return;
    oldingiKechQ.current = kechQ;
    ozgartir({ q: kechQ.trim() });
  }, [kechQ, ozgartir]);

  // Matn-TZ 865: «Hammasi» — barcha guruhlar bo‘yicha KPI va «E’tibor talab» ro‘yxati (matritsasiz).
  const hammasi = qiymat?.guruhId === HAMMASI;
  const [etiborOchiq, setEtiborOchiq] = useState(false);
  const matritsaYoli = qiymat?.guruhId
    ? hammasi
      ? `/api/nazorat/hammasi/?${new URLSearchParams({
        dan: qiymat.dan, gacha: qiymat.gacha, bolim: qiymat.bolim, q,
      })}`
      : `/api/nazorat/guruhlar/${qiymat.guruhId}/matritsa/?${new URLSearchParams({
        dan: qiymat.dan, gacha: qiymat.gacha, bolim: qiymat.bolim, holat: qiymat.holat, q,
      })}`
    : null;
  const m = useNzMalumot(matritsaYoli);
  const d = m.malumot;

  const kartaniYop = useCallback(() => ozgartir({ talaba: "" }), [ozgartir]);
  const talabaTopilmadi = useCallback(() => {
    setXabar(t("nazorat_talaba_topilmadi"));
    ozgartir({ talaba: "" });
  }, [ozgartir, t]);

  if (f.xato) {
    if (f.xato.status === 403) return <div className="karta izoh">{t("nazorat_ruxsat_yoq")}</div>;
    return <XatolikHolati xabar={t("nazorat_xato")} qaytaUrin={f.qaytaYukla} tugma={t("nazorat_qayta")} />;
  }
  if (!filtrlar) return <div className="yuklanmoqda">{t("nazorat_yuklanmoqda")}</div>;

  const sarlavha = (
    <div className="nz-sarlavha">
      <h2>{t("nazorat_sarlavha")}</h2>
      {d && <span className="izoh">{t("nazorat_yangilangan")}: {soatKorinishi(d.yangilangan)}</span>}
    </div>
  );

  if (guruhlar.length === 0) {
    return (
      <div className="nz-sahifa">
        {sarlavha}
        <div className="karta nz-bosh-holat">{t(oqituvchi ? "nazorat_guruh_yoq" : "nazorat_faol_guruh_yoq")}</div>
      </div>
    );
  }

  const filtrBor = qiymat.holat !== "all" || q !== "";

  return (
    <div className="nz-sahifa">
      {sarlavha}
      <NzFiltrlar
        filtrlar={filtrlar}
        qiymat={qiymat}
        qMatn={qMatn}
        setQMatn={setQMatn}
        ozgartir={ozgartir}
        bugun={bugun}
      />

      {xabar && (
        <div className="nz-xabar" role="status">
          <span>{xabar}</span>
          <button type="button" className="nz-yopish" onClick={() => setXabar("")} aria-label={t("nazorat_yopish")}>
            ✕
          </button>
        </div>
      )}

      {m.xato && (
        <XatolikHolati
          xabar={t(m.xato.status === 404 ? "nazorat_guruh_topilmadi" : "nazorat_xato")}
          qaytaUrin={m.qaytaYukla}
          tugma={t("nazorat_qayta")}
        />
      )}
      {!d && !m.xato && <div className="yuklanmoqda">{t("nazorat_yuklanmoqda")}</div>}

      {d && !m.xato && hammasi && (
        <div className="nz-malumot" style={{ opacity: m.yuklanmoqda ? 0.6 : 1 }} aria-busy={m.yuklanmoqda}>
          <NzKpi kpi={d.kpi} onEtibor={() => setEtiborOchiq((o) => !o)} etiborOchiq={etiborOchiq} />
          <div className="karta nz-matritsa-karta">
            <h3 className="nz-etibor-sarlavha">{t(etiborOchiq ? "nazorat_etibor_royxat" : "nazorat_guruh_hammasi")}</h3>
            <p className="izoh nz-matritsa-izoh">
              {toldir(t("nazorat_hammasi_izoh"), { sana: sanaKorinishi(d.davr.gacha), n: d.guruhlar_soni })}
              {etiborOchiq && ` · ${t("nazorat_etibor_royxat_izoh")}`}
            </p>
            {etiborOchiq ? (
              <NzEtiborRoyxati
                talabalar={d.talabalar}
                onTalaba={(guruhId, id) => ozgartir({ guruh: String(guruhId), talaba: String(id) })}
              />
            ) : (
              <div className="nz-bosh-holat">{t("nazorat_hammasi_kartani_bos")}</div>
            )}
          </div>
        </div>
      )}

      {d && !m.xato && !hammasi && (
        <div className="nz-malumot" style={{ opacity: m.yuklanmoqda ? 0.6 : 1 }} aria-busy={m.yuklanmoqda}>
          <NzKpi kpi={d.kpi} />

          <div className="karta nz-matritsa-karta">
            <div className="tab-guruh nz-tablar" role="tablist">
              <button type="button" role="tab" aria-selected="true" className="aktiv">
                {t("nazorat_tab_matritsa")}
              </button>
            </div>
            <p className="izoh nz-matritsa-izoh">
              {toldir(t("nazorat_matritsa_sarlavha"), { sana: sanaKorinishi(d.davr.gacha) })}
            </p>

            {d.ustunlar.length === 0 && d.talabalar.length > 0 && (
              <div className="nz-bosh-holat">{t("nazorat_ustun_yoq")}</div>
            )}
            {d.talabalar.length === 0 ? (
              <div className="nz-bosh-holat">{t(filtrBor ? "nazorat_filtr_bosh" : "nazorat_oquvchi_yoq")}</div>
            ) : (
              <NzMatritsa
                ustunlar={d.ustunlar}
                talabalar={d.talabalar}
                rejim={d.guruh?.rejim}
                onTalaba={(id) => ozgartir({ talaba: String(id) })}
              />
            )}
            <NzAfsona />
          </div>
        </div>
      )}

      {talabaId && qiymat.guruhId && !hammasi && (
        <NzTalabaKartasi
          key={`${qiymat.guruhId}:${talabaId}`}
          guruhId={qiymat.guruhId}
          talabaId={talabaId}
          dan={qiymat.dan}
          gacha={qiymat.gacha}
          onYop={kartaniYop}
          onTopilmadi={talabaTopilmadi}
        />
      )}
    </div>
  );
}
