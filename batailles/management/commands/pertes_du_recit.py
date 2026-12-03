"""Morts et blessés lus dans le récit des articles, pour les camps dont l'infobox n'en donne pas.

Seules les formules sûres sont retenues (« 1 200 tués et blessés », « les Autrichiens perdent 700 hommes »,
« les pertes françaises s'élèvent à 2 500 hommes ») et le camp doit être nommé dans la même proposition.
Les chiffres sont marqués à vérifier (page Statistiques, admin) ; la page de la bataille montre la phrase source.
L'import fait de même pour les nouvelles batailles. Les pages viennent du cache Wikimedia.

    python manage.py pertes_du_recit           # enregistre
    python manage.py pertes_du_recit --essai   # affiche sans enregistrer
"""

from django.core.management.base import BaseCommand

from batailles import wikimedia as w
from batailles.effectifs import remplir_effectifs
from batailles.importation import pertes_du_recit
from batailles.models import Bataille


class Command(BaseCommand):
    help = "Morts et blessés lus dans le récit des articles, pour les camps sans pertes dans l'infobox"

    def add_arguments(self, parser):
        parser.add_argument("--essai", action="store_true", help="Afficher sans enregistrer")

    def handle(self, *args, essai=False, **options):
        trouvees = 0
        for b in Bataille.objects.order_by("date_debut"):
            if len(b.camps or []) < 2 or (b.infobox or {}).get("source") == "texte":
                continue
            try:
                _, _, html = w.page_rendue(b.wikipedia_titre)
            except Exception as ex:  # page disparue, renommée…
                self.stderr.write(f"  {b.nom} : {ex}")
                continue
            avant = (b.infobox or {}).get("pertes_recit")
            res = pertes_du_recit(b, html, enregistrer=not essai)
            if not essai and (res or avant) and res != avant:  # seules les batailles touchées sont recalculées
                remplir_effectifs(b)
            if res:
                trouvees += 1
                camps = " ; ".join(f"camp {i} : {', '.join(t)}" for i, t in res["camps"].items())
                self.stdout.write(f"  {b.nom} — {camps}")
        self.stdout.write(f"{trouvees} bataille(s) complétée(s) d'après le récit"
                          f"{' (essai, rien enregistré)' if essai else ''}")
