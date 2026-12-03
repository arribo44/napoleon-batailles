"""Extraction des chiffres « Forces en présence » et « Pertes » des infobox.

Le texte est découpé en segments, un par nombre (ou fourchette de nombres) ; la catégorie
est donnée par les mots qui suivent le nombre (« 11 500 prisonniers 180 canons » -> deux
segments), sinon par ceux qui le précèdent (« Tués : 1 200 »), sinon par défaut selon la
section (forces -> hommes ; pertes -> pertes sans détail, à vérifier).

Exemples :
  « 75 000 »                         -> hommes 75 000
  « 41 000 hommes en renfort »       -> renforts 41 000
  « 10 000 – 12 000 morts »          -> morts 10 000 à 12 000
  « 13 000 morts ou blessés »        -> morts ou blessés 13 000
  « 45 à 50 drapeaux »               -> drapeaux 45 à 50
"""

import re

from django.db import transaction

from .models import Bataille, Effectif

C = Effectif.Categorie
S = Effectif.Section

_ESP = r"[   .]"
_NOMBRE = r"\d{1,3}(?:" + _ESP + r"\d{3})+|\d+"
# Nombre ou fourchette ; on exclut les ordinaux (« 6e corps », « 1re division »)
RE_VALEUR = re.compile(
    r"(?<![\w,])(" + _NOMBRE + r")(?:\s*(?:–|—|-|à|/)\s*(" + _NOMBRE + r"))?(?!\d)(?!\s?(?:e|er|re|ème|eme)\b)"
)

# (motif, catégorie) — en cas d'égalité de position, le motif le plus long gagne
MOTS = [
    # « morts, blessés ou prisonniers » : un total qui inclut les prisonniers
    (r"(?:morts|tués),?\s*blessés,?\s*(?:ou|et)\s*(?:prisonniers|disparus)", C.PERTES),
    (r"(?:morts|tués)\s*(?:,|ou|et)\s*blessés|hors de combat|tués/blessés|morts/blessés", C.MORTS_BLESSES),
    (r"morts?|tués?|décédés?", C.MORTS),
    (r"blessés?", C.BLESSES),
    (r"prisonniers?|capturés?|faits prisonniers", C.PRISONNIERS),
    (r"disparus?", C.DISPARUS),
    (r"canons?|pièces(?: d'artillerie)?|bouches à feu", C.CANONS),
    (r"drapeaux?|étendards?|aigles?", C.DRAPEAUX),
    (r"navires?|vaisseaux?|frégates?|brûlots?|corvettes?|bricks?|goélettes?|cotres?|chaloupes?|canonnières?|"
     r"galères?|galiotes?|flûtes?|bombardes?|chebecs?|chébecs?|tartanes?|bâtiments?|voiles|transports?|"
     r"navires? de ligne|bateaux?", C.NAVIRES),
    (r"hommes|soldats|combattants|fantassins|cavaliers|sabres|baïonnettes|militaires", C.HOMMES),
    (r"pertes?", C.PERTES),
]
RE_MOTS = [(re.compile(r"\b(?:" + m + r")\b", re.IGNORECASE), c) for m, c in MOTS]
RE_RENFORT = re.compile(r"renforts?|réserves?|non[- ]engagés?|non engagés?|arrivés? (?:en fin|tardivement)", re.IGNORECASE)
MOIS = r"(?:janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre)"
# « 6 juin », « du 21 au 23 août », « (combats du 12 au 20 octobre) », « le 14 juillet 1795 » : des dates, pas des chiffres
RE_DATE = re.compile(r"\b(?:\d{1,2}(?:er)?\s*(?:au|et|-|–)\s*)?\d{1,2}(?:er)?\s+" + MOIS + r"\b(?:\s+\d{4})?", re.IGNORECASE)
# Matériel pris ou perdu (pas de catégorie) : ignoré
RE_MATERIEL = re.compile(r"^\s*(?:\w+\s+){0,2}?(?:caissons?|ch?arr?iots?|cartouches?|fusils?|carabines?|munitions?|"
                         r"voitures?|fourgons?|chevaux|mulets?|bœufs?|rations?|tentes?)\b", re.IGNORECASE)
RE_APPROX = re.compile(r"environ|~|≈|plus de|près de|moins de|au moins|quelque|approximativement|\?", re.IGNORECASE)
RE_SOUS_ENSEMBLE = re.compile(r"\bdont\s*$", re.IGNORECASE)


def _entier(texte):
    return int(re.sub(r"\D", "", texte))


def _categorie(texte):
    """Première catégorie citée dans le texte (la plus longue en cas d'égalité)."""
    trouves = []
    for motif, cat in RE_MOTS:
        m = motif.search(texte)
        if m:
            trouves.append((m.start(), -(m.end() - m.start()), cat))
    return min(trouves)[2] if trouves else None


def analyser(texte, section):
    """Texte d'une section d'infobox (un camp) -> [dict(categorie, min, max, approximatif, a_verifier, texte)]."""
    resultat = []
    for ligne in (l.strip() for l in (texte or "").split("\n")):
        if not ligne:
            continue
        lue = RE_DATE.sub(lambda m: " " * len(m.group()), ligne)  # dates masquées (mêmes positions)
        valeurs = list(RE_VALEUR.finditer(lue))
        for i, m in enumerate(valeurs):
            debut_suivant = valeurs[i + 1].start() if i + 1 < len(valeurs) else len(ligne)
            fin_precedent = valeurs[i - 1].end() if i else 0
            apres, avant = lue[m.end():debut_suivant], lue[fin_precedent:m.start()]
            if RE_MATERIEL.match(apres):  # « 50 caissons », « 60 000 cartouches »
                continue
            if RE_SOUS_ENSEMBLE.search(avant):  # « dont 10 000 cavaliers » : déjà compté dans le total
                continue
            vmin = _entier(m.group(1))
            vmax = _entier(m.group(2)) if m.group(2) else vmin
            if vmax < vmin:  # « 12 000 – 10 000 »
                vmin, vmax = vmax, vmin
            cat = _categorie(apres) or _categorie(avant)
            a_verifier = False
            # « 28 navires de ligne / 4 frégates / 3 autres » : « autres » reprend la catégorie de la ligne précédente
            if cat is None and re.match(r"\s*autres?\b", apres, re.I) and resultat:
                cat = resultat[-1]["categorie"]
            # « Morts ou blessés 3 129 Britanniques, 2 038 Portugais » : la catégorie du chiffre précédent de la ligne
            if cat is None and i and resultat and resultat[-1]["texte"] == ligne[:500]:
                cat = resultat[-1]["categorie"]
            if cat is None:
                # Nombre seul : une année (« chiffres de 1806 ») ou une valeur sans unité
                if not m.group(2) and 1700 <= vmin <= 1899 and not re.search(_ESP, m.group(1)):
                    continue
                cat = C.HOMMES if section == S.FORCES else C.PERTES
                a_verifier = section == S.PERTES or bool(apres.strip(" .;,()"))
            # Selon la section, un même mot change de sens
            if section == S.FORCES and cat in (C.HOMMES, C.PERTES) and RE_RENFORT.search(ligne):
                cat = C.RENFORTS
            if section == S.PERTES and cat == C.CANONS:
                cat = C.CANONS_PERDUS
            if section == S.PERTES and cat == C.HOMMES:
                cat, a_verifier = C.PERTES, True
            resultat.append({
                "categorie": cat, "valeur_min": vmin, "valeur_max": vmax,
                "approximatif": bool(RE_APPROX.search(avant + apres)),
                "a_verifier": a_verifier, "texte": ligne[:500],
            })
    # Une même catégorie citée deux fois dans un camp (deux estimations ?) : à vérifier
    vues = {}
    for r in resultat:
        vues.setdefault(r["categorie"], []).append(r)
    for groupe in vues.values():
        # Plusieurs lignes de navires (ligne, frégates, brûlots…) ou de canons s'additionnent : rien à vérifier
        # Plusieurs chiffres d'une même ligne (« 3 129 Britanniques, 2 038 Portugais ») aussi
        # Lignes de combats distincts (« Lérida : 8 000 tués… », « Margalef : 3 000… ») aussi
        etiquettes = [re.match(r"\s*([^:\d]{2,40}?)\s*:", r["texte"]) for r in groupe]
        distincts = all(etiquettes) and len({e.group(1).lower() for e in etiquettes}) == len({r["texte"] for r in groupe})
        if (len(groupe) > 1 and groupe[0]["categorie"] not in (C.HOMMES, C.NAVIRES, C.CANONS, C.CANONS_PERDUS)
                and len({r["texte"] for r in groupe}) > 1 and not distincts):
            for r in groupe:
                r["a_verifier"] = True
    return resultat


RE_FRANCE = re.compile(r"fran[cç]ais|france|république française|empire français", re.IGNORECASE)


def camp_francais(bataille):
    """Index du camp dont les belligérants sont la France (None si ambigu)."""
    trouves = [i for i, camp in enumerate(bataille.camps, 1) if RE_FRANCE.search(camp.get("belligérants", ""))]
    return trouves[0] if len(trouves) == 1 else None


SECTIONS = {"forces en présence": S.FORCES, "forces": S.FORCES, "pertes": S.PERTES}


PERTES_HUMAINES = {C.MORTS, C.BLESSES, C.MORTS_BLESSES, C.PERTES}


def remplir_effectifs(bataille):
    """(Re)calcule les effectifs d'une bataille à partir du texte stocké (aucun appel réseau).

    Un camp sans morts ni blessés dans l'infobox reprend ceux lus dans le récit de l'article
    (infobox["pertes_recit"], voir importation.pertes_du_recit), marqués à vérifier.
    """
    # Lignes validées à la main : gardées telles quelles ; la ligne d'infobox qui les a produites n'est pas relue
    validees = list(bataille.effectifs.filter(valide=True))
    deja = {(e.camp, e.section, e.texte, e.valeur_source) for e in validees}
    lignes = []
    recit = (bataille.infobox or {}).get("pertes_recit", {}).get("camps", {})
    for i, camp in enumerate(bataille.camps, 1):
        for cle, section in SECTIONS.items():
            for r in analyser(camp.get(cle, ""), section):
                lignes.append(Effectif(bataille=bataille, camp=i, section=section, **r))
        if not any(l.camp == i and l.section == S.PERTES and l.categorie in PERTES_HUMAINES for l in lignes + validees):
            for t in recit.get(str(i), []):
                for r in analyser(t, S.PERTES):
                    r.update(a_verifier=True, texte=f"Récit de l'article : {t}")
                    lignes.append(Effectif(bataille=bataille, camp=i, section=S.PERTES, **r))
    for l in lignes:
        l.valeur_source = l.valeur_min
    lignes = [l for l in lignes if (l.camp, l.section, l.texte, l.valeur_source) not in deja]
    with transaction.atomic():
        bataille.effectifs.filter(valide=False).delete()
        Effectif.objects.bulk_create(lignes)
        bataille.camp_francais = camp_francais(bataille)
        bataille.save(update_fields=["camp_francais"])
    return lignes + validees


def remplir_tout():
    return {b.nom: len(remplir_effectifs(b)) for b in Bataille.objects.all()}
