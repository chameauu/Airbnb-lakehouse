SELECT _batch_id AS snapshot,
               neighbourhood,
               count(*)                                          AS listings,
               count(price)                                      AS priced,
               round(100.0 * count(price) / count(*), 1)         AS priced_pct,
               median(price)                                     AS median_price_eur
        FROM silver
        GROUP BY 1, 2
        ORDER BY 1, median_price_eur DESC NULLS LAST, neighbourhood
