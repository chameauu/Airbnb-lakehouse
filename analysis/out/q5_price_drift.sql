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
