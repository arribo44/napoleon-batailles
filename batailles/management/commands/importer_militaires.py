from django.core.management.base import BaseCommand, CommandError

from batailles.importation import MARECHAUX_EMPIRE, importer_militaires
from batailles.models import Militaire


class Command(BaseCommand):
    help = (
        "Ajoute des militaires hors import de bataille : titres fr.wikipedia ou QID Wikidata, "
        "ou --marechaux pour les 26 maréchaux d'Empire. Avec --completer, construit ensuite leur chronologie "
        "et leur fiche (décès, descendance, liens), puis le graphe Réseau."
    )

    def add_arguments(self, parser):
        parser.add_argument("ids", nargs="*", help="Titre Wikipédia (« André Masséna ») ou QID (Q242609)")
        parser.add_argument("--marechaux", action="store_true", help="Les 26 maréchaux d'Empire")
        parser.add_argument("--completer", action="store_true",
                            help="Chronologie et fiche (décès, descendance, liens) des militaires ajoutés")

    def handle(self, *args, ids, marechaux, completer, **opts):
        ids = list(ids) + (MARECHAUX_EMPIRE if marechaux else [])
        if not ids:
            raise CommandError("Indiquez des titres, des QID ou --marechaux")
        ajoutes, deja, non_trouves = importer_militaires(ids, journal=self.stdout.write)
        self.stdout.write(self.style.SUCCESS(
            f"{len(ajoutes)} ajouté(s), {len(deja)} déjà en base, {len(non_trouves)} introuvable(s)"))
        if marechaux:
            n = Militaire.objects.filter(categorie=Militaire.Categorie.MARECHAL).count()
            self.stdout.write(f"Maréchaux d'Empire en base : {n}")
        if completer and ajoutes:
            from batailles.chronologie import construire_chronologie
            from batailles.fiche import completer_fiche, liens_entre_personnes, liens_wikidata
            from batailles.graphe import construire_graphe
            for m in ajoutes:
                try:
                    construire_chronologie(m, journal=self.stdout.write)
                    m.refresh_from_db()
                    completer_fiche(m, journal=self.stdout.write)
                except Exception as exc:
                    self.stderr.write(self.style.ERROR(f"{m.nom} : {exc}"))
            liens_wikidata(ajoutes, journal=self.stdout.write)
            liens_entre_personnes(journal=self.stdout.write)
            construire_graphe(journal=self.stdout.write)
