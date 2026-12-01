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
   bronze/                every column VARCHAR, partitioned by _batch_id
        │                 one partition per snapshot; the schema difference between
        │                 snapshots stays visible
        ▼
   silver/                typed, deduplicated, quarantined
        │
        ▼
   gold/                  aggregates, one per business question
```

Bronze is deliberately untransformed. Casting happens once, in silver, so the raw evidence of a
schema change is never destroyed.

## Requirements

- Docker (for SeaweedFS)
- Python 3.11, 3.12 or 3.13
- [`uv`](https://docs.astral.sh/uv/)
- ~2 GB of free disk for the environment, plus ~300 MB for the raw snapshots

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

# 5. load bronze, one partition per snapshot
uv run python -m ingest.bronze
```

## Data

Inside Airbnb publishes quarterly snapshots of the Airbnb listing population per city. This
repository is configured for **Amsterdam**, four snapshots, `listings.csv.gz` and
`reviews.csv.gz`:

| Snapshot | `listings.csv.gz` columns | Compressed bytes |
|---|---|---|
| 2025-12-12 | 85 | 5,423,555 |
| 2026-03-19 | 90 | 3,733,403 |
| 2026-06-15 | 90 | 5,759,896 |
| 2026-09-16 | 90 | 5,865,252 |

The 2026-03 release added five columns —
`price_quote_checkin_date`, `price_quote_checkout_date`, `price_quote_total_price`,
`price_quote_price_per_night`, `price_quote_raw`.

Snapshot dates are **not** month boundaries and differ per city, so `_batch_id` is the full
snapshot date. Inside Airbnb keeps a rolling twelve-month window; older snapshots are evicted and
must be obtained by request. `data/manifest.csv` records the URL, retrieval time, byte count and
sha256 of every file, so a frozen set can be proven identical later.

## Commands

| Command | Purpose |
|---|---|
| `docker compose up -d seaweedfs` | Local S3 endpoint on `:8333` |
| `uv sync --frozen` | Rebuild the environment from the lockfile |
| `uv run python scripts/spike_capabilities.py` | Capability check: write/read, constraint rejection, Z-order availability, DuckDB read |
| `uv run python scripts/freeze_source.py` | Download snapshots and update `data/manifest.csv` |
| `uv run python -m ingest.bronze` | Load every frozen snapshot not already in bronze |
| `uv run python -m ingest.bronze --batch 2025-12-12` | Load one snapshot |

## What this guarantees

- **Atomic commits.** A failed write leaves the table at its previous version.
- **Schema evolution on append.** `schema_mode="merge"` adds new columns without rewriting old
  partitions; pre-change rows hold NULL, never a fabricated default.
- **Upserts with an audit trail.** MERGE against a stable key, with before/after values read back
  through time travel.
- **Deletion that is real.** `DELETE` removes a row from the current version; `VACUUM` removes it
  from history as well.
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
- **Inside Airbnb is a third-party scrape.** It reflects what the site showed at scrape time, not
  a platform export.

## Data licence and attribution

Listing data is published by [Inside Airbnb](https://insideairbnb.com/get-the-data/) under
**Creative Commons Attribution 4.0 International (CC BY 4.0)**. Attribution is required. The
licence covers the compilation; it does not grant rights over host-written text or photographs.

The snapshots contain personal data — host names, reviewer names and identifiers, and precise
coordinates. Do not publish person-level rows, and do not attempt re-identification.
