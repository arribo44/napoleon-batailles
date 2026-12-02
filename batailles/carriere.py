"""Extraction des grades, fonctions, titres et distinctions dans les phrases d'un article Wikipédia.

Deux formes de texte sont reconnues :

1. La prose. Une phrase peut contenir plusieurs nominations, chacune avec sa date :
   « Le 16 juin 1785, Bernadotte est promu caporal, puis sergent le 31 août. »
     -> caporal : 16/06/1785 ; sergent : 31/08/1785
   Règles :
   - une nomination n'est retenue qu'après un verbe déclencheur (promu, nommé, élevé, élu…) ;
     à la voix active (« l'Empereur nomme … Davout au poste de … »), le nom du militaire
     doit figurer entre le verbe et la nomination ;
   - le grade suivi d'un nom propre (« le général de division Dupont ») désigne quelqu'un d'autre ;
   - si le sujet du verbe est un autre personnage (« Charles XIII devint roi… »,
     « Bernadotte, nouvellement élu prince héritier » dans l'article de Davout), on ignore ;
   - date : la première date qui suit la nomination dans la même proposition, sinon la dernière
     qui la précède, sinon la date de la phrase. Les dates sans année (« le 31 août ») prennent
     l'année de la date précédente dans la phrase.

2. Les listes « états de service » : « 29 octobre 1792 : Sous-lieutenant au 5e hussards ».
"""

import datetime
import re
import unicodedata

from .models import Evenement

P = Evenement.Precision

# (expression, libellé normalisé, rang hiérarchique)
GRADES = [
    (r"simple soldat", "simple soldat", 0),
    (r"engagé volontaire", "engagé volontaire", 0),
    (r"caporal[- ]fourrier", "caporal-fourrier", 2),
    (r"caporal", "caporal", 1),
    (r"brigadier[- ]fourrier", "brigadier-fourrier", 2),
    (r"brigadier", "brigadier", 1),
    (r"fourrier", "fourrier", 2),
    (r"sergent[- ]major", "sergent-major", 4),
    (r"sergent", "sergent", 3),
    (r"maréchal des logis[- ]chef", "maréchal des logis-chef", 4),
    (r"maréchal des logis", "maréchal des logis", 3),
    (r"adjudant[- ]sous[- ]officier", "adjudant sous-officier", 5),
    (r"adjudant[- ]major", "adjudant-major", 8),
    (r"sous[- ]lieutenant", "sous-lieutenant", 6),
    (r"lieutenant[- ]colonel", "lieutenant-colonel", 10),
    (r"lieutenant[- ]général", "lieutenant général", 13),
    (r"lieutenant", "lieutenant", 7),
    (r"capitaine de vaisseau", "capitaine de vaisseau", 10),
    (r"capitaine", "capitaine", 8),
    (r"chef de bataillon", "chef de bataillon", 9),
    (r"chef d'escadrons?", "chef d'escadron", 9),
    (r"chef de brigade", "chef de brigade", 10),
    (r"colonel", "colonel", 10),
    (r"général de brigade", "général de brigade", 12),
    (r"général de division", "général de division", 13),
    (r"maréchal de camp", "maréchal de camp", 12),
    (r"maréchal d'Empire", "maréchal d'Empire", 15),
    (r"maréchal de France", "maréchal de France", 15),
    (r"généralissime", "généralissime", 16),
    (r"contre[- ]amiral", "contre-amiral", 12),
    (r"vice[- ]amiral", "vice-amiral", 13),
    (r"amiral", "amiral", 14),
]
RE_GRADE = re.compile(
    r"(?<![\w-])(" + "|".join(g for g, _, _ in sorted(GRADES, key=lambda x: -len(x[0]))) + r")(?![\w-])",
    re.IGNORECASE,
)

_DE = r"(?:du |de la |de l'|des |de |d')"
# Mot d'un complément (« des troupes à cheval », « de la Garde consulaire »), sans mots-outils
_MOT = r"(?:(?!(?:le|la|les|en|et|par|pour|dans|sur|avec|au|aux|qui|que|depuis|où|puis|lors|après|avant|alors|ainsi|il|son|sa|ses|jusqu)\b)[\w'’-]+)"
_COMPLEMENT = _DE + _MOT + r"(?: (?:" + _DE + r"|à )?" + _MOT + r"){0,3}"

RE_TITRE = re.compile(
    r"(?<![\w-])(prince[- ]héritier(?: de (?:Suède|Norvège|[A-ZÉ][\w'-]+))?"
    r"|prince(?:-duc)? (?:de la |de |d'|du )[A-ZÉ][\w'-]+"
    r"|duc (?:de la |de |d'|du )[A-ZÉ][\w'-]+"
    r"|(?:comte|baron) de l'Empire|régent du royaume"
    r"|roi (?:de |d')[A-ZÉ][\w'-]+(?: et (?:de |d')[A-ZÉ][\w'-]+)?|empereur des Français)"
)
RE_FONCTION = re.compile(
    r"(?<![\w-])((?:gouverneur|inspecteur)(?: général)? " + _COMPLEMENT +
    r"|ambassadeur (?:en |à |au |auprès d[eu] )[A-ZÉ][\w'-]+"
    r"|ministre (?:de la |de l'|des |de |du )[A-ZÉ]?[\w'-]+"
    r"|conseiller d'État"
    r"|aide de camp (?:du |de l'|de )[\w'-]+(?: [A-ZÉ][\w'-]+)?"
    r"|chef d'état-major " + _COMPLEMENT +
    r"|colonel général " + _COMPLEMENT +
    r"|(?:commandant|général) en chef " + _COMPLEMENT +
    r"|commandant " + _COMPLEMENT + r")"
)
RE_DISTINCTION = re.compile(
    r"(?<![\w-])((?i:grand[- ]officier|grand[- ]croix|grand[- ]aigle|commandeur|officier|chevalier) "
    r"(?:de la (?i:légion) d'honneur|de Saint-[A-ZÉ][\w'-]+"
    r"|de l'ordre(?: (?:royal |impérial |militaire )*(?:de la |de l'|de |du |des |d')?[A-ZÉ][\w'-]+"
    r"(?: (?:[A-ZÉ][\w'-]+|noir|rouge|blanc|blanche|polaire|militaire|d'or))?)?)"
    r"|(?i:grand[- ]aigle|légionnaire))"
)


def _verbes(motif):
    return re.compile(r"(?<![\w'])(?:" + motif + r")(?![\w])", re.IGNORECASE)


# Voix passive / pronominale : le militaire est le sujet
RE_DECLENCHEUR_GRADE = _verbes(
    r"promue?s?|promotions?|nommée?s?|nomination|élevée?|élévation|épaulettes|grade d[e']|brevet|élue?|"
    r"devient|devint|(?:est|fut) fait|obtient|obtint|reçoit|reçut|passe|passa|accède|accéda|"
    r"confirmée?|bâton de maréchal|dignité d[e']|s'engage|s'engagea|s'enrôle|s'enrôla|engagée?|enrôlée?"
)
RE_DECLENCHEUR_FONCTION = _verbes(
    r"nommée?s?|nomination|désignée?|appelée?|placée? à la tête|chargée? d[eu]|reçoit|reçut|obtient|obtint|"
    r"prend|prit|devient|devint|confiée?|affectée?"
)
RE_DECLENCHEUR_TITRE = _verbes(
    r"devient|devint|reconnaît|reconnut|reconnu|proclamée?|élue?|couronnée?|titre d[e']|"
    r"nommée?|faite?|adoptée?|investie?|vaut|valut|succède|succéda|monte sur|reçoit|reçut"
)
RE_DECLENCHEUR_DISTINCTION = _verbes(r"faite?|nommée?|reçoit|reçut|décorée?|élevée?|promue?|obtient|obtint")
# Voix active : quelqu'un d'autre nomme le militaire (« l'Empereur nomme … Davout au poste de … »)
RE_ACTIF = _verbes(r"nomme|nomma|promeut|promut|promurent|élève|éleva|fait nommer|fit nommer|confère|conféra|confie|confia")
# « Carnot … le promeut général de division » : pronom complément juste avant le verbe actif
RE_PRONOM_COMPLEMENT = re.compile(r"(?:\b(?:le|lui)|\bl')\s*$", re.IGNORECASE)

# Sujet explicite juste avant le verbe : « Charles XIII devint », « Bernadotte, nouvellement élu »
RE_SUJET = re.compile(
    r"([A-ZÉÈ][\w'-]*(?:\s+(?:[A-ZÉÈ][\w'-]*|[IVXL]+|de|d'|von|van))*)\s*(?:,\s*)?"
    r"(?:(?:est|fut|a été|était|sera|se)\s+)?(?:\w+\s+)?$"
)
RE_PRONOM = re.compile(r"\b(il|ce dernier|lui|le marechal|le general|le prince)\b", re.IGNORECASE)
MOTS_NEUTRES = {"le", "la", "les", "l", "en", "de", "puis", "ainsi", "alors", "apres", "il", "elle", "ce", "son", "sa"}

MOIS = {
    "janvier": 1, "février": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
    "août": 8, "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12,
}
RE_MARQUEUR = re.compile(r"⟦(-*[\d-]+)⟧")
RE_DATE_TEXTE = re.compile(
    r"\b(?:(\d{1,2})(?:er)?\s+)?(" + "|".join(MOIS) + r")(?:\s+(1[5-9]\d\d))?\b", re.IGNORECASE
)
RE_ANNEE = re.compile(r"\b(?:en|dès|depuis|vers)\s+(1[5-9]\d\d)\b", re.IGNORECASE)
# Ligne d'états de service : « 29 octobre 1792 : Sous-lieutenant au 5e hussards »
RE_LIGNE_SERVICE = re.compile(
    r"^\s*(?:le\s+)?(?:\d{1,2}(?:er)?\s+)?(?:(?:" + "|".join(MOIS) + r")\s+)?1[5-9]\d\d\s*:\s*(.{3,160})$",
    re.IGNORECASE,
)
RE_DEBUT_FONCTION = re.compile(
    r"^(aide de camp|commandant|général en chef|gouverneur|ministre|ambassadeur|inspecteur|"
    r"chef d'état-major|colonel général|envoyé|conseiller|sénateur|pair de France|député)",
    re.IGNORECASE,
)


def _sans_accents(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def normaliser_grade(libelle):
    """Libellé quelconque -> (grade normalisé, rang) du grade le plus élevé cité, ou (None, None).

    « Adjudant général chef de brigade à l'armée de Sambre et Meuse » -> chef de brigade.
    """
    meilleur = (None, None)
    for m in RE_GRADE.finditer(libelle or ""):
        for motif, lib, rang in GRADES:
            if re.fullmatch(motif, m.group(1), re.IGNORECASE):
                if meilleur[1] is None or rang > meilleur[1]:
                    meilleur = (lib, rang)
                break
    return meilleur


def _masquer(texte, motif):
    return motif.sub(lambda m: " " * len(m.group(0)), texte)


def _dates(phrase, date_phrase):
    """[(position, date, précision)] dans l'ordre, avec héritage de l'année pour les dates partielles."""
    brutes = []  # (pos, annee|None, mois|None, jour|None)
    fins_marqueurs = []
    for m in RE_MARQUEUR.finditer(phrase):
        iso = m.group(1).lstrip("-")
        parties = iso.split("-")
        fins_marqueurs.append(m.end())
        if re.fullmatch(r"\d{4}(-\d\d){0,2}", iso):
            a = int(parties[0])
            mo = int(parties[1]) if len(parties) > 1 else None
            j = int(parties[2]) if len(parties) > 2 else None
            brutes.append((m.start(), a, mo, j))
        elif re.fullmatch(r"\d\d-\d\d", iso):
            brutes.append((m.start(), None, int(parties[0]), int(parties[1])))
    texte = _masquer(phrase, RE_MARQUEUR)
    pris = lambda pos: any(0 <= pos - f <= 1 for f in fins_marqueurs)  # texte affiché d'un <time>
    for m in RE_DATE_TEXTE.finditer(texte):
        if not pris(m.start()):
            brutes.append((m.start(), int(m.group(3)) if m.group(3) else None, MOIS[m.group(2).lower()],
                           int(m.group(1)) if m.group(1) else None))
    for m in RE_ANNEE.finditer(texte):
        if not pris(m.start() + len(m.group(0)) - 4):
            brutes.append((m.start(), int(m.group(1)), None, None))

    resultat, annee = [], date_phrase.year if date_phrase else None
    for pos, a, mo, j in sorted(brutes):
        if a:
            annee = a
        if not annee:
            continue
        try:
            d = datetime.date(annee, mo or 1, j or 1)
        except ValueError:
            continue
        prec = P.JOUR if (mo and j) else P.MOIS if mo else P.ANNEE
        resultat.append((pos, d, prec))
    return resultat


def _sujet_etranger(avant, mots_nom):
    """Vrai si le texte qui précède le verbe se termine par un sujet nommé qui n'est pas le militaire."""
    m = RE_SUJET.search(avant.rstrip() + " ")
    if not m:
        return False
    mots = [w for w in re.split(r"[\s'-]+", _sans_accents(m.group(1))) if w and w not in MOTS_NEUTRES]
    return bool(mots) and not all(w in mots_nom for w in mots)


def _cite_le_militaire(texte, mots_nom):
    t = _sans_accents(texte)
    return any(re.search(rf"\b{re.escape(w)}\b", t) for w in mots_nom if len(w) > 3)


RE_FIN_PROPOSITION = re.compile(r"[,;:]|\s(?:puis|mais)\s")


def _associer_dates(mentions, dates, date_phrase, prec_phrase, texte):
    """mentions : [(début, fin, ...)] -> [(date, précision)] selon la règle du module.

    La date « qui suit » doit rester dans la même proposition (avant une virgule ou un « puis ») :
    « nommé conseiller d'État…, puis désigné le 18 avril… » -> le 18 avril n'est pas pour le conseiller.
    """
    out = []
    for i, (deb, fin, *_rest) in enumerate(mentions):
        suivante = mentions[i + 1][0] if i + 1 < len(mentions) else 10**9
        coupure = RE_FIN_PROPOSITION.search(texte, fin)
        if coupure:
            suivante = min(suivante, coupure.start())
        precedente = mentions[i - 1][1] if i else 0
        apres = [d for d in dates if fin <= d[0] < suivante]
        avant = [d for d in dates if precedente <= d[0] < deb]
        if apres:
            out.append(apres[0][1:])
        elif avant:
            out.append(avant[-1][1:])
        else:
            out.append((date_phrase, prec_phrase))
    return out


def mots_du_nom(*noms):
    mots = set()
    for n in noms:
        mots.update(w for w in re.split(r"[\s'(),-]+", _sans_accents(n or "")) if w)
    return mots


def _declencheur(texte, motif, debut, mots_nom):
    """Dernier verbe déclencheur avant la mention, en tenant compte de la voix active.

    Retourne le match du verbe retenu, ou None si la mention ne concerne pas le militaire.
    """
    passifs = list(motif.finditer(texte[:debut]))
    actifs = list(RE_ACTIF.finditer(texte[:debut]))
    dernier_passif = passifs[-1] if passifs else None
    dernier_actif = actifs[-1] if actifs else None
    if dernier_actif and (not dernier_passif or dernier_actif.start() >= dernier_passif.start()):
        # « l'Empereur nomme … le maréchal Davout au poste de … » : le militaire est le complément,
        # nommé après le verbe ou repris par un pronom juste avant (« Carnot … le promeut … »)
        if _cite_le_militaire(texte[dernier_actif.end():debut], mots_nom) or \
                RE_PRONOM_COMPLEMENT.search(texte[:dernier_actif.start()]):
            return dernier_actif
        return None
    if dernier_passif and not _sujet_etranger(texte[:dernier_passif.start()], mots_nom):
        return dernier_passif
    return None


def _normaliser_distinction(libelle):
    lib = libelle.strip()
    # Sous le Premier Empire, le « grand cordon » de la Légion d'honneur s'appelle « grand aigle »
    lib = re.sub(r"^grand[- ]cordon(?= de la Légion d'honneur)", "grand aigle", lib, flags=re.IGNORECASE)
    if re.fullmatch(r"grand[- ]aigle", lib, re.IGNORECASE):
        return "grand aigle de la Légion d'honneur"
    if lib.lower() == "légionnaire":
        return "légionnaire (Légion d'honneur)"
    return lib


def extraire_nominations(phrase, date_phrase, prec_phrase, mots_nom):
    """[{"type": "grade"|"titre"|"fonction"|"distinction", "libelle", "rang", "date", "precision"}]
    d'une phrase en prose marquée ⟦date⟧."""
    texte = _masquer(phrase, RE_MARQUEUR)
    # Le contenu des parenthèses est une glose : « chef de brigade (colonel) »
    texte_g = re.sub(r"\([^)]*\)", lambda m: " " * len(m.group(0)), texte)
    dates = _dates(phrase, date_phrase)
    resultat = []

    # --- Grades
    mentions = []
    for m in RE_GRADE.finditer(texte_g):
        suite = texte_g[m.end():m.end() + 30]
        if re.match(r"\s+(?:[A-ZÉ][a-zé]|[A-ZÉ]\.)", suite):  # « le général de division Dupont »
            continue
        # « …, le lieutenant en étant le futur général Pouzet » : proposition participiale sur un autre
        if re.match(r"\s+(?:en\s+)?étant\b", suite, re.IGNORECASE):
            continue
        if not _declencheur(texte_g, RE_DECLENCHEUR_GRADE, m.start(), mots_nom):
            continue
        # « … promu au grade de général de division, un avancement que Davout refuse »
        if re.search(r"\brefus|\bdéclin", texte_g[m.end():m.end() + 120], re.IGNORECASE):
            continue
        lib, rang = normaliser_grade(m.group(1))
        if lib:
            mentions.append((m.start(), m.end(), lib, rang))
    for (deb, fin, lib, rang), (d, prec) in zip(mentions, _associer_dates(mentions, dates, date_phrase, prec_phrase, texte_g)):
        resultat.append({"type": "grade", "libelle": lib, "rang": rang, "date": d, "precision": prec})

    # --- Titres, fonctions et distinctions (plus risqué : on exige le militaire ou un pronom comme sujet probable)
    for type_, motif, declencheurs in (("titre", RE_TITRE, RE_DECLENCHEUR_TITRE),
                                       ("fonction", RE_FONCTION, RE_DECLENCHEUR_FONCTION),
                                       ("distinction", RE_DISTINCTION, RE_DECLENCHEUR_DISTINCTION)):
        mentions = []
        for m in motif.finditer(texte_g):
            decl = _declencheur(texte_g, declencheurs, m.start(), mots_nom)
            if not decl:
                continue
            # Proche du verbe, ou d'une mention déjà retenue (« roi de Suède … et roi de Norvège »)
            ancre = max([decl.end()] + [fin for _, fin, _, _ in mentions])
            if decl.re is RE_ACTIF:  # « nomme …, le maréchal Davout au poste de … » : on part du nom
                t = _sans_accents(texte_g)
                noms = [x.end() for w in mots_nom if len(w) > 3
                        for x in re.finditer(rf"\b{re.escape(w)}\b", t[decl.end():m.start()])]
                if noms:
                    ancre = max(ancre, decl.end() + max(noms))
            if m.start() - ancre > 80:
                continue
            # « … de Napoléon comme empereur des Français » : le titre revient à un autre
            avant_titre = texte_g[:m.start()]
            if re.search(r"(?:comme|en tant que)\s*$", avant_titre) and \
                    _sujet_etranger(re.sub(r"\s+(?:comme|en tant que)\s*$", "", avant_titre), mots_nom):
                continue
            # Le titre suivi d'un nom propre désigne quelqu'un d'autre (« le prince héritier, Charles Jean »)
            if type_ == "titre" and re.match(r"\s*,?\s+[A-ZÉ][a-zé]", texte_g[m.end():m.end() + 30]) and \
                    not _cite_le_militaire(texte_g[m.end():m.end() + 30], mots_nom):
                continue
            if decl.re is not RE_ACTIF:
                debut_prop = max(texte_g[:decl.start()].rfind(";"), 0)
                contexte = _sans_accents(texte_g[debut_prop:m.start()])
                if not (RE_PRONOM.search(contexte) or _cite_le_militaire(contexte, mots_nom)):
                    continue
            # « en addition à ses fonctions de commandant … » : fonction déjà exercée, pas une nomination
            if re.search(r"(?:ses fonctions|son poste|sa charge|son commandement|ses attributions) d[e']\s*$", texte_g[:m.start()]):
                continue
            libelle = m.group(1)
            if type_ == "distinction":
                # « grand-officier de la Légion d'honneur … et grand-aigle de l'ordre » : même ordre
                if libelle.endswith("de l'ordre") and mentions:
                    precedent = re.search(r" (de la Légion d'honneur|de l'ordre .+)$", mentions[-1][2])
                    if precedent:
                        libelle = libelle[: -len("de l'ordre")] + precedent.group(1)
                libelle = _normaliser_distinction(libelle)
            if type_ == "titre" and decl.group(0).lower().startswith("couronn"):
                libelle = "couronné " + libelle
            mentions.append((m.start(), m.end(), libelle.strip(), None))
        for (deb, fin, lib, _), (d, prec) in zip(mentions, _associer_dates(mentions, dates, date_phrase, prec_phrase, texte_g)):
            resultat.append({"type": type_, "libelle": lib, "rang": None, "date": d, "precision": prec})
    return resultat


RE_HONNEUR_COURT = re.compile(
    r"(?<![\w-])(?i:(grand[- ]officier|grand[- ]croix|grand[- ]aigle|grand cordon|commandeur|officier|chevalier|légionnaire))(?![\w-])"
)


def honneur_court(court):
    """« Grand officier » (sous l'intitulé Légion d'honneur) -> « grand officier de la Légion d'honneur »."""
    court = court.lower().replace("-", " ")
    if court == "légionnaire":
        return "légionnaire (Légion d'honneur)"
    return _normaliser_distinction(f"{court} de la Légion d'honneur")


def nettoyer_libelle(texte):
    """« Grand-croix de l'ordre du Christ (28 février 1806, Royaume de Portugal) ; » -> « Grand-croix de l'ordre du Christ »."""
    t = re.sub(r"\([^)]*\)?", " ", texte)
    t = re.sub(r"[«»]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"(?:\s*[;,.:]|\s+puis|\s+et)+$", "", t).strip()
    return t


def extraire_honneurs(phrase, date_phrase, prec_phrase):
    """Section « Titres et distinctions » : chaque titre / distinction cité, avec sa date.

    « Légion d'honneur : « Légionnaire » (11 décembre 1803) puis, Grand officier (14 juin 1804) puis,
    Grand aigle de la Légion d'honneur (2 février 1805) » -> trois distinctions datées.
    Ici pas de verbe déclencheur : toute la section concerne le militaire.
    """
    texte = _masquer(phrase, RE_MARQUEUR)
    dates = _dates(phrase, date_phrase)
    legion = "légion d'honneur" in texte.lower()
    mentions = []
    for type_, motif in (("titre", RE_TITRE), ("distinction", RE_DISTINCTION)):
        for m in motif.finditer(texte):
            if not any(a < m.end() and m.start() < b for a, b, _, _ in mentions):
                lib = _normaliser_distinction(m.group(1)) if type_ == "distinction" else m.group(1)
                mentions.append((m.start(), m.end(), lib, type_))
    if legion:  # formes courtes : « Grand officier », « Légionnaire » sous l'intitulé Légion d'honneur
        for m in RE_HONNEUR_COURT.finditer(texte):
            if not any(a < m.end() and m.start() < b for a, b, _, _ in mentions):
                court = m.group(1).lower()
                lib = honneur_court(court)
                mentions.append((m.start(), m.end(), lib, "distinction"))
    mentions.sort()
    return [{"type": t, "libelle": lib, "date": d, "precision": prec}
            for (_, _, lib, t), (d, prec) in zip(mentions, _associer_dates(mentions, dates, date_phrase, prec_phrase, texte))]


def classer_libelle(libelle):
    """Type d'un libellé d'états de service ou de la section « Titres et distinctions »."""
    lib = libelle.strip()
    if RE_TITRE.match(lib) or re.match(r"(prince|duc|comte|baron)\b", lib, re.IGNORECASE):
        return "titre"
    if RE_DEBUT_FONCTION.match(lib):
        return "fonction"
    if normaliser_grade(lib)[0]:
        return "grade"
    if RE_DISTINCTION.search(lib) or re.search(r"\b(ordre|légion d'honneur|médaille|croix)\b", lib, re.IGNORECASE):
        return "distinction"
    return None


def extraire_ligne_service(texte):
    """« 29 octobre 1792 : Sous-lieutenant au 5e hussards » -> {"type", "libelle", "grade"} ou None.

    La date est celle de la phrase (déjà calculée par l'analyse de l'article).
    """
    m = RE_LIGNE_SERVICE.match(texte)
    if not m:
        return None
    libelle = nettoyer_libelle(m.group(1))
    # Libellé trop long : on coupe à la première précision (« Engagé volontaire au régiment de … devenu depuis … »)
    if len(libelle) > 70:
        libelle = re.split(r",| devenu| puis| où| qui", libelle)[0].strip()
    type_ = classer_libelle(libelle)
    if not type_:
        return None
    if type_ == "distinction":
        libelle = _normaliser_distinction(libelle)
    return {"type": type_, "libelle": libelle, "grade": normaliser_grade(libelle)[0] if type_ == "grade" else None}
