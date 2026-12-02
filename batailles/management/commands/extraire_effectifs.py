from django.core.management.base import BaseCommand

from batailles.effectifs import remplir_effectifs
from batailles.models import Bataille


class Command(BaseCommand):
    help = ("Recalcule les chiffres « Forces en présence » / « Pertes » à partir des infobox déjà "
            "stockées (aucun appel réseau). Sans argument : toutes les batailles.")

    def add_arguments(self, parser):
        parser.add_argument("ids", nargs="*", type=int, help="pk des batailles (comme dans /batailles/3/)")

    def handle(self, *args, ids, **opts):
        qs = Bataille.objects.filter(pk__in=ids) if ids else Bataille.objects.all()
        total = verif = 0
        for b in qs:
            lignes = remplir_effectifs(b)
            n_verif = sum(1 for l in lignes if l.a_verifier)
            total, verif = total + len(lignes), verif + n_verif
            self.stdout.write(f"{b.nom} : {len(lignes)} chiffres" + (f", dont {n_verif} à vérifier" if n_verif else ""))
        self.stdout.write(self.style.SUCCESS(f"{total} chiffres extraits ({verif} à vérifier dans l'admin)"))
