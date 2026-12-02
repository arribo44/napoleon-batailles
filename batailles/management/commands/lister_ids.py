from django.core.management.base import BaseCommand
from django.db.models import F

from batailles.models import Bataille, Militaire

LISTES = {
    "batailles": "pk de toutes les batailles, par date",
    "militaires": "pk de tous les militaires",
    "sans-entourage": "pk des militaires dont l'entourage n'est pas fait",
    "sans-fiche": "pk des militaires dont la fiche (décès, descendance, liens) n'est pas faite",
    "titres": "titres Wikipédia des batailles déjà en base",
    "sans-resume": "pk des batailles sans résumé (courte description)",
}


class Command(BaseCommand):
    help = "Écrit une liste d'identifiants, un par ligne, pour les scripts batch (batch/lancer.sh)."

    def add_arguments(self, parser):
        parser.add_argument("liste", choices=list(LISTES), help=" ; ".join(f"{k} : {v}" for k, v in LISTES.items()))

    def handle(self, *args, liste, **opts):
        if liste == "batailles":
            valeurs = Bataille.objects.order_by(F("date_debut").asc(nulls_last=True), "pk").values_list("pk", flat=True)
        elif liste == "militaires":
            valeurs = Militaire.objects.order_by("pk").values_list("pk", flat=True)
        elif liste == "sans-entourage":
            valeurs = Militaire.objects.filter(entourage_maj__isnull=True).order_by("pk").values_list("pk", flat=True)
        elif liste == "sans-fiche":
            valeurs = Militaire.objects.filter(fiche_maj__isnull=True).order_by("pk").values_list("pk", flat=True)
        elif liste == "sans-resume":
            valeurs = Bataille.objects.filter(resume="").order_by("pk").values_list("pk", flat=True)
        else:
            valeurs = Bataille.objects.order_by("pk").values_list("wikipedia_titre", flat=True)
        for v in valeurs:
            self.stdout.write(str(v))
