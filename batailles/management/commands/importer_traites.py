from django.core.management.base import BaseCommand, CommandError

from batailles.models import Guerre
from batailles.traites import importer_traites_guerre, trouver_guerre


class Command(BaseCommand):
    help = (
        "Importe les traités, paix, armistices et conventions d'une guerre de la base (pk, QID ou nom), "
        "ou de toutes avec --toutes. Sources : liens de l'article de la guerre et de ses batailles, Wikidata (P361)."
    )

    def add_arguments(self, parser):
        parser.add_argument("guerres", nargs="*", help="« Guerre de la deuxième coalition », 3 ou Q26749")
        parser.add_argument("--toutes", action="store_true", help="Toutes les guerres de la base")

    def handle(self, *args, guerres, toutes, **opts):
        if toutes:
            choix = list(Guerre.objects.all())
        elif guerres:
            choix = []
            for terme in guerres:
                g = trouver_guerre(terme)
                if g is None:
                    raise CommandError(f"Guerre introuvable : {terme} (importez d'abord une de ses batailles)")
                choix.append(g)
        else:
            raise CommandError("Indiquez une guerre ou --toutes")
        for g in choix:
            importer_traites_guerre(g, journal=self.stdout.write)
