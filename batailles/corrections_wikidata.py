"""Erreurs de Wikidata corrigées pour ce site, appliquées à chaque lecture d'une entité (wikimedia.entites).

Le cache Wikimedia garde les données telles que reçues ; la correction est refaite à chaque lecture, si bien que
tous les imports (fiche, entourage, liaison…) voient la valeur corrigée.

QID -> {propriété: [QID des valeurs justes]} : remplace toutes les valeurs de la propriété.
"""

CORRECTIONS = {
    # Pierre Victor de Besenval de Brünstatt (1721-1791) : Wikidata lui donne pour père son grand-père
    # Jean Victor Pierre Joseph Besenval (1638-1713). Son père est Jean Victor de Besenval de Brünstatt
    # (1671-1736), qui le compte d'ailleurs parmi ses enfants (P40) dans Wikidata.
    "Q115906": {"P22": ["Q135430"]},
}


def _declaration(prop, qid):
    return {"mainsnak": {"snaktype": "value", "property": prop,
                         "datavalue": {"type": "wikibase-entityid", "value": {"entity-type": "item", "id": qid}}},
            "type": "statement", "rank": "normal"}


def corriger(qid, ent):
    """Entité `ent` avec les corrections de `qid` (copie ; l'entité du cache n'est pas modifiée)."""
    regles = CORRECTIONS.get(qid)
    if not regles or "claims" not in ent:
        return ent
    claims = dict(ent["claims"])
    for prop, valeurs in regles.items():
        claims[prop] = [_declaration(prop, v) for v in valeurs]
    return {**ent, "claims": claims}
