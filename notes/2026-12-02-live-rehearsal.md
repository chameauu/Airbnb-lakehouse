# 2026-12-02 — live new-batch rehearsal (Phase B)

The council's Phase B: prove the D3 shot — a new batch arriving and moving bronze → silver → gold
with the schema change visible — runs fast enough to record in one take.

## Method

Simulated a genuine arrival rather than timing a no-op: deleted the `2026-09-16` partition from
bronze, then ran the three commands exactly as the video would.

## Measured

| Step | Wall clock | What it did |
|---|---|---|
| `ingest.bronze` | **1,166 ms** | read `listings.csv.gz` (5.8 MB), appended 10,612 rows / 94 columns, Delta version 5 |
| `transform.silver` | **633 ms** | incremental: detected the batch, processed it, appended |
| `transform.gold` | **548 ms** | rebuilt five aggregates |
| **total** | **≈2.3 s** | against a two-minute budget |

For reference, the no-op path is 356 ms + 633 ms + 548 ms, and a full silver rebuild is 1,277 ms.

**Conclusion: the live shot is not a performance risk.** The video budget is spent on narration and
the schema-evolution slide, not on waiting.

## A real hole found by the rehearsal

The first attempt was not a no-op: after re-ingesting the deleted partition, silver said
`already covers every bronze batch (4); nothing to do`. It was right that the rows were identical —
the source file had not changed — but it exposed the underlying rule: incremental processing
compared **batch ids only**.

Consequence: if Inside Airbnb republished a snapshot with corrected content under the same date
(the source does revise files), silver would keep the stale rows forever and call itself current.
An id-only difference is not an incremental pipeline; it is a "new file name" detector.

### Fix

`batch_shas(uri)` reads `(_batch_id, _source_sha256)` from a table. Silver now processes:

- **new batches** — id absent from silver: appended;
- **corrected batches** — id present but the source hash differs: deleted from all four silver
  tables first, then appended, so the append cannot duplicate.

Verified both directions:

1. No-op run still prints `silver already covers every bronze batch (4); nothing to do`.
2. Forcing `_source_sha256 = 'deadbeef'` for `2026-09-16` in bronze made the next run print
   `reprocessing 1 corrected batch(es): 2026-09-16`, and the totals stayed at 38,043 — no
   duplication, no loss.
3. The hash was then restored to the manifest value
   (`6ea5cc10…53b11`) and reprocessed once more, so the lake matches `data/manifest.csv` again.

## What this buys for the marks

The rubric asks for incremental processing via APPEND or MERGE. Hash-aware incremental is stronger:
it earns the append credit and answers the obvious jury question ("what if the source revises a
file?") without a second pipeline. It also makes the D3 shot honest — the batch really is new to
silver, and the ledger of what was processed is the source hash, not a filename.

## Residual limitation, stated

Reprocessing deletes by predicate and appends. It is not atomic across the four silver tables: a
crash between the delete and the append leaves one batch missing until the next run, which will
detect it as absent and re-append. Acceptable for a single writer; written down rather than hidden.
