# DEPLOY — Guerres napoléoniennes

Commandes pour installer le projet, alimenter la base, publier le code sur GitHub et le paquet sur TestPyPI / PyPI.

Toutes les commandes se lancent depuis la racine du projet, avec l'environnement virtuel activé :

```bash
cd ~/PROJETS/NAPOLEON
source .venv/bin/activate
```

---

## 1. Installation

```bash
python3 -m venv .venv                # une seule fois
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate             # crée ou met à jour la base SQLite (db.sqlite3)
python manage.py createsuperuser     # compte pour l'admin (/admin/)
python manage.py test                # tests hors ligne (aucun appel réseau)
python manage.py runserver           # http://127.0.0.1:8000/
```

**Clé secrète** : aucune clé n'est écrite dans le code. En développement, une clé aléatoire est générée au premier lancement dans `.secret_key` (fichier local, droits 600, exclu de git) : rien à faire. Supprimer ce fichier en génère une nouvelle (les sessions de l'admin sont alors perdues : il faut se reconnecter).

Après chaque modification des modèles (`batailles/models.py`) :

```bash
python manage.py makemigrations batailles
python manage.py migrate
```

---

## 2. Commandes fonctionnelles

Les données viennent de fr.wikipedia et de Wikidata. Les commandes ont besoin d'Internet et respectent les limites de débit des API Wikimedia (pause entre les appels, nouvel essai après une erreur 429). Relancer une commande **met à jour** les données, sans créer de doublons : la clé est l'identifiant Wikidata.

### 2.1 Batailles

```bash
# Batailles pilotes (Austerlitz et Iéna)
python manage.py importer_batailles

# Batailles choisies : titres exacts des articles fr.wikipedia
python manage.py importer_batailles "Bataille d'Eylau" "Bataille de Wagram" "Bataille de la Moskova"

# Rattacher les batailles à une guerre donnée (QID Wikidata) plutôt qu'à celle de l'infobox,
# souvent trop vague (« Guerres de la Révolution française ») ou trop précise (« Campagne d'Égypte »)
python manage.py importer_batailles "Bataille des Pyramides" --guerre Q26749

# Seulement les commandants de l'infobox, sans les participants Wikidata (P607)
python manage.py importer_batailles "Bataille de Friedland" --sans-wikidata

# Niveau de détail du compte rendu
python manage.py importer_batailles "Bataille d'Eylau" -v 0   # une ligne de résumé par catégorie
python manage.py importer_batailles "Bataille d'Eylau"        # + noms des militaires ajoutés et déjà en base
python manage.py importer_batailles "Bataille d'Eylau" -v 2   # + noms des déjà liés et étapes de l'import
```

Pour chaque bataille, le compte rendu distingue :
- les **commandants** (infobox, avec leur camp) et les **autres militaires** (Wikidata P607, groupés par camp) ;
- les militaires **ajoutés à la base**, ceux **déjà en base** (venus d'une autre bataille, maintenant liés à celle-ci) et ceux **déjà liés** à la bataille (réimport) ;
- les commandants de l'infobox **sans élément Wikidata**, qui ne sont donc pas importés.

Un bilan général s'affiche quand plusieurs batailles sont importées.

Pour chaque bataille, la commande enregistre :
- l'infobox : date, lieu, issue, belligérants, forces, pertes, image ;
- les coordonnées et la guerre ;
- les **militaires** : les commandants de l'infobox avec leur camp, et les participants Wikidata, avec leur fiche (dates, grades, nationalité, portrait Commons).

Durée : quelques secondes à une minute par bataille.

L'import enregistre aussi une **courte description** de la bataille : le premier paragraphe de l'introduction de l'article Wikipédia, affiché dans la liste des batailles et en tête de la fiche. Pour les batailles importées avant cette fonction :

```bash
python manage.py completer_resumes           # toutes les batailles sans description
python manage.py completer_resumes 147       # une bataille (pk)
python manage.py completer_resumes --force   # tout refaire
```

Les chiffres « Forces en présence » et « Pertes » sont aussi extraits à l'import : hommes, renforts, canons, morts, blessés, prisonniers, fourchettes… Ils alimentent la page **Statistiques** (`/statistiques/`). Pour les recalculer à partir des infobox déjà stockées, sans appel réseau, par exemple après une amélioration de l'analyseur :

```bash
python manage.py extraire_effectifs           # toutes les batailles
python manage.py extraire_effectifs 3 5       # batailles choisies (pk de /batailles/<pk>/)
```

Les chiffres dont l'analyse est incertaine sont listés en bas de la page Statistiques et se corrigent dans l'admin (*Effectifs*, filtre « à vérifier »).

### 2.2 Chronologie des militaires

Le `pk` d'un militaire est le nombre dans l'URL de sa fiche : `/militaires/90/` → `90`. On peut aussi donner son QID Wikidata (`Q40756`).

```bash
python manage.py construire_chronologie 90            # un militaire (Ney)
python manage.py construire_chronologie 90 40 33      # plusieurs (Ney, Davout, Bernadotte)
python manage.py construire_chronologie Q40756        # par QID Wikidata
python manage.py construire_chronologie --tous        # ceux qui n'ont pas encore de chronologie
python manage.py construire_chronologie 90 --force    # refaire un militaire déjà traité
python manage.py construire_chronologie --tous --force  # tout reconstruire
```

Un militaire déjà traité n'est pas refait, sauf avec `--force`. L'admin des militaires montre les colonnes « chronologie faite le » et « entourage fait le », avec un filtre pour chacune. `--manquants` reste accepté, comme synonyme de `--tous`.

La chronologie combine :
- **Wikidata** : naissance, décès, fonctions, distinctions, conflits, mariage ;
- **l'article Wikipédia** : phrases datées, grades, fonctions, titres et distinctions extraits des phrases de nomination et des listes « États de service ».

Durée : environ 15 à 30 s par militaire. `--tous` prend environ 25 minutes pour 91 militaires.

### 2.3 Entourage, lieux et datation par lien

```bash
python manage.py construire_chronologie 90 --entourage
python manage.py construire_chronologie --tous --entourage   # ceux dont l'entourage n'est pas fait
```

Ici, « déjà traité » veut dire que l'entourage est fait : un militaire qui n'a que sa chronologie est repris (chronologie et entourage). Refaire une chronologie sans `--entourage` efface l'entourage des événements : « entourage fait le » redevient vide.

En plus de la chronologie, l'option `--entourage` :
- crée les **personnes** (famille Wikidata, personnes citées dans l'article) et les **lieux** (carte « Lieux de sa vie », territoires) ;
- relie chaque phrase de la frise aux personnes et aux lieux qu'elle cite ;
- **date par lien** les phrases sans date, en suivant leurs liens vers les articles de lieux et d'événements. Exemple : la rencontre d'Auxerre de Ney, datée du 18/03/1815 grâce à l'article « Auxerre » ;
- ajoute les **mentions croisées** : phrases datées des articles des lieux qui citent le militaire.

### 2.4 Décès, descendance et liens de parenté

```bash
python manage.py completer_fiches 90               # un militaire (pk ou QID)
python manage.py completer_fiches --tous           # ceux qui ne sont pas encore traités
python manage.py completer_fiches --tous --force   # tout refaire
```

Type de décès, section « Descendance » de l'article, liens de parenté (sœur, belle-mère…) et professionnels (dame de compagnie, aide de camp…). La commande reconstruit le graphe Réseau à la fin (`--sans-graphe` pour l'éviter). Un type de décès corrigé dans l'admin n'est plus recalculé. Détail : voir le README.

Durée : **3 à 10 minutes par militaire**, car chaque article lié doit être lu. Pour tous les militaires, lancez la commande en arrière-plan :

```bash
nohup python manage.py construire_chronologie --tous --entourage > entourage.log 2>&1 &
tail -f entourage.log
```

### 2.4 Ordre conseillé pour une base neuve

```bash
python manage.py migrate
python manage.py importer_batailles "Bataille d'Austerlitz" "Bataille d'Iéna" "Bataille d'Eylau"
python manage.py construire_chronologie --tous
python manage.py construire_chronologie 90 --entourage    # militaires choisis
python manage.py graphe_liens --construire                # graphe Kùzu des liens
```

### 2.5 Graphe des liens entre personnes (Kùzu)

```bash
python manage.py graphe_liens --construire                       # (re)construire le graphe depuis SQLite
python manage.py graphe_liens "Michel Ney"                       # liens directs (+1)
python manage.py graphe_liens 90 --profondeur 2 --html ney.html  # page interactive
python manage.py graphe_liens Q40756 --profondeur 3 --types famille,mariage,commandement
python manage.py graphe_liens "Michel Ney" --json ney.json       # résultat brut
```

Dans l'application : menu **Réseau** (`/reseau/`). Les personnes de la liste se choisissent dans l'admin (case « dans la liste Réseau » des militaires et des personnes). Le graphe (`graphe.kuzu`) est une copie de la base : relancer `--construire` après un import ou une chronologie.

### 2.5 bis Chaîne complète en traitements unitaires (`manage.py batch`)

La commande `batch` enchaîne toutes les étapes d'alimentation. Chaque traitement porte sur **une seule** bataille, un seul militaire ou une seule guerre : il lance une commande Django dans un sous-processus, et son code retour est testé (0 = OK, sinon KO ; 124 = délai d'une heure dépassé).

| Étape | Un traitement = | Commande lancée |
|---|---|---|
| `import` | une bataille du second lot (`batch/listes/<QID>.txt`) | `importer_batailles --guerre <QID> "<titre>"` |
| `resumes` | une bataille sans courte description | `completer_resumes <pk>` |
| `relier-batailles` | l'article d'une bataille | `relier_batailles --batailles <pk> --militaires` |
| `relier-militaires` | l'article d'un militaire | `relier_batailles --batailles --militaires <pk>` |
| `traites` | une guerre | `importer_traites <QID>` |
| `graphe` | – | `graphe_liens --construire` |
| `entourage` | un militaire sans entourage | `construire_chronologie <pk> --entourage` |
| `fiches` | un militaire sans fiche | `completer_fiches <pk> --sans-graphe --sans-liens-personnes` |
| `liens-personnes` | – (global) | `completer_fiches --liens-personnes` |
| `graphe-final` | – | `graphe_liens --construire` |

```bash
python manage.py batch --arriere-plan                 # toutes les étapes, détaché du terminal
python manage.py batch relier-militaires fiches       # seulement ces étapes, au premier plan
python manage.py batch --guerre Q18817 --arriere-plan # seulement les batailles de la Première Coalition et leurs militaires
python manage.py precharger_cache Q249232            # précharge le cache Wikipédia / Wikidata d'une guerre (étape « cache » du batch)
# --paralleles N (défaut 1) : à éviter avec Wikidata, qui répond 429 (« trop de requêtes ») dès 3 traitements simultanés
python manage.py batch --bilan                        # OK / DÉJÀ / KO par étape, et liste des KO
python manage.py batch --arreter                      # arrêt (le traitement interrompu est noté ARRÊT)
tail -f batch/journal.log                             # suivi
```

La journalisation passe par le module `logging` (`batailles/journalisation.py`), sans redirection de shell :
- `batch/journal.log` : une ligne par lancement, `date | statut | étape | cible | durée | code retour`. Statuts : OK, KO, DÉJÀ (importée avant le batch), ARRÊT, DÉBUT / FIN d'étape, ERREUR (erreur du batch lui-même). Ce fichier n'est jamais tourné : il sert à la reprise.
- `batch/sorties/<étape>.log` : sortie complète des commandes, pour comprendre un KO (fichiers tournants, 10 Mo × 5 par étape). `batch/sorties/batch.log` : trace d'une erreur du batch.
- **Reprise** : un traitement déjà OK ou DÉJÀ n'est pas relancé. Après un arrêt ou des KO, relancer la commande suffit.
- Au démarrage, le batch attend qu'aucune autre commande lourde (import, liaison, chronologie, fiches, traités) ne tourne.
- Les commandes `importer_batailles`, `relier_batailles`, `construire_chronologie`, `completer_fiches` et `completer_resumes` sortent en code 1 dès qu'un élément a échoué.

### 2.6 Consulter et corriger

| Page | URL |
|---|---|
| Batailles (carte et liste) | `/` |
| Fiche bataille | `/batailles/<pk>/` |
| Militaires (filtre par catégorie) | `/militaires/` |
| Maréchaux | `/militaires/?categorie=marechal` |
| Souverains | `/souverains/` |
| Statistiques (forces et pertes) | `/statistiques/` |
| Fiche militaire (carte, chronologie, entourage) | `/militaires/<pk>/` |
| Admin (correction manuelle) | `/admin/` |

Une correction faite dans l'admin est écrasée au prochain import ou à la prochaine reconstruction du même élément.

### 2.7 Sauvegarde de la base

La base est un seul fichier SQLite :

```bash
cp db.sqlite3 sauvegardes/db-$(date +%F).sqlite3                       # copie simple
tar czf sauvegardes/media-$(date +%F).tgz media/                          # portraits ajoutés à la main
python manage.py dumpdata batailles --indent 2 > batailles.json         # export JSON
python manage.py loaddata batailles.json                                # réimport
```

---

## 3. Déploiement sur un serveur

En production, les réglages sensibles se passent par des variables d'environnement (voir `config/settings.py`) :

| Variable | Rôle | Exemple |
|---|---|---|
| `DJANGO_SECRET_KEY` | Clé secrète, **obligatoire** en production : sans elle, le démarrage échoue (pas de clé par défaut). Ne jamais la commiter | voir la commande ci-dessous |
| `DJANGO_DEBUG` | `0` pour désactiver le mode debug | `0` |
| `DJANGO_ALLOWED_HOSTS` | Noms d'hôte autorisés, séparés par des virgules | `napoleon.example.org` |

```bash
# Générer une clé secrète
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"

export DJANGO_SECRET_KEY='…'
export DJANGO_DEBUG=0
export DJANGO_ALLOWED_HOSTS=napoleon.example.org

python manage.py migrate
python manage.py collectstatic --noinput        # copie CSS/JS dans staticfiles/
python manage.py check --deploy                 # liste les réglages de sécurité à revoir

pip install gunicorn
gunicorn config.wsgi --bind 0.0.0.0:8000        # derrière un proxy (nginx…) qui sert staticfiles/ et media/
```

Les portraits ajoutés à la main dans l'admin (champ « portrait local » d'un militaire, pour une image absente de Wikimedia Commons) sont dans `media/portraits/`. Django ne les sert qu'en développement : en production, le proxy doit servir `media/` à l'adresse `/media/`. Ce dossier est hors Git ; sauvegardez-le avec la base.

Les tuiles OpenStreetMap exigent un en-tête `Referer`. Le réglage `SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"` de `settings.py` est donc à conserver.

---

## 4. Publier le code sur GitHub

Prérequis : [GitHub CLI](https://cli.github.com/) (`gh`) installé et authentifié (`gh auth login`).

```bash
# 1. Initialiser le dépôt local
git init -b main
git status                          # vérifier ce qui sera commité
```

Le `.gitignore` exclut `.venv/`, `db.sqlite3`, `staticfiles/`, `media/`, `dist/` et `build/`. Ne commitez jamais de clé secrète ni de jeton.

```bash
git add .
git commit -m "Premier commit : batailles, militaires, chronologies et cartes"

# 2. Créer le dépôt sur GitHub et pousser (privé par défaut ; --public pour un dépôt public)
gh repo create napoleon-batailles --private --source=. --remote=origin --push

# 3. Ensuite, à chaque évolution
git add -A
git commit -m "Description de la modification"
git push

# Ouvrir le dépôt dans le navigateur
gh repo view --web
```

Pour marquer une version, en cohérence avec la version publiée sur PyPI :

```bash
git tag v0.1.0
git push origin v0.1.0
gh release create v0.1.0 --title "v0.1.0" --notes "Première version"
```

---

## 5. Publier le paquet sur TestPyPI puis PyPI

Le paquet `napoleon-batailles` contient l'application Django `batailles` : modèles, migrations, commandes, gabarits, fichiers statiques. Sa configuration est dans `pyproject.toml`.

**Avant la première publication :**
- ajoutez dans `pyproject.toml` les auteurs (`authors = [{ name = "…" }]`) et une licence (`license = "MIT"`, par exemple), avec le fichier `LICENSE` correspondant ;
- créez un compte sur [test.pypi.org](https://test.pypi.org/account/register/) et un autre sur [pypi.org](https://pypi.org/account/register/). Ce sont deux comptes distincts ;
- créez un **jeton d'API** sur chacun : *Account settings → API tokens*.

### 5.1 Construire

À chaque nouvelle version, augmentez d'abord `version` dans `pyproject.toml` : PyPI refuse de republier un même numéro de version.

```bash
pip install --upgrade build twine
rm -rf dist/
python -m build                     # crée dist/*.whl et dist/*.tar.gz
twine check dist/*                  # vérifie les métadonnées et le README
```

### 5.2 TestPyPI (répétition)

```bash
twine upload --repository testpypi dist/*
# Utilisateur : __token__   Mot de passe : le jeton TestPyPI (pypi-…)
```

Pour tester l'installation dans un environnement vierge :

```bash
python3 -m venv /tmp/test-napoleon && source /tmp/test-napoleon/bin/activate
pip install --index-url https://test.pypi.org/simple/ \
            --extra-index-url https://pypi.org/simple/ \
            napoleon-batailles
python -c "import batailles; print('installation OK')"
deactivate
```

L'option `--extra-index-url` va chercher les dépendances (Django, requests…) sur le vrai PyPI.

### 5.3 PyPI (publication définitive)

```bash
twine upload dist/*
# Utilisateur : __token__   Mot de passe : le jeton PyPI (pypi-…)
```

Pour ne pas retaper les jetons, créez `~/.pypirc`. Ce fichier ne doit jamais être commité. Protégez-le avec `chmod 600 ~/.pypirc` :

```ini
[distutils]
index-servers = pypi testpypi

[pypi]
username = __token__
password = pypi-…

[testpypi]
repository = https://test.pypi.org/legacy/
username = __token__
password = pypi-…
```

### 5.4 Utiliser le paquet dans un autre projet Django

```bash
pip install napoleon-batailles
```

```python
# settings.py
INSTALLED_APPS = [..., "batailles"]
WIKIMEDIA_USER_AGENT = "MonProjet/1.0 (contact)"
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

# urls.py
path("", include("batailles.urls")),
```

```bash
python manage.py migrate
python manage.py importer_batailles
```

---

## 6. Récapitulatif

| Besoin | Commande |
|---|---|
| Lancer le site | `python manage.py runserver` |
| Lancer les tests | `python manage.py test` |
| Importer des batailles | `python manage.py importer_batailles "Bataille de …"` |
| Recalculer les statistiques | `python manage.py extraire_effectifs` |
| Chronologie d'un militaire | `python manage.py construire_chronologie <pk>` |
| Chronologie + lieux + entourage | `python manage.py construire_chronologie <pk> --entourage` |
| Compléter toutes les chronologies | `python manage.py construire_chronologie --tous` |
| Refaire un militaire déjà traité | `python manage.py construire_chronologie <pk> [--entourage] --force` |
| Sauvegarder la base | `cp db.sqlite3 sauvegardes/db-$(date +%F).sqlite3` |
| Pousser sur GitHub | `git add -A && git commit -m "…" && git push` |
| Construire le paquet | `python -m build && twine check dist/*` |
| Publier sur TestPyPI | `twine upload --repository testpypi dist/*` |
| Publier sur PyPI | `twine upload dist/*` |
