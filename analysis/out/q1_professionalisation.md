# q1_professionalisation

## Question

Is the Amsterdam short-term-rental market professionalising across the four quarterly snapshots — and does the share held by multi-listing hosts move?

## SQL

```sql
SELECT _batch_id AS snapshot,
               count(*)                                                          AS listings,
               count(DISTINCT host_key)                                          AS distinct_hosts,
               round(count(*)::DOUBLE / count(DISTINCT host_key), 2)  AS per_host,
               count(*) FILTER (WHERE host_listings_count >= 10)  AS pro_host_listings,
               round(100.0 * count(*) FILTER (WHERE host_listings_count >= 10)
                     / count(*), 2)                                              AS pro_share_pct
        FROM silver
        GROUP BY 1
        ORDER BY 1
```

## Result

| snapshot | listings | distinct_hosts | per_host | pro_host_listings | pro_share_pct |
|---|---|---|---|---|---|
| 2025-12-12 | 10835 | 9445 | 1.15 | 368 | 3.4 |
| 2026-03-19 | 6498 | 5472 | 1.19 | 233 | 3.59 |
| 2026-06-15 | 10366 | 9101 | 1.14 | 270 | 2.6 |
| 2026-09-16 | 10344 | 9194 | 1.13 | 280 | 2.71 |

## Interpretation

The market is dominated by small hosts, not professionals: there are about 1.15 listings per distinct host in every quarter, and hosts holding ten or more listings account for only 2.6-3.6% of stock. That share drifted down from 3.59% in March to 2.71% in September while total listings stayed near 10,300. What this cannot show is who is behind a host key: a host with ten listings may be a small landlord or a corporate operator, and the platform identifier is pseudonymous.
