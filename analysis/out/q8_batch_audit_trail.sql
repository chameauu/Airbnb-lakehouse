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
