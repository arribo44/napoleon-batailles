"""{% pastille guerre %} : petite marque de la couleur d'une guerre (hachurée au-delà des 8 teintes)."""

from django import template
from django.utils.html import format_html

from batailles.couleurs import couleur_guerre

register = template.Library()


@register.simple_tag
def pastille(guerre):
    t = couleur_guerre(guerre)
    return format_html('<span class="pastille{}" style="--c:{}" aria-hidden="true"></span>',
                       " hachure" if t["hachure"] else "", t["couleur"])
