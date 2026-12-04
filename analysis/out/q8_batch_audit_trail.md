# q8_batch_audit_trail

## Question

Can we prove where each snapshot's numbers come from — which source file, when it entered bronze and silver, and how many of its rows were kept or rejected?

## SQL

```sql
WITH s AS (
    SELECT _batch_id AS batch_id, count(*) AS silver_rows,
           string_agg(DISTINCT _source_sha256, ',') AS silver_sha256
    FROM silver GROUP BY 1
),
q AS (
    SELECT _batch_id AS batch_id, count(*) AS quarantined_rows FROM quarantine GROUP BY 1
)
SELECT m.snapshot                                  AS batch_id,
       left(m.sha256, 12)                          AS manifest_sha256,
       m.sha256 = s.silver_sha256                  AS sha256_matches_silver,
       b.version                                   AS bronze_version,
       b.committed_at                              AS bronze_committed_at,
       sv.version                                  AS silver_version,
       sv.committed_at                             AS silver_committed_at,
       s.silver_rows,
       coalesce(q.quarantined_rows, 0)             AS quarantined_rows,
       round(100.0 * coalesce(q.quarantined_rows, 0)
             / (s.silver_rows + coalesce(q.quarantined_rows, 0)), 2) AS rejected_pct
FROM manifest m
JOIN s                    ON s.batch_id = m.snapshot
JOIN bronze_first_version b  ON b.batch_id = m.snapshot
JOIN silver_first_version sv ON sv.batch_id = m.snapshot
LEFT JOIN q               ON q.batch_id = m.snapshot
ORDER BY 1
```

## Result

| batch_id | manifest_sha256 | sha256_matches_silver | bronze_version | bronze_committed_at | silver_version | silver_committed_at | silver_rows | quarantined_rows | rejected_pct |
|---|---|---|---|---|---|---|---|---|---|
| 2025-12-12 | 77a69068a7de | True | 0 | 2026-12-04 21:22:36 | 0 | 2026-12-04 21:22:45 | 10835 | 0 | 0.0 |
| 2026-03-19 | fad074e51a34 | True | 1 | 2026-12-04 21:22:36 | 0 | 2026-12-04 21:22:45 | 6498 | 5 | 0.08 |
| 2026-06-15 | e67b01d8b46e | True | 2 | 2026-12-04 21:22:37 | 0 | 2026-12-04 21:22:45 | 10366 | 3 | 0.03 |
| 2026-09-16 | 6ea5cc10880d | True | 3 | 2026-12-04 21:22:37 | 0 | 2026-12-04 21:22:45 | 10344 | 268 | 2.53 |

## Interpretation

Yes, for every snapshot. 4 of 4 batches carry in silver the exact sha256 recorded in the download manifest, so each silver row points back to one frozen file and its URL. From the transaction logs: 2025-12-12 entered bronze at v0 and silver at v0, kept 10835 rows and rejected 0; 2026-03-19 entered bronze at v1 and silver at v0, kept 6498 rows and rejected 5; 2026-06-15 entered bronze at v2 and silver at v0, kept 10366 rows and rejected 3; 2026-09-16 entered bronze at v3 and silver at v0, kept 10344 rows and rejected 268. The highest rejection rate is 2.53% (2026-09-16), and every rejected row sits in the quarantine table with the rule it broke. All version numbers are read from the Delta logs by opening each version. The limit: the log proves which file and which commit produced a row, not that the upstream file was itself correct — the provenance stops at the publisher's download.
