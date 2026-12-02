WITH h AS (
            SELECT host_key, snapshot_date, count(*) AS n
            FROM silver WHERE host_key IS NOT NULL
            GROUP BY 1, 2
        ),
        lagged AS (
            SELECT host_key, snapshot_date, n,
                   lag(n) OVER (PARTITION BY host_key ORDER BY snapshot_date) AS prev_n
            FROM h
        )
        SELECT snapshot_date,
               count(*)                                                   AS hosts,
               count(*) FILTER (WHERE prev_n IS NOT NULL)                 AS comparable,
               count(*) FILTER (WHERE prev_n IS NOT NULL AND n > prev_n)   AS grew,
               count(*) FILTER (WHERE prev_n IS NOT NULL AND n < prev_n)   AS shrank,
               count(*) FILTER (WHERE prev_n IS NOT NULL AND n = prev_n)   AS flat,
               round(avg(n), 2)                                           AS avg_listings_per_host,
               max(n)                                                     AS largest_portfolio
        FROM lagged
        GROUP BY 1
        ORDER BY 1
