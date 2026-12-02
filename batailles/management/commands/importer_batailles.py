from collections import defaultdict

from django.core.management.base import BaseCommand, CommandError

from batailles.importation import importer_bataille

PILOTE = ["Bataille d'Austerlitz", "Bataille d'Iéna"]

ETATS = [
    ("ajoutes", "ajoutés à la base", "SUCCESS"),
    ("existants", "déjà en base, liés à cette bataille", "HTTP_INFO"),
    ("deja_lies", "déjà liés à cette bataille (réimport)", "HTTP_NOT_MODIFIED"),
]


class Command(BaseCommand):
    help = (
        "Importe des batailles depuis fr.wikipedia (infobox) et Wikidata. Sans argument : batailles pilotes. "
        "Affiche les commandants et militaires ajoutés ou déjà présents "
        "(-v 0 : résumé ; -v 1 : noms des ajoutés et déjà en base ; -v 2 : tous les noms)."
    )

    def add_arguments(self, parser):
        parser.add_argument("titres", nargs="*", help="Titres d'articles fr.wikipedia")
        parser.add_argument(
            "--sans-wikidata", action="store_true",
            help="Ne prendre que les commandants de l'infobox (pas les participants P607)",
        )
        parser.add_argument(
            "--sans-ajout", action="store_true",
            help="Ne relier que les militaires déjà en base (batailles d'avant 1792)",
        )
        parser.add_argument(
            "--guerre", metavar="QID",
            help="Rattacher les batailles à cette guerre (QID Wikidata, ex. Q18817) plutôt qu'à celle de l'infobox",
        )

    def handle(self, *args, titres, sans_wikidata, verbosity, guerre=None, sans_ajout=False, **opts):
        self.verbosite = verbosity
        erreurs, totaux = 0, defaultdict(int)
        journal = self.stdout.write if verbosity >= 2 else (lambda *_: None)
        for titre in titres or PILOTE:
            try:
                rapport = importer_bataille(titre, avec_wikidata=not sans_wikidata, journal=journal, guerre_qid=guerre,
                                            ajouter=not sans_ajout)
            except Exception as exc:  # on continue avec les batailles suivantes
                erreurs += 1
                self.stderr.write(self.style.ERROR(f"✗ {titre} : {exc}"))
                continue
            self.afficher(rapport)
            for groupe in ("commandants", "militaires"):
                for etat, _, _ in ETATS:
                    totaux[(groupe, etat)] += len(rapport[groupe][etat])
            totaux["batailles"] += 1

        if totaux["batailles"] > 1:
            self.stdout.write(self.style.MIGRATE_HEADING(f"\nBilan : {totaux['batailles']} batailles importées"))
            for groupe, libelle in (("commandants", "Commandants"), ("militaires", "Autres militaires")):
                self.stdout.write(
                    f"  {libelle:18} {totaux[(groupe, 'ajoutes')]:4} ajoutés · "
                    f"{totaux[(groupe, 'existants')]:4} déjà en base · {totaux[(groupe, 'deja_lies')]:4} déjà liés"
                )
        if erreurs:
            raise CommandError(f"{erreurs} échec(s)")  # code retour 1, pour les scripts

    # ------------------------------------------------------------------ affichage

    def afficher(self, r):
        b = r["bataille"]
        date = b.date_debut.strftime("%d/%m/%Y") if b.date_debut else "date inconnue"
        self.stdout.write(self.style.MIGRATE_HEADING(f"\n■ {r['titre']}  ({date} · {r['qid']} · /batailles/{b.pk}/)"))

        for groupe, libelle in (("commandants", "Commandants (infobox)"), ("militaires", "Autres militaires (Wikidata P607)")):
            g = r[groupe]
            resume = " · ".join(f"{len(g[etat])} {lib.split(',')[0]}" for etat, lib, _ in ETATS if g[etat])
            self.stdout.write(f"  {libelle} : {resume or 'aucun'}")
            if self.verbosite == 0:
                continue
            for etat, lib, style in ETATS:
                personnes = g[etat]
                if not personnes:
                    continue
                if etat == "deja_lies" and self.verbosite < 2:
                    continue  # réimport : le nombre suffit, les noms avec -v 2
                colorer = getattr(self.style, style)
                self.stdout.write(colorer(f"    {lib} ({len(personnes)}) :"))
                if groupe == "commandants":
                    # Un commandant par ligne, avec son camp
                    for m in personnes:
                        camp = f"camp {m['camp']} – {m['camp_nom']}" if m["camp"] else "camp ?"
                        self.stdout.write(f"      • {m['nom']}  ({camp})")
                else:
                    # Les militaires, groupés par camp, sur des lignes compactes
                    par_camp = defaultdict(list)
                    for m in personnes:
                        par_camp[(m["camp"], m["camp_nom"])].append(m["nom"])
                    for (camp, nom_camp), noms in sorted(par_camp.items(), key=lambda x: x[0][0] or 99):
                        entete = f"camp {camp} – {nom_camp}" if camp else "camp non déterminé"
                        self.stdout.write(f"      {entete} : " + ", ".join(noms))

        if r["non_trouves"]:
            self.stdout.write(self.style.WARNING(
                "  Commandants de l'infobox sans élément Wikidata (non importés) : " + ", ".join(r["non_trouves"])))
        self.stdout.write(f"  Forces / pertes : {r['effectifs']} chiffres extraits (voir /statistiques/)")
