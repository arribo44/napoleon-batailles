"""Corrections faites à la main dans les chronologies, réappliquées à chaque reconstruction.

construire_chronologie efface puis recrée les événements d'un militaire : une correction faite seulement dans
la base serait perdue. Chaque correction désigne les événements par la fiche (QID Wikidata), la date lue
à l'import et le type, ou par un extrait de leur texte (« contient », pour les phrases datées seulement
par l'entourage, après coup) ; elle les redate (« date »), change leur libellé (« titre », « texte » ; pour un grade,
« grade » garde le libellé court de la liste des grades de la fiche) ou les retire (« supprimer »).
"""

import datetime

d = datetime.date

# QID du militaire -> corrections
CORRECTIONS = {
    # Johann Weber : la phrase cite la deuxième bataille de Zurich (27 septembre 1799) avant de dire qu'il est
    # « nommé brigadier, commandant d'une demi-brigade de la légion helvétique » ; or il meurt le 25 mai 1799.
    # Nomination datée du 24 mai 1799, en une seule ligne (le grade et la fonction viennent de la même phrase).
    "Q3180648": [
        {"date_lue": d(1799, 9, 27), "types": ("grade",), "date": d(1799, 5, 24), "grade": "brigadier",
         "titre": "Weber est nommé brigadier, commandant d'une demi-brigade de la légion helvétique.",
         "texte": "Weber est nommé brigadier, commandant d'une demi-brigade de la légion helvétique."},
        {"date_lue": d(1799, 9, 27), "types": ("fonction",), "supprimer": True},
    ],
    # Alexander Hood (1758-1798) : l'article date du « 2 avril 1798 » le combat du Mars contre L'Hercule, où il est
    # tué ; il a eu lieu le 21 avril 1798, date de sa mort (Wikidata). Sa mort est racontée sur la ligne du décès ;
    # la phrase sur la force des deux vaisseaux, datée par « lancé en 1798 », est retirée.
    "Q1407752": [
        {"date_lue": d(1798, 4, 2), "types": ("recit",), "date": d(1798, 4, 21),
         "titre": "Le 21 avril 1798, le Mars combat le vaisseau français L'Hercule au crépuscule au large de la pointe du Raz.",
         "texte": "Le 21 avril 1798, le Mars combat le vaisseau français L'Hercule au crépuscule au large de la pointe du Raz. "
                  "L'Hercule tente de s'échapper à travers le passage du Raz mais, la marée l'entraînant dans la mauvaise "
                  "direction, il est obligé de jeter l'ancre. Les deux vaisseaux sont de force égale, tous deux de 74 canons. "
                  "Après une heure et demie d'un sanglant combat rapproché, le vaisseau français amène son pavillon."},
        {"date_lue": d(1798, 1, 1), "types": ("recit",), "supprimer": True},
        {"date_lue": d(1798, 4, 21), "types": ("deces",),
         "titre": "Mort au combat à bord du Mars, au large de la pointe du Raz",
         "texte": "Le capitaine Hood est mortellement blessé à la cuisse (artère fémorale sectionnée). Selon les récits "
                  "anglais, il meurt juste après avoir reçu l'épée du capitaine L'Héritier en signe de reddition."},
    ],
    # Horace Vernet : Wikidata le dit « pensionnaire de la Villa Médicis » en 1782, avant sa naissance (1789) ;
    # c'est son père, Carle Vernet, qui y était pensionnaire.
    "Q161145": [
        {"date_lue": d(1782, 1, 1), "types": ("distinction",), "supprimer": True},
    ],
    # Honoré Vial : la phrase de l'article qui présente son frère Jacques (né en 1774) n'est pas un fait de sa vie
    "Q3140260": [
        {"contient": "Jacques Vial, né à Antibes le 9 août 1774", "supprimer": True},
    ],
}


def _vise(c, e):
    if c.get("contient"):
        return c["contient"] in (e.get("titre") or "") or c["contient"] in (e.get("texte") or "")
    return e["date"] == c["date_lue"] and e["type"] in c["types"]


def phrase_retiree(qid, texte):
    """Vrai si une correction de la fiche `qid` retire la phrase `texte` (événements créés par l'entourage)."""
    return any(c.get("supprimer") and c.get("contient") and c["contient"] in texte for c in CORRECTIONS.get(qid, []))


def appliquer_corrections(evts, qid):
    """Redate ou retire les événements visés par une correction de la fiche `qid` (liste de dicts d'événements)."""
    garde = []
    for e in evts:
        regle = next((c for c in CORRECTIONS.get(qid, []) if _vise(c, e)), None)
        if regle and regle.get("supprimer"):
            continue
        if regle and regle.get("date"):
            e["date"] = regle["date"]
            e["precision"] = regle.get("precision", 11)
        if regle:
            for cle in ("titre", "texte"):
                if regle.get(cle):
                    e[cle] = regle[cle]
            if regle.get("grade"):
                e["_grade_fiche"] = regle["grade"]
        garde.append(e)
    return garde
