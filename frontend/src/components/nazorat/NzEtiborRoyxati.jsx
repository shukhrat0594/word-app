// Matn-TZ 865: «Hammasi» rejimida «E’tibor talab» o‘quvchilar ro‘yxati — barcha guruhlar bo‘yicha.
// Qatorni bosish shu o‘quvchining guruhini tanlab, kartasini ochadi.
import { useI18n } from "../../i18n";
import { sanaKorinishi } from "./yordamchi";

export default function NzEtiborRoyxati({ talabalar, onTalaba }) {
  const { t } = useI18n();
  if (talabalar.length === 0) {
    return <div className="nz-bosh-holat">{t("nazorat_etibor_royxat_bosh")}</div>;
  }
  return (
    <div className="nz-etibor-oram">
      <table className="nz-etibor-jadval">
        <thead>
          <tr>
            <th>{t("nazorat_ustun_oquvchi")}</th>
            <th>{t("nazorat_guruh")}</th>
            <th>{t("nazorat_etibor_sabab")}</th>
            <th>{t("nazorat_etibor_oxirgi")}</th>
          </tr>
        </thead>
        <tbody>
          {talabalar.map((r) => (
            <tr key={`${r.guruh.id}:${r.id}`}>
              <td>
                <button type="button" className="nz-ism" onClick={() => onTalaba(r.guruh.id, r.id)}>
                  <b>{r.ism}</b>
                </button>
              </td>
              <td>{r.guruh.nomi}</td>
              <td>{r.sabablar.map((s) => t(`nazorat_sabab_${s}`)).join(", ")}</td>
              <td>{r.oxirgi_natija ? sanaKorinishi(r.oxirgi_natija) : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
