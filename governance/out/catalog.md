# Catalog

| table | layer | rows | columns | partitioned by | version |
|---|---|---|---|---|---|
| `bronze/listings` | bronze | 38,319 | 94 | _batch_id | 3 |
| `bronze/reviews` | bronze | 2,078,940 | 10 | _batch_id | 3 |
| `silver/listings` | silver | 38,043 | 27 | — | 0 |
| `silver/listings_quarantine` | silver | 276 | 28 | — | 0 |
| `silver/listing_prices` | silver | 17,736 | 27 | — | 0 |
| `silver/listing_prices_excluded` | silver | 20,307 | 6 | — | 0 |
| `silver/dim_neighbourhood` | silver | 22 | 6 | — | 0 |
| `silver/reviews` | silver | 604,786 | 8 | — | 0 |
| `gold/price_by_neighbourhood` | gold | 88 | 11 | _batch_id | 3 |
| `gold/host_concentration` | gold | 4 | 8 | _batch_id | 3 |
| `gold/availability_pressure` | gold | 88 | 9 | _batch_id | 3 |
| `gold/license_compliance` | gold | 88 | 7 | _batch_id | 3 |
| `gold/review_velocity` | gold | 16 | 9 | _batch_id | 3 |
| `meta/quality_log` | meta | 24 | 7 | — | 1 |
| `meta/lineage` | meta | 34 | 11 | — | 1 |
| `governance/erasure_register` | meta | 1 | 6 | — | 0 |

## Lineage edges

```
data/frozen/*.csv.gz ──► bronze/listings  ──► silver/listings ──► silver/listing_prices
                    │                    │                    └─► silver/listing_prices_excluded
                    │                    ├─► silver/listings_quarantine
                    │                    ├─► silver/dim_neighbourhood
                    │                    └─► gold/* (five aggregates)
                    └─► bronze/reviews ──► silver/reviews (deduplicated on id)
                                            (demo 6 optimisation; demo 3 erasure)
```
