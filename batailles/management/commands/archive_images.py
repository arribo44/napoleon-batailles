"""Archive zip des copies locales des images Wikimedia (media/commons/), avec leurs crédits, pour une release GitHub.

    python manage.py archive_images images-commons.zip

L'archive contient les images utilisées par la base (rangées comme dans media/ : commons/xx/fichier.jpg) et :
- CREDITS.tsv : pour chaque image, le fichier Commons, sa page, l'auteur, la licence et l'adresse de la licence,
  lus sur Commons (extmetadata, à travers le cache Wikimedia) ;
- LISEZMOI.txt : l'installation et les conditions de réutilisation.

Elle se décompresse dans media/ :  unzip -q images-commons.zip -d media/
Les portraits ajoutés à la main (media/portraits/) n'y sont pas : leurs droits sont à vérifier un par un.
"""

import html
import re
import zipfile
from pathlib import Path
from urllib.parse import unquote

from django.conf import settings
from django.core.management.base import BaseCommand

from batailles import wikimedia as w
from batailles.models import Bataille, Militaire, Personne, Traite, chemin_image_commons

LISEZMOI = """Images des fiches du site « Hommes et batailles de la Révolution française et du 1er Empire »
https://github.com/arribo44/napoleon-batailles

Installation, depuis le dossier du projet :
    unzip -q images-commons.zip -d media/

Les images viennent de Wikimedia Commons (https://commons.wikimedia.org). Chacune garde la licence choisie par son
auteur (domaine public, CC BY, CC BY-SA…). Le fichier CREDITS.tsv donne, pour chaque image : son chemin dans cette
archive, le fichier et la page Commons, l'auteur, la licence et l'adresse de son texte. Toute réutilisation doit
respecter ces licences, en particulier citer l'auteur et la licence quand elle l'exige.

{n} images, état au {date}.
"""


def fichier_commons(url):
    """Nom du fichier Commons d'une URL d'image (vignette, original ou Special:FilePath)."""
    chemin = unquote(url.split("?")[0])
    if "Special:FilePath/" in chemin:
        return chemin.split("Special:FilePath/", 1)[1].replace(" ", "_")
    parties = chemin.split("/")
    if "thumb" in parties:  # …/commons/thumb/9/91/Fichier.jpg/500px-Fichier.jpg
        return parties[parties.index("thumb") + 3]
    return parties[-1]


def texte(v):
    """Valeur extmetadata en texte brut (l'auteur est souvent un lien HTML)."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", v or ""))).strip()


def credits(fichiers, journal):
    """{fichier Commons: {auteur, licence, url_licence}}, par lots de 50, à travers le cache Wikimedia."""
    res = {}
    lots = list(w.chunks(sorted(fichiers), 50))
    for i, lot in enumerate(lots, 1):
        r = w.api_cache(w.COMMONS_API, {
            "action": "query", "format": "json", "prop": "imageinfo", "iiprop": "extmetadata",
            "iiextmetadatafilter": "Artist|Credit|LicenseShortName|LicenseUrl|UsageTerms",
            "titles": "|".join("File:" + f for f in lot)})
        q = r.get("query", {})
        renvoi = {n["to"]: n["from"] for n in q.get("normalized", [])}
        for page in q.get("pages", {}).values():
            meta = (page.get("imageinfo") or [{}])[0].get("extmetadata", {})
            val = {k: texte(v.get("value")) for k, v in meta.items()}
            res[renvoi.get(page["title"], page["title"])[5:].replace(" ", "_")] = {
                "auteur": val.get("Artist") or val.get("Credit", ""),
                "licence": val.get("LicenseShortName") or val.get("UsageTerms", ""),
                "url_licence": val.get("LicenseUrl", ""),
            }
        if i % 20 == 0 or i == len(lots):
            journal(f"  crédits : {i}/{len(lots)} lots")
    return res


class Command(BaseCommand):
    help = "Zip des images Wikimedia copiées dans media/commons/, avec leurs crédits (pour une release GitHub)."

    def add_arguments(self, parser):
        parser.add_argument("sortie", help="Fichier zip à écrire (images-commons.zip)")

    def handle(self, sortie, **opts):
        import datetime

        media = Path(settings.MEDIA_ROOT)
        images = {}  # chemin local -> URL
        for modele in (Militaire, Personne, Bataille, Traite):
            for url, local in modele.objects.exclude(image_locale="").values_list("image_url", "image_locale"):
                if url and local == chemin_image_commons(url) and (media / local).is_file():
                    images[local] = url
        self.stdout.write(f"{len(images)} images utilisées par la base et présentes dans media/")

        nom_de = {local: fichier_commons(url) for local, url in images.items()}
        infos = credits(set(nom_de.values()), self.stdout.write)

        lignes = ["chemin\tfichier_commons\tpage_commons\tauteur\tlicence\turl_licence"]
        sans = 0
        for local in sorted(images):
            f = nom_de[local]
            c = infos.get(f, {})
            sans += not c.get("licence")
            lignes.append("\t".join([local, f, "https://commons.wikimedia.org/wiki/File:" + f,
                                     c.get("auteur", ""), c.get("licence", ""), c.get("url_licence", "")]))

        # Images déjà compressées (JPEG, PNG) : stockées sans recompression
        with zipfile.ZipFile(sortie, "w", compression=zipfile.ZIP_STORED) as z:
            z.writestr("LISEZMOI.txt", LISEZMOI.format(n=len(images), date=datetime.date.today().strftime("%d/%m/%Y")))
            z.writestr("CREDITS.tsv", "\n".join(lignes) + "\n")
            for local in sorted(images):
                z.write(media / local, local)
        taille = Path(sortie).stat().st_size / 1e6
        self.stdout.write(self.style.SUCCESS(f"{sortie} : {len(images)} images, {taille:.0f} Mo"
                                             + (f" ({sans} sans licence trouvée sur Commons)" if sans else "")))
