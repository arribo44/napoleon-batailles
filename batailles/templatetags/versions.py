"""{% static_v 'batailles/style.css' %} : comme {% static %}, avec ?v=<date de modification du fichier>.

Le navigateur recharge ainsi un fichier CSS ou JS dès qu'il a changé, au lieu de garder l'ancien en cache.
"""

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def static_v(chemin):
    url = static(chemin)
    fichier = finders.find(chemin)
    if fichier:
        from pathlib import Path
        url += f"?v={int(Path(fichier).stat().st_mtime)}"
    return url
