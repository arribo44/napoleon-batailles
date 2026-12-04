"""{{ bataille|date_debut }} : date de début d'une bataille, sans le jour quand seul le mois est connu."""

from django import template
from django.utils.formats import date_format

register = template.Library()


@register.filter
def date_debut(bataille):
    d = bataille.date_debut
    if not d:
        return ""
    return date_format(d, "F Y" if getattr(bataille, "precision_debut", 11) == 10 else "j F Y")
