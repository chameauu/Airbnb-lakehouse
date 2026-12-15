# Airbnb Lakehouse

**An end-to-end Delta Lake lakehouse that tracks the professionalisation of short-term rental in Amsterdam, and proves where every number comes from.**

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

[Français](README.md) · **English**

**Airbnb Lakehouse** is a local, three-layer Delta Lake warehouse (bronze, silver, gold) over
the Inside Airbnb data for Amsterdam. No Spark, no Java, no cloud.

**Business context.** In Amsterdam, tourist rental is blamed for shrinking the housing supply.
The project asks: **is it becoming professionalised?** In other words, is it moving into the hands
of hosts who run several homes?

**What the project demonstrates.** On four real snapshots, an open table format makes every
number historised and verifiable: schema evolution, audited MERGE, real erasure, constraints,
history and optimisation.

**See the project:** [demo video](https://drive.google.com/file/d/14z0N-jrbVVimF_RuJRcFqvadGzbVFx7y/view) · [presentation](docs/presentation.pptx) (PowerPoint, in French) · [installation guide](docs/guide_installation.pdf) (PDF, in French)

## Contents

1. [Architecture and layers](#1-architecture-and-layers)
2. [The role of Delta Lake](#2-the-role-of-delta-lake)
3. [The analyses: DuckDB and Apache Arrow](#3-the-analyses-duckdb-and-apache-arrow)
4. [Governance](#4-governance)
5. [The six demos](#5-the-six-demos)
6. [The dashboard](#6-the-dashboard)
7. [Project layout](#7-project-layout)
8. [Installation guide](#8-installation-guide)
9. [Project limits](#9-project-limits)

## 1. Architecture and layers

![Lakehouse architecture](docs/images/architecture.png)

The listings and reviews published by Inside Airbnb (four quarterly snapshots) go through three
layers of Delta tables, stored in SeaweedFS, a local S3 started by Docker.

- 🥉 **Bronze: raw data.** Files are copied as they are, every column as text, one batch per
  snapshot with the sha256 of its source file. It proves what the source published.
- 🥈 **Silver: clean data.** Types converted once (`"$184.00"` → `184.00`), duplicates removed,
  six validity rules. An invalid row goes to quarantine with the rule it broke; a missing value
  stays NULL, never 0.
- 🥇 **Gold: data that answers questions.** Five business aggregates per batch. When a batch
  arrives or is corrected, only its partition is recomputed.

A copy of gold, `serving/lake.duckdb`, feeds the Apache Superset dashboard (section 6).

## 2. The role of Delta Lake

A Delta table is **Parquet** files (the data) plus a **`_delta_log/`** folder, the transaction
log. Each write adds an entry to the log, called a *commit*, and creates a new **version** of the
table. That log is what turns a plain folder of files into a reliable table.

| What Delta provides | Where the project uses it |
|---|---|
| **Atomicity**: a write fully succeeds or leaves no trace | a write that breaks a constraint is rejected without changing the version (demo 4) |
| **Versions and time travel**: read the table as it was at version N | compare gold before and after the latest batch (analysis Q7) |
| **Schema evolution**: add columns without rewriting existing data | the 5 columns of March 2026 (demo 1) |
| **MERGE, UPDATE, DELETE** on immutable files | corrections (demo 2), GDPR erasure (demo 3) |
| **Constraints** checked on every write | `price_eur >= 0` (demo 4) |
| **History**: what was written, when and how | lineage and audit (demo 5, analysis Q8) |
| **OPTIMIZE and Z-order**: group and sort files | faster reads (demo 6) |

The project uses **delta-rs** (the Python package `deltalake`), a Delta Lake implementation
written in Rust. It needs neither Spark nor Java: everything runs in one Python process. Every
write in the project goes through delta-rs.

## 3. The analyses: DuckDB and Apache Arrow

**DuckDB** is a SQL engine that runs inside the Python process, with no server. It reads the
`.csv.gz` files and the Delta tables, and it does the computing: type conversion in silver, the
gold aggregates and the eight analyses. It never modifies tables: DuckDB reads and computes,
delta-rs writes.

**Apache Arrow** is the in-memory, columnar data format both tools share. DuckDB returns its
results as an Arrow table, and delta-rs writes that table straight to Parquet. Data moves from
one tool to the other with no conversion and no row-by-row copy:

```mermaid
flowchart LR
    A["CSV file<br/>.csv.gz"] --> B["DuckDB<br/>reads and computes in SQL"]
    B --> C["Arrow table<br/>in memory"]
    C --> D["delta-rs<br/>writes the commit"]
    D --> E["Parquet + _delta_log<br/>on SeaweedFS"]
```

`uv run python -m analysis.scenarios` answers eight questions. For each, it writes to
`analysis/out/` the query (`.sql`), the result (`.csv`) and a report (`.md`) that gives an
interpretation and names one limitation. The first six are business questions; the last two
show what the lakehouse makes possible.

| # | Question | Main result | Limitation |
|---|---|---|---|
| Q1 | Do professional hosts dominate the market? | No: hosts with 10+ listings hold only 2.6–3.6% of stock | a host id does not say who is behind it |
| Q2 | What is the median price, and over what share of stock? | about 290–297 EUR, flat; but only 56–86% of listings have a price (0% in December) | the figure holds for priced listings |
| Q3 | What share of stock is never available? | 35.8–40.5%; March (7.5%) is a collection artefact | advertised availability, not bookings |
| Q4 | Do listings turn over? | 70.2% of listings appear in all four snapshots | a missing listing may simply not have been collected |
| Q5 | Does a listing's price change? | Barely: median +0% then +1.35% quarter to quarter | asking price, not price paid |
| Q6 | Do hosts grow their portfolios? | No: over 96% of hosts stay flat | one manager may run several accounts |
| Q7 | *Time travel*: what did gold say before the latest batch? | version 2: June, 2.6% professional; version 3: September, 2.71%. The June row is identical in both | possible only while history is not vacuumed |
| Q8 | *Audit*: where does every number come from? | all 4 batches trace back to their source file's sha256; versions and rejections read from the Delta logs | provenance stops at the published file |

## 4. Governance

Governance answers three questions: is the data reliable, where does it come from, and does it
respect the GDPR? One command produces everything, from the lake itself:

```bash
uv run python -m governance.report
```

| Topic | What is produced | What it is for |
|---|---|---|
| **Quality** | Delta table `meta/quality_log` | for each batch and each of the six rules: violating rows, quarantined rows, rate |
| **Lineage** | Delta table `meta/lineage` | for each commit of each table: operation, rows written, source table and version |
| **Catalog** | `governance/out/catalog.md` | the list of tables: layer, rows, columns, partitioning, version |
| **Dictionary** | `governance/out/data_dictionary.md` | every column with its type and meaning |
| **GDPR** | Delta table `governance/erasure_register` | one row per erasure request, with a salted hash, never a name |

The register keeps only the hash of the erased person's identifier. At every new ingest, reviews
whose identifier matches a hash in the register are dropped: an erased person does not come back
with the next batch.

## 5. The six demos

Each demo is a script: `uv run python -m demos.<name>`. It checks its own results, fails if a
check does not pass, and saves its before/after evidence to `assets/<name>/`.

**Demo 1 — Schema evolution** (`demo1_schema_evolution`)

- *Question*: what happens when the source adds columns?
- *What the script does*: in March 2026 Inside Airbnb added 5 `price_quote_*` columns. The script
  compares the bronze table before (version 0) and after (version 3) that batch arrived.
- *Result*: 89 columns become 94 without rewriting older batches. In the December batch the new
  columns are 100% NULL and 0% zero: a missing value is never turned into zero.
- *Evidence*: `before.txt`, `after.txt`.

![Demo 1 — Schema evolution](docs/images/demos/demo1_schema_evolution.en.png)

**Demo 2 — MERGE and audit** (`demo2_merge_audit`)

- *Question*: how do you correct data already published, and keep a trace of the correction?
- *What the script does*: a correction batch (5 corrected prices and 1 new listing) first enters
  bronze, like any source data, then is typed and merged into silver with a `MERGE`.
- *Result*: 5 rows updated, 1 inserted. The total moves by +492.97 EUR, exactly as expected.
  The old version stays readable through time travel.
- *Evidence*: `before.txt`, `bronze.txt`, `merge.txt`, `after.txt`.

![Demo 2 — MERGE and audit](docs/images/demos/demo2_merge_audit.en.png)

**Demo 3 — GDPR erasure** (`demo3_erasure`)

- *Question*: can a person really be erased from a format that keeps history?
- *What the script does*: it erases one reviewer from bronze (4 rows) and silver (1 row), in four
  steps:
  1. `DELETE`: the row leaves the current version;
  2. the old version still shows it, so erasure is not finished;
  3. `VACUUM`: the old files are removed;
  4. the old version can no longer be read.
- *Result*: the person no longer exists in any layer. Gold holds no individual reviews. The
  register keeps a single entry, as a hash and never a name, and re-ingesting the person is
  blocked.
- *Evidence*: 7 files, from `before.txt` to `register.txt`.

![Demo 3 — GDPR erasure](docs/images/demos/demo3_erasure.en.png)

**Demo 4 — Constraints and atomicity** (`demo4_constraint_atomicity`)

- *Question*: can an invalid write leave the table half-modified?
- *What the script does*: it adds the constraint `price_eur >= 0`, then tries to write a price of
  −5.
- *Result*: the write is rejected. The table stays at the same version and row count: nothing
  was written.
- *Evidence*: `before.txt`, `error.txt` (the exact error), `after.txt`.

![Demo 4 — Constraints and atomicity](docs/images/demos/demo4_constraint_atomicity.en.png)

**Demo 5 — Transaction history** (`demo5_transaction_history`)

- *Question*: can we tell what was written, and when?
- *What the script does*: it reads the Delta log of bronze.
- *Result*: one version per batch, each with its timestamp, operation and metrics. The log is
  the lineage.
- *Evidence*: `history.txt`.

![Demo 5 — Transaction history](docs/images/demos/demo5_transaction_history.en.png)

**Demo 6 — OPTIMIZE and Z-order** (`demo6_optimize_zorder`)

- *Question*: how do you keep reads fast as small files pile up?
- *What the script does*: on a deliberately fragmented copy, it compacts the files, then sorts
  the reviews by listing (Z-order on `listing_id`).
- *Result*: compaction goes from 135 to 4 files (100.4 to 56.6 MB). After Z-order, a filter reads
  1 file of 2 instead of 4 of 4.
- *Evidence*: `baseline.txt`, `compacted.txt`, `zorder.txt`.

![Demo 6 — OPTIMIZE and Z-order](docs/images/demos/demo6_optimize_zorder.en.png)

## 6. The dashboard

**Amsterdam Short-Term Rentals · Market Monitor** is an Apache Superset dashboard on top of
gold. It is defined as code in `dashboards/superset/dashboard.py` (datasets, saved metrics, 23
charts, layout, filters) and loaded each time the container starts: nothing is set up by
clicking, and a restart serves exactly what the file describes.

![Market overview tab](docs/images/dashboard/market_overview.png)

| Tab | What it answers |
|---|---|
| **Market overview** | Six headline indicators with their trend and the change since the previous snapshot; supply, market-structure ratios, asking price and availability over time |
| **Neighbourhoods** | Median price per neighbourhood, a scorecard (price quartiles, priced share, licence coverage), price by neighbourhood and snapshot, price against availability |
| **Supply & demand** | Inactive stock per neighbourhood, where the listings are, room-type mix and review-based demand |
| **Data quality & lineage** | Rule violations per snapshot, the Delta version behind every chart, every commit with the version it read |

Three filters (snapshot, neighbourhood, room type) act only on the charts they make sense for.
The snapshot defaults to the latest batch; trend charts always show every snapshot.

- **One semantic layer.** Four virtual datasets join the gold tables and carry certified saved
  metrics. Ratios are computed from summed counts (`SUM(priced) / SUM(listings)`), so they stay
  correct at any aggregation; prices are formatted in EUR, and a missing price stays a gap.
- **Read-only.** Superset reads `serving/lake.duckdb` through `duckdb-engine`, from a folder
  mounted read-only. The Delta tables stay the source of truth.
- **Tested.** `tests/test_dashboard.py` checks the layout and the filter scopes and runs every
  chart's query on the exported file. `dashboards/superset/capture.py` opens each tab in a
  headless browser, fails on any chart error and produces the pictures on this page.

<details>
<summary>The other three tabs</summary>

![Neighbourhoods tab](docs/images/dashboard/neighbourhoods.png)

![Supply and demand tab](docs/images/dashboard/supply_demand.png)

![Data quality and lineage tab](docs/images/dashboard/data_quality_lineage.png)

</details>

## 7. Project layout

```
Airbnb-lakehouse/
├── README.md, README.en.md    this document (French, English)
├── docker-compose.yml         SeaweedFS (local S3) and Superset
├── pyproject.toml, uv.lock    pinned Python dependencies
├── .env.example               configuration template (copy to .env)
├── data/manifest.csv          URL, size and sha256 of every source file
├── scripts/
│   ├── download_sources.py    downloads the data and checks its sha256
│   └── check_environment.py   checks the stack works before building
├── ingest/                    bronze layer, .env loading, GDPR erasure
├── transform/                 silver and gold layers, validity rules
├── analysis/
│   ├── scenarios.py           the 8 analyses
│   ├── export_duckdb.py       serving/lake.duckdb copy for Superset
│   └── out/                   results: q1 … q8 (.sql, .csv, .md)
├── dashboards/superset/       the dashboard as code, its image and provisioning
├── demos/                     the 6 demos
├── assets/                    demo evidence, one folder per demo
├── governance/                quality, lineage, catalog; generated documents in out/
├── tests/                     36 unit and integration tests
└── docs/                      presentation, installation guide, diagrams, demo and dashboard pictures
```

## 8. Installation guide

This guide is also available as a PDF, in French: [guide_installation.pdf](docs/guide_installation.pdf).

Tested on Ubuntu 26.04.1 LTS; Windows 10/11 goes through WSL 2. Minimum: 4 cores, 8 GB of RAM, 3 GB of free disk, Internet access.

| Software | Version |
|---|---|
| Docker / Docker Compose | 29.10.1 / v5.8.0 |
| uv | 0.12.17 |
| Python (installed by uv) | 3.13.15 |
| `deltalake` / `duckdb` / `pyarrow` | 1.6.6 / 2.0.0 / 26.0.1 (pinned in `uv.lock`) |
| SeaweedFS (Docker image) | 4.48 |

**Step 1: install the tools**

On Linux (Ubuntu):

```bash
sudo apt-get update && sudo apt-get install -y git curl openssl
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER" && newgrp docker
curl -LsSf https://astral.sh/uv/0.12.17/install.sh | sh
source "$HOME/.local/bin/env"
```

On Windows 10 or 11, the project runs in Ubuntu under WSL 2 (a variant not tested on the
reference machine):

1. in PowerShell as administrator, `wsl --install -d Ubuntu`, then restart;
2. install Docker Desktop and enable *Resources → WSL integration → Ubuntu*;
3. in the Ubuntu terminal:

```bash
sudo apt-get update && sudo apt-get install -y git curl openssl
curl -LsSf https://astral.sh/uv/0.12.17/install.sh | sh
source "$HOME/.local/bin/env"
```

Every later step runs in that Ubuntu terminal, with the repository cloned in the Linux home
folder (`~`), not in `/mnt/c`.

**Step 2: get the code**

```bash
git clone https://github.com/chameauu/Airbnb-lakehouse.git
cd Airbnb-lakehouse
```

**Step 3: create the configuration.** Every module reads the keys and the GDPR salt from `.env`,
which is never committed. The second command generates a random salt.

```bash
cp .env.example .env
sed -i "s/^LAKEHOUSE_PII_SALT=.*/LAKEHOUSE_PII_SALT=$(openssl rand -hex 32)/" .env
```

**Step 4: start the storage and create the bucket**

```bash
docker compose up -d seaweedfs
sleep 10
curl -X PUT http://127.0.0.1:8333/lakehouse
```

**Step 5: create the Python environment and check the stack**

```bash
uv sync --frozen
uv run python -m scripts.check_environment     # expected: 4/4 passed
```

**Step 6: download the data** (8 files, 275 MB, sha256 verified)

```bash
uv run python -m scripts.download_sources
```

**Step 7: build the layers, in this order**

```bash
uv run python -m ingest.bronze             # 38,319 listings in bronze
uv run python -m ingest.bronze_reviews     # 2,078,940 reviews in bronze
uv run python -m transform.silver          # 38,043 valid rows, 276 quarantined
uv run python -m transform.reviews         # 604,786 distinct reviews
uv run python -m transform.gold            # 5 gold tables
```

**Step 8: analyses, governance and demos**

```bash
uv run python -m analysis.scenarios
uv run python -m governance.report
for d in demo1_schema_evolution demo2_merge_audit demo3_erasure \
         demo4_constraint_atomicity demo5_transaction_history demo6_optimize_zorder; do
  uv run python -m demos.$d
done
```

Demo 4 prints a `DeltaError` on purpose: the rejected write is what it demonstrates.

**Step 9: verify**

```bash
uv run python -m pytest -q                 # expected: 36 passed
```

**Step 10 (optional): the Superset dashboard**

Add a secret key and an admin password to `.env`, each generated with
`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`:

```
SUPERSET_SECRET_KEY=<generated>
SUPERSET_ADMIN_PASSWORD=<generated>
```

```bash
uv run python -m analysis.export_duckdb    # writes serving/lake.duckdb
docker compose up -d --build superset      # first build takes a few minutes
```

Open <http://localhost:8088>, sign in as `admin`, then open **Dashboards → Amsterdam
Short-Term Rentals · Market Monitor**. After a gold refresh, rerun the export, then
`docker compose restart superset`.

To regenerate the dashboard pictures (Superset running, Chromium installed once with
`uv run --no-project --with playwright playwright install chromium`):

```bash
set -a; . ./.env; set +a
uv run --no-project --with playwright python dashboards/superset/capture.py
```

**Troubleshooting**

| Symptom | Fix |
|---|---|
| `missing configuration: ...` | `.env` is missing: redo step 3 |
| `NoSuchBucket` | the bucket does not exist: `curl -X PUT http://127.0.0.1:8333/lakehouse` |
| `Connection refused` on port 8333 | the container is stopped: `docker compose up -d seaweedfs` |
| `permission denied` with Docker | log out and back in (the `docker` group) |
| `ModuleNotFoundError` | run `uv run python -m ...` from the repository root |
| Superset exits with `missing /data/lake.duckdb` | run the export first: `uv run python -m analysis.export_duckdb` |

**Start over**: `docker compose --profile dashboards down -v && rm -rf data/frozen serving`, then resume at step 4.

## 9. Project limits

**The data**
- **Four snapshots, one city.** One year of observation is not enough to speak of a long-term
  trend, or to generalise beyond Amsterdam.
- **The March 2026 batch is incomplete.** It holds 6,498 listings against about 10,400 in the
  others: a collection gap, not a market drop. Changes around March must be read with care.
- **Prices are partial.** December 2025 has no prices, and the later batches price only 86%,
  61% then 56% of listings. A median price describes priced listings, not the whole stock. It is
  also an asking price, not a price paid.

**The analyses**
- **Professionalisation is probably underestimated.** A host is a pseudonymous account id: a
  company running several accounts shows up as several small hosts.
- **Availability is not occupancy.** The calendar says when a listing is open for booking, not
  whether it was booked. The detailed calendar file was not used.
- **A listing that disappears** may have been withdrawn, let long-term, or simply not
  collected: the data cannot tell these apart.

**The technical choices**
- **The quality rules are barely tested.** Only one of the six rules rejected rows (276); the
  other five were never triggered by the real data.
- **Erasure and history conflict.** The VACUUM that makes an erasure final also destroys old
  versions, so the erasure demo works on a copy to keep time travel working for the other demos.
- **The source data is frozen.** Inside Airbnb keeps only twelve months of archives; the project
  relies on a downloaded copy verified by sha256.
- **The dashboard is local and single-user.** Superset keeps its settings in SQLite, listens
  on localhost only, and shows the last export: it is as fresh as `serving/lake.duckdb`.

## Licence

Data from [Inside Airbnb](https://insideairbnb.com/get-the-data/), licence **CC BY 4.0**. No
person-level row and no person's name is published.
