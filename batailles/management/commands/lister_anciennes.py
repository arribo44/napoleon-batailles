"""Repère les batailles d'avant 1792 auxquelles nos militaires ont pris part, et les écrit dans
batch/listes/avant-1792.tsv (titre, QID de la guerre, nombre de militaires qui la citent).

On ne cherche pas toutes les batailles du XVIIIe siècle : seulement celles que citent les militaires
déjà en base (guerre de Sept Ans, guerre d'indépendance des États-Unis, guerres russo-turques…), pour que
leur carrière d'avant la Révolution soit reliée à de vraies fiches. Sources, comme la liaison :
- Wikidata : conflits du militaire (P607) qui sont des batailles ;
- l'article : infobox « Faits d'armes » et liens « Bataille de… », « Siège de… » des phrases.
Seuls les militaires nés en 1776 au plus tard (ou de naissance inconnue) sont lus. Tout passe par le
cache Wikimedia : après l'entourage et les fiches, presque rien n'est redemandé.

    python manage.py lister_anciennes            # écrit la liste
    python manage.py lister_anciennes --essai    # affiche seulement
"""

import re
from collections import Counter, defaultdict
from pathlib import Path

from bs4 import BeautifulSoup
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from batailles import wikimedia as w
from batailles.liaison import AGE_MIN, RE_LIGNE_FAITS
from batailles.models import Bataille, Militaire

FICHIER = Path(settings.BASE_DIR) / "batch" / "listes" / "avant-1792.tsv"
ANNEE_LIMITE = 1792          # batailles strictement antérieures
NAISSANCE_MAX = 1776         # 16 ans en 1792
RE_TITRE = re.compile(r"^(Bataille|Combat|Siège|Prise|Affaire|Journée)s? (de|d'|des|du)\b")
# Nature Wikidata (P31) d'une bataille, d'un siège, d'une bataille navale
Q_BATAILLES = {"Q178561", "Q188055", "Q1261499", "Q645883", "Q831663"}
Q_GUERRE = {"Q198", "Q103495", "Q1006311", "Q8465"}  # guerre, guerre mondiale, guerre de coalition, guerre civile


class Command(BaseCommand):
    help = "Liste les batailles d'avant 1792 citées par les militaires de la base (batch/listes/avant-1792.tsv)"

    def add_arguments(self, parser):
        parser.add_argument("--essai", action="store_true", help="Afficher la liste sans l'écrire")

    def handle(self, *args, essai, **opts):
        militaires = list(Militaire.objects.exclude(date_naissance__year__gt=NAISSANCE_MAX).order_by("pk"))
        self.stdout.write(f"{len(militaires)} militaire(s) nés en {NAISSANCE_MAX} au plus tard")
        ents = w.entites([m.wikidata_id for m in militaires])
        cites = defaultdict(set)     # titre ou QID -> pk des militaires
        erreurs = 0
        for m in militaires:
            e = ents.get(m.wikidata_id, {})
            for q in w.qids_de(e, "P607"):
                cites["Q:" + q].add(m.pk)
            titre = m.wikipedia_titre or w.titre_frwiki(e)
            if not titre:
                continue
            try:
                _, _, html = w.page_rendue(titre)
            except ValueError:
                continue
            except Exception as exc:
                erreurs += 1
                self.stderr.write(f"  ! {m.nom} : {exc}")
                continue
            for t in self.titres_batailles(html):
                cites[t].add(m.pk)

        # Titres -> QID, puis entités de tout ce qui est cité
        titres = [c for c in cites if not c.startswith("Q:")]
        qid_de = w.titres_vers_qids(titres)
        par_qid = defaultdict(set)
        for c, pks in cites.items():
            q = c[2:] if c.startswith("Q:") else qid_de.get(c)
            if q:
                par_qid[q] |= pks
        ents_b = {q: e for q, e in w.entites(par_qid).items() if "missing" not in e}

        en_base = set(Bataille.objects.values_list("wikidata_id", flat=True))
        naissances = {m.pk: m.date_naissance for m in militaires}
        deces = {m.pk: m.date_deces for m in militaires}
        retenues = {}
        for q, e in ents_b.items():
            titre = w.titre_frwiki(e)
            d = w.date_de(e, "P585") or w.date_de(e, "P580")
            if not titre or not d or d.year >= ANNEE_LIMITE or q in en_base:
                continue
            if not (Q_BATAILLES & set(w.qids_de(e, "P31")) or RE_TITRE.match(titre)):
                continue
            # Seulement les militaires vivants et âgés d'au moins 14 ans ce jour-là (pas un ancêtre cité)
            presents = [pk for pk in par_qid[q] if _present(naissances.get(pk), deces.get(pk), d)]
            if presents:
                retenues[q] = (titre, d, len(presents), w.qids_de(e, "P361"))

        # Guerre : la première « partie de » (P361) qui est une guerre ; sinon l'infobox décidera à l'import
        parents = w.entites({p for *_, ps in retenues.values() for p in ps})
        lignes = []
        for q, (titre, d, n, ps) in sorted(retenues.items(), key=lambda x: x[1][1]):
            guerre = next((p for p in ps if Q_GUERRE & set(w.qids_de(parents.get(p, {}), "P31"))), "")
            lignes.append((titre, guerre, n, d.year, w.libelle(parents[guerre]) if guerre else "?"))

        par_guerre = Counter(g for *_, g in lignes)
        for titre, _, n, annee, nom_guerre in lignes:
            self.stdout.write(f"  {annee}  {titre}  ({n} militaire(s), {nom_guerre})")
        self.stdout.write(f"{len(lignes)} bataille(s) d'avant {ANNEE_LIMITE}, {len(par_guerre)} guerre(s) : "
                          + ", ".join(f"{g} {n}" for g, n in par_guerre.most_common()))
        if not essai:
            FICHIER.write_text("".join(f"{t}\t{g}\t{n}\n" for t, g, n, *_ in lignes), encoding="utf-8")
            self.stdout.write(f"Écrit : {FICHIER}")
        if erreurs:
            raise CommandError(f"{erreurs} article(s) illisible(s) : relancer pour compléter")

    @staticmethod
    def titres_batailles(html):
        """Liens vers des batailles : infobox « Faits d'armes » et liens « Bataille de… » du texte."""
        soup = BeautifulSoup(html, "html.parser")
        titres = set()
        box = soup.select_one("div.infobox_v3, div.infobox_v2, table.infobox_v2")
        if box is not None:
            for tr in box.find_all("tr"):
                th, td = tr.find("th"), tr.find("td")
                if th and td and RE_LIGNE_FAITS.search(th.get_text(" ", strip=True)):
                    titres |= {t for a in td.find_all("a", href=True) if (t := w.titre_depuis_href(a["href"]))}
        for a in soup.find_all("a", href=True):
            t = w.titre_depuis_href(a["href"])
            if t and RE_TITRE.match(t):
                titres.add(t)
        return titres


def _present(naissance, mort, d):
    """Le militaire pouvait-il combattre à la date d ? (naissance inconnue : on garde)"""
    if naissance and (d.year - naissance.year) < AGE_MIN:
        return False
    return not (mort and mort < d)
