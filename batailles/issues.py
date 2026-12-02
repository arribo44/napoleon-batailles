"""Issue d'une bataille du point de vue français, d'après le texte « Issue » de l'infobox.

Quatre classes : « victoire » (victoire française), « defaite » (victoire de l'adversaire, échec ou
capitulation française), « indecise » (indécise, statu quo) et « inconnue » (pas d'issue dans l'infobox).

Le texte est libre (« Victoire française décisive », « Victoire des coalisés », « Victoire républicaine »,
« 1re : victoire franco-espagnole »…) : on ne lit que la première ligne, avec des règles dans cet ordre :
1. indécision explicite ;
2. échec ou capitulation française ;
3. victoire dont le vainqueur est français (française, des Français, républicaine, franco-…, ou danoise :
   le Danemark est l'allié de la France de 1807 à 1814) ;
   « impériale » ne désigne la France qu'à partir de 1804 (avant, c'est le Saint-Empire) ;
4. défaite d'un adversaire nommé (« défaite autrichienne ») : victoire française ;
5. toute autre victoire ou défaite : celle de l'adversaire.
"""

import re

VICTOIRE, DEFAITE, INDECISE, INCONNUE = "victoire", "defaite", "indecise", "inconnue"
LIBELLES = {VICTOIRE: "Victoire française", DEFAITE: "Défaite française", INDECISE: "Indécise", INCONNUE: "Non renseignée"}

_INDECISE = re.compile(r"^\s*(ind[ée]cis|incertain|statu quo|non concluant|match nul|abandon du combat)|victoire ind[ée]cise|sans vainqueur")
_ECHEC = re.compile(r"[ée]chec (des fran[çc]ais|fran[çc]ais|de l'op[ée]ration)|capitulation fran[çc]aise|d[ée]faite fran[çc]aise|(retraite|retrait) (fran[çc]aise|des fran[çc]ais)")
_FRANCAIS = re.compile(r"(victoire|capture|succ[eè]s)[^.;]*?(fran[çc]ais|franco-|r[ée]publicain|de l'arm[ée]e r[ée]volutionnaire|danoise|des danois)")
_IMPERIALE = re.compile(r"victoire[^.;]*?imp[ée]riale")
_DEFAITE_ADVERSE = re.compile(r"d[ée]faite (des )?(autrich|prussi|russ|britann|anglais|espagnol|ottoman|coalis|alli|napolitain|sarde|portugais|su[ée]dois)")
_ISSUE = re.compile(r"victoire|d[ée]faite|[ée]chec|capitulation|reddition")


def classer_issue(texte, annee=None):
    """Classe le texte d'issue d'une infobox : 'victoire', 'defaite', 'indecise' ou 'inconnue'."""
    ligne = (texte or "").strip().split("\n")[0].lower()
    if not ligne:
        return INCONNUE
    if _INDECISE.search(ligne):
        return INDECISE
    if _ECHEC.search(ligne):
        return DEFAITE
    if _FRANCAIS.search(ligne):
        return VICTOIRE
    if _IMPERIALE.search(ligne) and annee and annee >= 1804:
        return VICTOIRE
    if _DEFAITE_ADVERSE.search(ligne):
        return VICTOIRE
    if _ISSUE.search(ligne):
        return DEFAITE
    return INCONNUE
