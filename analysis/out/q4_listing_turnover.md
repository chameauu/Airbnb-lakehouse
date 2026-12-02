# q4_listing_turnover

## Question

How much of the listed stock turns over between snapshots, and how much is the same listings reappearing?

## SQL

```sql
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
```

## Result

| distinct_listings | new_in_final | absent_from_final | present_throughout | throughout_pct |
|---|---|---|---|---|
| 12624 | 635 | 2280 | 8859 | 70.2 |

## Interpretation

The population is stable at its core and churns at its edges: 8,859 of 12,624 distinct listings (70.2%) appear in all four snapshots, 2,280 are absent from the final one and 635 appear only in it. Between consecutive snapshots 500, 4,426 and 718 listings enter while 4,837, 558 and 740 leave. That March figure is not churn: the March snapshot holds 6,498 listings against roughly 10,400 in the other three, so it is an under-collection, and reading it as a mass delisting would be wrong. The limit: a listing that disappears may have been withdrawn, let long-term, or simply not scraped, and the data cannot separate those.
