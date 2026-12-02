"""Précharge le cache permanent Wikipédia / Wikidata pour les batailles d'une ou plusieurs guerres.

But : que l'import, la liaison, l'entourage et les fiches trouvent presque tout en local, sans requête.
On regroupe les requêtes autant que l'API le permet (50 titres ou entités par appel, 20 résumés) ; seuls
les articles rendus (action=parse) se demandent un par un. Tout ce qui est déjà en cache est sauté :
la commande peut être relancée à volonté, elle reprend là où elle s'était arrêtée.

Pour chaque guerre (liste de titres : batch/listes/<QID>.txt) :
  1. titres -> QID des batailles, résumés, entités Wikidata des batailles et de tout ce qu'elles citent ;
  2. article rendu de chaque bataille, participants Wikidata (SPARQL P607) ;
  3. liens de ces articles -> QID -> entités (personnes, lieux, unités…) ;
  4. (sauf --sans-personnes) article rendu des personnes de l'époque citées (nées de 1720 à 1800),
     celles que la liaison et l'entourage liront ensuite.

    python manage.py precharger_cache                 # toutes les guerres de batch/listes
    python manage.py precharger_cache Q249232 Q605977 # quelques guerres
"""

import time
from pathlib import Path

from bs4 import BeautifulSoup
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from batailles import cache_wikimedia as cache
from batailles import wikimedia as w

DOSSIER_LISTES = Path(settings.BASE_DIR) / "batch" / "listes"
NAISSANCE_MIN, NAISSANCE_MAX = 1720, 1800  # personnes de l'époque (pas les historiens ni les descendants)


class Command(BaseCommand):
    help = "Précharge le cache Wikipédia / Wikidata pour les batailles de guerres (batch/listes/<QID>.txt)"

    def add_arguments(self, parser):
        parser.add_argument("guerres", nargs="*", metavar="QID", help="Guerres (défaut : toutes les listes)")
        parser.add_argument("--sans-personnes", action="store_true",
                            help="Ne pas charger les articles des personnes citées (le plus long)")

    def handle(self, *args, guerres, sans_personnes, **opts):
        if not cache.actif():
            raise CommandError("Cache inactif (settings.WIKIMEDIA_CACHE vaut None)")
        guerres = guerres or sorted(p.stem for p in DOSSIER_LISTES.glob("Q*.txt"))
        self.erreurs = 0
        for qid in guerres:
            chemin = DOSSIER_LISTES / f"{qid}.txt"
            if not chemin.exists():
                raise CommandError(f"Pas de liste {chemin}")
            titres = [t.strip() for t in chemin.read_text(encoding="utf-8").splitlines() if t.strip()]
            self.precharger(qid, titres, sans_personnes)
        if self.erreurs:
            # Code retour 1 : le batch le note KO et relancera (ce qui est en cache n'est pas redemandé)
            raise CommandError(f"{self.erreurs} erreur(s) réseau : relancer pour compléter")

    def dire(self, texte):
        self.stdout.write(texte)
        self.stdout.flush()

    def pages(self, titres, quoi):
        """Articles rendus (un appel par article absent du cache) ; renvoie {titre: html}."""
        deja = cache.lire("pages", titres)
        manquants = [t for t in titres if t not in deja]
        self.dire(f"  {quoi} : {len(titres)} article(s), {len(deja)} déjà en cache, {len(manquants)} à charger")
        html, debut = {t: p["html"] for t, p in deja.items()}, time.monotonic()
        for i, t in enumerate(manquants, 1):
            try:
                html[t] = w.page_rendue(t)[2]
            except ValueError:
                pass  # page inexistante : rien à garder
            except Exception as exc:  # réseau : on continue, le prochain lancement complétera
                self.erreurs += 1
                self.dire(f"    ! {t} : {exc}")
            if i % 50 == 0:
                self.dire(f"    {i}/{len(manquants)} ({time.monotonic() - debut:.0f} s)")
        return html

    def precharger(self, qid, titres, sans_personnes):
        debut = time.monotonic()
        self.dire(f"== {qid} : {len(titres)} bataille(s)")

        # 1. Batailles : QID, résumés, entités et tout ce que leurs déclarations citent
        qid_bataille = w.titres_vers_qids(titres)
        w.resumes(titres)
        ents = w.entites(set(qid_bataille.values()))
        cites = {q for e in ents.values() for p in e.get("claims", {}) for q in w.qids_de(e, p)}
        w.entites(cites)
        self.dire(f"  batailles : {len(qid_bataille)} QID, {len(cites)} entité(s) citée(s)")

        # 2. Articles des batailles, participants Wikidata
        html = self.pages(titres, "batailles")
        for q in qid_bataille.values():
            try:
                w.participants_wikidata(q)
            except Exception as exc:
                self.erreurs += 1
                self.dire(f"    ! participants de {q} : {exc}")

        # 3. Liens des articles -> QID -> entités
        liens = set()
        for h in html.values():
            racine = BeautifulSoup(h, "html.parser")
            liens |= {t for a in racine.find_all("a", href=True) if (t := w.titre_depuis_href(a["href"]))}
        qid_lien = w.titres_vers_qids(liens)
        ents_liens = w.entites(set(qid_lien.values()))
        self.dire(f"  liens : {len(liens)} titre(s), {len(ents_liens)} entité(s)")

        # 4. Articles des personnes de l'époque
        if not sans_personnes:
            personnes = []
            for t, q in qid_lien.items():
                e = ents_liens.get(q, {})
                naissance = w.date_de(e, "P569") if "missing" not in e else None
                if (w.Q_HUMAIN in w.qids_de(e, "P31") and naissance
                        and NAISSANCE_MIN <= naissance.year <= NAISSANCE_MAX and w.titre_frwiki(e)):
                    personnes.append(w.titre_frwiki(e))
            self.pages(sorted(set(personnes)), "personnes de l'époque")
        self.dire(f"== {qid} terminé en {time.monotonic() - debut:.0f} s")
