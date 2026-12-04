"""Relier des militaires aux batailles d'après le texte des articles Wikipédia.

L'infobox d'une bataille ne cite que les commandants en chef, et Wikidata (P607) est incomplet.
Deux sources complémentaires :

1. Article de la bataille (hors infobox) : personnes liées dans le récit (« la division Friant »,
   « la brigade du général Morand »), dans les sections qui racontent la bataille (pas « Contexte »,
   « Conséquences », « Postérité »…). Une personne n'est retenue que si Wikidata en fait un militaire
   (grade P410, arme P241, conflit P607 ou profession militaire P106) vivant et adulte à la date de la bataille.
   Les militaires absents de la base sont ajoutés (option `ajouter`).

2. Article du militaire :
   - ligne « Faits d'armes » (ou « Batailles », « Engagements ») de son infobox : source la plus sûre ;
   - phrases du corps de l'article qui lient une bataille de la base et parlent de lui (son nom, ou « il »),
     datées (si la phrase l'est) à moins d'un an de la bataille, et pendant sa vie adulte.

Un lien existant (infobox de la bataille, Wikidata) n'est jamais remplacé. La phrase ou la ligne d'infobox
qui fonde le lien est gardée (`Participation.extrait`).
"""

import datetime
import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, Tag

from . import wikimedia as w
from .importation import _camp_par_nationalite, enregistrer_militaire
from .models import Bataille, Militaire, Participation, Personne

S = Participation.Source

RE_SECTION_HORS = re.compile(
    r"contexte|prélude|préliminaire|origine|cause|conséquence|suites?\b|postérité|historiographie|mémoire|"
    r"culture|\bart\b|littérature|cinéma|film|hommage|commémoration|reconstitution|notes|références|"
    r"bibliographie|liens externes|voir aussi|annexes|articles connexes|sources|galerie|sommaire", re.I)
# « Contexte › Le plan et le dispositif français » raconte qui commande quoi : gardé
RE_SECTION_UTILE = re.compile(r"dispositif|forces|ordre de bataille|effectifs|plan\b|déploiement|armées? en présence", re.I)
RE_SECTION_FIN = re.compile(r"notes|références|bibliographie|liens externes|voir aussi|annexes|articles connexes|sources|sommaire", re.I)
RE_LIGNE_FAITS = re.compile(r"faits d'armes|faits d’armes|^batailles?$|engagements|^combats?$", re.I)
RE_TITRE_BATAILLE = re.compile(r"^(Bataille|Combat|Siège|Prise|Passage|Affaire|Journée|Campagne)s?\b")
RE_PROFESSION_MILITAIRE = re.compile(r"militaire|officier|soldat|général|amiral|marin|cavalier|chef d'armée|chef de guerre", re.I)
RE_PHRASE = re.compile(r"(?<=[.!?»])\s+(?=[A-ZÀÂÉÈÊÎÔÛÇ«])")
AGE_MIN = 14


@dataclass
class Personne_:
    """Militaire candidat (en base ou non) : ce qu'il faut pour le relier."""
    qid: str
    nom: str
    titre: str = ""
    naissance: datetime.date = None
    deces: datetime.date = None
    nationalites: list = field(default_factory=list)
    ent: dict = None
    militaire: Militaire = None
    # Né ou mort avant notre ère (Hannibal, Léonidas…) : Wikidata date ces personnes en années négatives,
    # que date_de ne sait pas lire ; sans cela, elles passeraient pour vivantes à toutes les batailles
    antique: bool = False


@dataclass
class Proposition:
    personne: Personne_
    bataille: Bataille
    source: str
    extrait: str
    camp: int = None


def _norm(texte):
    import unicodedata
    texte = unicodedata.normalize("NFKD", texte.replace("’", "'")).encode("ascii", "ignore").decode().lower()
    return texte


def _vivant(p, b):
    if p.antique:
        return False
    d = b.date_debut
    if not d:
        return True
    if p.naissance and p.naissance > d - datetime.timedelta(days=365 * AGE_MIN):
        return False
    return not (p.deces and p.deces < d)


def _personne_depuis_ent(q, e, militaire=None):
    return Personne_(qid=q, nom=w.libelle(e), titre=w.titre_frwiki(e), naissance=w.date_de(e, "P569"),
                     deces=w.date_de(e, "P570"), nationalites=w.qids_de(e, "P27"), ent=e, militaire=militaire,
                     antique=any((v or {}).get("time", "").startswith("-")
                                 for prop in ("P569", "P570") for v in w.valeurs(e, prop)))


class Liaison:
    """Collecte les propositions, puis les enregistre (ou les affiche seulement, en mode essai)."""

    def __init__(self, journal=print):
        self.journal = journal
        self.batailles = {b.wikidata_id: b for b in Bataille.objects.all()}
        self.par_titre = {b.wikipedia_titre: b for b in self.batailles.values() if b.wikipedia_titre}
        self.existantes = set(Participation.objects.values_list("militaire__wikidata_id", "bataille_id"))
        self.militaires = {m.wikidata_id: m for m in Militaire.objects.all()}
        self.propositions = {}   # (qid, bataille_pk) -> Proposition
        self._camps = {}          # bataille_pk -> [set(QID des belligérants) par camp]

    # ------------------------------------------------------------------ outils

    def camps(self, b):
        if b.pk not in self._camps:
            camps = (b.infobox or {}).get("camps", [])
            titres = {t for c in camps for t in c.get("belligérants", {}).get("liens", [])}
            qid_de = w.titres_vers_qids(titres) if titres else {}
            self._camps[b.pk] = [{qid_de[t] for t in c.get("belligérants", {}).get("liens", []) if t in qid_de}
                                 | set(c.get("belligérants", {}).get("qids", []))  # infobox lue dans le texte
                                 for c in camps]
        return self._camps[b.pk]

    def proposer(self, p, b, source, extrait):
        cle = (p.qid, b.pk)
        if (p.qid, b.pk) in self.existantes or not _vivant(p, b):
            return False
        if cle in self.propositions:
            # L'infobox de la personne prime sur une phrase
            if source == S.ARTICLE_PERSONNE and self.propositions[cle].source != S.ARTICLE_PERSONNE:
                self.propositions[cle].extrait += "\n" + extrait
            return False
        camp = _camp_par_nationalite(p.nationalites, self.camps(b))
        self.propositions[cle] = Proposition(p, b, source, extrait[:2000], camp)
        return True

    # ------------------------------------------------------------------ 1. article de la bataille

    @staticmethod
    def _liens_personnes(html, cites, ordre_de_bataille=False, prefixe=""):
        """Ajoute à `cites` {titre lié: phrase} les liens du récit (ou de tout un article « Ordre de bataille »)."""
        soup = BeautifulSoup(html, "html.parser")
        racine = soup.select_one("div.mw-parser-output") or soup
        ordres = sorted({t for a in racine.find_all("a", href=True)
                         if (t := w.titre_depuis_href(a["href"])) and t.startswith("Ordre de bataille")})
        for x in racine.select("div.infobox_v3, div.infobox_v2, table.infobox_v2, .infobox, .navbox, .bandeau-portail, "
                               "sup.reference, .references, .reflist, .metadata, .hatnote, style"):
            x.decompose()
        h2 = h3 = ""
        for el in racine.find_all(["h2", "h3", "h4", "p", "li", "dd", "td"]):
            if el.name in ("h2", "h3", "h4"):
                titre = el.get_text(" ", strip=True)
                h2, h3 = (titre, "") if el.name == "h2" else (h2, titre)
                continue
            if RE_SECTION_FIN.search(h2) or RE_SECTION_FIN.search(h3):
                continue
            if not ordre_de_bataille and (RE_SECTION_HORS.search(h3) or (
                    RE_SECTION_HORS.search(h2) and not RE_SECTION_UTILE.search(h3))):
                continue
            texte = re.sub(r"\s+", " ", el.get_text(" ")).strip()
            phrases = RE_PHRASE.split(texte)
            for a in el.find_all("a", href=True):
                t = w.titre_depuis_href(a["href"])
                if not t or t in cites or RE_TITRE_BATAILLE.match(t) or t.startswith("Ordre de bataille"):
                    continue
                ancre = a.get_text(" ", strip=True)
                phrase = next((ph for ph in phrases if ancre and ancre in ph), texte)
                section = " › ".join(filter(None, (prefixe, h2, h3)))
                cites[t] = f"[{section}] {phrase}" if section else phrase
        return ordres

    def depuis_bataille(self, b):
        if not b.wikipedia_titre:
            return 0
        _, _, html = w.page_rendue(b.wikipedia_titre)
        cites = {}  # titre -> phrase
        ordres = self._liens_personnes(html, cites)
        # Articles « Ordre de bataille » de cette bataille (le bandeau de navigation les liste tous) :
        # « Ordre de bataille des unités françaises ayant participé à la bataille d'Austerlitz »
        cle = _norm(re.sub(r"^(Bataille|Combat|Siège|Prise) (de la |de l'|des |du |de |d')", "", b.wikipedia_titre)
                    .split(" (")[0])
        for titre in [t for t in ordres if cle and cle in _norm(t)]:
            try:
                _, _, html_ob = w.page_rendue(titre)
            except Exception as exc:
                self.journal(f"  {titre} illisible : {exc}")
                continue
            avant = len(cites)
            self._liens_personnes(html_ob, cites, ordre_de_bataille=True, prefixe=titre)
            self.journal(f"  + « {titre} » : {len(cites) - avant} liens")
        qid_de = w.titres_vers_qids(cites)
        qids = set(qid_de.values()) - {b.wikidata_id}
        ents = {q: e for q, e in w.entites(qids, props="claims|labels|sitelinks").items() if "missing" not in e}
        humains = {q: e for q, e in ents.items() if w.Q_HUMAIN in w.qids_de(e, "P31")}
        professions = {x for e in humains.values() for x in w.qids_de(e, "P106")}
        libs = {q: w.libelle(e) for q, e in w.entites(professions, props="labels").items()} if professions else {}

        def est_militaire(e):
            if any(w.valeurs(e, p) for p in ("P410", "P241", "P607")):
                return True
            return any(RE_PROFESSION_MILITAIRE.search(libs.get(x, "")) for x in w.qids_de(e, "P106"))

        n = 0
        phrase_de = {qid_de[t]: ph for t, ph in cites.items() if t in qid_de}
        for q, e in humains.items():
            if not est_militaire(e):
                continue
            p = _personne_depuis_ent(q, e, self.militaires.get(q))
            if self.proposer(p, b, S.ARTICLE_BATAILLE, phrase_de[q]):
                n += 1
        self.journal(f"[{b.nom}] article : {len(cites)} liens, {len(humains)} personnes, {n} participation(s) proposée(s)")
        return n

    # ------------------------------------------------------------------ 2. article du militaire

    def depuis_personne(self, p):
        if not p.titre:
            return 0
        from .chronologie import analyser_article

        try:
            _, _, html = w.page_rendue(p.titre)
        except Exception as exc:
            # Remontée à la commande, qui la compte comme un échec (code retour 1)
            raise RuntimeError(f"article {p.titre} illisible : {exc}") from exc
        candidats = []  # (titre lié, source, extrait)
        soup = BeautifulSoup(html, "html.parser")
        box = soup.select_one("div.infobox_v3, div.infobox_v2, table.infobox_v2")
        if box is not None:
            for tr in box.find_all("tr"):
                th, td = tr.find("th"), tr.find("td")
                if th and td and RE_LIGNE_FAITS.search(th.get_text(" ", strip=True)):
                    for a in td.find_all("a", href=True):
                        t = w.titre_depuis_href(a["href"])
                        if t:
                            candidats.append((t, S.ARTICLE_PERSONNE, f"Infobox de l'article, « {th.get_text(' ', strip=True)} »"))
        phrases, _, non_datees = analyser_article(html, avec_non_datees=True)
        nom_famille = (p.nom.split() or [""])[-1]
        motif = re.compile(r"\b(" + re.escape(nom_famille) + r"|il|Il)\b") if len(nom_famille) > 2 else re.compile(r"\b(il|Il)\b")
        for ph in phrases + non_datees:
            if not motif.search(ph["texte"]):
                continue
            for t in ph["liens"]:
                if t in self.par_titre or RE_TITRE_BATAILLE.match(t):
                    candidats.append((t, S.ARTICLE_PERSONNE, f"[{ph['section']}] {ph['texte']}", ph.get("date")))
        if not candidats:
            return 0
        titres = {c[0] for c in candidats}
        qid_de = {t: self.par_titre[t].wikidata_id for t in titres if t in self.par_titre}
        reste = [t for t in titres if t not in qid_de]
        if reste:
            qid_de.update(w.titres_vers_qids(reste))
        n = 0
        for c in candidats:
            b = self.batailles.get(qid_de.get(c[0]))
            if b is None:
                continue
            date = c[3] if len(c) > 3 else None
            if date and b.date_debut and abs((date - b.date_debut).days) > 366:
                continue  # « comme à Austerlitz, dix ans plus tôt »
            if self.proposer(p, b, c[1], c[2]):
                n += 1
        if n:
            self.journal(f"[{p.nom}] article : {n} bataille(s) proposée(s)")
        return n

    # ------------------------------------------------------------------ écriture

    def enregistrer(self, ajouter=True):
        """Crée les militaires manquants (si `ajouter`) et les participations. Renvoie (ajoutés, liens)."""
        nouveaux = {p.personne.qid: p.personne for p in self.propositions.values() if p.personne.militaire is None}
        refs = {r for p in nouveaux.values() for prop in ("P410", "P27", "P19") for r in w.qids_de(p.ent, prop)}
        labels = {q: w.libelle(e) for q, e in w.entites(refs, props="labels").items()} if (refs and ajouter) else {}
        ajoutes = []
        if ajouter:
            for q, p in nouveaux.items():
                p.militaire = enregistrer_militaire(q, p.ent, labels)
                Personne.objects.filter(wikidata_id=q, militaire__isnull=True).update(militaire=p.militaire)
                ajoutes.append(p.militaire)
        liens = []
        for prop in self.propositions.values():
            m = prop.personne.militaire
            if m is None:
                continue
            liens.append(Participation(militaire=m, bataille=prop.bataille, camp=prop.camp,
                                       role=Participation.Role.PARTICIPANT, source=prop.source, extrait=prop.extrait))
        Participation.objects.bulk_create(liens, ignore_conflicts=True)
        return ajoutes, liens

    def rapport(self):
        par_bataille = {}
        for prop in self.propositions.values():
            par_bataille.setdefault(prop.bataille, []).append(prop)
        lignes = []
        for b, props in sorted(par_bataille.items(), key=lambda x: x[0].date_debut or datetime.date.max):
            lignes.append(f"■ {b.nom} : {len(props)}")
            for prop in sorted(props, key=lambda x: x.personne.nom):
                p = prop.personne
                etat = "" if p.militaire else " [nouveau]"
                src = "personne" if prop.source == S.ARTICLE_PERSONNE else "bataille"
                lignes.append(f"   • {p.nom}{etat} — camp {prop.camp or '?'} — article de la {src} : "
                              f"{prop.extrait.splitlines()[0][:140]}")
        return "\n".join(lignes)
