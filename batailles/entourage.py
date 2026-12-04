"""Lieux et personnes liés à un militaire.

Sources :
- Wikidata (relations sûres) : famille (P26, P22, P25, P40, P3373, P1038), lieux de naissance,
  de décès et de résidence (P19, P20, P551).
- Liens de l'article Wikipédia : chaque lien est résolu en élément Wikidata puis classé
  personne (P31 = humain) ou lieu (coordonnées P625, hors événements datés comme les batailles).
"""

import re
from collections import defaultdict

from . import wikimedia as w
from .corrections_chronologie import phrase_retiree
from .models import Evenement, Lieu, LieuMilitaire, Militaire, Personne, Relation

FAMILLE = {
    "P26": Relation.Type.CONJOINT,
    "P22": Relation.Type.PARENT,
    "P25": Relation.Type.PARENT,
    "P40": Relation.Type.ENFANT,
    "P3373": Relation.Type.FRATRIE,
    "P1038": Relation.Type.PARENTE,
}
LIEUX_WIKIDATA = {
    "P19": LieuMilitaire.Type.NAISSANCE,
    "P20": LieuMilitaire.Type.DECES,
    "P551": LieuMilitaire.Type.RESIDENCE,
}
# Éléments avec coordonnées qui sont des événements, pas des lieux
RE_TYPE_EVENEMENT = re.compile(r"bataille|siège|combat|guerre|campagne|traité|bombardement|expédition|insurrection|révolte|massacre", re.I)
# Éléments avec coordonnées qui ne sont pas des lieux à proprement parler
RE_TYPE_NON_LIEU = re.compile(r"\b(langue|parlement|gouvernement|assemblée|parti politique|dynastie|famille)\b", re.I)
# Agglomérations : toujours placées sur la carte, même si elles sont aussi « État fédéré » (Hambourg…)
RE_TYPE_LOCALITE = re.compile(r"\b(ville|commune|cité|municipalité|localité|village|métropole|capitale|bourg|hameau|quartier|aire urbaine)\b", re.I)
# Lieux trop vastes pour être placés sur la carte
RE_TYPE_TERRITOIRE = re.compile(
    r"\b(pays|état|états|empire|royaume|république|région|province|continent|duché|électorat|principauté|"
    r"confédération|grand-duché|division administrative|territoire|colonie|péninsule|île|archipel|mer|océan|"
    r"cours d'eau|fleuve|rivière|chaîne de montagnes|département|land|comté|voïvodie|zone géographique|communauté autonome|canton|oblast|gouvernement|kraï|marche)\b",
    re.I,
)


RE_AUTEUR_MODERNE = re.compile(r"\b(historien|historienne|biographe|universitaire|journaliste)\b", re.I)


def _enregistrer_lieu(q, e, types, labels):
    lat, lon = w.coordonnees(e)
    pays = w.qids_de(e, "P17")
    lieu, _ = Lieu.objects.update_or_create(
        wikidata_id=q,
        defaults={
            "nom": w.libelle(e),
            "wikipedia_titre": w.titre_frwiki(e),
            "description": w.description(e)[:500],
            "type_lieu": ", ".join(filter(None, types[:2]))[:255],
            "pays": labels.get(pays[0], "") if pays else "",
            "latitude": lat,
            "longitude": lon,
            "est_territoire": _est_territoire(types),
        },
    )
    return lieu


def _est_territoire(types):
    if any(RE_TYPE_LOCALITE.search(t) for t in types):
        return False
    return any(RE_TYPE_TERRITOIRE.search(t) for t in types)


def _types(ent, labels):
    return [labels.get(q, "") for q in w.qids_de(ent, "P31")]


def _est_evenement(ent, types):
    if any(w.valeurs(ent, p) for p in ("P585", "P580", "P582")):
        return True
    # « Combat de Lauenbourg » : événement sans date sur Wikidata, reconnaissable à son nom
    if RE_TYPE_EVENEMENT.match(w.libelle(ent)):
        return True
    return any(RE_TYPE_EVENEMENT.search(t) for t in types)


def extraire_entourage(militaire, ent_militaire, mentions, evenements, nom="", non_datees=(), journal=print):
    """Crée/maj Lieu, Personne, Relation, LieuMilitaire et relie les événements de la chronologie.

    mentions : Counter {titre d'article lié: nb de phrases qui le citent}
    evenements : [(Evenement enregistré, {"titres": [liens de la phrase], "qids": [QID Wikidata]})]
    """
    moi = militaire.wikidata_id
    qid_de = w.titres_vers_qids(mentions.keys())

    structures = defaultdict(set)  # QID -> {type de relation ou de lieu}
    for prop, typ in {**FAMILLE, **LIEUX_WIKIDATA}.items():
        for q in w.qids_de(ent_militaire, prop):
            structures[q].add(typ)

    for _, liens in evenements:
        for q in liens["qids"]:
            structures.setdefault(q, set())
    tous = (set(qid_de.values()) | set(structures)) - {moi}
    ents = w.entites(tous)
    refs = set()
    for e in ents.values():
        refs.update(w.qids_de(e, "P31")[:3])
        refs.update(w.qids_de(e, "P17")[:1])
    labels = {q: w.libelle(e) for q, e in w.entites(refs, props="labels").items()} if refs else {}

    militaires_par_qid = {m.wikidata_id: m for m in Militaire.objects.filter(wikidata_id__in=tous)}
    personnes, lieux = {}, {}
    lieux_evenements = {}  # QID du lieu -> [QID des événements cités qui s'y sont déroulés]
    for q, e in ents.items():
        if "missing" in e:
            continue
        types = _types(e, labels)
        if w.Q_HUMAIN in w.qids_de(e, "P31"):
            # Personne née après la mort du militaire : historien ou auteur cité, pas un contemporain
            naissance = w.date_de(e, "P569")
            if q not in structures:
                if militaire.date_deces and naissance and naissance > militaire.date_deces:
                    continue
                # Sans dates et décrit comme historien… : auteur moderne cité en source
                if not naissance and not w.valeurs(e, "P570") and RE_AUTEUR_MODERNE.search(w.description(e)):
                    continue
            personnes[q], _ = Personne.objects.update_or_create(
                wikidata_id=q,
                defaults={
                    "nom": w.libelle(e),
                    "wikipedia_titre": w.titre_frwiki(e),
                    "description": w.description(e)[:500],
                    "date_naissance": w.date_de(e, "P569"),
                    "date_deces": w.date_de(e, "P570"),
                    "image_url": w.image_commons(e, 200),
                    "militaire": militaires_par_qid.get(q),
                },
            )
        elif _est_evenement(e, types):
            # « Bataille de Dresde » : un événement, pas un lieu… mais il a eu lieu quelque part (P276)
            for lieu_q in w.qids_de(e, "P276"):
                lieux_evenements.setdefault(lieu_q, []).append(q)
        elif w.valeurs(e, "P625") and not any(RE_TYPE_NON_LIEU.search(t) for t in types):
            lieux[q] = _enregistrer_lieu(q, e, types, labels)

    # Lieux des événements cités, qui ne sont pas déjà connus
    a_charger = [q for q in lieux_evenements if q not in lieux and q != moi]
    if a_charger:
        ents_lieux = {q: e for q, e in w.entites(a_charger).items() if "missing" not in e}
        refs2 = {r for e in ents_lieux.values() for r in w.qids_de(e, "P31")[:3] + w.qids_de(e, "P17")[:1]} - set(labels)
        if refs2:
            labels.update({q: w.libelle(e) for q, e in w.entites(refs2, props="labels").items()})
        for q, e in ents_lieux.items():
            types = _types(e, labels)
            if w.valeurs(e, "P625") and not _est_evenement(e, types) and not any(RE_TYPE_NON_LIEU.search(t) for t in types):
                lieux[q] = _enregistrer_lieu(q, e, types, labels)

    # --- Liens avec le militaire
    militaire.relations.all().delete()
    militaire.lieux.all().delete()
    nb_par_qid = defaultdict(int)
    for titre, n in mentions.items():
        if titre in qid_de:
            nb_par_qid[qid_de[titre]] += n

    rel = []
    for q, p in personnes.items():
        for typ in structures.get(q, ()):
            rel.append(Relation(militaire=militaire, personne=p, type=typ, nb_mentions=nb_par_qid.get(q, 0)))
        if nb_par_qid.get(q):
            rel.append(Relation(militaire=militaire, personne=p, type=Relation.Type.CITEE, nb_mentions=nb_par_qid[q]))
    Relation.objects.bulk_create(rel)

    lm = []
    for q, l in lieux.items():
        for typ in structures.get(q, ()):
            lm.append(LieuMilitaire(militaire=militaire, lieu=l, type=typ, nb_mentions=nb_par_qid.get(q, 0)))
        if nb_par_qid.get(q):
            lm.append(LieuMilitaire(militaire=militaire, lieu=l, type=LieuMilitaire.Type.CITE, nb_mentions=nb_par_qid[q]))
        if q in lieux_evenements:
            evts_cites = [ev for ev in lieux_evenements[q] if ev in ents]
            lm.append(LieuMilitaire(
                militaire=militaire, lieu=l, type=LieuMilitaire.Type.EVENEMENT,
                nb_mentions=sum(nb_par_qid.get(ev, 0) for ev in evts_cites),
                via=", ".join(w.libelle(ents[ev]) for ev in evts_cites)[:500],
            ))
    LieuMilitaire.objects.bulk_create(lm)

    # --- Liens avec les événements de la chronologie
    for evt, liens in evenements:
        qids = list(dict.fromkeys(liens["qids"] + [qid_de[t] for t in liens["titres"] if t in qid_de]))
        if qids:
            evt.personnes.set([personnes[q] for q in qids if q in personnes])
            # Lieux cités directement, et lieux des événements cités (« bataille de Dresde » -> Dresde)
            via_evenement = [lq for lq, evs in lieux_evenements.items() if set(evs) & set(qids)]
            evt.lieux.set([lieux[q] for q in dict.fromkeys(qids + via_evenement) if q in lieux])

    # Articles liés : datation des phrases sans date, puis mentions croisées des lieux
    if nom:
        cache = {}
        dater_par_liens(militaire, non_datees, qid_de, personnes, lieux, nom, cache, journal=journal)
        mentions_croisees(militaire, [l for l in lieux.values() if not l.est_territoire], nom, cache=cache, journal=journal)

    # Ménage : personnes et lieux qui ne sont plus reliés à rien
    Personne.objects.filter(relations__isnull=True, evenements__isnull=True).delete()
    Lieu.objects.filter(militaires__isnull=True, evenements__isnull=True).delete()

    journal(f"[{militaire.nom}] entourage : {len(personnes)} personnes, {len(lieux)} lieux "
            f"({sum(1 for l in lieux.values() if not l.est_territoire)} placés sur la carte)")
    return personnes, lieux


def _motif_nom(militaire, nom):
    """Motif du nom de famille du militaire dans un texte tiers.

    « Michel Ney » -> « Ney », précédé ou non d'un titre (« le maréchal Ney ») ou de ses prénoms,
    mais pas d'un autre prénom (« Edgar Ney », son fils).
    """
    nom_famille = nom.split()[-1] if nom else ""
    if len(nom_famille) < 3:
        return None, None
    prenoms = {p.lower() for p in re.split(r"[\s-]+", nom)[:-1]}
    return re.compile(r"(?:\b([A-ZÉÈ][\w-]*)\s+)?\b" + re.escape(nom_famille) + r"\b"), prenoms


def mentions_croisees(militaire, lieux, nom, cache=None, journal=print):
    """Crée des événements à partir des articles des lieux qui citent le militaire.

    Ex. : l'article « Auxerre » : « … la rencontre entre Napoléon et le maréchal Ney le 18 mars 1815 … ».
    Une phrase n'est retenue que si elle est datée, dans la vie du militaire, et cite son nom de famille
    (sans prénom étranger : « Edgar Ney » est son fils).
    """
    motif, prenoms = _motif_nom(militaire, nom)
    if not motif:
        return 0
    naissance, deces = militaire.date_naissance, militaire.date_deces
    # Phrases déjà présentes, y compris les extraits qui ont servi à dater une phrase (pas de doublon)
    deja = set(militaire.evenements.values_list("texte", flat=True))
    deja |= set(militaire.evenements.exclude(extrait_source="").values_list("extrait_source", flat=True))
    crees = 0
    for lieu in lieux:
        if not lieu.wikipedia_titre:
            continue
        phrases = _phrases_article(lieu.wikipedia_titre, cache if cache is not None else {}, journal)
        for ph in phrases:
            d = ph["date"]
            if (naissance and d < naissance) or (deces and d > deces) or ph["texte"] in deja:
                continue
            if not _cite(ph["texte"], motif, prenoms):  # « Edgar Ney » : une autre personne
                continue
            if phrase_retiree(militaire.wikidata_id, ph["texte"]):
                continue
            evt = Evenement.objects.create(
                militaire=militaire, date=d, precision=ph["precision"], type=Evenement.Type.RECIT,
                titre=ph["texte"][:200], texte=ph["texte"], source="wikipedia",
                section=f"Article « {lieu.wikipedia_titre} » › {ph['section']}"[:255],
            )
            evt.lieux.add(lieu)
            deja.add(ph["texte"])
            crees += 1
    journal(f"[{militaire.nom}] mentions croisées : {crees} événement(s) tiré(s) des articles de {len(lieux)} lieux")
    return crees


# --------------------------------------------------------------------------- articles liés

MOTS_VIDES = set("""
alors aussi autre autres avant avec avoir cette celle celui ces dans depuis donc elle elles entre
était être fait faire leur leurs lors mais même nous plus pour quand quel quelle sans selon sera
sont sous suite tout toute toutes tous très vers après contre comme encore enfin ainsi avait
marechal marechaux general generaux empereur napoleon bonaparte armee armees francais francaise
francaises troupes soldats prince premier""".split())  # mots présents partout : ils ne prouvent rien


def _mots(texte):
    from .carriere import _sans_accents
    return {m for m in re.findall(r"[a-z]{5,}", _sans_accents(texte)) if m not in MOTS_VIDES}


def _phrases_article(titre, cache, journal=print):
    """Phrases datées d'un article (mises en cache pour la durée du traitement)."""
    from .chronologie import analyser_article  # import tardif : chronologie importe ce module

    if titre not in cache:
        try:
            _, _, html = w.page_rendue(titre)
            cache[titre] = analyser_article(html)[0]
        except Exception as exc:
            journal(f"  (article {titre} illisible : {exc})")
            cache[titre] = []
    return cache[titre]


def _cite(texte, motif, prenoms):
    for m in motif.finditer(texte):
        avant = m.group(1) or ""
        if avant and avant[0].isupper() and avant.lower() not in prenoms and avant.lower() not in {"le", "la", "les", "du", "de", "et"}:
            continue  # « Edgar Ney » : une autre personne
        return True
    return False


def dater_par_liens(militaire, non_datees, qid_de, personnes, lieux, nom, cache, max_articles=60, journal=print):
    """Date les phrases sans date de l'article du militaire en suivant leurs liens.

    « La rencontre d'Auxerre entre le maréchal Ney et Napoléon est en fait une rencontre à huis clos. »
      -> lien « Auxerre » -> dans l'article Auxerre, la phrase datée qui cite Ney et partage le plus
         de mots avec la phrase d'origine : « … la rencontre entre Napoléon et le maréchal Ney le 18 mars 1815 … »
      -> la phrase d'origine est datée du 18/03/1815 (source de la date et extrait conservés).

    On ne suit que les liens vers des lieux et des événements : les articles de personnes
    (Napoléon…) citent le militaire partout et donneraient des dates au hasard.
    """
    motif, prenoms = _motif_nom(militaire, nom)
    if not motif or not non_datees:
        return 0
    naissance, deces = militaire.date_naissance, militaire.date_deces
    nom_mots = _mots(nom)
    suivis, crees = set(), 0
    from .chronologie import RE_JOUR_MOIS

    for ph in non_datees:
        # « … le 3 juillet une convention … » : la phrase a déjà son jour, il ne lui manque que l'année
        if RE_JOUR_MOIS.search(ph["texte"]):
            continue
        candidats = []
        mots_phrase = _mots(ph["texte"]) - nom_mots
        for titre in ph["liens"]:
            q = qid_de.get(titre)
            if not q or q in personnes or q == militaire.wikidata_id:
                continue
            if q in lieux and lieux[q].est_territoire:
                continue  # « France », « Russie » : articles trop vastes
            if titre not in suivis and len(suivis) >= max_articles:
                continue
            suivis.add(titre)
            mots_utiles = mots_phrase - _mots(titre)
            for cand in _phrases_article(titre, cache, journal):
                d = cand["date"]
                if (naissance and d < naissance) or (deces and d > deces):
                    continue
                if not _cite(cand["texte"], motif, prenoms):
                    continue
                score = len(mots_utiles & _mots(cand["texte"]))
                if score >= 1:
                    candidats.append((score, cand["precision"], titre, cand))
        if not candidats:
            continue
        score, _, titre, cand = max(candidats, key=lambda c: (c[0], c[1]))
        if phrase_retiree(militaire.wikidata_id, ph["texte"]):
            continue
        evt = Evenement.objects.create(
            militaire=militaire, date=cand["date"], precision=cand["precision"], type=Evenement.Type.RECIT,
            titre=ph["texte"][:200], texte=ph["texte"], section=ph["section"][:255], source="wikipedia",
            date_source=f"Article « {titre} »"[:255], extrait_source=cand["texte"],
        )
        qids = [qid_de[t] for t in ph["liens"] if t in qid_de]
        evt.lieux.set([lieux[q] for q in qids if q in lieux])
        evt.personnes.set([personnes[q] for q in qids if q in personnes])
        crees += 1
    journal(f"[{militaire.nom}] datation par lien : {crees} phrase(s) datée(s) sur {len(non_datees)} sans date "
            f"({len(suivis)} articles liés consultés)")
    return crees
