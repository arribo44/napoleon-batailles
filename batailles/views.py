import re
from datetime import datetime

from django.db.models import Count, F, Min, Q
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .couleurs import couleur_guerre
from .nationalites import pays_de
from .noms import cle_tri, simplifier
from .models import Bataille, Guerre, LienPersonne, LieuMilitaire, Militaire, Participation, Personne, Relation, Traite


# La liste des batailles et les statistiques portent sur les guerres de la Révolution et de l'Empire : les batailles d'avant 1792
# (carrière ancienne des vétérans : guerre de Sept Ans, d'indépendance américaine…) n'y entrent pas.
ANNEE_DEBUT_STATS = 1792


def _point(b, **extra):
    return {
        "nom": b.nom,
        "url": b.get_absolute_url(),
        "lat": b.latitude,
        "lon": b.longitude,
        "date": b.date_debut.strftime("%d/%m/%Y") if b.date_debut else "",
        **({"approx": True} if b.coordonnees_approx else {}),
        **extra,
    }


def accueil(request):
    """Page d'accueil : présentation du site, de ses fiches, du réseau et des statistiques."""
    # Anciens liens vers la liste des batailles filtrée (/?guerre=…) : redirigés vers la liste
    if "guerre" in request.GET:
        return redirect(f"{reverse('batailles')}?{request.GET.urlencode()}")
    SOUV, MAR = Militaire.Categorie.SOUVERAIN, Militaire.Categorie.MARECHAL
    return render(request, "batailles/accueil.html", {
        "nb_batailles": Bataille.objects.exclude(date_debut__year__lt=ANNEE_DEBUT_STATS).count(),
        "nb_traites": Traite.objects.count(),
        "nb_militaires": Militaire.objects.exclude(categorie=SOUV).count(),
        "nb_marechaux": Militaire.objects.filter(categorie=MAR).count(),
        "nb_souverains": Militaire.objects.filter(categorie=SOUV).count(),
        "nb_guerres": Guerre.objects.filter(batailles__date_debut__year__gte=ANNEE_DEBUT_STATS).distinct().count(),
    })


def liste_batailles(request):
    # Ordre chronologique explicite : Django ignore Meta.ordering dans les requêtes avec agrégat (Count)
    batailles = (Bataille.objects.select_related("guerre").annotate(nb=Count("participations"))
                 .order_by(F("date_debut").asc(nulls_last=True), "nom"))
    # Batailles d'avant 1792 (citées par les vétérans de l'Ancien Régime) : seulement sur demande
    anciennes = Q(date_debut__year__lt=ANNEE_DEBUT_STATS)
    # Filtre par guerre : pk, « aucune » pour les batailles sans guerre, « anciennes » pour celles d'avant 1792
    guerre = request.GET.get("guerre", "")
    if guerre == "anciennes":
        batailles = batailles.filter(anciennes)
    else:
        batailles = batailles.exclude(anciennes)
        if guerre == "aucune":
            batailles = batailles.filter(guerre__isnull=True)
        elif guerre.isdigit():
            batailles = batailles.filter(guerre_id=int(guerre))
        else:
            guerre = ""
    # Recherche dans le nom et le lieu, sans tenir compte des accents ni des majuscules (« eylau », « Lutzen »),
    # parmi les batailles de la guerre choisie ; propositions de complétion : leurs noms
    batailles = list(batailles)
    suggestions = sorted({b.nom for b in batailles}, key=simplifier)
    q = request.GET.get("q", "").strip()
    if q:
        cherche = simplifier(q)
        batailles = [b for b in batailles if cherche in simplifier(b.nom) or cherche in simplifier(b.lieu)]
    # Guerres du menu, dans l'ordre chronologique de leur première bataille
    guerres = _guerres_filtre(depuis=ANNEE_DEBUT_STATS)
    points = [_point(b, nb=b.nb, guerre=str(b.guerre or ""), **couleur_guerre(b.guerre))
              for b in batailles if b.a_coordonnees]
    return render(request, "batailles/batailles.html", {
        "batailles": batailles,
        "points": points,
        "q": q,
        "suggestions": suggestions,
        "nb_militaires": Militaire.objects.count(),
        "guerres": guerres,
        "guerre": guerre,
        "nb_sans_guerre": Bataille.objects.filter(guerre__isnull=True).exclude(anciennes).count(),
        "nb_anciennes": Bataille.objects.filter(anciennes).count(),
    })


def _date_traite(t):
    if not t.date:
        return ""
    return t.date.strftime({9: "%Y", 10: "%m/%Y"}.get(t.precision, "%d/%m/%Y"))


def _point_traite(t):
    return {"nom": t.nom, "url": t.get_absolute_url(), "lat": t.latitude, "lon": t.longitude,
            "date": _date_traite(t), "role": t.type_traite,
            "guerre": str(t.guerre or ""), **couleur_guerre(t.guerre)}


def traites(request):
    """Traités, paix, armistices et conventions, par guerre, dans l'ordre chronologique."""
    tous = list(Traite.objects.select_related("guerre").prefetch_related("batailles")
                .order_by(F("date").asc(nulls_last=True), "nom"))
    # Propositions de complétion : noms, lieux et types d'actes
    suggestions = sorted({v for t in tous for v in (t.nom, t.lieu, t.type_traite) if v})
    q = request.GET.get("q", "").strip().lower()
    if q:
        tous = [t for t in tous if q in t.nom.lower() or q in t.lieu.lower() or q in t.type_traite.lower()]
    guerres = {}
    for t in tous:
        guerres.setdefault(t.guerre, []).append(t)
    groupes = sorted(guerres.items(), key=lambda g: min((t.date for t in g[1] if t.date), default=datetime.max.date()))
    return render(request, "batailles/traites.html", {
        "groupes": [{"guerre": g, "traites": ts} for g, ts in groupes],
        "nb": len(tous), "q": q, "suggestions": suggestions,
        "points": [_point_traite(t) for t in tous if t.a_coordonnees],
        "guerres_sans": Guerre.objects.filter(traites__isnull=True),
    })


def traite_detail(request, pk):
    t = get_object_or_404(Traite.objects.select_related("guerre"), pk=pk)
    fiches = {m.wikidata_id: m for m in Militaire.objects.filter(wikidata_id__in=[p["qid"] for p in t.parties])}
    parties = [{**p, "fiche": fiches.get(p["qid"])} for p in t.parties]
    autres = (t.guerre.traites.exclude(pk=t.pk) if t.guerre_id else Traite.objects.none())
    return render(request, "batailles/traite_detail.html", {
        "traite": t, "date_affichee": _date_traite(t), "parties": parties,
        "batailles": t.batailles.order_by("date_debut"),
        "autres": autres.order_by(F("date").asc(nulls_last=True)),
        "points": [_point_traite(t)] if t.a_coordonnees else [],
    })


def bataille_detail(request, pk):
    bataille = get_object_or_404(Bataille.objects.select_related("guerre"), pk=pk)
    parts = bataille.participations.select_related("militaire").order_by("-role", "militaire__nom")
    camps = []
    recit = (bataille.infobox or {}).get("pertes_recit", {})
    for i, camp in enumerate(bataille.camps, 1):
        camps.append({"index": i, "infobox": camp, "participants": [p for p in parts if p.camp == i],
                      "pertes_recit": recit.get("camps", {}).get(str(i), [])})
    indetermines = [p for p in parts if p.camp is None]
    return render(request, "batailles/bataille_detail.html", {
        "bataille": bataille,
        "camps": camps,
        "phrases_pertes": " ‖ ".join((bataille.infobox or {}).get("pertes_recit", {}).get("phrases", [])),
        "indetermines": indetermines,
        "traites": bataille.traites.order_by("date"),
        "points": [_point(bataille)] if bataille.a_coordonnees else [],
    })


SANS_NATIONALITE = "aucune"


def militaires(request, page="militaires"):
    """Liste des militaires, des maréchaux d'Empire ou des souverains (page = "militaires", "marechaux", "souverains").

    Militaires et maréchaux sont rangés par nom de famille puis prénom ; les souverains par nombre de batailles.
    Le filtre de catégorie (sans les maréchaux, qui ont leur page) et celui de nationalité sont propres à la page
    Militaires.
    """
    C = Militaire.Categorie
    # Ancien lien du menu « Maréchaux » (/militaires/?categorie=marechal) : redirigé vers leur page
    if page == "militaires" and request.GET.get("categorie") == C.MARECHAL:
        return redirect("marechaux")
    qs = Militaire.objects.annotate(nb=Count("participations"))
    categorie = nationalite = ""
    q = request.GET.get("q", "").strip()
    nationalites = []
    if page == "souverains":
        qs = qs.filter(categorie=C.SOUVERAIN)
    elif page == "marechaux":
        qs = qs.filter(categorie=C.MARECHAL)
    else:
        qs = qs.exclude(categorie=C.SOUVERAIN)
        categorie = request.GET.get("categorie", "")
        if categorie in (C.GENERAL, C.AUTRE):
            qs = qs.filter(categorie=categorie)
        else:
            categorie = ""
        # Nationalités Wikidata regroupées par pays actuel (une personne peut en avoir plusieurs) :
        # menu avec effectifs, dans la catégorie choisie
        pays_par_pk = {pk: pays_de(liste) for pk, liste in qs.values_list("pk", "nationalites")}
        compte = {}
        for liste in pays_par_pk.values():
            for n in liste or [SANS_NATIONALITE]:
                compte[n] = compte.get(n, 0) + 1
        nationalites = sorted(((n, nb) for n, nb in compte.items() if n != SANS_NATIONALITE), key=lambda x: simplifier(x[0]))
        nb_sans_nationalite = compte.get(SANS_NATIONALITE, 0)
        nationalite = request.GET.get("nationalite", "")
        if nationalite in compte:
            garder = [pk for pk, liste in pays_par_pk.items()
                      if (nationalite in liste if nationalite != SANS_NATIONALITE else not liste)]
            qs = qs.filter(pk__in=garder)
        else:
            nationalite = ""
    # Propositions de complétion : les noms de la liste affichée, avant le filtre texte
    suggestions = sorted(set(qs.values_list("nom", flat=True)), key=cle_tri)
    if q:
        qs = qs.filter(Q(nom__icontains=q) | Q(description__icontains=q))
    if page == "souverains":
        liste = list(qs.order_by("-nb", "nom"))
    else:
        liste = sorted(qs, key=lambda m: cle_tri(m.nom))
    return render(request, "batailles/militaires.html", {
        "suggestions": suggestions,
        "titre": {"souverains": "Souverains", "marechaux": "Maréchaux d'Empire"}.get(page, "Militaires"),
        "page": page,
        "militaires": liste,
        "categories": [(C.GENERAL, C.GENERAL.label), (C.AUTRE, C.AUTRE.label)],
        "categorie": categorie,
        "nationalites": nationalites,  # [(pays, effectif)]
        "nb_sans_nationalite": nb_sans_nationalite if page == "militaires" else 0,
        "sans_nationalite": SANS_NATIONALITE,
        "nationalite": nationalite,
        "q": q,
    })


def militaire_detail(request, pk):
    militaire = get_object_or_404(Militaire, pk=pk)
    parts = (
        militaire.participations.select_related("bataille", "bataille__guerre")
        .order_by("bataille__date_debut")
    )
    points = [
        _point(p.bataille, role=p.get_role_display(), camp=p.camp)
        for p in parts if p.bataille.a_coordonnees
    ]
    evenements = list(militaire.evenements.select_related("bataille").prefetch_related("lieux", "personnes__militaire"))
    chronologie = [
        {
            "date": e.date.isoformat(),
            "precision": e.precision,
            "date_fin": e.date_fin.isoformat() if e.date_fin else None,
            "type": e.type,
            "type_lib": e.get_type_display(),
            "titre": e.titre,
            "texte": e.texte,
            "section": e.section,
            "source": e.source,
            "bataille_url": e.bataille.get_absolute_url() if e.bataille_id else None,
            "date_source": e.date_source,
            "extrait_source": e.extrait_source,
            "personnes": [{"nom": p.nom, "url": p.url, "fiche": bool(p.militaire_id)} for p in e.personnes.all()],
            "lieux": [{"nom": l.nom, "url": l.wikipedia_url} for l in e.lieux.all()],
        }
        for e in evenements
    ]
    entourage = _entourage(militaire, evenements)
    distinctions = list(militaire.distinctions.all())
    rang_ordre = {r: i for i, r in enumerate(["grand-croix", "grand officier", "commandeur", "officier", "chevalier", ""])}
    lieu_deces = (LieuMilitaire.objects.filter(militaire=militaire, type=LieuMilitaire.Type.DECES)
                  .select_related("lieu").first())
    return render(request, "batailles/militaire_detail.html", {
        "lieu_deces": lieu_deces.lieu if lieu_deces else None,
        "decorations": sorted((d for d in distinctions if d.nature == "decoration"),
                              key=lambda d: (d.pays != "France", d.ordre, rang_ordre.get(d.rang, 9))),
        "titres": sorted((d for d in distinctions if d.nature != "decoration"),
                         key=lambda d: (d.date is None, d.date or datetime.min.date(), d.libelle)),
        "hommages": [h for h in militaire.hommages.all() if h.type != "arc"],
        "hommage_arc": next((h for h in militaire.hommages.all() if h.type == "arc"), None),
        "inscriptions_arc": list(militaire.inscriptions_arc.all()),
        "militaire": militaire,
        "participations": parts,
        "points": points,
        "chronologie": chronologie,
        **entourage,
        **_descendance(militaire),
        "autres_liens": _autres_liens(militaire),
    })


NOMS_GENERATIONS = {1: "enfants", 2: "petits-enfants", 3: "arrière-petits-enfants"}


def _nom_generation(g):
    return NOMS_GENERATIONS.get(g, f"{g}ᵉ génération")


def _descendance(militaire):
    """Section familiale de l'article, avec les liens vers les fiches locales quand la personne est connue."""
    from .fiche import generations

    desc = militaire.descendance or {}
    if not desc.get("blocs"):
        return {"descendance": None}
    qids = desc.get("qids", {})
    fiches = {m.wikidata_id: m.get_absolute_url() for m in Militaire.objects.filter(wikidata_id__in=set(qids.values()))}

    def segments(segs):
        for s in segs:
            if "w" in s:
                q = qids.get(s["w"])
                s["url"] = fiches.get(q) or "https://fr.wikipedia.org/wiki/" + s["w"].replace(" ", "_")
                s["local"] = q in fiches
        return segs

    def items(lst):
        for it in lst:
            segments(it["segments"])
            if it.get("generation") and it.get("personne"):
                it["generation_nom"] = _nom_generation(it["generation"])
            items(it.get("enfants", []))

    def blocs(bs):
        for b in bs:
            if b["type"] == "p":
                segments(b["segments"])
            elif b["type"] == "liste":
                items(b["items"])
            elif b["type"] == "cadre":
                segments(b["titre"])
                blocs(b["blocs"])

    blocs(desc["blocs"])
    gens = generations(desc)
    return {"descendance": desc,
            "generations": [{"n": n, "nom": _nom_generation(g)} for g, n in gens.items()]}


def _autres_liens(militaire):
    """Liens de parenté et professionnels autour du militaire (hors filiation, déjà dans « Famille » et « Descendance »)."""
    q = militaire.wikidata_id
    liens = (LienPersonne.objects.filter(Q(de_id=q) | Q(vers_id=q) | Q(militaire=militaire))
             .exclude(nature=LienPersonne.Nature.PARENT).order_by("nature", "de_nom"))
    fiches = {m.wikidata_id: m.get_absolute_url() for m in Militaire.objects.filter(
        wikidata_id__in={x for l in liens for x in (l.de_id, l.vers_id)})}
    out, vus = [], set()
    for l in liens:
        cle = (l.de_id, l.vers_id, l.libelle)
        if cle in vus:
            continue
        vus.add(cle)
        out.append({"lien": l, "de": "d'" if re.match(r"[AEÉÈIOUYH]", l.vers_nom) else "de ", "de_url": fiches.get(l.de_id) or (f"https://www.wikidata.org/wiki/{l.de_id}" if l.de_id.startswith("Q") else ""),
                    "vers_url": fiches.get(l.vers_id) or (f"https://www.wikidata.org/wiki/{l.vers_id}" if l.vers_id.startswith("Q") else "")})
    return out


def _entourage(militaire, evenements):
    """Lieux (carte de vie) et personnes liés au militaire."""
    # Dates des événements qui citent chaque lieu
    dates_par_lieu = {}
    for e in evenements:
        for l in e.lieux.all():
            dates_par_lieu.setdefault(l.pk, []).append(e.date)

    par_lieu = {}
    for lm in militaire.lieux.select_related("lieu"):
        l = lm.lieu
        d = par_lieu.setdefault(l.pk, {"lieu": l, "types": [], "mentions": 0, "via": ""})
        d["types"].append(lm.type)
        d["mentions"] = max(d["mentions"], lm.nb_mentions)
        if lm.via:
            d["via"] = lm.via
    points_vie, territoires = [], []
    for pk, d in par_lieu.items():
        l, dates = d["lieu"], sorted(dates_par_lieu.get(pk, []))
        if l.est_territoire or l.latitude is None:
            territoires.append(d)
            continue
        points_vie.append({
            "nom": l.nom, "url": l.wikipedia_url, "lat": l.latitude, "lon": l.longitude,
            "type_lieu": l.type_lieu, "types": d["types"], "mentions": d["mentions"], "via": d["via"],
            "annees": sorted({x.year for x in dates}),
            "premiere_date": dates[0].isoformat() if dates else None,
        })
    territoires.sort(key=lambda d: (-d["mentions"], d["lieu"].nom))
    # Ordre de la liste sous la carte : chronologique (première date de mention), puis alphabétique
    points_vie.sort(key=lambda p: (p["premiere_date"] or "9999", p["nom"].lower()))
    for i, p in enumerate(points_vie):
        p["index"] = i

    relations = militaire.relations.select_related("personne", "personne__militaire")
    famille = [r for r in relations if r.type != Relation.Type.CITEE]
    citees = sorted((r for r in relations if r.type == Relation.Type.CITEE),
                    key=lambda r: (-r.nb_mentions, r.personne.nom))
    return {
        "points_vie": points_vie,
        "territoires": territoires,
        "famille": famille,
        "personnes_citees": citees,
    }


# --------------------------------------------------------------------------- statistiques

def _somme(effectifs, *categories):
    """(min, max, nombre de lignes) cumulés pour les catégories données."""
    lignes = [e for e in effectifs if e.categorie in categories]
    return sum(e.valeur_min for e in lignes), sum(e.valeur_max for e in lignes), len(lignes)


def _bilan_camp(effectifs):
    from .models import Effectif
    C = Effectif.Categorie
    hommes = _somme(effectifs, C.HOMMES)
    morts, blesses, mb = _somme(effectifs, C.MORTS), _somme(effectifs, C.BLESSES), _somme(effectifs, C.MORTS_BLESSES)
    disparus, prisonniers, sans_detail = _somme(effectifs, C.DISPARUS), _somme(effectifs, C.PRISONNIERS), _somme(effectifs, C.PERTES)
    detail = [morts, blesses, mb, disparus, prisonniers]
    # Pertes totales = morts + blessés + (morts ou blessés) + disparus + prisonniers, ou le total sans détail
    if any(n for _, _, n in detail):
        pertes = (sum(d[0] for d in detail), sum(d[1] for d in detail))
    else:
        pertes = sans_detail[:2]
    # Incomplet : on ne connaît ni les blessés (séparés ou cumulés aux morts) ni un total
    incomplet = bool(pertes[1]) and not (blesses[2] or mb[2] or sans_detail[2])
    def v(t):
        return {"min": t[0], "max": t[1]} if (t[0] or t[1]) else None
    taux = None
    # Taux plafonné à 100 % (une garnison entière capturée) ; écarté s'il dépasse 100 % même au plus favorable :
    # effectif mal lu dans l'infobox (« 7 » bataillons ou navires pris pour 7 hommes)
    if hommes[0] and pertes[1] and pertes[0] <= hommes[1]:
        taux = {"min": round(100 * pertes[0] / hommes[1], 1), "max": min(100.0, round(100 * pertes[1] / hommes[0], 1))}
    return {
        "hommes": v(hommes), "renforts": v(_somme(effectifs, C.RENFORTS)), "canons": v(_somme(effectifs, C.CANONS)),
        "navires": v(_somme(effectifs, C.NAVIRES)),
        "morts": v(morts), "blesses": v(blesses), "morts_blesses": v(mb), "disparus": v(disparus),
        "prisonniers": v(prisonniers), "pertes": v(pertes), "taux": taux, "incomplet": incomplet,
    }


def _pays_bataille(qid):
    """Pays actuel d'une bataille, lu dans le cache Wikimedia seulement ("" si inconnu).

    P17 (pays) mêle souvent États d'alors et d'aujourd'hui : on garde un État non dissous (sans P576).
    Sans P17 utilisable, on passe par le lieu (P276) ou l'entité administrative (P131)."""
    from .cache_wikimedia import faits

    def actuel(e):
        for q in e["P17"]:
            p = faits(q)
            if p and not p["dissous"]:
                return p["libelle"]
        return ""

    e = faits(qid)
    if not e:
        return ""
    pays = actuel(e)
    for prop in ("P276", "P131"):
        for q in e[prop][:2]:
            if pays:
                return pays
            lieu = faits(q)
            if lieu:
                pays = actuel(lieu)
    return pays


def _guerres_filtre(depuis=None):
    """Guerres ayant des batailles, dans l'ordre chronologique (menu « Guerre » des pages Batailles et Statistiques).
    `depuis` : année ; ne garder que les guerres qui ont au moins une bataille depuis cette année."""
    periode = ~Q(batailles__date_debut__year__lt=depuis) if depuis else Q()
    qs = Guerre.objects.annotate(nb=Count("batailles", filter=periode), debut=Min("batailles__date_debut", filter=periode))
    return qs.filter(nb__gt=0).order_by(F("debut").asc(nulls_last=True), "nom")


def statistiques(request):
    """Statistiques filtrables par guerre : toutes les données partent dans la page, le filtre est appliqué
    dans le navigateur (statistiques.js), sans rechargement ; ?guerre= donne le filtre initial."""
    from .issues import LIBELLES, classer_issue
    batailles = list(Bataille.objects.exclude(date_debut__year__lt=ANNEE_DEBUT_STATS).defer("infobox", "resume")
                     .select_related("guerre").prefetch_related("effectifs")
                     .order_by(F("date_debut").asc(nulls_last=True), "nom"))
    lignes = []
    for b in batailles:
        par_camp = {}
        for e in b.effectifs.all():
            par_camp.setdefault(e.camp, []).append(e)
        camps = {}
        for camp, eff in par_camp.items():
            cote = "france" if camp == b.camp_francais else "adversaires" if b.camp_francais else f"camp{camp}"
            camps[cote] = _bilan_camp(eff)
            camps[cote]["belligerants"] = (b.camps[camp - 1].get("belligérants", "") if camp <= len(b.camps) else "").replace("\n", ", ")
        annee = b.date_debut.year if b.date_debut else None
        lignes.append({
            "pays": _pays_bataille(b.wikidata_id),
            "id": b.pk, "nom": b.nom, "url": b.get_absolute_url(), "date": b.date_debut.isoformat() if b.date_debut else "",
            "annee": annee or "", "guerre": b.guerre_id, "issue": classer_issue(b.issue, annee),
            "issue_texte": (b.issue or "").split("\n")[0][:120], "chiffres": bool(par_camp), "camp_francais": bool(b.camp_francais),
            "france": camps.get("france"), "adversaires": camps.get("adversaires"),
        })
    guerres = list(_guerres_filtre(depuis=ANNEE_DEBUT_STATS))
    guerre = request.GET.get("guerre", "")
    if guerre != "aucune" and not (guerre.isdigit() and any(g.pk == int(guerre) for g in guerres)):
        guerre = ""
    deces = _stats_deces()
    return render(request, "batailles/statistiques.html", {
        "lignes": [l for l in lignes if l["chiffres"]],
        "guerres": guerres,
        "guerre": guerre,
        "nb_sans_guerre": sum(1 for b in batailles if not b.guerre_id),
        "deces": deces,
        "donnees_stats": {
            "batailles": lignes,
            "guerres": [{"id": g.pk, "nom": g.nom, **couleur_guerre(g)} for g in guerres],
            "issues": LIBELLES,
            "deces": {k: deces[k] for k in ("types", "categories", "violentes", "militaires")},
        },
    })


def statistiques_militaires(request):
    """Carrières, commandement, origines, destins et titres des militaires, filtrables par guerre (dans le
    navigateur, statistiques_militaires.js). Un militaire compte dans une guerre s'il a combattu dans l'une
    de ses batailles. Les batailles d'avant 1792 comptent seulement pour les « vétérans de l'Ancien Régime »."""
    from .stats_militaires import donnees
    guerres = list(_guerres_filtre(depuis=ANNEE_DEBUT_STATS))
    guerre = request.GET.get("guerre", "")
    if guerre != "aucune" and not (guerre.isdigit() and any(g.pk == int(guerre) for g in guerres)):
        guerre = ""
    d = donnees()
    return render(request, "batailles/statistiques_militaires.html", {
        "guerres": guerres,
        "guerre": guerre,
        "nb_militaires": len(d["militaires"]),
        "donnees_militaires": {**d, "guerres": [{"id": g.pk, "nom": g.nom, **couleur_guerre(g)} for g in guerres]},
    })


def statistiques_distinctions(request):
    """Décorations, titres, dignités, hommages et noms gravés sur l'arc de triomphe, filtrables par guerre
    (dans le navigateur, statistiques_distinctions.js)."""
    from .stats_distinctions import donnees
    guerres = list(_guerres_filtre(depuis=ANNEE_DEBUT_STATS))
    guerre = request.GET.get("guerre", "")
    if not (guerre.isdigit() and any(g.pk == int(guerre) for g in guerres)):
        guerre = ""
    return render(request, "batailles/statistiques_distinctions.html", {
        "guerres": guerres, "guerre": guerre, "donnees_distinctions": donnees(),
    })


VIOLENTES = ("combat", "execute", "assassine", "duel", "suicide")


def _stats_deces():
    """Militaires (hors souverains) dont le type de décès est analysé, avec les guerres de leurs batailles
    (pour le filtre « Guerre » : un militaire compte dans une guerre s'il a combattu dans l'une de ses batailles)."""
    T, C = Militaire.TypeDeces, Militaire.Categorie
    militaires = list(Militaire.objects.exclude(categorie=C.SOUVERAIN).exclude(type_deces="")
                      .only("pk", "nom", "type_deces", "categorie", "cause_deces", "date_deces", "deces_justification")
                      .order_by("date_deces", "nom"))
    # Guerres de chaque militaire, sans charger les batailles (infobox, résumé… : lourds)
    guerres = {}
    for m, g, d in Participation.objects.filter(militaire__in=militaires).values_list(
            "militaire_id", "bataille__guerre_id", "bataille__date_debut"):
        if not (d and d.year < ANNEE_DEBUT_STATS):
            guerres.setdefault(m, set()).add(g or 0)
    return {
        "nb": Militaire.objects.exclude(categorie=C.SOUVERAIN).count(),
        "nb_analyses": len(militaires),
        "types": [{"type": v, "libelle": l} for v, l in T.choices],
        "categories": [{"categorie": v, "libelle": l} for v, l in C.choices if v != C.SOUVERAIN],
        "violentes": list(VIOLENTES),
        "militaires": [{
            "nom": m.nom, "url": m.get_absolute_url(), "type": m.type_deces, "categorie": m.categorie,
            "cause": m.cause_deces, "annee": m.date_deces.year if m.date_deces else "", "justification": m.deces_justification,
            "guerres": sorted(guerres.get(m.pk, ())),
        } for m in militaires],
    }


def reseau(request):
    """Réseau d'une personne (graphe Kùzu) : liste des personnes, puis graphe de la personne choisie."""
    from . import graphe as g

    chemin = g.CHEMIN_DEFAUT
    if not chemin.exists():
        g.construire_graphe(chemin, journal=lambda *a: None)
    id_ = request.GET.get("personne", "").strip()
    try:
        profondeur = min(max(int(request.GET.get("profondeur", 1)), 1), 3)
    except ValueError:
        profondeur = 1
    # Formulaire envoyé (profondeur présente) : les cases décochées comptent ; sinon tous les types
    types = [t for t in g.TYPES if t in request.GET.getlist("type")] if "profondeur" in request.GET else list(g.TYPES)

    # Liste finie, choisie dans l'admin (case « dans la liste Réseau » des militaires et des personnes)
    choisis = set(Militaire.objects.filter(dans_reseau=True).values_list("wikidata_id", flat=True))
    choisis |= set(Personne.objects.filter(dans_reseau=True).values_list("wikidata_id", flat=True))
    with g.Graphe(chemin) as graphe:
        tous = graphe.personnes()
        resultat = None
        # Toute personne du graphe reste consultable (double-clic dans le graphe), même hors de la liste
        if id_ and any(p["id"] == id_ for p in tous):
            resultat = g.ajouter_raisons(graphe.explorer(id_, profondeur, types))
    personnes = [p for p in tous if p["id"] in choisis]
    # Portraits locaux ajoutés depuis la construction du graphe : pris en compte sans le reconstruire
    portraits = {m.wikidata_id: m.portrait.url for m in Militaire.objects.exclude(portrait="")}
    for p in personnes + list((resultat or {}).get("noeuds", {}).values()):
        if p.get("id") in portraits:
            p["image"] = portraits[p["id"]]

    contexte = {"personnes": personnes, "nb_graphe": len(tous), "resultat": resultat, "profondeur": profondeur, "types": types,
                "types_choix": [("famille", "Famille"), ("mariage", "Mariage"), ("professionnel", "Liens professionnels"),
                                ("commandement", "Sous les ordres de"), ("bataille", "Batailles communes")],
                "inconnue": id_ if id_ and resultat is None else "",
                "construit_le": datetime.fromtimestamp(chemin.stat().st_mtime)}
    if resultat:
        noeuds = resultat["noeuds"].values()
        contexte["centre"] = resultat["noeuds"][resultat["centre"]]
        contexte["niveaux"] = [
            {"profondeur": d,
             "personnes": sorted((n for n in noeuds if n["genre"] == "personne" and n["profondeur"] == d),
                                 key=lambda n: n["nom"]),
             "batailles": sorted((n for n in noeuds if n["genre"] == "bataille" and n["profondeur"] == d),
                                 key=lambda n: n["date"])}
            for d in range(1, profondeur + 1)
        ]
        contexte["niveaux"] = [n for n in contexte["niveaux"] if n["personnes"] or n["batailles"]]
        contexte["nb_personnes"] = sum(len(n["personnes"]) for n in contexte["niveaux"])
        contexte["nb_batailles"] = sum(len(n["batailles"]) for n in contexte["niveaux"])
    return render(request, "batailles/reseau.html", contexte)


@staff_member_required
def controle(request):
    """Rapport des incohérences des fiches (batailles/coherence.py), avec liens vers les fiches et l'admin."""
    from .coherence import verifier

    controles = verifier()
    groupes = {}
    for c in controles:
        groupes.setdefault(c.groupe, []).append(c)
    a_traiter = sum(len(c.cas) for c in controles if not c.souvent_normal)
    return render(request, "batailles/controle.html", {
        "groupes": [{"nom": g, "controles": cs, "nb": sum(len(c.cas) for c in cs)} for g, cs in groupes.items()],
        "total": sum(len(c.cas) for c in controles),
        "a_traiter": a_traiter,
        "verifies": [(c, cas) for c in controles for cas in c.verifies],
    })
