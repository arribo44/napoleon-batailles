"""Données de la page « Statistiques des distinctions » : décorations, titres, dignités, hommages et noms gravés
sur l'arc de triomphe de l'Étoile (tables Distinction, Hommage, InscriptionArc, remplies par `manage.py distinctions`).

Envoyées à la page en JSON compact ; le filtre « Guerre » est appliqué dans le navigateur (statistiques_distinctions.js) :
un militaire compte dans une guerre s'il a combattu dans l'une de ses batailles.
"""

import re
from collections import defaultdict

from django.db.models import Count, Max

from .models import Distinction, Hommage, InscriptionArc, Militaire, Participation

ANNEE_DEBUT = 1792
RANGS = ["chevalier", "officier", "commandeur", "grand officier", "grand-croix"]
RE_TITRE = re.compile(r"^(prince|duc|marquis|comte|vicomte|baron|chevalier)", re.I)
TITRES = ["prince", "duc", "marquis", "comte", "vicomte", "baron", "chevalier"]

_memo = {}


def _version():
    return (Distinction.objects.count(), Hommage.objects.count(), InscriptionArc.objects.filter(militaire__isnull=False).count(),
            tuple(Militaire.objects.aggregate(n=Count("id"), d=Max("date_import")).values()), Participation.objects.count())


def donnees():
    v = _version()
    if _memo.get("version") != v:
        _memo.update(version=v, donnees=_calculer())
    return _memo["donnees"]


def _calculer():
    guerres = defaultdict(set)
    for mid, g, d in Participation.objects.values_list("militaire_id", "bataille__guerre_id", "bataille__date_debut"):
        if not (d and d.year < ANNEE_DEBUT):
            guerres[mid].add(g or 0)

    # Hors souverains : décorés de par leur rang, ils écraseraient les classements
    militaires = {m.pk: m for m in Militaire.objects.exclude(categorie=Militaire.Categorie.SOUVERAIN)
                  .only("pk", "nom", "categorie", "type_deces")}
    def ref(mid):
        return mid if mid in militaires else None

    distinctions = []
    for d in Distinction.objects.filter(militaire_id__in=militaires).only("militaire_id", "nature", "ordre", "pays", "rang", "libelle", "date"):
        if d.nature == "titre":
            m = RE_TITRE.match(d.libelle)
            groupe = m.group(1).lower() if m else "autre"
            empire = bool(re.search(r"de l'Empire", d.libelle))
        else:
            groupe, empire = "", False
        # [militaire, nature, ordre, pays, rang, année, libellé, titre (groupe), titre d'Empire]
        distinctions.append([d.militaire_id, {"decoration": "d", "titre": "t", "dignite": "g"}[d.nature], d.ordre, d.pays, d.rang, d.date.year if d.date else None,
                             d.libelle, groupe, int(empire)])

    arc = [[i.pilier, i.colonne, i.ligne, i.nom_grave, int(i.souligne), ref(i.militaire_id),
            "https://fr.wikipedia.org/wiki/" + i.wikipedia_titre.replace(" ", "_") if i.wikipedia_titre else ""]
           for i in InscriptionArc.objects.order_by("colonne", "ligne")]
    armees = {i.pilier: i.armees for i in InscriptionArc.objects.order_by("colonne")}
    hommages = [[h.militaire_id, h.type] for h in Hommage.objects.exclude(type="arc").filter(militaire_id__in=militaires)
                .only("militaire_id", "type")]

    concernes = {d[0] for d in distinctions} | {a[5] for a in arc if a[5]} | {h[0] for h in hommages}
    return {
        "militaires": {m.pk: [m.nom, m.get_absolute_url(), m.categorie, sorted(guerres.get(m.pk, ())), m.type_deces]
                       for m in militaires.values() if m.pk in concernes},
        "nb_militaires": len(militaires),
        # Militaires par guerre (dénominateur des pourcentages quand un filtre est choisi)
        "effectifs": {g: sum(1 for mid, gs in guerres.items() if g in gs and mid in militaires)
                      for g in {g for gs in guerres.values() for g in gs}},
        "distinctions": distinctions,
        "arc": arc,
        "armees": armees,
        "hommages": hommages,
        "types_hommage": dict(Hommage.Type.choices),
        "rangs": RANGS,
        "titres": TITRES,
    }
