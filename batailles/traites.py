"""Traités, paix, armistices et conventions liés à une guerre.

Découverte, pour une guerre de la base :
1. liens de l'article Wikipédia de la guerre ;
2. liens des articles de ses batailles en base (« armistice de Steyr » depuis Hohenlinden) ;
3. Wikidata : éléments dont « fait partie de » (P361) est la guerre.
Un lien est retenu si son élément Wikidata est un traité, un armistice, une paix, une convention ou
une capitulation (nature P31), et s'il est daté de la guerre (à un an près, la paix suit souvent la fin
des combats). Le Concordat ou un traité de réunion de la même époque, sans lien avec la guerre, n'est
donc retenu que s'il est cité par ces articles.

Fiche : Wikidata (nature, date P585, lieu P276 et ses coordonnées, signataires P1891 / participants P710,
image P18), résumé introductif et infobox éventuelle de l'article.
"""

import datetime
import re

from bs4 import BeautifulSoup, Tag

from . import wikimedia as w
from .models import Bataille, Guerre, Traite

RE_NATURE = re.compile(r"traité|armistice|\bpaix\b|convention|capitulation|accord|préliminaires", re.I)
RE_TITRE = re.compile(r"^(Traité|Paix|Armistice|Convention|Capitulation|Préliminaires|Accord)\b")
RE_PAS_UN_TRAITE = re.compile(r"concordat|constitution|loi\b|code\b", re.I)
# Natures d'éléments au titre trompeur : « Convention nationale », « Convention thermidorienne »
RE_NATURE_EXCLUE = re.compile(r"parlement|législature|régime politique|période historique|assemblée", re.I)
MARGE_AVANT = datetime.timedelta(days=90)   # alliances qui forment la coalition
MARGE_APRES = datetime.timedelta(days=366)  # la paix suit souvent la fin des combats
# « Traité de Paris du 9 octobre 1801 » -> « Paris »
RE_LIEU_TITRE = re.compile(r"^(?:Traité|Paix|Armistice|Convention|Capitulation|Préliminaires|Accord)s? (?:de la |de l'|de |d'|du )"
                           r"(.+?)(?: du \d.*| \(.*\))?$")


def _garder_ailleurs(existant, guerre, sources, liens, d):
    """Raison de laisser un traité à l'autre guerre qui l'a déjà, ou "" pour le rattacher à `guerre`.

    Par ordre : guerre choisie à la main ; l'article du traité ne cite que l'une des deux guerres ; l'article de
    l'autre guerre le cite lui-même, ici seulement l'article d'une bataille ; la paix clôt la guerre dont les
    combats sont terminés à sa date (paix d'Amiens : deuxième coalition plutôt que Révolution haïtienne).
    """
    autre = existant.guerre
    if existant.guerre_manuelle:
        return "guerre choisie à la main"
    cite = {g: (g.wikipedia_titre or g.nom) in liens for g in (autre, guerre)}
    if cite[autre] != cite[guerre]:
        return "guerre citée par l'article du traité" if cite[autre] else ""
    direct = {g: _direct(s, g) for g, s in ((autre, existant.sources), (guerre, sources))}
    if direct[autre] != direct[guerre]:
        return "cité par l'article de cette guerre" if direct[autre] else ""
    if d:
        # Part des batailles de chaque guerre livrées après le traité : une paix clôt la guerre dont presque tous
        # les combats sont passés (une bataille mal rattachée ne fausse pas la mesure, contrairement à la dernière date)
        apres = {g: g.batailles.filter(date_debut__gt=d).count() / max(1, g.batailles.exclude(date_debut=None).count())
                 for g in (autre, guerre)}
        if apres[autre] < apres[guerre]:
            return "ses combats sont terminés à la date du traité"
    return ""


def _direct(sources, guerre):
    """Le traité est-il cité par l'article de la guerre elle-même, ou rattaché à elle par Wikidata (P361) ?"""
    article = f"Lien de l'article « {guerre.wikipedia_titre or guerre.nom} »"
    return any(s == article or s.startswith("Wikidata") for s in sources or [])


def _liens_article(titre):
    _, _, html = w.page_rendue(titre)
    soup = BeautifulSoup(html, "html.parser")
    for x in soup.select(".navbox, .bandeau-portail, .references, .reference"):
        x.decompose()
    titres = []
    for a in soup.find_all("a", href=True):
        t = w.titre_depuis_href(a["href"])
        if t and t not in titres:
            titres.append(t)
    return titres, html


def _periode(guerre_ent, batailles):
    debut = w.date_de(guerre_ent, "P580") if guerre_ent else None
    fin = w.date_de(guerre_ent, "P582") if guerre_ent else None
    dates = [d for b in batailles for d in (b.date_debut, b.date_fin) if d]
    debut = debut or (min(dates) if dates else None)
    fin = fin or (max(dates) if dates else None)
    return debut, fin


def _date(ent):
    for p in ("P585", "P580", "P571", "P577"):
        for v in w.valeurs(ent, p):
            d, prec = w.parse_temps(v)
            if d:
                return d, prec
    return None, None


def resume_article(html):
    """Paragraphes avant le premier titre (texte brut, sans appels de notes)."""
    soup = BeautifulSoup(html, "html.parser")
    racine = soup.select_one("div.mw-parser-output") or soup
    paragraphes = []
    for el in racine.children:
        if not isinstance(el, Tag):
            continue
        if el.name in ("h2", "h3") or "mw-heading" in (el.get("class") or []):
            break
        if el.name == "p":
            for x in el.select("sup.reference, style, .noprint"):
                x.decompose()
            texte = re.sub(r"\s+", " ", el.get_text()).strip()
            if texte:
                paragraphes.append(texte)
    return "\n\n".join(paragraphes)


def infobox_article(html):
    """Lignes « libellé : valeur » de l'infobox (modèle « Infobox Traité »), s'il y en a une."""
    soup = BeautifulSoup(html, "html.parser")
    box = soup.select_one("div.infobox_v3, div.infobox_v2, table.infobox_v2, table.infobox")
    if box is None:
        return {}
    lignes = {}
    for tr in box.find_all("tr"):
        th, td = tr.find("th"), tr.find("td")
        if th and td:
            for x in td.select("sup.reference"):
                x.decompose()
            cle = th.get_text(" ", strip=True)
            valeur = "\n".join(l.strip() for l in td.get_text("\n").split("\n") if l.strip())
            if cle and valeur:
                lignes[cle] = valeur
    return lignes


def importer_traites_guerre(guerre, journal=print):
    """Trouve et enregistre les traités d'une guerre. Renvoie la liste des Traite."""
    batailles = list(guerre.batailles.all())
    guerre_ent = w.entites([guerre.wikidata_id]).get(guerre.wikidata_id) if guerre.wikidata_id else None
    debut, fin = _periode(guerre_ent, batailles)
    journal(f"[{guerre.nom}] période {debut} – {fin}")

    # 1-2. Liens des articles de la guerre et de ses batailles
    cites_par = {}  # titre lié -> [articles qui le citent]
    articles = [guerre.wikipedia_titre or guerre.nom] + [b.wikipedia_titre for b in batailles]
    for art in filter(None, articles):
        try:
            titres, _ = _liens_article(art)
        except Exception as exc:
            journal(f"  article {art} illisible : {exc}")
            continue
        for t in titres:
            cites_par.setdefault(t, []).append(art)
    # On ne résout que les liens qui ressemblent à un acte diplomatique (titre), le reste est trop coûteux,
    # plus ceux que Wikidata rattache à la guerre (P361)
    candidats = {t for t in cites_par if RE_TITRE.match(t)}
    qid_de = w.titres_vers_qids(candidats) if candidats else {}
    qids = {q: [f"Lien de l'article « {a} »" for a in cites_par[t]] for t, q in qid_de.items()}
    if guerre.wikidata_id:
        requete = f"SELECT DISTINCT ?t WHERE {{ ?t wdt:P361 wd:{guerre.wikidata_id} . }}"
        data = w.sparql(requete)
        for b in data["results"]["bindings"]:
            q = b["t"]["value"].rsplit("/", 1)[-1]
            qids.setdefault(q, []).append("Wikidata : fait partie de (P361) la guerre")

    ents = {q: e for q, e in w.entites(qids).items() if "missing" not in e}
    refs = {r for e in ents.values() for p in ("P31", "P276", "P1891", "P710") for r in w.qids_de(e, p)}
    ents_refs = w.entites(refs, props="claims|labels") if refs else {}
    lib = {q: w.libelle(e) for q, e in ents_refs.items()}

    retenus, ecartes = [], []
    for q, e in ents.items():
        natures = [lib.get(n, n) for n in w.qids_de(e, "P31")]
        nom = w.libelle(e)
        if not any(RE_NATURE.search(n) for n in natures) and not RE_TITRE.match(w.titre_frwiki(e) or nom):
            ecartes.append(nom)  # bataille, campagne… (P361 de la guerre)
            continue
        if RE_PAS_UN_TRAITE.search(nom) or any(RE_PAS_UN_TRAITE.search(n) or RE_NATURE_EXCLUE.search(n) for n in natures):
            journal(f"  écarté : {nom}")
            continue
        d, prec = _date(e)
        if d is None:
            journal(f"  écarté (sans date : notion générale plutôt qu'un acte) : {nom}")
            continue
        if debut and fin and not (debut - MARGE_AVANT <= d <= fin + MARGE_APRES):
            journal(f"  écarté (daté du {d}, hors de la guerre) : {nom}")
            continue
        retenus.append((q, e, natures, d, prec))

    journal(f"  {len(ecartes)} élément(s) liés qui ne sont pas des traités (batailles, campagnes…) écartés")
    # Lieu déduit du titre quand Wikidata n'en donne pas : « Traité de Badajoz » -> Badajoz
    noms_lieux = {}
    for q, e, *_ in retenus:
        m = RE_LIEU_TITRE.match(w.titre_frwiki(e) or "")
        if m and not w.qids_de(e, "P276") and w.coordonnees(e)[0] is None:
            noms_lieux[q] = m.group(1)
    lieux_titres = w.titres_vers_qids(set(noms_lieux.values())) if noms_lieux else {}
    ents_lieux = w.entites(set(lieux_titres.values())) if lieux_titres else {}

    traites = []
    batailles_par_titre = {b.wikipedia_titre: b for b in Bataille.objects.exclude(wikipedia_titre="")}
    for q, e, natures, d, prec in retenus:
        titre = w.titre_frwiki(e)
        html, resume, infobox, liens = "", "", {}, []
        if titre:
            try:
                liens, html = _liens_article(titre)
                resume, infobox = resume_article(html), infobox_article(html)
            except Exception as exc:
                journal(f"  article {titre} illisible : {exc}")
        lieux = w.qids_de(e, "P276")
        lat, lon = w.coordonnees(e)
        if lat is None and lieux and lieux[0] in ents_refs:
            lat, lon = w.coordonnees(ents_refs[lieux[0]])
        nom_lieu = ", ".join(lib.get(l, l) for l in lieux)
        lq = lieux_titres.get(noms_lieux.get(q))
        if not nom_lieu and lq in ents_lieux:  # déduit du titre
            nom_lieu = w.libelle(ents_lieux[lq])
            lat, lon = w.coordonnees(ents_lieux[lq])
        parties = [{"nom": lib.get(p, p), "qid": p} for prop in ("P1891", "P710") for p in w.qids_de(e, prop)]
        existant = Traite.objects.filter(wikidata_id=q).exclude(guerre=guerre).exclude(guerre=None).first()
        if existant and (garder := _garder_ailleurs(existant, guerre, qids[q], liens, d)):
            journal(f"  laissé dans « {existant.guerre} » ({garder}) : {existant.nom}")
            continue
        t, _ = Traite.objects.update_or_create(wikidata_id=q, defaults={
            "nom": w.libelle(e)[:1].upper() + w.libelle(e)[1:],
            "wikipedia_titre": titre,
            "type_traite": ", ".join(natures)[:255],
            "date": d, "precision": prec or 11,
            "lieu": nom_lieu[:255],
            "latitude": lat, "longitude": lon,
            "image_url": w.image_commons(e, 600),
            "resume": resume,
            "parties": list({p["qid"]: p for p in parties}.values()),
            "infobox": infobox,
            "sources": qids[q],
            "guerre": guerre,
        })
        # Batailles : citées par l'article du traité, ou dont l'article cite le traité
        liees = {batailles_par_titre[x] for x in liens if x in batailles_par_titre}
        citant = {a for tt, arts in cites_par.items() if qid_de.get(tt) == q for a in arts}
        liees |= {b for b in batailles if b.wikipedia_titre in citant}
        t.batailles.set(liees)
        traites.append(t)
        journal(f"  {t.nom} ({t.date or 'date inconnue'}, {t.lieu or 'lieu inconnu'}) — {t.type_traite}"
                + (f" — batailles : {', '.join(b.nom for b in liees)}" if liees else ""))
    # Traités de cette guerre qui ne sont plus retenus (critères resserrés)
    anciens = guerre.traites.exclude(pk__in=[t.pk for t in traites]).exclude(guerre_manuelle=True)
    for t in anciens:
        journal(f"  retiré : {t.nom}")
    anciens.delete()
    journal(f"[{guerre.nom}] {len(traites)} traité(s)")
    return traites


def trouver_guerre(terme):
    """Guerre de la base par pk, QID ou nom (insensible à la casse)."""
    if terme.isdigit():
        return Guerre.objects.filter(pk=int(terme)).first()
    if re.fullmatch(r"[Qq]\d+", terme):
        return Guerre.objects.filter(wikidata_id=terme.upper()).first()
    return Guerre.objects.filter(nom__iexact=terme).first() or Guerre.objects.filter(nom__icontains=terme).first()
