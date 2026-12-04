"""Import d'une bataille (infobox Wikipédia + Wikidata) dans la base."""

import datetime
import logging
import re

from django.db import transaction

from . import wikimedia as w
from .models import Bataille, Guerre, Militaire, Participation

log = logging.getLogger(__name__)

SECTION_COMMANDANTS = "commandants"
SECTION_BELLIGERANTS = "belligérants"


def _date_infobox(general):
    dates = general.get("Date", {}).get("dates", [])
    out = []
    for d in dates:
        try:
            out.append(datetime.date.fromisoformat(d[:10]))
        except ValueError:
            pass
    return (out[0], out[-1]) if out else _date_texte(general.get("Date", {}).get("texte", ""))


MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre")
RE_JETON = re.compile(r"\b(1er|\d{4}|\d{1,2}|%s)\b" % "|".join(MOIS), re.I)


def _date_texte(texte):
    """Dates écrites en clair : « 25 septembre 1811 », « du 24 au 31 décembre 1813 », « 30 avril - 2 mai 1811 »,
    « octobre 1796 – 10 janvier 1797 » (mois sans jour : 1er du mois, voir precision_debut_texte)."""
    dates = []  # [jour, mois, année], complétés ensuite par la droite
    for j in RE_JETON.findall(texte):
        j = j.lower()
        if j in MOIS:
            if dates and dates[-1][1] is None:
                dates[-1][1] = MOIS.index(j) + 1
            elif not dates:  # « octobre 1796 – … » : mois sans jour en tête de période
                dates.append([None, MOIS.index(j) + 1, None])
        elif len(j) == 4:
            for d in dates:
                d[2] = d[2] or int(j)
        else:
            dates.append([1 if j == "1er" else int(j), None, None])
    for i in range(len(dates) - 2, -1, -1):  # « du 24 au 31 décembre » : mois repris de la date suivante
        dates[i][1] = dates[i][1] or dates[i + 1][1]
    # Mois sans jour gardé seulement si la période a aussi un jour précis (« octobre 1796 – 10 janvier 1797 ») ;
    # « février 1793 » seul : rien, la date Wikidata (souvent au jour près) prend le relais
    if not any(j for j, _, _ in dates):
        return None, None
    out = []
    for j, m, a in dates:
        try:
            out.append(datetime.date(a, m, j or 1))
        except (TypeError, ValueError):
            pass
    return (out[0], out[-1]) if out else (None, None)


def precision_debut_texte(texte):
    """10 (mois) si la date écrite en clair commence par un mois sans jour (« octobre 1796 – … »), sinon 11 (jour)."""
    premier = RE_JETON.search(texte or "")
    return 10 if premier and premier.group(1).lower() in MOIS else 11


def _camp_par_nationalite(nationalites, qids_par_camp):
    """Index du camp (1…n) dont un belligérant correspond à la nationalité, sinon None."""
    nat = set(nationalites)
    if nat & w.Q_FRANCE:
        nat |= w.Q_FRANCE
    trouves = [i for i, qids in enumerate(qids_par_camp, 1) if nat & qids]
    return trouves[0] if len(trouves) == 1 else None


def _nom_camp(camp):
    """Premier belligérant du camp (« Empire français »)."""
    return (camp.get("belligérants") or "").split("\n")[0].strip()


def _a_pu_combattre(e, d, age_min=14):
    """Vivant et âgé d'au moins `age_min` ans à la date d (dates inconnues : on garde)."""
    naissance, mort = w.date_de(e, "P569"), w.date_de(e, "P570")
    if naissance and d.year - naissance.year < age_min:
        return False
    return not (mort and mort < d)


# Lieux trop vastes pour situer une bataille : pays, régions, étendues d'eau (P31)
Q_LIEUX_VASTES = {"Q6256", "Q3624078", "Q7275", "Q3024240", "Q1620908", "Q82794", "Q10864048", "Q107390", "Q5107",
                  "Q4022", "Q23397", "Q165", "Q9430", "Q1322134", "Q2221906", "Q15642541"}
RE_DISTANCE = re.compile(r"\d+\s*(?:km|kilom[eè]tres?)\b", re.I)


def _sans_accents(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))


def coordonnees_du_lieu(eb, nom, lieu, liens_lieu=()):
    """(lat, lon) du lieu d'une bataille qui n'a pas ses propres coordonnées, ou (None, None).

    Candidats, dans l'ordre : liens de la ligne « Lieu » de l'infobox (`liens_lieu`, titres d'articles), article
    portant le nom du début de cette ligne (« Bamberg »), puis lieu
    Wikidata (P276), retenu seulement s'il est nommé dans le nom ou le lieu de la bataille, dans une langue
    quelconque (« Combat d'Haynau » -> Chojnów, « Haynau » en allemand ; « Bataille d'Eckmühl » -> Munich : écarté).
    Sont écartés les lieux trop vastes (pays, régions, cours d'eau, mers) et le repère d'une distance
    (« À 30 kilomètres au nord-ouest de Gênes » : Gênes écarté)."""
    lieu_brut = lieu
    nom_bataille, lieu = _sans_accents(nom), _sans_accents(lieu or "")
    distance = RE_DISTANCE.search(lieu)
    # Liens du lieu, puis son premier segment comme titre d'article (« Bamberg », « Eckmühl, Bavière, … »)
    titres = list(liens_lieu) + [t for t in [re.split(r"[,(\n]", lieu_brut or "")[0].strip()] if t]
    qid_de = w.titres_vers_qids(set(titres)) if titres else {}
    du_lien = [qid_de[t] for t in titres if t in qid_de]
    candidats = list(dict.fromkeys(du_lien + w.qids_de(eb, "P276")))
    ents = w.entites(set(candidats)) if candidats else {}
    for q in candidats:
        e = ents.get(q) or {}
        lat, lon = w.coordonnees(e)
        if lat is None or Q_LIEUX_VASTES & set(w.qids_de(e, "P31")):
            continue
        noms = {_sans_accents(n) for n in [v["value"] for v in e.get("labels", {}).values()]
                + [a["value"] for als in e.get("aliases", {}).values() for a in als] if n}
        dans_lieu = [lieu.index(n) for n in noms if n in lieu]
        if distance and (min(dans_lieu) > distance.start() if dans_lieu else True):
            continue  # repère d'une distance, ou lieu situé à distance de la bataille
        if q in du_lien or dans_lieu or any(n in nom_bataille for n in noms):
            return lat, lon
    return None, None


RE_PLURIEL = re.compile(r"^(Batailles|Combats|Sièges|Prises|Affaires|Journées)\b")


def _infobox_du_texte(titre, qid, html):
    """Infobox de repli pour un article qui n'en a pas, lue dans son texte (texte_bataille) : seulement si
    Wikidata dit qu'il s'agit d'une bataille (pas d'une « journée » révolutionnaire) et que l'article n'en
    regroupe pas plusieurs (« Sièges de Huningue… »). relier_batailles reliera ensuite les autres militaires cités."""
    if RE_PLURIEL.match(titre) or not (w.Q_BATAILLES & set(w.qids_de(w.entites({qid})[qid], "P31"))):
        raise ValueError("Infobox introuvable")
    from .texte_bataille import infobox_du_texte
    return infobox_du_texte(html)


def importer_bataille(titre, avec_wikidata=True, journal=print, guerre_qid=None, ajouter=True):
    """Importe une bataille. `guerre_qid` (QID Wikidata) impose la guerre de rattachement
    au lieu de celle de l'infobox (souvent « Guerres de la Révolution française » ou une campagne).
    `ajouter` False : seuls les militaires déjà en base sont reliés (batailles d'avant 1792, dont on ne veut
    pas importer tous les acteurs : Washington, Frédéric II…).
    Retourne un rapport :
    {"titre", "qid", "bataille", "effectifs",
     "commandants" / "militaires": {"ajoutes", "existants", "deja_lies": [{"nom", "camp", "camp_nom", "pk", "categorie"}]},
     "non_trouves": [liens de commandants sans élément Wikidata]}
    """
    titre, qid, html, proprietes = w.page_rendue(titre, avec_proprietes=True)
    if w.est_homonymie(html, proprietes):
        choix = w.choisir_homonyme(html)
        if not choix:
            candidats = ", ".join(f"« {t} »" for t in w.liens_homonymie(html)) or "aucun lien"
            raise ValueError(f"{titre} est une page d'homonymie, précisez le titre : {candidats}")
        journal(f"[{titre}] page d'homonymie : « {choix} » retenu (période napoléonienne)")
        titre, qid, html = w.page_rendue(choix)
    if not qid:
        raise ValueError(f"{titre} : pas d'élément Wikidata associé")
    try:
        ib = w.parser_infobox(html)
        journal(f"[{titre}] infobox lue ({len(ib['camps'])} camps) – {qid}")
    except ValueError:
        ib = _infobox_du_texte(titre, qid, html)
        journal(f"[{titre}] pas d'infobox : camps, commandants, forces, pertes et issue lus dans le texte "
                f"({len(ib['camps'])} camps), date, lieu et coordonnées d'après Wikidata – {qid}")

    # --- Résolution des liens de l'infobox en QIDs
    liens = set(ib["guerre_liens"])
    for camp in ib["camps"]:
        for section in (SECTION_COMMANDANTS, SECTION_BELLIGERANTS):
            liens.update(camp.get(section, {}).get("liens", []))
    qid_de = w.titres_vers_qids(liens)

    commandants = {}  # QID -> index du camp
    qids_par_camp = []
    for i, camp in enumerate(ib["camps"], 1):
        for t in camp.get(SECTION_COMMANDANTS, {}).get("liens", []):
            if t in qid_de:
                commandants.setdefault(qid_de[t], i)
        qids_par_camp.append(
            {qid_de[t] for t in camp.get(SECTION_BELLIGERANTS, {}).get("liens", []) if t in qid_de}
            | set(camp.get(SECTION_BELLIGERANTS, {}).get("qids", []))  # infobox lue dans le texte
        )

    participants = w.participants_wikidata(qid) if avec_wikidata else []
    journal(f"[{titre}] {len(commandants)} commandants (infobox), {len(participants)} participants (Wikidata P607)")

    guerre_qid = guerre_qid or next((qid_de[t] for t in ib["guerre_liens"] if t in qid_de), None)
    ents = w.entites({qid, *commandants, *participants, *([guerre_qid] if guerre_qid else [])})

    personnes = {
        q: e for q, e in ents.items()
        if q != qid and w.Q_HUMAIN in w.qids_de(e, "P31")
    }
    if not ajouter:
        en_base = set(Militaire.objects.filter(wikidata_id__in=personnes).values_list("wikidata_id", flat=True))
        personnes = {q: e for q, e in personnes.items() if q in en_base}

    # Libellés des grades, nationalités et lieux de naissance
    refs = set()
    for e in personnes.values():
        for p in ("P410", "P27", "P19"):
            refs.update(w.qids_de(e, p))
    labels = {q: w.libelle(e) for q, e in w.entites(refs, props="labels").items()} if refs else {}

    # --- Écriture en base
    eb = ents[qid]
    date_debut, date_fin = _date_infobox(ib["general"])
    precision_debut = 11
    if date_debut and not ib["general"].get("Date", {}).get("dates"):
        precision_debut = precision_debut_texte(ib["general"].get("Date", {}).get("texte", ""))
        # Mois sans jour dans l'infobox : la date Wikidata du même mois, si elle existe, est plus précise
        precise = w.date_de(eb, "P585") or w.date_de(eb, "P580")
        if precision_debut == 10 and precise and (precise.year, precise.month) == (date_debut.year, date_debut.month):
            date_debut, precision_debut = precise, 11
    date_debut = date_debut or w.date_de(eb, "P585") or w.date_de(eb, "P580")
    date_fin = date_fin or w.date_de(eb, "P582") or date_debut
    lat, lon = w.coordonnees(eb)
    lieu = ib["general"].get("Lieu", {}).get("texte", "")
    if not lieu and (q_lieu := (w.qids_de(eb, "P276") or [None])[0]):
        lieu = w.libelle(w.entites({q_lieu}, props="labels").get(q_lieu, {})) or ""
    if lat is None and ib.get("coordonnees"):  # carte de l'infobox Wikipédia
        lat, lon = ib["coordonnees"]
    approx = lat is None
    if approx:
        lat, lon = coordonnees_du_lieu(eb, titre, lieu, ib["general"].get("Lieu", {}).get("liens", []))
        if lat is not None:
            journal(f"[{titre}] pas de coordonnées : position approximative du lieu Wikidata (P276)")
    # Participants Wikidata hors de leur vie (P607 erroné : un corsaire du XVIe siècle au siège de Calvi
    # de 1794) : écartés. Les commandants de l'infobox sont gardés tels quels.
    if date_debut:
        personnes = {q: e for q, e in personnes.items() if q in commandants or _a_pu_combattre(e, date_debut)}
    try:
        resume = w.resumes([titre]).get(titre, "")
    except Exception as exc:  # le résumé ne doit pas faire échouer l'import : completer_resumes le rattrapera
        journal(f"[{titre}] résumé illisible : {exc}")
        resume = None

    with transaction.atomic():
        guerre = None
        if guerre_qid and guerre_qid in ents:
            ge = ents[guerre_qid]
            guerre, _ = Guerre.objects.update_or_create(
                wikidata_id=guerre_qid,
                defaults={"nom": w.titre_frwiki(ge) or w.libelle(ge), "wikipedia_titre": w.titre_frwiki(ge)},
            )

        # Coordonnées saisies à la main (admin) : conservées
        manuelles = Bataille.objects.filter(wikidata_id=qid, coordonnees_manuelles=True).exists()
        bataille, _ = Bataille.objects.update_or_create(
            wikidata_id=qid,
            defaults={
                "nom": titre,
                "wikipedia_titre": titre,
                "guerre": guerre,
                "date_debut": date_debut,
                "precision_debut": precision_debut,
                "date_fin": date_fin,
                "lieu": lieu,
                **({} if manuelles else {"latitude": lat, "longitude": lon,
                                         "coordonnees_approx": approx and lat is not None}),
                "issue": ib["general"].get("Issue", {}).get("texte", ""),
                **({"resume": resume} if resume is not None else {}),
                "image_url": ib["image"] or w.image_commons(eb, 800),
                "legende_image": ib["legende"],
                "camps": [{k: v["texte"] for k, v in camp.items()} for camp in ib["camps"]],
                "infobox": ib,
            },
        )

        # Pour le rapport : qui existait déjà en base, qui était déjà lié à cette bataille
        existants = set(Militaire.objects.filter(wikidata_id__in=personnes).values_list("wikidata_id", flat=True))
        deja_lies = set(Participation.objects.filter(bataille=bataille).values_list("militaire__wikidata_id", flat=True))
        noms_camps = [_nom_camp(c) for c in bataille.camps]
        rapport = {
            "titre": titre, "qid": qid,
            "commandants": {"ajoutes": [], "existants": [], "deja_lies": []},
            "militaires": {"ajoutes": [], "existants": [], "deja_lies": []},
            "non_trouves": [t for camp in ib["camps"]
                            for t in camp.get(SECTION_COMMANDANTS, {}).get("liens", []) if t not in qid_de],
        }

        # Militaires déjà dotés d'une chronologie : leurs grades (fusion Wikipédia + Wikidata) sont conservés
        avec_chronologie = set(Militaire.objects.filter(wikidata_id__in=personnes, chronologie_maj__isnull=False)
                               .values_list("wikidata_id", flat=True))

        for q, e in personnes.items():
            militaire = enregistrer_militaire(q, e, labels, garder_grades=q in avec_chronologie)
            nat_qids = w.qids_de(e, "P27")
            if q in commandants:
                camp, role, source = commandants[q], Participation.Role.COMMANDANT, Participation.Source.INFOBOX
            else:
                camp = _camp_par_nationalite(nat_qids, qids_par_camp)
                role, source = Participation.Role.PARTICIPANT, Participation.Source.WIKIDATA
            Participation.objects.update_or_create(
                militaire=militaire, bataille=bataille,
                defaults={"camp": camp, "role": role, "source": source},
            )
            groupe = rapport["commandants" if q in commandants else "militaires"]
            etat = "deja_lies" if q in deja_lies else "existants" if q in existants else "ajoutes"
            groupe[etat].append({
                "nom": militaire.nom, "camp": camp, "pk": militaire.pk,
                "camp_nom": noms_camps[camp - 1] if camp and camp <= len(noms_camps) else "",
                "categorie": militaire.get_categorie_display(),
            })

    from .effectifs import remplir_effectifs
    if ib.get("source") != "texte":  # sans infobox, les pertes viennent déjà du texte
        pertes_du_recit(bataille, html)
    rapport["effectifs"] = len(remplir_effectifs(bataille))
    rapport["bataille"] = bataille
    for groupe in ("commandants", "militaires"):
        for etat in rapport[groupe].values():
            etat.sort(key=lambda m: (m["camp"] or 99, m["nom"]))
    return rapport


def pertes_du_recit(bataille, html, enregistrer=True):
    """Morts et blessés cités dans le récit de l'article, pour les camps dont l'infobox n'en donne pas.

    Stockés dans bataille.infobox["pertes_recit"] = {"camps": {"2": ["500 pertes"]}, "phrases": [...]}, que
    effectifs.remplir_effectifs reprend (à vérifier). Renvoie ce dictionnaire (vide si rien trouvé).
    """
    from .effectifs import PERTES_HUMAINES, analyser
    from .texte_bataille import pertes_du_texte
    camps = bataille.camps or []
    sans = [i for i, c in enumerate(camps, 1)
            if not any(r["categorie"] in PERTES_HUMAINES for r in analyser(c.get("pertes", ""), "pertes"))]
    res = {}
    if sans and len(camps) >= 2:
        pertes, phrases = pertes_du_texte(html, [c.get("belligérants", "") for c in camps])
        par_camp = {str(i): pertes[i - 1] for i in sans if pertes[i - 1]}
        if par_camp:
            res = {"camps": par_camp, "phrases": phrases}
    if enregistrer and (res or "pertes_recit" in (bataille.infobox or {})):
        bataille.infobox = {**(bataille.infobox or {}), "pertes_recit": res} if res else \
            {k: v for k, v in bataille.infobox.items() if k != "pertes_recit"}
        bataille.save(update_fields=["infobox"])
    return res


def enregistrer_militaire(q, e, labels, garder_grades=False):
    """Crée ou met à jour le militaire d'après son élément Wikidata.

    garder_grades : militaire déjà doté d'une chronologie, dont les grades (fusion Wikipédia + Wikidata)
    et la catégorie sont conservés. labels : {QID: libellé} des grades (P410), nationalités (P27), lieux (P19).
    """
    grades = list(dict.fromkeys(labels.get(g, g) for g in w.qids_de(e, "P410")))
    nat_qids = w.qids_de(e, "P27")
    naissance = w.qids_de(e, "P19")
    communs = {
        "nom": w.libelle(e),
        "wikipedia_titre": w.titre_frwiki(e),
        "description": w.description(e)[:500],
        "image_url": w.image_commons(e),
    }
    if not garder_grades:
        communs.update({
            "date_naissance": w.date_de(e, "P569"),
            "date_deces": w.date_de(e, "P570"),
            "lieu_naissance": labels.get(naissance[0], "") if naissance else "",
            "nationalites": list(dict.fromkeys(labels.get(n, n) for n in nat_qids)),
            "grades": grades,
            "est_marechal": any("maréchal d'empire" in g.lower() for g in grades),
            "categorie": Militaire.categorie_depuis(grades, est_souverain=w.est_souverain(e)),
        })
    militaire, _ = Militaire.objects.update_or_create(wikidata_id=q, defaults=communs)
    return militaire


# Les 26 maréchaux d'Empire (titres fr.wikipedia ; les redirections sont suivies)
MARECHAUX_EMPIRE = [
    "Louis-Alexandre Berthier", "Joachim Murat", "Bon-Adrien Jeannot de Moncey", "Jean-Baptiste Jourdan",
    "André Masséna", "Pierre Augereau", "Charles XIV Jean", "Jean-de-Dieu Soult", "Guillaume Marie-Anne Brune",
    "Jean Lannes", "Édouard Mortier", "Michel Ney", "Louis-Nicolas Davout", "Jean-Baptiste Bessières",
    "François Christophe Kellermann", "François Joseph Lefebvre", "Catherine-Dominique de Pérignon",
    "Jean Mathieu Philibert Sérurier", "Claude-Victor Perrin", "Étienne Jacques Joseph Alexandre Macdonald",
    "Nicolas-Charles Oudinot", "Auguste Frédéric Louis Viesse de Marmont", "Louis-Gabriel Suchet",
    "Laurent de Gouvion-Saint-Cyr", "Józef Antoni Poniatowski", "Emmanuel de Grouchy",
]


def importer_militaires(ids, journal=print):
    """Ajoute des militaires hors import de bataille (titres Wikipédia ou QID Wikidata).

    Les participations sont reprises de Wikidata (P607 « conflit ») pour les batailles déjà en base ;
    le camp est le camp français de la bataille si le militaire est français.
    Renvoie (ajoutés, déjà présents, non trouvés).
    """
    qids = [i.upper() for i in ids if re.fullmatch(r"[Qq]\d+", i)]
    titres = [i for i in ids if not re.fullmatch(r"[Qq]\d+", i)]
    qid_de = w.titres_vers_qids(titres) if titres else {}
    non_trouves = [t for t in titres if t not in qid_de]
    qids = list(dict.fromkeys(qids + list(qid_de.values())))
    ents = {q: e for q, e in w.entites(qids).items() if "missing" not in e}
    non_trouves += [q for q in qids if q not in ents]
    refs = {r for e in ents.values() for p in ("P410", "P27", "P19") for r in w.qids_de(e, p)}
    labels = {q: w.libelle(e) for q, e in w.entites(refs, props="labels").items()} if refs else {}
    existants = set(Militaire.objects.filter(wikidata_id__in=ents).values_list("wikidata_id", flat=True))
    avec_chronologie = set(Militaire.objects.filter(wikidata_id__in=ents, chronologie_maj__isnull=False)
                           .values_list("wikidata_id", flat=True))
    batailles = {b.wikidata_id: b for b in Bataille.objects.all()}
    ajoutes, deja = [], []
    for q, e in ents.items():
        m = enregistrer_militaire(q, e, labels, garder_grades=q in avec_chronologie)
        francais = bool(set(w.qids_de(e, "P27")) & w.Q_FRANCE)
        liees = []
        for bq in w.qids_de(e, "P607"):
            b = batailles.get(bq)
            if b and not Participation.objects.filter(militaire=m, bataille=b).exists():
                Participation.objects.create(militaire=m, bataille=b, role=Participation.Role.PARTICIPANT,
                                             source=Participation.Source.WIKIDATA,
                                             camp=b.camp_francais if francais else None)
                liees.append(b.nom)
        (deja if q in existants else ajoutes).append(m)
        journal(f"{'déjà en base' if q in existants else 'ajouté'} : {m.nom} ({q}, {m.get_categorie_display()})"
                + (f" — batailles : {', '.join(liees)}" if liees else ""))
    for t in non_trouves:
        journal(f"introuvable : {t}")
    return ajoutes, deja, non_trouves
