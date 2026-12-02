# q5_price_drift

## Question

For a listing priced in two consecutive snapshots, how much did its asking price move?

## SQL

```sql
WITH p AS (
            SELECT listing_id, snapshot_date, price FROM silver WHERE price IS NOT NULL
        ),
        b AS (
            SELECT snapshot_date,
                   dense_rank() OVER (ORDER BY snapshot_date) AS rn
            FROM (SELECT DISTINCT snapshot_date FROM silver)
        ),
        lagged AS (
            SELECT p.listing_id, p.snapshot_date, p.price, b.rn,
                   lag(p.price) OVER w AS prev_price,
                   lag(b.rn)    OVER w AS prev_rn
            FROM p JOIN b USING (snapshot_date)
            WINDOW w AS (PARTITION BY p.listing_id ORDER BY p.snapshot_date)
        )
        SELECT snapshot_date,
               count(*)                                                    AS listings,
               round(median(100.0 * (price - prev_price) / prev_price), 2) AS median_pct_change,
               round(avg(100.0 * (price - prev_price) / prev_price), 2)    AS mean_pct_change,
               count(*) FILTER (WHERE price > prev_price)                   AS raised,
               count(*) FILTER (WHERE price < prev_price)                   AS lowered,
               count(*) FILTER (WHERE price = prev_price)                   AS unchanged
        FROM lagged
        WHERE prev_price IS NOT NULL AND prev_price > 0 AND rn = prev_rn + 1
        GROUP BY 1
        ORDER BY 1
```

## Result

| snapshot_date | listings | median_pct_change | mean_pct_change | raised | lowered | unchanged |
|---|---|---|---|---|---|---|
| 2026-06-15 | 4714 | 0.0 | 1.9 | 1788 | 1817 | 1109 |
| 2026-09-16 | 4844 | 1.35 | 5.12 | 2698 | 1779 | 367 |

## Interpretation

Asking prices are sticky rather than repriced: comparing only consecutive snapshots, the median listing moved 0.0% between March and June (1,109 unchanged, 1,788 raised, 1,817 lowered, mean +1.9%) and +1.35% between June and September (367 unchanged, 2,698 raised, 1,779 lowered, mean +5.12%) across 4,844 comparable listings. September is the snapshot actually repricing, and it reprices upward but unevenly: the mean runs four points above the median, so a few large increases pull it. The limit: this is the asking price at scrape time on the priced subset, not a realised nightly rate, and that subset's composition changes between snapshots.
