# q7_time_travel_latest_batch

## Question

What did the arrival of the latest snapshot change in the professionalisation headline — and can we still show what the same table said before it arrived?

## SQL

```sql
SELECT read_at_version,
       max(_batch_id)                                  AS latest_snapshot,
       count(*)                                        AS snapshots_visible,
       arg_max(listings, _batch_id)                    AS latest_listings,
       arg_max(hosts, _batch_id)                       AS latest_hosts,
       arg_max(per_host, _batch_id)                    AS latest_per_host,
       round(100 * arg_max(pro_share, _batch_id), 2)   AS latest_pro_share_pct
FROM host_concentration_at_versions
GROUP BY 1
ORDER BY 1
```

## Result

| read_at_version | latest_snapshot | snapshots_visible | latest_listings | latest_hosts | latest_per_host | latest_pro_share_pct |
|---|---|---|---|---|---|---|
| 2 | 2026-06-15 | 3 | 10366 | 9101 | 1.14 | 2.6 |
| 3 | 2026-09-16 | 4 | 10344 | 9194 | 1.13 | 2.71 |

## Interpretation

Read at version 2 — the last version of gold/host_concentration before 2026-09-16 was written — the newest snapshot in the table is 2026-06-15, with 10366 listings and a professional-host share of 2.6%. Read at version 3, the headline becomes 2026-09-16: 10344 listings, 2.71% professional, 1.13 listings per host. The 2026-06-15 row is identical in both versions: the new snapshot was written as an overwrite restricted to its own partition, so nothing already published was rewritten. Both version numbers were found by opening the table's versions, not typed in. The limit: time travel shows what the table said at a version, not why the number moved, and it reaches back only as far as history has not been vacuumed — gold is never vacuumed by this pipeline, but that is a policy, not a property of the format.
