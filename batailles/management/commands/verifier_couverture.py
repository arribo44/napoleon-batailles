"""Couverture de la base face aux listes de batailles de la Wikipédia anglaise.

Lit la page « Lists of battles of the French Revolutionary Wars and Napoleonic Wars » et les pages qu'elle cite
(listes par coalition, chronologies, guerre de Vendée, Révolution haïtienne…), garde les liens dont l'élément
Wikidata est une bataille ou un siège daté de 1789 à 1815, et les compare à la base par QID.

Tous les appels passent par le cache Wikimedia permanent (wikimedia.api_cache, wikimedia.entites) : relancer la
commande ne réinterroge pas les API. Résultat écrit dans batch/listes/couverture-en.tsv :
QID, année, titre français (vide : pas d'article français), titre anglais, page la plus précise qui la cite, en base.

    python manage.py verifier_couverture            # rapport : manquantes par page, avec article français
    python manage.py verifier_couverture --toutes   # aussi celles qui n'ont qu'un article dans une autre langue
"""

import collections
import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from batailles import wikimedia as w
from batailles.models import Bataille

EN = "https://en.wikipedia.org/w/api.php"
PAGE = "Lists of battles of the French Revolutionary Wars and Napoleonic Wars"
# Pages citées qui ne sont pas des listes de batailles
HORS_SUJET = ("List of Marshals", "List of wars", "List of battles involving France", "Military career", "Attrition")
FICHIER = Path(settings.BASE_DIR) / "batch" / "listes" / "couverture-en.tsv"


def liens(titre):
    out, suite = [], {}
    while True:
        r = w.api_cache(EN, {"action": "query", "format": "json", "titles": titre, "prop": "links",
                             "pllimit": "max", "plnamespace": "0", "redirects": "1", **suite})
        for p in r["query"]["pages"].values():
            out += [lien["title"] for lien in p.get("links", [])]
        if "continue" not in r:
            return out
        suite = r["continue"]


def qids(titres):
    res = {}
    for lot in w.chunks(sorted(titres), 50):
        r = w.api_cache(EN, {"action": "query", "format": "json", "titles": "|".join(lot), "prop": "pageprops",
                             "ppprop": "wikibase_item", "redirects": "1"})
        renvoi = {n["from"]: n["to"] for n in r["query"].get("normalized", []) + r["query"].get("redirects", [])}
        par_titre = {p["title"]: p.get("pageprops", {}).get("wikibase_item") for p in r["query"]["pages"].values()}
        for t in lot:
            cible = renvoi.get(renvoi.get(t, t), renvoi.get(t, t))
            if par_titre.get(cible):
                res[t] = par_titre[cible]
    return res


class Command(BaseCommand):
    help = "Batailles des listes de la Wikipédia anglaise (1789-1815) absentes de la base"

    def add_arguments(self, parser):
        parser.add_argument("--toutes", action="store_true",
                            help="Lister aussi les manquantes sans article français")

    def handle(self, *args, toutes=False, **options):
        sources = [lien for lien in liens(PAGE) if not lien.startswith(HORS_SUJET)]
        par_source = {s: liens(s) for s in sources}
        qid_de = qids({t for l in par_source.values() for t in l})
        ents = w.entites(set(qid_de.values()))

        batailles = {}
        for s, titres in par_source.items():
            for t in titres:
                e = ents.get(qid_de.get(t)) or {}
                d = w.date_de(e, "P585") or w.date_de(e, "P580")
                if not (w.Q_BATAILLES & set(w.qids_de(e, "P31"))) or not d or not 1789 <= d.year <= 1815:
                    continue
                b = batailles.setdefault(qid_de[t], {"annee": d.year, "fr": w.titre_frwiki(e), "en": t, "sources": []})
                b["sources"].append(s)

        # Page la plus précise (la moins longue) : « War in the Vendée » plutôt qu'un bandeau de navigation
        taille = collections.Counter(s for b in batailles.values() for s in b["sources"])
        base = set(Bataille.objects.values_list("wikidata_id", flat=True))
        FICHIER.parent.mkdir(parents=True, exist_ok=True)
        with open(FICHIER, "w", newline="") as f:
            ecr = csv.writer(f, delimiter="\t")
            ecr.writerow(["qid", "annee", "titre_fr", "titre_en", "source", "en_base"])
            for q, b in sorted(batailles.items(), key=lambda x: (x[1]["annee"], x[1]["en"])):
                b["source"] = min(b["sources"], key=lambda s: taille[s])
                ecr.writerow([q, b["annee"], b["fr"], b["en"], b["source"], int(q in base)])

        manquantes = {q: b for q, b in batailles.items() if q not in base}
        self.stdout.write(f"{len(batailles)} batailles et sièges de 1789-1815 cités ; {len(batailles) - len(manquantes)} "
                          f"en base, {len(manquantes)} manquants, dont {sum(1 for b in manquantes.values() if b['fr'])} "
                          f"avec un article français. Détail : {FICHIER.relative_to(settings.BASE_DIR)}")
        groupes = collections.defaultdict(list)
        for q, b in manquantes.items():
            groupes[b["source"]].append((b["annee"], q, b))
        for s, l in sorted(groupes.items(), key=lambda x: -len(x[1])):
            avec_fr = [x for x in l if x[2]["fr"]]
            self.stdout.write(f"\n{s} : {len(l)} manquante(s), {len(avec_fr)} avec article français")
            for a, q, b in sorted(l if toutes else avec_fr, key=lambda x: (x[0], x[1])):
                self.stdout.write(f"  {a} {q:11} {b['fr'] or '(en) ' + b['en']}")
