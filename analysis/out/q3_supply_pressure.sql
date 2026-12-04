SELECT _batch_id AS snapshot,
               neighbourhood,
               count(*)                                          AS listings,
               round(avg(availability_365), 1)                   AS avg_available_days,
               count(*) FILTER (WHERE availability_365 = 0)      AS never_available,
               round(100.0 * count(*) FILTER (WHERE availability_365 = 0)
                     / count(*), 1)                              AS never_available_pct
        FROM silver
        GROUP BY 1, 2
        ORDER BY 1, avg_available_days DESC, neighbourhood
