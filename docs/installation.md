# Installing and running the lakehouse

A local, three-layer Delta Lake warehouse over Inside Airbnb snapshots. Everything runs on one
machine: no Spark, no Java, no cloud account, no credentials to obtain.

This document is written to be followed by someone who has never seen the project. Every command is
copy-paste ready. Where a step has been executed on Linux and not yet on Windows, it says so.

---

## 1. What you need before starting

| Requirement | Minimum | Why |
|---|---|---|
| Docker | any recent, with the daemon running | SeaweedFS runs as a container |
| Docker Compose | v2 (`docker compose`, not `docker-compose`) | the compose file uses the v2 syntax |
| `uv` | 0.4 or later | installs Python and every dependency from the lockfile |
| Disk | ~2 GB free | ~400 MB environment, ~274 MB snapshots, table copies |
| Memory | 8 GB is enough | `reviews.csv.gz` is read through DuckDB, not pandas |
| Ports | 8333 and 9333 free | S3 endpoint and SeaweedFS master |

Python itself does not need to be installed. `uv` downloads the pinned interpreter (3.13) on first
`uv sync`.

Check what you already have:

```bash
docker --version
docker compose version
uv --version
```

If `uv` is missing:

- **Linux / macOS:** `curl -LsSf https://astral.sh/uv/install.sh | sh`
- **Windows (PowerShell):** `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`

---

## 2. Get the code

```bash
git clone git@github.com:chameauu/Airbnb-lakehouse.git
cd Airbnb-lakehouse
```

No SSH key on this machine? Use HTTPS instead:

```bash
git clone https://github.com/chameauu/Airbnb-lakehouse.git
cd Airbnb-lakehouse
```

---

## 3. Start object storage

```bash
docker compose up -d seaweedfs
```

Wait for the container to be healthy, then **create the bucket**. This step is not optional: Delta
writes fail with `NoSuchBucket` until the bucket exists, and the failure message does not tell you
that is what happened.

```bash
curl -X PUT http://127.0.0.1:8333/lakehouse
```

Windows PowerShell equivalent:

```powershell
Invoke-RestMethod -Method Put -Uri http://127.0.0.1:8333/lakehouse
```

Confirm the endpoint answers:

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8333/
```

Expected: `200`.

---

## 4. Build the environment

```bash
uv sync --frozen
```

`--frozen` installs exactly what `uv.lock` pins and refuses to resolve anything new. It creates
`.venv` in the repository and downloads Python 3.13 if it is not present. Expect roughly 400 MB and
one to three minutes on a domestic connection.

What this installs, and why each is needed:

| Package | Version | Role |
|---|---|---|
| `deltalake` | 1.6.6 | ACID commits, versions, MERGE, constraints, VACUUM, OPTIMIZE |
| `duckdb` | 2.0.0 | SQL for transformation and analysis (read-only over Delta) |
| `pyarrow` | 26.0.1 | the Arrow bridge between Delta and DuckDB |

---

## 5. Verify the stack before running the pipeline

```bash
uv run python scripts/spike_capabilities.py
```

This is a gate, not a demo. It checks four things and exits non-zero if any fails:

1. a Delta table can be written to and read back from SeaweedFS;
2. `alter.add_constraint` actually rejects a violating write (this is the one that can legitimately
   fail on a given version — if it does, the project must say so rather than simulate it);
3. `optimize.z_order` exists and has the expected signature;
4. DuckDB can read a Delta table through Arrow.

Expected final line: `4/4 passed`.

---

## 6. Download and hash the source snapshots

```bash
uv run python scripts/freeze_source.py
```

This downloads eight files (four quarterly snapshots × `listings.csv.gz` and `reviews.csv.gz`) into
`data/frozen/<snapshot>/` and records URL, retrieval time, byte count and sha256 in
`data/manifest.csv`. It skips any file whose hash already matches, so re-running is safe.

Expected: eight lines of `[ok]` and about 274 MB on disk.

The source is a rolling twelve-month archive. Snapshots older than a year disappear from the
publisher, which is why the manifest exists — it proves the frozen set is the set that was measured.

---

## 7. Build the layers

Run these in order. Each is idempotent.

```bash
uv run python -m ingest.bronze            # raw listings, all columns as text
uv run python -m ingest.bronze_reviews    # raw reviews, ~2.08M rows
uv run python -m transform.silver         # typed, deduplicated, quarantined
uv run python -m transform.gold           # five aggregates
```

Expected output:

| Step | Expected result |
|---|---|
| `ingest.bronze` | four batches, 38,319 rows, 94 columns, "table version 7" |
| `ingest.bronze_reviews` | four batches, 2,078,940 rows (604,786 distinct reviews; the dumps are cumulative) |
| `transform.silver` | 38,043 valid, 276 rejected (0.72%), 22-row `dim_neighbourhood` |
| `transform.gold` | five aggregate tables: 88, 4, 88, 88, 16 rows |

`transform.silver` is incremental: it processes only batches it does not already hold, or batches
whose source hash has changed. `--full` reprocesses everything.

---

## 8. Generate governance artefacts

```bash
uv run python -m governance.report
```

Writes four documents into `governance/out/`: a per-rule quality log (with the counts for rules that
fire on nothing), a lineage log read from each table's Delta history, a catalog, and a data
dictionary.

Expected: `quality_log 4 batches x 6 rules`, then `lineage`, `catalog`, `data_dictionary`, each over
12 tables.

---

## 9. Run the analyses

```bash
uv run python -m analysis.scenarios
```

Writes, per scenario, four files into `analysis/out/`: `<name>.sql`, `<name>.csv`, `<name>.md` (the
question, the query, the result table and the interpretation) and nothing else. Six scenarios are
expected.

---

## 10. Run the demonstrations

Each is a separate module and each writes its evidence to `assets/<demo>/`. Run them one at a time.

```bash
uv run python -m demos.demo1_schema_evolution
uv run python -m demos.demo2_merge_audit
uv run python -m demos.demo3_erasure
uv run python -m demos.demo4_constraint_atomicity
uv run python -m demos.demo5_transaction_history
uv run python -m demos.demo6_optimize_zorder
```

Demo 3 is the only one that writes to the erasure register. Set the salt first if you want
reproducible hashes across machines:

```bash
export LAKEHOUSE_PII_SALT="choose-a-local-value"        # Linux / macOS
$env:LAKEHOUSE_PII_SALT = "choose-a-local-value"        # Windows PowerShell
```

Without it the module prints a warning and uses a known demo salt, which means anyone with the
repository can recompute the hashes. That is acceptable for a demo and unacceptable for real data.

---

## 11. Check that it worked

```bash
uv run python -m pytest -q
```

Expected: 13 tests, all passing (5 unit, 8 integration; the integration tests need the container
running from step 3).

Then confirm a table is readable outside the pipeline:

```bash
uv run python -c "
from deltalake import DeltaTable
print(DeltaTable('s3://lakehouse/gold/host_concentration',
                 storage_options={'AWS_ENDPOINT_URL':'http://127.0.0.1:8333',
                                  'AWS_ACCESS_KEY_ID':'any','AWS_SECRET_ACCESS_KEY':'any',
                                  'AWS_REGION':'us-east-1','AWS_ALLOW_HTTP':'true',
                                  'AWS_S3_ADDRESSING_STYLE':'path'}).to_pyarrow_table().num_rows)"
```

Expected: `4`.

There is no `duckdb` command-line client in this environment — the `duckdb` package is a Python
module, and `python -m duckdb` is not executable. Read tables through Python (as above, or with
`ingest.storage.STORAGE` imported), and run SQL with `duckdb.sql(...)` after registering the Arrow
table.

---

## 12. Windows notes

The commands above are the same on Windows, with these differences, and one honest caveat.

**What differs**

| Step | Linux / macOS | Windows PowerShell |
|---|---|---|
| Install uv | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 \| iex"` |
| Create bucket | `curl -X PUT http://127.0.0.1:8333/lakehouse` | `Invoke-RestMethod -Method Put -Uri http://127.0.0.1:8333/lakehouse` |
| Environment variable | `export LAKEHOUSE_PII_SALT=...` | `$env:LAKEHOUSE_PII_SALT = "..."` |
| Docker | Docker Engine + compose plugin | Docker Desktop with WSL 2 backend |
| Paths | `data/frozen/...` | same, relative to the repository |

**Caveat, stated plainly:** the full sequence in this document has been executed end to end on
Linux. The Windows column lists the equivalent commands, but it has not been run on a Windows
machine by the authors. If Docker Desktop allocates less than 2 GB to its VM, `ingest.bronze_reviews`
can be killed mid-write; raise the limit in Docker Desktop → Settings → Resources.

---

## 13. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `NoSuchBucket` on the first write | the bucket was never created | `curl -X PUT http://127.0.0.1:8333/lakehouse` |
| `Connection refused` on `:8333` | the container is not running | `docker compose up -d seaweedfs`, then `docker compose logs seaweedfs` |
| `port is already allocated` | something else holds 8333 | `docker compose down`, free the port, retry |
| `uv sync` fails on `requires-python` | `uv` resolved 3.14 | pin the interpreter: `uv python pin 3.13` |
| `ModuleNotFoundError: ingest` under pytest | `pytest` was run as a console script from a directory without the repo root on `sys.path` | use `uv run python -m pytest`, or rely on the configured `pythonpath` |
| Demo 3 exits 0 but the register is empty | the salt changed between runs, so the hash does not match | export a fixed `LAKEHOUSE_PII_SALT` |
| `terminate called without an active exception` | delta-rs aborting during interpreter teardown *after* completing | the entry points call `os._exit` to avoid it; if you see it in your own script, the work is already done |

---

## 14. Starting over

```bash
docker compose down -v          # stop SeaweedFS and delete its volume: every table is gone
rm -rf data/frozen governance/out assets
uv run python scripts/freeze_source.py
```

`docker compose down -v` is the only command that removes the tables. Deleting `data/frozen` alone
removes the source, not the lake.

---

## 15. What this installation does not give you

- **No authentication.** SeaweedFS runs with dummy credentials over plain HTTP on localhost.
- **One writer at a time.** Delta assumes an atomic rename that SeaweedFS does not provide, so
  `AWS_S3_ALLOW_UNSAFE_RENAME` is enabled: a commit is a copy followed by a delete. Concurrent
  writers can corrupt a table.
- **No high availability.** One container, one volume, one machine.
- **Eight gigabytes is the working ceiling.** The review table is read through DuckDB precisely
  because a DataFrame would not fit.
