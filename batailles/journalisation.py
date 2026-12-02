"""Journalisation des traitements batch, avec le module standard `logging`.

Deux sortes de journaux, écrits par des gestionnaires (handlers) `logging`, sans redirection de shell :

- **Le journal des lancements** (`journal.log`, logger « batch.journal ») : une ligne par traitement,
      2026-12-02 10:15:03 | OK | import | Bataille de Leipzig (1813) | 34s | code 0
  Niveau INFO pour OK / DÉJÀ / DÉBUT / FIN, ERROR pour KO, WARNING pour ARRÊT. Ce fichier n'est jamais
  tourné (rotation) : il sert aussi à la reprise (un traitement déjà OK n'est pas relancé).
  Optionnellement recopié à l'écran.

- **Les sorties détaillées** (`sorties/<étape>.log`, loggers « batch.sortie.<étape> ») : tout ce
  qu'affichent les commandes lancées, ligne par ligne, pour comprendre un KO. Fichiers tournants
  (10 Mo × 5 par étape), car ils grossissent vite.

Usage :
    journal = Journal(Path("batch"), console=True)
    journal.noter("OK", "import", "Bataille d'Eylau", duree="12s", code=0)
    journal.deja_fait("import", "Bataille d'Eylau")      # -> True
    journal.sortie("import").info("ligne affichée par la commande")
"""

import logging
import logging.handlers
from pathlib import Path

FORMAT_DATE = "%Y-%m-%d %H:%M:%S"
FORMAT_JOURNAL = "%(asctime)s | %(statut)s | %(etape)s | %(cible)s | %(duree)s | code %(code)s"
FORMAT_SORTIE = "%(asctime)s %(message)s"
STATUTS_FAITS = {"OK", "DÉJÀ"}            # un traitement dans cet état n'est pas relancé
STATUTS_TRAITEMENT = {"OK", "KO", "DÉJÀ"}  # statuts d'un traitement (les autres marquent les étapes)
NIVEAUX = {"KO": logging.ERROR, "ERREUR": logging.ERROR, "ARRÊT": logging.WARNING}
SORTIE_TAILLE_MAX = 10 * 1024 * 1024
SORTIE_COPIES = 5


def lire_journal(chemin):
    """Lignes du journal, découpées : [(date, statut, étape, cible, durée, code), ...].

    La cible peut contenir « | » : on découpe par les deux bouts.
    """
    lignes = []
    if not Path(chemin).exists():
        return lignes
    for brute in Path(chemin).read_text(encoding="utf-8").splitlines():
        champs = brute.split(" | ")
        if len(champs) < 6:
            continue
        date, statut, etape = champs[:3]
        duree, code = champs[-2:]
        cible = " | ".join(champs[3:-2])
        lignes.append((date, statut, etape, cible, duree, code.removeprefix("code ")))
    return lignes


def derniers_statuts(chemin):
    """{(étape, cible): dernier statut} des traitements du journal (OK, KO ou DÉJÀ)."""
    d = {}
    for _, statut, etape, cible, _, _ in lire_journal(chemin):
        if statut in STATUTS_TRAITEMENT:
            d[(etape, cible)] = statut
    return d


class Journal:
    """Journal des lancements (une ligne par traitement) et sorties détaillées par étape."""

    def __init__(self, dossier, console=False):
        self.dossier = Path(dossier)
        self.dossier_sorties = self.dossier / "sorties"
        self.dossier_sorties.mkdir(parents=True, exist_ok=True)
        self.chemin = self.dossier / "journal.log"
        self.faits = {k for k, s in derniers_statuts(self.chemin).items() if s in STATUTS_FAITS}

        self.logger = logging.getLogger("batch.journal")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False            # n'apparaît pas dans les autres journaux Django
        self._vider(self.logger)
        format_journal = logging.Formatter(FORMAT_JOURNAL, FORMAT_DATE)
        fichier = logging.FileHandler(self.chemin, encoding="utf-8")
        fichier.setFormatter(format_journal)
        self.logger.addHandler(fichier)
        if console:
            ecran = logging.StreamHandler()
            ecran.setFormatter(format_journal)
            self.logger.addHandler(ecran)
        self._sorties = {}

    @staticmethod
    def _vider(logger):
        for h in list(logger.handlers):
            logger.removeHandler(h)
            h.close()

    # ------------------------------------------------------------------ journal des lancements

    def noter(self, statut, etape, cible, duree="-", code="-"):
        """Écrit une ligne : statut OK, KO, DÉJÀ, ARRÊT, DÉBUT, FIN ou ERREUR (erreur du batch lui-même)."""
        self.logger.log(NIVEAUX.get(statut, logging.INFO), "%s %s %s", statut, etape, cible,
                        extra={"statut": statut, "etape": etape, "cible": cible, "duree": duree, "code": code})
        if statut in STATUTS_FAITS:
            self.faits.add((etape, cible))
        elif statut == "KO":
            self.faits.discard((etape, cible))

    def deja_fait(self, etape, cible):
        return (etape, cible) in self.faits

    def oublier(self, etape, cible):
        """Pour un traitement à refaire à chaque lancement (reconstruction du graphe…)."""
        self.faits.discard((etape, cible))

    def bilan_etape(self, etape):
        """« 12 OK, 3 DÉJÀ, 1 KO » d'après le dernier statut de chaque traitement de l'étape."""
        n = {"OK": 0, "DÉJÀ": 0, "KO": 0}
        for (e, _), s in derniers_statuts(self.chemin).items():
            if e == etape:
                n[s] += 1
        return f"{n['OK']} OK, {n['DÉJÀ']} DÉJÀ, {n['KO']} KO"

    # ------------------------------------------------------------------ sorties détaillées

    def sortie(self, etape):
        """Logger des sorties détaillées d'une étape (fichier tournant sorties/<étape>.log)."""
        if etape not in self._sorties:
            logger = logging.getLogger(f"batch.sortie.{etape}")
            logger.setLevel(logging.INFO)
            logger.propagate = False
            self._vider(logger)
            h = logging.handlers.RotatingFileHandler(self.dossier_sorties / f"{etape}.log", encoding="utf-8",
                                                     maxBytes=SORTIE_TAILLE_MAX, backupCount=SORTIE_COPIES)
            h.setFormatter(logging.Formatter(FORMAT_SORTIE, FORMAT_DATE))
            logger.addHandler(h)
            self._sorties[etape] = logger
        return self._sorties[etape]

    def fermer(self):
        for logger in [self.logger, *self._sorties.values()]:
            self._vider(logger)
