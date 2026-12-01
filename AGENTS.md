# AGENTS.md — Inside Airbnb Lakehouse

> Operating manual for every agent working in this workspace. Read it before changing anything.
>
> `docss/plan.md` freezes the plan. `research/` holds the evidence. `docss/council-*.md` records
> the decisions and why they were taken. This file defines how we work.

**Status:** Gate 0 passed 4/4 — Python 3.13.5 with the three pins installed, SeaweedFS
round-trips through delta-rs, `add_constraint` genuinely rejects a violating write, DuckDB reads
Delta via Arrow. Provenance gate run — all four Amsterdam snapshots live, 85→90 column change
confirmed by name and count. Next: Stage 0 freeze (listings + reviews, sha256 manifest).

---

## 1. Mission

**Inside Airbnb Lakehouse** is a local, three-layer Delta Lake warehouse over short-term-rental
data, built to demonstrate Delta Lake's transactional guarantees end to end — schema evolution,
MERGE with audit, GDPR erasure with a register, constraint atomicity, transaction history, and
OPTIMIZE/Z-order — and to answer 6–8 business questions in SQL.

It exists to deliver:

- **A bronze layer that is raw truth** — every column a string, every batch preserved, the
  schema difference between batches still visible.
- **A silver layer that is defensible** — typed, deduplicated, with five documented quality rules
  and a quarantine table that carries the violated rule, not just the rejected row.
- **A gold layer that answers questions** — five aggregates and 6–8 scenarios, each with a query,
  a result artefact and an interpretation that names one limitation.
- **Six reproducible demos** — each a script with a saved before/after artefact, not a screenshot.
- **Three deliverables** — a reproducible install document, a slide deck of executed cells, and a
  five-minute video.

Success means a clean machine can reproduce the install from the document alone, and every one of
the six demos runs from a script in under a minute.

**Non-goals** (a scope change requires explicit approval):

- No Spark, no Java, no cloud account, no other storage engine. The stack is imposed.
- No second dataset. Inside Airbnb is chosen; re-litigating it is out of scope.
- No three-city × twelve-batch pipeline in the first pass. Depth before breadth.
- No Change Data Feed, no calendar-based displacement counterfactual, no public data product, no
  cross-engine conformance suite. These were considered and deferred to a future-work slide.
- No additional demos beyond the six mandated ones.

---

## 2. Active workspace

| Path | Role | Rule |
|---|---|---|
| `lakehouse/` | Source code and the shipped repository | The only place implementation changes |
| `docss/plan.md` | Stage plan, gates, clone design, acceptance tests, risks | Source of truth for *what* and *in what order* |
| `docss/council-*.md` | Council transcripts and verdicts | Source of truth for *why* a decision was taken |
| `research/` | 21 lane studies — licences, batch availability, measured API behaviour | Evidence. Never shipped |
| `*.pdf` (workspace root) | The assignment brief and the concept deck | Reference only |
| `AGENTS.md` | This file | Keep it true |

`lakehouse/` is the shipped artifact. Everything outside it — the plan, the council records, the
research lanes — is working material. The shipped repo must not mention `docss/`, `research/`,
`council`, or the assignment by name.

---

## 3. Source-of-truth order

1. **`docss/plan.md`** — stages, gates, clones, acceptance tests.
2. **`docss/council-*.md`** — the reasoning behind each decision.
3. **`research/`** — measured facts about the data, its licence and its batches.
4. **This file** — conventions and guardrails.

Rules:

- If code and the plan disagree, stop and amend the plan with a dated entry before continuing.
- If the plan and a council verdict disagree, the newer dated entry wins; record the reversal.
- Measured beats remembered. A number in a document without a command that produced it is a
  rumour.

---

## 4. Repository and release policy

- **Do not commit, tag or push unless the user explicitly asks.**
- Never commit data: the frozen snapshots, `*.csv.gz`, `*.parquet` intermediates, `*.duckdb`,
  Delta tables, `_delta_log/`, or the `lake/` and `raw/` object-storage trees.
- Never commit `.env`, credentials, or the SeaweedFS data volume.
- Commits are atomic: one logical change, message says what changed and why.
- The repo ships exactly what a reader needs: `README.md`, `LICENSE`/attribution note, the
  pipeline package, `docker-compose.yml`, `pyproject.toml` + `uv.lock`, and the demo scripts.

---

## 5. Architecture principles — non-negotiable

```
raw/ (csv.gz)  ──►  bronze/  ──►  silver/  ──►  gold/
   frozen once      all VARCHAR     typed,        aggregates
   sha256'd         per batch       deduped,      per quarter
                    partitioned     quarantined
                    by _batch_id
```

1. **Bronze never lies.** Every column stays a string. No casts, no dedupe, no filtering. The
   85-vs-90 column difference is the evidence for demo 1; casting in bronze destroys it.
2. **Casting happens once, in silver.** `price` arrives as `"$184.00"` — strip the currency symbol
   and thousands separators, then cast. Never cast twice, never in two places.
3. **NULL is not zero.** `price_quote_*` did not exist before 2026-03. In the 2025-12 batch it is
   NULL. Writing 0 would be a lie and would corrupt every average downstream.
4. **Mutation goes through delta-rs.** DuckDB's `delta` extension is effectively read-only. Reads
   and analysis in DuckDB, all writes, merges, vacuums and optimisations through `deltalake`.
5. **Every demo is a script with an artefact.** If the before/after output is not saved to
   `assets/`, the demo does not exist.
6. **Physical states are designed, not improvised.** Demo 3 needs a vacuumed clone, demo 5 needs
   a never-vacuumed clone, demo 6 needs a mis-clustered clone. They are built up front.
7. **Fail closed.** If a constraint cannot be enforced, say so and stop — do not simulate it.

---

## 6. Domain rules

### The data

Amsterdam, `listings.csv.gz`, measured:

| Snapshot | Columns | Compressed bytes |
|---|---|---|
| 2025-12-12 | **85** | 5,423,555 |
| 2026-03-19 | **90** | 3,733,403 |
| 2026-06-15 | 90 | 5,759,896 |
| 2026-09-16 | 90 | 5,865,252 |

Base: `https://data.insideairbnb.com/the-netherlands/north-holland/amsterdam/{date}/data/`

The five columns added in 2026-03: `price_quote_checkin_date`, `price_quote_checkout_date`,
`price_quote_total_price`, `price_quote_price_per_night`, `price_quote_raw`.

- Snapshot dates are **not** the first of the month, and differ per city. Never derive a partition
  key from `"2026-09"`; use the full snapshot date as `_batch_id`.
- The archive is a **rolling twelve-month window**. 2025-12-12 is the oldest and is being evicted.
  Freeze before anything else.
- `calendar.csv.gz` is a **365-day forward grid**. Summing it across snapshots double-counts. It
  is out of scope for the first pass.

### The data subject

The data subject is the **reviewer**, carried in `reviews.csv.gz` as `reviewer_id`,
`reviewer_name` and `comments`. `host_id` is a pseudonymous platform identifier and a weaker
personal-data claim. Erasure demos target a reviewer.

### Erasure and time travel

`DELETE` leaves the row readable in older versions — that is the point of demo 3, shown first.
`VACUUM` makes the deletion real and destroys the history — shown second, on a clone. Demo 5 runs
on a table that is never vacuumed. Never vacuum the table demo 5 depends on.

PII is **tokenised at bronze ingest** against an external mapping table. Erasure is then deleting
one mapping row; it propagates to every layer without a per-subject key subsystem.

### Delta state machine

- `history()` is the audit trail. Version numbers are cited in the deck, never inferred.
- A rejected write must leave the table at the **same version**. If the version increments, the
  constraint did not enforce and demo 4 is not demonstrable.
- `optimize.z_order` needs data and column statistics. Proving the API on an empty table proves
  nothing.

---

## 7. Engineering conventions

### 7.1 Language and tooling

- Python 3.11–3.13. Pinned: `deltalake==1.6.6`, `duckdb==2.0.0`, `pyarrow==26.0.1`,
  `chrislusf/seaweedfs:4.48`.
- **`uv` is the only Python package manager.** `pyproject.toml` declares the dependencies,
  `uv.lock` pins the resolved set, `uv sync --frozen` reproduces the environment. Never
  `pip install`, never `requirements.txt`, never `python -m venv` — a second path to the same
  environment is how reproducibility dies.
- One package, `lakehouse/`, with `ingest/`, `transform/`, `demos/`, `analysis/`, `tests/`.
- Type hints on public functions. Line length 100.
- Adding a dependency requires a stated need and a note that the standard library cannot do it.

### 7.2 Storage options

SeaweedFS needs path-style addressing. The working set is exactly:

```python
STORAGE = {
    "AWS_ACCESS_KEY_ID": ...,
    "AWS_SECRET_ACCESS_KEY": ...,
    "AWS_REGION": "us-east-1",
    "AWS_ENDPOINT_URL": "http://localhost:8333",
    "AWS_ALLOW_HTTP": "true",
    "AWS_S3_ADDRESSING_STYLE": "path",
    "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
}
```

Unsafe rename means the commit is copy-then-delete with no atomic guarantee — acceptable for one
writer, and it must be stated in the README as a limitation.

### 7.3 Delta-rs API — the exact calls

```python
write_deltalake(uri, data, mode="append", schema_mode="merge", partition_by=["_batch_id"], storage_options=STORAGE)
dt.alter.add_constraint({"price_non_negative": "price >= 0"})
dt.vacuum(retention_hours=0, dry_run=False, enforce_retention_duration=False)
dt.optimize.compact(target_size=...)      # bytes, not MB
dt.optimize.z_order(["neighbourhood", "price"])
dt.merge(source, predicate="t.id = s.id", source_alias="s", target_alias="t")
  .when_matched_update_all().when_not_matched_insert_all().execute()
```

`vacuum` defaults to `dry_run=True` and refuses under seven days. Both defaults must be
overridden deliberately, and the call must be visible in the script.

### 7.4 DuckDB

- **Arrow export is `con.sql(query).to_arrow_table()`.** In DuckDB 2.0.0 `con.arrow()` and
  `con.fetch_arrow_table()` do not exist. Use `con.sql(...)`, not `.execute(...)`, or you get a
  UserWarning about an extra full copy of the rows.
- `SET TimeZone = 'UTC'` before exporting Arrow, or timestamps shift.
- Do not push string filters into a pyarrow dataset via DuckDB — `string_view` versus `string`
  comparison fails. Filter after materialising.
- Cast `uint64` columns to signed before writing to Delta; Delta has no unsigned integers and the
  narrowing corrupts values silently.
- Read every `.csv.gz` through DuckDB, never pandas. `reviews.csv.gz` will exhaust memory.

### 7.5 Logging and errors

- Ingest logs one line per file: `batch_id`, `rows`, `columns`, `bytes`, `sha256`, duration.
- Failures quote the upstream error verbatim. Never swallow one into `{}`.

---

## 8. Tests and evidence

Test-driven development is mandatory for the demos.

1. Write the acceptance test first (see the table in `docss/plan.md`).
2. Run it and record the failure.
3. Implement the smallest change that passes.
4. Refactor with the test green.
5. Record the command and its output in `notes/`.

| Layer | Location | Requirement |
|---|---|---|
| Unit | `tests/` | No Docker, no network; deterministic |
| Contract | `tests/` | Asserts the Delta state: version numbers, file counts, constraint rejections |
| Demo | `demos/` | Each demo is a runnable script producing `assets/<demo>/{before,after}.txt` |
| Capability | `tests/test_capabilities.py` | The Gate 0 matrix: pins import, SeaweedFS round-trips, constraint enforced |

Rules:

- No claim of "working" without the command and its output.
- A gate passes from a **clean state**, not a warm shell.
- No skipped tests or weakened assertions to make a build pass.

### 8.1 Council check after every step

Tests prove the code runs; they do not prove we built the right thing. After each completed
step — bronze, silver, gold, each demo, governance, each deliverable — run an LLM Council review
of that step before starting the next one.

The procedure, per step:

1. **Write a status brief** to `/tmp/opencode/council/status.md`: what the assignment requires for
   this step (quoted, not paraphrased), what was actually built, the measured numbers, and what
   does **not** exist yet. Include the command and output that prove each claim. Never describe
   intent as if it were a result.
2. **Convene five advisors** with the fixed lenses — Contrarian (what will fail or is hollow),
   First Principles (are we solving the right problem), Expansionist (what upside is unexploited),
   Outsider (what a stranger cannot understand), Executor (what is the build order). Point each at
   the status file and ask whether the step actually satisfies what it claims.
3. **Peer review** the five, anonymised A–E with a randomised mapping, using the three questions:
   strongest, biggest blind spot, what all five missed.
4. **Chairman synthesis** with exactly: `## Where the Council Agrees`, `## Where the Council
   Clashes`, `## The Recommendation`, `## The One Thing to Do First`. The chairman resolves genuine
   disagreements rather than averaging them.
5. **Act on the verdict in the same session**, then record it: append the outcome to
   `notes/<date>-<step>.md` with the verdict quoted and what changed as a result.

Rules:

- A step is not "done" until the council has reviewed it and its findings are either fixed or
  recorded as accepted with a reason.
- Distrust a review that finds nothing. The previous two rounds each found at least one hollow
  claim — a "complete" layer that was missing 93% of its volume, and an interpretation that
  contradicted its own chart. Expect the same.
- Write the status brief from artefacts, never from memory. If a number is in the brief, a command
  produced it.
- Keep the council prompt in English and the artefacts under `docss/` or `/tmp`; never cite them in
  shipped documentation (§16).

---

## 9. Data and recovery

- Every file in the frozen set has URL, retrieval date, bytes and sha256 in `manifest.csv`.
- The frozen set exists in **two locations**; the laptop is not a backup.
- Replay: re-running ingest for an existing `_batch_id` must produce an identical table, not
  duplicated rows. Prove it once and keep the test.
- Rebuild: the pipeline must reproduce silver and gold from bronze plus the mapping table alone.

---

## 10. Legal and ethical guardrails

- Inside Airbnb data is **CC BY 4.0**: attribution required, and the licence covers the
  compilation — not host-written text or photographs.
- Never publish person-level rows, and never publish a real reviewer name — including in the
  video, including in a slide, including while demonstrating erasure.
- Do not attempt re-identification, and do not join listings to other sources to enrich identity.
- The erasure register itself is personal data. Store a pseudonymised token, not a name.
- State the limits plainly in the deck: single writer, no authentication, local plaintext HTTP,
  an eight-gigabyte ceiling.

---

## 11. Notes and progress protocol

After every meaningful unit of work:

1. Write `notes/YYYY-MM-DD-<topic>.md` with exact commands, exit codes, key output and the files
   changed. Redact secrets.
2. Update `notes/README.md`.
3. Update the status line at the top of this file when a milestone moves.

Debugging gets its own note when a fix takes more than one attempt: symptom, hypotheses, checks,
root cause, fix, regression test, prevention. Keep the failed attempts — they are the evidence.

Never rewrite or delete an old note. Supersede it and link back.

---

## 12. Command contract

These are the supported commands. Keep them working.

| Command | Purpose |
|---|---|
| `uv sync --frozen` | Rebuild the environment from `pyproject.toml` + `uv.lock` |
| `uv add <pkg>==<version>` | Add a dependency and update the lock |
| `uv run python -m pytest -q` | Full test suite, inside the locked environment |
| `uv run python -m pytest tests/test_capabilities.py -q` | The Gate 0 matrix |
| `uv run python -m demos.demo1_schema_evolution` | One demo, producing its artefacts |
| `uv run python -m ingest.run --batch 2025-12-12` | Ingest one frozen snapshot |
| `docker compose up -d seaweedfs` | Local S3 on `:8333` |
| `uv run duckdb -c "LOAD delta; SELECT * FROM delta_scan('lake/gold/…');"` | Read gold from the CLI |

Rules:

- Unit tests run offline beyond the local container.
- Every command that appears in the install document must have been executed, on the OS it claims.

---

## 13. Definition of done

A change is done only when all of these are true:

- [ ] The acceptance test was written first and now passes.
- [ ] `python -m pytest` is green.
- [ ] The Gate 0 matrix is still green.
- [ ] No data file, secret, cache or Delta table is staged.
- [ ] `docss/plan.md` still describes reality.
- [ ] A note records the command and its output.

A demo is done when its script runs from a clean state and leaves `assets/<demo>/` complete.

---

## 14. Decisions and change control

- Every architectural decision gets a dated line in `docss/plan.md` and, if it reverses a council
  verdict, a note saying which and why.
- Adding a second way to store, transform or serve data is a scope change, not a refactor.
- When a fix fails twice, stop and write a debug note before a third attempt.

---

## 15. Agent behaviour

- Read `docss/plan.md` before touching code. If it is missing, stop and ask.
- Inspect the actual data before proposing a transform — read the real header, count the real
  columns, measure the real bytes.
- Make the smallest change that satisfies the current gate. Do not mix cleanup, renames and
  features.
- Do not start implementation because a plan exists. Wait for the go-ahead.
- When blocked, ask one precise question with a recommended default.
- Never fabricate a result, a byte count or a column list. Verify, or mark it unverified.
- Report failures plainly, including what remains broken.

---

## 16. Deliverable documentation

Delivered artefacts must stand on their own. In `README.md`, code comments and commit messages:

- Do not mention stages, gates, councils or "the assignment".
- Do not link to `docss/`, `research/` or any internal record.
- Describe the system as it is: what it does, how to run it, what it guarantees, what it does not.

Those files are working records. Keep them current, but never cite them in what ships.
