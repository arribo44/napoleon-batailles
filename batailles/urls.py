from django.urls import path

from . import views

urlpatterns = [
    path("", views.accueil, name="accueil"),
    path("batailles/", views.liste_batailles, name="batailles"),
    path("batailles/<int:pk>/", views.bataille_detail, name="bataille_detail"),
    path("traites/", views.traites, name="traites"),
    path("traites/<int:pk>/", views.traite_detail, name="traite_detail"),
    path("militaires/", views.militaires, name="militaires"),
    path("marechaux/", views.militaires, {"page": "marechaux"}, name="marechaux"),
    path("souverains/", views.militaires, {"page": "souverains"}, name="souverains"),
    path("statistiques/", views.statistiques, name="statistiques"),
    path("statistiques/militaires/", views.statistiques_militaires, name="statistiques_militaires"),
    path("statistiques/distinctions/", views.statistiques_distinctions, name="statistiques_distinctions"),
    path("reseau/", views.reseau, name="reseau"),
    path("controle/", views.controle, name="controle"),
    path("militaires/<int:pk>/", views.militaire_detail, name="militaire_detail"),
]
