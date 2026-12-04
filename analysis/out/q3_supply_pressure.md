# q3_supply_pressure

## Question

How much of the year is the listed inventory actually available, and is that changing?

## SQL

```sql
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
```

## Result

| snapshot | neighbourhood | listings | avg_available_days | never_available | never_available_pct |
|---|---|---|---|---|---|
| 2025-12-12 | Buitenveldert - Zuidas | 128 | 145.3 | 38 | 29.7 |
| 2025-12-12 | Centrum-Oost | 953 | 136.2 | 249 | 26.1 |
| 2025-12-12 | Bijlmer-Centrum | 65 | 128.1 | 18 | 27.7 |
| 2025-12-12 | Osdorp | 58 | 128.0 | 17 | 29.3 |
| 2025-12-12 | Centrum-West | 1289 | 123.1 | 317 | 24.6 |
| 2025-12-12 | Geuzenveld - Slotermeer | 142 | 122.5 | 45 | 31.7 |
| 2025-12-12 | Gaasperdam - Driemond | 54 | 111.7 | 19 | 35.2 |
| 2025-12-12 | De Aker - Nieuw Sloten | 68 | 107.3 | 27 | 39.7 |
| 2025-12-12 | Noord-Oost | 185 | 102.8 | 56 | 30.3 |
| 2025-12-12 | De Pijp - Rivierenbuurt | 1243 | 101.6 | 442 | 35.6 |
| 2025-12-12 | Zuid | 754 | 98.4 | 262 | 34.7 |
| 2025-12-12 | Oud-Oost | 697 | 96.0 | 272 | 39.0 |
| 2025-12-12 | IJburg - Zeeburgereiland | 185 | 94.6 | 69 | 37.3 |
| 2025-12-12 | Watergraafsmeer | 327 | 90.9 | 131 | 40.1 |
| 2025-12-12 | De Baarsjes - Oud-West | 1853 | 86.0 | 733 | 39.6 |
| 2025-12-12 | Noord-West | 307 | 84.8 | 110 | 35.8 |
| 2025-12-12 | Oud-Noord | 493 | 84.2 | 203 | 41.2 |
| 2025-12-12 | Oostelijk Havengebied - Indische Buurt | 440 | 82.8 | 188 | 42.7 |
| 2025-12-12 | Westerpark | 765 | 79.0 | 319 | 41.7 |
| 2025-12-12 | Slotervaart | 216 | 72.9 | 95 | 44.0 |
| 2025-12-12 | Bijlmer-Oost | 38 | 72.4 | 14 | 36.8 |
| 2025-12-12 | Bos en Lommer | 575 | 67.5 | 260 | 45.2 |
| 2026-03-19 | Bijlmer-Centrum | 38 | 184.7 | 1 | 2.6 |
| 2026-03-19 | Gaasperdam - Driemond | 30 | 175.5 | 0 | 0.0 |
| 2026-03-19 | Buitenveldert - Zuidas | 79 | 167.6 | 5 | 6.3 |
| 2026-03-19 | Centrum-Oost | 650 | 156.3 | 38 | 5.8 |
| 2026-03-19 | Osdorp | 40 | 148.3 | 4 | 10.0 |
| 2026-03-19 | Oud-Oost | 395 | 147.4 | 27 | 6.8 |
| 2026-03-19 | Zuid | 454 | 146.0 | 31 | 6.8 |
| 2026-03-19 | Centrum-West | 902 | 145.3 | 61 | 6.8 |
| 2026-03-19 | Watergraafsmeer | 162 | 143.2 | 9 | 5.6 |
| 2026-03-19 | Geuzenveld - Slotermeer | 91 | 139.5 | 4 | 4.4 |
| 2026-03-19 | De Pijp - Rivierenbuurt | 728 | 138.0 | 58 | 8.0 |
| 2026-03-19 | De Aker - Nieuw Sloten | 39 | 133.6 | 3 | 7.7 |
| 2026-03-19 | Oud-Noord | 291 | 129.5 | 24 | 8.2 |
| 2026-03-19 | Slotervaart | 117 | 124.3 | 8 | 6.8 |
| 2026-03-19 | De Baarsjes - Oud-West | 1097 | 122.2 | 112 | 10.2 |
| 2026-03-19 | IJburg - Zeeburgereiland | 116 | 121.2 | 6 | 5.2 |
| 2026-03-19 | Oostelijk Havengebied - Indische Buurt | 240 | 119.9 | 20 | 8.3 |
| 2026-03-19 | Noord-Oost | 126 | 119.1 | 5 | 4.0 |
| 2026-03-19 | Westerpark | 399 | 112.6 | 32 | 8.0 |
| 2026-03-19 | Bos en Lommer | 276 | 110.6 | 26 | 9.4 |
| 2026-03-19 | Bijlmer-Oost | 25 | 101.2 | 1 | 4.0 |
| 2026-03-19 | Noord-West | 203 | 100.9 | 13 | 6.4 |
| 2026-06-15 | Bijlmer-Centrum | 62 | 141.8 | 13 | 21.0 |
| 2026-06-15 | Buitenveldert - Zuidas | 119 | 137.3 | 32 | 26.9 |
| 2026-06-15 | Centrum-Oost | 921 | 129.7 | 226 | 24.5 |
| 2026-06-15 | Centrum-West | 1191 | 120.4 | 297 | 24.9 |
| 2026-06-15 | Gaasperdam - Driemond | 54 | 114.7 | 19 | 35.2 |
| 2026-06-15 | Osdorp | 59 | 113.8 | 19 | 32.2 |
| 2026-06-15 | De Aker - Nieuw Sloten | 71 | 108.8 | 24 | 33.8 |
| 2026-06-15 | Zuid | 693 | 105.5 | 231 | 33.3 |
| 2026-06-15 | Geuzenveld - Slotermeer | 141 | 101.5 | 42 | 29.8 |
| 2026-06-15 | Noord-Oost | 179 | 96.6 | 47 | 26.3 |
| 2026-06-15 | De Pijp - Rivierenbuurt | 1195 | 91.0 | 447 | 37.4 |
| 2026-06-15 | Watergraafsmeer | 296 | 87.1 | 108 | 36.5 |
| 2026-06-15 | Oud-Oost | 664 | 86.7 | 263 | 39.6 |
| 2026-06-15 | IJburg - Zeeburgereiland | 187 | 85.5 | 60 | 32.1 |
| 2026-06-15 | De Baarsjes - Oud-West | 1816 | 81.6 | 686 | 37.8 |
| 2026-06-15 | Bijlmer-Oost | 39 | 81.2 | 13 | 33.3 |
| 2026-06-15 | Slotervaart | 219 | 79.8 | 89 | 40.6 |
| 2026-06-15 | Oud-Noord | 474 | 79.3 | 176 | 37.1 |
| 2026-06-15 | Oostelijk Havengebied - Indische Buurt | 411 | 77.5 | 162 | 39.4 |
| 2026-06-15 | Westerpark | 717 | 77.5 | 284 | 39.6 |
| 2026-06-15 | Noord-West | 312 | 73.3 | 90 | 28.8 |
| 2026-06-15 | Bos en Lommer | 546 | 61.1 | 263 | 48.2 |
| 2026-09-16 | Bijlmer-Centrum | 54 | 143.1 | 19 | 35.2 |
| 2026-09-16 | Buitenveldert - Zuidas | 123 | 138.5 | 36 | 29.3 |
| 2026-09-16 | Centrum-Oost | 918 | 131.9 | 261 | 28.4 |
| 2026-09-16 | Osdorp | 62 | 126.2 | 21 | 33.9 |
| 2026-09-16 | Centrum-West | 1165 | 124.2 | 344 | 29.5 |
| 2026-09-16 | Geuzenveld - Slotermeer | 145 | 124.1 | 42 | 29.0 |
| 2026-09-16 | De Aker - Nieuw Sloten | 71 | 114.1 | 26 | 36.6 |
| 2026-09-16 | Zuid | 690 | 101.2 | 287 | 41.6 |
| 2026-09-16 | De Pijp - Rivierenbuurt | 1172 | 96.1 | 491 | 41.9 |
| 2026-09-16 | Noord-Oost | 175 | 95.7 | 55 | 31.4 |
| 2026-09-16 | Gaasperdam - Driemond | 56 | 93.8 | 21 | 37.5 |
| 2026-09-16 | IJburg - Zeeburgereiland | 190 | 91.6 | 82 | 43.2 |
| 2026-09-16 | Oud-Oost | 649 | 86.2 | 293 | 45.1 |
| 2026-09-16 | Bijlmer-Oost | 42 | 85.6 | 17 | 40.5 |
| 2026-09-16 | Oostelijk Havengebied - Indische Buurt | 415 | 84.8 | 187 | 45.1 |
| 2026-09-16 | De Baarsjes - Oud-West | 1811 | 84.5 | 817 | 45.1 |
| 2026-09-16 | Westerpark | 726 | 82.0 | 318 | 43.8 |
| 2026-09-16 | Watergraafsmeer | 283 | 80.2 | 132 | 46.6 |
| 2026-09-16 | Oud-Noord | 493 | 79.5 | 216 | 43.8 |
| 2026-09-16 | Noord-West | 315 | 79.0 | 128 | 40.6 |
| 2026-09-16 | Slotervaart | 215 | 71.9 | 111 | 51.6 |
| 2026-09-16 | Bos en Lommer | 574 | 65.5 | 288 | 50.2 |

## Interpretation

Roughly a third to two-fifths of listings are never available at all — 35.8%, 40.5% in December and September — while the March snapshot drops to 7.5% and averages 134 available days against 94-99 elsewhere. That March outlier is a collection artefact, not a market event, and it warns against reading any single quarter as a trend. The limit: availability is forward-looking calendar data, so it measures intent to let, not realised bookings.
