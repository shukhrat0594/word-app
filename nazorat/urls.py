from django.urls import path

from .views import FiltrlarView, MatritsaView, TalabaKartasiView

urlpatterns = [
    path("nazorat/filtrlar/", FiltrlarView.as_view(), name="nazorat_filtrlar"),
    path("nazorat/guruhlar/<int:guruh_id>/matritsa/", MatritsaView.as_view(), name="nazorat_matritsa"),
    path("nazorat/guruhlar/<int:guruh_id>/talabalar/<int:talaba_id>/", TalabaKartasiView.as_view(),
         name="nazorat_talaba_kartasi"),
]
