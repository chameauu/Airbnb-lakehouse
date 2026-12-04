# Lineage

Generated from each table's Delta transaction log.

## `bronze/listings`

- layer: **bronze**
- grain: one row per listing per snapshot
- current version: 3

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-04 21:22:36 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Append'} | — |
| 1 | 2026-12-04 21:22:36 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Append'} | — |
| 2 | 2026-12-04 21:22:37 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Append'} | — |
| 3 | 2026-12-04 21:22:37 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Append'} | — |

## `bronze/reviews`

- layer: **bronze**
- grain: one row per review, per snapshot that re-published it
- current version: 3

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-04 21:22:39 | WRITE | {'mode': 'Append', 'partitionBy': '["_batch_id"]'} | — |
| 1 | 2026-12-04 21:22:41 | WRITE | {'mode': 'Append', 'partitionBy': '["_batch_id"]'} | — |
| 2 | 2026-12-04 21:22:43 | WRITE | {'mode': 'Append', 'partitionBy': '["_batch_id"]'} | — |
| 3 | 2026-12-04 21:22:45 | WRITE | {'mode': 'Append', 'partitionBy': '["_batch_id"]'} | — |

## `silver/listings`

- layer: **silver**
- grain: one row per listing per snapshot, valid rows only
- current version: 0

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-04 21:22:45 | WRITE | {'mode': 'Append'} | — |

## `silver/listings_quarantine`

- layer: **silver**
- grain: one rejected listing per snapshot
- current version: 0

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-04 21:22:45 | WRITE | {'mode': 'Append'} | — |

## `silver/listing_prices`

- layer: **silver**
- grain: one listing per snapshot carrying a parseable price
- current version: 0

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-04 21:22:45 | WRITE | {'mode': 'Append'} | — |

## `silver/listing_prices_excluded`

- layer: **silver**
- grain: one valid listing per snapshot with no price
- current version: 0

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-04 21:22:45 | WRITE | {'mode': 'Append'} | — |

## `silver/dim_neighbourhood`

- layer: **silver**
- grain: one row per neighbourhood
- current version: 0

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-04 21:22:45 | WRITE | {'mode': 'Overwrite'} | — |

## `silver/reviews`

- layer: **silver**
- grain: one row per distinct review id, across all snapshots
- current version: 0

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-04 21:22:47 | WRITE | {'mode': 'Overwrite'} | — |

## `gold/price_by_neighbourhood`

- layer: **gold**
- grain: one neighbourhood per snapshot
- current version: 3

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-04 21:22:47 | WRITE | {'mode': 'Overwrite', 'partitionBy': '["_batch_id"]'} | — |
| 1 | 2026-12-04 21:22:47 | WRITE | {'predicate': "_batch_id = '2026-03-19'", 'partitionBy': '["_batch_id"]', 'mode': 'Overwrite'} | — |
| 2 | 2026-12-04 21:22:47 | WRITE | {'mode': 'Overwrite', 'predicate': "_batch_id = '2026-06-15'", 'partitionBy': '["_batch_id"]'} | — |
| 3 | 2026-12-04 21:22:47 | WRITE | {'predicate': "_batch_id = '2026-09-16'", 'mode': 'Overwrite', 'partitionBy': '["_batch_id"]'} | — |

## `gold/host_concentration`

- layer: **gold**
- grain: one row per snapshot
- current version: 3

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-04 21:22:47 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Overwrite'} | — |
| 1 | 2026-12-04 21:22:47 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Overwrite', 'predicate': "_batch_id = '2026-03-19'"} | — |
| 2 | 2026-12-04 21:22:47 | WRITE | {'partitionBy': '["_batch_id"]', 'predicate': "_batch_id = '2026-06-15'", 'mode': 'Overwrite'} | — |
| 3 | 2026-12-04 21:22:47 | WRITE | {'mode': 'Overwrite', 'partitionBy': '["_batch_id"]', 'predicate': "_batch_id = '2026-09-16'"} | — |

## `gold/availability_pressure`

- layer: **gold**
- grain: one neighbourhood per snapshot
- current version: 3

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-04 21:22:47 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Overwrite'} | — |
| 1 | 2026-12-04 21:22:47 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Overwrite', 'predicate': "_batch_id = '2026-03-19'"} | — |
| 2 | 2026-12-04 21:22:47 | WRITE | {'mode': 'Overwrite', 'partitionBy': '["_batch_id"]', 'predicate': "_batch_id = '2026-06-15'"} | — |
| 3 | 2026-12-04 21:22:47 | WRITE | {'partitionBy': '["_batch_id"]', 'predicate': "_batch_id = '2026-09-16'", 'mode': 'Overwrite'} | — |

## `gold/license_compliance`

- layer: **gold**
- grain: one neighbourhood per snapshot
- current version: 3

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-04 21:22:47 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Overwrite'} | — |
| 1 | 2026-12-04 21:22:47 | WRITE | {'predicate': "_batch_id = '2026-03-19'", 'partitionBy': '["_batch_id"]', 'mode': 'Overwrite'} | — |
| 2 | 2026-12-04 21:22:47 | WRITE | {'predicate': "_batch_id = '2026-06-15'", 'partitionBy': '["_batch_id"]', 'mode': 'Overwrite'} | — |
| 3 | 2026-12-04 21:22:48 | WRITE | {'predicate': "_batch_id = '2026-09-16'", 'partitionBy': '["_batch_id"]', 'mode': 'Overwrite'} | — |

## `gold/review_velocity`

- layer: **gold**
- grain: one room type per snapshot
- current version: 3

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-04 21:22:48 | WRITE | {'mode': 'Overwrite', 'partitionBy': '["_batch_id"]'} | — |
| 1 | 2026-12-04 21:22:48 | WRITE | {'predicate': "_batch_id = '2026-03-19'", 'mode': 'Overwrite', 'partitionBy': '["_batch_id"]'} | — |
| 2 | 2026-12-04 21:22:48 | WRITE | {'predicate': "_batch_id = '2026-06-15'", 'mode': 'Overwrite', 'partitionBy': '["_batch_id"]'} | — |
| 3 | 2026-12-04 21:22:48 | WRITE | {'mode': 'Overwrite', 'predicate': "_batch_id = '2026-09-16'", 'partitionBy': '["_batch_id"]'} | — |

