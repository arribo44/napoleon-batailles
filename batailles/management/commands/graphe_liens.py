import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.template.loader import render_to_string

from batailles.graphe import CHEMIN_DEFAUT, TYPES, Graphe, ajouter_raisons, construire_graphe, texte


class Command(BaseCommand):
    help = (
        "Liens d'une personne (famille, mariages, liens professionnels, batailles, commandement) jusqu'à une profondeur donnée, "
        "à partir d'un graphe Kùzu construit depuis la base. "
        "Exemple : graphe_liens \"Michel Ney\" --profondeur 2 --html ney.html"
    )

    def add_arguments(self, parser):
        parser.add_argument("personne", nargs="?", help="pk du militaire (90), QID (Q40756) ou nom (« Michel Ney »)")
        parser.add_argument("--profondeur", type=int, choices=(1, 2, 3), default=1)
        parser.add_argument("--types", default=",".join(TYPES),
                            help=f"Types de liens, séparés par des virgules (défaut : {','.join(TYPES)})")
        parser.add_argument("--construire", action="store_true",
                            help="Reconstruire le graphe Kùzu depuis la base SQLite (fait aussi s'il n'existe pas)")
        parser.add_argument("--html", help="Écrire aussi une page HTML interactive (vis-network) dans ce fichier")
        parser.add_argument("--json", dest="fichier_json", help="Écrire le résultat brut en JSON dans ce fichier")
        parser.add_argument("--base", default=str(CHEMIN_DEFAUT), help="Chemin de la base Kùzu")
        parser.add_argument("--fiche-base", default="http://127.0.0.1:8000",
                            help="Adresse de l'application, pour les liens « Fiche du militaire » de la page HTML")
        parser.add_argument("--max-raisons", type=int, default=3, help="Liens expliqués par personne dans le texte")

    def handle(self, *args, personne, profondeur, types, construire, html, fichier_json, base, max_raisons, fiche_base, **opts):
        types = [t.strip() for t in types.split(",") if t.strip()]
        if inconnus := set(types) - set(TYPES):
            raise CommandError(f"Types inconnus : {', '.join(inconnus)} (possibles : {', '.join(TYPES)})")
        if construire or not Path(base).exists():
            construire_graphe(base, journal=self.stdout.write)
        if not personne:
            if not construire:
                raise CommandError("Indiquez une personne (ou --construire seul)")
            return

        with Graphe(base) as graphe:
            trouves = graphe.trouver(personne)
            resultat = graphe.explorer(trouves[0][0], profondeur, types) if len(trouves) == 1 else None
        if not trouves:
            raise CommandError(f"Personne introuvable : {personne}")
        if len(trouves) > 1:
            raise CommandError("Plusieurs personnes correspondent, précisez :\n"
                               + "\n".join(f"  {i}  {nom}" for i, nom in trouves[:20]))
        self.stdout.write(texte(resultat, max_raisons))
        ajouter_raisons(resultat)

        if fichier_json:
            Path(fichier_json).write_text(json.dumps(resultat, ensure_ascii=False, indent=1), encoding="utf-8")
            self.stdout.write(f"JSON : {fichier_json}")
        if html:
            script = (Path(__file__).resolve().parents[2] / "static" / "batailles" / "reseau.js").read_text(encoding="utf-8")
            page = render_to_string("batailles/graphe_liens.html", {
                "resultat": resultat, "script": script, "fiche_base": fiche_base.rstrip("/")})
            Path(html).write_text(page, encoding="utf-8")
            self.stdout.write(self.style.SUCCESS(f"Page HTML : {Path(html).resolve()}"))
