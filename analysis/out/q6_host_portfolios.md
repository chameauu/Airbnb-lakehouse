# q6_host_portfolios

## Question

Do individual hosts grow or shrink their portfolios between snapshots?

## SQL

```sql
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
```

## Result

| snapshot_date | hosts | comparable | grew | shrank | flat | avg_listings_per_host | largest_portfolio |
|---|---|---|---|---|---|---|---|
| 2025-12-12 | 9445 | 0 | 0 | 0 | 0 | 1.15 | 32 |
| 2026-03-19 | 5472 | 5070 | 37 | 158 | 4875 | 1.19 | 24 |
| 2026-06-15 | 9101 | 8575 | 143 | 67 | 8365 | 1.14 | 24 |
| 2026-09-16 | 9194 | 8683 | 42 | 60 | 8581 | 1.13 | 24 |

## Interpretation

Portfolios are overwhelmingly static and small: the average host holds 1.13-1.19 listings, the largest portfolio falls from 32 to 24, and only 17-26 hosts per snapshot hold ten or more. Of hosts comparable with the previous snapshot, 4,875 of 5,070 were flat in March, 8,365 of 8,575 in June and 8,581 of 8,683 in September; growth is rare (37, 143 and 42 hosts) and outnumbers shrinkage only in June. The limit: host_key is a pseudonymous platform identifier, so a host splitting stock across accounts, or a management company operating several accounts, is indistinguishable from independent small hosts.
