"""Construction de la chronologie d'un militaire.

Deux sources combinées :
- Wikidata : événements structurés (grades, fonctions, distinctions, conflits, mariage).
- Article fr.wikipedia : chaque phrase datée du corps de l'article devient un événement « récit ».
  Les dates viennent des balises <time> (modèle {{date}}) ou, à défaut, d'une date écrite en
  toutes lettres (« le 3 mai 1798 », « en 1780 »).
"""

import datetime
import re
from collections import Counter

from bs4 import BeautifulSoup, NavigableString
from django.db import transaction
from django.utils import timezone

from . import wikimedia as w
from .carriere import (RE_HONNEUR_COURT, RE_TITRE, classer_libelle, honneur_court, extraire_honneurs, extraire_ligne_service, extraire_nominations,
                       mots_du_nom, nettoyer_libelle, normaliser_grade)
from .models import Bataille, Evenement, Militaire

E = Evenement.Type
P = Evenement.Precision

# Sections de fin d'article sans intérêt chronologique
SECTIONS_EXCLUES = {
    "notes et références", "notes", "références", "annexes", "bibliographie", "liens externes",
    "articles connexes", "sources", "voir aussi", "ascendance", "armoiries", "hommages",
    "postérité", "iconographie", "filmographie", "dans la culture populaire", "sommaire",
}

MOIS = {
    "janvier": 1, "février": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
    "août": 8, "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12,
}
RE_DATE_TEXTE = re.compile(
    r"\b(?:(\d{1,2})(?:er)?\s+)?(" + "|".join(MOIS) + r")\s+(1[5-9]\d\d)\b", re.IGNORECASE
)
RE_ANNEE = re.compile(r"\b(?:en|En|dès|Dès|depuis|Depuis|vers|Vers|à partir de|À partir de)\s+(1[5-9]\d\d)\b")
RE_MARQUEUR = re.compile(r"⟦([\d-]+)⟧")
RE_LIEN = re.compile(r"⁅(\d+)⁆")
# Fin de phrase : ponctuation puis majuscule (on évite de couper « J.-B. » ou « M. »)
RE_PHRASE = re.compile(r"(?<=[a-zàâçéèêëîïôûùüÿ0-9»)\]][.!?])\s+(?=(?:⁅\d+⁆|⟦[\d-]+⟧)*[«A-ZÀÂÇÉÈÊËÎÏÔÛÙÜ])")


def _iso_vers_date(iso):
    """'1806-10-14' / '1806-10' / '1806' -> (date, précision)."""
    m = re.fullmatch(r"(\d{4})(?:-(\d\d))?(?:-(\d\d))?", iso)
    if not m:
        return None, None
    a, mo, j = int(m.group(1)), m.group(2), m.group(3)
    try:
        if j:
            return datetime.date(a, int(mo), int(j)), P.JOUR
        if mo:
            return datetime.date(a, int(mo), 1), P.MOIS
        return datetime.date(a, 1, 1), P.ANNEE
    except ValueError:
        return None, None


def _dates_texte(phrase):
    """[(position, date, précision)] des dates écrites en toutes lettres."""
    out = []
    for m in RE_DATE_TEXTE.finditer(phrase):
        jour, mois, annee = m.group(1), MOIS[m.group(2).lower()], int(m.group(3))
        try:
            out.append((m.start(), datetime.date(annee, mois, int(jour) if jour else 1), P.JOUR if jour else P.MOIS))
        except ValueError:
            pass
    for m in RE_ANNEE.finditer(phrase):
        out.append((m.start(), datetime.date(int(m.group(1)), 1, 1), P.ANNEE))
    return out


RE_JOUR_MOIS = re.compile(r"\b(\d{1,2})(?:er)?\s+(" + "|".join(MOIS) + r")\b(?!\s+\d{4})", re.IGNORECASE)


def _date_sans_annee(phrase, annee):
    m = RE_JOUR_MOIS.search(phrase)
    if not m:
        return None, None
    try:
        return datetime.date(annee, MOIS[m.group(2).lower()], int(m.group(1))), P.JOUR
    except ValueError:
        return None, None


def premiere_date(phrase_marquee):
    """Date qui apparaît en premier dans la phrase (balise <time> ou texte)."""
    candidats = []
    for m in RE_MARQUEUR.finditer(phrase_marquee):
        d, prec = _iso_vers_date(m.group(1))
        if d:
            candidats.append((m.start(), d, prec))
    candidats += _dates_texte(RE_MARQUEUR.sub(lambda m: " " * len(m.group(0)), phrase_marquee))
    if not candidats:
        return None, None
    _, d, prec = min(candidats, key=lambda c: c[0])
    return d, prec


def _nettoyer(el, liens):
    """Texte de l'élément avec marqueurs : ⟦date⟧ devant chaque <time>, ⁅n⁆ devant chaque lien
    (n = index dans la liste `liens`, complétée au passage avec le titre de l'article lié)."""
    for x in el.select("sup.reference, sup.noprint, span.mw-editsection, style, .reference"):
        x.decompose()
    for t in el.find_all("time"):
        iso = t.get("datetime", "")
        # Dates complètes (1806-10-14) ou partielles sans année (10-09)
        garder = re.fullmatch(r"\d{4}(-\d\d){0,2}|-*\d\d-\d\d", iso)
        t.replace_with(NavigableString(f"⟦{iso}⟧{t.get_text()}" if garder else t.get_text()))
    for a in el.find_all("a", href=True):
        titre = w.titre_depuis_href(a["href"])
        if titre:
            liens.append(titre)
            a.insert_before(NavigableString(f"⁅{len(liens) - 1}⁆"))
    return re.sub(r"\s+", " ", el.get_text()).strip()


def analyser_article(html, avec_non_datees=False):
    """Analyse le corps d'un article.

    Retourne (phrases, mentions) :
      phrases  : [{"date", "precision", "texte", "marque", "section", "liens": [titres]}] — phrases datées
                 (« marque » : la phrase avec ses marqueurs de date ⟦…⟧, pour l'extraction des grades)
      mentions : Counter {titre lié: nombre de phrases (datées ou non) qui le citent}
      non_datees (si avec_non_datees) : phrases sans date mais avec des liens, pour la datation par lien
    """
    soup = BeautifulSoup(html, "html.parser")
    racine = soup.select_one("div.mw-parser-output") or soup
    phrases, vues, mentions, liens, non_datees = [], set(), Counter(), [], []
    h2, h3, exclu, annee_section = "", "", False, None
    for el in racine.find_all(["h2", "h3", "h4", "p", "li"]):
        if el.name in ("h2", "h3", "h4"):
            titre = el.get_text(" ", strip=True)
            if el.name == "h2":
                h2, h3 = titre, ""
                annee_section = None
                exclu = titre.lower().startswith(tuple(SECTIONS_EXCLUES))
            elif el.name == "h3":
                h3 = titre
                annee_section = None
            continue
        if exclu or not h2:  # avant le premier titre = résumé introductif, redondant avec la suite
            continue
        # On ignore l'infobox, les bandeaux, les tables, les listes de navigation et de références
        if el.find_parent(["table", "figure"]) or el.find_parent(
            class_=re.compile(r"infobox|navbox|bandeau|reflist|references|toc|thumb|homonymie|metadata")
        ):
            continue
        if el.name == "li" and el.find_parent(["ol"]):
            continue
        texte = _nettoyer(el, liens)
        for phrase in RE_PHRASE.split(texte):
            propre = RE_LIEN.sub("", RE_MARQUEUR.sub("", phrase)).strip()
            if len(propre) < 25 or propre in vues:
                continue
            vues.add(propre)
            titres = list(dict.fromkeys(liens[int(i)] for i in RE_LIEN.findall(phrase)))
            mentions.update(titres)
            d, prec = premiere_date(RE_LIEN.sub("", phrase))
            if not d and annee_section:
                # « Le Premier consul, rentré le 2 juillet à Paris, nomme … » : année de la dernière phrase datée de la section
                d, prec = _date_sans_annee(RE_MARQUEUR.sub("", RE_LIEN.sub("", phrase)), annee_section)
            infos = {"texte": propre[:1000], "marque": RE_LIEN.sub("", phrase).strip(),
                     "section": h2 + (f" › {h3}" if h3 else ""), "liens": titres}
            if d:
                annee_section = d.year
                phrases.append({"date": d, "precision": prec, **infos})
            elif titres:
                non_datees.append(infos)
    if avec_non_datees:
        return phrases, mentions, non_datees
    return phrases, mentions


def grades_infobox(html):
    """Champ « Grade » de l'infobox d'une personne : « Général de division / Feld-maréchal / … »."""
    soup = BeautifulSoup(html, "html.parser")
    box = soup.select_one("div.infobox_v3, div.infobox_v2, table.infobox_v2, .infobox")
    if box is None:
        return []
    for tr in box.find_all("tr"):
        th, td = tr.find("th"), tr.find("td")
        if th and td and re.match(r"\s*grades?(\s+militaires?)?\s*$", th.get_text(" ", strip=True), re.IGNORECASE):
            for sup in td.select("sup"):
                sup.decompose()
            for br in td.find_all("br"):
                br.replace_with("\n")
            for li in td.find_all("li"):
                li.insert_after("\n")
            lignes = []
            for l in td.get_text().split("\n"):
                l = re.sub(r"\s+", " ", l).strip(" ,;")
                if not l:
                    continue
                if l.startswith("(") and lignes:  # « (à titre posthume) » : précision de la ligne précédente
                    lignes[-1] += " " + l
                else:
                    lignes.append(l)
            return lignes
    return []


def fusionner_grades(article, infobox, wikidata):
    """Liste des grades de la fiche : article (chronologique), puis infobox, puis Wikidata, sans doublon.

    Wikipédia prime : « Maréchal de France (à titre posthume) » (infobox) plutôt que « maréchal de France »
    (Wikidata) ; le « général » générique de Wikidata disparaît s'il y a un grade de général plus précis.
    """
    def cle(g):
        return normaliser_grade(g)[0] or re.sub(r"\s*\(.*\)", "", g).strip().lower()

    vus, resultat = set(), []
    for g in list(article) + list(infobox) + list(wikidata):
        k = cle(g)
        if k and k not in vus:
            vus.add(k)
            resultat.append(g[:1].upper() + g[1:] if g in infobox else g)
    if any(re.search(r"général d|lieutenant général|général en chef", g, re.I) for g in resultat):
        resultat = [g for g in resultat if g.lower() != "général"]
    return resultat


def nom_usage(html):
    """Nom en gras dans le premier paragraphe (« Jean-Baptiste Bernadotte »)."""
    soup = BeautifulSoup(html, "html.parser")
    for p in soup.select("div.mw-parser-output > p"):
        b = p.find("b")
        if b:
            return b.get_text(" ", strip=True)
    return ""


def phrases_datees(html):
    """[(date, précision, phrase, section)] extraites du corps de l'article."""
    return [(p["date"], p["precision"], p["texte"], p["section"]) for p in analyser_article(html)[0]]


def evenements_wikidata(ent, batailles_par_qid):
    """Événements structurés tirés de l'entité Wikidata du militaire."""
    evts = []
    refs = set()
    for prop in ("P410", "P39", "P166", "P607", "P26", "P19", "P20"):
        refs.update(v["id"] for v, _ in w.declarations(ent, prop) if isinstance(v, dict) and "id" in v)
    # Les conflits sans date qualifiée prennent la date de l'entité du conflit
    ents = w.entites(refs, props="labels|claims") if refs else {}
    lib = {q: w.libelle(e) for q, e in ents.items()}

    def premiere_date(quals, *props):
        for p in props:
            for v in quals.get(p, []):
                d, prec = w.parse_temps(v)
                if d:
                    return d, prec
        return None, None

    naissance, prec_n = w.parse_temps((w.valeurs(ent, "P569") or [None])[0])
    if naissance:
        lieu = w.qids_de(ent, "P19")
        evts.append(dict(date=naissance, precision=prec_n, type=E.NAISSANCE,
                         titre="Naissance" + (f" à {lib.get(lieu[0], '')}" if lieu else ""), _qids=lieu[:1]))
    deces, prec_d = w.parse_temps((w.valeurs(ent, "P570") or [None])[0])
    if deces:
        lieu = w.qids_de(ent, "P20")
        evts.append(dict(date=deces, precision=prec_d, type=E.DECES,
                         titre="Décès" + (f" à {lib.get(lieu[0], '')}" if lieu else ""), _qids=lieu[:1]))

    for v, quals in w.declarations(ent, "P410"):
        d, prec = premiere_date(quals, "P585", "P580")
        if d:
            libelle = lib.get(v["id"], v["id"])
            evts.append(dict(date=d, precision=prec, type=E.GRADE, titre=f"Nommé {libelle}",
                             _grade=normaliser_grade(libelle)[0] or libelle))

    for v, quals in w.declarations(ent, "P39"):
        d, prec = premiere_date(quals, "P580", "P585")
        fin, _ = premiere_date(quals, "P582")
        if d:
            evts.append(dict(date=d, precision=prec, date_fin=fin, type=E.FONCTION,
                             titre=lib.get(v["id"], v["id"])[:1].upper() + lib.get(v["id"], v["id"])[1:]))

    for v, quals in w.declarations(ent, "P166"):
        d, prec = premiere_date(quals, "P585", "P580")
        if d:
            libelle = lib.get(v["id"], v["id"])
            grade, _ = normaliser_grade(libelle)
            if grade == "maréchal de France" and 1804 <= d.year <= 1814:
                grade = "maréchal d'Empire"  # sous le Premier Empire, la dignité s'appelle ainsi
            if grade:  # « maréchal d'Empire » est une dignité/grade, pas une décoration
                evts.append(dict(date=d, precision=prec, type=E.GRADE, titre=f"Nommé {grade}", _grade=grade))
            elif RE_TITRE.match(libelle):  # « duc d'Elchingen » : un titre de noblesse, pas une décoration
                evts.append(dict(date=d, precision=prec, type=E.TITRE, titre=libelle[:1].upper() + libelle[1:]))
            else:
                evts.append(dict(date=d, precision=prec, type=E.DISTINCTION, titre=libelle))

    for v, quals in w.declarations(ent, "P607"):
        q = v["id"]
        d, prec = premiere_date(quals, "P585", "P580")
        if not d and q in ents:
            for p in ("P585", "P580"):
                d, prec = w.parse_temps((w.valeurs(ents[q], p) or [None])[0])
                if d:
                    break
        if d:
            evts.append(dict(date=d, precision=prec, type=E.CONFLIT, titre=lib.get(q, q),
                             bataille=batailles_par_qid.get(q)))

    for v, quals in w.declarations(ent, "P26"):
        d, prec = premiere_date(quals, "P580")
        if d:
            evts.append(dict(date=d, precision=prec, type=E.FAMILLE, titre=f"Mariage avec {lib.get(v['id'], v['id'])}", _qids=[v["id"]]))

    for e in evts:
        e["source"] = "wikidata"
    return evts


def _cle(e):
    if e["type"] == E.GRADE:
        return e.get("_grade") or e["titre"].lower()
    t = nettoyer_libelle(e["titre"]).lower().replace("’", "'")
    return re.sub(r"^(promu|nommé|couronné|engagé comme)\s+", "", t).replace("-", " ").strip()


def _fusionner_grades(evts):
    """Dédoublonne la carrière (grades, titres, fonctions, distinctions).

    - Grades : l'article prime sur Wikidata. Quand l'article fournit des grades, un grade Wikidata
      n'est conservé que s'il est daté au jour et absent de l'article (les grades Wikidata sont
      souvent datés à l'année seulement, et parfois inexacts).
    - Fonctions : Wikidata prime (il fournit les dates de début et de fin).
    - Un même grade / titre / fonction / distinction cité plusieurs fois (prose, états de service,
      Wikidata) n'est gardé qu'une fois : la date la plus précise, puis la plus ancienne.
    """
    fonctions_wd = {_cle(e) for e in evts if e["type"] == E.FONCTION and e["source"] == "wikidata"}
    evts = [e for e in evts if not (e["type"] == E.FONCTION and e["source"] == "wikipedia" and _cle(e) in fonctions_wd)]

    grades_article = {_cle(e) for e in evts if e["type"] == E.GRADE and e["source"] == "wikipedia"}
    if grades_article:
        evts = [e for e in evts if not (e["type"] == E.GRADE and e["source"] == "wikidata"
                                        and (e["precision"] < P.JOUR or _cle(e) in grades_article))]

    carriere = (E.GRADE, E.TITRE, E.FONCTION, E.DISTINCTION)
    meilleurs = {}
    for e in evts:
        if e["type"] in carriere:
            k = (e["type"], _cle(e))
            m = meilleurs.get(k)
            if m is None or (-e["precision"], e["date"]) < (-m["precision"], m["date"]):
                meilleurs[k] = e
    gardes = {id(e) for e in meilleurs.values()}
    return [e for e in evts if e["type"] not in carriere or id(e) in gardes]


# Guerres longues que Wikidata date par leur début (« guerre du Caucase » : 1763) : y avoir pris part
# après sa naissance reste possible
GUERRES_LONGUES = ("guerre", "guerres", "révolution", "rébellion", "campagne", "insurrection", "expédition")


def ecarter_avant_naissance(evts, date_naissance):
    """Retire les événements Wikidata impossibles car datés avant la naissance :
    - grade ou fonction mal datés (Katzler « nommé major général » le 12 décembre 181 au lieu de 1813) ;
    - bataille ou siège homonyme (Pasley au « siège de Copenhague » de 1289 au lieu de celui de 1807).
    Les guerres longues, datées par leur début, sont gardées."""
    if not date_naissance:
        return evts

    def impossible(e):
        if e["source"] != "wikidata" or e["date"] >= date_naissance:
            return False
        if e["type"] in (E.GRADE, E.FONCTION):
            return True
        return e["type"] == E.CONFLIT and not e["titre"].lower().startswith(GUERRES_LONGUES)
    return [e for e in evts if not impossible(e)]


def marquer_posthumes(evts, date_deces):
    """Ajoute « (à titre posthume) » aux grades datés après la mort (George Washington, General of the Armies
    en 1976). Une date connue seulement à l'année (stockée au 1er janvier) couvre toute l'année."""
    if not date_deces:
        return
    fin = date_deces.replace(month=12, day=31) if (date_deces.month, date_deces.day) == (1, 1) else date_deces
    for e in evts:
        if e["type"] == E.GRADE and e["date"] > fin and "posthume" not in e["titre"].lower():
            e["titre"] = f"{e['titre']} (à titre posthume)"


def construire_chronologie(militaire, avec_entourage=False, journal=print):
    """(Re)construit la chronologie ; avec_entourage : extrait aussi lieux et personnes."""
    batailles_par_qid = {b.wikidata_id: b for b in Bataille.objects.all()}
    ent = w.entites([militaire.wikidata_id])[militaire.wikidata_id]
    evts = evenements_wikidata(ent, batailles_par_qid)

    titre = militaire.wikipedia_titre or w.titre_frwiki(ent)
    nb_recit = 0
    mentions = Counter()
    usage = ""
    non_datees = []
    grades_ib = []
    ids_grades = w.qids_de(ent, "P410")
    grades_wikidata = [w.libelle(e) for e in w.entites(ids_grades, props="labels").values()] if ids_grades else []
    if titre:
        _, _, html = w.page_rendue(titre)
        phrases, mentions, non_datees = analyser_article(html, avec_non_datees=True)
        grades_ib = grades_infobox(html)
        usage = nom_usage(html)
        mots_nom = mots_du_nom(militaire.nom, titre, usage)
        naissance, deces = militaire.date_naissance, militaire.date_deces
        dans_la_vie = lambda d: not (naissance and d.year < naissance.year) and not (deces and d.year > deces.year)
        TYPES = {"grade": E.GRADE, "titre": E.TITRE, "fonction": E.FONCTION, "distinction": E.DISTINCTION}
        majuscule = lambda t: t[:1].upper() + t[1:]
        for ph in phrases:
            d = ph["date"]
            # On écarte les phrases hors de la vie du personnage (ancêtres, postérité…)
            if not dans_la_vie(d):
                continue
            commun = dict(texte=ph["texte"], section=ph["section"][:255], source="wikipedia", _titres=ph["liens"])
            section = ph["section"].lower()
            section_honneurs = re.search(r"distinction|décoration|honneurs|^titres", section)

            # 1. Ligne d'états de service : « 29 octobre 1792 : Sous-lieutenant au 5e hussards »
            ligne = extraire_ligne_service(ph["texte"])
            if ligne:
                evts.append(dict(date=d, precision=ph["precision"], type=TYPES[ligne["type"]],
                                 titre=majuscule(ligne["libelle"])[:500],
                                 **({"_grade": ligne["grade"]} if ligne["grade"] else {}), **commun))
                continue
            # 2. Section « Titres et distinctions » : chaque distinction / titre cité, sans verbe déclencheur
            #    Ailleurs : nominations dans la prose
            if section_honneurs:
                nominations = extraire_honneurs(ph["marque"], d, ph["precision"])
            else:
                nominations = extraire_nominations(ph["marque"], d, ph["precision"], mots_nom)
            nominations = [n for n in nominations if dans_la_vie(n["date"])]
            if nominations:
                # La phrase devient un ou plusieurs événements (au lieu d'un « récit »)
                for n in nominations:
                    if n["type"] == "grade":
                        verbe = "Engagé comme" if n.get("rang") == 0 else "Promu"
                        evts.append(dict(date=n["date"], precision=n["precision"], type=E.GRADE,
                                         titre=f"{verbe} {n['libelle']}", _grade=n["libelle"], **commun))
                    else:
                        evts.append(dict(date=n["date"], precision=n["precision"], type=TYPES[n["type"]],
                                         titre=majuscule(n["libelle"]), **commun))
            # 3. Section « Titres et distinctions », « Décorations »…
            elif section_honneurs:
                libelle = nettoyer_libelle(ph["texte"])
                if RE_HONNEUR_COURT.fullmatch(libelle):  # « Grand officier (14 juin 1804) puis, »
                    libelle = honneur_court(libelle)
                type_ = classer_libelle(libelle) if len(libelle) < 160 else None
                evts.append(dict(date=d, precision=ph["precision"],
                                 type=E.TITRE if type_ == "titre" else E.DISTINCTION,
                                 titre=majuscule(libelle)[:200], **commun))
            else:
                evts.append(dict(date=d, precision=ph["precision"], type=E.RECIT, titre=ph["texte"][:200], **commun))
                nb_recit += 1
        evts = _fusionner_grades(evts)

    from .corrections_chronologie import appliquer_corrections
    evts = appliquer_corrections(evts, militaire.wikidata_id)
    evts = ecarter_avant_naissance(evts, militaire.date_naissance)
    marquer_posthumes(evts, militaire.date_deces)

    with transaction.atomic():
        militaire.evenements.all().delete()
        objets = []
        for e in evts:
            e.pop("_grade", None)
            grade_fiche = e.pop("_grade_fiche", None)  # libellé court d'un grade au titre corrigé à la main
            liens = {"titres": e.pop("_titres", []), "qids": e.pop("_qids", [])}
            o = Evenement(militaire=militaire, **e)
            o.grade_fiche = grade_fiche
            objets.append((o, liens))
        Evenement.objects.bulk_create(o for o, _ in objets)
        militaire.chronologie_maj = timezone.now()
        # Les événements sont recréés : leurs liens vers lieux et personnes sont perdus jusqu'au
        # prochain passage de l'entourage
        militaire.entourage_maj = None
        # Grades de la fiche : Wikipédia (article + infobox) d'abord, Wikidata en complément
        grades_article = [o.grade_fiche or o.titre.replace("Promu ", "").replace("Engagé comme ", "")
                          for o, _ in sorted(objets, key=lambda x: x[0].date)
                          if o.type == E.GRADE and o.source == "wikipedia"]
        militaire.grades = fusionner_grades(grades_article, grades_ib, grades_wikidata)
        souverain = militaire.categorie == Militaire.Categorie.SOUVERAIN
        militaire.categorie = Militaire.categorie_depuis(militaire.grades, est_souverain=souverain)
        militaire.est_marechal = any("maréchal d'empire" in g.lower() for g in militaire.grades)
        militaire.save(update_fields=["chronologie_maj", "entourage_maj", "grades", "categorie", "est_marechal"])
    from collections import Counter as _C
    par_type = _C(e.type for e, _ in objets if e.source == "wikipedia" and e.type != E.RECIT)
    journal(f"[{militaire.nom}] {sum(1 for e, _ in objets if e.source == 'wikidata')} événements Wikidata, "
            f"{nb_recit} phrases de récit, extraits de l'article : "
            + (", ".join(f"{n} {t}" for t, n in par_type.items()) or "aucun grade/titre/fonction"))
    if avec_entourage:
        # Hors transaction : de nombreux appels réseau, on ne bloque pas la base pendant ce temps
        from .entourage import extraire_entourage
        extraire_entourage(militaire, ent, mentions, objets, nom=usage, non_datees=non_datees, journal=journal)
        # L'entourage recrée la famille sans libellés précis (« sœur cadette », « mère ») : on les remet
        from .fiche import liens_wikidata
        liens_wikidata([militaire], journal=journal)
        militaire.entourage_maj = timezone.now()
        militaire.save(update_fields=["entourage_maj"])
    return len(evts)
