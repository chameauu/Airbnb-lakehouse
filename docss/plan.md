# Project plan — Inside Airbnb data lakehouse

**Module:** I3 Data Engineering — graded data-lakehouse project, due 15/12/2026.
**Team:** 2 people.
**Status:** dataset chosen (Inside Airbnb), provenance gate run, plan revised after three
LLM Council rounds (dataset choice, execution plan, plan review).

---

## 1. What we are building

A three-layer lakehouse on **Inside Airbnb** data, with **six mandatory Delta Lake demos** and
**6–8 SQL analysis scenarios**, delivered as an install document, a slide deck with live queries,
and a five-minute video.

**Fixed stack (imposed by the assignment — do not substitute):**

| Component | Pin |
|---|---|
| Object storage | SeaweedFS 4.48 in Docker (`chrislusf/seaweedfs:4.48`, already pulled and smoke-tested) |
| Table format | `deltalake` 1.6.6 (delta-rs) |
| SQL engine | `duckdb` 2.0.0 |
| Columnar exchange | `pyarrow` 26.0.1 |
| Language | Python 3.11–3.13 |

No Java, no Spark, no cloud account, 8 GB laptop.

---

## 2. Verified facts (measured, not assumed)

The provenance gate was run against the live site. **Amsterdam**, `listings.csv.gz`:

| Snapshot | Columns | Compressed bytes |
|---|---|---|
| **2025-12-12** | **85** | 5,423,555 |
| 2026-03-19 | **90** | 3,733,403 |
| 2026-06-15 | 90 | 5,759,896 |
| 2026-09-16 | 90 | 5,865,252 |

Base URL: `https://data.insideairbnb.com/the-netherlands/north-holland/amsterdam/{date}/data/`

The five columns added in 2026-03 — confirmed by name, not inferred:
`price_quote_checkin_date`, `price_quote_checkout_date`, `price_quote_total_price`,
`price_quote_price_per_night`, `price_quote_raw`.

**Two assumptions that died here:**

1. The listings file is **4–6 MB compressed, not ~40 MB** (that was Paris). Volume must come from
   `reviews.csv.gz`, which is also where the data subject lives.
2. Amsterdam's snapshot dates are the 12th/19th/15th/16th of the month, **not** Paris's. Never
   derive a partition key from "2026-09".

**Consequence:** demo 1 (schema evolution) is real and downloadable today. No archive.org
reconstruction, no synthetic batch.

---

## 3. Three decisions that shape everything

**D1 — The data subject is the reviewer, not the host.**
`reviews.csv.gz` carries `reviewer_id`, `reviewer_name`, `comments`. `host_id` is a pseudonymous
platform identifier and is a weaker personal-data claim. Erasing a reviewer is a real deletion of
a named individual plus their free text.

**D2 — PII is tokenised at bronze ingest, not shredded.**
Keep an external mapping table `token → real value`. Erasure becomes deleting one mapping row,
which:
- makes the deletion real and provable across every layer,
- avoids a per-subject key-management subsystem,
- and removes the VACUUM-versus-time-travel collision from the critical path.

**D3 — One city, two snapshots.**
Amsterdam 2025-12-12 (85 columns) and 2026-03-19 (90 columns). Demo 1 needs two schemas; demo 2
needs an n/n+1 pair; nothing needs twelve batches. A second city is added only if it is free.

---

## 4. Gate 0 — verify before building (do this first)

Nothing below is worth starting until these pass. If a gate fails, the plan changes, not the gate.

- [ ] **Read the grading rubric** and write one acceptance test per demo (see §6). If no rubric
      exists, write our own and treat it as the contract.
- [ ] **Install the exact pins in a clean venv**: `deltalake==1.6.6`, `duckdb==2.0.0`,
      `pyarrow==26.0.1`. If they do not co-exist, re-pin a working set and record why.
- [ ] **SeaweedFS round-trip**: start the container, write one Delta table, read it back,
      confirm the `_delta_log` is on the S3 endpoint (path-style, `AWS_ENDPOINT_URL`,
      `AWS_ALLOW_HTTP`, `AWS_S3_ALLOW_UNSAFE_RENAME`).
- [ ] **DuckDB reads Delta**: `INSTALL delta; LOAD delta;` then `delta_scan()` on that table.
      Note: DuckDB's delta extension is effectively **read-only** — every mutation goes through
      delta-rs.
- [ ] **Demo 4 gate**: `dt.alter.add_constraint({"price_non_negative": "price >= 0"})`, then
      attempt a violating write. Does it raise, and is the table unchanged? **If not, demo 4 has
      no fallback and the demo set must be renegotiated with the tutor.**
- [ ] **Demo 6 gate**: confirm `dt.optimize.z_order([...])` exists and its signature. Z-order is
      *not* proven here — it needs data. Only the API is verified.
- [ ] **Provenance record**: for each downloaded file, log URL, retrieval date, bytes, sha256,
      licence (CC BY 4.0). Copy the frozen set **off the laptop**.

---

## 5. Stage plan (dependency order, not calendar)

### Stage 0 — Freeze a content-addressed source set
Amsterdam, all four snapshots, `listings.csv.gz` + `reviews.csv.gz` + `calendar.csv.gz`.
`manifest.csv` with URL, date, bytes, sha256. Second copy elsewhere.
**Exit:** files on disk, hashes recorded, one 85-column and one 90-column listings file confirmed.

### Stage 1 — One vertical slice, cloned per demo state
The demos need **mutually exclusive physical states**, so build them as separate clones now, not
at the end:

| Clone | Purpose |
|---|---|
| `listings_v1` (2025-12) | 85 columns — the "before" of demo 1 |
| `listings_v2` (2026-03) | 90 columns — the "after" of demo 1 |
| `pair` (n / n+1) | demo 2: MERGE target and source |
| `history_never_vacuumed` | demo 5: transaction log must survive |
| `erasure_clone` | demo 3: delete, prove readable in old versions, then VACUUM |
| `misclustered` | demo 6: Z-order must show a measurable effect |
| `constraint_target` | demo 4: violating write must be refused |

**Exit:** each clone exists, is addressable, and its state is reproducible from a script.

### Stage 2 — Bronze
Raw ingest, **all columns as strings**, `_source_file`, `_ingested_at`, `_batch_id`,
partitioned by `_batch_id`. Casting in bronze destroys the schema-evolution evidence.
**Exit:** `DESCRIBE` shows 85 columns for batch 1 and 90 for batch 2.

### Stage 3 — Silver
- Cast `price` from `"$184.00"` (strip `$` and thousands commas) to decimal.
- Union the 85- and 90-column schemas; **`price_quote_*` is NULL for the 2025-12 batch, never 0**
  — "the data did not exist" ≠ "the value was zero". This is a graded decision, argue it.
- Deduplicate on `(id, snapshot_date)`.
- Tokenise `reviewer_name` / `comments` via the mapping table (D2).
- Quarantine table carrying the **row and the violated rule**, so the rejection rate is
  computable and explainable.
**Exit:** five documented quality rules, a defensible rejection rate, `dim_host` stable across
batches.

### Stage 4 — Gold and analysis
Aggregate tables: `median_price_by_neighbourhood_quarter`, `host_concentration`,
`availability_pressure`, `review_velocity`, `license_compliance_rate`.
Then **6–8 scenarios**, each with: the question, the SQL, the result artefact, and a 3–5 sentence
interpretation that names one limitation.

### Stage 5 — Governance
Table catalog generated from Delta metadata, quality log (rule, rows tested, rows rejected,
timestamp), lineage log (which version of which table produced which).

### Stage 6 — Deliverables
- **D1** install document, written *from* the clean-venv log while installing — Windows and
  Linux/macOS commands, exact versions. Test: another pair reproduces it without asking us
  anything.
- **D2** 15–20 slides, every figure a screenshot of an executed cell.
- **D3** 5-minute video, 7 timed shots, at **50 seconds per demo**.

---

## 6. The six demos and their acceptance tests

| # | Demo | Acceptance test |
|---|---|---|
| 1 | **Schema evolution** | Show 85 columns before / 90 after, name the five new ones, and justify NULL-not-0 for the earlier batch. |
| 2 | **MERGE + audit** | Batch n as target, n+1 as source on `id`; report inserted/updated/copied counts; show one indicator before and after via `VERSION AS OF`. |
| 3 | **GDPR erasure** | Delete one reviewer across bronze/silver/gold; show the record still readable in an old version; then VACUUM; show the old version now fails; register the erasure (token, timestamp, tables, rows). |
| 4 | **CHECK + atomicity** | Add a constraint, attempt a violating write, show the error and that the table is unchanged at the same version number. |
| 5 | **Transaction log** | `history()` showing versions, operations, metrics — explained line by line on a never-vacuumed clone. |
| 6 | **OPTIMIZE + Z-order** | On the deliberately mis-clustered clone: file count and bytes-scan before/after. If the effect is noise, say so and show the measurement. |

---

## 7. What we are deliberately not doing

Three cities, twelve batches, the `calendar.csv.gz` pipeline, Change Data Feed, the displacement
counterfactual, a "supply-pressure league table", SCD2 beyond one column, a gold star schema
wider than the demos need, and slide styling before results exist.

Rationale: the grade is six demos and 6–8 scenarios. Everything else is decoration that competes
for the same eight gigabytes.

---

## 8. Risks, ranked

1. **Demo 4 may be unenforceable** (delta-rs constraints are metadata-level; DuckDB cannot write
   through the extension). Gate it first. This is the only demo with no fallback.
2. **The 12-month window evicts 2025-12.** It is the only real clock in the project. Freeze today.
3. **8 GB is tight** with Docker + SeaweedFS + DuckDB + concurrent VACUUM/OPTIMIZE. Budget memory
   explicitly; never load `reviews.csv.gz` through pandas — read `.gz` through DuckDB.
4. **Video arithmetic**: six demos in ~300 seconds is 50 seconds each. Rehearse before recording,
   and never display a real reviewer name while erasing a person.
5. **Redistribution and re-identification**: CC BY 4.0 covers the compilation; host text and
   photographs are not ours. Do not publish person-level rows.

---

## 9. Working agreement between the two of us

- One owns **storage + the six demos + documentation**; the other owns **ingest + silver/gold**.
- Neither edits the other's files on the critical path; SQL is owned by one person at a time.
- Every demo is a script plus a saved before/after artefact in `assets/`. If it is not executed,
  it does not exist.
