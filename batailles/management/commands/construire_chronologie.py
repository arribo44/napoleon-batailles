from django.core.management.base import BaseCommand, CommandError

from batailles.chronologie import construire_chronologie
from batailles.models import Militaire


class Command(BaseCommand):
    help = (
        "Construit la chronologie de militaires à partir de leur article Wikipédia et de Wikidata. "
        "Arguments : identifiants (ex. 33, comme dans /militaires/33/) ou QID Wikidata. "
        "Un militaire déjà traité (chronologie, ou entourage avec --entourage) est passé, sauf avec --force."
    )

    def add_arguments(self, parser):
        parser.add_argument("ids", nargs="*", help="pk du militaire ou QID Wikidata (Q52927)")
        parser.add_argument("--tous", action="store_true", help="Tous les militaires (sauf ceux déjà traités, sans --force)")
        parser.add_argument("--manquants", action="store_true", help="Synonyme de --tous (conservé par compatibilité)")
        parser.add_argument("--entourage", action="store_true",
                            help="Extraire aussi les lieux et personnes liés (famille, citations de l'article)")
        parser.add_argument("--force", action="store_true",
                            help="Refaire même les militaires déjà traités")

    def handle(self, *args, ids, tous, manquants, entourage, force, **opts):
        if ids:
            pks = [i for i in ids if i.isdigit()]
            qids = [i.upper() for i in ids if not i.isdigit()]
            qs = Militaire.objects.filter(pk__in=pks) | Militaire.objects.filter(wikidata_id__in=qids)
        elif tous or manquants:
            qs = Militaire.objects.all()
        else:
            raise CommandError("Indiquez des identifiants, --tous ou --manquants")

        # Déjà traité : la chronologie existe (et l'entourage, s'il est demandé)
        champ = "entourage_maj" if entourage else "chronologie_maj"
        deja = [] if force else list(qs.filter(**{f"{champ}__isnull": False}).order_by("nom"))
        if deja:
            quoi = "chronologie et entourage déjà faits" if entourage else "chronologie déjà faite"
            if ids:
                for m in deja:
                    self.stdout.write(f"{m.nom} : {quoi} le {getattr(m, champ):%d/%m/%Y}, passé (--force pour refaire)")
            else:
                self.stdout.write(f"{len(deja)} militaire(s) passé(s) : {quoi} (--force pour refaire)")
        a_faire = qs.exclude(pk__in=[m.pk for m in deja]).order_by("nom")

        erreurs = 0
        for m in a_faire:
            try:
                construire_chronologie(m, avec_entourage=entourage, journal=self.stdout.write)
            except Exception as exc:
                erreurs += 1
                self.stderr.write(self.style.ERROR(f"{m.nom} : {exc}"))
        if erreurs:
            raise CommandError(f"{erreurs} échec(s)")  # code retour 1, pour les scripts
