"""Compteurs de l'encadré « À contrôler » de l'accueil de l'admin (templates/admin/index.html)."""

from django import template

from batailles.models import Effectif, Militaire

register = template.Library()


@register.simple_tag
def a_controler():
    return {
        "a_verifier": Effectif.objects.filter(a_verifier=True).count(),
        "valides": Effectif.objects.filter(valide=True).count(),
        "deces_inconnus": Militaire.objects.filter(type_deces="inconnu").count(),
    }
