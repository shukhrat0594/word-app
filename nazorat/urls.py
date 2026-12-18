from django.urls import path

from .views import FiltrlarView, HammasiView, MatritsaView, MeningMatritsamView, TalabaKartasiView

urlpatterns = [
    path("nazorat/mening-matritsam/", MeningMatritsamView.as_view(), name="nazorat_mening_matritsam"),
    path("nazorat/filtrlar/", FiltrlarView.as_view(), name="nazorat_filtrlar"),
    path("nazorat/hammasi/", HammasiView.as_view(), name="nazorat_hammasi"),
    path("nazorat/guruhlar/<int:guruh_id>/matritsa/", MatritsaView.as_view(), name="nazorat_matritsa"),
    path("nazorat/guruhlar/<int:guruh_id>/talabalar/<int:talaba_id>/", TalabaKartasiView.as_view(),
         name="nazorat_talaba_kartasi"),
]
