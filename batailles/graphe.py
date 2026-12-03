"""Graphe des liens entre personnes, stocké dans Kùzu.

La base SQLite reste la référence : le graphe en est une copie, reconstruite par `construire_graphe`.

Nœuds :
- Personne : chaque militaire, plus les membres de sa famille (table Relation, hors « citée »)
  et les conjoints cités dans les événements « Mariage avec … » de la chronologie.
- Bataille.

Liens :
- FAMILLE (parent → enfant, ou fratrie / autre parent) : Relation (Wikidata) et LienPersonne
  (Wikidata entre personnes de la base, section familiale des articles). `libelle` : « A est <libellé> de B »
  (« sœur cadette », « mère »). Les alliances (lien « alliance ») sont déduites : frères et sœurs du conjoint,
  conjoints des frères et sœurs (beau-frère, belle-sœur), parents du conjoint (beau-père, belle-mère).
- MARIAGE : Relation « conjoint », LienPersonne « conjoint » et événements « Mariage avec … » (date).
  `nature` : « mariage », ou « liaison » pour un compagnon / une compagne (Wikidata P451) : une liaison
  n'est pas un mariage, et ne sert pas à déduire les alliances.
- PRO (A est <libellé> de B : « dame de compagnie », « aide de camp ») : LienPersonne professionnels.
- PARTICIPE (personne → bataille, camp, rôle) : Participation.
- SOUS_ORDRES (subordonné → chef, bataille, date) : déduit de l'infobox. Dans chaque bataille,
  le premier commandant listé pour un camp est le chef. Les autres militaires de ce camp
  sont sous ses ordres à la date de la bataille.
"""

import difflib
import os
import re
import shutil
import unicodedata
from collections import defaultdict
from pathlib import Path

import kuzu
from django.conf import settings

from .models import Bataille, Evenement, LienPersonne, Militaire, Participation, Personne, Relation

CHEMIN_DEFAUT = Path(settings.BASE_DIR) / "graphe.kuzu"
TYPES = ("famille", "mariage", "professionnel", "bataille", "commandement")

SCHEMA = [
    "CREATE NODE TABLE Personne(id STRING, nom STRING, description STRING, naissance STRING, "
    "deces STRING, militaire INT64, categorie STRING, image STRING, sexe STRING, PRIMARY KEY(id))",
    "CREATE NODE TABLE Bataille(id STRING, nom STRING, date STRING, pk INT64, PRIMARY KEY(id))",
    "CREATE REL TABLE FAMILLE(FROM Personne TO Personne, lien STRING, libelle STRING, source STRING, extrait STRING)",
    "CREATE REL TABLE MARIAGE(FROM Personne TO Personne, date STRING, source STRING, nature STRING)",
    "CREATE REL TABLE PRO(FROM Personne TO Personne, libelle STRING, source STRING, extrait STRING)",
    "CREATE REL TABLE PARTICIPE(FROM Personne TO Bataille, camp INT64, role STRING)",
    "CREATE REL TABLE SOUS_ORDRES(FROM Personne TO Personne, bataille STRING, date STRING)",
]

RE_MARIAGE = re.compile(r"^Mariage avec (.+)$")
# Libellés d'un lien « conjoint » qui désignent une liaison (Wikidata P451), pas un mariage
LIBELLES_LIAISON = {"compagnon", "compagne", "compagnon / compagne"}


# --- Construction --------------------------------------------------------------------------

def _mots(texte):
    texte = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texte).split())


def _ressemblance(a, b):
    return difflib.SequenceMatcher(None, _mots(a), _mots(b)).ratio()


def _correspondance(ligne, m):
    """Score (inclusion des mots, similarité) entre une ligne de l'infobox et un militaire.

    « Karl Mack von Leiberich » / « Karl Mack » : tous les mots du plus court sont dans l'autre.
    """
    scores = []
    for nom in filter(None, (m.nom, m.wikipedia_titre)):
        x, y = set(_mots(ligne).split()), set(_mots(nom).split())
        inclusion = len(x & y) / min(len(x), len(y)) if x and y else 0
        scores.append((inclusion, _ressemblance(ligne, nom)))
    return max(scores, default=(0, 0))


def chef_du_camp(bataille, camp, commandants):
    """Chef d'un camp : le commandant qui correspond à la première ligne « Commandants » de l'infobox.

    À défaut, le seul souverain parmi les commandants du camp. Sinon None.
    """
    texte = bataille.camps[camp - 1].get("commandants", "") if 0 < camp <= len(bataille.camps) else ""
    lignes = [l.strip(" •†\t") for l in texte.split("\n") if l.strip(" •†\t")]
    if lignes and commandants:
        (inclusion, ratio), chef = max(((_correspondance(lignes[0], m), m) for m in commandants),
                                       key=lambda x: x[0])
        if inclusion == 1 or ratio >= 0.6:
            return chef
    souverains = [m for m in commandants if m.categorie == Militaire.Categorie.SOUVERAIN]
    return souverains[0] if len(souverains) == 1 else None


def _iso(d):
    return d.isoformat() if d else ""


def construire_graphe(chemin=CHEMIN_DEFAUT, journal=print):
    """(Re)crée la base Kùzu à partir de la base SQLite."""
    chemin = Path(chemin)
    # Construit à côté puis remplace : la page web ne voit jamais un graphe à moitié écrit
    provisoire = chemin.with_name(chemin.name + ".tmp")
    for p in chemin.parent.glob(provisoire.name + "*"):
        shutil.rmtree(p) if p.is_dir() else p.unlink()

    personnes = {}  # id -> propriétés
    for m in Militaire.objects.all():
        personnes[m.wikidata_id] = {
            "id": m.wikidata_id, "nom": m.nom, "description": m.description,
            "naissance": _iso(m.date_naissance), "deces": _iso(m.date_deces),
            "militaire": m.pk, "categorie": m.get_categorie_display(), "image": m.portrait_url, "sexe": m.sexe,
        }
    fiches = {p.wikidata_id: p for p in Personne.objects.all()}

    def noeud(id_, nom=""):
        if id_ in personnes:
            return
        p = fiches.get(id_)
        personnes[id_] = {
            "id": id_, "nom": p.nom if p else nom, "description": p.description if p else "",
            "naissance": _iso(p.date_naissance) if p else "", "deces": _iso(p.date_deces) if p else "",
            "militaire": None, "categorie": "", "image": p.image_url if p else "", "sexe": p.sexe if p else "",
        }

    famille = {}   # frozenset(a, b) -> (de, vers, lien, libelle, source, extrait) : un seul lien par paire
    mariages = {}  # (id1, id2) trié -> date
    sources_mariage = {}
    liaisons = {}  # (id1, id2) trié -> source : compagnon / compagne, sans mariage
    pros = {}      # (de, vers, libelle) -> (source, extrait)

    def ajouter_famille(de, vers, lien, libelle, source="wikidata", extrait=""):
        cle = frozenset((de, vers))
        if de != vers and cle not in famille:
            famille[cle] = (de, vers, lien, libelle, source, extrait)

    def genre(id_, m, f):
        sexe = personnes.get(id_, {}).get("sexe", "")
        return m if sexe == "M" else f if sexe == "F" else f"{m} / {f}"

    relations = Relation.objects.exclude(type=Relation.Type.CITEE).select_related("militaire", "personne")
    for r in relations:
        p, m = r.personne, r.militaire
        noeud(p.wikidata_id)
        a, b = m.wikidata_id, p.wikidata_id
        if r.type == Relation.Type.PARENT:
            ajouter_famille(b, a, "parent", r.lien)
        elif r.type == Relation.Type.ENFANT:
            ajouter_famille(a, b, "parent", genre(a, "père", "mère"))
        elif r.type == Relation.Type.CONJOINT:
            mariages.setdefault(tuple(sorted((a, b))), "")
        else:  # la personne est <lien> du militaire
            ajouter_famille(b, a, r.type, r.lien)

    # Liens entre personnes : Wikidata d'abord, puis articles
    from .fiche import ROLES_FEMININS, ROLES_MASCULINS
    liens_p = sorted(LienPersonne.objects.all(), key=lambda l: l.source != "wikidata")
    for l in liens_p:
        noeud(l.de_id, l.de_nom)
        noeud(l.vers_id, l.vers_nom)
        # Sexe d'une personne sans fiche, déduit de son rôle (« dame de compagnie », « épouse »)
        if not personnes[l.de_id]["sexe"]:
            personnes[l.de_id]["sexe"] = "F" if l.libelle in ROLES_FEMININS else "M" if l.libelle in ROLES_MASCULINS else ""
    for l in liens_p:
        if l.nature == LienPersonne.Nature.CONJOINT and l.libelle in LIBELLES_LIAISON:
            liaisons.setdefault(tuple(sorted((l.de_id, l.vers_id))), l.source)
        elif l.nature == LienPersonne.Nature.CONJOINT:
            cle = tuple(sorted((l.de_id, l.vers_id)))
            mariages.setdefault(cle, "")
            sources_mariage.setdefault(cle, l.source)
        elif l.nature == LienPersonne.Nature.PROFESSIONNEL:
            pros.setdefault((l.de_id, l.vers_id, l.libelle), (l.source, l.extrait))
        elif l.nature == LienPersonne.Nature.PARENT:
            ajouter_famille(l.de_id, l.vers_id, "parent", l.libelle or genre(l.de_id, "père", "mère"), l.source, l.extrait)
        else:
            ajouter_famille(l.de_id, l.vers_id, l.nature, l.libelle, l.source, l.extrait)

    # Dates de mariage (et conjoints absents de Relation) : événements « Mariage avec … »
    conjoints = defaultdict(list)  # militaire -> ids de ses conjoints connus
    for a, b in mariages:
        conjoints[a].append(b)
        conjoints[b].append(a)
    for e in Evenement.objects.filter(type=Evenement.Type.FAMILLE).select_related("militaire"):
        trouve = RE_MARIAGE.match(e.titre)
        if not trouve:
            continue
        nom, m = trouve.group(1).strip(), e.militaire.wikidata_id
        conjoint = next((c for c in conjoints[m] if _ressemblance(nom, personnes[c]["nom"]) >= 0.8), None)
        if conjoint is None:  # conjoint sans fiche : nœud identifié par son nom
            conjoint = "nom:" + nom
            noeud(conjoint, nom)
            conjoints[m].append(conjoint)
            conjoints[conjoint].append(m)
        mariages[tuple(sorted((m, conjoint)))] = _iso(e.date)

    # Alliances déduites : frères et sœurs (directs ou par un parent commun) et parents du conjoint
    parents, fratrie = defaultdict(set), defaultdict(set)
    for de, vers, lien, *_ in list(famille.values()):
        if lien == "parent":
            parents[vers].add(de)
        elif lien == "fratrie":
            fratrie[de].add(vers)
            fratrie[vers].add(de)
    enfants = defaultdict(set)
    for enfant, ps in parents.items():
        for p in ps:
            enfants[p].add(enfant)
    for enfant, ps in parents.items():
        for p in ps:
            fratrie[enfant] |= enfants[p] - {enfant}
    nb_alliances = 0
    for a, b in list(mariages):
        for x, y in ((a, b), (b, a)):  # x épouse y
            for s in fratrie[y] - {x}:
                if frozenset((s, x)) not in famille:
                    ajouter_famille(s, x, "alliance", genre(s, "beau-frère", "belle-sœur"), "déduit",
                                    f"{personnes[s]['nom']} est frère ou sœur de {personnes[y]['nom']}, conjoint(e) de {personnes[x]['nom']}")
                    nb_alliances += 1
            for p in parents[y] - {x}:
                if frozenset((p, x)) not in famille:
                    ajouter_famille(p, x, "alliance", genre(p, "beau-père", "belle-mère"), "déduit",
                                    f"{personnes[p]['nom']} est parent de {personnes[y]['nom']}, conjoint(e) de {personnes[x]['nom']}")
                    nb_alliances += 1

    batailles = {b.wikidata_id: b for b in Bataille.objects.all()}
    participations = list(Participation.objects.select_related("militaire", "bataille"))

    sous_ordres = []
    par_camp = defaultdict(list)
    for p in participations:
        if p.camp:
            par_camp[(p.bataille_id, p.camp)].append(p)
    for (_, camp), parts in par_camp.items():
        bataille = parts[0].bataille
        chef = chef_du_camp(bataille, camp, [p.militaire for p in parts if p.role == Participation.Role.COMMANDANT])
        if chef is None:
            journal(f"  {bataille.nom}, camp {camp} : chef non identifié")
            continue
        for p in parts:
            if p.militaire_id != chef.pk:
                sous_ordres.append((p.militaire.wikidata_id, chef.wikidata_id, bataille.nom, _iso(bataille.date_debut)))

    db = kuzu.Database(str(provisoire))
    conn = kuzu.Connection(db)
    for q in SCHEMA:
        conn.execute(q)
    for props in personnes.values():
        conn.execute("CREATE (:Personne {id:$id, nom:$nom, description:$description, naissance:$naissance, "
                     "deces:$deces, militaire:$militaire, categorie:$categorie, image:$image, sexe:$sexe})", props)
    for q, b in batailles.items():
        conn.execute("CREATE (:Bataille {id:$id, nom:$nom, date:$date, pk:$pk})",
                     {"id": q, "nom": b.nom, "date": _iso(b.date_debut), "pk": b.pk})
    personne = "MATCH (a:Personne {id:$a}), (b:Personne {id:$b}) "
    for a, b, lien, libelle, source, extrait in famille.values():
        conn.execute(personne + "CREATE (a)-[:FAMILLE {lien:$lien, libelle:$libelle, source:$source, extrait:$extrait}]->(b)",
                     {"a": a, "b": b, "lien": lien, "libelle": libelle, "source": source, "extrait": extrait})
    for (a, b), date in mariages.items():
        conn.execute(personne + "CREATE (a)-[:MARIAGE {date:$date, source:$source, nature:'mariage'}]->(b)",
                     {"a": a, "b": b, "date": date, "source": sources_mariage.get((a, b), "wikidata")})
    liaisons = {cle: src for cle, src in liaisons.items() if cle not in mariages}  # marié ensuite : un mariage
    for (a, b), source in liaisons.items():
        conn.execute(personne + "CREATE (a)-[:MARIAGE {date:'', source:$source, nature:'liaison'}]->(b)",
                     {"a": a, "b": b, "source": source})
    for (a, b, libelle), (source, extrait) in pros.items():
        conn.execute(personne + "CREATE (a)-[:PRO {libelle:$libelle, source:$source, extrait:$extrait}]->(b)",
                     {"a": a, "b": b, "libelle": libelle, "source": source, "extrait": extrait})
    for p in participations:
        conn.execute("MATCH (a:Personne {id:$a}), (b:Bataille {id:$b}) CREATE (a)-[:PARTICIPE {camp:$camp, role:$role}]->(b)",
                     {"a": p.militaire.wikidata_id, "b": p.bataille.wikidata_id, "camp": p.camp, "role": p.role})
    for a, b, nom, date in sous_ordres:
        conn.execute(personne + "CREATE (a)-[:SOUS_ORDRES {bataille:$bataille, date:$date}]->(b)",
                     {"a": a, "b": b, "bataille": nom, "date": date})
    conn.close()
    db.close()
    for p in chemin.parent.glob(chemin.name + ".wal"):
        p.unlink()
    shutil.rmtree(chemin) if chemin.is_dir() else None  # ancien format (dossier)
    os.replace(provisoire, chemin)
    stats = {"personnes": len(personnes), "batailles": len(batailles), "famille": len(famille),
             "dont alliances déduites": nb_alliances, "mariages": len(mariages), "liaisons": len(liaisons), "liens professionnels": len(pros), "participations": len(participations), "sous_ordres": len(sous_ordres)}
    journal("Graphe Kùzu construit : " + ", ".join(f"{v} {k}" for k, v in stats.items()))
    return stats


# --- Exploration ---------------------------------------------------------------------------

class Graphe:
    """Accès en lecture au graphe. S'utilise de préférence avec `with Graphe() as g:`."""

    def __init__(self, chemin=CHEMIN_DEFAUT):
        # Petit cache mémoire : la base ne fait que quelques Mo (défaut Kùzu : 80 % de la RAM)
        self.db = kuzu.Database(str(chemin), read_only=True, buffer_pool_size=128 * 1024 ** 2)
        self.conn = kuzu.Connection(self.db)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.fermer()

    def fermer(self):
        self.conn.close()
        self.db.close()

    def personnes(self):
        """Toutes les personnes, avec le nombre de liens de chaque type, triées par nom."""
        res = {}
        for id_, nom, desc, pk, cat, image in self.requete(
                "MATCH (p:Personne) RETURN p.id, p.nom, p.description, p.militaire, p.categorie, p.image"):
            res[id_] = {"id": id_, "nom": nom, "description": desc, "militaire": pk, "categorie": cat,
                        "image": image, **{t: 0 for t in TYPES}}
        for type_, table in (("famille", "FAMILLE"), ("mariage", "MARIAGE"), ("professionnel", "PRO"),
                             ("commandement", "SOUS_ORDRES"), ("bataille", "PARTICIPE")):
            # Colonne « Mariages » : les liaisons n'y sont pas comptées
            filtre = " WHERE r.nature = 'mariage'" if table == "MARIAGE" else ""
            for id_, nb in self.requete(f"MATCH (p:Personne)-[r:{table}]-(){filtre} RETURN p.id, count(r)"):
                res[id_][type_] = nb
        return sorted(res.values(), key=lambda p: _mots(p["nom"]))

    def requete(self, cypher, **params):
        return self.conn.execute(cypher, params).get_all()

    def trouver(self, terme):
        """Personne par QID, pk de militaire ou partie du nom. Renvoie la liste des correspondances."""
        if terme.isdigit():
            return self.requete("MATCH (p:Personne) WHERE p.militaire = $pk RETURN p.id, p.nom", pk=int(terme))
        if re.fullmatch(r"[Qq]\d+", terme):
            return self.requete("MATCH (p:Personne) WHERE p.id = $id RETURN p.id, p.nom", id=terme.upper())
        lignes = self.requete("MATCH (p:Personne) RETURN p.id, p.nom")
        exacts = [l for l in lignes if _mots(l[1]) == _mots(terme)]
        return exacts or [l for l in lignes if _mots(terme) in _mots(l[1])]

    def explorer(self, centre, profondeur=1, types=TYPES):
        """Parcours en largeur depuis `centre` (id de Personne), jusqu'à `profondeur` personnes de distance.

        Une bataille compte comme un seul pas : deux participants sont à distance 1.
        Renvoie {"centre", "noeuds": {id: {..., "profondeur"}}, "liens": [{de, vers, type, ...}]}.
        """
        niveau = {centre: 0}  # id -> profondeur (personnes et batailles)
        liens = {}
        frontiere = [centre]
        for d in range(1, profondeur + 1):
            trouves = []  # (id, est_personne)

            def ajouter(cle, lien, *ids):
                liens.setdefault(cle, lien)
                trouves.extend(ids)

            if "famille" in types:
                for a, b, lien, libelle, source, extrait in self.requete(
                        "MATCH (a:Personne)-[r:FAMILLE]->(b:Personne) WHERE a.id IN $ids OR b.id IN $ids "
                        "RETURN a.id, b.id, r.lien, r.libelle, r.source, r.extrait", ids=frontiere):
                    ajouter(("famille", a, b), {"de": a, "vers": b, "type": "famille", "lien": lien, "libelle": libelle,
                                                "source": source, "extrait": extrait}, a, b)
            if "professionnel" in types:
                for a, b, libelle, source, extrait in self.requete(
                        "MATCH (a:Personne)-[r:PRO]->(b:Personne) WHERE a.id IN $ids OR b.id IN $ids "
                        "RETURN a.id, b.id, r.libelle, r.source, r.extrait", ids=frontiere):
                    ajouter(("professionnel", a, b, libelle), {"de": a, "vers": b, "type": "professionnel", "libelle": libelle,
                                                               "source": source, "extrait": extrait}, a, b)
            if "mariage" in types:
                for a, b, date, nature in self.requete(
                        "MATCH (a:Personne)-[r:MARIAGE]->(b:Personne) WHERE a.id IN $ids OR b.id IN $ids "
                        "RETURN a.id, b.id, r.date, r.nature", ids=frontiere):
                    ajouter(("mariage", a, b), {"de": a, "vers": b, "type": "mariage", "date": date,
                                                "liaison": nature == "liaison"}, a, b)
            if "commandement" in types:
                for a, b, nom, date in self.requete(
                        "MATCH (a:Personne)-[r:SOUS_ORDRES]->(b:Personne) WHERE a.id IN $ids OR b.id IN $ids "
                        "RETURN a.id, b.id, r.bataille, r.date", ids=frontiere):
                    lien = liens.setdefault(("commandement", a, b),
                                            {"de": a, "vers": b, "type": "commandement", "batailles": []})
                    if (nom, date) not in lien["batailles"]:
                        lien["batailles"].append((nom, date))
                    trouves.extend((a, b))
            if "bataille" in types:
                ids_batailles = [r[0] for r in self.requete(
                    "MATCH (a:Personne)-[:PARTICIPE]->(b:Bataille) WHERE a.id IN $ids RETURN DISTINCT b.id",
                    ids=frontiere)]
                for a, b, camp, role in self.requete(
                        "MATCH (a:Personne)-[r:PARTICIPE]->(b:Bataille) WHERE b.id IN $ids "
                        "RETURN a.id, b.id, r.camp, r.role", ids=ids_batailles):
                    ajouter(("bataille", a, b), {"de": a, "vers": b, "type": "bataille", "camp": camp, "role": role}, a)
                for b in ids_batailles:
                    niveau.setdefault(b, d)
            frontiere = [i for i in dict.fromkeys(trouves) if i not in niveau]
            for i in frontiere:
                niveau[i] = d
            if not frontiere:
                break

        for lien in liens.values():
            if "batailles" in lien:
                lien["batailles"].sort(key=lambda x: x[1])
        noeuds = {}
        for id_, nom, desc, naiss, deces, pk, cat, image, sexe in self.requete(
                "MATCH (p:Personne) WHERE p.id IN $ids RETURN p.id, p.nom, p.description, p.naissance, "
                "p.deces, p.militaire, p.categorie, p.image, p.sexe", ids=list(niveau)):
            noeuds[id_] = {"id": id_, "genre": "personne", "nom": nom, "description": desc, "naissance": naiss,
                           "deces": deces, "militaire": pk, "categorie": cat, "image": image, "sexe": sexe,
                           "profondeur": niveau[id_]}
        for id_, nom, date, pk in self.requete(
                "MATCH (b:Bataille) WHERE b.id IN $ids RETURN b.id, b.nom, b.date, b.pk", ids=list(niveau)):
            noeuds[id_] = {"id": id_, "genre": "bataille", "nom": nom, "date": date, "pk": pk,
                           "profondeur": niveau[id_]}
        return {"centre": centre, "profondeur": profondeur, "types": list(types), "noeuds": noeuds,
                "liens": [l for l in liens.values() if l["de"] in noeuds and l["vers"] in noeuds]}


# --- Présentation --------------------------------------------------------------------------

LIBELLES_FAMILLE = {"parent": "parent", "fratrie": "frère ou sœur", "parente": "apparenté(e)", "alliance": "allié(e)"}


def phrase_lien(l, nom):
    """« Adèle Auguié est dame de compagnie de Hortense de Beauharnais »."""
    libelle = l.get("libelle") or LIBELLES_FAMILLE.get(l.get("lien"), l.get("lien") or "lié(e)")
    de = "d'" if re.match(r"[AEÉÈIOUYH]", nom(l["vers"])) else "de "
    return f"{nom(l['de'])} est {libelle} {de}{nom(l['vers'])}"


RE_PREFIXE_BATAILLE = re.compile(r"^Bataille (de la |de l'|des |du |de |d')")


def court(nom):
    """« Bataille d'Ulm » -> « Ulm »."""
    return RE_PREFIXE_BATAILLE.sub("", nom)


def _annee(date):
    return date[:4] if date else "?"


def _enumerer(noms, maxi=3):
    noms = sorted(noms)
    return ", ".join(noms[:maxi]) + (f"… (+{len(noms) - maxi})" if len(noms) > maxi else "")


def raisons(resultat, id_):
    """Phrases qui expliquent comment une personne est reliée aux personnes du niveau précédent."""
    noeuds, d = resultat["noeuds"], resultat["noeuds"][id_]["profondeur"]
    nom = lambda i: noeuds[i]["nom"]
    precedents = {i for i, n in noeuds.items() if n["genre"] == "personne" and n["profondeur"] == d - 1}
    phrases = []
    commandes = defaultdict(list)  # subordonné (du niveau précédent) -> batailles où id_ le commande
    chefs = defaultdict(list)      # chef (du niveau précédent) -> batailles où id_ est sous ses ordres
    for l in resultat["liens"]:
        a, b = l["de"], l["vers"]
        if l["type"] == "bataille" or id_ not in (a, b) or (b if a == id_ else a) not in precedents:
            continue
        if l["type"] in ("famille", "professionnel"):
            phrases.append(phrase_lien(l, nom) + (" (déduit)" if l.get("source") == "déduit" else ""))
        elif l["type"] == "mariage" and l.get("liaison"):
            phrases.append(f"{nom(a)} et {nom(b)} ont eu une liaison")
        elif l["type"] == "mariage":
            phrases.append(f"{nom(a)} a épousé {nom(b)}" + (f" ({_annee(l['date'])})" if l["date"] else ""))
        elif a == id_:
            chefs[b].extend(l["batailles"])
        else:
            commandes[a].extend(l["batailles"])
    lieux = lambda bs: ", ".join(f"{court(n)} {_annee(dt)}" for n, dt in sorted(bs, key=lambda x: x[1]))
    if len(chefs) == 1:
        (i, bs), = chefs.items()
        phrases.append(f"sous les ordres de {nom(i)} ({lieux(bs)})")
    elif chefs:
        phrases.append(f"sous les ordres de {_enumerer(nom(i) for i in chefs)}")
    if len(commandes) == 1:
        (i, bs), = commandes.items()
        phrases.append(f"commande {nom(i)} ({lieux(bs)})")
    elif commandes:
        phrases.append(f"commande {len(commandes)} personnes : {_enumerer(nom(i) for i in commandes)}")
    expliques = {n for bs in (*chefs.values(), *commandes.values()) for n, _ in bs}

    # Batailles partagées avec des personnes du niveau précédent (hors commandement déjà cité)
    parts = defaultdict(dict)  # bataille -> {personne: camp}
    for l in resultat["liens"]:
        if l["type"] == "bataille":
            parts[l["vers"]][l["de"]] = l["camp"]
    for b, camps in sorted(parts.items(), key=lambda x: noeuds[x[0]]["date"]):
        autres = precedents & camps.keys() - {id_}
        if id_ not in camps or not autres or noeuds[b]["nom"] in expliques:
            continue
        mon_camp = camps[id_]
        allies = [nom(i) for i in autres if mon_camp and camps[i] == mon_camp]
        adverses = [nom(i) for i in autres if mon_camp and camps[i] and camps[i] != mon_camp]
        inconnus = [nom(i) for i in autres if not (mon_camp and camps[i])]
        resume = lambda noms: _enumerer(noms) if len(noms) <= 3 else f"{len(noms)} personnes dont {', '.join(sorted(noms)[:2])}"
        details = [f"{titre} {resume(noms)}" for titre, noms in
                   (("avec", allies), ("contre", adverses), ("camp inconnu :", inconnus)) if noms]
        phrases.append(f"{court(noeuds[b]['nom'])} {_annee(noeuds[b]['date'])} : " + " ; ".join(details))
    return phrases


def ajouter_raisons(resultat):
    """Ajoute à chaque personne (hors centre) la liste `raisons` de ses liens avec le niveau précédent."""
    for id_, n in resultat["noeuds"].items():
        if n["genre"] == "personne" and id_ != resultat["centre"]:
            n["raisons"] = raisons(resultat, id_)
    return resultat


def texte(resultat, max_raisons=3):
    """Rapport texte, par niveau de profondeur."""
    noeuds = resultat["noeuds"]
    centre = noeuds[resultat["centre"]]
    lignes = [f"{centre['nom']} ({centre['id']}) — {centre['description'] or centre['categorie']}",
              f"Liens : {', '.join(resultat['types'])} — profondeur {resultat['profondeur']}", ""]
    for d in range(1, resultat["profondeur"] + 1):
        personnes = sorted((n for n in noeuds.values() if n["genre"] == "personne" and n["profondeur"] == d),
                           key=lambda n: n["nom"])
        batailles = sorted((n for n in noeuds.values() if n["genre"] == "bataille" and n["profondeur"] == d),
                           key=lambda n: n["date"])
        if not personnes and not batailles:
            break
        lignes.append(f"=== +{d} : {len(personnes)} personne(s)"
                      + (f", {len(batailles)} bataille(s)" if batailles else ""))
        if batailles:
            lignes.append("  Batailles : " + ", ".join(f"{court(b['nom'])} ({b['date']})" for b in batailles))
        for n in personnes:
            r = raisons(resultat, n["id"])
            suite = f" … (+{len(r) - max_raisons})" if len(r) > max_raisons else ""
            fiche = f" [/militaires/{n['militaire']}/]" if n["militaire"] else ""
            lignes.append(f"  • {n['nom']}{fiche}")
            lignes.extend(f"      {p}" for p in r[:max_raisons])
            if suite:
                lignes.append(f"     {suite}")
        lignes.append("")
    return "\n".join(lignes)
