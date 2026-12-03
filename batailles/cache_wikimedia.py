"""Cache permanent des réponses Wikipédia et Wikidata (fichier SQLite à part : cache_wikimedia.sqlite3).

Une information obtenue une fois n'est plus jamais redemandée, quelle que soit la commande ou la guerre
traitée : les mêmes batailles, lieux, grades et parents reviennent des centaines de fois d'un militaire à
l'autre, et Wikidata répond 429 (« trop de requêtes ») quand on l'interroge trop.

Tables (une ligne par élément, contenu JSON compressé par zlib) :
- entites   : entité Wikidata complète (claims, labels, descriptions, sitelinks), par QID ; « missing » compris ;
- pages     : article rendu de fr.wikipedia (titre canonique, QID, HTML, propriétés), par titre demandé ;
- titres    : titre Wikipédia -> QID (None si la page n'a pas d'élément Wikidata) ;
- resumes   : premier paragraphe d'un article ("" s'il n'y en a pas) ;
- requetes  : réponse d'une requête SPARQL ou d'un appel d'API, par texte de la requête ;
- faits     : extrait léger d'une entité pour les statistiques (libellé, pays, lieu…), voir faits().

Pas d'expiration : `manage.py cache_wikimedia` pour voir, oublier ou vider ; WIKIMEDIA_SANS_CACHE=1 dans
l'environnement pour ignorer le cache en lecture (les réponses fraîches le mettent alors à jour).
Le fichier est désigné par settings.WIKIMEDIA_CACHE (None : pas de cache, par exemple pendant les tests).
"""

import json
import os
import sqlite3
import threading
import zlib
from datetime import datetime

from django.conf import settings

TABLES = ("entites", "pages", "titres", "resumes", "requetes", "faits")
_local = threading.local()


def chemin():
    return getattr(settings, "WIKIMEDIA_CACHE", None)


def actif():
    return chemin() is not None


def lecture_active():
    return actif() and os.environ.get("WIKIMEDIA_SANS_CACHE", "") not in ("1", "oui", "true")


def _connexion():
    """Une connexion par fil et par fichier (le serveur Django est multi-fil)."""
    c = getattr(_local, "connexions", {}).get(str(chemin()))
    if c is None:
        c = sqlite3.connect(str(chemin()), timeout=30, isolation_level=None)
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        for t in TABLES:
            c.execute(f"CREATE TABLE IF NOT EXISTS {t} (cle TEXT PRIMARY KEY, valeur BLOB NOT NULL, date TEXT NOT NULL)")
        _local.connexions = {**getattr(_local, "connexions", {}), str(chemin()): c}
    return c


def _coder(v):
    return zlib.compress(json.dumps(v, ensure_ascii=False).encode("utf-8"), 6)


def _decoder(b):
    return json.loads(zlib.decompress(b).decode("utf-8"))


def lire(table, cles):
    """{clé: valeur} des clés présentes dans le cache (vide si le cache est inactif ou ignoré)."""
    cles = list(dict.fromkeys(cles))
    if not cles or not lecture_active():
        return {}
    c, res = _connexion(), {}
    for i in range(0, len(cles), 500):
        lot = cles[i:i + 500]
        q = f"SELECT cle, valeur FROM {table} WHERE cle IN ({','.join('?' * len(lot))})"
        for cle, valeur in c.execute(q, lot):
            res[cle] = _decoder(valeur)
    return res


_FAITS = {}


def faits(qid):
    """Ce que les statistiques lisent d'une entité (libellé, P17, P31, P131, P276, dissous ?), mémorisé.

    Les entités complètes (France : plusieurs Mo) sont longues à décoder : une page qui en lit des milliers
    passe ainsi de 20 s à moins d'une seconde. None si l'entité n'est pas dans le cache.
    """
    if qid not in _FAITS:
        f = lire_un("faits", qid, "absent") if qid else None
        if f == "absent":  # calculé une fois depuis l'entité, puis gardé dans la table faits
            from . import wikimedia as w
            e = lire_un("entites", qid)
            f = None if not e or "missing" in e else {
                "libelle": w.libelle(e), "dissous": bool(w.valeurs(e, "P576")),
                **{p: w.qids_de(e, p) for p in ("P17", "P31", "P131", "P276")}}
            if e:
                ecrire("faits", {qid: f})
        _FAITS[qid] = f
    return _FAITS[qid]


def lire_un(table, cle, defaut=None):
    return lire(table, [cle]).get(cle, defaut)


def ecrire(table, valeurs):
    """Enregistre {clé: valeur} (remplace l'existant)."""
    if not valeurs or not actif():
        return
    date = datetime.now().isoformat(timespec="seconds")
    c = _connexion()
    c.execute("BEGIN IMMEDIATE")
    try:
        c.executemany(f"INSERT OR REPLACE INTO {table} (cle, valeur, date) VALUES (?, ?, ?)",
                      [(k, _coder(v), date) for k, v in valeurs.items()])
        if table == "entites":  # entité mise à jour : son extrait sera recalculé
            c.executemany("DELETE FROM faits WHERE cle = ?", [(k,) for k in valeurs])
            for k in valeurs:
                _FAITS.pop(k, None)
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise


def oublier(table, cles):
    if not actif():
        return 0
    c = _connexion()
    n = 0
    for cle in cles:
        n += c.execute(f"DELETE FROM {table} WHERE cle = ?", (cle,)).rowcount
    return n


def vider(table=None):
    if not actif():
        return 0
    c = _connexion()
    return sum(c.execute(f"DELETE FROM {t}").rowcount for t in ([table] if table else TABLES))


def statistiques():
    """{table: (nombre, octets compressés, plus ancienne date, plus récente date)}."""
    if not actif():
        return {}
    c = _connexion()
    return {t: c.execute(f"SELECT COUNT(*), COALESCE(SUM(LENGTH(valeur)), 0), MIN(date), MAX(date) FROM {t}").fetchone()
            for t in TABLES}
