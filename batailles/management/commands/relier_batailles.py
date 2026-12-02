from django.core.management.base import BaseCommand, CommandError

from batailles.liaison import Liaison, _personne_depuis_ent
from batailles import wikimedia as w
from batailles.models import Bataille, Militaire


class Command(BaseCommand):
    help = (
        "Relie des militaires aux batailles d'après le texte des articles Wikipédia : récit de l'article de chaque "
        "bataille (militaires absents de la base ajoutés), puis infobox « Faits d'armes » et phrases de l'article "
        "de chaque militaire. --essai affiche les liens sans rien écrire."
    )

    def add_arguments(self, parser):
        parser.add_argument("--batailles", nargs="*", default=None, help="pk des batailles (défaut : toutes)")
        parser.add_argument("--militaires", nargs="*", default=None, help="pk ou QID des militaires à lire (défaut : tous)")
        parser.add_argument("--sans-ajout", action="store_true", help="Ne pas ajouter les militaires absents de la base")
        parser.add_argument("--essai", action="store_true", help="Afficher les liens proposés sans rien écrire")
        parser.add_argument("--completer", action="store_true",
                            help="Construire chronologie et fiche (décès, descendance, liens) des militaires ajoutés")
        parser.add_argument("--sans-graphe", action="store_true", help="Ne pas reconstruire le graphe Réseau")

    def handle(self, *args, batailles, militaires, sans_ajout, essai, completer, sans_graphe, **opts):
        L = Liaison(journal=self.stdout.write)
        erreurs = 0
        # 1. Articles des batailles
        bqs = Bataille.objects.all() if batailles is None else Bataille.objects.filter(pk__in=batailles)
        for b in bqs.order_by("date_debut"):
            try:
                L.depuis_bataille(b)
            except Exception as exc:
                erreurs += 1
                self.stderr.write(self.style.ERROR(f"{b.nom} : {exc}"))

        # 2. Articles des militaires : ceux de la base, et les nouveaux trouvés à l'étape 1 (sauf --sans-ajout)
        if militaires is None:
            qs = Militaire.objects.all()
        else:
            qs = (Militaire.objects.filter(pk__in=[i for i in militaires if i.isdigit()])
                  | Militaire.objects.filter(wikidata_id__in=[i.upper() for i in militaires if not i.isdigit()]))
        ents = w.entites([m.wikidata_id for m in qs])
        personnes = [_personne_depuis_ent(m.wikidata_id, ents[m.wikidata_id], m) for m in qs if m.wikidata_id in ents]
        if militaires is None and not sans_ajout:
            vus = {p.qid for p in personnes}
            personnes += list({p.personne.qid: p.personne for p in L.propositions.values()
                               if p.personne.militaire is None and p.personne.qid not in vus}.values())
        for p in personnes:
            try:
                L.depuis_personne(p)
            except Exception as exc:
                erreurs += 1
                self.stderr.write(self.style.ERROR(f"{p.nom} : {exc}"))

        self.stdout.write("\n" + L.rapport())
        nouveaux = {p.personne.qid for p in L.propositions.values() if p.personne.militaire is None}
        self.stdout.write(f"\n{len(L.propositions)} participation(s) proposée(s), dont {len(nouveaux)} militaire(s) absent(s) de la base")
        if essai:
            self.stdout.write(self.style.WARNING("Mode essai : rien n'a été écrit."))
            if erreurs:
                raise CommandError(f"{erreurs} échec(s)")
            return
        ajoutes, liens = L.enregistrer(ajouter=not sans_ajout)
        self.stdout.write(self.style.SUCCESS(f"{len(ajoutes)} militaire(s) ajouté(s), {len(liens)} participation(s) créée(s)"))
        if completer and ajoutes:
            from batailles.chronologie import construire_chronologie
            from batailles.fiche import completer_fiche, liens_wikidata
            for m in ajoutes:
                try:
                    construire_chronologie(m, journal=self.stdout.write)
                    m.refresh_from_db()
                    completer_fiche(m, journal=self.stdout.write)
                except Exception as exc:
                    self.stderr.write(self.style.ERROR(f"{m.nom} : {exc}"))
            liens_wikidata(ajoutes, journal=self.stdout.write)
        elif ajoutes:
            self.stdout.write("Chronologie et fiche des militaires ajoutés : construire_chronologie --tous, "
                              "puis completer_fiches --tous (ou relancer avec --completer).")
        if not sans_graphe and liens:
            from batailles.graphe import construire_graphe
            construire_graphe(journal=self.stdout.write)
        if erreurs:
            raise CommandError(f"{erreurs} échec(s)")  # code retour 1, pour les scripts
