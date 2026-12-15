from django.apps import AppConfig


class NazoratConfig(AppConfig):
    """O‘qituvchi nazorat paneli (TZ 1.3, `design/oqituvchi_panel/TZ.md`).

    `crm` statik import qilinmaydi: CRM olib tashlansa ham panel ishlaydi
    (`crm.tests.IzolyatsiyaTest`, NFT-8)."""

    name = 'nazorat'
    verbose_name = "Nazorat paneli"
