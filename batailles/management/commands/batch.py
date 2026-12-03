"""Alimentation complète de la base, en traitements unitaires (remplace batch/lancer.sh).

Chaque traitement porte sur UNE chose (une bataille, un militaire, une guerre) et lance UNE commande
Django dans un sous-processus. Son code retour est testé : 0 → OK, sinon KO (1 = erreur signalée par la
commande, 124 = délai dépassé). Tout est journalisé par batailles/journalisation.py (module logging) :
batch/journal.log (une ligne par lancement) et batch/sorties/<étape>.log (sorties détaillées).

Parallélisme (--paralleles N, 1 par défaut, 4 au plus) : les étapes unitaires lancent N traitements à la
fois. Mesuré le 2026-12-02 : à 3 en parallèle, Wikidata répond 429 (« trop de requêtes ») avec 53 s
d'attente imposée ; le débit n'augmente pas et le User-Agent risque d'être bloqué. D'où 1 par défaut :
le parallélisme ne sert que pour des traitements qui n'interrogent pas Wikidata. SQLite est en mode WAL avec un délai d'attente (config/settings.py) pour
supporter plusieurs écrivains. Un traitement en conflit avec un autre (même personne créée en même temps)
sort en KO : il est relancé au lancement suivant. Le graphe et les liens entre personnes restent seuls.
"""

import os
import signal
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import subprocess
import sys
import time
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import F

from batailles.journalisation import Journal, derniers_statuts
from batailles.models import Bataille, Militaire

DOSSIER = Path(settings.BASE_DIR) / "batch"
FICHIER_PID = DOSSIER / "batch.pid"
FICHIER_ANCIENNES = DOSSIER / "listes" / "avant-1792.tsv"  # écrit par lister_anciennes
DELAI_MAX = 3600  # secondes avant d'abandonner un traitement (KO, code 124)
DELAI_CACHE = 4 * 3600  # préchargement d'une guerre entière ; ce qui est chargé reste acquis en cas de dépassement
PARALLELES_DEFAUT, PARALLELES_MAX = 1, 4

# Guerres du second lot, dans l'ordre chronologique : (QID Wikidata, nom) ; titres dans batch/listes/<QID>.txt
GUERRES_IMPORT = [
    ("Q8628", "Guerre de Vendée"),
    ("Q689128", "Révolution haïtienne"),
    ("Q249232", "Troisième Coalition"),
    ("Q605977", "Quatrième Coalition"),
    ("Q152499", "Guerre d'indépendance espagnole"),
    ("Q684324", "Cinquième Coalition"),
    ("Q179250", "Campagne de Russie"),
    ("Q138107", "Sixième Coalition"),
    ("Q2724511", "Septième Coalition"),
]
# Guerres dont on importe les traités (les deux premières coalitions en plus)
GUERRES_TRAITES = ["Q18817", "Q8628", "Q26749", "Q689128", "Q249232", "Q605977", "Q152499", "Q684324", "Q179250",
                   "Q138107", "Q2724511"]

ETAPES = {
    "cache": "précharger le cache Wikipédia / Wikidata pour les guerres du second lot (une guerre à la fois)",
    "import": "importer les batailles du second lot, une par une, rattachées à leur guerre",
    "resumes": "courte description (1er paragraphe Wikipédia) des batailles qui n'en ont pas",
    "relier-batailles": "article de chaque bataille (et ordres de bataille) : relier les militaires cités",
    "relier-militaires": "article de chaque militaire : le relier aux batailles qu'il cite",
    "traites": "traités, paix et armistices, guerre par guerre",
    "graphe": "reconstruire le graphe Réseau (Kùzu)",
    "entourage": "chronologie + lieux + entourage de chaque militaire qui n'en a pas",
    "fiches": "décès, descendance, liens de parenté de chaque militaire qui n'en a pas",
    "anciennes": "batailles d'avant 1792 citées par nos militaires : liste, puis import (sans nouveaux militaires)",
    "relier-anciennes": "relier les militaires aux batailles d'avant 1792 (articles des batailles et des vétérans)",
    "origines": "départements des lieux de naissance (cache Wikimedia, pour les statistiques des militaires)",
    "liens-personnes": "liens Wikidata entre personnes de la base (traitement global, une fois)",
    "distinctions": "distinctions, hommages et noms gravés sur l'arc de triomphe des militaires (traitement global)",
    "vignettes": "images Wikimedia : URL directes des vignettes à la place de Special:FilePath (traitement global)",
    "images": "copie locale des images Wikimedia dans media/commons (traitement global, ne télécharge que les nouvelles)",
    "graphe-final": "reconstruire le graphe Réseau avec tout ce qui précède",
}
# Commandes lourdes : on attend qu'aucune ne tourne déjà avant de commencer
COMMANDES_LOURDES = ("importer_batailles", "relier_batailles", "construire_chronologie", "completer_fiches",
                     "importer_traites", "completer_resumes")


class Arret(Exception):
    """Signal d'arrêt reçu (SIGTERM, SIGINT)."""


def _arreter(signum, frame):
    raise Arret(signal.Signals(signum).name)


class Command(BaseCommand):
    help = ("Chaîne complète d'alimentation, en traitements unitaires journalisés (batch/journal.log). "
            "Étapes : " + " ; ".join(f"{k} : {v}" for k, v in ETAPES.items()))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.paralleles = PARALLELES_DEFAUT
        self.arret = threading.Event()  # arrêt demandé : plus aucun lancement
        self.en_cours = {}              # Popen -> (étape, cible, début) des traitements qui tournent
        self.verrou = threading.Lock()

    def add_arguments(self, parser):
        parser.add_argument("etapes", nargs="*", metavar="étape",
                            help="Étapes à lancer, dans l'ordre donné (défaut : toutes) : " + ", ".join(ETAPES))
        parser.add_argument("--arriere-plan", action="store_true",
                            help="Se détacher du terminal et continuer en arrière-plan (journal seulement)")
        parser.add_argument("--arreter", action="store_true", help="Arrêter le batch qui tourne en arrière-plan")
        parser.add_argument("--bilan", action="store_true", help="OK / DÉJÀ / KO par étape, et liste des KO")
        parser.add_argument("--silencieux", action="store_true", help="Ne pas recopier le journal à l'écran")
        parser.add_argument("--guerre", metavar="QID",
                            help="Limiter aux batailles de cette guerre (QID Wikidata, ex. Q18817) et aux militaires "
                                 "qui y ont participé")
        parser.add_argument("--paralleles", type=int, default=PARALLELES_DEFAUT, metavar="N",
                            help=f"Traitements lancés en même temps dans les étapes unitaires "
                                 f"(défaut {PARALLELES_DEFAUT}, maximum {PARALLELES_MAX} pour ménager Wikimedia)")

    # ------------------------------------------------------------------ point d'entrée

    def handle(self, *args, etapes, arriere_plan, arreter, bilan, silencieux, guerre=None,
               paralleles=PARALLELES_DEFAUT, **opts):
        if not 1 <= paralleles <= PARALLELES_MAX:
            raise CommandError(f"--paralleles : entre 1 et {PARALLELES_MAX}")
        inconnues = [e for e in etapes if e not in ETAPES]
        if inconnues:
            raise CommandError(f"Étape(s) inconnue(s) : {', '.join(inconnues)} (possibles : {', '.join(ETAPES)})")
        if bilan:
            return self.afficher_bilan()
        if arreter:
            return self.arreter_batch()
        if arriere_plan:
            return self.detacher(etapes, guerre, paralleles)
        self.guerre = guerre
        self.paralleles = paralleles

        self.journal = Journal(DOSSIER, console=not silencieux)
        FICHIER_PID.write_text(str(os.getpid()))
        signal.signal(signal.SIGTERM, _arreter)
        signal.signal(signal.SIGINT, _arreter)
        try:
            self.attendre_les_autres()
            for e in etapes or list(ETAPES):
                getattr(self, "etape_" + e.replace("-", "_"))()
        except Arret:
            self.stdout.write("Arrêt demandé.")
        except Exception as exc:
            # Erreur du batch lui-même (pas d'un traitement) : notée au journal, trace dans sorties/batch.log
            self.journal.noter("ERREUR", "batch", f"{type(exc).__name__} : {exc}")
            self.journal.sortie("batch").exception("Erreur du batch")
            raise
        finally:
            FICHIER_PID.unlink(missing_ok=True)
            self.journal.fermer()
        if not silencieux:
            self.afficher_bilan()

    # ------------------------------------------------------------------ pilotage

    def detacher(self, etapes, guerre=None, paralleles=PARALLELES_DEFAUT):
        """Relance la commande dans une nouvelle session, sans terminal : tout va dans le journal."""
        if FICHIER_PID.exists() and _vivant(int(FICHIER_PID.read_text())):
            raise CommandError(f"Un batch tourne déjà (pid {FICHIER_PID.read_text()}) : --arreter pour l'arrêter")
        options = (["--guerre", guerre] if guerre else []) + ["--paralleles", str(paralleles)]
        p = subprocess.Popen([sys.executable, "manage.py", "batch", *etapes, *options, "--silencieux"],
                             cwd=settings.BASE_DIR, start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.stdout.write(f"Batch lancé en arrière-plan (pid {p.pid}).\n"
                          f"  Suivi : tail -f batch/journal.log   ·   bilan : python manage.py batch --bilan\n"
                          f"  Arrêt : python manage.py batch --arreter")

    def arreter_batch(self):
        if not FICHIER_PID.exists():
            raise CommandError("Aucun batch en cours (pas de batch/batch.pid)")
        pid = int(FICHIER_PID.read_text())
        if not _vivant(pid):
            FICHIER_PID.unlink(missing_ok=True)
            raise CommandError(f"Le batch (pid {pid}) ne tourne plus")
        os.kill(pid, signal.SIGTERM)
        self.stdout.write(f"Arrêt demandé au batch (pid {pid}) : le traitement en cours est noté ARRÊT.")

    def attendre_les_autres(self):
        """Attend qu'aucune commande lourde ne tourne déjà (lancée à la main, ancien pipeline…)."""
        while autres := _commandes_lourdes_en_cours():
            self.stdout.write(f"Un autre traitement tourne encore ({autres[0]}…), attente d'une minute")
            time.sleep(60)

    # ------------------------------------------------------------------ un traitement

    def lancer(self, etape, cible, *arguments, commande=None, delai=None):
        """Lance UN traitement, teste son code retour, l'inscrit au journal. Renvoie le code retour.

        `arguments` : arguments de manage.py ; `commande` : autre ligne de commande complète (tests).
        Appelée depuis plusieurs fils à la fois (voir lancer_tous) : le module logging est sûr entre fils.
        """
        if self.journal.deja_fait(etape, cible) or self.arret.is_set():
            return 0
        argv = commande or [sys.executable, "manage.py", *arguments]
        debut = time.monotonic()
        p = subprocess.Popen(argv, cwd=settings.BASE_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        with self.verrou:
            self.en_cours[p] = (etape, cible, debut)
        try:
            texte, _ = p.communicate(timeout=delai or DELAI_MAX)
            code = p.returncode
        except subprocess.TimeoutExpired:
            p.kill()
            texte, _ = p.communicate()
            code, texte = 124, (texte or "") + f"\nDélai de {delai or DELAI_MAX} s dépassé"
        finally:
            with self.verrou:
                self.en_cours.pop(p, None)
        # Sorties d'un traitement d'un seul bloc, pour ne pas mêler les lignes des traitements parallèles
        sortie = self.journal.sortie(etape)
        sortie.info("===== [%s] %s\n      %s\n%s", etape, cible, " ".join(argv), (texte or "").rstrip())
        duree = f"{time.monotonic() - debut:.0f}s"
        if self.arret.is_set() and code != 0:
            self.journal.noter("ARRÊT", etape, cible, duree)  # tué par l'arrêt : à refaire
        else:
            self.journal.noter("OK" if code == 0 else "KO", etape, cible, duree, code)
        return code

    def lancer_tous(self, etape, traitements, delai=None):
        """Lance les traitements [(cible, arguments manage.py), …] par self.paralleles à la fois.

        Sur SIGTERM / SIGINT (reçus par le fil principal) : plus aucun lancement, les sous-processus en cours
        sont arrêtés et notés ARRÊT, puis Arret est relevée.
        """
        a_faire = [(c, a) for c, a in traitements if not self.journal.deja_fait(etape, c)]
        self.debut_etape(etape, len(traitements))
        with ThreadPoolExecutor(max_workers=self.paralleles, thread_name_prefix=etape) as pool:
            futurs = {pool.submit(self.lancer, etape, c, *a, delai=delai) for c, a in a_faire}
            try:
                while futurs:
                    _, futurs = wait(futurs, timeout=1, return_when=FIRST_COMPLETED)
            except Arret:
                self.arret.set()
                for f in futurs:
                    f.cancel()
                with self.verrou:
                    processus = list(self.en_cours)
                for p in processus:
                    p.terminate()
                raise
        self.fin_etape(etape)

    def debut_etape(self, etape, nombre):
        self.journal.noter("DÉBUT", etape, f"{nombre} traitement(s)")

    def fin_etape(self, etape):
        self.journal.noter("FIN", etape, self.journal.bilan_etape(etape))

    # ------------------------------------------------------------------ périmètre (--guerre)

    def batailles(self):
        qs = Bataille.objects.all()
        return qs.filter(guerre__wikidata_id=self.guerre) if self.guerre else qs

    def militaires(self):
        qs = Militaire.objects.all()
        if self.guerre:
            qs = qs.filter(participations__bataille__guerre__wikidata_id=self.guerre).distinct()
        return qs

    # ------------------------------------------------------------------ étapes

    def etape_cache(self):
        guerres = [qid for qid, _ in GUERRES_IMPORT if not self.guerre or qid == self.guerre]
        self.lancer_tous("cache", [(f"guerre {qid}", ["precharger_cache", qid]) for qid in guerres], delai=DELAI_CACHE)

    def etape_import(self):
        en_base = set(Bataille.objects.values_list("wikipedia_titre", flat=True))
        listes = [(qid, nom, _lire_liste(qid)) for qid, nom in GUERRES_IMPORT if not self.guerre or qid == self.guerre]
        traitements = []
        for qid, nom, titres in listes:
            for titre in titres:
                if titre in en_base and not self.journal.deja_fait("import", titre):  # importée avant ce batch
                    self.journal.noter("DÉJÀ", "import", titre, "0s")
                traitements.append((titre, ["importer_batailles", "-v", "0", "--guerre", qid, titre]))
        self.lancer_tous("import", traitements)

    def etape_resumes(self):
        pks = list(self.batailles().filter(resume="").order_by("pk").values_list("pk", flat=True))
        self.lancer_tous("resumes", [(f"bataille {pk}", ["completer_resumes", str(pk)]) for pk in pks])

    def etape_relier_batailles(self):
        pks = list(self.batailles().order_by(F("date_debut").asc(nulls_last=True), "pk").values_list("pk", flat=True))
        # --militaires sans valeur : aucun article de militaire ici (c'est l'étape suivante)
        self.lancer_tous("relier-batailles", [
            (f"bataille {pk}", ["relier_batailles", "--batailles", str(pk), "--militaires", "--sans-graphe"]) for pk in pks])

    def etape_relier_militaires(self):
        pks = list(self.militaires().order_by("pk").values_list("pk", flat=True))
        # --batailles sans valeur : aucun article de bataille ici (fait à l'étape précédente)
        self.lancer_tous("relier-militaires", [
            (f"militaire {pk}", ["relier_batailles", "--batailles", "--militaires", str(pk), "--sans-graphe"]) for pk in pks])

    def etape_traites(self):
        guerres = [self.guerre] if self.guerre else GUERRES_TRAITES
        self.lancer_tous("traites", [(f"guerre {qid}", ["importer_traites", qid]) for qid in guerres])

    def _graphe(self, etape):
        self.journal.oublier(etape, "graphe")  # toujours refait ; un seul écrivain Kùzu
        self.lancer_tous(etape, [("graphe", ["graphe_liens", "--construire"])])

    def etape_graphe(self):
        self._graphe("graphe")

    def etape_graphe_final(self):
        self._graphe("graphe-final")

    def etape_entourage(self):
        pks = list(self.militaires().filter(entourage_maj__isnull=True).order_by("pk").values_list("pk", flat=True))
        self.lancer_tous("entourage", [(f"militaire {pk}", ["construire_chronologie", str(pk), "--entourage"]) for pk in pks])

    def etape_fiches(self):
        pks = list(self.militaires().filter(fiche_maj__isnull=True).order_by("pk").values_list("pk", flat=True))
        # Sans le graphe ni les liens entre personnes : traitements globaux, faits une fois à la fin
        self.lancer_tous("fiches", [
            (f"militaire {pk}", ["completer_fiches", str(pk), "--sans-graphe", "--sans-liens-personnes"]) for pk in pks])

    def etape_anciennes(self):
        if self.guerre:
            return  # hors du périmètre d'une guerre de la période
        self.journal.oublier("anciennes", "liste")  # toujours refaite : de nouveaux militaires ont pu arriver
        self.lancer_tous("anciennes", [("liste", ["lister_anciennes"])])
        if not FICHIER_ANCIENNES.exists():
            return
        en_base = set(Bataille.objects.values_list("wikipedia_titre", flat=True))
        traitements = []
        for ligne in FICHIER_ANCIENNES.read_text(encoding="utf-8").splitlines():
            titre, guerre, *_ = ligne.split("\t") + [""]
            if not titre or titre in en_base:
                continue
            traitements.append((titre, ["importer_batailles", "-v", "0", "--sans-ajout",
                                        *(["--guerre", guerre] if guerre else []), titre]))
        self.lancer_tous("import-anciennes", traitements)

    def etape_relier_anciennes(self):
        if self.guerre:
            return
        anciennes = Bataille.objects.filter(date_debut__year__lt=1792).order_by("date_debut", "pk")
        pks = list(anciennes.values_list("pk", flat=True))
        if not pks:
            return
        # 1. Article de chaque bataille : militaires de la base qui y sont cités
        self.lancer_tous("relier-anciennes", [
            (f"bataille {pk}", ["relier_batailles", "--batailles", str(pk), "--militaires", "--sans-ajout",
                                "--sans-graphe"]) for pk in pks])
        # 2. Article de chaque vétéran (né avant 1777) : batailles qu'il cite, désormais en base
        veterans = Militaire.objects.exclude(date_naissance__year__gt=1776).order_by("pk").values_list("pk", flat=True)
        self.lancer_tous("relier-anciennes", [
            (f"militaire {pk}", ["relier_batailles", "--batailles", "--militaires", str(pk), "--sans-ajout",
                                 "--sans-graphe"]) for pk in veterans])

    def etape_origines(self):
        self.journal.oublier("origines", "global")  # toujours refait : de nouveaux lieux ont pu arriver
        self.lancer_tous("origines", [("global", ["precharger_origines"])])

    def etape_distinctions(self):
        self.journal.oublier("distinctions", "global")  # toujours refait : nouveaux militaires, chronologies
        self.lancer_tous("distinctions", [("global", ["distinctions"])])

    def etape_vignettes(self):
        self.journal.oublier("vignettes", "global")  # toujours refait : les imports écrivent des Special:FilePath
        self.lancer_tous("vignettes", [("global", ["vignettes_commons"])])

    def etape_images(self):
        self.journal.oublier("images", "global")  # toujours refait : nouvelles images des derniers imports
        self.lancer_tous("images", [("global", ["images_locales"])])

    def etape_liens_personnes(self):
        self.journal.oublier("liens-personnes", "global")  # toujours refait
        self.lancer_tous("liens-personnes", [("global", ["completer_fiches", "--liens-personnes", "--sans-graphe"])])

    # ------------------------------------------------------------------ bilan

    def afficher_bilan(self):
        statuts = derniers_statuts(DOSSIER / "journal.log")
        if not statuts:
            self.stdout.write("Aucun traitement dans le journal.")
            return
        self.stdout.write(f"Bilan de {DOSSIER / 'journal.log'} (dernier statut de chaque traitement)")
        ordre = list(ETAPES) + ["import-anciennes"]
        presentes = {k[0] for k in statuts}
        for etape in [e for e in ordre if e in presentes] + sorted(presentes - set(ordre)):
            n = {"OK": 0, "DÉJÀ": 0, "KO": 0}
            ko = []
            for (e, cible), s in statuts.items():
                if e == etape:
                    n[s] += 1
                    if s == "KO":
                        ko.append(cible)
            self.stdout.write(f"  {etape:18} {n['OK']:5} OK  {n['DÉJÀ']:5} DÉJÀ  {n['KO']:5} KO")
            for cible in ko:
                self.stdout.write(self.style.ERROR(f"      KO : {cible}"))


# ---------------------------------------------------------------------- outils

def _texte(b):
    if b is None:
        return ""
    return b.decode("utf-8", "replace") if isinstance(b, bytes) else b


def _lire_liste(qid):
    chemin = DOSSIER / "listes" / f"{qid}.txt"
    return [t.strip() for t in chemin.read_text(encoding="utf-8").splitlines() if t.strip()]


def _vivant(pid):
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError):
        return False


def _commandes_lourdes_en_cours():
    """Lignes de commande des commandes lourdes qui tournent (hors ce processus), lues dans /proc."""
    trouvees = []
    for d in Path("/proc").iterdir():
        if not d.name.isdigit() or int(d.name) == os.getpid():
            continue
        try:
            argv = (d / "cmdline").read_bytes().decode("utf-8", "replace").split("\0")
        except OSError:
            continue
        # Un vrai processus python … manage.py <commande lourde> (pas un shell qui contient ce texte)
        if (len(argv) >= 3 and "python" in Path(argv[0]).name and argv[1].endswith("manage.py")
                and argv[2] in COMMANDES_LOURDES):
            trouvees.append(" ".join(argv[1:3]))
    return trouvees
