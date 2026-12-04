"""Contrôles de cohérence des fiches (lecture seule) : dates, âges, chiffres, lieux, doublons.

Utilisés par la page /controle/ (rapport web, liens vers les fiches) et par la commande verifier_coherence.

Chaque contrôle signale un cas *suspect*, pas forcément une erreur : un aspirant de marine de 9 ans, un grade
posthume ou une garnison entière faite prisonnière sont possibles. Rien n'est modifié dans la base.

Une date connue seulement à l'année est stockée au 1er janvier (« mort en 1793 » -> 1793-01-01) : les contrôles
la prennent alors comme toute l'année, pour ne pas croire mort en janvier un Vendéen tué en octobre.
"""

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta

from django.urls import reverse

from .cas_verifies import VERIFIES
from .models import Bataille, Distinction, Effectif, Evenement, Militaire, Participation, Personne, Relation, Traite
from .noms import simplifier

C = Effectif.Categorie
CATEGORIES_FORCES = {C.HOMMES, C.RENFORTS, C.CANONS, C.NAVIRES}
# Plafonds au-delà desquels un chiffre d'une seule bataille et d'un seul camp est invraisemblable
PLAFONDS = {C.HOMMES: 700_000, C.RENFORTS: 300_000, C.CANONS: 3_500, C.NAVIRES: 400, C.MORTS: 150_000,
            C.BLESSES: 200_000, C.MORTS_BLESSES: 250_000, C.PRISONNIERS: 200_000, C.DISPARUS: 150_000,
            C.PERTES: 400_000, C.CANONS_PERDUS: 1_000, C.DRAPEAUX: 500}
# Guerres longues que Wikidata date par leur début (« guerre du Caucase » : 1763) : une participation
# commencée avant la naissance de la personne est normale
GUERRE = ("guerre", "guerres", "révolution", "rébellion", "campagne", "insurrection", "expédition")


@dataclass
class Cas:
    texte: str
    liens: list = field(default_factory=list)  # [(libellé, url)]
    cle: str = ""  # identifiant Wikidata de la fiche, pour les cas vérifiés (cas_verifies.py)
    raison: str = ""  # pourquoi le cas est jugé normal, s'il l'est


@dataclass
class Controle:
    groupe: str
    code: str
    libelle: str
    cas: list
    # Contrôle dont les cas sont souvent normaux (à parcourir, pas forcément à corriger)
    souvent_normal: bool = False
    # Cas examinés et jugés normaux (cas_verifies.py), retirés de « cas »
    verifies: list = field(default_factory=list)


def km(a, b):
    """Distance à vol d'oiseau entre deux (lat, lon)."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def annees(d1, d2):
    return (d2 - d1).days / 365.25


def fin_possible(d):
    """Dernier jour que peut désigner une date : 31 décembre pour une date connue à l'année (stockée au 1er janvier)."""
    return d.replace(month=12, day=31) if (d.month, d.day) == (1, 1) else d


def fr(d):
    """Date en clair : « 21/04/1798 », ou l'année seule si elle est stockée au 1er janvier."""
    if not d:
        return "?"
    return str(d.year) if (d.month, d.day) == (1, 1) else d.strftime("%d/%m/") + str(d.year)


def nombre(n):
    return f"{n:,}".replace(",", " ")


# --- Liens vers les fiches et l'admin

def fiche(obj, ancre=""):
    return (obj.nom, obj.get_absolute_url() + ancre)


def admin(obj):
    return ("admin", reverse(f"admin:batailles_{obj._meta.model_name}_change", args=[obj.pk]))


def liens_m(m, ancre=""):
    return [fiche(m, ancre), admin(m)]


def liens_b(b):
    return [fiche(b), admin(b)]


def verifier():
    """Liste des contrôles (Controle), chacun avec ses cas suspects."""
    resultats = []
    for fonction in (_militaires, _participations, _evenements, _personnes, _batailles, _effectifs, _traites, _doublons):
        resultats.extend(fonction())
    for c in resultats:
        connus = VERIFIES.get(c.code, {})
        for cas in c.cas:
            cas.raison = connus.get(cas.cle, "") if cas.cle else ""
        c.verifies = [cas for cas in c.cas if cas.raison]
        c.cas = [cas for cas in c.cas if not cas.raison]
    return resultats


# --- Personnes (militaires et souverains)

def _militaires():
    G = "Militaires et souverains"
    ms = list(Militaire.objects.all())
    K = Militaire.Categorie
    dates_batailles = defaultdict(list)
    for mid, d in Participation.objects.values_list("militaire_id", "bataille__date_debut"):
        if d:
            dates_batailles[mid].append(d)

    def derniere(m):
        avant = [d for d in dates_batailles[m.pk] if d <= m.date_deces]
        return f", dernière bataille de sa fiche : {fr(max(avant))}" if avant else ", aucune bataille avant"

    return [
        Controle(G, "deces_avant_naissance", "Décès avant la naissance",
                 [Cas(f"{m.nom} : né le {fr(m.date_naissance)}, mort le {fr(m.date_deces)}", liens_m(m))
                  for m in ms if m.date_naissance and m.date_deces and m.date_deces < m.date_naissance]),
        Controle(G, "age_deces", "Âge au décès invraisemblable (moins de 15 ans ou plus de 105 ans)",
                 [Cas(f"{m.nom} : {annees(m.date_naissance, m.date_deces):.0f} ans ({fr(m.date_naissance)} – {fr(m.date_deces)})", liens_m(m), m.wikidata_id or "")
                  for m in ms if m.date_naissance and m.date_deces and m.date_deces >= m.date_naissance
                  and not 15 <= annees(m.date_naissance, m.date_deces) <= 105], souvent_normal=True),
        Controle(G, "marechal_categorie", "Case « maréchal » et catégorie en désaccord",
                 [Cas(f"{m.nom} : maréchal {'coché' if m.est_marechal else 'non coché'}, catégorie « {m.get_categorie_display()} »", liens_m(m))
                  for m in ms if m.est_marechal != (m.categorie == K.MARECHAL)
                  and not (m.est_marechal and m.categorie == K.SOUVERAIN)]),
        Controle(G, "deces_sans_date", "Type de décès renseigné mais pas de date de décès",
                 [Cas(f"{m.nom} : {m.get_type_deces_display()}", liens_m(m))
                  for m in ms if m.type_deces and m.type_deces != Militaire.TypeDeces.INCONNU and not m.date_deces]),
        Controle(G, "combat_sans_bataille",
                 "« Mort au combat » sans bataille de sa fiche dans les 6 mois précédents (souvent une bataille hors de la base)",
                 [Cas(f"{m.nom} : mort le {fr(m.date_deces)}{derniere(m)}", liens_m(m), m.wikidata_id or "")
                  for m in ms if m.type_deces == Militaire.TypeDeces.COMBAT and m.date_deces and dates_batailles[m.pk]
                  and not any(timedelta(0) <= fin_possible(m.date_deces) - d and m.date_deces - d <= timedelta(days=183)
                              for d in dates_batailles[m.pk])], souvent_normal=True),
    ]


def _militaires_legers():
    """Militaires avec les seuls champs utiles aux contrôles (pas les infobox ni la descendance) : {pk: militaire}."""
    return {m.pk: m for m in Militaire.objects.only("nom", "wikidata_id", "date_naissance", "date_deces", "categorie")}


def _participations():
    G = "Participations aux batailles"
    ms = _militaires_legers()
    bs = {b.pk: b for b in Bataille.objects.only("nom", "date_debut", "camps")}
    sources = dict(Participation.Source.choices)
    apres, jeune, cmd_jeune, camp_hors = [], [], [], []
    for mid, bid, camp, role, source in Participation.objects.values_list("militaire_id", "bataille_id", "camp", "role", "source"):
        m, b = ms[mid], bs[bid]
        liens = [fiche(m), fiche(b), admin(m)]
        if b.date_debut and m.date_deces and b.date_debut > fin_possible(m.date_deces) + timedelta(days=1):
            apres.append(Cas(f"{m.nom}, mort le {fr(m.date_deces)}, à {b.nom} le {fr(b.date_debut)} (source : {sources.get(source, source)})", liens))
        if b.date_debut and m.date_naissance:
            age = annees(m.date_naissance, b.date_debut)
            if age < 0:
                apres.append(Cas(f"{m.nom}, né le {fr(m.date_naissance)}, à {b.nom} le {fr(b.date_debut)} : avant sa naissance", liens))
            elif age < 10:
                jeune.append(Cas(f"{m.nom} : {age:.0f} ans à {b.nom} ({fr(b.date_debut)}, source : {sources.get(source, source)})", liens))
            elif role == Participation.Role.COMMANDANT and age < 18:
                cmd_jeune.append(Cas(f"{m.nom} : commandant à {age:.0f} ans à {b.nom} ({fr(b.date_debut)})", liens))
        if camp and camp > len(b.camps or []):
            camp_hors.append(Cas(f"{m.nom} à {b.nom} : camp {camp}, l'infobox en a {len(b.camps or [])}", liens))
    return [
        Controle(G, "bataille_hors_vie", "Bataille après le décès ou avant la naissance (homonyme ?)", apres),
        Controle(G, "trop_jeune", "Moins de 10 ans à la bataille (mousse ? homonyme ?)", jeune),
        Controle(G, "commandant_jeune", "Commandant de moins de 18 ans", cmd_jeune),
        Controle(G, "camp_inexistant", "Camp absent de l'infobox", camp_hors),
    ]


def _evenements():
    G = "Chronologies et distinctions"
    T = Evenement.Type
    ms = _militaires_legers()
    hors, fin = [], []
    for mid, date, date_fin, type_, titre in (Evenement.objects.exclude(type__in=[T.FAMILLE, T.NAISSANCE, T.DECES])
                                              .values_list("militaire_id", "date", "date_fin", "type", "titre")):
        m = ms[mid]
        longue = type_ == T.CONFLIT and titre.lower().startswith(GUERRE)
        if m.date_naissance and date < m.date_naissance - timedelta(days=366) and not longue:
            hors.append(Cas(f"{m.nom} : « {titre[:90]} » le {fr(date)}, avant sa naissance ({fr(m.date_naissance)})",
                            liens_m(m, "#chronologie")))
        elif (m.date_deces and type_ in (T.GRADE, T.FONCTION, T.CONFLIT)
              and date > fin_possible(m.date_deces) + timedelta(days=366)):
            hors.append(Cas(f"{m.nom} : « {titre[:90]} » le {fr(date)}, après sa mort ({fr(m.date_deces)})",
                            liens_m(m, "#chronologie")))
        if date_fin and fin_possible(date_fin) < date:
            fin.append(Cas(f"{m.nom} : « {titre[:90]} » du {fr(date)} au {fr(date_fin)}", liens_m(m, "#chronologie")))
    # Les titres de naissance et les ordres reçus enfants par les princes sont normaux : seulement les décorations
    # et dignités des non-souverains avant 10 ans, et toute distinction plus d'un an après la mort
    souv = Militaire.Categorie.SOUVERAIN
    distinctions = []
    for mid, date, libelle, nature in Distinction.objects.exclude(date=None).values_list("militaire_id", "date", "libelle", "nature"):
        m = ms[mid]
        if m.date_deces and date > fin_possible(m.date_deces) + timedelta(days=366):
            distinctions.append(Cas(f"{m.nom} : {libelle[:80]} le {fr(date)}, mort le {fr(m.date_deces)}", liens_m(m)))
        elif (m.date_naissance and annees(m.date_naissance, date) < 10
              and nature != Distinction.Nature.TITRE and m.categorie != souv):
            distinctions.append(Cas(f"{m.nom} : {libelle[:80]} le {fr(date)}, né le {fr(m.date_naissance)}", liens_m(m)))
    return [
        Controle(G, "evenement_hors_vie", "Événement (grade, fonction, bataille…) hors de la vie de la personne", hors),
        Controle(G, "evenement_fin_avant_debut", "Événement qui finit avant de commencer", fin),
        Controle(G, "distinction_hors_vie", "Distinction avant 10 ans (hors titres et souverains) ou plus d'un an après la mort",
                 distinctions),
    ]


def _personnes():
    G = "Entourage (famille, relations)"
    R = Relation.Type
    ecarts = []
    for r in Relation.objects.filter(type__in=[R.PARENT, R.ENFANT]).select_related("militaire", "personne"):
        m, p = r.militaire, r.personne
        if not (m.date_naissance and p.date_naissance):
            continue
        parent, enfant = (p, m) if r.type == R.PARENT else (m, p)
        ecart = annees(parent.date_naissance, enfant.date_naissance)
        if not 13 <= ecart <= 70:
            ecarts.append(Cas(f"{parent.nom} (né le {fr(parent.date_naissance)}) parent de {enfant.nom} (né le {fr(enfant.date_naissance)}) :"
                              f" écart de {ecart:.0f} ans", [fiche(m, "#entourage"), admin(m), ("personne (admin)", admin(p)[1])]))
    return [
        Controle(G, "personne_deces_avant_naissance", "Décès avant la naissance",
                 [Cas(f"{p.nom} : né le {fr(p.date_naissance)}, mort le {fr(p.date_deces)}", [admin(p)])
                  for p in Personne.objects.exclude(date_naissance=None).exclude(date_deces=None)
                  if p.date_deces < p.date_naissance]),
        Controle(G, "ecart_parent_enfant", "Écart d'âge parent / enfant invraisemblable (moins de 13 ans ou plus de 70)", ecarts),
    ]


# --- Batailles

def _batailles():
    G = "Batailles (dates et lieux)"
    bs = list(Bataille.objects.select_related("guerre"))
    par_guerre = defaultdict(list)
    for b in bs:
        if b.guerre_id:
            par_guerre[b.guerre].append(b)
    hors_periode = []
    for g, liste in par_guerre.items():
        datees = sorted(b.date_debut for b in liste if b.date_debut)
        if len(datees) >= 5:
            bas, haut = datees[len(datees) // 10], datees[(len(datees) * 9) // 10]
            for b in liste:
                if b.date_debut and not bas - timedelta(days=730) <= b.date_debut <= haut + timedelta(days=730):
                    hors_periode.append(Cas(f"{b.nom} ({fr(b.date_debut)}) rattachée à « {g.nom} », dont le gros des batailles"
                                            f" va de {bas.year} à {haut.year}", liens_b(b)))
    return [
        Controle(G, "fin_avant_debut", "Date de fin avant la date de début",
                 [Cas(f"{b.nom} : du {fr(b.date_debut)} au {fr(b.date_fin)}", liens_b(b))
                  for b in bs if b.date_debut and b.date_fin and b.date_fin < b.date_debut]),
        Controle(G, "duree", "Plus d'un an entre début et fin (long siège, ou date de fin erronée ?)",
                 [Cas(f"{b.nom} : du {fr(b.date_debut)} au {fr(b.date_fin)} ({(b.date_fin - b.date_debut).days} jours)", liens_b(b))
                  for b in bs if b.date_debut and b.date_fin and (b.date_fin - b.date_debut).days > 365], souvent_normal=True),
        Controle(G, "sans_date", "Bataille sans date", [Cas(b.nom, liens_b(b)) for b in bs if not b.date_debut]),
        Controle(G, "coordonnees", "Coordonnées impossibles ou nulles",
                 [Cas(f"{b.nom} : {b.latitude}, {b.longitude}", liens_b(b)) for b in bs if b.latitude is not None and (
                     not (-90 <= b.latitude <= 90 and -180 <= b.longitude <= 180) or (b.latitude == 0 and b.longitude == 0))]),
        Controle(G, "hors_periode_guerre", "Date éloignée de celles de sa guerre (mauvaise guerre ou mauvaise date ?)", hors_periode),
    ]


# --- Chiffres

def _effectifs():
    G = "Chiffres des batailles"
    es = list(Effectif.objects.select_related("bataille"))

    def liens_e(e):
        return [fiche(e.bataille), ("chiffre (admin)", admin(e)[1])]

    par_camp = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for e in es:
        v = par_camp[(e.bataille, e.camp)][e.categorie]
        v[0] += e.valeur_min
        v[1] += e.valeur_max
    pertes_sup, morts_sup = [], []
    for (b, camp), c in par_camp.items():
        mini = lambda k: c[k][0] if k in c else 0
        forces = sum(c[k][1] for k in (C.HOMMES, C.RENFORTS) if k in c)
        pertes = max(mini(C.MORTS) + mini(C.BLESSES), mini(C.MORTS_BLESSES), mini(C.MORTS)) \
            + mini(C.DISPARUS) + mini(C.PRISONNIERS)
        pertes = max(pertes, mini(C.PERTES))
        liens = [fiche(b), ("chiffres (admin)", reverse("admin:batailles_effectif_changelist") + f"?bataille__id__exact={b.pk}")]
        if forces and pertes > forces * 1.1:
            pertes_sup.append(Cas(f"{b.nom}, camp {camp} : {nombre(pertes)} pertes pour {nombre(forces)} hommes engagés", liens))
        if C.MORTS in c and C.MORTS_BLESSES in c and c[C.MORTS][0] > c[C.MORTS_BLESSES][1]:
            morts_sup.append(Cas(f"{b.nom}, camp {camp} : {nombre(c[C.MORTS][0])} morts pour {nombre(c[C.MORTS_BLESSES][1])}"
                                 " morts ou blessés", liens))
    return [
        Controle(G, "min_sup_max", "Fourchette inversée (minimum > maximum)",
                 [Cas(f"{e.bataille.nom}, camp {e.camp} : {e.get_categorie_display()} {nombre(e.valeur_min)} > {nombre(e.valeur_max)}"
                      f" — « {e.texte[:80]} »", liens_e(e)) for e in es if e.valeur_min > e.valeur_max]),
        Controle(G, "section_categorie", "Catégorie rangée dans la mauvaise section (forces / pertes)",
                 [Cas(f"{e.bataille.nom}, camp {e.camp} : « {e.get_categorie_display()} » dans « {e.get_section_display()} »"
                      f" — « {e.texte[:80]} »", liens_e(e))
                  for e in es if (e.section == Effectif.Section.FORCES) != (e.categorie in CATEGORIES_FORCES)
                  # Navires perdus (coulés, pris) : pas de catégorie à part, rangés en « navires » dans les pertes
                  and not (e.section == Effectif.Section.PERTES and e.categorie == C.NAVIRES)]),
        Controle(G, "chiffre_enorme", "Chiffre invraisemblable pour un seul camp",
                 [Cas(f"{e.bataille.nom}, camp {e.camp} : {nombre(e.valeur_max)} {e.get_categorie_display().lower()}"
                      f" — « {e.texte[:80]} »", liens_e(e)) for e in es if e.valeur_max > PLAFONDS.get(e.categorie, 10**9)]),
        Controle(G, "camp_inexistant_chiffre", "Chiffre d'un camp absent de l'infobox",
                 [Cas(f"{e.bataille.nom} : camp {e.camp}, l'infobox en a {len(e.bataille.camps or [])}", liens_e(e))
                  for e in es if e.camp > len(e.bataille.camps or [])]),
        Controle(G, "pertes_sup_forces", "Pertes (minimum) supérieures de plus de 10 % aux forces engagées (maximum)", pertes_sup),
        Controle(G, "morts_sup_morts_blesses", "Plus de morts que de « morts ou blessés »", morts_sup),
    ]


# --- Traités

def _traites():
    G = "Traités"
    ts = list(Traite.objects.select_related("guerre"))
    bornes = {}
    for gid, d in Bataille.objects.exclude(date_debut=None).exclude(guerre=None).values_list("guerre_id", "date_debut"):
        bas, haut = bornes.get(gid, (d, d))
        bornes[gid] = (min(bas, d), max(haut, d))
    return [
        Controle(G, "traite_hors_periode", "Traité daté hors de 1789–1830 ou sans date",
                 [Cas(f"{t.nom} : {fr(t.date) if t.date else 'sans date'}", [fiche(t), admin(t)])
                  for t in ts if not t.date or not 1789 <= t.date.year <= 1830]),
        Controle(G, "traite_hors_guerre", "Traité signé plus de 2 ans avant ou après les batailles de sa guerre",
                 [Cas(f"{t.nom} ({fr(t.date)}) rattaché à « {t.guerre.nom} » (batailles de {bornes[t.guerre_id][0].year}"
                      f" à {bornes[t.guerre_id][1].year})", [fiche(t), admin(t)])
                  for t in ts if t.date and t.guerre_id in bornes
                  and not bornes[t.guerre_id][0] - timedelta(days=730) <= t.date <= bornes[t.guerre_id][1] + timedelta(days=730)]),
    ]


# --- Doublons

def _doublons():
    G = "Doublons possibles"
    groupes = defaultdict(list)
    for m in Militaire.objects.exclude(date_naissance=None):
        groupes[(simplifier(m.nom), m.date_naissance.year)].append(m)
    homonymes = [Cas(" / ".join(f"{m.nom} ({m.wikidata_id})" for m in ms), [l for m in ms for l in liens_m(m)])
                 for ms in groupes.values() if len(ms) > 1]
    # Batailles : même nom (hors précision entre parenthèses) et même date, ou même jour à moins de 2 km
    bs = list(Bataille.objects.all())
    par_nom = defaultdict(list)
    for b in bs:
        par_nom[simplifier(re.sub(r"\s*\(.*?\)", "", b.nom))].append(b)
    doubles = [Cas(" / ".join(f"{b.nom} ({fr(b.date_debut)})" for b in liste), [fiche(b) for b in liste])
               for liste in par_nom.values() if len(liste) > 1 and len({b.date_debut for b in liste}) < len(liste)]
    par_date = defaultdict(list)
    for b in bs:
        if b.date_debut:
            par_date[b.date_debut].append(b)
    for d, liste in par_date.items():
        for i, a in enumerate(liste):
            for b in liste[i + 1:]:
                if a.a_coordonnees and b.a_coordonnees and km((a.latitude, a.longitude), (b.latitude, b.longitude)) < 2:
                    doubles.append(Cas(f"{a.nom} et {b.nom} : même jour ({fr(d)}), à moins de 2 km", [fiche(a), fiche(b)]))
    return [
        Controle(G, "militaires_homonymes", "Militaires de même nom nés la même année", homonymes),
        Controle(G, "batailles_doublons", "Batailles en double (même nom et même date, ou même jour au même endroit)", doubles),
    ]
