# LLM Council D — transcript

**Date:** 2026-12-01
**Question:** How should a two-person student team work on an Inside Airbnb data-lakehouse project, with no fixed deadline?

---

## The framed question

Two students with no fixed deadline are planning a data-lakehouse on Inside Airbnb
(Amsterdam/San Jose/Austin × four quarterly snapshots), stack `deltalake 1.6.6` + `DuckDB 2.0.0` +
`PyArrow 26.0.1` + SeaweedFS 4.48 on an 8 GB laptop, graded on six mandatory Delta demos
(schema evolution; MERGE + audit with time travel; GDPR erasure + VACUUM + register; CHECK
constraint atomicity; transaction log; OPTIMIZE + Z-order) plus three deliverables (install doc,
15–20 slides with live SQL, 5-minute video).

The plan under review had seven stages: 0 freeze the source with a sha256 manifest; 1 four
capability spikes producing `capability-matrix.md`; 2 bronze all-string partitioned by `_batch_id`;
3 silver with the 85/90 union and NULL-not-zero; 4 gold aggregates plus 6–8 scenarios; 5 the six
demos as scripts; 6 governance; 7 deliverables. Two decisions were flagged before Stage 3: the
data subject is the reviewer/guest, and PII in bronze/raw `.gz` resolved by crypto-shredding.

---

## Advisor responses

### A — The Contrarian

1. **The dataset has a deadline the plan denies.** "Unlimited time" is false for Inside Airbnb:
   12-month rolling eviction. Demo 1 depends on the 2025-12 snapshot (85 columns) still being
   downloadable, and it is already at the edge of the window. Freeze the source first and treat it
   as the one hard deadline.
2. **Mandatory demos have no real fallback.** A fallback cannot satisfy a *mandatory* demo. The
   fragile one is demo 4: delta-rs `add_constraint`/CHECK enforcement is immature and DuckDB's
   delta extension is read-mostly, so you cannot write through DuckDB.
3. **Crypto-shredding is self-contradictory.** "Keep hashes so the pipeline reproduces from
   ciphertext" plus "destroy the key" cannot both hold. Per-subject keys over `reviews.csv.gz` is a
   key-management subsystem, not a demo. And erase → prove readable → VACUUM deletes exactly the
   history you just demonstrated.
4. **It violates its own depth-first note.** Stages 0–2 build three cities × twelve batches before
   one demo runs.

Fix: one city, one snapshot, six demos end-to-end, source frozen today.

### B — The First Principles Thinker

The decomposition is by data layer; the product is a demo. That is the wrong axis.

- Demo 1 needs two snapshots with differing columns. MERGE needs n/n+1. Time travel needs history.
  None needs twelve batches.
- Five assumptions it should not make: the snapshots will be there; demos can be synthesised late
  (erasure needs VACUUM, demo 5 needs a never-vacuumed table, demo 6 needs a mis-clustered table —
  physical states, not scripts); crypto-shredding is GDPR erasure (it contradicts the rubric's
  prove-readable-then-VACUUM wording, so demo 3 becomes staged — own that); "unlimited time" is a
  fiction; the stack composes (make it a gate, not a fallback table).

Right question: the minimum artifact that passes, and which depth the grader rewards.

### C — The Expansionist

1. **Make the snapshots a time series.** The same listings appear across four quarters. Build a
   `listing_lifecycle` fact table; then store each snapshot's 365-day availability grid and
   **backtest** the prior prediction against the next quarterly drop.
2. **Turn it into a data product with users.** Static site + DuckDB-WASM querying gold Delta over
   HTTP range reads, a published data dictionary, a versioned release.
3. **Make cross-engine ACID the thesis.** The stack's bet is "delta-rs + DuckDB, no Spark"; a
   conformance suite proving writer/reader consistency and constraint enforcement would be new.

Plus a reproducibility harness: one command replays all batches from ciphertext with a determinism
hash.

### D — The Outsider

The plan contradicts itself: it says "depth first — one city, one snapshot" but Stages 0–4 are
breadth-first.

- Two structural decisions are buried after the stages they invalidate: crypto-shredding changes
  Stage 0 and Stage 2, yet arrives as a footnote after Stage 7.
- Unjustified: why these three cities? Why is NULL-vs-0 "justified", by what standard? What makes a
  rejection rate "defensible"? Those exit criteria are unfalsifiable.
- Two of the four spikes (`z_order`, `add_constraint`) are demo features, not stack risks; proving
  Z-order before data exists proves nothing.
- `license_compliance_rate` may not be computable across all four batches — a Stage 0 question
  discovered at Stage 3.

### E — The Executor

Yes for Stages 0–1, no as written past that.

- **First action, one hour:** actually try to download the twelve files. Four quarterly snapshots ×
  three cities probably do not all exist. List what is live, check archive.org, download each
  `listings.csv.gz` header, count columns, confirm an 85-column file exists. If twelve files cannot
  be assembled with verifiable provenance, the schema-evolution demo is fiction.
- **You will get stuck on demo 4**, not demo 1 — delta-rs `add_constraint` is metadata-level and
  DuckDB may bypass it.
- **Crypto-shredding is misplaced** — it contradicts demo 3's requirement to prove readability in
  old versions; keep it as an appendix note.
- **No work split.** A owns storage, six demos, install doc; B owns bronze/silver/gold.

---

## Peer reviews

**Mapping revealed:** A = Contrarian · B = First Principles · C = Expansionist · D = Outsider ·
E = Executor.

**Review 1 — strongest A.** Tightest and most falsifiable; uniquely catches the VACUUM/history
collision, the crypto contradiction, and that a fallback cannot satisfy a mandatory demo. Blind
spot: C, which ignores feasibility and expands scope. All missed: version and resource viability —
nobody checked the pinned versions interoperate or sized concurrent VACUUM/OPTIMIZE against 8 GB.

**Review 2 — strongest B.** The product is six demos, not twelve batches; demos are physical table
states to design in Stage 1. Blind spot: C, which ignores the eviction and assumes four snapshots
exist. All missed: nobody *fixes* crypto-shredding — tokenise PII at bronze ingest with an external
mapping, so erasure is one mapping-row delete.

**Review 3 — strongest B.** Reframes to "minimum artifact that passes" and converts stack risk into
a gate. Blind spot: C, pure scope expansion. All missed: nobody reads the grading rubric first; no
off-laptop backup; no acceptance test for "demo passed".

**Review 4 — strongest B.** Demos 3/5/6 need mutually exclusive physical states, so they must be
clones designed in Stage 1; also correctly notes that "one city, one snapshot" breaks demo 1, which
needs two snapshots with differing columns. Blind spot: C. All missed: the operational envelope of
the freeze (where the copy lives, checksums, a second copy), a concrete 8 GB memory budget, and the
redistribution licence if a data product ships.

**Review 5 — strongest E.** Its one-hour gate tests the assumption every demo rests on, before any
code; alone names demo 4 as the real stall. Blind spot: C. All missed: mapping each demo to explicit
rubric pass criteria with a cold-laptop runbook; verifying the pinned versions compose; the
ToS/re-identification risk of republishing host PII.

**Tally:** strongest — B 3, A 1, E 1. Biggest blind spot — C 5/5.

---

## Chairman's verdict

### Where the Council Agrees

- The product is six demos, not twelve batches.
- Depth-first is doctrine, and the plan violates it: Stages 0–4 freeze and ingest three cities ×
  twelve batches before a single demo runs.
- The freeze is a real deadline inside "no deadline": Inside Airbnb's 12-month eviction means the
  85-column snapshot can vanish.
- Demos are physical table states, not scripts — design clones early.
- Demo 4 (CHECK enforcement through delta-rs and DuckDB's read-mostly path) is the real stall, and
  a documented fallback cannot satisfy a mandatory demo.
- Crypto-shredding as written is self-contradictory, and demo 3's VACUUM destroys exactly the
  history demo 5 needs.

### Where the Council Clashes

- **C versus everyone.** Time-series lifecycle, backtest, DuckDB-WASM product and conformance suite
  against "minimum artifact that passes". C's backtest needs a future quarterly drop the eviction
  window may never deliver. The council sides with B and E: drop it.
- **"One city, one snapshot" is wrong.** Demo 1 needs two snapshots with differing columns.
  Resolved: one city, two snapshots.
- **Crypto-shredding: demote or fix?** E says appendix; peer 2 says tokenise at ingest. Compatible —
  tokenising is a cheap fix, not an architecture pivot. The council adopts it and drops "keep hashes
  plus destroy the key".
- **Z-order early spike.** D is right that proving Z-order without data proves nothing. Split it:
  constraint enforcement is a capability **gate** (prove early); Z-order is a **demo** (prove late).

### Blind Spots the Council Caught

- Nobody verified the pinned versions exist or compose.
- No 8 GB memory budget for concurrent VACUUM + OPTIMIZE + DuckDB.
- Crypto-shredding was criticised, not fixed: tokenise PII at bronze ingest with an external
  mapping; erasure becomes deleting one mapping row.
- The rubric was never read before designing.
- The freeze has no operational envelope: no checksums, no second copy off-laptop, no provenance or
  licence record.
- Redistribution and re-identification risk if host PII ships in slides or a data product.
- No per-demo acceptance test.
- Demos 3, 5 and 6 need mutually exclusive states, therefore distinct clones.

### The Recommendation

**Gate 0 — Verify before designing.** Read the actual rubric and write one acceptance test per
demo. In a clean venv, install the exact pinned versions; if they do not co-exist, re-pin a working
set and record it. Run the download gate: pull what actually exists per city, count columns, confirm
an 85-column and a 90-column file, checksum each, keep a second copy off-laptop, log URL, date and
licence.

**Stage 0 (changed) — Freeze a content-addressed source set.** One city, two snapshots, chosen from
what the gate found. Add a second city only if the gate makes it free.

**Stage 1 (changed) — One vertical slice on the frozen data, cloned per demo.** Build the physical
states as separate clones: two-schema snapshots (demo 1), the n/n+1 pair (demo 2), a never-vacuumed
history clone (demo 3 readable + demo 5), a post-VACUUM clone (demo 3 vacuum + register), a
mis-clustered clone (demo 6), and a constraint-violation attempt (demo 4). Implement PII
tokenisation at bronze ingest with an external mapping table. Demo 4 is the gate: it enforces or the
line stops.

**Stages 2–3 (shrunk).** Ingest only what the clones need; minimal silver and gold. The
twelve-batch pipeline is gone.

**Stages 4–5 (merged).** Script the six demos against the clones, each run by its acceptance test;
slides and video built as demos pass. The install doc is written from the clean-venv log.

**Dropped:** the three-city × twelve-batch ingest; crypto-shredding as architecture (one appendix
paragraph remains); the lifecycle table, backtest, DuckDB-WASM product and conformance suite
(future-work slide only); the "fallback for each red" table (replaced by gates that stop work); the
four disconnected stack spikes. Split the work: one owns storage, six demos and docs; the other owns
ingest.

### The One Thing to Do First

Run the **provenance gate**: download the files, count columns, checksum, copy off-laptop, and in
the same session `pip install` the four pinned versions into a clean venv. If either half fails, the
plan changes today, not at Stage 3.
