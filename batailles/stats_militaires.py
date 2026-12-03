"""Données de la page « Statistiques des militaires » (carrières, commandement, origines, destins, titres).

Tout est calculé ici, une fois, puis envoyé à la page en JSON compact : le filtre « Guerre » est appliqué dans le
navigateur (statistiques_militaires.js). Un militaire compte dans une guerre s'il a combattu dans l'une de ses
batailles (comme pour les décès de la page Statistiques).

Les départements de naissance viennent du cache Wikimedia (lieu de naissance -> P131 « situé dans » remonté
jusqu'au département) : aucune requête réseau ici ; `manage.py precharger_origines` complète le cache.
"""

import re
from collections import defaultdict

from django.db.models import Count, Max

from . import cache_wikimedia as cache
from . import wikimedia as w
from .carriere import normaliser_grade
from .issues import classer_issue
from .models import Bataille, Evenement, Guerre, LieuMilitaire, Militaire, Participation, Relation

E = Evenement.Type
ANNEE_DEBUT = 1792

# Paliers de carrière : (rang minimal dans carriere.GRADES, libellé)
PALIERS = [(6, "Sous-lieutenant"), (8, "Capitaine"), (10, "Colonel / chef de brigade"),
           (12, "Général de brigade"), (13, "Général de division"), (15, "Maréchal")]

TITRES = ["prince", "duc", "comte", "baron", "chevalier"]
RE_TITRE = re.compile(r"^(prince|duc|comte|baron|chevalier)\b", re.I)

LEGION = ["Légionnaire / chevalier", "Officier", "Commandeur", "Grand officier", "Grand aigle / grand-croix"]
RE_LEGION = [(4, re.compile(r"grand[- ](aigle|croix|cordon)", re.I)), (3, re.compile(r"grand[- ]officier", re.I)),
             (2, re.compile(r"commandeur", re.I)), (1, re.compile(r"\bofficier", re.I)),
             (0, re.compile(r"chevalier|légionnaire|membre", re.I))]
RE_PAIR = re.compile(r"pair de France|chambre des pairs", re.I)

Q_DEPARTEMENT = "Q6465"
Q_PAYS = {"Q6256", "Q3624078", "Q7275"}  # pays, État souverain, État

_memo = {}


def _version():
    return (tuple(Militaire.objects.aggregate(n=Count("id"), d=Max("date_import")).values()), Evenement.objects.count(),
            Participation.objects.count(), Relation.objects.count(), Bataille.objects.count(),
            LieuMilitaire.objects.count())


def donnees():
    """Données de la page (mémorisées tant que la base ne change pas)."""
    v = _version()
    if _memo.get("version") != v:
        _memo.update(version=v, donnees=_calculer())
    return _memo["donnees"]


def departement(qid_lieu, profondeur=8):
    """Département français d'un lieu, d'après le cache seulement (None si inconnu ou hors cache)."""
    vus = set()
    q = qid_lieu
    for _ in range(profondeur):
        if not q or q in vus:
            return None
        vus.add(q)
        e = cache.faits(q)
        if not e:
            return None
        if Q_DEPARTEMENT in e["P31"]:
            return e["libelle"]
        q = (e["P131"] or [None])[0]
    return None


def _annee(d):
    return d.year if d else None


def _calculer():
    batailles = {b.pk: b for b in Bataille.objects.defer("infobox", "camps", "resume", "issue", "legende_image")}
    guerres = {g.pk: g.nom for g in Guerre.objects.all()}
    b_json = {}
    for b in batailles.values():
        a = _annee(b.date_debut)
        b_json[b.pk] = [b.nom, b.get_absolute_url(), a, b.guerre_id or 0, classer_issue(b.issue, a), b.camp_francais]

    parts = defaultdict(list)
    for militaire_id, bataille_id, role, camp in Participation.objects.values_list("militaire_id", "bataille_id", "role", "camp"):
        parts[militaire_id].append((bataille_id, role, camp))

    evts = defaultdict(list)
    for mid, type_, titre, d in (Evenement.objects.filter(type__in=[E.GRADE, E.TITRE, E.DISTINCTION, E.FONCTION, E.CONFLIT])
                                 .values_list("militaire_id", "type", "titre", "date")):
        evts[mid].append((type_, titre, d))

    naissance = {}
    for mid, qid, pays in (LieuMilitaire.objects.filter(type=LieuMilitaire.Type.NAISSANCE)
                           .values_list("militaire_id", "lieu__wikidata_id", "lieu__pays")):
        naissance.setdefault(mid, (qid, pays))

    familles = _familles()

    militaires = []
    for m in Militaire.objects.defer("deces_justification", "descendance").order_by("nom"):
        nai, dec = _annee(m.date_naissance), _annee(m.date_deces)
        bs, anciennes, fr = [], set(), False
        for bid, role, camp in parts.get(m.pk, []):
            b = batailles.get(bid)
            if b is None:
                continue
            a = _annee(b.date_debut)
            cote = None if not (b.camp_francais and camp) else int(camp == b.camp_francais)
            if a and a < ANNEE_DEBUT:
                anciennes.add(guerres.get(b.guerre_id) or "Autres batailles")
                continue
            fr = fr or cote == 1
            bs.append([bid, "c" if role == Participation.Role.COMMANDANT else "p", cote])

        paliers, titres, legion, pair = {}, {}, {}, None
        for type_, titre, d in evts.get(m.pk, []):
            a = d.year
            if type_ == E.GRADE:
                _, rang = normaliser_grade(titre)
                if rang is None:
                    continue
                # Palier de ce grade seulement (un premier grade connu de général ne date pas le grade de capitaine)
                seuil = max((s for s, _ in PALIERS if rang >= s), default=None)
                if seuil is not None and (seuil not in paliers or a < paliers[seuil]):
                    paliers[seuil] = a
            elif type_ == E.TITRE and (t := RE_TITRE.match(titre)):
                k = t.group(1).lower()
                titres[k] = min(a, titres.get(k, a))
                if RE_PAIR.search(titre) and a >= 1814:
                    pair = min(a, pair or a)
            elif type_ == E.DISTINCTION and "légion d'honneur" in titre.lower():
                k = next((i for i, r in RE_LEGION if r.search(titre)), 0)
                legion[k] = min(a, legion.get(k, a))
            elif type_ == E.FONCTION and RE_PAIR.search(titre) and a >= 1814:
                pair = min(a, pair or a)
            elif type_ == E.CONFLIT and a < ANNEE_DEBUT and re.match(r"guerre", titre, re.I):
                anciennes.add(titre[:1].upper() + titre[1:])

        lieu = naissance.get(m.pk)
        militaires.append({
            "i": m.pk, "n": m.nom, "u": m.get_absolute_url(), "c": m.categorie, "nai": nai, "dec": dec,
            "td": m.type_deces, "b": bs, "fr": fr,
            "pal": {str(k): v for k, v in paliers.items()},
            "ti": titres, "lh": {str(k): v for k, v in legion.items()}, "pair": pair,
            "anc": sorted(anciennes),
            "pays": lieu[1] if lieu else "",
            "dep": departement(lieu[0]) if lieu and lieu[1] == "France" else None,
            "fam": familles.get(m.pk),
        })
    return {
        "militaires": militaires,
        "batailles": b_json,
        "paliers": [[s, lib] for s, lib in PALIERS],
        "titres": TITRES,
        "legion": LEGION,
    }


def _familles():
    """{pk du militaire: n° de famille} : militaires reliés par un lien de parenté (Wikidata), en composantes connexes."""
    voisins = defaultdict(set)
    for a, b in (Relation.objects.exclude(type=Relation.Type.CITEE).filter(personne__militaire__isnull=False)
                 .values_list("militaire_id", "personne__militaire_id")):
        if a != b:
            voisins[a].add(b)
            voisins[b].add(a)
    numero, n = {}, 0
    for depart in sorted(voisins):
        if depart in numero:
            continue
        n += 1
        pile = [depart]
        while pile:
            x = pile.pop()
            if x in numero:
                continue
            numero[x] = n
            pile.extend(voisins[x] - numero.keys())
    return numero
