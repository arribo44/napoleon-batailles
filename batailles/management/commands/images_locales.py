"""Copie locale des images Wikimedia (militaires, personnes, batailles, traités) dans media/commons/.

Le site affiche ensuite la copie locale (propriété `image` des modèles) : plus aucun appel à Wikimedia pour les
images. Une copie n'est faite qu'une fois par URL ; si l'image d'une fiche change (nouvel import), la nouvelle
est téléchargée au passage suivant (le batch relance la commande, étape « images »).

Téléchargement poli : une image à la fois, avec le User-Agent du projet, en respectant les « 429 » de Wikimedia.
Les URL Special:FilePath sont d'abord converties en URL directes (vignettes_commons).

Les images de Wikimedia Commons sont sous licences libres qui demandent de citer l'auteur : media/ n'est pas
versionné ; à publier, créditer les images (lien vers leur page Commons).

    python manage.py images_locales            # télécharge ce qui manque
    python manage.py images_locales --essai    # compte seulement
"""

import time
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

from batailles import wikimedia as w
from batailles.models import Bataille, Militaire, Personne, Traite, chemin_image_commons

MODELES = (Militaire, Personne, Bataille, Traite)
PAUSE = 0.2


class Command(BaseCommand):
    help = "Copie locale (media/commons/) des images Wikimedia des militaires, personnes, batailles et traités"

    def add_arguments(self, parser):
        parser.add_argument("--essai", action="store_true", help="Compter sans télécharger")

    def handle(self, *args, essai=False, **options):
        if not essai:
            call_command("vignettes_commons", stdout=self.stdout)
        racine = Path(settings.MEDIA_ROOT)
        # URL -> objets qui l'utilisent (un même portrait sert à un militaire et à sa fiche Personne…)
        par_url, a_jour = {}, 0
        for modele in MODELES:
            for o in modele.objects.exclude(image_url="").only("pk", "image_url", "image_locale"):
                if not o.image_url.startswith("http"):
                    continue
                chemin = chemin_image_commons(o.image_url)
                if o.image_locale == chemin and (racine / chemin).exists():
                    a_jour += 1
                    continue
                par_url.setdefault(o.image_url, []).append(o)
        self.stdout.write(f"{a_jour} image(s) déjà en local, {len(par_url)} URL à traiter")
        if essai:
            return

        faites, erreurs = 0, []
        for n, (url, objets) in enumerate(par_url.items(), 1):
            chemin = chemin_image_commons(url)
            fichier = racine / chemin
            if not fichier.exists():
                try:
                    self.telecharger(url, fichier)
                except Exception as ex:  # image supprimée de Commons, réseau…
                    erreurs.append(f"{url} : {ex}")
                    continue
            for o in objets:
                type(o).objects.filter(pk=o.pk).update(image_locale=chemin)
            faites += 1
            if n % 200 == 0:
                self.stdout.write(f"  {n} / {len(par_url)}")
        taille = sum(f.stat().st_size for f in (racine / "commons").rglob("*") if f.is_file()) if (racine / "commons").exists() else 0
        self.stdout.write(self.style.SUCCESS(
            f"{faites} image(s) copiée(s) en local, {len(erreurs)} échec(s) ; media/commons : {taille / 1e6:.0f} Mo"))
        for e in erreurs[:30]:
            self.stdout.write(f"  - {e}")

    def telecharger(self, url, fichier, essais=6):
        for tentative in range(essais):
            time.sleep(PAUSE)
            r = w.session().get(url, timeout=60)
            if r.status_code == 429 or r.status_code >= 500:
                attente = r.headers.get("Retry-After", "")
                time.sleep(int(attente) if attente.isdigit() else 5 * (tentative + 1))
                continue
            r.raise_for_status()
            if not r.headers.get("Content-Type", "").startswith("image/"):
                raise ValueError(f"pas une image ({r.headers.get('Content-Type')})")
            fichier.parent.mkdir(parents=True, exist_ok=True)
            temporaire = fichier.with_suffix(fichier.suffix + ".part")
            temporaire.write_bytes(r.content)
            temporaire.replace(fichier)
            return
        r.raise_for_status()
        raise RuntimeError("trop de refus (429)")
