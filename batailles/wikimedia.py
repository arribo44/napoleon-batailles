"""Accès aux API Wikipédia (fr) et Wikidata.

- L'infobox est lue depuis le HTML rendu (action=parse) plutôt que le wikitexte :
  les modèles ({{Napoléon Ier}}, {{souverain2|…}}, {{date|…}}) y sont déjà résolus.
- Les liens de l'infobox sont convertis en identifiants Wikidata (pageprops).
- Les fiches des personnes (dates, grades, image Commons…) viennent de Wikidata.
- Toute réponse est gardée dans le cache permanent (cache_wikimedia.py) : elle n'est plus redemandée.
"""

import datetime
import re
import time
from urllib.parse import quote, unquote

import requests
from bs4 import BeautifulSoup
from django.conf import settings

from . import cache_wikimedia as cache

WIKIPEDIA_API = "https://fr.wikipedia.org/w/api.php"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
COMMONS_FILEPATH = "https://commons.wikimedia.org/wiki/Special:FilePath/"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
# Largeurs de vignettes standard de Wikimedia (servies depuis le cache, sans calcul à la demande)
LARGEURS_STANDARD = (120, 250, 330, 500, 960, 1280)

Q_HUMAIN = "Q5"
# Nature Wikidata (P31) d'une bataille, d'un siège, d'une bataille navale
Q_BATAILLES = {"Q178561", "Q188055", "Q1261499", "Q645883", "Q831663"}
# Entités considérées comme « la France » pour rattacher un militaire à son camp
Q_FRANCE = {"Q142", "Q71084", "Q58296", "Q70802", "Q7128", "Q70972", "Q113072"}

_session = None


def session():
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers["User-Agent"] = settings.WIKIMEDIA_USER_AGENT
    return _session


PAUSE = 0.5  # secondes entre deux appels, pour respecter les API Wikimedia


def _get(url, params=None, retries=6, **kwargs):
    for tentative in range(retries):
        time.sleep(PAUSE)
        r = session().get(url, params=params, timeout=120, **kwargs)
        if r.status_code == 429 or r.status_code >= 500:
            attente = r.headers.get("Retry-After", "")
            time.sleep(int(attente) if attente.isdigit() else 5 * (tentative + 1))
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()


def chunks(seq, n):
    seq = list(seq)
    for i in range(0, len(seq), n):
        yield seq[i : i + n]


# --------------------------------------------------------------------------- Wikipédia


def page_rendue(titre, avec_proprietes=False):
    """Retourne (titre canonique, QID, HTML) d'une page de fr.wikipedia.

    avec_proprietes : ajoute les propriétés de la page (dont « disambiguation » pour une page d'homonymie).
    """
    p = cache.lire_un("pages", titre)
    if p is None:
        p = _page_rendue_api(titre)
        cache.ecrire("pages", {titre: p, p["titre"]: p})
    if avec_proprietes:
        return p["titre"], p["qid"], p["html"], p["props"]
    return p["titre"], p["qid"], p["html"]


def _page_rendue_api(titre):
    data = _get(
        WIKIPEDIA_API,
        {
            "action": "parse",
            "page": titre,
            "prop": "text|properties",
            "redirects": 1,
            "format": "json",
            "formatversion": 2,
        },
    )
    if "error" in data:
        raise ValueError(f"{titre} : {data['error'].get('info')}")
    p = data["parse"]
    props = p.get("properties", {})
    return {"titre": p["title"], "qid": props.get("wikibase_item"), "html": p["text"], "props": props}


RESUME_MAX = 600  # caractères ; au-delà, coupé à la dernière fin de phrase


def _premier_paragraphe(texte):
    """Premier paragraphe non vide d'une introduction, coupé à une fin de phrase s'il est trop long."""
    para = next((p.strip() for p in (texte or "").split("\n") if p.strip()), "")
    para = re.sub(r"\s*\(\s*[,;]?\s*\)", "", para)  # parenthèses vidées par la suppression des modèles
    para = re.sub(r"\s{2,}", " ", para)
    if len(para) > RESUME_MAX:
        coupe = para[:RESUME_MAX].rfind(". ")
        para = para[: coupe + 1] if coupe > 0 else para[:RESUME_MAX].rstrip() + "…"
    return para


def resumes(titres):
    """{titre: premier paragraphe de l'introduction} via l'API TextExtracts (20 articles par requête).

    Les clés sont les titres demandés (redirections suivies). Un article sans introduction n'a pas de clé.
    """
    titres = list(dict.fromkeys(titres))
    connus = cache.lire("resumes", titres)          # "" : article sans introduction
    nouveaux = {}
    for lot in chunks([t for t in titres if t not in connus], 20):
        data = _get(WIKIPEDIA_API, {
            "action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1, "redirects": 1,
            "exlimit": 20, "titles": "|".join(lot), "format": "json", "formatversion": 2,
        })
        q = data.get("query", {})
        vers = {x["from"]: x["to"] for x in q.get("normalized", []) + q.get("redirects", [])}
        textes = {p["title"]: _premier_paragraphe(p.get("extract")) for p in q.get("pages", [])}
        for t in lot:
            cible = vers.get(vers.get(t, t), vers.get(t, t))
            nouveaux[t] = textes.get(cible) or ""
    cache.ecrire("resumes", nouveaux)
    return {t: r for t, r in {**connus, **nouveaux}.items() if r}


def est_homonymie(html, proprietes=None):
    """Page d'homonymie (« Bataille de Castiglione » : 1702, 1706, 1796) ?

    Critère sûr : la propriété « disambiguation » de l'API. À défaut, le bandeau d'homonymie (id="homonymie") ;
    une simple mention « Pour les articles homonymes… » en tête d'un article ne compte pas.
    """
    if proprietes is not None:
        return "disambiguation" in proprietes
    return BeautifulSoup(html, "html.parser").select_one("#homonymie") is not None


def liens_homonymie(html):
    """Articles proposés par une page d'homonymie (liens rouges exclus)."""
    soup = BeautifulSoup(html, "html.parser")
    titres = []
    for a in soup.select("li a[href]"):
        if "new" in (a.get("class") or []):
            continue
        t = titre_depuis_href(a["href"])
        if t and t not in titres:
            titres.append(t)
    return titres


def choisir_homonyme(html, debut=1792, fin=1815):
    """Le seul article proposé dont le titre porte une année de la période (« … (1796) »), sinon None."""
    retenus = [t for t in liens_homonymie(html)
               if any(debut <= int(a) <= fin for a in re.findall(r"\b(1[78]\d\d)\b", t))]
    return retenus[0] if len(retenus) == 1 else None


def titres_vers_qids(titres):
    """{titre wikipédia (tel que lié) -> QID}, en suivant les redirections."""
    titres = set(titres)
    connus = cache.lire("titres", titres)           # None : page sans élément Wikidata (ou absente)
    resultat = {t: q for t, q in connus.items() if q}
    for lot in chunks(titres - set(connus), 50):
        data = _get(
            WIKIPEDIA_API,
            {
                "action": "query",
                "titles": "|".join(lot),
                "prop": "pageprops",
                "ppprop": "wikibase_item",
                "redirects": 1,
                "format": "json",
                "formatversion": 2,
            },
        )
        q = data.get("query", {})
        alias = {}
        for cle in ("normalized", "redirects"):
            for x in q.get(cle, []):
                alias[x["from"]] = x["to"]
        par_titre = {
            p["title"]: p.get("pageprops", {}).get("wikibase_item") for p in q.get("pages", [])
        }
        nouveaux = {}
        for t in lot:
            cible, vus = t, set()
            while cible in alias and cible not in vus:
                vus.add(cible)
                cible = alias[cible]
            nouveaux[t] = par_titre.get(cible)
        cache.ecrire("titres", nouveaux)
        resultat.update({t: q for t, q in nouveaux.items() if q})
    return resultat


def _texte(el):
    for sup in el.select("sup.reference"):
        sup.decompose()
    for br in el.find_all("br"):
        br.replace_with("\n")
    lignes = [re.sub(r"\s+", " ", l).strip() for l in el.get_text().split("\n")]
    return "\n".join(l for l in lignes if l)


def titre_depuis_href(href):
    """'/wiki/Jean_Lannes#Bio' -> 'Jean Lannes' ; None pour les fichiers, catégories, liens externes…"""
    if not href.startswith("/wiki/"):
        return None
    titre = unquote(href[len("/wiki/"):].split("#")[0]).replace("_", " ")
    if not titre or ":" in titre.split(" ")[0]:
        return None
    return titre


def _liens(el):
    """Titres des articles liés dans un élément (hors fichiers, catégories, ancres)."""
    titres = []
    for a in el.find_all("a", href=True):
        href = a["href"]
        if not href.startswith("/wiki/"):
            continue
        titre = unquote(href[len("/wiki/") :].split("#")[0]).replace("_", " ")
        if ":" in titre.split(" ")[0] or not titre:
            continue  # Fichier:, Catégorie:, Aide:…
        if titre not in titres:
            titres.append(titre)
    return titres


def _date_iso(el):
    times = [t.get("datetime") for t in el.find_all("time") if t.get("datetime")]
    return times


def parser_infobox(html):
    """Extrait l'infobox « Conflit militaire » du HTML rendu.

    Retourne un dict :
      general : {libellé: {"texte", "liens", "dates"}}
      camps   : [{section: {"texte", "liens"}}, …]   (un élément par camp)
      image, legende, guerre_liens
      coordonnees : [lat, lon] de la carte de l'infobox, s'il y en a une
    """
    soup = BeautifulSoup(html, "html.parser")
    box = soup.select_one("div.infobox_v3") or soup.select_one("div.infobox_v2, table.infobox_v2")
    if box is None:
        raise ValueError("Infobox introuvable")

    res = {"general": {}, "camps": [], "image": "", "legende": "", "guerre_liens": []}

    img = box.select_one("div.images img")
    if img is not None:
        lien = img.find_parent("a", href=True)
        if lien and lien["href"].startswith("/wiki/Fichier:"):
            fichier = unquote(lien["href"].split(":", 1)[1])
            res["image"] = COMMONS_FILEPATH + quote(fichier) + "?width=800"
    leg = box.select_one("div.legend")
    if leg is not None:
        res["legende"] = _texte(leg)

    for table in box.find_all("table"):
        caption = table.find("caption")
        section = _texte(caption) if caption else ""
        if section == "Informations générales":
            for tr in table.find_all("tr"):
                th, td = tr.find("th"), tr.find("td")
                if th and td:
                    res["general"][_texte(th)] = {
                        "liens": _liens(td),
                        "dates": _date_iso(td),
                        "texte": _texte(td),
                    }
        else:
            cle = section.lower()
            for tr in table.find_all("tr"):
                for i, td in enumerate(tr.find_all("td", class_="data")):
                    while len(res["camps"]) <= i:
                        res["camps"].append({})
                    camp = res["camps"][i].setdefault(cle, {"texte": "", "liens": []})
                    camp["texte"] = "\n".join(filter(None, [camp["texte"], _texte(td)]))
                    camp["liens"] += [l for l in _liens(td) if l not in camp["liens"]]

    # Coordonnées de la carte de l'infobox (ligne « Coordonnées ») : utiles quand Wikidata n'en a pas
    carte = box.select_one("a.mw-kartographer-maplink[data-lat][data-lon]")
    if carte is not None:
        try:
            res["coordonnees"] = [float(carte["data-lat"]), float(carte["data-lon"])]
        except ValueError:
            pass

    # La guerre est soit une ligne « Guerre », soit le bandeau de navigation sous l'infobox
    if "Guerre" in res["general"]:
        res["guerre_liens"] = res["general"]["Guerre"]["liens"]
    else:
        bloc = box.select_one("p.bloc")
        if bloc is not None:
            res["guerre_liens"] = _liens(bloc)
    return res


# --------------------------------------------------------------------------- Wikidata


PROPS_ENTITE = "claims|labels|descriptions|sitelinks"


def entites(qids, props=PROPS_ENTITE):
    """{QID: entité} via wbgetentities (par lots de 50), à travers le cache permanent.

    L'entité est toujours demandée en entier (PROPS_ENTITE) pour servir à toutes les commandes : `props`
    n'est gardé que pour la compatibilité des appels ; l'entité renvoyée peut contenir plus que demandé.
    """
    qids = {q for q in qids if q}
    resultat = cache.lire("entites", qids)
    for lot in chunks(qids - set(resultat), 50):
        data = _get(
            WIKIDATA_API,
            {
                "action": "wbgetentities",
                "ids": "|".join(lot),
                "props": PROPS_ENTITE,
                "languages": "fr|mul|en",
                "sitefilter": "frwiki",
                "format": "json",
            },
        )
        recus = data.get("entities", {})
        cache.ecrire("entites", recus)
        resultat.update(recus)
    from .corrections_wikidata import corriger
    return {q: corriger(q, e) for q, e in resultat.items()}


def libelle(ent):
    labels = ent.get("labels", {})
    for lang in ("fr", "mul", "en"):
        if lang in labels:
            return labels[lang]["value"]
    if labels:
        return next(iter(labels.values()))["value"]
    return ent.get("id", "")


def description(ent):
    d = ent.get("descriptions", {})
    return (d.get("fr") or d.get("en") or {}).get("value", "")


def est_souverain(ent):
    d = description(ent).lower()
    return "monarque" in d or bool(re.match(r"(empereur|impératrice|roi|reine|tsar|prince souverain)\b", d))


def valeurs(ent, prop):
    """Valeurs « principales » d'une propriété (rang deprecated ignoré)."""
    out = []
    claims = ent.get("claims", {}).get(prop, [])
    prefer = [c for c in claims if c.get("rank") == "preferred"]
    for c in prefer or claims:
        if c.get("rank") == "deprecated":
            continue
        snak = c["mainsnak"]
        if snak.get("snaktype") == "value":
            out.append(snak["datavalue"]["value"])
    return out


def qids_de(ent, prop):
    return [v["id"] for v in valeurs(ent, prop) if isinstance(v, dict) and "id" in v]


def parse_temps(v):
    """Valeur temporelle Wikidata -> (datetime.date, précision 9/10/11) ou (None, None)."""
    m = re.match(r"([+-])(\d+)-(\d\d)-(\d\d)", (v or {}).get("time", ""))
    if not m or m.group(1) == "-":
        return None, None
    annee, mois, jour = int(m.group(2)), int(m.group(3)), int(m.group(4))
    precision = v.get("precision", 11)
    if precision < 9:
        return None, None
    if precision < 10:
        mois = 0
    if precision < 11:
        jour = 0
    try:
        return datetime.date(annee, mois or 1, jour or 1), precision
    except ValueError:
        return None, None


def date_de(ent, prop):
    """Date Wikidata -> datetime.date (mois/jour à 1 si précision insuffisante)."""
    for v in valeurs(ent, prop):
        d, _ = parse_temps(v)
        if d:
            return d
    return None


def declarations(ent, prop):
    """[(valeur, {qualificatif: [valeurs]})] d'une propriété, rang deprecated ignoré."""
    out = []
    for c in ent.get("claims", {}).get(prop, []):
        snak = c["mainsnak"]
        if c.get("rank") == "deprecated" or snak.get("snaktype") != "value":
            continue
        quals = {
            q: [s["datavalue"]["value"] for s in snaks if s.get("snaktype") == "value"]
            for q, snaks in c.get("qualifiers", {}).items()
        }
        out.append((snak["datavalue"]["value"], quals))
    return out


def image_commons(ent, largeur=400):
    for fichier in valeurs(ent, "P18"):
        return COMMONS_FILEPATH + quote(fichier.replace(" ", "_")) + f"?width={largeur}"
    return ""


def vignettes(fichiers, largeur):
    """{nom de fichier Commons: URL directe de sa vignette sur upload.wikimedia.org}, par lots de 50.

    Special:FilePath coûte trois requêtes par image, dont deux hors cache : une page qui affiche des centaines de
    portraits se fait limiter (HTTP 429). L'URL directe est servie par le cache de Wikimedia.
    """
    largeur = next((l for l in LARGEURS_STANDARD if l >= largeur), LARGEURS_STANDARD[-1])
    res = {}
    for lot in chunks(sorted(set(fichiers)), 50):
        r = api_cache(COMMONS_API, {"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url",
                                    "iiurlwidth": str(largeur), "titles": "|".join("File:" + f for f in lot)})
        q = r.get("query", {})
        renvoi = {n["to"]: n["from"] for n in q.get("normalized", [])}
        for page in q.get("pages", {}).values():
            info = (page.get("imageinfo") or [{}])[0]
            if url := info.get("thumburl") or info.get("url"):
                res[renvoi.get(page["title"], page["title"])[5:]] = url.split("?utm_")[0]
    return res


def coordonnees(ent):
    for v in valeurs(ent, "P625"):
        return v["latitude"], v["longitude"]
    return None, None


def titre_frwiki(ent):
    return ent.get("sitelinks", {}).get("frwiki", {}).get("title", "")


def sparql(requete):
    """Réponse JSON d'une requête SPARQL Wikidata, à travers le cache permanent."""
    data = cache.lire_un("requetes", requete)
    if data is None:
        data = _get(WIKIDATA_SPARQL, {"query": requete, "format": "json"},
                    headers={"Accept": "application/sparql-results+json"})
        cache.ecrire("requetes", {requete: data})
    return data


def api_cache(url, params):
    """Réponse JSON d'un appel à une API MediaWiki (autre que les fonctions ci-dessus : Wikipédia anglaise…),
    à travers le cache permanent (table « requetes », clé = adresse et paramètres triés)."""
    from urllib.parse import urlencode
    cle = url + "?" + urlencode(sorted(params.items()))
    data = cache.lire_un("requetes", cle)
    if data is None:
        data = _get(url, params)
        cache.ecrire("requetes", {cle: data})
    return data


def participants_wikidata(qid_bataille):
    """QIDs des humains dont la propriété P607 (conflit) pointe vers la bataille."""
    requete = f"SELECT DISTINCT ?p WHERE {{ ?p wdt:P607 wd:{qid_bataille} ; wdt:P31 wd:Q5 . }}"
    data = sparql(requete)
    return [b["p"]["value"].rsplit("/", 1)[-1] for b in data["results"]["bindings"]]
