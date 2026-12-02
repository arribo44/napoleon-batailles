from django import template

register = template.Library()


def _nombre(n, decimales=0):
    texte = f"{n:,.{decimales}f}".replace(",", " ").replace(".", ",")
    return texte


@register.filter
def valeur(v):
    """{"min": 10000, "max": 12000} -> « 10 000 – 12 000 » ; None -> « — »."""
    if not v:
        return "—"
    if v["min"] == v["max"]:
        return _nombre(v["min"])
    return f"{_nombre(v['min'])} – {_nombre(v['max'])}"


@register.filter
def taux(v):
    if not v:
        return "—"
    if v["min"] == v["max"]:
        return f"{_nombre(v['min'], 1)} %"
    return f"{_nombre(v['min'], 1)} – {_nombre(v['max'], 1)} %"


@register.filter
def fourchette(liste):
    """[min, max] -> « 10 000 – 12 000 »."""
    return valeur({"min": liste[0], "max": liste[1]}) if liste and (liste[0] or liste[1]) else "—"
