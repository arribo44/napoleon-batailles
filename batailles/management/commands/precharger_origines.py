"""Met en cache la remontée « situé dans » (P131) des lieux de naissance français jusqu'au département,
pour la page Statistiques des militaires (qui ne lit que le cache). Relançable : ce qui est en cache est sauté.

    python manage.py precharger_origines
"""

from django.core.management.base import BaseCommand, CommandError

from batailles import wikimedia as w
from batailles.models import LieuMilitaire
from batailles.stats_militaires import Q_DEPARTEMENT


class Command(BaseCommand):
    help = "Précharge dans le cache Wikimedia les départements des lieux de naissance (P131)"

    def handle(self, *args, **opts):
        niveau = set(LieuMilitaire.objects.filter(type=LieuMilitaire.Type.NAISSANCE, lieu__pays="France")
                     .values_list("lieu__wikidata_id", flat=True))
        self.stdout.write(f"{len(niveau)} lieu(x) de naissance en France")
        vus = set()
        try:
            for profondeur in range(1, 9):
                niveau -= vus
                if not niveau:
                    break
                vus |= niveau
                ents = w.entites(niveau)  # depuis le cache, ou par lots de 50
                suivants = set()
                for e in ents.values():
                    if "missing" in e or Q_DEPARTEMENT in w.qids_de(e, "P31"):
                        continue
                    suivants.update(w.qids_de(e, "P131")[:1])
                self.stdout.write(f"  niveau {profondeur} : {len(niveau)} entité(s), {len(suivants)} à remonter")
                niveau = suivants
        except Exception as exc:
            raise CommandError(f"Réseau : {exc} (relancer pour compléter)")
