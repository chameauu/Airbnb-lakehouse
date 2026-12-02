# Lineage

Generated from each table's Delta transaction log.

## `bronze/listings`

- layer: **bronze**
- grain: one row per listing per snapshot
- current version: 7

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-01 21:50:54 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Append'} | — |
| 1 | 2026-12-01 21:51:30 | WRITE | {'mode': 'Append', 'partitionBy': '["_batch_id"]'} | — |
| 2 | 2026-12-01 21:51:31 | WRITE | {'mode': 'Append', 'partitionBy': '["_batch_id"]'} | — |
| 3 | 2026-12-01 21:54:17 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Append'} | — |
| 4 | 2026-12-02 16:11:18 | DELETE | {'predicate': "_batch_id = '2026-09-16'"} | — |
| 5 | 2026-12-02 16:11:28 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Append'} | — |
| 6 | 2026-12-02 16:12:10 | WRITE | {'mode': 'Overwrite', 'partitionBy': '["_batch_id"]'} | — |
| 7 | 2026-12-02 16:12:26 | WRITE | {'mode': 'Overwrite', 'partitionBy': '["_batch_id"]'} | — |

## `bronze/reviews`

- layer: **bronze**
- grain: one row per review, per snapshot that re-published it
- current version: 3

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-01 22:06:33 | WRITE | {'mode': 'Append', 'partitionBy': '["_batch_id"]'} | — |
| 1 | 2026-12-01 22:06:35 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Append'} | — |
| 2 | 2026-12-01 22:06:38 | WRITE | {'mode': 'Append', 'partitionBy': '["_batch_id"]'} | — |
| 3 | 2026-12-01 22:06:41 | WRITE | {'partitionBy': '["_batch_id"]', 'mode': 'Append'} | — |

## `silver/listings`

- layer: **silver**
- grain: one row per listing per snapshot, valid rows only
- current version: 19

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-01 22:00:04 | WRITE | {'mode': 'Overwrite'} | — |
| 1 | 2026-12-01 22:01:06 | WRITE | {'mode': 'Overwrite'} | — |
| 2 | 2026-12-01 22:06:03 | WRITE | {'mode': 'Overwrite'} | — |
| 3 | 2026-12-01 22:08:02 | WRITE | {'mode': 'Overwrite'} | — |
| 4 | 2026-12-01 22:08:31 | WRITE | {'mode': 'Overwrite'} | — |
| 5 | 2026-12-01 22:52:37 | WRITE | {'mode': 'Overwrite'} | — |
| 6 | 2026-12-02 15:30:13 | WRITE | {'mode': 'Overwrite'} | — |
| 7 | 2026-12-02 15:30:24 | WRITE | {'mode': 'Overwrite'} | — |
| 8 | 2026-12-02 15:30:39 | WRITE | {'mode': 'Overwrite'} | — |
| 9 | 2026-12-02 15:30:48 | WRITE | {'mode': 'Overwrite'} | — |
| 10 | 2026-12-02 15:30:49 | WRITE | {'mode': 'Append'} | — |
| 11 | 2026-12-02 15:31:08 | WRITE | {'mode': 'Overwrite'} | — |
| 12 | 2026-12-02 15:31:45 | WRITE | {'mode': 'Overwrite'} | — |
| 13 | 2026-12-02 15:32:30 | WRITE | {'mode': 'Overwrite'} | — |
| 14 | 2026-12-02 16:11:08 | WRITE | {'mode': 'Overwrite'} | — |
| 15 | 2026-12-02 16:12:16 | DELETE | {'predicate': "_batch_id = '2026-09-16'"} | — |
| 16 | 2026-12-02 16:12:16 | WRITE | {'mode': 'Append'} | — |
| 17 | 2026-12-02 16:12:27 | DELETE | {'predicate': "_batch_id = '2026-09-16'"} | — |
| 18 | 2026-12-02 16:12:27 | WRITE | {'mode': 'Append'} | — |
| 19 | 2026-12-02 16:24:59 | WRITE | {'mode': 'Overwrite'} | — |

## `silver/listings_quarantine`

- layer: **silver**
- grain: one rejected listing per snapshot
- current version: 18

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-01 22:00:04 | WRITE | {'mode': 'Overwrite'} | — |
| 1 | 2026-12-01 22:01:06 | WRITE | {'mode': 'Overwrite'} | — |
| 2 | 2026-12-01 22:06:03 | WRITE | {'mode': 'Overwrite'} | — |
| 3 | 2026-12-01 22:08:02 | WRITE | {'mode': 'Overwrite'} | — |
| 4 | 2026-12-01 22:08:31 | WRITE | {'mode': 'Overwrite'} | — |
| 5 | 2026-12-01 22:52:37 | WRITE | {'mode': 'Overwrite'} | — |
| 6 | 2026-12-02 15:30:13 | WRITE | {'mode': 'Overwrite'} | — |
| 7 | 2026-12-02 15:30:24 | WRITE | {'mode': 'Overwrite'} | — |
| 8 | 2026-12-02 15:30:39 | WRITE | {'mode': 'Overwrite'} | — |
| 9 | 2026-12-02 15:30:49 | WRITE | {'mode': 'Append'} | — |
| 10 | 2026-12-02 15:31:08 | WRITE | {'mode': 'Overwrite'} | — |
| 11 | 2026-12-02 15:31:45 | WRITE | {'mode': 'Overwrite'} | — |
| 12 | 2026-12-02 15:32:30 | WRITE | {'mode': 'Overwrite'} | — |
| 13 | 2026-12-02 16:11:08 | WRITE | {'mode': 'Overwrite'} | — |
| 14 | 2026-12-02 16:12:16 | DELETE | {'predicate': "_batch_id = '2026-09-16'"} | — |
| 15 | 2026-12-02 16:12:16 | WRITE | {'mode': 'Append'} | — |
| 16 | 2026-12-02 16:12:27 | DELETE | {'predicate': "_batch_id = '2026-09-16'"} | — |
| 17 | 2026-12-02 16:12:27 | WRITE | {'mode': 'Append'} | — |
| 18 | 2026-12-02 16:24:59 | WRITE | {'mode': 'Overwrite'} | — |

## `silver/listing_prices`

- layer: **silver**
- grain: one listing per snapshot carrying a parseable price
- current version: 17

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-01 22:01:06 | WRITE | {'mode': 'Overwrite'} | — |
| 1 | 2026-12-01 22:06:03 | WRITE | {'mode': 'Overwrite'} | — |
| 2 | 2026-12-01 22:08:02 | WRITE | {'mode': 'Overwrite'} | — |
| 3 | 2026-12-01 22:08:31 | WRITE | {'mode': 'Overwrite'} | — |
| 4 | 2026-12-01 22:52:37 | WRITE | {'mode': 'Overwrite'} | — |
| 5 | 2026-12-02 15:30:13 | WRITE | {'mode': 'Overwrite'} | — |
| 6 | 2026-12-02 15:30:24 | WRITE | {'mode': 'Overwrite'} | — |
| 7 | 2026-12-02 15:30:39 | WRITE | {'mode': 'Overwrite'} | — |
| 8 | 2026-12-02 15:30:49 | WRITE | {'mode': 'Append'} | — |
| 9 | 2026-12-02 15:31:08 | WRITE | {'mode': 'Overwrite'} | — |
| 10 | 2026-12-02 15:31:45 | WRITE | {'mode': 'Overwrite'} | — |
| 11 | 2026-12-02 15:32:30 | WRITE | {'mode': 'Overwrite'} | — |
| 12 | 2026-12-02 16:11:08 | WRITE | {'mode': 'Overwrite'} | — |
| 13 | 2026-12-02 16:12:16 | DELETE | {'predicate': "_batch_id = '2026-09-16'"} | — |
| 14 | 2026-12-02 16:12:16 | WRITE | {'mode': 'Append'} | — |
| 15 | 2026-12-02 16:12:27 | DELETE | {'predicate': "_batch_id = '2026-09-16'"} | — |
| 16 | 2026-12-02 16:12:27 | WRITE | {'mode': 'Append'} | — |
| 17 | 2026-12-02 16:25:00 | WRITE | {'mode': 'Overwrite'} | — |

## `silver/listing_prices_excluded`

- layer: **silver**
- grain: one valid listing per snapshot with no price
- current version: 16

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-01 22:06:03 | WRITE | {'mode': 'Overwrite'} | — |
| 1 | 2026-12-01 22:08:03 | WRITE | {'mode': 'Overwrite'} | — |
| 2 | 2026-12-01 22:08:31 | WRITE | {'mode': 'Overwrite'} | — |
| 3 | 2026-12-01 22:52:37 | WRITE | {'mode': 'Overwrite'} | — |
| 4 | 2026-12-02 15:30:13 | WRITE | {'mode': 'Overwrite'} | — |
| 5 | 2026-12-02 15:30:24 | WRITE | {'mode': 'Overwrite'} | — |
| 6 | 2026-12-02 15:30:39 | WRITE | {'mode': 'Overwrite'} | — |
| 7 | 2026-12-02 15:30:49 | WRITE | {'mode': 'Append'} | — |
| 8 | 2026-12-02 15:31:08 | WRITE | {'mode': 'Overwrite'} | — |
| 9 | 2026-12-02 15:31:45 | WRITE | {'mode': 'Overwrite'} | — |
| 10 | 2026-12-02 15:32:30 | WRITE | {'mode': 'Overwrite'} | — |
| 11 | 2026-12-02 16:11:08 | WRITE | {'mode': 'Overwrite'} | — |
| 12 | 2026-12-02 16:12:16 | DELETE | {'predicate': "_batch_id = '2026-09-16'"} | — |
| 13 | 2026-12-02 16:12:16 | WRITE | {'mode': 'Append'} | — |
| 14 | 2026-12-02 16:12:27 | DELETE | {'predicate': "_batch_id = '2026-09-16'"} | — |
| 15 | 2026-12-02 16:12:27 | WRITE | {'mode': 'Append'} | — |
| 16 | 2026-12-02 16:25:00 | WRITE | {'mode': 'Overwrite'} | — |

## `silver/dim_neighbourhood`

- layer: **silver**
- grain: one row per neighbourhood
- current version: 13

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-02 15:30:39 | WRITE | {'mode': 'Overwrite'} | — |
| 1 | 2026-12-02 15:30:48 | WRITE | {'mode': 'Overwrite'} | — |
| 2 | 2026-12-02 15:30:49 | WRITE | {'mode': 'Overwrite'} | — |
| 3 | 2026-12-02 15:31:08 | WRITE | {'mode': 'Overwrite'} | — |
| 4 | 2026-12-02 15:31:21 | WRITE | {'mode': 'Overwrite'} | — |
| 5 | 2026-12-02 15:31:45 | WRITE | {'mode': 'Overwrite'} | — |
| 6 | 2026-12-02 15:32:30 | WRITE | {'mode': 'Overwrite'} | — |
| 7 | 2026-12-02 15:32:32 | WRITE | {'mode': 'Overwrite'} | — |
| 8 | 2026-12-02 16:11:08 | WRITE | {'mode': 'Overwrite'} | — |
| 9 | 2026-12-02 16:11:28 | WRITE | {'mode': 'Overwrite'} | — |
| 10 | 2026-12-02 16:12:09 | WRITE | {'mode': 'Overwrite'} | — |
| 11 | 2026-12-02 16:12:16 | WRITE | {'mode': 'Overwrite'} | — |
| 12 | 2026-12-02 16:12:27 | WRITE | {'mode': 'Overwrite'} | — |
| 13 | 2026-12-02 16:25:00 | WRITE | {'mode': 'Overwrite'} | — |

## `silver/reviews`

- layer: **silver**
- grain: one row per distinct review id, across all snapshots
- current version: 0

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-02 16:51:50 | WRITE | {'mode': 'Overwrite'} | — |

## `gold/price_by_neighbourhood`

- layer: **gold**
- grain: one neighbourhood per snapshot
- current version: 5

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-01 22:04:58 | WRITE | {'mode': 'Overwrite'} | — |
| 1 | 2026-12-01 22:08:04 | WRITE | {'mode': 'Overwrite'} | — |
| 2 | 2026-12-02 15:32:05 | WRITE | {'mode': 'Overwrite'} | — |
| 3 | 2026-12-02 15:32:39 | WRITE | {'mode': 'Overwrite'} | — |
| 4 | 2026-12-02 16:11:08 | WRITE | {'mode': 'Overwrite'} | — |
| 5 | 2026-12-02 16:11:29 | WRITE | {'mode': 'Overwrite'} | — |

## `gold/host_concentration`

- layer: **gold**
- grain: one row per snapshot
- current version: 5

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-01 22:04:58 | WRITE | {'mode': 'Overwrite'} | — |
| 1 | 2026-12-01 22:08:04 | WRITE | {'mode': 'Overwrite'} | — |
| 2 | 2026-12-02 15:32:05 | WRITE | {'mode': 'Overwrite'} | — |
| 3 | 2026-12-02 15:32:39 | WRITE | {'mode': 'Overwrite'} | — |
| 4 | 2026-12-02 16:11:08 | WRITE | {'mode': 'Overwrite'} | — |
| 5 | 2026-12-02 16:11:29 | WRITE | {'mode': 'Overwrite'} | — |

## `gold/availability_pressure`

- layer: **gold**
- grain: one neighbourhood per snapshot
- current version: 5

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-01 22:04:58 | WRITE | {'mode': 'Overwrite'} | — |
| 1 | 2026-12-01 22:08:04 | WRITE | {'mode': 'Overwrite'} | — |
| 2 | 2026-12-02 15:32:05 | WRITE | {'mode': 'Overwrite'} | — |
| 3 | 2026-12-02 15:32:39 | WRITE | {'mode': 'Overwrite'} | — |
| 4 | 2026-12-02 16:11:08 | WRITE | {'mode': 'Overwrite'} | — |
| 5 | 2026-12-02 16:11:29 | WRITE | {'mode': 'Overwrite'} | — |

## `gold/license_compliance`

- layer: **gold**
- grain: one neighbourhood per snapshot
- current version: 5

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-01 22:04:58 | WRITE | {'mode': 'Overwrite'} | — |
| 1 | 2026-12-01 22:08:04 | WRITE | {'mode': 'Overwrite'} | — |
| 2 | 2026-12-02 15:32:05 | WRITE | {'mode': 'Overwrite'} | — |
| 3 | 2026-12-02 15:32:39 | WRITE | {'mode': 'Overwrite'} | — |
| 4 | 2026-12-02 16:11:08 | WRITE | {'mode': 'Overwrite'} | — |
| 5 | 2026-12-02 16:11:29 | WRITE | {'mode': 'Overwrite'} | — |

## `gold/review_velocity`

- layer: **gold**
- grain: one room type per snapshot
- current version: 5

| version | timestamp (UTC) | operation | parameters | metrics |
|---|---|---|---|---|
| 0 | 2026-12-01 22:04:58 | WRITE | {'mode': 'Overwrite'} | — |
| 1 | 2026-12-01 22:08:04 | WRITE | {'mode': 'Overwrite'} | — |
| 2 | 2026-12-02 15:32:05 | WRITE | {'mode': 'Overwrite'} | — |
| 3 | 2026-12-02 15:32:39 | WRITE | {'mode': 'Overwrite'} | — |
| 4 | 2026-12-02 16:11:08 | WRITE | {'mode': 'Overwrite'} | — |
| 5 | 2026-12-02 16:11:29 | WRITE | {'mode': 'Overwrite'} | — |
