# Hommes et batailles de la Révolution française et du 1ᵉʳ Empire

Application Django consacrée aux guerres de la Révolution et de l'Empire (1792-1815) : les batailles, les militaires qui y ont combattu, leur vie, leur entourage, et les traités qui ont clos chaque guerre. Toutes les données viennent de Wikipédia (en français), de Wikidata et de Wikimedia Commons.

![Python](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.1-092E20?logo=django&logoColor=white)
![Kùzu](https://img.shields.io/badge/K%C3%B9zu-0.11-F26B3A)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![Leaflet](https://img.shields.io/badge/Leaflet-1.9-199900?logo=leaflet&logoColor=white)

## Technologies

| Rôle | Outil |
|---|---|
| Application web, admin, base de données | **[Django](https://www.djangoproject.com/)** 6.1 (Python), avec **SQLite**, base de référence |
| Graphe des liens entre personnes (page Réseau) | **[Kùzu](https://kuzudb.com/)** 0.11, base de données graphe embarquée, requêtes Cypher |
| Cartes | [Leaflet](https://leafletjs.com/) et OpenStreetMap |
| Dessin du graphe Réseau | [vis-network](https://visjs.github.io/vis-network/) |
| Lecture des articles | [requests](https://requests.readthedocs.io/) et [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/) |
| Sources | API de Wikipédia, Wikidata (dont SPARQL) et Wikimedia Commons |

Les graphiques des statistiques sont dessinés en SVG par le code du projet, sans bibliothèque.

## Les pages de l'application

Le menu suit l'ordre de lecture du site : Batailles, Traités, Souverains, Maréchaux, Militaires, Réseau, Statistiques. Sur les pages longues, un chevron en bas à droite ramène en haut de la page d'un clic.

### Accueil

![Page d'accueil](docs/captures/accueil.png)

La page d'accueil présente en quelques phrases ce que le site tire de Wikipédia et de Wikidata. Une carte par type de fiche (batailles, traités, souverains, maréchaux, militaires) donne leur nombre et ce que chaque fiche contient. Viennent ensuite le réseau d'une personne et les trois onglets de statistiques.

### Batailles

![Liste des batailles](docs/captures/batailles.png)

Toutes les batailles de 1792 à 1815 par ordre chronologique, sur une carte et dans un tableau. Chaque guerre a sa couleur (Première Coalition en bleu, Deuxième en orange…), reprise sur la carte, dans sa légende et dans le tableau. La zone de recherche cherche une bataille par son nom ou son lieu, sans tenir compte des accents. Elle propose les noms au fil de la frappe, lance la recherche dès qu'on en choisit un, et s'efface avec la croix ou la touche Échap. Un filtre affiche une seule guerre, ou les batailles d'avant 1792 où avaient combattu les vétérans de l'Ancien Régime. Sous chaque bataille, une courte description reprend le premier paragraphe de son article Wikipédia. Une date connue seulement au mois s'affiche comme telle (« octobre 1796 »).

### Fiche d'une bataille

![Fiche de la bataille d'Austerlitz](docs/captures/bataille.png)

Date, guerre, lieu, issue et image de la bataille, sa carte, puis les forces en présence camp par camp : effectifs, pertes et militaires référencés. Le symbole ✎ signale un militaire relié d'après le texte d'un article (survolez-le pour lire la phrase). Les traités liés à la bataille suivent.

### Militaires, maréchaux et souverains

![Liste des militaires](docs/captures/militaires.png)

Les militaires, avec leur portrait, leurs dates et leur nombre de batailles, rangés par ordre alphabétique du nom de famille. Les particules (« de », « d' ») sont ignorées, et les souverains sont rangés par leur prénom (« Alexandre Ier »). Trois filtres se combinent :
- le nom, avec propositions au fil de la frappe ;
- la catégorie ;
- la nationalité, regroupée par pays actuel (le royaume de Bavière et la Bavière comptent pour l'Allemagne).

Les maréchaux d'Empire et les souverains ont chacun leur propre page.

### Fiche d'un militaire

![Fiche de Michel Ney](docs/captures/militaire.png)

Naissance, décès (avec son type : au combat, exécuté, maladie… et la phrase qui le justifie), grades, puis le parcours de ses batailles sur une carte numérotée. Plus bas : sa chronologie en frise (grades, fonctions, distinctions, phrases datées de son article ; un grade décerné après la mort porte la mention « à titre posthume »), les lieux de sa vie, sa famille, sa descendance et les personnes citées dans son article.

### Réseau

![Réseau familial de Michel Ney, sur deux niveaux](docs/captures/reseau.png)

Le graphe des liens d'une personne : famille, mariages, liens professionnels (aide de camp, dame de compagnie…), batailles communes et commandement (« sous les ordres de »), jusqu'à trois niveaux. Un clic ouvre une fiche, un double-clic recentre le graphe sur une autre personne.

### Traités

![Traités](docs/captures/traites.png)

Traités, paix, armistices et conventions, guerre par guerre, avec la carte des lieux de signature, les parties, les signataires et les batailles liées. Chaque traité prend la couleur de sa guerre, la même que sur la page des batailles : sur la carte, dans la légende et dans la pastille de chaque guerre. On voit ainsi d'un coup d'œil quels actes ont clos quelle coalition. Une zone de recherche, avec propositions au fil de la frappe, retrouve un acte par son nom, son lieu ou son type.

### Statistiques

La page a trois onglets, **Batailles**, **Militaires** et **Distinctions et hommages**, présentés comme des onglets de classeur : l'onglet ouvert est plein, souligné d'un trait qui court sur toute la largeur.

![Statistiques des batailles](docs/captures/statistiques.png)

L'onglet **Batailles** montre les issues des batailles année par année, les forces engagées et les pertes, France contre adversaires, d'après les infobox Wikipédia (les fourchettes d'estimation sont conservées). On y trouve le rapport des forces, la nature des pertes (tués, blessés, prisonniers), l'artillerie et les théâtres d'opérations par pays actuel. Il fait aussi le bilan des types de décès des militaires. Un filtre restreint toute la page à une guerre.

![Statistiques des militaires](docs/captures/statistiques-militaires.png)

L'onglet **Militaires** porte sur les hommes :
- **carrières** : vitesse d'avancement (officiers d'Ancien Régime contre officiers de la Révolution, maréchaux contre les autres), âge des généraux au combat, les plus capés, vétérans d'avant 1792 ;
- **commandement** : bilan des commandants et adversaires les plus fréquents ;
- **origines et morts** : départements et pays de naissance, généraux tués guerre par guerre, années de décès ;
- **familles et rangs** : dynasties militaires, titres de noblesse et Légion d'honneur.

![Arc de triomphe : les quatre piliers](docs/captures/statistiques-distinctions.png)

L'onglet **Distinctions et hommages** rassemble les décorations (ordres français et étrangers, rang atteint, année de nomination), les titres de noblesse et les dignités. Ils sont lus dans Wikidata, l'infobox et le texte des articles. L'onglet montre aussi les 660 noms gravés sur l'arc de triomphe de l'Étoile, pilier par pilier et colonne par colonne (noms soulignés : morts au combat). Chaque fiche militaire montre ses distinctions et l'emplacement exact de son nom sur l'arc.

### Contrôle des incohérences (administrateurs)

La page `/controle/`, réservée aux administrateurs et accessible depuis l'encadré « À contrôler » de l'admin, liste les cas suspects des fiches. Elle est recalculée à chaque visite.
- **Cas signalés** : décès avant la naissance, âge invraisemblable, bataille ou événement hors de la vie de la personne, écart d'âge parent / enfant invraisemblable, pertes supérieures aux forces engagées, traité hors de sa guerre, doublons…
- **Liens** : chaque cas renvoie à la fiche du site et à sa page dans l'admin.
- **Contrôles « souvent normaux »** : ils sont signalés comme tels (long siège, mousse de 9 ans…).
- **Cas vérifiés** : un cas examiné et jugé normal passe dans une liste à part ([`batailles/cas_verifies.py`](batailles/cas_verifies.py)).

La même liste s'obtient en ligne de commande avec `python manage.py verifier_coherence`.

## Comment la base est construite

Tout est construit automatiquement, à quelques corrections près : les erreurs relevées à la main dans Wikipédia ou Wikidata sont décrites dans des fichiers du code (voir « Corrections à la main » plus bas), réappliquées à chaque import. Chaque page ci-dessus est produite à partir d'une base SQLite remplie par les commandes suivantes, qui lisent Wikipédia et Wikidata.

| Ordre | Commande | Ce qu'elle apporte |
|---|---|---|
| 1 | `importer_batailles` | Les batailles : infobox Wikipédia (date, lieu, issue, belligérants, forces, pertes, image), coordonnées et guerre, courte description, commandants et participants Wikidata avec leur fiche. `--guerre <QID>` rattache la bataille à une guerre choisie. Un article sans infobox n'est importé que si Wikidata le classe comme bataille ou siège : `texte_bataille.py` lit alors dans son texte les camps (« Elle oppose X à Y », sous-sections d'un ordre de bataille), les commandants, les forces, les pertes et l'issue ; date, lieu et coordonnées viennent de Wikidata. La fiche de la bataille le signale. |
| 2 | `completer_resumes` | La courte description des batailles importées avant que l'import la prenne en charge. |
| 3 | `relier_batailles` | Les militaires cités dans le récit des batailles et dans leurs « ordres de bataille », et les batailles citées dans l'article de chaque militaire. L'infobox ne nomme que les chefs, et Wikidata est incomplet. |
| 4 | `importer_militaires` | Des militaires choisis hors bataille, par exemple les 26 maréchaux d'Empire. |
| 5 | `importer_traites` | Les traités, paix et armistices de chaque guerre. |
| 6 | `construire_chronologie --entourage` | La chronologie de chaque militaire, les lieux de sa vie, sa famille et les personnes citées dans son article. |
| 7 | `completer_fiches` | Le type de décès, la descendance et les liens de parenté et professionnels. |
| 8 | `extraire_effectifs` | Les chiffres des forces et des pertes, recalculés depuis les infobox déjà stockées, sans appel réseau. Les lignes corrigées ou validées dans l'admin (colonne « validé à la main », cochée d'elle-même à la moindre modification) sont gardées telles quelles. |
| 9 | `localiser_batailles` | Une position pour les batailles sans coordonnées Wikidata : celle de la carte de l'infobox Wikipédia (ligne « Coordonnées »), sinon, approximative, celle du lieu de l'infobox ou du lieu Wikidata (P276), s'il est assez précis (ni pays, ni région, ni cours d'eau) et nommé dans la bataille. L'import le fait déjà pour les nouvelles batailles ; la carte les montre en pointillé. |
| 10 | `verifier_couverture` | Contrôle : les batailles des listes de la Wikipédia anglaise (guerres de la Révolution et de l'Empire, Vendée, Haïti…) absentes de la base, avec ou sans article français ; détail dans `batch/listes/couverture-en.tsv`. Appels à travers le cache Wikimedia. |
| 11 | `pertes_du_recit` | Morts et blessés lus dans le récit de l'article quand l'infobox n'en donne pas pour un camp, avec des formules sûres seulement (« 1 200 tués et blessés », « les Autrichiens perdent 700 hommes ») ; marqués à vérifier, la page de la bataille montre la phrase source. L'import le fait déjà pour les nouvelles batailles. |
| 12 | `images_locales` | Copie locale des images Wikimedia (militaires, personnes, batailles, traités) dans `media/commons/`, que le site affiche à la place de Wikimedia ; ne télécharge que les images nouvelles ou changées. Passe d'abord par `vignettes_commons` (URL directes des vignettes au lieu de `Special:FilePath`). Les images de Commons demandent de citer leur auteur : `media/` n'est pas versionné. |
| 13 | `distinctions` | Distinctions (Wikidata P166 et P97, ligne « Distinctions » de l'infobox, chronologie), hommages (ligne « Hommages ») et noms gravés sur l'arc de triomphe de l'Étoile (pilier, colonne, ligne, souligné), stockés en base ; tout à travers le cache Wikimedia, en une vingtaine de secondes. |
| 14 | `graphe_liens --construire` | Le graphe Réseau (Kùzu), copie de la base pour parcourir les liens entre personnes. |

La commande **`batch`** enchaîne toutes ces étapes en traitements unitaires (une bataille, un militaire ou une guerre à la fois). Chaque traitement est journalisé avec son code retour dans `batch/journal.log`, et un arrêt reprend là où il s'était interrompu :

```bash
python manage.py batch --arriere-plan     # toutes les étapes, en arrière-plan
python manage.py batch --bilan            # OK / KO par étape
```

Les sections qui suivent « Démarrage » détaillent le fonctionnement de chaque commande ; [DEPLOY.md](DEPLOY.md) en donne toutes les options.

## Démarrage

### Avec les données déjà construites (le plus rapide)

La base complète (batailles, militaires, chronologies, traités, chiffres et corrections) est publiée avec chaque version du dépôt, dans la page [Releases](https://github.com/arribo44/napoleon-batailles/releases). Elle évite de lancer la chaîne d'import, qui interroge Wikipédia et Wikidata pendant de longues heures.

```bash
git clone https://github.com/arribo44/napoleon-batailles.git && cd napoleon-batailles
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
curl -L -o db.sqlite3.gz https://github.com/arribo44/napoleon-batailles/releases/latest/download/db.sqlite3.gz
gunzip db.sqlite3.gz                           # donne db.sqlite3, la base du site
python manage.py migrate                       # ne fait rien si le code et la base sont de la même version
python manage.py graphe_liens --construire     # graphe de la page Réseau, en quelques minutes
python manage.py createsuperuser               # la base publiée ne contient aucun compte
python manage.py runserver                     # http://127.0.0.1:8000/
```

Les fichiers `db.sqlite3.gz.sha256` et `images-commons.zip.sha256` de la même version permettent de vérifier les téléchargements (`sha256sum -c db.sqlite3.gz.sha256`).

Les images ne sont pas dans la base. Sans rien faire de plus, le navigateur des visiteurs les charge directement sur Wikimedia Commons. Pour que le site les serve lui-même (plus rapide, et sans dépendre de Commons), installez l'archive des images publiée avec la même version :

```bash
curl -L -o images-commons.zip https://github.com/arribo44/napoleon-batailles/releases/latest/download/images-commons.zip
unzip -q images-commons.zip -d media/          # media/commons/… , plus media/CREDITS.tsv et media/LISEZMOI.txt
rm images-commons.zip
```

L'archive pèse 537 Mo et contient 8 178 images. Chaque image garde la licence choisie par son auteur sur Commons (domaine public, CC BY, CC BY-SA…). `media/CREDITS.tsv` donne pour chacune le fichier et la page Commons, l'auteur et la licence, à citer en cas de réutilisation. Les portraits ajoutés à la main dans l'admin ne sont pas publiés.

Sans l'archive, `python manage.py images_locales` fait les mêmes copies en les téléchargeant une à une sur Commons (plus long). Le site prend chaque copie locale dès qu'elle existe. `python manage.py archive_images images-commons.zip` reconstruit l'archive pour une nouvelle version.

### En construisant la base soi-même

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py importer_batailles            # pilote : Austerlitz + Iéna
python manage.py importer_batailles "Bataille d'Eylau" "Bataille de Wagram"
python manage.py runserver                     # http://127.0.0.1:8000/
```

`python manage.py createsuperuser` donne accès à l'admin (`/admin/`), où l'on peut corriger les données à la main.

Relancer un import met à jour les données existantes (clé : identifiant Wikidata).

La base (`db.sqlite3`) n'est pas versionnée dans git : elle se télécharge (voir plus haut) ou se construit avec les commandes ci-dessus, ou en entier avec `python manage.py batch`. En développement, la clé secrète Django est générée au premier lancement dans `.secret_key` (exclu de git) ; en production, elle se passe par la variable `DJANGO_SECRET_KEY` (voir [DEPLOY.md](DEPLOY.md)).

## Traités

```bash
python manage.py importer_traites "Guerre de la deuxième coalition"   # pilote (nom, pk ou QID de la guerre)
python manage.py importer_traites --toutes                            # toutes les guerres de la base
```

Menu **Traités** (`/traites/`) : traités, paix, armistices et conventions par guerre, avec la carte des lieux de signature ; une fiche par acte (date, lieu, type, parties et signataires, résumé de l'article, batailles liées). La fiche d'une bataille liste ses traités.

`batailles/traites.py` cherche, pour une guerre de la base : les liens de l'article de la guerre et des articles de ses batailles dont le titre commence par « Traité », « Paix », « Armistice », « Convention », « Capitulation »… ; les éléments Wikidata qui « font partie de » (P361) la guerre. Est retenu un élément dont la nature (P31) est un traité, une paix, un armistice… daté de la guerre (de 90 jours avant le début à un an après la fin : la paix suit souvent les combats). Sont écartés : les éléments sans date (« paix séparée »), les actes d'une autre guerre (Campo-Formio, 1797, clôt la Première Coalition), le Concordat. Fiche : Wikidata (nature, date P585, lieu P276, parties P1891 / P710, image P18) ; sans lieu Wikidata, il est déduit du titre (« Traité de Badajoz »). Un nouvel import retire les traités de la guerre qui ne sont plus retenus.

## Relier les militaires aux batailles d'après les articles

```bash
python manage.py relier_batailles --essai                 # affiche les liens proposés, sans rien écrire
python manage.py relier_batailles                         # toutes les batailles et tous les militaires
python manage.py relier_batailles --batailles 3 --completer   # une bataille ; chronologie et fiche des militaires ajoutés
```

L'infobox d'une bataille ne cite que les commandants en chef, et Wikidata (P607) est incomplet. `batailles/liaison.py` lit :

1. **L'article de la bataille** : personnes liées dans le récit (« La bataille », et le « dispositif » du contexte ; pas « Contexte », « Conséquences », « Postérité »…), et surtout les articles **« Ordre de bataille »** de cette bataille (« Ordre de bataille des unités françaises ayant participé à la bataille d'Austerlitz » : divisions, brigades, aides de camp). Une personne n'est retenue que si Wikidata en fait un militaire (grade P410, arme P241, conflit P607 ou profession militaire P106), adulte et vivant à la date de la bataille. Les militaires absents de la base sont ajoutés (`--sans-ajout` pour l'éviter).
2. **L'article du militaire** : ligne « Faits d'armes » de son infobox, et phrases qui lient une bataille de la base et parlent de lui (son nom ou « il »), datées à moins d'un an de la bataille.

Le camp est déduit de la nationalité. Un lien existant n'est jamais remplacé. La phrase d'origine est gardée (`Participation.extrait`) et visible au survol (✎) sur les fiches. Les militaires ajoutés n'ont ni chronologie ni fiche : `--completer`, ou ensuite `construire_chronologie --tous` et `completer_fiches --tous`.

## Ajouter des militaires hors bataille

```bash
python manage.py importer_militaires --marechaux --completer      # les 26 maréchaux d'Empire
python manage.py importer_militaires "André Masséna" Q154382      # titres Wikipédia ou QID
```

Fiche Wikidata (comme à l'import d'une bataille) ; les participations sont reprises de Wikidata (P607) pour les batailles déjà en base. `--completer` construit aussi la chronologie et la fiche (décès, descendance, liens) des militaires ajoutés, puis le graphe Réseau.

## Chronologie des militaires

```bash
python manage.py construire_chronologie 33          # pk (comme dans /militaires/33/) ou QID Wikidata
python manage.py construire_chronologie --tous      # tous ceux qui n'en ont pas encore
python manage.py construire_chronologie --tous --force  # tout reconstruire
```

Un militaire déjà traité est passé : sa chronologie existe (champ `chronologie_maj`), ou avec `--entourage` son entourage existe (champ `entourage_maj`). `--force` refait quand même. Les deux dates sont visibles et filtrables dans l'admin des militaires. `--manquants` reste accepté, comme synonyme de `--tous`.

La chronologie est stockée dans la table `Evenement` et s'affiche sous forme de frise sur la fiche du militaire (`static/batailles/chronologie.js`, filtres par type et recherche). Elle combine deux sources :

- **Wikidata** (événements structurés) : naissance, décès, grades (P410), fonctions (P39, avec dates de début et de fin), distinctions (P166), conflits (P607, reliés aux batailles de la base), mariage (P26).
- **Article Wikipédia** : chaque phrase datée du corps de l'article devient un événement « récit », avec sa section d'origine. La date vient des balises `<time>` (modèle `{{date}}`) ou d'une date écrite en toutes lettres (« le 3 mai 1798 », « en 1780 »). Le résumé introductif et les sections de fin d'article (notes, bibliographie…) sont ignorés, ainsi que les dates hors de la vie du personnage.

Relancer la commande avec `--force` remplace la chronologie du militaire. Sans `--entourage`, cela efface aussi les liens des événements vers les lieux et personnes : `entourage_maj` est alors remis à vide.

**Grades, fonctions, titres et distinctions** (`batailles/carriere.py`) : les phrases de nomination de l'article (« promu », « nommé », « élevé à la dignité de », « reçoit les épaulettes de », « devint », « couronné »…) sont découpées en autant d'événements que de nominations, chacune avec sa propre date. Par exemple, « promu caporal, puis sergent le 31 août » donne deux grades.
- La date d'une nomination est celle qui la suit dans la même proposition, sinon celle qui la précède. Les dates sans année héritent de l'année de la date précédente.
- Une nomination est ignorée quand elle concerne quelqu'un d'autre : « le général de division Dupont », « Charles XIII devint roi », « Napoléon comme empereur ».
- Pour les grades, l'article prime sur Wikidata : quand l'article en fournit, un grade Wikidata n'est gardé que s'il est daté au jour et absent de l'article. Les grades P410 de Wikidata sont souvent datés à l'année et parfois inexacts.
- Pour les fonctions, Wikidata prime, car il fournit les dates de début et de fin.

### Lieux et entourage (option `--entourage`, en pilote sur le n°33)

```bash
python manage.py construire_chronologie 33 --entourage
```

Extrait en plus (`batailles/entourage.py`) :

- **Famille** (Wikidata, relations sûres) : conjoints, parents, enfants, frères et sœurs.
- **Lieux** : naissance, décès, résidences (Wikidata) et lieux liés dans l'article. Une carte « Lieux de sa vie » les affiche, avec une option pour les relier dans l'ordre chronologique. Les territoires (pays, régions, fleuves…) sont listés à part.
- **Personnes citées** : personnes liées dans l'article, avec le nombre de phrases qui les citent. Les historiens modernes cités en source sont écartés.
- Chaque phrase de la chronologie est reliée aux personnes et aux lieux qu'elle cite (puces cliquables dans la frise).
- **Mentions croisées** : les articles Wikipédia des lieux de la carte sont lus à leur tour. Chaque phrase datée qui cite le militaire par son nom de famille, pendant sa vie, devient un événement de sa chronologie, avec pour source « Article « Auxerre » ». Un autre prénom devant le nom est écarté : « Edgar Ney » est le fils de Ney. Exemple : la rencontre de Ney et de Napoléon à Auxerre le 18 mars 1815, que l'article de Ney ne date pas.

Limite : Wikipédia ne met généralement un lien que sur la première occurrence d'un nom, donc le nombre de mentions sous-estime les personnes les plus citées.

## Décès, descendance et liens de parenté

```bash
python manage.py completer_fiches 90             # pk ou QID Wikidata
python manage.py completer_fiches --tous         # tous ceux qui ne sont pas encore traités
python manage.py completer_fiches --tous --force # tout refaire (puis reconstruit le graphe Réseau)
```

`batailles/fiche.py` ajoute à chaque militaire (champ `fiche_maj`) :

- **Type de décès** : mort au combat ou de ses blessures, exécuté, assassiné, suicide, duel, accident, maladie ou mort naturelle, inconnu. Par ordre de priorité : phrases de l'article sur sa mort (résumé, phrases datées des 120 jours avant le décès, sections « Mort », « Procès et exécution »…) qui disent « fusillé », « assassiné »… ; manière de mourir Wikidata (P1196) si elle n'est pas naturelle ; « mortellement blessé », « à la suite des blessures reçues » dans l'article ; une bataille de la base dans les 45 jours avant la mort ; enfin maladie (article, P1196, P509). Wikidata seul se trompe parfois : il donne « causes naturelles » pour Lannes, mort des blessures d'Essling. La phrase ou la propriété retenue est affichée sur la fiche (« Source »). Corrigé dans l'admin, le type n'est plus recalculé (case « décès corrigé à la main »). La page Statistiques en fait le bilan (hors souverains).
- **Descendance** : la section « Descendance », « Mariage et descendance », « Famille »… de l'article, gardée avec ses listes imbriquées, ses cadres « Postérité de … » et ses liens (★ = fiche dans la base). Les listes précédées de « … naissent quatre fils : », « ils eurent : » sont des listes d'enfants ; chaque niveau d'imbrication est une génération (G1 enfants, G2 petits-enfants…).
- **Liens entre personnes** (table `LienPersonne`, « A est <libellé> de B ») :
  - Wikidata : famille avec son libellé précis (qualificatif P1039 « sœur cadette », « beau-frère », sinon père/mère, fils/fille selon le sexe P21), liens professionnels (P3342 avec le rôle P2868, maître/élève P1066/P802…), et liens entre les personnes de la base.
  - Section familiale de l'article : « Aglaé Auguié (1782-1854), dame du palais de l'impératrice Joséphine », « sœur d'Adèle Auguié (1784-1813), dame de compagnie de la reine Hortense et épouse du général Debroc », et la filiation des listes d'enfants. Le sujet d'un rôle est la personne citée juste avant (apposition) ; après « et » ou « puis », c'est le même sujet que le rôle précédent. Un rôle féminin n'est pas attribué à un homme. Une personne sans élément Wikidata est un nœud `nom:<nom>@<QID du militaire>`. Extraction automatique : la phrase d'origine est gardée (survol).

Dans le **Réseau**, les liens portent leur libellé, un nouveau type « Liens professionnels » apparaît, et les alliances sont déduites des mariages : frères et sœurs du conjoint et conjoints des frères et sœurs (beau-frère, belle-sœur), parents du conjoint (beau-père, belle-mère). Exemple : Adèle Auguié, sœur de l'épouse de Ney, est sa belle-sœur, et dame de compagnie de la reine Hortense.

## Graphe des liens entre personnes (Kùzu)

```bash
python manage.py graphe_liens "Michel Ney" --profondeur 2 --html ney.html
```

Dans l'application, l'entrée **Réseau** du menu (`/reseau/`) liste les personnes choisies dans l'admin, avec leurs nombres de liens (filtre par nom, tri par colonne). La liste se règle avec la case « dans la liste Réseau » des militaires et des personnes : modifiable directement dans la liste de l'admin, ou par les actions « Ajouter à / Retirer de la liste Réseau » sur une sélection. Au départ, ce sont les militaires dont la famille est connue (Ney, Davout, Bernadotte, Moreau). Une personne hors liste reste accessible en double-cliquant sur elle dans un graphe. Cliquer sur une personne affiche son graphe, avec le choix de la profondeur (+1, +2, +3) et des types de liens, une fiche au clic et le détail par niveau. Un double-clic recentre le réseau sur une autre personne. La fiche de chaque militaire a un lien vers son réseau.

`batailles/graphe.py` copie la base dans un graphe [Kùzu](https://kuzudb.github.io/) (`graphe.kuzu`), puis parcourt les liens d'une personne jusqu'à la profondeur choisie (`--profondeur 1|2|3`). Le graphe est construit au premier lancement ; `--construire` le refait après un import.

| Lien | Source | Sens |
|---|---|---|
| `famille` | Relation (Wikidata) et LienPersonne : parents, enfants, fratrie, autres parents, avec leur libellé ; alliances déduites (beau-frère, belle-mère…) | parent → enfant ; sinon A est <libellé> de B |
| `mariage` | Relation « conjoint », LienPersonne « conjoint » et événements « Mariage avec … » (date) | — |
| `professionnel` | LienPersonne : dame de compagnie, aide de camp, maître/élève… (Wikidata, articles) | A est <libellé> de B |
| `bataille` | Participation (camp, rôle) | personne → bataille |
| `commandement` | Déduit de l'infobox : dans chaque bataille, le premier commandant listé pour un camp est le chef ; les autres militaires de ce camp sont sous ses ordres à cette date | subordonné → chef |

- Une bataille compte pour un pas : deux participants d'une même bataille sont à distance 1.
- `--types famille,mariage,commandement` restreint les liens suivis. Avec les batailles, la profondeur 3 couvre presque toute la base.
- Le rapport texte explique chaque personne par ses liens avec le niveau précédent (« commande Michel Ney (Ulm 1805, Iéna 1806…) », « Eylau 1807 : contre Michel Ney »).
- `--html` produit une page vis-network : profondeur et types filtrables, fiche au clic avec lien vers l'application locale.
- Un conjoint sans élément Wikidata est un nœud `nom:<nom>`.
- Famille : pour tous les militaires après `completer_fiches` (sinon seulement ceux traités avec `--entourage`).

## Corrections à la main

Les imports reconstruisent les fiches à partir des sources : une correction faite seulement dans la base serait perdue. Les erreurs relevées sont donc décrites dans le code et réappliquées à chaque import.
- [`batailles/corrections_chronologie.py`](batailles/corrections_chronologie.py) : redater, renommer ou retirer un événement de la chronologie d'un militaire, désigné par sa date et son type ou par un extrait de son texte. Par exemple, la nomination de Johann Weber redatée avant sa mort, ou la Villa Médicis retirée de la chronologie d'Horace Vernet (c'est son père qui y fut pensionnaire).
- [`batailles/corrections_wikidata.py`](batailles/corrections_wikidata.py) : remplacer une valeur fausse de Wikidata, à chaque lecture d'une entité. Par exemple, le père de Pierre Victor de Besenval, que Wikidata confond avec son grand-père.
- [`batailles/cas_verifies.py`](batailles/cas_verifies.py) : cas signalés par les contrôles de cohérence, examinés et jugés normaux.

Plusieurs règles s'appliquent aussi automatiquement à la construction des chronologies :
- les grades et fonctions Wikidata datés avant la naissance sont écartés ;
- un grade décerné après la mort est marqué « à titre posthume » ;
- les personnages de l'Antiquité cités en comparaison dans un article de bataille ne sont pas reliés à cette bataille.

## Sources des données

| Donnée | Source |
|---|---|
| Date, lieu, issue, belligérants, forces, pertes, image | Infobox « Conflit militaire » de fr.wikipedia, lue dans le HTML rendu (`action=parse`) |
| Commandants et leur camp | Liens de la section « Commandants » de l'infobox, convertis en QID Wikidata |
| Autres participants | Wikidata : personnes dont la propriété **P607** (conflit) pointe vers la bataille |
| Coordonnées de la bataille | Wikidata **P625** |
| Fiche du militaire | Wikidata : P569/P570 (naissance/décès), P19, P27, P410 (grade), **P18** (image Commons) |

Pour un participant venu de Wikidata, le camp est déduit de sa nationalité (P27) comparée aux belligérants de l'infobox. S'il n'y a pas de correspondance, il est affiché comme « camp non déterminé ».

## Base de données : SQLite

| | SQLite | TinyDB | Kùzu |
|---|---|---|---|
| Support Django (ORM, admin, migrations) | natif | aucun | aucun |
| Portabilité | un seul fichier, inclus dans Python | un fichier JSON | un dossier, extension native |
| Requêtes militaire ↔ bataille | jointures SQL, indexées | parcours en Python | très bonnes (graphe) |
| Volume (quelques milliers de lignes) | largement suffisant | ralentit vite | surdimensionné |

Le modèle (Bataille ↔ Participation ↔ Militaire) se traduit en une simple table de jointure : SQLite reste la base de référence. Kùzu sert seulement au parcours des liens entre personnes (voir plus haut), dans une copie reconstruite à la demande. Le projet Kùzu a été archivé par ses auteurs en 2025 (dernière version 0.11.3) : si le paquet devenait inutilisable, seul `graphe.py` serait à réécrire.

## Structure

- `batailles/wikimedia.py` : accès aux API Wikipédia et Wikidata, parseur d'infobox
- `batailles/importation.py` : croisement des sources et écriture en base
- `batailles/management/commands/importer_batailles.py` : commande d'import
- `batailles/graphe.py` et `management/commands/graphe_liens.py` : graphe Kùzu des liens entre personnes
- `batailles/liaison.py` et `management/commands/relier_batailles.py` : participations tirées du texte des articles
- `batailles/traites.py` et `management/commands/importer_traites.py` : traités des guerres
- `batailles/fiche.py` et `management/commands/completer_fiches.py` : type de décès, descendance, liens de parenté et professionnels
- `batailles/coherence.py`, `management/commands/verifier_coherence.py` et la page `/controle/` : contrôles de cohérence des fiches
- `batailles/noms.py` (tri par nom de famille, recherche sans accents) et `batailles/nationalites.py` (nationalités regroupées par pays actuel)
- `batailles/views.py` et `templates/` : pages, cartes Leaflet/OpenStreetMap (`static/batailles/carte.js`)
- `batailles/couleurs.py` et `templatetags/guerres.py` : couleur de chaque guerre (liste, carte, fiche)
- `management/commands/archive_images.py` : archive des images Commons et de leurs crédits, publiée avec la base
- `management/commands/completer_resumes.py` : courte description des batailles (1er paragraphe Wikipédia)
- `management/commands/batch.py` et `batailles/journalisation.py` : chaîne complète en traitements unitaires, journalisée avec le module `logging`

Voir [DEPLOY.md](DEPLOY.md) pour toutes les commandes : import, chronologies, déploiement, GitHub, PyPI.
