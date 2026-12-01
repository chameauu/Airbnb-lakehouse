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
