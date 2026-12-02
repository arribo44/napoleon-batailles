"""Cache permanent des réponses Wikipédia / Wikidata : état, oubli d'éléments, vidage.

    python manage.py cache_wikimedia                       # nombre d'éléments et taille par table
    python manage.py cache_wikimedia --oublier Q517 "Bataille d'Eylau"   # à redemander au prochain besoin
    python manage.py cache_wikimedia --vider pages         # une table (ou toutes : --vider tout)
"""

from django.core.management.base import BaseCommand, CommandError

from batailles import cache_wikimedia as cache


class Command(BaseCommand):
    help = "Cache permanent Wikipédia / Wikidata : état (défaut), --oublier CLÉ…, --vider TABLE|tout"

    def add_arguments(self, parser):
        parser.add_argument("--oublier", nargs="+", metavar="CLÉ",
                            help="QID ou titre à oublier (toutes tables) : il sera redemandé au prochain besoin")
        parser.add_argument("--vider", choices=[*cache.TABLES, "tout"], help="Vider une table, ou tout le cache")

    def handle(self, *args, oublier=None, vider=None, **opts):
        if not cache.actif():
            raise CommandError("Cache inactif (settings.WIKIMEDIA_CACHE vaut None)")
        if oublier:
            n = sum(cache.oublier(t, oublier) for t in cache.TABLES)
            self.stdout.write(f"{n} élément(s) oublié(s)")
        if vider:
            n = cache.vider(None if vider == "tout" else vider)
            self.stdout.write(f"{n} élément(s) supprimé(s)")
        self.stdout.write(f"Cache : {cache.chemin()}")
        for table, (n, octets, debut, fin) in cache.statistiques().items():
            dates = f"  du {debut[:10]} au {fin[:10]}" if n else ""
            self.stdout.write(f"  {table:9} {n:7} élément(s)  {octets / 1e6:8.1f} Mo{dates}")
