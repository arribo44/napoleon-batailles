"""Position des batailles sans coordonnées Wikidata, pour les batailles déjà importées.

1. Carte de l'infobox Wikipédia (ligne « Coordonnées ») : position exacte.
2. Sinon, lieu de la bataille (importation.coordonnees_du_lieu) : position approximative.
L'import fait de même pour les nouvelles batailles. Les coordonnées saisies à la main ne sont jamais touchées.

    python manage.py localiser_batailles           # complète les batailles sans position ou approximatives
    python manage.py localiser_batailles --essai   # affiche sans enregistrer
"""

from django.core.management.base import BaseCommand
from django.db.models import Q

from batailles import wikimedia as w
from batailles.importation import coordonnees_du_lieu
from batailles.models import Bataille


class Command(BaseCommand):
    help = "Position des batailles sans coordonnées : carte de l'infobox, sinon lieu de la bataille (approximatif)"

    def add_arguments(self, parser):
        parser.add_argument("--essai", action="store_true", help="Afficher sans enregistrer")

    def handle(self, *args, essai=False, **options):
        batailles = list(Bataille.objects.filter(Q(latitude__isnull=True) | Q(coordonnees_approx=True))
                         .exclude(coordonnees_manuelles=True).order_by("date_debut"))
        ents = w.entites({b.wikidata_id for b in batailles})
        exactes, approx, restent = 0, 0, []
        for b in batailles:
            lat = lon = None
            try:
                _, _, html = w.page_rendue(b.wikipedia_titre)
                lat, lon = w.parser_infobox(html).get("coordonnees") or (None, None)
            except ValueError:
                pass  # pas d'infobox
            est_approx = lat is None
            if est_approx:
                liens = ((b.infobox or {}).get("general", {}).get("Lieu") or {}).get("liens", [])
                lat, lon = coordonnees_du_lieu(ents.get(b.wikidata_id) or {}, b.nom, b.lieu, liens)
            if lat is None:
                restent.append(b)
                continue
            if est_approx and b.coordonnees_approx and (b.latitude, b.longitude) == (lat, lon):
                approx += 1
                continue  # déjà fait
            exactes += not est_approx
            approx += est_approx
            self.stdout.write(f"  {b.nom} : {lat:.4f}, {lon:.4f}{' (approximative)' if est_approx else ' (carte de l’infobox)'}")
            if not essai:
                b.latitude, b.longitude, b.coordonnees_approx = lat, lon, est_approx
                b.save(update_fields=["latitude", "longitude", "coordonnees_approx"])
        self.stdout.write(f"{exactes} position(s) d'après la carte de l'infobox, {approx} approximative(s)"
                          f"{' (essai, rien enregistré)' if essai else ''} ; {len(restent)} sans position :")
        for b in restent:
            self.stdout.write(f"  - {b.nom} ({b.wikidata_id})")
