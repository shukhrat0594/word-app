// Listening trainer — «Short Stories» diktanti (2026-12-14): 289 ta dars,
// haqiqiy audio bilan (dailydictation.com, kontentdan foydalanishga ruxsat
// olingan).
//
// Bu modul ListeningTrainer'dan DINAMIK (`import()`) yuklanadi — ya'ni u
// ham, ro'yxat ham asosiy bundle'ga tushmaydi:
//   * `shortStories/index.json` (ro'yxat) — shu modul bilan bitta bo'lakda,
//     «Short Stories» birinchi marta tanlanganda bir marta yuklanadi;
//   * `shortStories/darslar/NNNN.json` — har biri alohida bo'lak (hash'li
//     nom bilan, brauzer uzoq keshlaydi), faqat dars ochilganda yuklanadi.
// Audio esa bu yerda emas: u yopiq saqlash joyida, autentifikatsiyalangan
// `/api/listening/short-stories/<n>/audio/` orqali beriladi.
//
// Fayllarni qo'lda tahrirlamang — ularni yozuvchi:
//   python manage.py listening_short_stories_import --manba "<...\Dailydictation\natija>"
// Papka hali bo'lmasa (import qilinmagan) — ro'yxat bo'sh, build buzilmaydi.

const INDEX = import.meta.glob("./shortStories/index.json", { eager: true, import: "default" });
const DARSLAR = import.meta.glob("./shortStories/darslar/*.json", { import: "default" });

/** [{ n, nom, daraja ("A1".."C1" | null), bolim (son | null), qismlar_soni }] */
export const ROYXAT = INDEX["./shortStories/index.json"] ?? [];

export const SS_DARAJALAR = ["A1", "A2", "B1", "B2", "C1"];

/** Dars matni: { n, nom, daraja, qismlar: [{ matn, bosh, oxir }] } —
 * `bosh`/`oxir` soniyada, dars audiosiga nisbatan. */
export function darsniYukla(n) {
  const yuklovchi = DARSLAR[`./shortStories/darslar/${String(n).padStart(4, "0")}.json`];
  if (!yuklovchi) return Promise.reject(new Error(`Short Stories: ${n}-dars topilmadi`));
  return yuklovchi();
}

export function audioYoli(n) {
  return `/api/listening/short-stories/${n}/audio/`;
}
