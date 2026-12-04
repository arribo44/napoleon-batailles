import hashlib
import re
from pathlib import Path

from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.urls import reverse


def nom_image_commons(url):
    """« 500px-Portrait_de_Ney.jpg » : nom du fichier d'une URL d'image Wikimedia (sans paramètres)."""
    from urllib.parse import unquote
    return re.sub(r"[^\w.,()'-]", "_", unquote(url.split("?")[0].rstrip("/").rsplit("/", 1)[-1]))[-180:]


def chemin_image_commons(url):
    """commons/3f/500px-Portrait_de_Ney.jpg : copie locale d'une image Wikimedia (sous-dossier : hachage de l'URL)."""
    return f"commons/{hashlib.md5(url.split('?')[0].encode()).hexdigest()[:2]}/{nom_image_commons(url)}"


def _fichier_media(chemin):
    """Vrai si le fichier existe dans media/."""
    return (Path(settings.MEDIA_ROOT) / chemin).is_file()


class ImageCommons(models.Model):
    """Image Wikimedia Commons (image_url) et sa copie locale dans media/ (commande images_locales)."""

    image_url = models.URLField(max_length=1000, blank=True)
    image_locale = models.CharField(max_length=300, blank=True,
                                    help_text="Copie locale de image_url dans media/ (commande images_locales)")

    class Meta:
        abstract = True

    @property
    def image(self):
        """Copie locale si elle correspond à l'image actuelle et existe, sinon l'image Wikimedia.

        Une base installée sans le dossier media/ (base publiée sur GitHub) affiche ainsi les images de Commons.
        """
        if (self.image_locale and self.image_url and self.image_locale == chemin_image_commons(self.image_url)
                and _fichier_media(self.image_locale)):
            return "/" + settings.MEDIA_URL.lstrip("/") + self.image_locale
        return self.image_url


def _chemin_portrait(militaire, fichier):
    """media/portraits/Q2825192.jpg : un fichier par militaire, nommé d'après son QID."""
    ext = fichier.rsplit(".", 1)[-1].lower() if "." in fichier else "jpg"
    return f"portraits/{militaire.wikidata_id or militaire.pk}.{ext}"


class Guerre(models.Model):
    """Guerre ou coalition (ex. Troisième Coalition)."""

    nom = models.CharField(max_length=255)
    wikidata_id = models.CharField(max_length=20, unique=True, null=True, blank=True)
    wikipedia_titre = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["nom"]

    def __str__(self):
        return self.nom


class Bataille(ImageCommons):
    nom = models.CharField(max_length=255)
    wikidata_id = models.CharField(max_length=20, unique=True)
    wikipedia_titre = models.CharField(max_length=255, unique=True)
    guerre = models.ForeignKey(
        Guerre, null=True, blank=True, on_delete=models.SET_NULL, related_name="batailles"
    )
    date_debut = models.DateField(null=True, blank=True)
    precision_debut = models.PositiveSmallIntegerField(
        "précision de la date de début", default=11,
        help_text="11 jour, 10 mois (« octobre 1796 » : stockée au 1er du mois, affichée sans le jour)")
    date_fin = models.DateField(null=True, blank=True)
    lieu = models.CharField(max_length=500, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    coordonnees_manuelles = models.BooleanField(
        "coordonnées saisies à la main", default=False,
        help_text="Latitude et longitude corrigées à la main : l'import ne les remplace plus",
    )
    coordonnees_approx = models.BooleanField(
        "position approximative", default=False,
        help_text="Coordonnées du lieu Wikidata de la bataille (P276) : la bataille elle-même n'en a pas",
    )
    issue = models.TextField(blank=True)
    # Premier paragraphe de l'introduction de l'article Wikipédia (courte description)
    resume = models.TextField(blank=True, default="", db_default="")
    legende_image = models.TextField(blank=True)
    # Contenu de l'infobox par camp : [{"belligerants": ..., "commandants": ..., "forces": ..., "pertes": ...}, ...]
    camps = models.JSONField(default=list, blank=True)
    # Index (1, 2…) du camp français dans l'infobox, pour les statistiques France / adversaires
    camp_francais = models.PositiveSmallIntegerField(null=True, blank=True)
    # Toutes les lignes de l'infobox telles quelles (traçabilité / champs futurs)
    infobox = models.JSONField(default=dict, blank=True)
    date_import = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date_debut", "nom"]

    def __str__(self):
        return self.nom

    def get_absolute_url(self):
        return reverse("bataille_detail", args=[self.pk])

    @property
    def wikipedia_url(self):
        return "https://fr.wikipedia.org/wiki/" + self.wikipedia_titre.replace(" ", "_")

    @property
    def a_coordonnees(self):
        return self.latitude is not None and self.longitude is not None


class Effectif(models.Model):
    """Chiffre extrait des sections « Forces en présence » et « Pertes » de l'infobox.

    « 10 000 – 12 000 morts » -> catégorie « morts », min 10 000, max 12 000.
    """

    class Categorie(models.TextChoices):
        HOMMES = "hommes", "Hommes engagés"
        RENFORTS = "renforts", "Renforts / réserves"
        CANONS = "canons", "Canons"
        NAVIRES = "navires", "Navires"
        MORTS = "morts", "Morts"
        BLESSES = "blesses", "Blessés"
        MORTS_BLESSES = "morts_blesses", "Morts ou blessés"
        DISPARUS = "disparus", "Disparus"
        PRISONNIERS = "prisonniers", "Prisonniers"
        PERTES = "pertes", "Pertes (sans détail)"
        CANONS_PERDUS = "canons_perdus", "Canons perdus"
        DRAPEAUX = "drapeaux", "Drapeaux perdus"

    class Section(models.TextChoices):
        FORCES = "forces", "Forces en présence"
        PERTES = "pertes", "Pertes"

    bataille = models.ForeignKey(Bataille, on_delete=models.CASCADE, related_name="effectifs")
    camp = models.PositiveSmallIntegerField()
    section = models.CharField(max_length=10, choices=Section.choices)
    categorie = models.CharField(max_length=20, choices=Categorie.choices)
    valeur_min = models.PositiveIntegerField()
    valeur_max = models.PositiveIntegerField()
    approximatif = models.BooleanField(default=False, help_text="« environ », « plus de »…")
    a_verifier = models.BooleanField(default=False, help_text="Analyse incertaine : à contrôler dans l'admin")
    valide = models.BooleanField(
        "validé à la main", default=False,
        help_text="Corrigé ou validé dans l'admin : un recalcul des chiffres garde la ligne telle quelle",
    )
    texte = models.CharField(max_length=500, help_text="Ligne d'origine de l'infobox")
    valeur_source = models.PositiveIntegerField(
        null=True, blank=True, help_text="Valeur lue à l'origine (retrouver la ligne au recalcul, même corrigée)",
    )

    class Meta:
        ordering = ["bataille__date_debut", "camp", "section", "categorie"]

    def __str__(self):
        valeur = f"{self.valeur_min}" if self.valeur_min == self.valeur_max else f"{self.valeur_min}–{self.valeur_max}"
        return f"{self.bataille} · camp {self.camp} · {self.get_categorie_display()} : {valeur}"


class Militaire(ImageCommons):
    class TypeDeces(models.TextChoices):
        COMBAT = "combat", "Mort au combat ou de ses blessures"
        EXECUTE = "execute", "Exécuté (fusillé, guillotiné…)"
        ASSASSINE = "assassine", "Assassiné ou massacré"
        SUICIDE = "suicide", "Suicide"
        DUEL = "duel", "Tué en duel"
        ACCIDENT = "accident", "Accident"
        NATURELLE = "naturelle", "Maladie ou mort naturelle"
        INCONNU = "inconnu", "Inconnu"

    class Categorie(models.TextChoices):
        SOUVERAIN = "souverain", "Souverain"
        MARECHAL = "marechal", "Maréchal d'Empire"
        GENERAL = "general", "Général / officier général"
        AUTRE = "autre", "Autre militaire"

    nom = models.CharField(max_length=255)
    wikidata_id = models.CharField(max_length=20, unique=True)
    wikipedia_titre = models.CharField(max_length=255, blank=True)
    description = models.CharField(max_length=500, blank=True)
    date_naissance = models.DateField(null=True, blank=True)
    date_deces = models.DateField(null=True, blank=True)
    lieu_naissance = models.CharField(max_length=255, blank=True)
    nationalites = models.JSONField(default=list, blank=True)
    grades = models.JSONField(default=list, blank=True)
    est_marechal = models.BooleanField(default=False)
    categorie = models.CharField(max_length=20, choices=Categorie.choices, default=Categorie.AUTRE)
    # Portrait ajouté à la main (absent de Wikimedia) : prioritaire, jamais écrasé par un import
    portrait = models.FileField(
        "portrait local", upload_to=_chemin_portrait, blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp", "gif"])],
        help_text="Image ajoutée à la main, affichée à la place de celle de Wikimedia Commons (dossier media/, hors Git)",
    )
    chronologie_maj = models.DateTimeField("chronologie faite le", null=True, blank=True)
    entourage_maj = models.DateTimeField(
        "entourage fait le", null=True, blank=True,
        help_text="Dernière extraction des lieux et personnes liés (construire_chronologie --entourage)",
    )
    dans_reseau = models.BooleanField(
        "dans la liste Réseau", default=False,
        help_text="Afficher cette personne dans la liste de la page Réseau",
    )
    sexe = models.CharField(max_length=1, blank=True, help_text="M / F (Wikidata P21)")
    type_deces = models.CharField("type de décès", max_length=20, choices=TypeDeces.choices, blank=True)
    cause_deces = models.CharField("cause du décès", max_length=255, blank=True,
                                   help_text="« fusillé », « boulet de canon », « gangrène »…")
    deces_justification = models.TextField(
        "justification", blank=True, help_text="Phrase de l'article ou propriété Wikidata qui fonde le type de décès")
    deces_manuel = models.BooleanField(
        "décès corrigé à la main", default=False,
        help_text="Coché : la commande completer_fiches ne modifie plus le type et la cause du décès")
    descendance = models.JSONField(
        default=dict, blank=True,
        help_text="Section « Descendance » (ou « Mariage et descendance »…) de l'article Wikipédia, structurée")
    fiche_maj = models.DateTimeField("décès et descendance faits le", null=True, blank=True)
    batailles = models.ManyToManyField(Bataille, through="Participation", related_name="militaires")
    date_import = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nom"]

    def __str__(self):
        return self.nom

    def get_absolute_url(self):
        return reverse("militaire_detail", args=[self.pk])

    @property
    def portrait_url(self):
        """Portrait local s'il y en a un, sinon l'image Wikimedia Commons."""
        return self.portrait.url if self.portrait and _fichier_media(self.portrait.name) else self.image

    @staticmethod
    def categorie_depuis(grades, est_souverain=False):
        bas = [g.lower() for g in grades]
        if any("maréchal d'empire" in g for g in bas):
            return Militaire.Categorie.MARECHAL
        if est_souverain:
            return Militaire.Categorie.SOUVERAIN
        # Libellés Wikidata parfois en anglais ou en allemand : « field marshal », « Generalleutnant »…
        if any(m in g for g in bas for m in ("général", "general", "maréchal", "marshal", "feldmarschall",
                                             "amiral", "admiral", "feldzeugmeister")):
            return Militaire.Categorie.GENERAL
        return Militaire.Categorie.AUTRE

    @property
    def wikipedia_url(self):
        if not self.wikipedia_titre:
            return ""
        return "https://fr.wikipedia.org/wiki/" + self.wikipedia_titre.replace(" ", "_")

    @property
    def wikidata_url(self):
        return "https://www.wikidata.org/wiki/" + self.wikidata_id


class Participation(models.Model):
    class Role(models.TextChoices):
        COMMANDANT = "commandant", "Commandant (infobox)"
        PARTICIPANT = "participant", "Participant"

    class Source(models.TextChoices):
        INFOBOX = "infobox", "Infobox Wikipédia"
        WIKIDATA = "wikidata", "Wikidata (P607)"
        ARTICLE_PERSONNE = "article_personne", "Article de la personne"
        ARTICLE_BATAILLE = "article_bataille", "Article de la bataille"

    militaire = models.ForeignKey(Militaire, on_delete=models.CASCADE, related_name="participations")
    bataille = models.ForeignKey(Bataille, on_delete=models.CASCADE, related_name="participations")
    camp = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Index du camp dans l'infobox (1, 2…)")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.PARTICIPANT)
    source = models.CharField(max_length=20, choices=Source.choices)
    extrait = models.TextField(blank=True, help_text="Phrase ou ligne d'infobox d'où vient le lien (sources « article »)")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["militaire", "bataille"], name="participation_unique")
        ]
        ordering = ["bataille__date_debut"]

    def __str__(self):
        return f"{self.militaire} @ {self.bataille}"


class Evenement(models.Model):
    """Événement de la chronologie d'un militaire (Wikidata ou texte de l'article Wikipédia)."""

    class Type(models.TextChoices):
        NAISSANCE = "naissance", "Naissance"
        DECES = "deces", "Décès"
        GRADE = "grade", "Grade"
        FONCTION = "fonction", "Fonction"
        TITRE = "titre", "Titre / dignité"
        DISTINCTION = "distinction", "Distinction"
        CONFLIT = "conflit", "Bataille / conflit"
        FAMILLE = "famille", "Famille"
        RECIT = "recit", "Récit (article)"

    class Precision(models.IntegerChoices):  # mêmes valeurs que Wikidata
        ANNEE = 9, "année"
        MOIS = 10, "mois"
        JOUR = 11, "jour"

    militaire = models.ForeignKey(Militaire, on_delete=models.CASCADE, related_name="evenements")
    date = models.DateField()
    precision = models.PositiveSmallIntegerField(choices=Precision.choices, default=Precision.JOUR)
    date_fin = models.DateField(null=True, blank=True)
    type = models.CharField(max_length=20, choices=Type.choices)
    titre = models.CharField(max_length=500)
    texte = models.TextField(blank=True)
    section = models.CharField(max_length=255, blank=True, help_text="Section de l'article d'où vient la phrase")
    source = models.CharField(max_length=20, choices=[("wikidata", "Wikidata"), ("wikipedia", "Article Wikipédia")])
    bataille = models.ForeignKey(Bataille, null=True, blank=True, on_delete=models.SET_NULL, related_name="evenements")
    # Phrase non datée dans l'article du militaire, datée en suivant un de ses liens
    date_source = models.CharField(max_length=255, blank=True, help_text="Article lié d'où vient la date")
    extrait_source = models.TextField(blank=True, help_text="Phrase de l'article lié qui donne la date")
    lieux = models.ManyToManyField("Lieu", blank=True, related_name="evenements")
    personnes = models.ManyToManyField("Personne", blank=True, related_name="evenements")

    class Meta:
        ordering = ["date", "id"]
        indexes = [models.Index(fields=["militaire", "date"])]

    def __str__(self):
        return f"{self.date} – {self.titre}"


class Lieu(models.Model):
    nom = models.CharField(max_length=255)
    wikidata_id = models.CharField(max_length=20, unique=True)
    wikipedia_titre = models.CharField(max_length=255, blank=True)
    description = models.CharField(max_length=500, blank=True)
    type_lieu = models.CharField(max_length=255, blank=True, help_text="Nature (P31) : ville, château…")
    pays = models.CharField(max_length=255, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    est_territoire = models.BooleanField(
        default=False, help_text="Pays, royaume, région… : listé mais pas placé sur la carte"
    )

    class Meta:
        ordering = ["nom"]
        verbose_name_plural = "lieux"

    def __str__(self):
        return self.nom

    @property
    def wikipedia_url(self):
        return "https://fr.wikipedia.org/wiki/" + self.wikipedia_titre.replace(" ", "_") if self.wikipedia_titre else ""


class Personne(ImageCommons):
    """Personne liée à un militaire (famille, personne citée dans son article)."""

    nom = models.CharField(max_length=255)
    wikidata_id = models.CharField(max_length=20, unique=True)
    wikipedia_titre = models.CharField(max_length=255, blank=True)
    description = models.CharField(max_length=500, blank=True)
    date_naissance = models.DateField(null=True, blank=True)
    date_deces = models.DateField(null=True, blank=True)
    # Renseigné quand la personne a aussi une fiche Militaire (même QID)
    militaire = models.OneToOneField(Militaire, null=True, blank=True, on_delete=models.SET_NULL, related_name="personne")
    sexe = models.CharField(max_length=1, blank=True, help_text="M / F (Wikidata P21)")
    dans_reseau = models.BooleanField(
        "dans la liste Réseau", default=False,
        help_text="Afficher cette personne dans la liste de la page Réseau",
    )

    class Meta:
        ordering = ["nom"]

    @property
    def portrait_url(self):
        """Portrait local de sa fiche Militaire s'il y en a un, sinon l'image Wikimedia Commons."""
        return self.militaire.portrait_url if self.militaire_id and self.militaire.portrait else self.image

    def __str__(self):
        return self.nom

    @property
    def wikipedia_url(self):
        return "https://fr.wikipedia.org/wiki/" + self.wikipedia_titre.replace(" ", "_") if self.wikipedia_titre else ""

    @property
    def url(self):
        return self.militaire.get_absolute_url() if self.militaire_id else self.wikipedia_url


class Relation(models.Model):
    """Lien militaire → personne. Famille : Wikidata ; « citée » : liens de l'article Wikipédia."""

    class Type(models.TextChoices):
        CONJOINT = "conjoint", "Conjoint"
        PARENT = "parent", "Parent"
        ENFANT = "enfant", "Enfant"
        FRATRIE = "fratrie", "Frère / sœur"
        PARENTE = "parente", "Autre parent"
        CITEE = "citee", "Citée dans l'article"

    militaire = models.ForeignKey(Militaire, on_delete=models.CASCADE, related_name="relations")
    personne = models.ForeignKey(Personne, on_delete=models.CASCADE, related_name="relations")
    type = models.CharField(max_length=20, choices=Type.choices)
    lien = models.CharField(max_length=255, blank=True,
                            help_text="La personne est … du militaire : « sœur cadette », « belle-mère », « aide de camp »")
    nb_mentions = models.PositiveIntegerField(default=0, help_text="Nombre de phrases de l'article qui la citent")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["militaire", "personne", "type"], name="relation_unique")]
        ordering = ["-nb_mentions"]


class LieuMilitaire(models.Model):
    class Type(models.TextChoices):
        NAISSANCE = "naissance", "Naissance"
        DECES = "deces", "Décès"
        RESIDENCE = "residence", "Résidence"
        CITE = "cite", "Cité dans l'article"
        EVENEMENT = "evenement", "Lieu d'une bataille ou d'un événement cité"

    militaire = models.ForeignKey(Militaire, on_delete=models.CASCADE, related_name="lieux")
    lieu = models.ForeignKey(Lieu, on_delete=models.CASCADE, related_name="militaires")
    type = models.CharField(max_length=20, choices=Type.choices)
    nb_mentions = models.PositiveIntegerField(default=0)
    via = models.CharField(max_length=500, blank=True, help_text="Événement(s) cité(s) qui mènent à ce lieu (« Bataille de Dresde »)")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["militaire", "lieu", "type"], name="lieu_militaire_unique")]
        ordering = ["-nb_mentions"]


class LienPersonne(models.Model):
    """Lien entre deux personnes quelconques (militaires ou non) : « A est <libellé> de B ».

    Identifiants : QID Wikidata, ou « nom:<nom> » pour une personne sans élément Wikidata
    (même convention que le graphe). Sources : Wikidata (propriétés des personnes de la base)
    ou section familiale de l'article Wikipédia d'un militaire (extraction automatique).
    """

    class Nature(models.TextChoices):
        PARENT = "parent", "Parent → enfant"
        FRATRIE = "fratrie", "Frère / sœur"
        CONJOINT = "conjoint", "Conjoint"
        PARENTE = "parente", "Autre parenté"
        PROFESSIONNEL = "professionnel", "Lien professionnel"

    de_id = models.CharField(max_length=255)
    de_nom = models.CharField(max_length=255)
    vers_id = models.CharField(max_length=255)
    vers_nom = models.CharField(max_length=255)
    nature = models.CharField(max_length=20, choices=Nature.choices)
    libelle = models.CharField(max_length=255, blank=True, help_text="A est … de B : « sœur », « dame de compagnie »")
    source = models.CharField(max_length=20, choices=[("wikidata", "Wikidata"), ("wikipedia", "Article Wikipédia")])
    militaire = models.ForeignKey(Militaire, null=True, blank=True, on_delete=models.CASCADE, related_name="liens_extraits",
                                  help_text="Article d'où vient le lien (source Wikipédia)")
    extrait = models.TextField(blank=True, help_text="Phrase d'où vient le lien")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["de_id", "vers_id", "nature", "libelle", "source"],
                                               name="lien_personne_unique")]
        verbose_name = "lien entre personnes"
        verbose_name_plural = "liens entre personnes"

    def __str__(self):
        return f"{self.de_nom} est {self.libelle or self.get_nature_display()} de {self.vers_nom}"


class Traite(ImageCommons):
    """Traité, paix, armistice ou convention de la période (Wikidata + article fr.wikipedia)."""

    nom = models.CharField(max_length=255)
    wikidata_id = models.CharField(max_length=20, unique=True)
    wikipedia_titre = models.CharField(max_length=255, blank=True)
    type_traite = models.CharField("type", max_length=255, blank=True, help_text="Nature (P31) : traité de paix, armistice…")
    date = models.DateField(null=True, blank=True, help_text="Signature (P585, sinon P580 / P571)")
    precision = models.PositiveSmallIntegerField(default=11, help_text="9 année, 10 mois, 11 jour (Wikidata)")
    lieu = models.CharField(max_length=255, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    resume = models.TextField(blank=True, help_text="Résumé introductif de l'article Wikipédia")
    parties = models.JSONField(default=list, blank=True, help_text="[{nom, qid}] : États ou personnes parties / signataires")
    infobox = models.JSONField(default=dict, blank=True, help_text="Lignes de l'infobox de l'article, s'il y en a une")
    sources = models.JSONField(default=list, blank=True, help_text="Comment le traité a été trouvé (article de la guerre…)")
    guerre = models.ForeignKey(Guerre, null=True, blank=True, on_delete=models.SET_NULL, related_name="traites")
    batailles = models.ManyToManyField(Bataille, blank=True, related_name="traites",
                                       help_text="Batailles citées par l'article du traité, ou qui le citent")
    guerre_manuelle = models.BooleanField(
        "guerre choisie à la main", default=False,
        help_text="Guerre corrigée dans l'admin : l'import ne la change plus et ne retire plus le traité",
    )
    date_import = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "nom"]
        verbose_name = "traité"

    def __str__(self):
        return self.nom

    def get_absolute_url(self):
        return reverse("traite_detail", args=[self.pk])

    @property
    def wikipedia_url(self):
        return "https://fr.wikipedia.org/wiki/" + self.wikipedia_titre.replace(" ", "_") if self.wikipedia_titre else ""

    @property
    def a_coordonnees(self):
        return self.latitude is not None and self.longitude is not None


class Distinction(models.Model):
    """Décoration, titre de noblesse ou dignité d'un militaire (Wikidata P166 / P97, infobox, chronologie).

    Une ligne par distinction : les mentions des différentes sources sont fusionnées (clé militaire + cle).
    """

    class Nature(models.TextChoices):
        DECORATION = "decoration", "Décoration (ordre, médaille)"
        TITRE = "titre", "Titre de noblesse"
        DIGNITE = "dignite", "Dignité"

    militaire = models.ForeignKey(Militaire, on_delete=models.CASCADE, related_name="distinctions")
    nature = models.CharField(max_length=12, choices=Nature.choices)
    ordre = models.CharField(max_length=200, blank=True, help_text="Ordre ou décoration (« Légion d'honneur »)")
    pays = models.CharField(max_length=60, blank=True, help_text="Pays qui décerne l'ordre (« France »)")
    rang = models.CharField(max_length=20, blank=True, help_text="chevalier, officier, commandeur, grand officier, grand-croix")
    libelle = models.CharField(max_length=300, help_text="Libellé lu dans la source la plus précise")
    cle = models.CharField(max_length=300, help_text="Clé de fusion des sources (ordre|rang, ou titre)")
    date = models.DateField(null=True, blank=True)
    precision = models.PositiveSmallIntegerField(default=11, help_text="9 année, 10 mois, 11 jour (Wikidata)")
    wikidata_id = models.CharField(max_length=20, blank=True, help_text="Élément Wikidata de la distinction")
    sources = models.JSONField(default=list, blank=True, help_text="wikidata, infobox, article")

    class Meta:
        ordering = ["militaire", "date", "nature", "ordre"]
        constraints = [models.UniqueConstraint(fields=["militaire", "cle"], name="distinction_unique")]

    def __str__(self):
        return f"{self.militaire} · {self.libelle}"


class Hommage(models.Model):
    """Ligne « Hommages » de l'infobox d'un militaire (arc de triomphe, voie, monument, navire…)."""

    class Type(models.TextChoices):
        ARC = "arc", "Nom gravé sur l'arc de triomphe de l'Étoile"
        VOIE = "voie", "Voie (rue, boulevard, place…)"
        MONUMENT = "monument", "Monument, statue, plaque"
        NAVIRE = "navire", "Navire"
        LIEU = "lieu", "Bâtiment, caserne, établissement, promotion"
        AUTRE = "autre", "Autre"

    militaire = models.ForeignKey(Militaire, on_delete=models.CASCADE, related_name="hommages")
    type = models.CharField(max_length=10, choices=Type.choices)
    texte = models.CharField(max_length=500)
    liens = models.JSONField(default=list, blank=True, help_text="Titres des articles liés")
    # Arc de triomphe, d'après l'infobox (l'emplacement exact : InscriptionArc)
    colonne = models.PositiveSmallIntegerField(null=True, blank=True)
    pilier = models.CharField(max_length=10, blank=True)
    nom_grave = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["militaire", "type", "texte"]

    def __str__(self):
        return f"{self.militaire} · {self.texte}"


class InscriptionArc(models.Model):
    """Nom gravé sur l'arc de triomphe de l'Étoile (article « Noms gravés sur l'arc de triomphe de l'Étoile »).

    Pilier (nord, est, sud, ouest), colonne (numérotée de 1 à 40 sur l'ensemble de l'arc), ligne (1 : en haut),
    nom souligné (mort au combat). Une ligne par emplacement, reliée au militaire de la base par le QID.
    """

    class Pilier(models.TextChoices):
        NORD = "nord", "Pilier nord"
        EST = "est", "Pilier est"
        SUD = "sud", "Pilier sud"
        OUEST = "ouest", "Pilier ouest"

    pilier = models.CharField(max_length=6, choices=Pilier.choices)
    colonne = models.PositiveSmallIntegerField()
    ligne = models.PositiveSmallIntegerField()
    nom_grave = models.CharField(max_length=100)
    souligne = models.BooleanField(default=False, help_text="Nom souligné sur l'arc : mort au combat")
    armees = models.CharField(max_length=500, blank=True, help_text="Armées gravées au-dessus du pilier")
    wikipedia_titre = models.CharField(max_length=255, blank=True)
    wikidata_id = models.CharField(max_length=20, blank=True)
    militaire = models.ForeignKey(Militaire, null=True, blank=True, on_delete=models.SET_NULL, related_name="inscriptions_arc")

    class Meta:
        ordering = ["colonne", "ligne"]
        constraints = [models.UniqueConstraint(fields=["pilier", "colonne", "ligne"], name="inscription_arc_unique")]
        verbose_name = "inscription de l'arc de triomphe"
        verbose_name_plural = "inscriptions de l'arc de triomphe"

    def __str__(self):
        return f"{self.nom_grave} ({self.get_pilier_display()}, colonne {self.colonne}, ligne {self.ligne})"
