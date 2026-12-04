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
