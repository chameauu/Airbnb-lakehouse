WITH s AS (
            SELECT DISTINCT listing_id, snapshot_date FROM silver
        ),
        life AS (
            SELECT listing_id,
                   min(snapshot_date) AS first_seen,
                   max(snapshot_date) AS last_seen
            FROM s GROUP BY 1
        ),
        bounds AS (
            SELECT min(snapshot_date) AS lo, max(snapshot_date) AS hi FROM s
        )
        SELECT count(*)                                                    AS distinct_listings,
               count(*) FILTER (WHERE first_seen = hi)                     AS new_in_final,
               count(*) FILTER (WHERE last_seen < hi)                      AS absent_from_final,
               count(*) FILTER (WHERE first_seen = lo AND last_seen = hi)  AS present_throughout,
               round(100.0 * count(*) FILTER (WHERE first_seen = lo AND last_seen = hi)
                     / count(*), 1)                                       AS throughout_pct
        FROM life, bounds
