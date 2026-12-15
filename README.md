# Airbnb Lakehouse

**Un lakehouse Delta Lake de bout en bout qui suit la professionnalisation de la location courte durée à Amsterdam, et prouve d'où vient chaque chiffre.**

[![ci](https://github.com/chameauu/Airbnb-lakehouse/actions/workflows/ci.yml/badge.svg)](https://github.com/chameauu/Airbnb-lakehouse/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![Delta Lake](https://img.shields.io/badge/Delta%20Lake-delta--rs%201.6.6-00ADD4)
![DuckDB](https://img.shields.io/badge/DuckDB-2.0.0-FFF000?logo=duckdb&logoColor=black)
![Apache Arrow](https://img.shields.io/badge/Apache%20Arrow-26.0.1-1F4E79)
![SeaweedFS](https://img.shields.io/badge/SeaweedFS-4.48%20S3-2E7D32)
![Superset](https://img.shields.io/badge/Superset-dashboards-20A6C9?logo=apachesuperset&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![uv](https://img.shields.io/badge/uv-0.12.17-DE5FE9?logo=uv&logoColor=white)
![tests](https://img.shields.io/badge/tests-36%20passed-2EA44F?logo=pytest&logoColor=white)
![data](https://img.shields.io/badge/data-CC%20BY%204.0-lightgrey)

**Français** · [English](README.en.md)

**Airbnb Lakehouse** est un entrepôt Delta Lake local à trois couches (bronze, silver, gold),
construit sur les données Inside Airbnb d'Amsterdam. Pas de Spark, pas de Java, pas de cloud.

**Contexte métier.** À Amsterdam, la location touristique est accusée de réduire l'offre de
logements. Le projet demande : **se professionnalise-t-elle ?** Autrement dit, passe-t-elle aux
mains d'hôtes qui gèrent plusieurs logements ?

**Ce que le projet démontre.** Sur quatre instantanés réels, un format de table ouvert rend
chaque chiffre historisé et vérifiable : évolution de schéma, MERGE audité, effacement réel,
contraintes, historique et optimisation.

**Pour voir le projet :** [vidéo de démonstration](https://drive.google.com/file/d/14z0N-jrbVVimF_RuJRcFqvadGzbVFx7y/view) · [présentation](docs/presentation.pptx) (PowerPoint) · [guide d'installation](docs/guide_installation.pdf) (PDF)

## Sommaire

1. [Architecture et couches](#1-architecture-et-couches)
2. [Le rôle de Delta Lake](#2-le-rôle-de-delta-lake)
3. [Les analyses : DuckDB et Apache Arrow](#3-les-analyses--duckdb-et-apache-arrow)
4. [La gouvernance](#4-la-gouvernance)
5. [Les six démonstrations](#5-les-six-démonstrations)
6. [Le tableau de bord](#6-le-tableau-de-bord)
7. [Architecture du projet](#7-architecture-du-projet)
8. [Guide d'installation](#8-guide-dinstallation)
9. [Limites du projet](#9-limites-du-projet)

## 1. Architecture et couches

![Architecture du lakehouse](docs/images/architecture.png)

Les annonces et les avis publiés par Inside Airbnb (quatre instantanés trimestriels) traversent
trois couches de tables Delta, stockées dans SeaweedFS, un S3 local lancé par Docker.

- 🥉 **Bronze : la donnée brute.** Les fichiers sont copiés tels quels, toutes les colonnes en
  texte, un lot par instantané avec le sha256 de son fichier source. C'est la preuve de ce que la
  source a publié.
- 🥈 **Silver : la donnée propre.** Types convertis une seule fois (`"$184.00"` → `184.00`),
  doublons supprimés, six règles de validité. Une ligne invalide part en quarantaine avec la
  règle violée ; une valeur absente reste NULL, jamais 0.
- 🥇 **Gold : la donnée qui répond aux questions.** Cinq agrégats métier par lot. Quand un lot
  arrive ou est corrigé, seule sa partition est recalculée.

Une copie de gold, `serving/lake.duckdb`, alimente le tableau de bord Apache Superset (section 6).

## 2. Le rôle de Delta Lake

Une table Delta, c'est des fichiers **Parquet** (les données) plus un dossier **`_delta_log/`**,
le journal des transactions. Chaque écriture ajoute une entrée au journal, appelée *commit*, et
crée une nouvelle **version** de la table. C'est ce journal qui transforme un simple dossier de
fichiers en table fiable.

| Ce que Delta apporte | Où le projet s'en sert |
|---|---|
| **Atomicité** : une écriture réussit entièrement ou ne laisse aucune trace | une écriture qui viole une contrainte est rejetée sans changer la version (démo 4) |
| **Versions et voyage dans le temps** : relire la table telle qu'elle était à la version N | comparer gold avant et après le dernier lot (analyse Q7) |
| **Évolution de schéma** : ajouter des colonnes sans réécrire l'existant | les 5 colonnes de mars 2026 (démo 1) |
| **MERGE, UPDATE, DELETE** sur des fichiers immuables | corrections (démo 2), effacement RGPD (démo 3) |
| **Contraintes** vérifiées à chaque écriture | `price_eur >= 0` (démo 4) |
| **Historique** : qui a écrit quoi, quand et comment | lignage et audit (démo 5, analyse Q8) |
| **OPTIMIZE et Z-order** : regrouper et trier les fichiers | lectures plus rapides (démo 6) |

Le projet utilise **delta-rs** (le paquet Python `deltalake`), une implémentation de Delta Lake
écrite en Rust. Elle n'a besoin ni de Spark ni de Java : tout tient dans un processus Python.
Toutes les écritures du projet passent par delta-rs.

## 3. Les analyses : DuckDB et Apache Arrow

**DuckDB** est un moteur SQL qui tourne dans le processus Python, sans serveur. Il lit les
fichiers `.csv.gz` et les tables Delta, et c'est lui qui calcule : la conversion des types en
silver, les agrégats gold et les huit analyses. Il ne modifie jamais les tables : il lit et
calcule, delta-rs écrit.

**Apache Arrow** est le format de données en mémoire, en colonnes, que les deux outils partagent.
DuckDB rend ses résultats sous forme de table Arrow, et delta-rs écrit directement cette table en
Parquet. Les données passent d'un outil à l'autre sans conversion ni copie ligne par ligne :

```mermaid
flowchart LR
    A["Fichier CSV<br/>.csv.gz"] --> B["DuckDB<br/>lit et calcule en SQL"]
    B --> C["Table Arrow<br/>en mémoire"]
    C --> D["delta-rs<br/>écrit le commit"]
    D --> E["Parquet + _delta_log<br/>sur SeaweedFS"]
```

`uv run python -m analysis.scenarios` répond à huit questions. Pour chacune, il écrit dans
`analysis/out/` la requête (`.sql`), le résultat (`.csv`) et un rapport (`.md`) qui donne une
interprétation et nomme une limite. Les six premières sont des questions métier, les deux
dernières montrent ce que le lakehouse permet.

| # | Question | Résultat principal | Limite |
|---|---|---|---|
| Q1 | Les hôtes professionnels dominent-ils le marché ? | Non : les hôtes à 10 annonces ou plus ne détiennent que 2,6 à 3,6 % du parc | un identifiant d'hôte ne dit pas qui est derrière |
| Q2 | Quel est le prix médian, et sur quelle part du parc ? | environ 290–297 €, stable ; mais seuls 56 à 86 % des annonces ont un prix (0 % en décembre) | le chiffre vaut pour les annonces avec prix |
| Q3 | Quelle part du parc n'est jamais disponible ? | 35,8 à 40,5 % ; mars (7,5 %) est un artefact de collecte | disponibilité annoncée, pas réservations |
| Q4 | Les annonces se renouvellent-elles ? | 70,2 % des annonces sont présentes dans les quatre instantanés | une annonce absente peut juste ne pas avoir été collectée |
| Q5 | Les prix d'une même annonce changent-ils ? | Peu : médiane +0 % puis +1,35 % d'un trimestre à l'autre | prix demandé, pas prix payé |
| Q6 | Les hôtes agrandissent-ils leur portefeuille ? | Non : plus de 96 % des hôtes restent stables | un même gestionnaire peut avoir plusieurs comptes |
| Q7 | *Voyage dans le temps* : que disait gold avant le dernier lot ? | version 2 : juin, 2,6 % de pros ; version 3 : septembre, 2,71 %. La ligne de juin est identique dans les deux versions | possible tant que l'historique n'est pas vacuumé |
| Q8 | *Audit* : d'où vient chaque chiffre ? | les 4 lots remontent au sha256 de leur fichier source ; versions et rejets lus dans les journaux Delta | la traçabilité s'arrête au fichier publié |

## 4. La gouvernance

La gouvernance répond à trois questions : la donnée est-elle fiable, d'où vient-elle, et
respecte-t-elle le RGPD ? Une seule commande produit tout, à partir du lac lui-même :

```bash
uv run python -m governance.report
```

| Thème | Ce qui est produit | À quoi ça sert |
|---|---|---|
| **Qualité** | table Delta `meta/quality_log` | pour chaque lot et chacune des six règles : lignes en violation, lignes en quarantaine, taux |
| **Lignage** | table Delta `meta/lineage` | pour chaque commit de chaque table : opération, lignes écrites, table et version sources |
| **Catalogue** | `governance/out/catalog.md` | la liste des tables : couche, lignes, colonnes, partitionnement, version |
| **Dictionnaire** | `governance/out/data_dictionary.md` | chaque colonne avec son type et sa signification |
| **RGPD** | table Delta `governance/erasure_register` | une ligne par demande d'effacement, avec un hash salé, jamais un nom |

Le registre ne garde que le hash de l'identifiant de la personne effacée. À chaque nouvelle
ingestion, les avis dont l'identifiant correspond à un hash du registre sont écartés : une
personne effacée ne revient pas avec le lot suivant.

## 5. Les six démonstrations

Chaque démonstration est un script : `uv run python -m demos.<nom>`. Il vérifie lui-même ses
résultats, échoue si une vérification ne passe pas, et enregistre ses preuves avant/après dans
`assets/<nom>/`.

**Démo 1 — Évolution de schéma** (`demo1_schema_evolution`)

- *Question* : que se passe-t-il quand la source ajoute des colonnes ?
- *Ce que fait le script* : en mars 2026, Inside Airbnb a ajouté 5 colonnes `price_quote_*`. Le
  script compare la table bronze avant (version 0) et après (version 3) l'arrivée de ce lot.
- *Résultat* : on passe de 89 à 94 colonnes sans réécrire les anciens lots. Dans le lot de
  décembre, les nouvelles colonnes valent NULL à 100 % et 0 à 0 % : une valeur absente n'est pas
  transformée en zéro.
- *Preuve* : `before.txt`, `after.txt`.

![Démo 1 — Évolution de schéma](docs/images/demos/demo1_schema_evolution.fr.png)

**Démo 2 — MERGE et audit** (`demo2_merge_audit`)

- *Question* : comment corriger des données déjà publiées, et garder une trace de la correction ?
- *Ce que fait le script* : un lot de correction (5 prix corrigés et 1 nouvelle annonce) entre
  d'abord en bronze, comme toute donnée source, puis il est typé et fusionné dans silver par un
  `MERGE`.
- *Résultat* : 5 lignes mises à jour, 1 insérée. L'écart total est de +492,97 €, exactement
  l'écart attendu. L'ancienne version reste lisible par voyage dans le temps.
- *Preuve* : `before.txt`, `bronze.txt`, `merge.txt`, `after.txt`.

![Démo 2 — MERGE et audit](docs/images/demos/demo2_merge_audit.fr.png)

**Démo 3 — Effacement RGPD** (`demo3_erasure`)

- *Question* : peut-on vraiment effacer une personne d'un format qui garde l'historique ?
- *Ce que fait le script* : il efface un auteur d'avis de bronze (4 lignes) et de silver (1 ligne),
  en quatre temps :
  1. `DELETE` : la ligne disparaît de la version courante ;
  2. l'ancienne version la montre encore : l'effacement n'est pas fini ;
  3. `VACUUM` : les anciens fichiers sont supprimés ;
  4. l'ancienne version n'est plus lisible.
- *Résultat* : la personne n'existe plus dans aucune couche. Gold ne contient pas d'avis
  individuels. Le registre garde une seule entrée, sous forme de hash et jamais de nom, et une
  réingestion de la personne est bloquée.
- *Preuve* : 7 fichiers, de `before.txt` à `register.txt`.

![Démo 3 — Effacement RGPD](docs/images/demos/demo3_erasure.fr.png)

**Démo 4 — Contraintes et atomicité** (`demo4_constraint_atomicity`)

- *Question* : une écriture invalide peut-elle laisser la table à moitié modifiée ?
- *Ce que fait le script* : il ajoute la contrainte `price_eur >= 0`, puis tente d'écrire un prix
  de −5.
- *Résultat* : l'écriture est rejetée. La table reste à la même version et au même nombre de
  lignes : rien n'a été écrit.
- *Preuve* : `before.txt`, `error.txt` (le message d'erreur exact), `after.txt`.

![Démo 4 — Contraintes et atomicité](docs/images/demos/demo4_constraint_atomicity.fr.png)

**Démo 5 — Historique des transactions** (`demo5_transaction_history`)

- *Question* : peut-on savoir qui a écrit quoi, et quand ?
- *Ce que fait le script* : il lit le journal Delta de bronze.
- *Résultat* : une version par lot, chacune avec son horodatage, son opération et ses métriques.
  Le journal sert de lignage.
- *Preuve* : `history.txt`.

![Démo 5 — Historique des transactions](docs/images/demos/demo5_transaction_history.fr.png)

**Démo 6 — OPTIMIZE et Z-order** (`demo6_optimize_zorder`)

- *Question* : comment garder des lectures rapides quand les petits fichiers s'accumulent ?
- *Ce que fait le script* : il travaille sur une copie volontairement fragmentée, la compacte,
  puis trie les avis par annonce (Z-order sur `listing_id`).
- *Résultat* : la compaction passe de 135 à 4 fichiers (de 100,4 à 56,6 Mo). Après le Z-order,
  un filtre lit 1 fichier sur 2 au lieu de 4 sur 4.
- *Preuve* : `baseline.txt`, `compacted.txt`, `zorder.txt`.

![Démo 6 — OPTIMIZE et Z-order](docs/images/demos/demo6_optimize_zorder.fr.png)

## 6. Le tableau de bord

**Amsterdam Short-Term Rentals · Market Monitor** est un tableau de bord Apache Superset posé
sur gold. Il est défini dans le code, dans `dashboards/superset/dashboard.py` (jeux de données,
métriques, 23 graphiques, mise en page, filtres), et chargé à chaque démarrage du conteneur :
rien n'est configuré à la main, et un redémarrage sert exactement ce que décrit le fichier.

![Onglet Market overview](docs/images/dashboard/market_overview.png)

| Onglet | À quelle question il répond |
|---|---|
| **Market overview** | Six indicateurs clés avec leur tendance et l'écart avec le snapshot précédent ; offre, ratios de structure du marché, prix demandé et disponibilité dans le temps |
| **Neighbourhoods** | Prix médian par quartier, tableau de synthèse (quartiles de prix, part avec prix, couverture des licences), prix par quartier et par snapshot, prix contre disponibilité |
| **Supply & demand** | Stock inactif par quartier, répartition des annonces, types de logement et demande mesurée par les avis |
| **Data quality & lineage** | Violations des règles par snapshot, version Delta derrière chaque graphique, chaque commit avec la version qu'il a lue |

Trois filtres (snapshot, quartier, type de logement) n'agissent que sur les graphiques où ils ont
un sens. Le snapshot vaut par défaut le dernier lot ; les courbes de tendance montrent toujours
tous les snapshots.

- **Une seule couche sémantique.** Quatre jeux de données virtuels joignent les tables gold et
  portent des métriques certifiées. Les ratios sont calculés sur des sommes de comptes
  (`SUM(priced) / SUM(listings)`) et restent justes à tout niveau d'agrégation ; les prix sont
  affichés en EUR, et un prix absent reste un vide.
- **Lecture seule.** Superset lit `serving/lake.duckdb` via `duckdb-engine`, depuis un dossier
  monté en lecture seule. Les tables Delta restent la référence.
- **Testé.** `tests/test_dashboard.py` vérifie la mise en page et la portée des filtres, et
  exécute la requête de chaque graphique sur le fichier exporté. `dashboards/superset/capture.py`
  ouvre chaque onglet dans un navigateur sans interface, échoue à la moindre erreur de graphique
  et produit les images de cette page.

<details>
<summary>Les trois autres onglets</summary>

![Onglet Neighbourhoods](docs/images/dashboard/neighbourhoods.png)

![Onglet Supply & demand](docs/images/dashboard/supply_demand.png)

![Onglet Data quality & lineage](docs/images/dashboard/data_quality_lineage.png)

</details>

## 7. Architecture du projet

```
Airbnb-lakehouse/
├── README.md, README.en.md    ce document (français, anglais)
├── docker-compose.yml         SeaweedFS (S3 local) et Superset
├── pyproject.toml, uv.lock    dépendances Python épinglées
├── .env.example               modèle de configuration (à copier en .env)
├── data/manifest.csv          URL, taille et sha256 de chaque fichier source
├── scripts/
│   ├── download_sources.py    télécharge les données et vérifie leur sha256
│   └── check_environment.py   vérifie que la pile fonctionne avant de construire
├── ingest/                    couche bronze, lecture du .env, effacements RGPD
├── transform/                 couches silver et gold, règles de validité
├── analysis/
│   ├── scenarios.py           les 8 analyses
│   ├── export_duckdb.py       copie serving/lake.duckdb pour Superset
│   └── out/                   résultats : q1 … q8 (.sql, .csv, .md)
├── dashboards/superset/       le tableau de bord en code, son image et son chargement
├── demos/                     les 6 démonstrations
├── assets/                    preuves des démonstrations, un dossier par démo
├── governance/                qualité, lignage, catalogue ; documents générés dans out/
├── tests/                     36 tests unitaires et d'intégration
└── docs/                      présentation, guide d'installation, schémas, images des démos et du tableau de bord
```

## 8. Guide d'installation

Ce guide existe aussi en PDF : [guide_installation.pdf](docs/guide_installation.pdf).

Testé sur Ubuntu 26.04.1 LTS ; Windows 10/11 passe par WSL 2. Minimum : 4 cœurs, 8 Go de RAM, 3 Go de disque libre, accès Internet.

| Logiciel | Version |
|---|---|
| Docker / Docker Compose | 29.10.1 / v5.8.0 |
| uv | 0.12.17 |
| Python (installé par uv) | 3.13.15 |
| `deltalake` / `duckdb` / `pyarrow` | 1.6.6 / 2.0.0 / 26.0.1 (épinglés dans `uv.lock`) |
| SeaweedFS (image Docker) | 4.48 |

**Étape 1 : installer les outils**

Sous Linux (Ubuntu) :

```bash
sudo apt-get update && sudo apt-get install -y git curl openssl
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER" && newgrp docker
curl -LsSf https://astral.sh/uv/0.12.17/install.sh | sh
source "$HOME/.local/bin/env"
```

Sous Windows 10 ou 11, le projet tourne dans Ubuntu avec WSL 2 (variante non testée sur la
machine de référence) :

1. dans PowerShell en administrateur, `wsl --install -d Ubuntu`, puis redémarrer ;
2. installer Docker Desktop et activer *Resources → WSL integration → Ubuntu* ;
3. dans le terminal Ubuntu :

```bash
sudo apt-get update && sudo apt-get install -y git curl openssl
curl -LsSf https://astral.sh/uv/0.12.17/install.sh | sh
source "$HOME/.local/bin/env"
```

Toutes les étapes suivantes se lancent dans ce terminal Ubuntu, avec le dépôt cloné dans le
dossier personnel Linux (`~`), pas dans `/mnt/c`.

**Étape 2 : récupérer le code**

```bash
git clone https://github.com/chameauu/Airbnb-lakehouse.git
cd Airbnb-lakehouse
```

**Étape 3 : créer la configuration.** Tous les modules lisent les clés et le sel RGPD dans `.env`,
qui n'est jamais versionné. La seconde commande génère un sel aléatoire.

```bash
cp .env.example .env
sed -i "s/^LAKEHOUSE_PII_SALT=.*/LAKEHOUSE_PII_SALT=$(openssl rand -hex 32)/" .env
```

**Étape 4 : démarrer le stockage et créer le bucket**

```bash
docker compose up -d seaweedfs
sleep 10
curl -X PUT http://127.0.0.1:8333/lakehouse
```

**Étape 5 : créer l'environnement Python et vérifier la pile**

```bash
uv sync --frozen
uv run python -m scripts.check_environment     # attendu : 4/4 passed
```

**Étape 6 : télécharger les données** (8 fichiers, 275 Mo, sha256 vérifiés)

```bash
uv run python -m scripts.download_sources
```

**Étape 7 : construire les couches, dans cet ordre**

```bash
uv run python -m ingest.bronze             # 38 319 annonces en bronze
uv run python -m ingest.bronze_reviews     # 2 078 940 avis en bronze
uv run python -m transform.silver          # 38 043 lignes valides, 276 en quarantaine
uv run python -m transform.reviews         # 604 786 avis distincts
uv run python -m transform.gold            # 5 tables gold
```

**Étape 8 : analyses, gouvernance et démonstrations**

```bash
uv run python -m analysis.scenarios
uv run python -m governance.report
for d in demo1_schema_evolution demo2_merge_audit demo3_erasure \
         demo4_constraint_atomicity demo5_transaction_history demo6_optimize_zorder; do
  uv run python -m demos.$d
done
```

La démo 4 affiche volontairement une `DeltaError` : c'est l'écriture rejetée qu'elle démontre.

**Étape 9 : vérifier**

```bash
uv run python -m pytest -q                 # attendu : 36 passed
```

**Étape 10 (facultative) : le tableau de bord Superset**

Ajouter à `.env` une clé secrète et un mot de passe administrateur, générés chacun avec
`python3 -c "import secrets; print(secrets.token_urlsafe(32))"` :

```
SUPERSET_SECRET_KEY=<généré>
SUPERSET_ADMIN_PASSWORD=<généré>
```

```bash
uv run python -m analysis.export_duckdb    # écrit serving/lake.duckdb
docker compose up -d --build superset      # la première construction prend quelques minutes
```

Ouvrir <http://localhost:8088>, se connecter en `admin`, puis **Dashboards → Amsterdam
Short-Term Rentals · Market Monitor**. Après un rafraîchissement de gold, relancer l'export puis
`docker compose restart superset`.

Pour régénérer les images du tableau de bord (Superset démarré, Chromium installé une fois avec
`uv run --no-project --with playwright playwright install chromium`) :

```bash
set -a; . ./.env; set +a
uv run --no-project --with playwright python dashboards/superset/capture.py
```

**En cas de problème**

| Symptôme | Correction |
|---|---|
| `missing configuration: ...` | le fichier `.env` manque : refaire l'étape 3 |
| `NoSuchBucket` | le bucket n'existe pas : `curl -X PUT http://127.0.0.1:8333/lakehouse` |
| `Connection refused` sur le port 8333 | le conteneur est arrêté : `docker compose up -d seaweedfs` |
| `permission denied` avec Docker | se déconnecter puis se reconnecter (groupe `docker`) |
| `ModuleNotFoundError` | lancer `uv run python -m ...` depuis la racine du dépôt |
| Superset s'arrête sur `missing /data/lake.duckdb` | lancer d'abord l'export : `uv run python -m analysis.export_duckdb` |

**Repartir de zéro** : `docker compose --profile dashboards down -v && rm -rf data/frozen serving`, puis reprendre
à l'étape 4.

## 9. Limites du projet

**Les données**
- **Quatre instantanés, une seule ville.** Un an d'observation ne suffit pas pour parler de
  tendance de fond, ni pour généraliser au-delà d'Amsterdam.
- **Le lot de mars 2026 est incomplet.** Il compte 6 498 annonces contre environ 10 400 pour les
  autres : c'est un défaut de collecte, pas une chute du marché. Les variations autour de mars
  sont donc à lire avec prudence.
- **Les prix sont partiels.** Décembre 2025 n'a aucun prix, et les lots suivants n'en ont que pour
  86 %, 61 % puis 56 % des annonces. Un prix médian décrit les annonces qui ont un prix, pas tout
  le parc. C'est en plus un prix demandé, pas un prix payé.

**Les analyses**
- **La professionnalisation est sans doute sous-estimée.** Un hôte est un identifiant de compte
  anonymisé : une société qui gère plusieurs comptes apparaît comme plusieurs petits hôtes.
- **La disponibilité n'est pas l'occupation.** Le calendrier dit quand une annonce est ouverte à
  la réservation, pas si elle a été louée. Le fichier calendrier détaillé n'a pas été exploité.
- **Une annonce qui disparaît** peut avoir été retirée, louée à l'année, ou simplement pas
  collectée : la donnée ne permet pas de les distinguer.

**Les choix techniques**
- **Les règles de qualité sont peu éprouvées.** Une seule des six règles a rejeté des lignes
  (276) ; les cinq autres n'ont jamais été mises en défaut sur les données réelles.
- **Effacement et historique s'opposent.** Le VACUUM qui rend un effacement définitif détruit
  aussi les anciennes versions ; la démo d'effacement travaille donc sur une copie pour ne pas
  casser le voyage dans le temps des autres démos.
- **Les données sources sont figées.** Inside Airbnb ne garde que douze mois d'archives ; le
  projet repose sur une copie téléchargée et vérifiée par sha256.
- **Le tableau de bord est local et mono-utilisateur.** Superset garde sa configuration dans
  SQLite, n'écoute que sur localhost et montre le dernier export : il n'est pas plus frais que
  `serving/lake.duckdb`.

## Licence

Données [Inside Airbnb](https://insideairbnb.com/get-the-data/), licence **CC BY 4.0**. Aucune
ligne individuelle ni aucun nom de personne n'est publié.
