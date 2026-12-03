"""Remplace les URL Special:FilePath des images par l'URL directe de leur vignette Wikimedia.

Une page qui affiche des centaines de portraits (Militaires) en Special:FilePath se fait limiter par Wikimedia
(HTTP 429) : des images pourtant présentes ne s'affichent pas. L'URL directe (upload.wikimedia.org) est servie
par le cache de Wikimedia, en une requête. Appels à l'API Commons par lots de 50, à travers le cache Wikimedia.
Les imports écrivent des URL Special:FilePath : le batch relance cette commande à la fin (étape « vignettes »).

    python manage.py vignettes_commons
"""

import collections
import re
from urllib.parse import unquote

from django.core.management.base import BaseCommand

from batailles import wikimedia as w
from batailles.models import Bataille, Militaire, Personne, Traite

RE_FILEPATH = re.compile(re.escape(w.COMMONS_FILEPATH) + r"([^?]+)(?:\?width=(\d+))?")


class Command(BaseCommand):
    help = "URL directes des vignettes Wikimedia Commons à la place de Special:FilePath"

    def handle(self, *args, **options):
        for modele in (Militaire, Personne, Bataille, Traite):
            objets = list(modele.objects.filter(image_url__startswith=w.COMMONS_FILEPATH).only("pk", "image_url"))
            par_largeur = collections.defaultdict(list)
            for o in objets:
                m = RE_FILEPATH.match(o.image_url)
                if m:
                    par_largeur[int(m.group(2) or 400)].append((o, unquote(m.group(1)).replace("_", " ")))
            modifies = []
            for largeur, liste in par_largeur.items():
                urls = w.vignettes([f for _, f in liste], largeur)
                for o, f in liste:
                    if url := urls.get(f):
                        o.image_url = url
                        modifies.append(o)
            modele.objects.bulk_update(modifies, ["image_url"], batch_size=500)
            self.stdout.write(f"{modele._meta.verbose_name_plural} : {len(modifies)} / {len(objets)} image(s) en URL directe")
