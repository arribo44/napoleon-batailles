"""Cas signalés par les contrôles de cohérence (coherence.py), examinés et jugés normaux.

Ils ne comptent plus dans le rapport /controle/ ni dans la commande verifier_coherence ; la page les liste à part,
avec la raison. Clé : code du contrôle, puis identifiant Wikidata de la fiche.
"""

VERIFIES = {
    "age_deces": {
        "Q4236736": "Vassili Kotchetkov : soldat russe des guerres de la Coalition, mort à 107 ans (longévité réelle).",
    },
    "combat_sans_bataille": {
        "Q3140260": "Honoré Vial : tué à Leipzig le 18 octobre 1813 ; fiche vérifiée, rien à corriger.",
    },
}
