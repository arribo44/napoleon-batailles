"""Couleur de chaque guerre (liste des batailles, carte, fiche).

Palette catégorielle de référence à 8 teintes, vérifiée sur le fond du site (#f7f4ec) : aucune teinte
n'est inventée au-delà de 8. La couleur suit la guerre (clé : QID Wikidata), jamais son rang, pour
qu'un filtre ne repeigne pas les autres guerres.

Sur la carte, toutes les couleurs se côtoient : certaines paires restent proches (rouge / orange,
et vert / orange pour les daltoniens). D'où ces choix :
- les guerres qui se chevauchent sur le terrain ont des teintes très différentes
  (1re et 2e coalitions, en Italie et sur le Rhin : bleu et orange) ;
- les deux guerres au-delà de 8 reprennent la teinte d'une guerre éloignée dans le temps et l'espace,
  avec un motif hachuré (seconde marque distinctive) ;
- la couleur n'est jamais seule : le nom de la guerre l'accompagne (liste, bulle, légende),
  et le filtre « Guerre » affiche une guerre à la fois.
"""

BLEU, ORANGE, AQUA, JAUNE, MAGENTA, VERT, VIOLET, ROUGE = (
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
GRIS = "#8a8a8a"  # « Autres » : petites guerres hors des dix principales

# QID Wikidata de la guerre -> (couleur, hachuré)
COULEURS_GUERRES = {
    "Q18817": (BLEU, False),      # Première Coalition (1792-1797) : Flandres, Rhin, Italie, Pyrénées
    "Q26749": (ORANGE, False),    # Deuxième Coalition (1798-1801) : Italie, Suisse, Allemagne, Égypte
    "Q249232": (AQUA, False),     # Troisième Coalition (1805) : Allemagne, Autriche, Italie
    "Q605977": (VIOLET, False),   # Quatrième Coalition (1806-1807) : Prusse, Pologne
    "Q152499": (JAUNE, False),    # Guerre d'indépendance espagnole (1808-1814) : péninsule Ibérique
    "Q684324": (MAGENTA, False),  # Cinquième Coalition (1809) : Bavière, Autriche, Tyrol
    "Q179250": (VERT, False),     # Campagne de Russie (1812)
    "Q138107": (ROUGE, False),    # Sixième Coalition (1813-1814) : Allemagne, France
    "Q2724511": (VIOLET, True),   # Septième Coalition (1815) : Belgique (loin de la Pologne de 1807)
    "Q689128": (AQUA, True),      # Révolution haïtienne : Saint-Domingue (loin de l'Europe de 1805)
}


def couleur_guerre(guerre):
    """{"couleur": hex, "hachure": bool} d'une guerre (ou de l'absence de guerre)."""
    couleur, hachure = COULEURS_GUERRES.get(getattr(guerre, "wikidata_id", None), (GRIS, False))
    return {"couleur": couleur, "hachure": hachure}
