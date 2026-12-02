# Inside Airbnb Lakehouse

A local, three-layer Delta Lake warehouse over short-term-rental data. Every component runs on
one machine: no Spark, no Java, no cloud account.

The point of the project is not the data — it is the transactional behaviour around it. The
pipeline exists to demonstrate, on real quarterly snapshots, that an open table format gives you
schema evolution, upserts with an audit trail, real deletion, constraint enforcement, full history
and physical optimisation, all without a distributed engine.

## Stack

| Component | Version | Role |
|---|---|---|
| `deltalake` (delta-rs) | 1.6.6 | ACID commits, versions, MERGE, constraints, VACUUM, OPTIMIZE |
| `duckdb` | 2.0.0 | SQL for transformation and analysis |
| `pyarrow` | 26.0.1 | Arrow bridge between Delta and DuckDB |
| SeaweedFS | 4.48 | S3-compatible object storage, in Docker |
| Python | 3.11 – 3.13 | orchestration |
| `uv` | any recent | dependency and environment management |

Writes, merges, vacuums and optimisations go through `deltalake`. DuckDB reads and analyses; it
does not mutate the tables.

## Architecture

```
data/frozen/<snapshot>/   raw .csv.gz, downloaded once, sha256-recorded
        │
        ▼
   bronze/listings        every column VARCHAR, partitioned by _batch_id
   bronze/reviews         one partition per snapshot; the schema difference between
        │                 snapshots stays visible
        ▼
   silver/listings        typed, deduplicated, quarantined
   silver/listing_prices  the subset a price analysis may legitimately use
        │
        ▼
   gold/*                 aggregates, one per business question
```

Bronze is deliberately untransformed. Casting happens once, in silver, so the raw evidence of a
schema change is never destroyed.

Silver processes **incrementally by default**: it reads which `_batch_id` values it already holds,
processes only the bronze batches missing from that set, and appends them. `--full` reprocesses
everything and replaces the tables. The reported totals are read back from the tables, not summed
from the current run, because quoting one batch's rejection rate as the project's would be wrong.

## Installation

The full procedure — requirements, numbered steps for Linux/macOS and Windows, a verification
checklist and troubleshooting — is in **[docs/installation.md](docs/installation.md)**. The
quickstart below is the short version for someone who already has Docker and `uv`.

## Requirements

- Docker (for SeaweedFS)
- Python 3.11, 3.12 or 3.13
- [`uv`](https://docs.astral.sh/uv/)
- ~2 GB of free disk for the environment, plus ~274 MB for the raw snapshots

## Quickstart

```bash
# 1. object storage
docker compose up -d seaweedfs
curl -X PUT http://127.0.0.1:8333/lakehouse     # the bucket must exist before first write

# 2. environment (exact pins, from pyproject.toml + uv.lock)
uv sync --frozen

# 3. verify the stack behaves as assumed
uv run python scripts/spike_capabilities.py     # exits non-zero on failure

# 4. download and hash the source snapshots
uv run python scripts/freeze_source.py          # writes data/manifest.csv

# 5. build the layers, in order
uv run python -m ingest.bronze
uv run python -m ingest.bronze_reviews
uv run python -m transform.silver
uv run python -m transform.gold

# 6. run the analyses and the demonstrations
uv run python -m analysis.scenarios
uv run python -m demos.demo1_schema_evolution
```

## Data

Inside Airbnb publishes quarterly snapshots of the Airbnb listing population per city. This
repository is configured for **Amsterdam**, four snapshots, `listings.csv.gz` and
`reviews.csv.gz`:

| Snapshot | `listings.csv.gz` columns | Listings rows | Reviews rows |
|---|---|---|---|
| 2025-12-12 | 85 | 10,835 | 518,585 |
| 2026-03-19 | 90 | 6,503 | 443,266 |
| 2026-06-15 | 90 | 10,369 | 545,162 |
| 2026-09-16 | 90 | 10,612 | 571,927 |

The 2026-03 release added five columns —
`price_quote_checkin_date`, `price_quote_checkout_date`, `price_quote_total_price`,
`price_quote_price_per_night`, `price_quote_raw`.

Three different column counts appear in this project and all three are correct, which is worth
stating once rather than re-deriving in a question:

| Figure | What it counts |
|---|---|
| **85 → 90** | source columns in `listings.csv.gz`, as published by Inside Airbnb |
| **89 → 94** | columns of `bronze/listings`: the source columns plus `_source_file`, `_source_sha256`, `_ingested_at`, `_batch_id` |
| **27** | columns of `silver/listings`, which projects the subset the analyses use |

The schema change is the 85 → 90 jump; the 89 → 94 figure is the same event measured on the table
after four technical columns are added.

Snapshot dates are **not** month boundaries and differ per city, so `_batch_id` is the full
snapshot date. Inside Airbnb keeps a rolling twelve-month window; older snapshots are evicted and
must be obtained by request. `data/manifest.csv` records the URL, retrieval time, byte count and
sha256 of every file, so a frozen set can be proven identical later.

### What the data actually contains

Two properties of this source shape every analysis, and both are worth knowing before querying:

- **Price coverage moves, and once it is absent entirely.** The 2025-12-12 snapshot carries no
  prices at all; later snapshots price 86%, 61% and 56% of listings. A median price is therefore a
  median **of the priced subset**, not of Amsterdam. Every price aggregate here carries `listings`,
  `priced` and `priced_share` columns for exactly that reason.
- **Most listings are never available.** Between 35% and 41% of listings have
  `availability_365 = 0`; the March snapshot is an exception at 7.5%, which is a collection
  artefact rather than a market event.

## Layers

| Table | Rows | What it is |
|---|---|---|
| `bronze/listings` | 38,319 | every source column as text, plus `_source_file`, `_source_sha256`, `_ingested_at`, `_batch_id` |
| `bronze/reviews` | 2,078,940 | review rows as published. The dumps are cumulative, so this is **604,786 distinct reviews** repeated across four snapshots (70.9% duplication) |
| `silver/reviews` | 604,786 | one row per distinct review id, with `first_seen_batch`, `last_seen_batch` and `occurrences` making the republishing visible |
| `silver/listings` | 38,043 | typed, deduplicated on `(listing_id, _batch_id)`, six validity predicates applied, plus `price_per_person`, `is_professional_host`, `has_license` |
| `silver/dim_neighbourhood` | 22 | the reference dimension: one row per neighbourhood with its district, listing and host counts and centroid |
| `silver/listings_quarantine` | 276 | rejected rows **with the rule they broke** (0.72%) |
| `silver/listing_prices` | 17,736 | valid rows carrying a parseable price |
| `silver/listing_prices_excluded` | 20,307 | valid rows with no price, with `_exclusion_reason` |
| `gold/price_by_neighbourhood` | 88 | median and quartiles per neighbourhood per snapshot |
| `gold/host_concentration` | 4 | listings per host, share held by hosts with ten or more |
| `gold/availability_pressure` | 88 | available days per neighbourhood per snapshot |
| `gold/license_compliance` | 88 | share of listings carrying a municipal registration number |
| `gold/review_velocity` | 16 | reviews per listing and never-reviewed share by room type |

Quarantine means *invalid*. A row that is well formed but carries no price is not an error — it is
a coverage fact, which is why it lives in its own table rather than inflating the rejection rate.

## Analyses

`analysis/scenarios.py` writes, per scenario, four files into `analysis/out/`: the question, the
exact SQL (`.sql`), the result (`.csv`) and a `.md` carrying the question, the query, the result
table and an interpretation that names one limitation. The interpretation is part of the artefact,
not console output — an answer that lives only in a terminal is not an answer anyone can check.

| Scenario | What it answers |
|---|---|
| `q1_professionalisation` | do hosts with ten or more listings control the market? (2.6–3.6% of stock; ~1.15 listings per host) |
| `q2_price_coverage_and_median` | median asking price per neighbourhood, and over what fraction of listings it is computed |
| `q3_supply_pressure` | how much listed inventory is never available, and whether that moves |
| `q4_listing_turnover` | how much of the stock is the same listings; 70.2% appear in all four snapshots, 635 are new and 2,280 gone by the last |
| `q5_price_drift` | asking-price movement for listings priced in two consecutive snapshots: median 0.0% then +1.35%, mean +5.12% |
| `q6_host_portfolios` | whether hosts grow or shrink: 4,875/5,070 flat in March, 8,581/8,683 in September, average 1.13–1.19 listings per host |

## Demonstrations

Each demonstration is a runnable module under `demos/` that writes its evidence to
`assets/<name>/{before,after}.txt`, so a reviewer can inspect the result without running anything.

| Module | What it shows |
|---|---|
| `demos.demo1_schema_evolution` | reads the table's own history: v0 has 89 columns, v3 has 94. Measures the NULL question instead of asserting it — the pre-change batch is 100% NULL and 0% literal zero |
| `demos.demo2_merge_audit` | a six-row correction merged on a stable key: 5 updated and 1 inserted, total asking +565.31 EUR against an independently computed +565.31, and the previous version still returns the pre-correction figure |
| `demos.demo3_erasure` | erases one reviewer from all four snapshots: `DELETE` takes 4 rows, the old version still returns them, `VACUUM` purges the files and the old version then fails, the register records a salted hash, and the ingest guard drops the person when the source re-publishes them |
| `demos.demo4_constraint_atomicity` | adds a CHECK constraint, attempts a write carrying `price_eur = -5`, records the rejection and that version and row count are unchanged |
| `demos.demo5_transaction_history` | renders the transaction log with human timestamps, operation parameters and per-commit metrics |
| `demos.demo6_optimize_zorder` | compaction 132 files → 4 (100.4 MB → 56.6 MB), then Z-order against a compaction-only control at equal file count: files covering the filter 4 of 4 → 1 of 2. The file-coverage effect is the evidence; at this data size the wall-clock difference (18.5 → 14.0 ms, single run) is not separable from timing noise |

## Erasure, and why it lives in the pipeline

Article 17 is not a `DELETE`. A delete hides a row from the current version; the row stays readable
through time travel, and the next quarterly snapshot re-publishes the person. `ingest/erasure.py` is
therefore part of the ingest path, not a demonstration:

- `subject_key()` hashes a platform identifier with a salt read from `LAKEHOUSE_PII_SALT`. The salt
  is not committed; without the variable the module warns and uses a known-bad demo salt.
- `register_erasure()` appends to `governance/erasure_register` — append-only, because the log of
  erasures is itself evidence. It stores the hash, never the identifier.
- `filter_suppressed()` runs inside `ingest/bronze_reviews.py` **before** the write, and the ingest
  log reports how many rows it dropped.

The full sequence, with the old version proving the row was still there, is what `demos.demo3_erasure`
records. The register location is overridable with `LAKEHOUSE_REGISTER_URI`, which is how the tests
avoid writing to the real one.

## Governance

`python -m governance.report` generates four artefacts into `governance/out/` from the lake itself,
not from prose:

| Artefact | What it is |
|---|---|
| `quality_log.md` / `.csv` | every validity rule counted **independently** per batch over bronze, not as a fall-through chain — so a rule that never fires is visible as such instead of hiding behind the one that does |
| `lineage.md` | per table: layer, grain, current version, and the history entries with their operations, parameters and metrics |
| `catalog.md` | table, layer, rows, columns, partition key, version, and the lineage edges between layers |
| `data_dictionary.md` | per table: grain, every column with its type and a note, then the known gaps |

The quality log is the honest version of a claim the README used to make loosely. One rule fires —
`minimum_nights_missing`, 276 rows over four batches — and five fire on nothing. A guard that has
never fired is untested, not validated, and the log says so.

## Commands

| Command | Purpose |
|---|---|
| `docker compose up -d seaweedfs` | Local S3 endpoint on `:8333` |
| `uv sync --frozen` | Rebuild the environment from the lockfile |
| `uv run python scripts/spike_capabilities.py` | Capability check: write/read, constraint rejection, Z-order availability, DuckDB read |
| `uv run python scripts/freeze_source.py` | Download snapshots and update `data/manifest.csv` |
| `uv run python -m ingest.bronze` | Load every frozen listing snapshot not already in bronze |
| `uv run python -m ingest.bronze --batch 2025-12-12` | Load one snapshot |
| `uv run python -m ingest.bronze_reviews` | Load every frozen review snapshot not already in bronze |
| `uv run python -m transform.silver` | Cast, deduplicate and quarantine — only batches silver does not already hold |
| `uv run python -m transform.silver --full` | Rebuild silver from every bronze batch |
| `uv run python -m transform.gold` | Rebuild the aggregates |
| `uv run python -m analysis.scenarios` | Run every analysis and write SQL + CSV + interpretation |
| `uv run python -m governance.report` | Regenerate the quality log, lineage, catalog and data dictionary |
| `uv run python -m demos.demo3_erasure` | Erase one reviewer, purge, register, prove the guard |
| `uv run python -m pytest -q` | Full suite; integration tests need the container running |
| `uv run python -m pytest -m "not integration" -q` | Unit tests only, no Docker required |

## What this guarantees

- **Atomic commits.** A failed write leaves the table at its previous version.
- **Schema evolution on append.** `schema_mode="merge"` adds new columns without rewriting old
  partitions; pre-change rows hold NULL, never a fabricated default.
- **Upserts with an audit trail.** MERGE against a stable key, with before/after values read back
  through time travel.
- **Deletion that is real.** `DELETE` removes a row from the current version; `VACUUM` removes it
  from history as well.
- **Erasure that survives the next batch.** A registered subject key is filtered out during ingest,
  so a later snapshot republishing the person does not restore them.
- **Enforced constraints.** A write violating a table constraint is rejected and the table's
  version does not advance.
- **Reproducibility.** Every snapshot is content-addressed; `uv.lock` pins every dependency.

## Limitations

- **Single writer.** `AWS_S3_ALLOW_UNSAFE_RENAME` is enabled because SeaweedFS does not provide the
  atomic rename Delta assumes. A commit is a copy-then-delete, and concurrent writers can corrupt a
  table. The pipeline assumes one process writes at a time.
- **No authentication.** SeaweedFS runs with a plain-HTTP S3 endpoint and dummy credentials. It is
  for local use and must not be exposed.
- **Eight-gigabyte working set.** `reviews.csv.gz` is large; read it through DuckDB, never pandas.
- **Time travel and deletion are in tension.** The vacuum that makes a deletion permanent also
  destroys the history you may want to query. Choose per table.
- **Price is not uniformly present.** Analyses over price describe the priced subset; the
  `priced_share` column is there to keep that visible.
- **Inside Airbnb is a third-party scrape.** It reflects what the site showed at scrape time, not
  a platform export.

## Data licence and attribution

Listing data is published by [Inside Airbnb](https://insideairbnb.com/get-the-data/) under
**Creative Commons Attribution 4.0 International (CC BY 4.0)**. Attribution is required. The
licence covers the compilation; it does not grant rights over host-written text or photographs.

The snapshots contain personal data — host names, reviewer names and identifiers, and precise
coordinates. Do not publish person-level rows, and do not attempt re-identification.
