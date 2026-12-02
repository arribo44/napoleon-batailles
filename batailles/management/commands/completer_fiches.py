from django.core.management.base import BaseCommand, CommandError

from batailles import wikimedia as w
from batailles.fiche import completer_fiche, liens_entre_personnes, liens_wikidata
from batailles.models import Militaire


class Command(BaseCommand):
    help = (
        "Complète les fiches des militaires : type de décès, descendance (section familiale de l'article), "
        "liens de parenté et professionnels (Wikidata et article), puis reconstruit le graphe Réseau. "
        "Arguments : pk (comme dans /militaires/33/) ou QID Wikidata. Un militaire déjà traité est passé, sauf avec --force."
    )

    def add_arguments(self, parser):
        parser.add_argument("ids", nargs="*", help="pk du militaire ou QID Wikidata (Q40756)")
        parser.add_argument("--tous", action="store_true", help="Tous les militaires (sauf ceux déjà traités, sans --force)")
        parser.add_argument("--force", action="store_true", help="Refaire même les militaires déjà traités")
        parser.add_argument("--sans-graphe", action="store_true", help="Ne pas reconstruire le graphe Réseau à la fin")
        parser.add_argument("--sans-liens-personnes", action="store_true",
                            help="Ne pas recalculer les liens Wikidata entre personnes (traitement global, à faire une fois "
                                 "à la fin avec --liens-personnes)")
        parser.add_argument("--liens-personnes", action="store_true",
                            help="Seulement recalculer les liens Wikidata entre personnes de la base (sans militaire à traiter)")

    def handle(self, *args, ids, tous, force, sans_graphe, sans_liens_personnes=False, liens_personnes=False, **opts):
        if liens_personnes and not ids and not tous:
            liens_entre_personnes(journal=self.stdout.write)
            if not sans_graphe:
                from batailles.graphe import construire_graphe
                construire_graphe(journal=self.stdout.write)
            return
        if ids:
            pks = [i for i in ids if i.isdigit()]
            qids = [i.upper() for i in ids if not i.isdigit()]
            qs = Militaire.objects.filter(pk__in=pks) | Militaire.objects.filter(wikidata_id__in=qids)
        elif tous:
            qs = Militaire.objects.all()
        else:
            raise CommandError("Indiquez des identifiants ou --tous")
        deja = [] if force else list(qs.filter(fiche_maj__isnull=False))
        if deja:
            self.stdout.write(f"{len(deja)} militaire(s) déjà traité(s), passé(s) (--force pour refaire)")
        a_faire = list(qs.exclude(pk__in=[m.pk for m in deja]).order_by("nom"))

        ents = w.entites([m.wikidata_id for m in a_faire]) if a_faire else {}
        erreurs = 0
        for m in a_faire:
            try:
                completer_fiche(m, ent=ents.get(m.wikidata_id), journal=self.stdout.write)
            except Exception as exc:
                erreurs += 1
                self.stderr.write(self.style.ERROR(f"{m.nom} : {exc}"))
        if a_faire:
            liens_wikidata(a_faire, journal=self.stdout.write)
            if not sans_liens_personnes:
                liens_entre_personnes(journal=self.stdout.write)
        if a_faire and not sans_graphe:
            from batailles.graphe import construire_graphe
            construire_graphe(journal=self.stdout.write)
        if erreurs:
            raise CommandError(f"{erreurs} échec(s)")  # code retour 1, pour les scripts
