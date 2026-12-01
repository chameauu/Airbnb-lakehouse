# 2026-12-01 — PySpark bonus: decision and deferred plan

## Decision

**Do not add PySpark + delta-spark to the project.** The bonus is claimed by one slide, not by a
package. Revisit only if D1 has a draft and the remaining deliverables are on track — and then only
as a 90-minute read-only measurement, never as an ingestion path.

## What the assignment actually says

Page 2, "Architecture et outils imposés":

> "L'architecture est un lakehouse léger, 100 % open source, qui tourne sur un portable de 8 Go
> **sans Java ni Spark**."

Page 3, immediately after the imposed stack table:

> "Pourquoi pas Spark ? Spark est la référence industrielle, mais il demande Java et beaucoup de
> mémoire. Avec delta-rs et DuckDB, les mêmes concepts tiennent sur un portable. **Un binôme peut
> utiliser PySpark avec delta-spark en bonus, s'il le justifie dans sa présentation.**"

The concepts deck repeats it: "Tout tourne sur un portable de 8 Go, sans Java, sans Spark, sans
compte cloud" and "Et Spark ? La référence industrielle, **en option**", with a table showing Spark
needing "Java (JVM) et Spark" against deltalake + DuckDB needing "Python seul".

**Reading:** the object of the bonus is the *justification*, and the justification lives in D2. The
architecture itself is imposed, and it excludes Java and Spark by design.

## Council verdict (five advisors, unanimous on direction)

- **Contrarian:** "You are proposing to spend two weeks of a two-week runway buying a slide you can
  write in forty minutes. That is not a bonus, that is a distraction wearing a bonus's coat." Named
  three breakages: D1's reproduction checklist doubles; D3's live shot gains JVM warm-up on camera;
  and demos 2 and 5 become hostage to a foreign Delta writer, because their evidence is that
  *delta-rs 1.6.6* wrote those tables.
- **Outsider:** "The question is a category error dressed as diligence." The PySpark sentence is a
  deferential footnote, not a prize. A grader sees all three deliverables missing and the team
  debating a second engine on 8 GB.
- **First Principles:** "The object of the bonus is the justification, not the dependency." With
  ~10–12 marks at stake elsewhere, adding an engine spends the only scarce resource on the
  lowest-value line item.
- **Executor:** costed it at **10–14 hours**, and the install is not the hard part — Java 21 is
  present, which makes the trap worse: Spark 3.5 does not officially support Java 21, so you land on
  Spark 4.0 + delta-spark 4.0 and then negotiate protocol against tables written by delta-rs 1.6.6.
- **Expansionist (the one dissent, and it is about evidence, not direction):** a **90-minute,
  read-only, local-disk** experiment — copy a gold table byte-for-byte out of SeaweedFS,
  `spark.read.format("delta").load()` with `local[1]`, 2 GB driver heap,
  `spark.sql.shuffle.partitions=2`, assert Spark's aggregates equal DuckDB's, write nothing. "That is
  a measurement, not a pipeline; it touches nothing graded."

## The measurement that decided it

- Dataset raw volume **274 MB** (listings 20 MB + reviews 254 MB); bronze reviews **2,078,940 rows**;
  silver **38,043 rows**.
- **8 GB of RAM available** (23 GB total, 14 GB in use), 61 GB disk.
- **Java 21 is installed** (Temurin 21.0.13), so "we cannot" would be false — the constraint is
  memory and protocol alignment, not a missing prerequisite.
- The whole dataset fits in a laptop's page cache, so a JVM driver plus executor would be
  infrastructure with no workload to amortise.

## The slide to write (claims the credit, costs ~40 minutes)

Title: **"Pourquoi pas Spark"**.

1. The constraint, quoted: 8 GB, no Java, no Spark, single laptop, no cloud account.
2. The measurements: 274 MB raw, 2.08 M rows, 38 k silver — orders of magnitude below where Spark's
   scheduling overhead amortises.
3. What Spark would buy at 100× volume: scale-out, MERGE at volume, Databricks portability.
4. What it costs here: ~400 MB plus JVM heap, version alignment against tables already written by
   delta-rs 1.6.6, and a second code path to keep green.
5. Close on the brief's own transfer argument: the concepts move to Databricks either way.

## Deferred plan — the only form of PySpark worth attempting

**Preconditions, all mandatory:** D1 has a draft; the graded environment is not touched; no ingestion
path is added; demo 6's OPTIMIZE/Z-order is *not* attempted in Spark (that is the second pipeline,
and that is where the cost flips).

**Steps, timeboxed to 90 minutes:**

1. Copy one gold table's parquet files plus `_delta_log` byte-for-byte from SeaweedFS to local disk —
   no s3a, no hadoop-aws, no credentials, no network. This removes the largest source of
   Spark-on-8 GB yak-shaving while keeping the exact bytes delta-rs produced.
2. In a throwaway venv on a branch: `uv add --dev pyspark==4.0.0 delta-spark==4.0.0` (matched pair).
3. `spark.read.format("delta").load(path)` with `local[1]`, 2 GB driver heap,
   `spark.sql.shuffle.partitions=2`.
4. Print `count()`, the five aggregates for one `_batch_id`, and `DESCRIBE HISTORY`. Assert equality
   with DuckDB and delta-rs on the same table. Write nothing.
5. Delete the venv.

**Why it is worth doing at all:** it produces a three-engine concordance slide — delta-rs writes,
DuckDB and Spark both read, identical numbers — which answers the portability question a jury will
ask. **If it fails, the failure is the artefact:** a quantified incompatibility is a stronger
justification than an untested assertion.

**Known first risks:** a `DeltaAnalysisException` over unknown writer features, or an
`UnsupportedClassVersion` error if Spark 3.5 is pinned against Java 21.

## Status

No code was added for PySpark. The repository is unchanged by this decision; this note is the record
of it. Reminder: `notes/` is currently excluded from the repository by a bare `notes` entry in
`.gitignore`, so this decision exists on this machine only until that is fixed.
