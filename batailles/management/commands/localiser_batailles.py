"""Position approximative des batailles sans coordonnées, d'après leur lieu Wikidata (P276).

Pour les batailles déjà importées ; l'import le fait de lui-même pour les nouvelles. Voir
importation.coordonnees_du_lieu pour les lieux retenus (assez précis, nommés dans la bataille).

    python manage.py localiser_batailles           # complète les batailles sans coordonnées
    python manage.py localiser_batailles --essai   # affiche sans enregistrer
"""

from django.core.management.base import BaseCommand

from batailles import wikimedia as w
from batailles.importation import coordonnees_du_lieu
from batailles.models import Bataille


class Command(BaseCommand):
    help = "Position approximative (lieu Wikidata P276) des batailles sans coordonnées"

    def add_arguments(self, parser):
        parser.add_argument("--essai", action="store_true", help="Afficher sans enregistrer")

    def handle(self, *args, essai=False, **options):
        batailles = list(Bataille.objects.filter(latitude__isnull=True))
        ents = w.entites({b.wikidata_id for b in batailles})
        trouvees, restent = 0, []
        for b in batailles:
            liens = ((b.infobox or {}).get("general", {}).get("Lieu") or {}).get("liens", [])
            lat, lon = coordonnees_du_lieu(ents.get(b.wikidata_id) or {}, b.nom, b.lieu, liens)
            if lat is None:
                restent.append(b)
                continue
            trouvees += 1
            self.stdout.write(f"  {b.nom} : {lat:.4f}, {lon:.4f}")
            if not essai:
                b.latitude, b.longitude, b.coordonnees_approx = lat, lon, True
                b.save(update_fields=["latitude", "longitude", "coordonnees_approx"])
        self.stdout.write(f"{trouvees} bataille(s) localisée(s){' (essai, rien enregistré)' if essai else ''}, "
                          f"{len(restent)} sans lieu assez précis :")
        for b in restent:
            self.stdout.write(f"  - {b.nom} ({b.lieu.splitlines()[0][:60] if b.lieu else 'lieu inconnu'})")
