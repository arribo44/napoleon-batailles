"""Distinctions, hommages et inscriptions de l'arc de triomphe de l'Étoile des militaires.

Sources (toutes lues à travers le cache Wikimedia permanent) :
- Wikidata : P166 (distinction reçue, date en qualificatif P585 / P580) et P97 (titre de noblesse) ;
- infobox de l'article du militaire : lignes « Distinctions » (ou « Titres ») et « Hommages » ;
- chronologie déjà construite (Evenement « distinction » et « titre » lus dans l'article) : dates ;
- article « Noms gravés sur l'arc de triomphe de l'Étoile » : pilier, colonne, ligne, nom gravé, souligné.

Le résultat est stocké en base (Distinction, Hommage, InscriptionArc) par la commande `distinctions`.
"""

import functools
import re
import unicodedata

from bs4 import BeautifulSoup

from . import wikimedia as w

# --------------------------------------------------------------------------- classement d'une distinction

# (motif, ordre, pays) : le premier qui correspond l'emporte
ORDRES = [
    (r"légion d.honneur|grand[- ]aigle|légionnaire|ordre (?:royal )?de la légion", "Légion d'honneur", "France"),
    (r"ordres du roi", "Ordre du Saint-Esprit", "France"),
    (r"mont[- ]carmel|saint[- ]lazare", "Ordre de Notre-Dame du Mont-Carmel et de Saint-Lazare", "France"),
    (r"saint[- ]jean de j[ée]rusalem|\bmalte\b", "Ordre de Saint-Jean de Jérusalem (Malte)", "Malte"),
    (r"cincinnat", "Société des Cincinnati", "États-Unis"),
    (r"m[ée]daille d.or du congr[èe]s", "Médaille d'or du Congrès", "États-Unis"),
    (r"saint[- ]stanislas", "Ordre de Saint-Stanislas", "Pologne / Russie"),
    (r"croix de kulm", "Croix de Kulm", "Prusse"),
    (r"prise de paris|guerre patriotique", "Médaille commémorative russe (1812-1814)", "Russie"),
    (r"fid[ée]lit[ée]", "Ordre de la Fidélité", "Bade"),
    (r"couronne de saxe|couronne de rue|rautenkrone", "Ordre de la Couronne de rue", "Saxe"),
    (r"maison ernestine", "Ordre de la Maison ernestine de Saxe", "Saxe"),
    (r"faucon blanc", "Ordre du Faucon blanc", "Saxe-Weimar"),
    (r"louis i(?:er)?\b", "Ordre de Louis", "Hesse"),
    (r"lion de bavi[èe]re|couronne de bavi[èe]re", "Ordre du Mérite de la Couronne de Bavière", "Bavière"),
    (r"sauveur", "Ordre du Sauveur", "Grèce"),
    (r"lion et (?:du )?soleil", "Ordre du Lion et du Soleil", "Perse"),
    (r"santiago|saint[- ]jacques de l.[ée]p[ée]e", "Ordre de Santiago", "Espagne"),
    (r"isabelle la catholique", "Ordre d'Isabelle la Catholique", "Espagne"),
    (r"ordre royal d.espagne", "Ordre royal d'Espagne", "Espagne"),
    (r"couronne de ch[êe]ne", "Ordre de la Couronne de chêne", "Pays-Bas"),
    (r"[ée]toile polaire", "Ordre de l'Étoile polaire", "Suède"),
    (r"trois ordres", "Ruban des Trois Ordres", "Portugal"),
    (r"saint[- ]louis", "Ordre de Saint-Louis", "France"),
    (r"saint[- ]esprit", "Ordre du Saint-Esprit", "France"),
    (r"saint[- ]michel", "Ordre de Saint-Michel", "France"),
    (r"r[ée]union", "Ordre de la Réunion", "France"),
    (r"\blys\b|\blis\b", "Décoration du Lys", "France"),
    (r"sainte[- ]h[ée]l[èe]ne", "Médaille de Sainte-Hélène", "France"),
    (r"m[ée]rite militaire.*(?:france|français)|institution du m[ée]rite militaire", "Ordre du Mérite militaire", "France"),
    (r"couronne de fer", "Ordre de la Couronne de fer", "Italie"),
    (r"deux[- ]siciles", "Ordre royal des Deux-Siciles", "Naples"),
    (r"saint[- ]janvier", "Ordre de Saint-Janvier", "Naples"),
    (r"saint[- ]ferdinand", "Ordre de Saint-Ferdinand", "Naples"),
    (r"couronne de westphalie", "Ordre de la Couronne de Westphalie", "Westphalie"),
    (r"\bunion\b", "Ordre de l'Union", "Hollande"),
    (r"toison d.or", "Ordre de la Toison d'or", "Espagne / Autriche"),
    (r"charles[- ]iii", "Ordre de Charles III", "Espagne"),
    (r"saint[- ]herm[ée]n[ée]gilde", "Ordre de Saint-Herménégilde", "Espagne"),
    (r"tour et (?:de )?l.[ée]p[ée]e", "Ordre de la Tour et de l'Épée", "Portugal"),
    (r"ordre du christ|\bdu christ\b", "Ordre du Christ", "Portugal"),
    (r"saint[- ]benoît d.aviz|aviz", "Ordre d'Aviz", "Portugal"),
    (r"bain\b", "Ordre du Bain", "Royaume-Uni"),
    (r"jarreti[èe]re", "Ordre de la Jarretière", "Royaume-Uni"),
    (r"guelfes|guelphe", "Ordre royal des Guelfes", "Hanovre"),
    (r"marie[- ]th[ée]r[èe]se", "Ordre militaire de Marie-Thérèse", "Autriche"),
    (r"l[ée]opold", "Ordre de Léopold", "Autriche"),
    (r"saint[- ][ée]tienne", "Ordre de Saint-Étienne", "Autriche / Hongrie"),
    (r"aigle noir", "Ordre de l'Aigle noir", "Prusse"),
    (r"aigle rouge", "Ordre de l'Aigle rouge", "Prusse"),
    (r"pour le m[ée]rite", "Pour le Mérite", "Prusse"),
    (r"croix de fer", "Croix de fer", "Prusse"),
    (r"max(?:imilien)?[- ]joseph", "Ordre militaire de Max-Joseph", "Bavière"),
    (r"saint[- ]henri", "Ordre militaire de Saint-Henri", "Saxe"),
    (r"z[äa]e?h?ringen", "Ordre du Lion de Zähringen", "Bade"),
    (r"charles[- ]fr[ée]d[ée]ric", "Ordre militaire de Charles-Frédéric", "Bade"),
    (r"wurtemberg|w[üu]rttemberg", "Ordre du Mérite militaire de Wurtemberg", "Wurtemberg"),
    (r"saint[- ]georges", "Ordre de Saint-Georges", "Russie"),
    (r"saint[- ]vladimir", "Ordre de Saint-Vladimir", "Russie"),
    (r"sainte[- ]anne", "Ordre de Sainte-Anne", "Russie"),
    (r"alexandre[- ]nevski", "Ordre de Saint-Alexandre Nevski", "Russie"),
    (r"saint[- ]andr[ée]", "Ordre de Saint-André", "Russie"),
    (r"aigle blanc", "Ordre de l'Aigle blanc", "Pologne"),
    (r"virtuti militari", "Virtuti Militari", "Pologne"),
    (r"[ée]p[ée]e\b", "Ordre de l'Épée", "Suède"),
    (r"s[ée]raphins?", "Ordre des Séraphins", "Suède"),
    (r"[ée]l[ée]phant", "Ordre de l'Éléphant", "Danemark"),
    (r"dannebrog", "Ordre du Dannebrog", "Danemark"),
    (r"croissant", "Ordre du Croissant", "Empire ottoman"),
    (r"saint[- ]maurice|saints[- ]maurice", "Ordre des Saints-Maurice-et-Lazare", "Sardaigne"),
    (r"annonciade", "Ordre suprême de la Très Sainte Annonciade", "Sardaigne"),
    (r"saint[- ]joseph", "Ordre de Saint-Joseph", "Toscane / Wurtzbourg"),
    (r"saint[- ]hubert", "Ordre de Saint-Hubert", "Bavière"),
    (r"lion d.or", "Ordre du Lion d'or", "Hesse"),
    (r"lion belgique|lion n[ée]erlandais", "Ordre du Lion néerlandais", "Pays-Bas"),
    (r"guillaume", "Ordre militaire de Guillaume", "Pays-Bas"),
]
RE_ORDRES = [(re.compile(m, re.I), o, p) for m, o, p in ORDRES]
# Ce qui fait d'un libellé une décoration (et non un titre : « chevalier de Saint-Louis » ≠ « chevalier de l'Empire »)
RE_DECORATION = re.compile(r"\bordres?\b|légion|médaille|croix|décoration|toison|grand[- ]aigle|légionnaire|"
                           r"\baigle (?:noir|rouge|blanc)|pour le mérite|virtuti|" +
                           "|".join(m for m, _, _ in ORDRES[1:]), re.I)
RANGS = [
    (re.compile(r"grand[- ](?:aigle|croix|cordon)|grand-cordon|chevalier grand-croix|1re classe|première classe", re.I), "grand-croix"),
    (re.compile(r"grand[- ]officier", re.I), "grand officier"),
    (re.compile(r"commandeur", re.I), "commandeur"),
    (re.compile(r"\bofficier", re.I), "officier"),
    (re.compile(r"chevalier|légionnaire|membre|\bdécoré", re.I), "chevalier"),
]
ORDRE_RANGS = ["chevalier", "officier", "commandeur", "grand officier", "grand-croix"]
# « Baron de l'Empire le 15 août 1809 », « comte en 1810 », « duc (1808) » : ce qui suit le titre
RE_SUITE_TITRE = re.compile(r"\s+(?:le|en|par|lors|après|avant|depuis|sur|pour|dès|au|à la|dans)\s|\s*[(,;]|\s+\d")
RE_TITRE = re.compile(r"^(?:titre de )?(prince|duc|marquis|comte|vicomte|baron|chevalier)\b", re.I)
RE_DIGNITE = re.compile(r"pair de france|chambre des pairs|maréchal|sénateur|grand (?:officier|dignitaire) de l.empire|"
                        r"connétable|grand écuyer|grand veneur|colonel général|gouverneur|ministre", re.I)
# Lignes de l'infobox à ignorer (renvois, notes)
RE_IGNORER = re.compile(r"^\(?\s*voir (?:la )?section|^\(?\s*voir aussi|^\(?\s*\d+\s*\)?$|^[(),.;:\s-]*$", re.I)


def _propre(t):
    t = unicodedata.normalize("NFC", (t or "").replace("‎", "").replace("\xa0", " ").replace("’", "'"))
    return re.sub(r"\s+", " ", t).strip(" ,;.")


def classer(libelle):
    """Libellé -> (nature, ordre, pays, rang, cle) ; None si ce n'est pas une distinction (« voir section… »)."""
    lib = _propre(libelle)
    if not lib or RE_IGNORER.search(lib):
        return None
    bas = lib.lower()
    if RE_DECORATION.search(bas):
        ordre, pays = next(((o, p) for r, o, p in RE_ORDRES if r.search(bas)), (None, ""))
        if ordre is None:  # ordre inconnu : « Ordre de X », sinon le libellé
            m = re.search(r"((?:ordre|médaille|croix)\b[^,(]*)", lib, re.I)
            ordre = (m.group(1) if m else lib).strip()
            ordre = ordre[:1].upper() + ordre[1:]
            if re.fullmatch(r"(?:ordre|médaille|croix)(?: (?:de l'|de la|du|des|de))?(?: ?(?:l'ordre|ordre))?\)?", ordre, re.I):
                return None  # « Chevalier de l'ordre » : phrase tronquée
        rang = next((r for motif, r in RANGS if motif.search(bas)), "")
        return "decoration", ordre, pays, rang, f"{ordre}|{rang}"
    if len(lib) > 120 or re.search(r"chevali[eè]re? ou chevali", bas):
        return None  # une phrase de l'article, ou un libellé Wikidata générique
    if m := RE_TITRE.match(bas):
        titre = _graphie(RE_SUITE_TITRE.split(lib[m.start(1):])[0])
        return "titre", "", "", "", "titre|" + _sans_accents(titre)
    if RE_DIGNITE.match(bas):
        dignite = _graphie(re.split(r"\s*:", RE_SUITE_TITRE.split(lib)[0])[0])
        return "dignite", "", "", "", "dignite|" + _sans_accents(dignite)
    return None


def _graphie(t):
    """« baron d'Empire » -> « Baron de l'Empire » ; « maréchal d'Empire » reste tel quel (nom officiel)."""
    t = t.strip(" ,;:")
    if RE_TITRE.match(t.lower()):
        t = re.sub(r"\bd'Empire\b", "de l'Empire", t, flags=re.I)
        t = re.sub(r"\bde l'empire\b", "de l'Empire", t)
    else:
        t = re.sub(r"\bd'empire\b", "d'Empire", t)
    return t[:1].upper() + t[1:]


def libelle_court(libelle):
    """Titre ou dignité sans ce qui suit (« Baron d'Empire le 15 août 1809 » -> « Baron de l'Empire »)."""
    lib = _propre(libelle)
    m = RE_TITRE.match(lib.lower())
    debut = lib[m.start(1):] if m else lib
    return _graphie(re.split(r"\s*:", RE_SUITE_TITRE.split(debut)[0])[0])


def _sans_accents(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))


# --------------------------------------------------------------------------- infobox de l'article

@functools.lru_cache(maxsize=4)
def _rangees(html):
    """[(en-tête, HTML de la cellule)] des rangées de l'infobox (un article n'est analysé qu'une fois)."""
    i = html.find('class="infobox')
    if i < 0:
        return []
    debut = html.rfind("<table", 0, i)
    # L'infobox seule (bien plus rapide que l'article entier), tableaux imbriqués compris
    profondeur, fin = 0, len(html)
    for m in re.finditer(r"<table\b|</table>", html[debut:]):
        profondeur += 1 if m.group() != "</table>" else -1
        if profondeur == 0:
            fin = debut + m.end()
            break
    ib = BeautifulSoup(html[debut:fin], "html.parser")
    out = []
    for tr in ib.select("tr"):
        th, td = tr.find("th"), tr.find("td")
        if th and td:
            for x in td.select("sup.reference, .reference, style, img"):
                x.decompose()
            out.append((th.get_text(" ", strip=True), str(td)))
    return out


def lignes_infobox(html, motif):
    """[(texte, [titres liés], texte en italique)] des lignes (séparées par <br> ou <li>) des rangées de
    l'infobox dont l'en-tête correspond à `motif` (« Distinctions », « Hommages »)."""
    out = []
    for entete, td in _rangees(html or ""):
        if not re.search(motif, entete, re.I):
            continue
        # Une ligne par <br> ou <li>, avec ses liens et son texte en italique (nom gravé sur l'arc)
        for seg in re.split(r"<br\s*/?>|</li>", td):
            s = BeautifulSoup(seg, "html.parser")
            texte = _propre(s.get_text(" ", strip=True)).replace(" ,", ",").replace("( ", "(").replace(" )", ")")
            texte = re.sub(r"(\d+)\s+e\b", r"\1e", texte)
            if not texte or RE_IGNORER.search(texte):
                continue
            liens = [w.unquote(a["href"][6:].split("#")[0]).replace("_", " ") for a in s.select("a[href^='/wiki/']")]
            italique = " ".join(i.get_text(" ", strip=True) for i in s.select("i"))
            out.append((texte, liens, italique))
    return out


TYPES_HOMMAGE = [
    ("arc", re.compile(r"arc de triomphe", re.I)),
    ("voie", re.compile(r"\b(?:rue|boulevard|avenue|place|quai|cours|allée|impasse|square|pont|chemin|esplanade)s?\b", re.I)),
    ("navire", re.compile(r"\b(?:navire|vaisseau|frégate|croiseur|aviso|sous-marin|corvette|porte-avions)s?\b|"
                          r"bâtiments? (?:de guerre|de la marine)|\bU\.?S\.?S\b", re.I)),
    ("monument", re.compile(r"\b(?:statue|buste|monument|stèle|plaque|médaillon|tombeau|mausolée|colonne|obélisque|"
                            r"cénotaphe)s?\b|hommes illustres|panthéon|invalides|befreiungshalle|feldherrnhalle|walhalla", re.I)),
    ("lieu", re.compile(r"\b(?:caserne|quartier|lycée|collège|école|promotion|fort|hôpital|commune|ville|camp|salle|"
                        r"musée|université|parc|cap|mont|île|baie|comté|lac|glacier)s?\b", re.I)),
]
RE_COLONNE = re.compile(r"(\d+)\s*(?:e|è|ème|re)?\s*colonne", re.I)
RE_PILIER = re.compile(r"pilier\s+(nord|sud|est|ouest)", re.I)


def classer_hommage(texte, italique=""):
    """-> dict(type, colonne, pilier, nom_grave)."""
    type_ = next((t for t, r in TYPES_HOMMAGE if r.search(texte)), "autre")
    res = {"type": type_, "colonne": None, "pilier": "", "nom_grave": ""}
    if type_ == "arc":
        if m := RE_COLONNE.search(texte):
            res["colonne"] = int(m.group(1))
        if m := RE_PILIER.search(texte):
            res["pilier"] = m.group(1).lower()
        grave = italique or next(iter(re.findall(r"[«\"]\s*([^»\"]+?)\s*[»\"]", texte)), "")
        if not grave:  # nom en capitales : « DAVOUST »
            grave = " ".join(re.findall(r"\b[A-ZÉÈÀÂÎÔÛÇ][A-ZÉÈÀÂÎÔÛÇ' -]{2,}\b", texte)).strip()
        res["nom_grave"] = grave[:100]
    return res


# --------------------------------------------------------------------------- distinctions d'un militaire

def distinctions_militaire(ent, html, evenements, libelles):
    """Distinctions fusionnées d'un militaire : {cle: dict(nature, ordre, pays, rang, libelle, date, precision,
    wikidata_id, sources)}.

    ent : entité Wikidata ; html : article (None si absent) ; evenements : [(type, titre, date, precision)]
    de sa chronologie (distinctions et titres) ; libelles : {QID: libellé français} des distinctions Wikidata.
    """
    res = {}

    def ajouter(libelle, source, date=None, precision=11, qid=""):
        c = classer(libelle)
        if c is None:
            return
        nature, ordre, pays, rang, cle = c
        if nature != "decoration":
            libelle = libelle_court(libelle) or libelle
        d = res.get(cle)
        if d is None:
            d = res[cle] = {"nature": nature, "ordre": ordre, "pays": pays, "rang": rang, "libelle": _propre(libelle)[:300],
                            "date": None, "precision": 11, "wikidata_id": "", "sources": []}
        if source not in d["sources"]:
            d["sources"].append(source)
        if qid and not d["wikidata_id"]:
            d["wikidata_id"] = qid
        if date and (d["date"] is None or date < d["date"]):
            d["date"], d["precision"] = date, precision or 11
        if source == "infobox" and "wikidata" not in d["sources"] and nature == "decoration":
            d["libelle"] = _propre(libelle)[:300]  # le libellé de l'infobox est en général le plus lisible

    for prop in ("P166", "P97"):
        for v, quals in w.declarations(ent or {}, prop):
            q = v.get("id") if isinstance(v, dict) else None
            if not q or q not in libelles:
                continue
            date, prec = None, 11
            for p in ("P585", "P580"):
                for t in quals.get(p, []):
                    date, prec = w.parse_temps(t)
                    if date:
                        break
                if date:
                    break
            ajouter(libelles[q], "wikidata", date, prec, q)
    if html:
        for texte, _, _ in lignes_infobox(html, r"^distinctions?|^d[ée]corations?|^titres?\b"):
            ajouter(texte, "infobox")
        for texte, _, _ in lignes_infobox(html, r"^hommages?"):  # ordres parfois rangés dans « Hommages »
            if (c := classer(texte)) and c[0] == "decoration":
                ajouter(texte, "infobox")
    for type_, titre, date, prec in evenements:
        ajouter(titre, "article", date, prec)

    def fusionner(d, cible):
        for s_ in d["sources"]:
            if s_ not in cible["sources"]:
                cible["sources"].append(s_)
        if d["date"] and (cible["date"] is None or d["date"] < cible["date"]):
            cible["date"], cible["precision"] = d["date"], d["precision"]
        if d["wikidata_id"] and not cible["wikidata_id"]:
            cible["wikidata_id"] = d["wikidata_id"]

    for cle, d in list(res.items()):
        autres = [x for x in res.values() if x is not d and x["nature"] == d["nature"]]
        # Titre nu (« duc », Wikidata P97) alors que le titre complet est connu (« duc d'Elchingen »)
        if d["nature"] == "titre" and " " not in d["libelle"].strip():
            cible = next((x for x in autres if _sans_accents(x["libelle"]).startswith(_sans_accents(d["libelle"]) + " ")), None)
        # Ordre inconnu tronqué (« Ordre de la Couronne ») d'un ordre connu (« Ordre de la Couronne de fer »)
        elif d["nature"] == "decoration" and not d["pays"]:
            cible = next((x for x in autres if x["pays"] and x["rang"] == d["rang"]
                          and _sans_accents(x["ordre"]).startswith(_sans_accents(d["ordre"]))), None)
        else:
            cible = None
        if cible:
            fusionner(d, cible)
            del res[cle]

    # Un ordre cité sans rang (« Légion d'honneur ») alors qu'un rang est connu : fusionné dans ce rang
    for cle, d in list(res.items()):
        if d["nature"] == "decoration" and not d["rang"]:
            avec_rang = [x for x in res.values() if x is not d and x["nature"] == "decoration"
                         and x["ordre"] == d["ordre"] and x["rang"]]
            if avec_rang:
                fusionner(d, min(avec_rang, key=lambda x: ORDRE_RANGS.index(x["rang"]) if x["rang"] in ORDRE_RANGS else 9))
                del res[cle]
    return res


def hommages_militaire(html):
    """[dict(type, texte, liens, colonne, pilier, nom_grave)] de la ligne « Hommages » de l'infobox."""
    out = []
    for texte, liens, italique in lignes_infobox(html or "", r"^hommages?"):
        if (c := classer(texte)) and c[0] in ("decoration", "titre"):
            continue  # une distinction rangée dans « Hommages » (voir distinctions_militaire)
        out.append({"texte": texte[:500], "liens": liens, **classer_hommage(texte, italique)})
    return out


# --------------------------------------------------------------------------- arc de triomphe de l'Étoile

ARTICLE_ARC = "Noms gravés sur l'arc de triomphe de l'Étoile"


def inscriptions_arc(html):
    """[dict(pilier, colonne, ligne, nom_grave, souligne, armees, wikipedia_titre)] des tableaux des quatre piliers."""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for h2 in soup.find_all("h2"):
        m = re.match(r"pilier (nord|est|sud|ouest)", h2.get_text(" ", strip=True), re.I)
        if not m:
            continue
        pilier = m.group(1).lower()
        tables = []
        for el in h2.find_all_next(["h2", "table"]):
            if el.name == "h2":
                break
            if el.find_parent("table") is None:
                tables.append(el)
        grilles = [t for t in tables if re.search(r"Colonne\s+\d+", t.get_text(" ", strip=True))]
        armees = " ".join(_propre(t.get_text(" ", strip=True)) for t in tables if t not in grilles)[:500]
        for t in grilles:
            colonnes, ligne = [], 0
            for tr in t.select("tr"):
                cellules = tr.find_all(["td", "th"])
                textes = [_propre(c.get_text(" ", strip=True)) for c in cellules]
                if any(re.match(r"Colonne\s+\d+", x) for x in textes):
                    colonnes = [int(re.search(r"\d+", x).group()) if re.match(r"Colonne\s+\d+", x) else None for x in textes]
                    ligne = 0
                    continue
                if not colonnes:
                    continue
                ligne += 1
                for c, x, num in zip(cellules, textes, colonnes):
                    if num is None or not x or x in ("•", "·"):
                        continue
                    for s in c.select("sup"):
                        s.decompose()
                    nom = re.sub(r"\s+", " ", c.get_text(" ", strip=True).replace("\u2060", "")).strip()
                    a = c.select_one("a[href^='/wiki/']")
                    out.append({
                        "pilier": pilier, "colonne": num, "ligne": ligne, "nom_grave": nom[:100],
                        "souligne": bool(c.select("[style*=underline], u")),
                        "armees": armees,
                        "wikipedia_titre": w.unquote(a["href"][6:].split("#")[0]).replace("_", " ") if a else "",
                    })
    return out
