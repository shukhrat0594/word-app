from django.urls import path

from . import views
from .listening_audio_boshqaruv import (
    ListeningAudioHolatView,
    ListeningAudioSaqlashView,
    ListeningAudioUmumiyYuklashView,
    ListeningAudioYuklashView,
)
from .listening_short_stories import ListeningAudioView
from .listening_vazifalar import ListeningNatijaView, ListeningVazifaDetailView, ListeningVazifalarView

urlpatterns = [
    # Matn-TZ 901: darajaga biriktirilgan Listening trainer vazifalari va natijalari.
    path("listening-vazifalar/", ListeningVazifalarView.as_view(), name="listening_vazifalar"),
    path("listening-vazifalar/<int:pk>/", ListeningVazifaDetailView.as_view(), name="listening_vazifa_detail"),
    path("listening-natija/", ListeningNatijaView.as_view(), name="listening_natija"),
    path(
        "mashqlar-boshqaruv/",
        views.MashqBoshqaruvView.as_view(),
        name="mashq_boshqaruv",
    ),
    path(
        "mashqlar-boshqaruv/<int:pk>/",
        views.MashqBoshqaruvDetailView.as_view(),
        name="mashq_boshqaruv_detail",
    ),
    path("mashqlar/", views.MashqListView.as_view(), name="mashq_list"),
    path("mashqlar/<int:pk>/", views.MashqDetailView.as_view(), name="mashq_detail"),
    path("mashqlar/<int:pk>/audio/", views.MashqAudioView.as_view(), name="mashq_audio"),
    path("mashqlar/<int:pk>/rasm/", views.MashqRasmView.as_view(), name="mashq_rasm"),
    path(
        "listening/short-stories/<int:n>/audio/",
        ListeningAudioView.as_view(),
        name="listening_short_stories_audio",
    ),
    # Boshqa to'plamlar (conversations, spelling-names, numbers) — 2026-12-16.
    path(
        "listening/<slug:toplam>/<int:n>/audio/",
        ListeningAudioView.as_view(),
        name="listening_toplam_audio",
    ),
    # Audiolarni saytdan saytga ko'chirish — faqat owner (2026-12-16).
    path("listening-audio/holat/", ListeningAudioHolatView.as_view(), name="listening_audio_holat"),
    path(
        "listening-audio/yuklash/",
        ListeningAudioUmumiyYuklashView.as_view(),
        name="listening_audio_umumiy_yuklash",
    ),
    path(
        "listening-audio/<slug:toplam>/saqlash/<int:qism>/",
        ListeningAudioSaqlashView.as_view(),
        name="listening_audio_saqlash",
    ),
    path(
        "listening-audio/<slug:toplam>/yuklash/",
        ListeningAudioYuklashView.as_view(),
        name="listening_audio_yuklash",
    ),
    path(
        "mashqlar/<int:pk>/yechish/",
        views.MashqYechishView.as_view(),
        name="mashq_yechish",
    ),
    path(
        "imtihon/testlar-boshqaruv/",
        views.ImtihonBoshqaruvView.as_view(),
        name="imtihon_boshqaruv",
    ),
    path(
        "imtihon/testlar-boshqaruv/<int:pk>/",
        views.ImtihonBoshqaruvDetailView.as_view(),
        name="imtihon_boshqaruv_detail",
    ),
    path(
        "imtihon/javobsiz-hisobot/",
        views.JavobsizSavollarHisobotiView.as_view(),
        name="imtihon_javobsiz_hisobot",
    ),
    path(
        "imtihon/javobsiz-hisobot/<int:pk>/",
        views.JavobsizSavollarMashqView.as_view(),
        name="imtihon_javobsiz_mashq",
    ),
    path(
        "imtihon/javobsiz-hisobot/<int:pk>/javob-kiritish/",
        views.JavobsizSavollarJavobKiritishView.as_view(),
        name="imtihon_javobsiz_javob_kiritish",
    ),
    path(
        "imtihon/mashq-generatsiya/",
        views.MashqGeneratsiyaView.as_view(),
        name="imtihon_mashq_generatsiya",
    ),
    path(
        "imtihon/<int:pk>/listening-davom/",
        views.ListeningDavomEttirishView.as_view(),
        name="imtihon_listening_davom",
    ),
    path(
        "imtihon/papkalar/",
        views.TestPapkaBoshqaruvView.as_view(),
        name="imtihon_papkalar",
    ),
    path(
        "imtihon/papkalar/<int:pk>/",
        views.TestPapkaDetailView.as_view(),
        name="imtihon_papka_detail",
    ),
    path(
        "imtihon/papkalar/<int:pk>/eksport/",
        views.TestPapkaEksportView.as_view(),
        name="imtihon_papka_eksport",
    ),
    path(
        "imtihon/papkalar/<int:pk>/mock-yaratish/",
        views.PapkadanMockYaratishView.as_view(),
        name="imtihon_papka_mock_yaratish",
    ),
    path(
        "imtihon/testlar-boshqaruv-zip/",
        views.ImtihonZipBoshqaruvView.as_view(),
        name="imtihon_boshqaruv_zip",
    ),
    path(
        "imtihon/testlar-boshqaruv-pdf/",
        views.ImtihonPdfBoshqaruvView.as_view(),
        name="imtihon_boshqaruv_pdf",
    ),
    path(
        "imtihon/testlar-boshqaruv/<int:pk>/eksport/",
        views.ImtihonEksportView.as_view(),
        name="imtihon_eksport",
    ),
    path(
        "imtihon/testlar-import/",
        views.ImtihonImportView.as_view(),
        name="imtihon_import",
    ),
    path(
        "imtihon/qism-boshqaruv/<int:pk>/",
        views.TestQismiFayllarBoshqaruvView.as_view(),
        name="imtihon_qism_boshqaruv",
    ),
    path(
        "imtihon/qism-boshqaruv/<int:pk>/pozitsiya-aniqla/",
        views.QismPozitsiyaAniqlashView.as_view(),
        name="imtihon_qism_pozitsiya_aniqla",
    ),
    path("imtihon/testlar/", views.ImtihonListView.as_view(), name="imtihon_list"),
    path("imtihon/testlar/<int:pk>/", views.ImtihonDetailView.as_view(), name="imtihon_detail"),
    path(
        "imtihon/testlar/<int:pk>/yechish/",
        views.ImtihonYechishView.as_view(),
        name="imtihon_yechish",
    ),
    path(
        "imtihon/testlar/<int:pk>/yozgap-tekshirish/",
        views.ImtihonYozGapTekshirishView.as_view(),
        name="imtihon_yozgap_tekshirish",
    ),
    path("imtihon/qism/<int:pk>/audio/", views.TestQismAudioView.as_view(), name="imtihon_qism_audio"),
    path("imtihon/qism/<int:pk>/rasm/", views.TestQismRasmView.as_view(), name="imtihon_qism_rasm"),
    path("imtihon-mock/", views.ImtihonMockRoyxatiView.as_view(), name="imtihon_mock_royxat"),
    path("imtihon-mock/papkalar/", views.MockPapkalarView.as_view(), name="imtihon_mock_papkalar"),
    path("imtihon-mock/yaratish/", views.ImtihonMockYaratishView.as_view(), name="imtihon_mock_yaratish"),
    path("imtihon-mock/<int:pk>/", views.ImtihonMockDetailView.as_view(), name="imtihon_mock_detail"),
    path(
        "imtihon-mock/<int:pk>/boshlash/",
        views.ImtihonMockBoshlashView.as_view(),
        name="imtihon_mock_boshlash",
    ),
    path(
        "imtihon-mock/yechim/<int:pk>/",
        views.ImtihonMockYechimView.as_view(),
        name="imtihon_mock_yechim",
    ),
]
