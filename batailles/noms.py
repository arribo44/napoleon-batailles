"""Tri alphabétique des personnes par nom de famille, puis prénom.

Les noms sont stockés tels que dans Wikipédia : « Prénom(s) Nom » (« Louis Friant », « André-Suzanne d'Albon »,
« Adam Johann von Bennigsen »). Le nom de famille est pris au dernier mot, avec les particules qui le précèdent
(« de La Championnière », « van Suchtelen ») ; les particules en minuscules (de, d', von, van…) ne comptent pas
pour le tri, comme dans les dictionnaires : « d'Albon » est rangé à A, « von Bennigsen » à B. Les articles
capitalisés font partie du nom (« La Championnière » à L). Les noms de règne (« Charles XIV Jean de Suède »)
sont rangés au prénom. Heuristique : les noms composés sans particule
(« Poissonnier Desperrières ») sont rangés au dernier mot.
"""

import re
import unicodedata

PARTICULES = {"de", "d'", "du", "des", "la", "le", "von", "van", "der", "den", "ten", "zu", "di", "da", "del", "dos", "y"}
PARTICULES_IGNOREES = {"de", "d'", "von", "van", "der", "den", "ten", "zu", "di", "da", "del", "dos", "y"}


# Lettres que la décomposition Unicode ne ramène pas à une lettre de base
LETTRES = str.maketrans({"ł": "l", "ø": "o", "đ": "d", "ß": "ss", "æ": "ae", "œ": "oe"})
# Nom de règne (« Charles X », « Charles XIV Jean de Suède », « Napoléon Ier ») : rangé au prénom
NUMERO_REGNE = re.compile(r"^[IVXL]+(er|re|e)?$")


def simplifier(s):
    """Minuscules sans accents, pour comparer ou trier des textes."""
    return "".join(c for c in unicodedata.normalize("NFD", s.lower().translate(LETTRES)) if not unicodedata.combining(c))


def nom_et_prenom(nom):
    """(nom de famille, prénoms) d'un nom « Prénom(s) Nom »."""
    nom = re.sub(r"\s*\(.*?\)\s*", " ", nom).replace("’", "'").strip()
    mots = nom.split()
    if len(mots) < 2:
        return nom, ""
    i = len(mots) - 1
    while i > 1 and mots[i - 1].lower() in PARTICULES:
        i -= 1
    famille, prenoms = mots[i:], mots[:i]
    # « d'Albon » collé en un seul mot
    if len(famille) == 1 and famille[0].lower().startswith("d'") and len(famille[0]) > 2:
        famille = ["d'", famille[0][2:]]
    return " ".join(famille), " ".join(prenoms)


def cle_tri(nom):
    """Clé de tri : nom de famille sans particule minuscule, puis prénoms, sans accents ni casse."""
    if any(NUMERO_REGNE.match(m) for m in nom.split()[1:]):
        return (simplifier(nom), "")
    famille, prenoms = nom_et_prenom(nom)
    mots = famille.split()
    while len(mots) > 1 and mots[0] in PARTICULES_IGNOREES:
        mots = mots[1:]
    return (simplifier(" ".join(mots)).replace("'", ""), simplifier(prenoms))
