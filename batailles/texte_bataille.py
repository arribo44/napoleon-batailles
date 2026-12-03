"""Infobox reconstituée à partir du texte d'un article de bataille qui n'en a pas.

Même forme que wikimedia.parser_infobox (camps : belligérants, commandants, forces en présence, pertes ;
general : Issue), pour que la suite de la chaîne (effectifs, camp français, statistiques) n'y voie pas de
différence. Les phrases d'où vient chaque donnée sont gardées dans « phrases » (traçabilité).

Lecture, par ordre de confiance :
1. Les camps : la phrase « Elle oppose X à Y » (ou « X et N Y »), sinon les sous-sections d'un ordre de
   bataille (« Armée franco-batave », « Armée britannique »), sinon la France face aux autres peuples cités
   dans la première phrase qui en nomme. Un camp est décrit par ses peuples (« Polonais », « prussiennes »…).
2. Les commandants : personnes de chaque moitié de la phrase d'opposition ou de chaque sous-section, puis
   personnes nommées dans le récit avec un grade ou une formule de commandement (« commandée par »,
   « l'armée de », « le général »). Camp : celui de la phrase ou de la section, sinon la nationalité
   (Wikidata P27) quand la France combat, sinon le peuple cité juste avant dans la phrase.
   Une personne liée une fois est reconnue ensuite à son nom seul (Wikipédia ne lie qu'à la première mention).
3. Forces : chiffres de la phrase d'opposition (« 1 300 Polonais (avec 18 canons) ») et totaux d'une
   sous-section (« 6 300 hommes ») seulement : ceux du récit ne décrivent souvent qu'une colonne.
4. Pertes : phrases du récit qui parlent de pertes (« perdent », « tués », « gisaient »), attribuées au peuple
   cité juste avant le chiffre (« 482 Français ») ou au sujet de la phrase (« Ils perdent… »).
5. Issue : « se termine par la victoire des coalisés », « la victoire des Alliés », prise de la ville,
   retraite d'un camp (victoire de l'autre).
Les sections de contexte (Contexte, Origines…) et de fin d'article (Héritage, Notes…) ne sont pas lues :
elles parlent d'autres batailles et d'autres chefs.
"""

import re
from unicodedata import normalize

from bs4 import BeautifulSoup, NavigableString, Tag

from . import wikimedia as w

# Peuples et pays : (motif, belligérant). « franco-batave », « russo-allemande » : les deux.
PEUPLES = [
    (r"fran[cç]\w*|franco\b|républicains?\b|républicaines?\b", "France"),
    (r"vendéen\w*|royalistes?\b|chouans?\b|insurgés?\b", "Vendéens"),
    (r"batave\w*|hollandais\w*|néerlandais\w*", "République batave"),
    (r"prussi\w+|prusse", "Prusse"),
    (r"russ[eo]s?\b|russes?\b|russie|russo\b", "Russie"),
    (r"britanni\w+|anglais\w*|écossais\w*|grande-bretagne|angleterre", "Royaume-Uni"),
    (r"autrichi\w+|autriche|habsbourg|impériaux", "Autriche"),
    (r"polonais\w*|pologne", "Pologne"),
    (r"espagnol\w*|espagne", "Espagne"),
    (r"portugais\w*|portugal", "Portugal"),
    (r"suédois\w*|suède", "Suède"),
    (r"napolitain\w*", "Royaume de Naples"),
    (r"ottoman\w*|turcs?\b", "Empire ottoman"),
    (r"hanovr\w*", "Hanovre"),
    (r"hesse\b|hessois\w*", "Hesse-Cassel"),
    (r"bavarois\w*|bavière", "Bavière"),
    (r"saxon\w*|saxe\b", "Saxe"),
    (r"danois\w*|danemark", "Danemark"),
    (r"coalis\w+|coalition|alli[ée]s?\b|alli[ée]es\b", "Coalition"),
]
GENERIQUE = "Coalition"
# QID Wikidata des États de chaque peuple (nationalité P27 des militaires -> camp), France : wikimedia.Q_FRANCE
QIDS = {
    "France": sorted(w.Q_FRANCE), "République batave": ["Q188553", "Q170072"],
    "Prusse": ["Q27306"], "Russie": ["Q34266"], "Royaume-Uni": ["Q174193", "Q161885", "Q145"],
    "Autriche": ["Q131964", "Q153136", "Q12548"], "Pologne": ["Q172107", "Q874784", "Q36"],
    "Espagne": ["Q29", "Q889833", "Q80702"], "Portugal": ["Q45670", "Q45"], "Suède": ["Q34", "Q215443"],
    "Royaume de Naples": ["Q173065"], "Empire ottoman": ["Q12560"], "Hanovre": ["Q706018", "Q164079"],
    "Hesse-Cassel": ["Q168651", "Q529605"], "Bavière": ["Q256961", "Q154195"], "Saxe": ["Q156199", "Q153015"],
    "Danemark": ["Q62651", "Q756617", "Q35"],
}
# « Les coalisés » : tout État non français
QIDS[GENERIQUE] = sorted({q for p, qs in QIDS.items() if p not in ("France", "République batave") for q in qs})
RE_PEUPLES = [(re.compile(r"(?<!\w)(?:" + m + r")", re.I), nom) for m, nom in PEUPLES]

SECTIONS_IGNOREES = re.compile(r"contexte|prélude|origine|causes|préparatifs|situation|héritage|postérité|mémoire|"
                               r"hommage|commémoration|notes|références|sources|bibliographie|voir aussi|"
                               r"liens externes|articles connexes|sommaire|culture|filmographie", re.I)
# Sections lues pour les pertes et l'issue seulement
SECTIONS_SUITES = re.compile(r"conséquences|suites|bilan|pertes", re.I)

_NOMBRE = r"\d{1,3}(?:[   .]\d{3})+|\d+"
RE_OPPOSE = re.compile(r"\boppos(?:e|a|ait|èrent|ant)\b\s*", re.I)
RE_COUPE_OPPOSE = [re.compile(r",?\s+(?:à|aux)\s+(?=(?:un|une|des|la|le|les|l'|l’|troupes|forces|armées?)\b)", re.I),
                   re.compile(r"\s+et\s+(?=" + _NOMBRE + r"\s)")]
RE_PAR_COMMANDANT = re.compile(r"(?:command[ée]e?s?|dirig[ée]e?s?|men[ée]e?s?)\s+par[^,;]*|sous (?:le commandement|les ordres) d[^,;]*", re.I)
# Juste avant le nom d'une personne : grade, ou formule de commandement
RE_AVANT_CHEF = re.compile(
    r"(?:général|maréchal|amiral|vice-amiral|contre-amiral|colonel|lieutenant-colonel|commandant|"
    r"commandant en chef\s*:|chef de brigade|duc|prince|sir)\s+(?:de (?:brigade|division)\s+)?(?:\w+\s+){0,1}$"
    r"|(?:command[ée]e?s?|dirig[ée]e?s?|men[ée]e?s?)\s+par\s+(?:le |la |l'|l’)?(?:[\w-]+\s+){0,3}$"
    r"|sous (?:le commandement|les ordres) d(?:u|e|es|')\s*(?:[\w-]+\s+){0,3}$"
    r"|(?:arm[ée]e|corps|division|brigade|colonne|aile|détachement|escadre|flotte|troupes|forces)\s+(?:[\w-]+\s+){0,2}"
    r"(?:de|du|d'|d’)\s*(?:général\s+|maréchal\s+)?$", re.I)
RE_CAT_FORCES = r"hommes|soldats|combattants|fantassins|cavaliers|canons|pièces|bouches à feu|navires|vaisseaux|frégates"
RE_PERTES = re.compile(r"\bperd\w*|\bpertes?\b|\btués?\b|\bblessés?\b|\bmorts?\b|gisaient|tombes|prisonniers?|hors de combat", re.I)
RE_MORTS = re.compile(r"gisaient|tombes|enterr|inhum", re.I)
RE_ISSUE = [
    re.compile(r"(?:se (?:termine|solde|conclut|clôt)|s'achève|s’achève) par (?:la |une )?(victoire|défaite) "
               r"(?:\w+ )?(?:des |de la |du |de l'|d')?([\w-]+)", re.I),
    re.compile(r"\b(?:la |une )(victoire|défaite) (?:\w+ )?(des|du|de la|de l'|d')\s*([\w-]+)(?!\s+(?:à|lors|au|en)\b)", re.I),
]
RE_PRISE = re.compile(r"s'empar\w*|s’empar\w*|prenn?\w* la ville|s'emparent|investi\w* la ville|capitul\w*", re.I)
RE_RETRAITE = re.compile(r"battre en retraite|bat en retraite|battent en retraite|se retir\w+|se repli\w+|en déroute|s'enfui\w+", re.I)
RE_PHRASES = re.compile(r"(?<=[.!?…])\s+(?=[«A-ZÉÈÀÂÎÔ0-9])")


def _peuples(texte):
    """[(position, belligérant)] des peuples cités, dans l'ordre."""
    out = []
    for r, nom in RE_PEUPLES:
        out += [(m.start(), nom) for m in r.finditer(texte)]
    return sorted(out)


def _bloc(el):
    """Texte d'un élément et ses liens internes : (texte, [(début, fin, titre)])."""
    morceaux, liens, n = [], [], 0

    def parcourir(x):
        nonlocal n
        for c in x.children:
            if isinstance(c, NavigableString):
                t = str(c)
                morceaux.append(t)
                n += len(t)
            elif isinstance(c, Tag):
                if c.name in ("sup", "style", "script") or "reference" in (c.get("class") or []):
                    continue
                debut = n
                parcourir(c)
                if c.name == "a" and (c.get("href") or "").startswith("/wiki/"):
                    titre = w.unquote(c["href"][6:].split("#")[0]).replace("_", " ")
                    if ":" not in titre.split(" ")[0]:
                        liens.append((debut, n, titre))
    parcourir(el)
    return "".join(morceaux), liens


def _blocs(html):
    """[(section, sous-section, texte, liens)] des paragraphes et listes de l'article, hors bandeaux."""
    soup = BeautifulSoup(html, "html.parser")
    for x in soup.select(".bandeau-container, .bandeau-portail, .navbox, .infobox_v3, .infobox_v2, .homonymie, "
                         "#toc, .toc, .references, .mw-editsection, .thumb, figure, .gallery, .metadata"):
        x.decompose()
    section, sous = "", ""
    out = []
    for el in soup.find_all(["h2", "h3", "h4", "p", "li", "dd"]):
        if el.name == "h2":
            section, sous = el.get_text(" ", strip=True), ""
        elif el.name in ("h3", "h4"):
            sous = el.get_text(" ", strip=True)
        elif el.find_parent(["li", "dd"]) is None or el.name == "p":
            texte, liens = _bloc(el)
            texte = normalize("NFC", texte.replace("\xa0", " ").replace(" ", " "))
            if texte.strip():
                out.append((section, sous, texte, liens))
    return out


def _phrases(texte, liens):
    """Découpe un bloc en phrases, en gardant leurs liens (positions relatives)."""
    out, debut = [], 0
    for m in list(RE_PHRASES.finditer(texte)) + [None]:
        fin = m.start() if m else len(texte)
        out.append((texte[debut:fin], [(a - debut, b - debut, t) for a, b, t in liens if debut <= a < fin]))
        debut = m.end() if m else fin
    return out


class _Camp:
    def __init__(self, peuples):
        self.peuples = list(dict.fromkeys(peuples))
        self.commandants = []   # titres d'articles (liens)
        self.noms_libres = []   # commandants sans lien (« Sir David Baird »)
        self.forces = {}        # catégorie -> (valeur, texte)
        self.pertes = []

    def ajouter_force(self, valeur, mot):
        cat = "canons" if re.match(r"canons|pièces|bouches", mot, re.I) else (
            "navires" if re.match(r"navires|vaisseaux|frégates", mot, re.I) else "hommes")
        if valeur > self.forces.get(cat, (0, ""))[0]:
            self.forces[cat] = (valeur, f"{valeur:,} {cat}".replace(",", " "))


def _entier(t):
    return int(re.sub(r"\D", "", t))


class _Lecture:
    def __init__(self, html):
        self.blocs = _blocs(html)
        self.phrases_sources = {}
        tous = {t for *_, liens in self.blocs for *_, t in liens}
        qid_de = w.titres_vers_qids(tous) if tous else {}
        ents = w.entites(set(qid_de.values())) if qid_de else {}
        # Personnes citées : titre -> (QID, français ?, nom de famille)
        self.personnes = {}
        for t, q in qid_de.items():
            e = ents.get(q) or {}
            if w.Q_HUMAIN in w.qids_de(e, "P31"):
                nom = re.sub(r"\s*\(.*\)$", "", t)
                self.personnes[t] = (q, bool(set(w.qids_de(e, "P27")) & w.Q_FRANCE), nom.split()[-1])
        self.camps = []

    # --- Camps
    def camp_de_peuple(self, peuple):
        for c in self.camps:
            if peuple in c.peuples:
                return c
        if peuple == GENERIQUE:  # « les coalisés » : le camp sans la France
            autres = [c for c in self.camps if "France" not in c.peuples]
            return autres[0] if len(autres) == 1 else None
        if peuple != "France":  # un allié non nommé dans la phrase d'opposition : le camp sans la France
            autres = [c for c in self.camps if "France" not in c.peuples]
            return autres[0] if len(autres) == 1 and any("France" in c.peuples for c in self.camps) else None
        return None

    def camp_francais(self):
        return next((c for c in self.camps if "France" in c.peuples), None)

    def camp_de_personne(self, titre):
        fr = self.camp_francais()
        if not fr or titre not in self.personnes:
            return None
        if self.personnes[titre][1]:
            return fr
        autres = [c for c in self.camps if c is not fr]
        return autres[0] if len(autres) == 1 else None

    def note(self, cle, phrase):
        self.phrases_sources.setdefault(cle, [])
        if phrase.strip() not in self.phrases_sources[cle]:
            self.phrases_sources[cle].append(phrase.strip())

    def lire_opposition(self):
        for section, _, texte, liens in self.blocs:
            if SECTIONS_IGNOREES.search(section):
                continue
            for phrase, pl in _phrases(texte, liens):
                m = RE_OPPOSE.search(phrase)
                if not m:
                    continue
                reste = phrase[m.end():]
                coupe = None
                for r in RE_COUPE_OPPOSE:
                    if (c := r.search(reste)) and (coupe is None or c.start() < coupe.start()):
                        coupe = c
                if not coupe:
                    continue
                moities = [(m.end(), m.end() + coupe.start()), (m.end() + coupe.end(), len(phrase))]
                camps = []
                for a, b in moities:
                    bout = phrase[a:b]
                    sans_chef = RE_PAR_COMMANDANT.sub("", bout)  # « commandés par le lieutenant-colonel français X »
                    peuples = [p for _, p in _peuples(sans_chef)]
                    specifiques = [p for p in peuples if p != GENERIQUE]
                    camp = _Camp(specifiques or peuples)
                    camp.commandants = [t for x, y, t in pl if a <= x < b and t in self.personnes]
                    for n, mot in re.findall(r"(" + _NOMBRE + r")\s+([\w-]+)", bout):
                        if re.match(RE_CAT_FORCES, mot, re.I):
                            camp.ajouter_force(_entier(n), mot)
                        elif _peuples(mot):
                            camp.ajouter_force(_entier(n), "hommes")
                    camps.append(camp)
                if all(c.peuples for c in camps):
                    self.camps = camps
                    self.note("camps", phrase)
                    return True
        return False

    def lire_sections_camps(self):
        """Ordre de bataille en sous-sections, une par camp (« Armée franco-batave »)."""
        par_section = {}
        for section, sous, texte, liens in self.blocs:
            if sous and (peuples := [p for _, p in _peuples(sous)]):
                par_section.setdefault(sous, (peuples, []))[1].append((texte, liens))
        if len(par_section) < 2:
            return False
        for sous, (peuples, blocs) in par_section.items():
            camp = _Camp([p for p in peuples if p != GENERIQUE] or peuples)
            for texte, liens in blocs:
                if re.match(r"\s*(?:général|maréchal|amiral|commandant|chef)", texte, re.I):
                    camp.commandants += [t for *_, t in liens if t in self.personnes]
                    if not liens and (m := re.search(r"(?:command\w*(?: en chef)?|général|amiral)\s*:?\s*(?:sir |le )?"
                                                     r"([A-ZÉ][\w'-]+(?: (?:de |von |van )?[A-ZÉ][\w'-]+){1,3})", texte, re.I)):
                        camp.noms_libres.append(m.group(1))
                    self.note("commandants", texte)
                if m := re.fullmatch(r"\s*(" + _NOMBRE + r")\s+(" + RE_CAT_FORCES + r")\s*\.?\s*", texte, re.I):
                    camp.ajouter_force(_entier(m.group(1)), m.group(2))
                    self.note("forces", f"{sous} : {texte}")
            self.camps.append(camp)
        return True

    def lire_camps_par_defaut(self):
        """La France face aux autres peuples de la première phrase qui en nomme d'autres."""
        for section, _, texte, liens in self.blocs:
            if SECTIONS_IGNOREES.search(section):
                continue
            for phrase, _ in _phrases(texte, liens):
                peuples = [p for _, p in _peuples(RE_PAR_COMMANDANT.sub("", phrase))]
                autres = [p for p in peuples if p != "France"]
                if "France" in peuples and autres:
                    self.camps = [_Camp(["France"]), _Camp([p for p in autres if p != GENERIQUE] or autres)]
                    self.note("camps", phrase)
                    return

    # --- Récit
    def mentions(self, phrase, pl):
        """[(position, titre)] des personnes citées : lien, ou nom de famille d'une personne liée ailleurs."""
        out = [(a, t) for a, _, t in pl if t in self.personnes]
        occupe = [(a, b) for a, b, _ in pl]
        for t, (_, _, nom) in self.personnes.items():
            for m in re.finditer(r"\b" + re.escape(nom) + r"\b", phrase):
                if not any(a <= m.start() < b for a, b in occupe):
                    out.append((m.start(), t))
        return sorted(out)

    def lire_recit(self):
        sujet = None  # camp du dernier peuple cité (« Ils perdent… »)
        for section, _, texte, liens in self.blocs:
            if SECTIONS_IGNOREES.search(section):
                continue
            suites = bool(SECTIONS_SUITES.search(section))
            for phrase, pl in _phrases(texte, liens):
                peuples = [(i, self.camp_de_peuple(p)) for i, p in _peuples(phrase)]
                peuples = [(i, c) for i, c in peuples if c]

                def camp_avant(pos, defaut=sujet):
                    avant = [c for i, c in peuples if i < pos]
                    return avant[-1] if avant else defaut

                if not suites:
                    for pos, t in self.mentions(phrase, pl):
                        if RE_AVANT_CHEF.search(phrase[max(0, pos - 80):pos]):
                            camp = self.camp_de_personne(t) or camp_avant(pos, None)
                            if camp and t not in camp.commandants and not any(t in c.commandants for c in self.camps):
                                camp.commandants.append(t)
                                self.note("commandants", phrase)
                if RE_PERTES.search(phrase):
                    for m in re.finditer(r"(" + _NOMBRE + r")\s+([\w-]+)(?=((?:\s+[\w-]+){0,4}))", phrase):
                        n, mot, suite = m.group(1), m.group(2), m.group(3)
                        if re.fullmatch(r"1[0-9]{3}", n) and int(n) > 1700:  # « 1805 », pas « 1 450 »
                            continue  # une année
                        if (p := _peuples(mot)) and (camp := self.camp_de_peuple(p[0][1])):
                            texte_perte = f"{n} {'morts' if RE_MORTS.search(phrase) else 'pertes'}"
                        elif re.match(r"hommes|soldats", mot, re.I) or RE_PERTES.match(mot):
                            camp = camp_avant(m.start())
                            reste = suite if re.match(r"hommes|soldats", mot, re.I) else f" {mot}{suite}"
                            cat = re.match(r"\s*((?:tués|morts|blessés|prisonniers|disparus|hors de combat)"
                                           r"(?:,?\s*(?:ou|et)\s*(?:tués|morts|blessés|prisonniers|disparus))*)", reste)
                            texte_perte = f"{n} {cat.group(1) if cat and cat.group(1) else 'pertes'}"
                        elif re.match(r"canons|drapeaux", mot, re.I):
                            camp, texte_perte = camp_avant(m.start()), f"{n} {mot}"
                        else:
                            continue
                        if camp and texte_perte not in camp.pertes:
                            camp.pertes.append(texte_perte)
                            self.note("pertes", phrase)
                if peuples:
                    sujet = peuples[-1][1] if len(peuples) == 1 or not RE_PERTES.search(phrase) else peuples[0][1]

    def lire_issue(self):
        candidates = [[], [], [], []]
        for section, _, texte, liens in self.blocs:
            if SECTIONS_IGNOREES.search(section):
                continue
            for phrase, _ in _phrases(texte, liens):
                if m := RE_ISSUE[0].search(phrase):
                    candidates[0].append((f"{m.group(1).capitalize()} des {m.group(2)}" if not _peuples(m.group(2))
                                          else self.issue_de(m.group(1), m.group(2)), phrase))
                for m in RE_ISSUE[1].finditer(phrase):
                    if _peuples(m.group(3)):
                        candidates[1].append((self.issue_de(m.group(1), m.group(3)), phrase))
                if (m := RE_PRISE.search(phrase)) and (av := _peuples(phrase[:m.start()])):
                    if camp := self.camp_de_peuple(av[-1][1]) or self.camp_de_peuple(av[0][1]):
                        candidates[2].append((self.victoire(camp), phrase))
                if (m := RE_RETRAITE.search(phrase)) and (av := _peuples(phrase[:m.start()])):
                    camp = self.camp_de_peuple(av[-1][1])
                    autres = [c for c in self.camps if c is not camp]
                    if camp and len(autres) == 1:
                        candidates[3].append((self.victoire(autres[0]), phrase))
        for liste in candidates:
            if liste:
                self.note("issue", liste[0][1])
                return liste[0][0]
        return ""

    def victoire(self, camp):
        return "Victoire française" if "France" in camp.peuples else "Victoire : " + ", ".join(camp.peuples)

    def issue_de(self, mot, qui):
        camp = self.camp_de_peuple(_peuples(qui)[0][1])
        if camp is None:
            return f"{mot.capitalize()} des {qui}"
        if mot.lower().startswith("défaite"):
            autres = [c for c in self.camps if c is not camp]
            return self.victoire(autres[0]) if len(autres) == 1 else f"Défaite des {qui}"
        return self.victoire(camp)


_N = r"(?:environ |près de |plus de |quelque )?(?P<n>" + _NOMBRE + r")"
_CAT = (r"(?P<cat>(?:tués|morts|blessés|hors de combat)(?:,?\s*(?:ou|et)\s*(?:tués|morts|blessés|disparus))*"
        r"|tués,? blessés(?:,? (?:ou|et) disparus)?)"
        r"(?!,?\s*(?:blessés\s*)?(?:ou|et)\s*(?:faits\s*)?(?:prisonniers|capturés))")  # « tués ou prisonniers » : non
_PEUPLE = r"(?P<peuple>[A-ZÉ]\w+)"
# Formules sûres : le nombre est des pertes humaines, pas un effectif ni des prisonniers
RE_PERTES_RECIT = [
    re.compile(r"(?<!\d)(?<!\d )" + _N + r"\s+(?:hommes\s+|soldats\s+)?" + _CAT + r"\b"),          # « 1 200 tués et blessés »
    re.compile(r"(?<!\d)(?<!\d )" + _N + r"\s+" + _PEUPLE + r"\s+(?:sont|furent|ont été|sont mis|auraient été)\s+"
               r"(?:\w+\s+)?" + _CAT + r"\b"),                                                # « 700 Vendéens sont tués »
    re.compile(r"\bperd(?:ent|it|irent|ent|aient|ait|u|ant)\s+(?:\w+\s+){0,3}?" + _N
               + r"\s+(?:hommes|soldats|tués)(?!\s+(?:faits\s+)?prisonniers)\b", re.I),     # « perdent 700 hommes »
    re.compile(r"\bpertes\s+(?:\w+\s+){0,2}(?:s'élèvent|s’élèvent|se montent|sont estimées|sont)\s+(?:à|de)\s+"
               + _N + r"(?=\s*(?:hommes|soldats|tués|morts|victimes|[.,;]|$))", re.I),           # « les pertes françaises s'élèvent à 2 500 »
]
# Phrases où un chiffre ne dit pas les pertes de ceux qu'il nomme
RE_PERTES_HORS = re.compile(r"inflig|massacr\w* (?:de|des) \d|au total, depuis|pendant (?:la|toute la) (?:guerre|campagne)"
                            r"|maladies?|malades|épidémie|transport|évacu|hôpita|en ajoutant|y compris|au total", re.I)
# Incises (« — dont trois Français — », parenthèses) et coupures entre propositions (« …, tandis que les Russes… »)
RE_INCISE = re.compile(r"\s*(?:—[^—]*—|–[^–]*–|\([^)]*\))|,\s*dont [^,]*(?=,)")
RE_PROPOSITION = re.compile(r";|,?\s+(?:alors que|tandis que|mais|celles? des?|contre)\s+", re.I)


def _portee(cat):
    """Ce que compte une catégorie de pertes : m(orts), b(lessés), d(isparus), p(risonniers)."""
    out = set()
    if re.search(r"tués|morts", cat):
        out.add("m")
    if re.search(r"blessés", cat):
        out.add("b")
    if re.search(r"disparus", cat):
        out.add("d")
    if "hors de combat" in cat:
        out |= {"m", "b"}
    if re.search(r"pertes", cat):
        out |= {"m", "b", "d", "p"}
    return out


def pertes_du_texte(html, belligerants):
    """Pertes citées dans le récit, pour des camps déjà connus (belligérants de l'infobox, un texte par camp).

    -> ([textes de pertes du camp 1], [… du camp 2], …), phrases sources. Un camp dont aucun peuple n'est reconnu
    reste vide.
    """
    lec = _Lecture(html)
    lec.camps = [_Camp([p for _, p in _peuples(b or "")]) for b in belligerants]
    if not any(c.peuples for c in lec.camps):
        return [[] for _ in belligerants], []
    for section, _, texte, liens in lec.blocs:
        if SECTIONS_IGNOREES.search(section):
            continue
        for phrase, _ in _phrases(texte, liens):
            if RE_PERTES_HORS.search(phrase):
                continue
            for prop in RE_PROPOSITION.split(RE_INCISE.sub("", phrase)):
                for r in RE_PERTES_RECIT:
                    for m in r.finditer(prop):
                        # Camp : le peuple nommé juste après le nombre (« 700 Vendéens sont tués »), sinon le dernier
                        # nommé avant dans la proposition
                        apres = _peuples(m.groupdict().get("peuple") or "")
                        avant = _peuples(prop[:m.start("n")])
                        peuple = apres[0][1] if apres else avant[-1][1] if avant else None
                        camp = lec.camp_de_peuple(peuple) if peuple else None
                        if camp is None:
                            continue
                        cat = (m.groupdict().get("cat") or "pertes").lower()
                        # Une seule estimation par camp : un chiffre n'est ajouté que s'il compte d'autres pertes
                        # (« 80 morts » puis « 80 blessés » : oui ; « 500 tués et blessés » puis « 1 000 pertes » : non)
                        n = m.group("n")
                        if _portee(cat) & {x for t in camp.pertes for x in _portee(t)}:
                            continue
                        camp.pertes.append(f"{n} {cat}")
                        lec.note("pertes", phrase)
    return [c.pertes for c in lec.camps], lec.phrases_sources.get("pertes", [])


def infobox_du_texte(html):
    """Infobox au format de wikimedia.parser_infobox, lue dans le texte (camps vides si rien de sûr)."""
    lec = _Lecture(html)
    lec.lire_opposition() or lec.lire_sections_camps() or lec.lire_camps_par_defaut()
    libres = {n for c in lec.camps for n in c.noms_libres}
    if libres:  # « Commandant en chef : Sir David Baird », sans lien : l'article à ce nom, si c'est une personne
        qid_de = w.titres_vers_qids(libres)
        ents = w.entites(set(qid_de.values())) if qid_de else {}
        for c in lec.camps:
            for n in list(c.noms_libres):
                if (q := qid_de.get(n)) and w.Q_HUMAIN in w.qids_de(ents.get(q) or {}, "P31"):
                    c.noms_libres.remove(n)
                    c.commandants.append(n)
                    lec.personnes[n] = (q, bool(set(w.qids_de(ents[q], "P27")) & w.Q_FRANCE), n.split()[-1])
    if lec.camps:
        lec.lire_recit()
    issue = lec.lire_issue() if lec.camps else ""
    # Le camp français d'abord, comme dans la plupart des infobox
    camps = sorted(lec.camps, key=lambda c: "France" not in c.peuples)
    noms = {t: re.sub(r"\s*\(.*\)$", "", t) for c in camps for t in c.commandants}
    return {
        "general": {"Issue": {"texte": issue, "liens": [], "dates": []}} if issue else {},
        "camps": [{cle: val for cle, val in {
            "belligérants": {"texte": "\n".join(c.peuples), "liens": [],
                             "qids": sorted({q for p in c.peuples for q in QIDS.get(p, [])})},
            "commandants": {"texte": "\n".join([noms[t] for t in c.commandants] + c.noms_libres),
                            "liens": c.commandants},
            "forces en présence": {"texte": "\n".join(t for _, t in c.forces.values()), "liens": []},
            "pertes": {"texte": "\n".join(c.pertes), "liens": []},
        }.items() if val["texte"]} for c in camps],
        "image": "", "legende": "", "guerre_liens": [],
        "source": "texte",
        "phrases": lec.phrases_sources,
    }
