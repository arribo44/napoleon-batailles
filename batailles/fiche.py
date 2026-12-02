"""Compléments de la fiche d'un militaire : type de décès, descendance, liens de parenté et professionnels.

Type de décès (`classer_deces`) — sources, par ordre de priorité :
1. Article Wikipédia : phrases sur la mort (datées des jours qui précèdent le décès, ou dans une section
   « Mort », « Exécution »…, ou dans le résumé) qui disent « fusillé », « assassiné », « se suicide »…
2. Wikidata : manière de mourir (P1196) quand elle n'est pas « causes naturelles ».
3. Article : « mortellement blessé », « tué à la bataille de… », « emporté par un boulet »…
4. Une bataille de la base, à laquelle il a participé, dans les 45 jours avant sa mort.
5. Article ou Wikidata (P1196, P509) : maladie ou mort naturelle.
Wikidata seul ne suffit pas : pour Lannes, mort des blessures d'Essling, il indique « causes naturelles ».

Descendance (`extraire_descendance`) : section « Descendance », « Mariage et descendance », « Famille »…
de l'article, gardée telle quelle (paragraphes, listes imbriquées, cadres « Postérité de… »), avec ses liens.
Les listes d'enfants sont repérées (« … naissent quatre fils : ») et chaque niveau d'imbrication est
une génération.

Liens (`LienPersonne`) :
- Wikidata : parenté (P22, P25, P40, P3373, P1038 avec le qualificatif P1039 « sœur cadette »,
  « beau-frère »…), conjoints, et liens professionnels (P3342 avec le rôle P2868, P1066/P802 maître/élève…).
- Section familiale de l'article : « sœur d'Adèle Auguié (1784-1813), dame de compagnie de la reine
  Hortense » donne « Adèle Auguié est dame de compagnie de Hortense de Beauharnais ».
"""

import datetime
import re

from bs4 import BeautifulSoup, NavigableString, Tag
from django.db import transaction
from django.utils import timezone

from . import wikimedia as w
from .models import LienPersonne, Militaire, Personne, Relation

T = Militaire.TypeDeces

# --------------------------------------------------------------------------- type de décès

# Ordre = priorité (le premier type trouvé l'emporte). Chaque motif capture le mot qui sert de « cause ».
MOTIFS_DECES = [
    (T.EXECUTE, re.compile(
        r"\b(fusill[ée]e?s?|guillotin[ée]e?s?|passée? par les armes|décapitée?|pendue?|peloton d'exécution|"
        r"(?:est|fut|sera|être|a été|meurt|mort) exécutée?)\b", re.I)),
    (T.SUICIDE, re.compile(r"\b(se (?:suicide|suicida|donne la mort|donna la mort|brûle la cervelle|tire une balle)|suicid\w*)", re.I)),
    (T.DUEL, re.compile(r"\b((?:tuée?|mortellement blessée?|meurt|mourut) en duel)", re.I)),
    (T.ASSASSINE, re.compile(r"\b(assassin(?:ée?|at)|poignardée?|massacrée?|lynchée?)\b", re.I)),
    (T.COMBAT, re.compile(
        r"\b(mortellement (?:blessée?|atteinte?|frappée?)|blessures? mortelles?|blessée? à mort|"
        r"tuée? (?:net |sur le coup |raide )?(?:à la bataille|au combat|à la tête|lors|pendant|par un boulet|"
        r"par une balle|d'un coup|d'une balle|d'un boulet|sur le champ|en chargeant|à l'assaut)|"
        r"(?:tombe|tombé|tombée|tomba) au champ d'honneur|emportée? par un boulet|boulet de canon|"
        r"(?:meurt|mourut|mort|décède|succombe|succomba)\w* (?:des suites )?(?:de|à) ses blessures|"
        r"(?:à la suite|des suites) (?:des|de ses|de sa) bless\w+|blessures? reçues?|"
        r"frappée? (?:à son tour |mortellement )?(?:par|d')(?:un|une) (?:boulet|biscaïen|balle|éclat)|frappée? mortellement|"
        r"(?:mort|tué) au combat|trouve la mort (?:à la bataille|au combat|lors|pendant|en)|"
        r"se noie (?:en|pendant|lors|dans l'Elster)|(?:se noya|noyée?) (?:dans|en traversant) (?:l'Elster|la Bérézina)|"
        r"périt (?:noyée? )?dans l'Elster)", re.I)),
    (T.ACCIDENT, re.compile(r"\b(chute de cheval|accident(?!\w* vasculaire)\w*|tombe d'une fenêtre|défenestr\w*|chute mortelle)", re.I)),
    (T.NATURELLE, re.compile(
        r"\b((?:meurt|mourut|décède|décéda|succombe|succomba|emporté|emportée)\w* (?:à la suite |des suites )?"
        r"(?:de la |de l'|d'une |d'un |du |de |à une |à la |par une |par la )?"
        r"(?:maladie|fièvre|typhus|choléra|apoplexie|attaque|crise|pneumonie|phtisie|tuberculose|cancer|"
        r"dysenterie|variole|peste|hydropisie|goutte|paralysie|congestion|infarctus|longue maladie|vieillesse)|"
        r"mort naturelle|dans son lit|accident vasculaire\w*(?: cérébral)?)", re.I)),
]
RE_SECTION_DECES = re.compile(r"\b(mort|décès|exécution|assassinat|fin de (sa )?vie|derni[eè]res? (jours|années)|disparition|procès)\b", re.I)
RE_IL = re.compile(r"\b(il|elle|lui|l'Empereur|le maréchal|le général)\b", re.I)

# Wikidata P1196 / P509 : libellé français -> type
WIKIDATA_DECES = [
    (T.EXECUTE, re.compile(r"peine de mort|peine capitale|exécution|fusillade|peloton|guillotine|décapitation|pendaison", re.I)),
    (T.SUICIDE, re.compile(r"suicide", re.I)),
    (T.DUEL, re.compile(r"duel", re.I)),
    (T.ASSASSINE, re.compile(r"homicide|assassinat|meurtre|massacre", re.I)),
    (T.COMBAT, re.compile(r"mort au combat|tué au combat|killed in action|mort à la guerre", re.I)),
    (T.ACCIDENT, re.compile(r"accident(?! vasculaire)|noyade|chute", re.I)),
    (T.NATURELLE, re.compile(r"causes? naturelles?|maladie|natural", re.I)),
]
JOURS_BATAILLE = 45
# « meurt des suites de ses blessures » en 1833, à la retraite : de vieilles blessures, pas une mort au combat
RE_CONTEXTE_COMBAT = re.compile(r"\b(bataille|combat|siège|assaut|champ|front|boulet|balle|biscaïen|guerre|campagne|"
                                r"journées?|jours|insurrection|révolution|charge|attaque|tranchée|ennemi)", re.I)
RE_ANNEE_PHRASE = re.compile(r"\b(1[5-9]\d\d)\b")


def _type_wikidata(libelles):
    for type_, motif in WIKIDATA_DECES:
        for lib in libelles:
            if motif.search(lib):
                return type_, lib
    return None, None


def phrases_deces(html, deces, nom_famille):
    """Phrases de l'article qui peuvent parler de la mort du militaire : [(texte, origine)]."""
    from .chronologie import analyser_article

    phrases, _, non_datees = analyser_article(html, avec_non_datees=True)
    out = []
    # Résumé introductif (ignoré par analyser_article) : premiers paragraphes avant le premier titre.
    # En premier : il résume la mort en une phrase (« mort fusillé le 13 octobre 1815 »).
    soup = BeautifulSoup(html, "html.parser")
    racine = soup.select_one("div.mw-parser-output") or soup
    for el in racine.children:
        if not isinstance(el, Tag):
            continue
        if el.name in ("h2", "h3") or "mw-heading" in (el.get("class") or []):
            break
        if el.name == "p":
            for x in el.select("sup.reference, style"):
                x.decompose()
            texte = re.sub(r"\s+", " ", el.get_text()).strip()
            for s in re.split(r"(?<=[.!?])\s+(?=[A-ZÀÉÈ])", texte):
                out.append((s, "résumé de l'article"))
    if deces:
        debut = deces - datetime.timedelta(days=120)
        for ph in phrases:
            d, prec = ph["date"], ph["precision"]
            if (prec >= 10 and debut <= d <= deces + datetime.timedelta(days=2)) or (prec < 10 and d.year == deces.year):
                out.append((ph["texte"], f"phrase datée du {d:%d/%m/%Y}" if prec == 11 else f"phrase datée de {d.year}"))
    for ph in phrases + non_datees:
        if RE_SECTION_DECES.search(ph["section"].split("›")[-1]):
            out.append((ph["texte"], f"section « {ph['section']} »"))
    # La phrase doit concerner le militaire : son nom, ou un pronom / titre qui le désigne
    nom = re.compile(r"\b" + re.escape(nom_famille) + r"\b") if nom_famille else None
    vues, res = set(), []
    for texte, origine in out:
        if texte in vues:
            continue
        vues.add(texte)
        if (nom and nom.search(texte)) or RE_IL.search(texte):
            res.append((texte, origine))
    return res


def classer_deces(militaire, ent, html, labels, journal=print):
    """(type, cause, justification) du décès."""
    manieres = [labels.get(q, q) for q in w.qids_de(ent, "P1196")] if ent else []
    causes = [labels.get(q, q) for q in w.qids_de(ent, "P509")] if ent else []
    cause_wd = ", ".join(causes)

    trouves = {}  # type -> (mot, phrase, origine)
    if html:
        nom_famille = (militaire.nom.split() or [""])[-1]
        deces = militaire.date_deces
        for texte, origine in phrases_deces(html, deces, nom_famille):
            # Phrase datée d'autres années que celle du décès : elle parle d'un autre (« Werneck … meurt en 1806,
            # peut-être suicidé », dans l'article de Mack, mort en 1828)
            annees = {int(a) for a in RE_ANNEE_PHRASE.findall(texte)}
            if deces and annees and not annees & {deces.year, deces.year - 1}:
                continue
            for type_, motif in MOTIFS_DECES:
                m = motif.search(texte)
                if m and type_ == T.COMBAT and not RE_CONTEXTE_COMBAT.search(texte):
                    continue
                if m and type_ not in trouves:
                    trouves[type_] = (m.group(1).lower(), texte, origine)

    def article(type_):
        mot, texte, origine = trouves[type_]
        cause = ", ".join(dict.fromkeys(filter(None, [mot, cause_wd])))
        return type_, cause[:255], f"Article Wikipédia ({origine}) : « {texte[:600]} »"

    # 1. Mort violente hors combat, d'après l'article
    for type_ in (T.EXECUTE, T.SUICIDE, T.DUEL, T.ASSASSINE):
        if type_ in trouves:
            return article(type_)
    # 2. Wikidata, si la manière de mourir n'est pas naturelle
    type_wd, lib = _type_wikidata(manieres)
    # (un accident Wikidata passe après le combat de l'article : Poniatowski, « noyade », s'est noyé
    # dans l'Elster en couvrant la retraite de Leipzig)
    if type_wd and type_wd not in (T.NATURELLE, T.ACCIDENT):
        return type_wd, ", ".join(filter(None, [lib, cause_wd]))[:255], f"Wikidata, manière de mourir (P1196) : {lib}"
    # 3. Combat, d'après l'article
    if T.COMBAT in trouves:
        return article(T.COMBAT)
    # 4. Bataille de la base peu avant la mort
    if militaire.date_deces:
        debut = militaire.date_deces - datetime.timedelta(days=JOURS_BATAILLE)
        parts = [p for p in militaire.participations.select_related("bataille")
                 if p.bataille.date_debut and debut <= p.bataille.date_debut <= militaire.date_deces]
        if parts:
            b = max(parts, key=lambda p: p.bataille.date_debut).bataille
            jours = (militaire.date_deces - b.date_debut).days
            return (T.COMBAT, ", ".join(filter(None, [b.nom, cause_wd]))[:255],
                    f"Mort {jours} jour{'s' if jours > 1 else ''} après la {b.nom[0].lower() + b.nom[1:]}, à laquelle il a participé "
                    "(déduit des dates : à vérifier)")
    if type_wd == T.ACCIDENT:
        return type_wd, ", ".join(filter(None, [lib, cause_wd]))[:255], f"Wikidata, manière de mourir (P1196) : {lib}"
    # 5. Accident ou mort naturelle
    for type_ in (T.ACCIDENT, T.NATURELLE):
        if type_ in trouves:
            return article(type_)
    if type_wd == T.NATURELLE or causes:
        return (T.NATURELLE, (cause_wd or lib or "")[:255],
                "Wikidata : " + "; ".join(filter(None, [lib and f"manière de mourir (P1196) : {lib}",
                                                        cause_wd and f"cause (P509) : {cause_wd}"])))
    return T.INCONNU, "", ""


# --------------------------------------------------------------------------- descendance

RE_TITRE_FAMILLE = re.compile(
    r"descendance|enfants|^(?:sa |la )?famille\b|vie (?:privée|familiale|personnelle)|mariages?\b|unions?\b|épouses?\b", re.I)
RE_INTRO_ENFANTS = re.compile(
    r"\b(enfants?|fils|filles?|naissent|naquirent|naquit|naît|eurent|eut|ont eu|a eu|postérité|descendance|dont)\b[^.;]*:\s*$", re.I)
RE_ITEM_ENTETE = re.compile(r"^(ensemble|dont|de ce(?:tte)? (?:mariage|union)|de (?:son|leur) (?:mariage|union)|avec)\b", re.I)
RE_ITEM_ATTRIBUT = re.compile(
    r"^(?:nièce|neveu|sœur|frère|fille|fils|petite?-\w+|cousine?|tante|oncle|veuve|épouse|mari) (?:de|d'|du|des)\b", re.I)
# « Napoléon Joseph Ney (1803-1857) », « Eleonor (7 février 1810 - Londres - … »
RE_NOM_DATE = re.compile(
    r"((?:[A-ZÀÂÉÈÊÎÔÛÇ][\w'’-]+)(?:\s+(?:de |d'|du |des |la |le |von |van |di |da )?[A-ZÀÂÉÈÊÎÔÛÇ][\w'’-]+){0,5})"
    r"\s*(?:,\s*dit[e]? «[^»]+»\s*)?\((?=[^()]*\b1[4-9]\d\d)")
A_IGNORER = "sup.reference, style, span.mw-editsection, .noprint, span.indicateur-langue, figure, .mw-empty-elt"


def _segments(el):
    """Texte de l'élément en segments [{"t": texte}, {"t": texte, "w": titre wiki}], hors listes imbriquées."""
    segs = []

    def ajouter(texte, titre=None):
        if not texte:
            return
        if titre is None and segs and "w" not in segs[-1]:
            segs[-1]["t"] += texte
        else:
            segs.append({"t": texte, **({"w": titre} if titre else {})})

    def parcourir(n):
        if isinstance(n, NavigableString):
            ajouter(str(n))
            return
        if not isinstance(n, Tag) or n.name in ("ul", "ol", "style", "figure"):
            return
        if n.name == "a" and "new" not in (n.get("class") or []):
            titre = w.titre_depuis_href(n.get("href", ""))
            if titre:
                ajouter(n.get_text(), titre)
                return
        if n.name == "br":
            ajouter(" ")
            return
        for c in n.children:
            parcourir(c)

    for c in el.children:
        parcourir(c)
    for s in segs:
        s["t"] = re.sub(r"\s+", " ", s["t"])
    if segs:
        segs[0]["t"] = segs[0]["t"].lstrip()
        segs[-1]["t"] = segs[-1]["t"].rstrip()
    return [s for s in segs if s["t"]]


def texte_segments(segs):
    return "".join(s["t"] for s in segs)


def _proprietaire(segs):
    """Personne dont parle un élément de liste : lien en tête, ou nom suivi de dates. None pour un en-tête."""
    texte = texte_segments(segs)
    if not texte or RE_ITEM_ENTETE.match(texte) or RE_ITEM_ATTRIBUT.match(texte):
        return None
    pos = 0
    for s in segs:
        if "w" in s and pos < 40 and "(" not in texte[:pos]:
            return {"nom": s["t"].strip(), "w": s["w"]}
        pos += len(s["t"])
    m = RE_NOM_DATE.match(texte.strip())
    if m:
        return {"nom": m.group(1).strip()}
    m = re.match(r"([A-ZÀÂÉÈÊÎÔÛÇ][\w'’-]+(?:\s+[A-ZÀÂÉÈÊÎÔÛÇ][\w'’-]+){0,5})\s*[(,]", texte.strip())
    return {"nom": m.group(1)} if m else None


def _liste(el, generation, precedent):
    """Liste (ul/ol) -> {"type": "liste", "items": [...]}. generation : génération des items, ou None."""
    items = []
    lis = el.find_all("li", recursive=False)
    textes = [texte_segments(_segments(li)) for li in lis]
    # Liste d'attributs (« nièce de Madame Campan », « sœur d'Adèle Auguié ») : pas des enfants
    if generation and sum(1 for t in textes if RE_ITEM_ATTRIBUT.match(t)) > len(textes) / 2:
        generation = None
    for li in lis:
        segs = _segments(li)
        texte = texte_segments(segs)
        item = {"segments": segs}
        proprio = _proprietaire(segs) if generation else None
        if proprio:
            item["personne"], item["generation"] = proprio, generation
        sous = []
        for sl in li.find_all(["ul", "ol"], recursive=False) + [x for d in li.find_all("div", recursive=False)
                                                                  for x in d.find_all(["ul", "ol"], recursive=False)]:
            if generation:
                g = generation + 1 if proprio else generation
            else:
                g = 1 if RE_INTRO_ENFANTS.search(texte) else None
            sous.append(_liste(sl, g, texte))
        if sous:
            item["enfants"] = [i for s in sous for i in s["items"]]
        items.append(item)
    return {"type": "liste", "items": items}


def _blocs(elements):
    """Éléments HTML d'une section -> blocs [{"type": "p"|"liste"|"cadre", ...}]."""
    blocs, precedent = [], ""
    for el in elements:
        if not isinstance(el, Tag):
            continue
        for x in el.select(A_IGNORER):
            x.decompose()
        classes = el.get("class") or []
        if el.name == "p":
            segs = _segments(el)
            if segs:
                blocs.append({"type": "p", "segments": segs})
                precedent = texte_segments(segs)
        elif el.name in ("ul", "ol") and "gallery" not in classes:
            gen = 1 if RE_INTRO_ENFANTS.search(precedent) else None
            blocs.append(_liste(el, gen, precedent))
        elif el.name == "dl":
            for dd in el.find_all(["dt", "dd"]):
                segs = _segments(dd)
                if segs:
                    blocs.append({"type": "p", "segments": segs})
        elif el.name == "div" and "NavFrame" in classes:
            tete = el.select_one(".NavHead")
            contenu = el.select_one(".NavContent")
            titre = _segments(tete) if tete else []
            interieur = _blocs_cadre(contenu, texte_segments(titre)) if contenu else []
            blocs.append({"type": "cadre", "titre": titre, "blocs": interieur})
        elif el.name == "div" and not ({"hatnote", "thumb", "bandeau-section", "metadata"} & set(classes)):
            blocs.extend(_blocs(list(el.children)))
    return blocs


def _blocs_cadre(contenu, titre):
    """Contenu d'un cadre « Postérité de … » : la liste de premier niveau est la descendance."""
    blocs = []
    for el in contenu.find_all(["ul", "ol"]):
        if el.find_parent(["ul", "ol"]) is None or el.find_parent(["ul", "ol"]) not in contenu.find_all(["ul", "ol"]):
            blocs.append(_liste(el, 1 if re.search(r"postérité|descendance|enfants", titre, re.I) else None, titre))
            break
    return blocs or _blocs(list(contenu.children))


def _sections(racine):
    """[(niveau, titre, [éléments])] dans l'ordre de l'article."""
    sections = [(1, "", [])]
    for el in racine.children:
        if not isinstance(el, Tag):
            continue
        h = el if el.name in ("h2", "h3", "h4", "h5") else (
            el.find(["h2", "h3", "h4", "h5"]) if "mw-heading" in (el.get("class") or []) else None)
        if h is not None:
            sections.append((int(h.name[1]), h.get_text(" ", strip=True), []))
        else:
            sections[-1][2].append(el)
    return sections


def extraire_descendance(html):
    """Section familiale de l'article : {"section": titre, "blocs": [...]}, ou {} s'il n'y en a pas."""
    soup = BeautifulSoup(html, "html.parser")
    racine = soup.select_one("div.mw-parser-output") or soup
    sections = _sections(racine)

    def score(titre):
        if re.search(r"descendance", titre, re.I):
            return 3
        if re.search(r"enfants", titre, re.I):
            return 2
        return 1 if RE_TITRE_FAMILLE.search(titre) else 0

    candidates = [(score(t), i) for i, (_, t, _) in enumerate(sections) if score(t)]
    if not candidates:
        return {}
    meilleur = max(s for s, _ in candidates)
    choisies = [i for s, i in candidates if s == meilleur]
    blocs, titres = [], []
    for i in choisies:
        niveau, titre, elements = sections[i]
        titres.append(titre)
        els = list(elements)
        for niv, sous_titre, sous_els in sections[i + 1:]:  # sous-sections
            if niv <= niveau:
                break
            els += sous_els
        blocs += _blocs(els)
    if not blocs:
        return {}
    return {"section": " · ".join(titres), "blocs": blocs}


def generations(descendance):
    """{génération: nombre de personnes} (1 = enfants, 2 = petits-enfants…)."""
    compte = {}

    def parcourir(items):
        for it in items:
            if it.get("generation") and it.get("personne"):
                compte[it["generation"]] = compte.get(it["generation"], 0) + 1
            parcourir(it.get("enfants", []))

    def blocs(bs):
        for b in bs:
            if b["type"] == "liste":
                parcourir(b["items"])
            elif b["type"] == "cadre":
                blocs(b["blocs"])

    blocs(descendance.get("blocs", []))
    return dict(sorted(compte.items()))


# --------------------------------------------------------------------------- liens tirés de l'article

# Rôle -> nature (le sujet est <rôle> de la cible). Les plus longs d'abord.
ROLES_PRO = [
    "dame de compagnie", "dame du palais", "dame d'honneur", "dame d'atours", "demoiselle d'honneur",
    "première femme de chambre", "femme de chambre", "valet de chambre", "lectrice", "lecteur", "gouvernante",
    "gouverneur", "préceptrice", "précepteur", "secrétaire", "aide de camp", "chef d'état-major", "médecin",
    "chirurgien", "chambellan", "écuyer", "page", "maîtresse", "favorite", "favori", "amante", "amant",
    "protégée", "protégé", "élève", "intendant", "aumônier", "confesseur",
]
ROLES_PARENTE = [
    "arrière-petite-nièce", "arrière-petit-neveu", "arrière-petite-fille", "arrière-petit-fils",
    "petite-nièce", "petit-neveu", "petite-fille", "petit-fils", "grand-mère", "grand-père",
    "demi-sœur", "demi-frère", "belle-sœur", "beau-frère", "belle-mère", "beau-père", "belle-fille", "beau-fils",
    "nièce", "neveu", "cousine", "cousin", "tante", "oncle", "gendre", "bru", "filleule", "filleul",
    "sœur", "frère", "fille", "fils", "mère", "père", "veuve", "veuf", "épouse", "époux", "mari",
]
RE_ROLE = re.compile(
    r"\b(?P<role>" + "|".join(re.escape(r).replace(r"\-", "[- ]").replace(r"\ ", r"\s+") for r in ROLES_PRO + ROLES_PARENTE)
    + r")\s+(?:de\s+la\s+|de\s+l['’]\s*|du\s+|des\s+|de\s+|d['’]\s*|auprès\s+de\s+(?:la\s+|l['’]\s*)?)", re.I)
RE_PUIS = re.compile(r"^\s*(?:,\s*)?puis\s+(?:de\s+la\s+|de\s+l['’]\s*|du\s+|des\s+|de\s+|d['’]\s*)", re.I)


def _nature_role(role):
    r = re.sub(r"[\s-]+", "-", role.lower())
    if r in ("épouse", "époux", "mari", "veuve", "veuf"):
        return LienPersonne.Nature.CONJOINT
    if r in ("fils", "fille"):
        return "enfant"
    if r in ("père", "mère"):
        return LienPersonne.Nature.PARENT
    if r in ("frère", "sœur", "demi-frère", "demi-sœur"):
        return LienPersonne.Nature.FRATRIE
    if r.replace("-", " ") in ROLES_PRO:
        return LienPersonne.Nature.PROFESSIONNEL
    return LienPersonne.Nature.PARENTE


def _mentions(segs, qid_de, humains):
    """Personnes citées dans des segments : [(début, fin, id, nom)]."""
    out, pos = [], 0
    texte = texte_segments(segs)
    for s in segs:
        fin = pos + len(s["t"])
        q = qid_de.get(s.get("w"))
        if q and q in humains:
            out.append((pos, fin, q, humains[q]))
        pos = fin
    for m in RE_NOM_DATE.finditer(texte):
        if not any(a < m.end(1) and m.start(1) < b for a, b, _, _ in out):
            out.append((m.start(1), m.end(1), None, m.group(1).strip()))
    return sorted(out)


ROLES_FEMININS = {
    "sœur", "demi-sœur", "belle-sœur", "nièce", "petite-nièce", "arrière-petite-nièce", "fille", "petite-fille",
    "arrière-petite-fille", "mère", "grand-mère", "belle-mère", "belle-fille", "tante", "cousine", "épouse", "veuve",
    "bru", "filleule", "dame de compagnie", "dame du palais", "dame d'honneur", "dame d'atours", "demoiselle d'honneur",
    "première femme de chambre", "femme de chambre", "lectrice", "gouvernante", "préceptrice", "maîtresse",
    "favorite", "amante", "protégée",
}
ROLES_MASCULINS = {
    "frère", "demi-frère", "beau-frère", "neveu", "petit-neveu", "arrière-petit-neveu", "fils", "petit-fils",
    "arrière-petit-fils", "père", "grand-père", "beau-père", "beau-fils", "oncle", "cousin", "époux", "mari", "veuf",
    "gendre", "filleul", "valet de chambre", "lecteur", "gouverneur", "précepteur", "favori", "amant", "protégé",
}


def _compatible(role, sexe):
    r = re.sub(r"(?<=\w) (?=\w+$)", "-", role) if role.startswith(("belle ", "beau ", "demi ", "petite ", "petit ")) else role
    return not ((sexe == "M" and r in ROLES_FEMININS) or (sexe == "F" and r in ROLES_MASCULINS))


def liens_du_texte(segs, qid_de, humains, sujet_defaut=None, sexes=None):
    """Liens « A est <rôle> de B » d'un paragraphe ou d'un élément de liste.

    Sujet d'un rôle :
    - la personne citée juste avant, en apposition (« Adèle Auguié (1784-1813), dame de compagnie de … ») ;
    - si cette personne est la cible d'un rôle précédent et que le nouveau rôle suit « et » ou « puis »,
      le sujet de ce rôle précédent (« dame de compagnie de la reine Hortense et épouse du général X » :
      c'est Adèle qui est l'épouse) ;
    - à défaut, `sujet_defaut`.
    Un rôle féminin ne s'applique pas à un homme (et inversement), d'après Wikidata (P21).
    Renvoie [(sujet, nature, rôle, cible)] avec sujet/cible = (id ou None, nom).
    """
    sexes = sexes or {}
    texte = texte_segments(segs)
    mentions = _mentions(segs, qid_de, humains)
    out = []
    cibles = {}  # début de la mention cible -> sujet du rôle (None si sujet inconnu)
    for m in RE_ROLE.finditer(texte):
        role = re.sub(r"\s+", " ", m.group("role").lower())
        # Cible : première personne citée après le rôle, dans les 80 caractères et sans changer de proposition
        cible = next((x for x in mentions if x[0] >= m.end() and x[0] - m.end() <= 80
                      and not re.search(r"[;.]", texte[m.end():x[0]])), None)
        if cible is None:
            continue
        avant = [x for x in mentions if x[1] <= m.start() and not re.search(r"[;]|\.\s", texte[x[1]:m.start()])]
        sujet = None
        if avant:
            prec = avant[-1]
            entre = texte[prec[1]:m.start()]
            entre_sans_dates = re.sub(r"\([^)]*\)", "", entre)
            if prec[0] in cibles and re.fullmatch(r"\s*,?\s*(?:et|puis)\s+(?:aussi\s+)?", entre_sans_dates):
                sujet = cibles[prec[0]]
            elif re.fullmatch(r"\s*,?\s*(?:et\s+)?", entre_sans_dates) or len(entre_sans_dates) <= 60:
                sujet = (prec[2], prec[3])
        elif sujet_defaut:
            sujet = sujet_defaut
        cibles[cible[0]] = sujet
        if sujet is None or (sujet[0] or sujet[1]) == (cible[2] or cible[3]):
            continue
        if not _compatible(role, sexes.get(sujet[0], "")):
            continue
        out.append((sujet, _nature_role(role), role, (cible[2], cible[3])))
        # « épouse du directeur X, puis du général Y »
        suite = re.sub(r"^\s*\([^)]*\)", "", texte[cible[1]:])
        if RE_PUIS.match(suite) or re.match(r"^[^;.]{0,60}?,\s*puis\s+(?:du|de la|de l'|de|d')\s", suite):
            autre = next((x for x in mentions if x[0] > cible[1] and x[0] - cible[1] <= 120
                          and not re.search(r"[;.]", texte[cible[1]:x[0]])), None)
            if autre:
                cibles[autre[0]] = sujet
                out.append((sujet, _nature_role(role), role, (autre[2], autre[3])))
    return out


def filiations_contradictoires(liens, ents):
    """Liens « A est parent de B » tirés d'un article, que Wikidata contredit.

    Quand Wikidata connaît les parents de B (P22, P25), un autre parent tiré du texte est une erreur
    d'attribution. Exemple : « Adèle de La Rochefoucauld, dame du palais des impératrices Joséphine puis
    Marie-Louise, fille du comte Alexandre-François de La Rochefoucauld » ne fait pas du comte le père
    de Marie-Louise.
    """
    faux = []
    for l in liens:
        if l.source != "wikipedia" or l.nature != LienPersonne.Nature.PARENT:
            continue
        e = ents.get(l.vers_id)
        if not e or "missing" in e:
            continue
        connus = set(w.qids_de(e, "P22") + w.qids_de(e, "P25"))
        if connus and l.de_id not in connus:
            faux.append(l)
    return faux


def _id(personne, suffixe=""):
    q, nom = personne
    return q or f"nom:{nom}{suffixe}"


def liens_descendance(militaire, descendance, qid_de, humains, sexes=None):
    """LienPersonne (non enregistrés) tirés de la section familiale.

    Une personne sans élément Wikidata est identifiée par « nom:<nom>@<QID du militaire> » : deux « Marie »
    de deux familles différentes restent distinctes.
    """
    sexes = dict(sexes or {})
    sexes.setdefault(militaire.wikidata_id, militaire.sexe)
    moi = (militaire.wikidata_id, militaire.nom)
    suffixe = "@" + militaire.wikidata_id
    liens = []

    def ajouter(de, nature, libelle, vers, extrait):
        if nature == "enfant":  # « X, fils de Y » : Y parent de X
            de, vers, nature, libelle = vers, de, LienPersonne.Nature.PARENT, ""
        liens.append(LienPersonne(
            de_id=_id(de, suffixe), de_nom=de[1][:255], vers_id=_id(vers, suffixe), vers_nom=vers[1][:255], nature=nature,
            libelle=libelle[:255], source="wikipedia", militaire=militaire, extrait=extrait[:1000]))

    def personne_item(it):
        p = it.get("personne")
        if not p:
            return None
        q = qid_de.get(p.get("w"))
        return (q, humains[q]) if q in humains else (None, p["nom"]) if not p.get("w") else None

    def items(lst, parent, contexte):
        for it in lst:
            texte = texte_segments(it["segments"])
            moi_item = personne_item(it) if it.get("generation") else None
            if moi_item and parent:
                ajouter(parent, LienPersonne.Nature.PARENT, "", moi_item, texte)
            for de, nature, role, vers in liens_du_texte(it["segments"], qid_de, humains, moi_item or contexte, sexes):
                ajouter(de, nature, role, vers, texte)
            # En-tête (« Ensemble, ils eurent : ») : ses sous-éléments sont les enfants du même parent
            items(it.get("enfants", []), moi_item or parent, moi_item or contexte)

    def blocs(bs):
        contexte = None
        for b in bs:
            if b["type"] == "p":
                texte = texte_segments(b["segments"])
                trouves = liens_du_texte(b["segments"], qid_de, humains, sexes=sexes)
                for de, nature, role, vers in trouves:
                    ajouter(de, nature, role, vers, texte)
                # Personne dont parlent les listes qui suivent : sujet du dernier rôle, sinon dernière citée
                ments = _mentions(b["segments"], qid_de, humains)
                contexte = trouves[-1][0] if trouves else (ments[-1][2], ments[-1][3]) if ments else None
            elif b["type"] == "liste":
                gen = any(it.get("generation") for it in b["items"])
                items(b["items"], moi if gen else None, contexte)
            elif b["type"] == "cadre":
                blocs(b["blocs"])

    blocs(descendance.get("blocs", []))
    vus, uniques = set(), []
    for l in liens:
        cle = (l.de_id, l.vers_id, l.nature, l.libelle)
        if cle not in vus and l.de_id != l.vers_id:
            vus.add(cle)
            uniques.append(l)
    return uniques


def titres_de(descendance):
    titres = set()

    def segs(ss):
        titres.update(s["w"] for s in ss if "w" in s)

    def items(lst):
        for it in lst:
            segs(it["segments"])
            items(it.get("enfants", []))

    def blocs(bs):
        for b in bs:
            if b["type"] == "p":
                segs(b["segments"])
            elif b["type"] == "liste":
                items(b["items"])
            elif b["type"] == "cadre":
                segs(b["titre"])
                blocs(b["blocs"])

    blocs(descendance.get("blocs", []))
    return titres


# --------------------------------------------------------------------------- liens Wikidata

FAMILLE_WD = {"P22": "parent", "P25": "parent", "P40": "enfant", "P3373": "fratrie", "P1038": "parente", "P26": "conjoint",
              "P451": "conjoint"}
RELATION_DE = {"P22": Relation.Type.PARENT, "P25": Relation.Type.PARENT, "P40": Relation.Type.ENFANT,
               "P3373": Relation.Type.FRATRIE, "P1038": Relation.Type.PARENTE, "P26": Relation.Type.CONJOINT}
# Propriété -> libellé de la cible par rapport au sujet (« la cible est <libellé> du sujet »), ou None :
# le libellé vient du qualificatif « rôle du sujet » (P2868), et c'est le sujet qui a ce rôle.
PRO_WD = {"P3342": None, "P1327": "partenaire", "P1066": "maître", "P802": "élève", "P108": "employeur",
          "P1830": None, "P5052": "soutien"}
SEXE = {"Q6581097": "M", "Q6581072": "F", "Q2449503": "M", "Q1052281": "F"}


def _genre(libelles_m_f, sexe):
    m, f = libelles_m_f
    return m if sexe == "M" else f if sexe == "F" else f"{m} / {f}"


LIB_FAMILLE = {"P22": ("père", "mère"), "P25": ("père", "mère"), "P40": ("fils", "fille"), "P3373": ("frère", "sœur"),
               "P1038": ("apparenté", "apparentée"), "P26": ("époux", "épouse"), "P451": ("compagnon", "compagne")}


def liens_wikidata(militaires, journal=print):
    """Relations familiales (avec leur libellé précis) de chaque militaire et liens Wikidata entre personnes."""
    militaires = list(militaires)
    tous_m = {m.wikidata_id: m for m in Militaire.objects.all()}
    personnes = {p.wikidata_id: p for p in Personne.objects.all()}
    ents = w.entites([m.wikidata_id for m in militaires])
    # Cibles familiales et professionnelles des militaires
    props = list(FAMILLE_WD) + list(PRO_WD)
    cibles = {v["id"] for e in ents.values() for p in props for v, _ in w.declarations(e, p)
              if isinstance(v, dict) and "id" in v}
    cibles_ents = w.entites(cibles - set(ents)) if cibles else {}
    ents_all = {**cibles_ents, **ents}
    # Libellés des qualificatifs (P1039, P2868)
    quals = {x["id"] for e in ents.values() for p in props for _, q in w.declarations(e, p)
             for k in ("P1039", "P2868") for x in q.get(k, []) if isinstance(x, dict)}
    labels = {q: w.libelle(e) for q, e in w.entites(quals, props="labels").items()} if quals else {}

    def sexe(q):
        e = ents_all.get(q)
        return SEXE.get((w.qids_de(e, "P21") or [""])[0], "") if e else ""

    def humain(q):
        e = ents_all.get(q)
        return e and "missing" not in e and w.Q_HUMAIN in w.qids_de(e, "P31")

    nb_rel, nb_liens = 0, 0
    with transaction.atomic():
        for m in militaires:
            e = ents.get(m.wikidata_id)
            if not e or "missing" in e:
                continue
            s = SEXE.get((w.qids_de(e, "P21") or [""])[0], "")
            if s != m.sexe:
                m.sexe = s
                m.save(update_fields=["sexe"])
            # Relations familiales : recréées avec leur libellé
            m.relations.exclude(type=Relation.Type.CITEE).delete()
            rel, vus = [], set()
            for prop, type_ in RELATION_DE.items():
                for v, q in w.declarations(e, prop):
                    cible = v.get("id") if isinstance(v, dict) else None
                    if not cible or not humain(cible) or (cible, type_) in vus:
                        continue
                    vus.add((cible, type_))
                    ce = ents_all[cible]
                    p, _ = Personne.objects.update_or_create(wikidata_id=cible, defaults={
                        "nom": w.libelle(ce), "wikipedia_titre": w.titre_frwiki(ce),
                        "description": w.description(ce)[:500], "date_naissance": w.date_de(ce, "P569"),
                        "date_deces": w.date_de(ce, "P570"), "image_url": w.image_commons(ce, 200),
                        "militaire": tous_m.get(cible), "sexe": sexe(cible)})
                    personnes[cible] = p
                    precis = [labels.get(x["id"], "") for x in q.get("P1039", []) if isinstance(x, dict)]
                    lien = precis[0] if precis and precis[0] else _genre(LIB_FAMILLE[prop], sexe(cible))
                    rel.append(Relation(militaire=m, personne=p, type=type_, lien=lien[:255]))
            Relation.objects.bulk_create(rel)
            nb_rel += len(rel)
            # Liens professionnels (et autres) du militaire, source Wikidata
            LienPersonne.objects.filter(source="wikidata", de_id=m.wikidata_id, nature=LienPersonne.Nature.PROFESSIONNEL).delete()
            for prop, lib in PRO_WD.items():
                for v, q in w.declarations(e, prop):
                    cible = v.get("id") if isinstance(v, dict) else None
                    if not cible or not humain(cible):
                        continue
                    roles = [labels.get(x["id"], "") for x in q.get("P2868", []) if isinstance(x, dict)]
                    nom_c = w.libelle(ents_all[cible])
                    if lib:  # la cible est <lib> du militaire
                        de, vers, libelle = (cible, nom_c), (m.wikidata_id, m.nom), lib
                    else:    # le militaire a le rôle P2868 auprès de la cible
                        de, vers, libelle = (m.wikidata_id, m.nom), (cible, nom_c), (roles[0] if roles and roles[0] else "personne liée")
                    LienPersonne.objects.update_or_create(
                        de_id=de[0], vers_id=vers[0], nature=LienPersonne.Nature.PROFESSIONNEL, libelle=libelle[:255],
                        source="wikidata", defaults={"de_nom": de[1][:255], "vers_nom": vers[1][:255], "militaire": m})
                    nb_liens += 1
    journal(f"Wikidata : {nb_rel} relation(s) familiale(s) libellée(s), {nb_liens} lien(s) professionnel(s) "
            f"pour {len(militaires)} militaire(s)")
    return nb_rel, nb_liens


def liens_entre_personnes(journal=print):
    """Liens Wikidata entre les personnes (non militaires) de la base et les autres personnes de la base.

    Ex. : Caroline Bonaparte (sœur de Napoléon) épouse de Joachim Murat.
    """
    personnes = {p.wikidata_id: p for p in Personne.objects.filter(militaire__isnull=True)}
    connus = set(personnes) | set(Militaire.objects.values_list("wikidata_id", flat=True))
    noms = dict(Personne.objects.values_list("wikidata_id", "nom")) | dict(Militaire.objects.values_list("wikidata_id", "nom"))
    ents = w.entites(personnes)
    props = list(FAMILLE_WD) + list(PRO_WD)
    quals = {x["id"] for e in ents.values() for p in props for _, q in w.declarations(e, p)
             for k in ("P1039", "P2868") for x in q.get(k, []) if isinstance(x, dict)}
    labels = {q: w.libelle(e) for q, e in w.entites(quals, props="labels").items()} if quals else {}
    sexes = {q: SEXE.get((w.qids_de(e, "P21") or [""])[0], "") for q, e in ents.items() if "missing" not in e}
    for q, s in sexes.items():
        if personnes[q].sexe != s:
            Personne.objects.filter(pk=personnes[q].pk).update(sexe=s)
    sexes |= dict(Militaire.objects.values_list("wikidata_id", "sexe"))

    LienPersonne.objects.filter(source="wikidata", de_id__in=list(personnes)).delete()
    LienPersonne.objects.filter(source="wikidata", vers_id__in=list(personnes), militaire__isnull=True).delete()
    nouveaux = []
    for q, e in ents.items():
        if "missing" in e:
            continue
        for prop in props:
            for v, quals_ in w.declarations(e, prop):
                cible = v.get("id") if isinstance(v, dict) else None
                if not cible or cible not in connus or cible == q:
                    continue
                precis = [labels.get(x["id"], "") for x in quals_.get("P1039" if prop in FAMILLE_WD else "P2868", [])
                          if isinstance(x, dict)]
                precis = precis[0] if precis and precis[0] else ""
                if prop in FAMILLE_WD:
                    nature = FAMILLE_WD[prop]
                    if nature == "enfant":  # q parent de cible
                        de, vers, nature, lib = q, cible, "parent", _genre(("père", "mère"), sexes.get(q, ""))
                    elif nature == "parent":
                        de, vers, lib = cible, q, _genre(("père", "mère"), sexes.get(cible, ""))
                    else:  # la cible est <libellé> de q
                        de, vers, lib = cible, q, precis or _genre(LIB_FAMILLE[prop], sexes.get(cible, ""))
                else:
                    nature = LienPersonne.Nature.PROFESSIONNEL
                    if PRO_WD[prop]:
                        de, vers, lib = cible, q, PRO_WD[prop]
                    else:
                        de, vers, lib = q, cible, precis or "personne liée"
                nouveaux.append(LienPersonne(de_id=de, de_nom=noms.get(de, de)[:255], vers_id=vers,
                                             vers_nom=noms.get(vers, vers)[:255], nature=nature, libelle=lib[:255],
                                             source="wikidata"))
    LienPersonne.objects.bulk_create(nouveaux, ignore_conflicts=True)
    journal(f"Wikidata : {len(nouveaux)} lien(s) entre {len(personnes)} personnes de la base")
    return len(nouveaux)


# --------------------------------------------------------------------------- orchestration

def completer_fiche(militaire, ent=None, html=None, journal=print):
    """Type de décès, descendance et liens tirés de l'article, pour un militaire."""
    ent = ent or w.entites([militaire.wikidata_id]).get(militaire.wikidata_id)
    titre = militaire.wikipedia_titre or (w.titre_frwiki(ent) if ent else "")
    if html is None and titre:
        _, _, html = w.page_rendue(titre)
    refs = (w.qids_de(ent, "P1196") + w.qids_de(ent, "P509")) if ent else []
    labels = {q: w.libelle(e) for q, e in w.entites(refs, props="labels").items()} if refs else {}

    champs = ["descendance", "fiche_maj", "sexe"]
    if ent:
        militaire.sexe = SEXE.get((w.qids_de(ent, "P21") or [""])[0], "")
    if not militaire.deces_manuel:
        militaire.type_deces, militaire.cause_deces, militaire.deces_justification = classer_deces(
            militaire, ent, html, labels, journal)
        champs += ["type_deces", "cause_deces", "deces_justification"]
    militaire.descendance = extraire_descendance(html) if html else {}

    # Liens de la section familiale
    LienPersonne.objects.filter(source="wikipedia", militaire=militaire).delete()
    nb = 0
    if militaire.descendance:
        qid_de = w.titres_vers_qids(titres_de(militaire.descendance))
        ents = w.entites(set(qid_de.values())) if qid_de else {}
        humains = {q: w.libelle(e) for q, e in ents.items() if "missing" not in e and w.Q_HUMAIN in w.qids_de(e, "P31")}
        sexes = {q: SEXE.get((w.qids_de(ents[q], "P21") or [""])[0], "") for q in humains}
        liens = liens_descendance(militaire, militaire.descendance, qid_de, humains, sexes)
        faux = filiations_contradictoires(liens, ents)
        for l in faux:
            journal(f"[{militaire.nom}] filiation écartée (contredite par Wikidata) : {l.de_nom} parent de {l.vers_nom}")
        liens = [l for l in liens if l not in faux]
        LienPersonne.objects.bulk_create(liens, ignore_conflicts=True)
        nb = len(liens)
        # Liens des segments vers les QID (pour l'affichage : fiche locale si la personne est connue)
        militaire.descendance["qids"] = {t: q for t, q in qid_de.items() if q in humains}
    militaire.fiche_maj = timezone.now()
    militaire.save(update_fields=champs)
    gens = generations(militaire.descendance)
    journal(f"[{militaire.nom}] décès : {militaire.get_type_deces_display() or '—'}"
            + (f" ({militaire.cause_deces})" if militaire.cause_deces else "")
            + (f" ; descendance « {militaire.descendance['section']} »" if militaire.descendance else " ; pas de section familiale")
            + (" : " + ", ".join(f"{n} à la génération {g}" for g, n in gens.items()) if gens else "")
            + f" ; {nb} lien(s) tiré(s) de l'article")
