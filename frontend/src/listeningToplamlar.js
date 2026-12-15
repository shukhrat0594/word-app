// Listening trainer — Short Stories'dan keyingi to'plamlar (2026-12-16):
// dailydictation.com «Conversations» (100 dars), «Spelling names» (6),
// «Numbers» (9); kontentdan foydalanishga ruxsat olingan. Short Stories
// bilan bir xil sxema (`listeningShortStories.js`): bu modul
// ListeningTrainer'dan DINAMIK yuklanadi, har to'plamning ro'yxati
// (`listeningToplamlar/<to'plam>/index.json`) va har dars matni
// (`.../darslar/NNNN.json`) alohida bo'lak — asosiy bundle'ga tushmaydi.
// Audio — autentifikatsiyalangan `/api/listening/<to'plam>/<n>/audio/`.
//
// Fayllarni qo'lda tahrirlamang — ularni yozuvchi:
//   python manage.py listening_short_stories_import --toplam <to'plam> --manba "<...\Dailydictation\<to'plam>\natija>"

const INDEKSLAR = import.meta.glob("./listeningToplamlar/*/index.json", { import: "default" });
const DARSLAR = import.meta.glob("./listeningToplamlar/*/darslar/*.json", { import: "default" });

/** To'plam sozlamalari.
 * `tekshiruv`: "soz" — so'zma-so'z (Short Stories kabi); "ixcham" — javob
 *   bitta butun satr sifatida, bo'shliq va tinish belgilarisiz solishtiriladi
 *   ("(797) 285-6959" = "797 285 6959" = "7972856959", "A K U H P" = "AKUHP").
 * `brauzerOvozi`: audio yuklanmasa brauzer ovozi o'qisinmi. Ismlar va
 *   raqamlarda yo'q: brauzer ularni harflab / raqamlab o'qimaydi, mashq
 *   ma'nosini yo'qotadi — o'rniga «audio hali yuklanmagan» xabari. */
export const TOPLAMLAR = {
  conversations: { nom: "Conversations", darajalar: ["A1", "A2", "B1"], tekshiruv: "soz", brauzerOvozi: true },
  "spelling-names": { nom: "Spelling names", darajalar: [], tekshiruv: "ixcham", brauzerOvozi: false },
  numbers: { nom: "Numbers", darajalar: [], tekshiruv: "ixcham", brauzerOvozi: false },
};

/** To'plam ro'yxatini yuklaydi va ListeningTrainer kutgan ko'rinishda
 * qaytaradi: { ROYXAT, darajalar, darsniYukla(n), audioYoli(n), tekshiruv, brauzerOvozi }. */
export async function toplamniYukla(kalit) {
  const sozlama = TOPLAMLAR[kalit];
  const yuklovchi = INDEKSLAR[`./listeningToplamlar/${kalit}/index.json`];
  const ROYXAT = yuklovchi ? await yuklovchi() : [];
  return {
    ...sozlama,
    ROYXAT,
    darsniYukla(n) {
      const d = DARSLAR[`./listeningToplamlar/${kalit}/darslar/${String(n).padStart(4, "0")}.json`];
      if (!d) return Promise.reject(new Error(`${kalit}: ${n}-dars topilmadi`));
      return d();
    },
    audioYoli: (n) => `/api/listening/${kalit}/${n}/audio/`,
  };
}
