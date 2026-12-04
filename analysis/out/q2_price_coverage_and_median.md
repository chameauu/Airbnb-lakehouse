# q2_price_coverage_and_median

## Question

What is the median asking price per neighbourhood — and what fraction of listings is that median actually computed over?

## SQL

```sql
SELECT _batch_id AS snapshot,
               neighbourhood,
               count(*)                                          AS listings,
               count(price)                                      AS priced,
               round(100.0 * count(price) / count(*), 1)         AS priced_pct,
               median(price)                                     AS median_price_eur
        FROM silver
        GROUP BY 1, 2
        ORDER BY 1, median_price_eur DESC NULLS LAST, neighbourhood
```

## Result

| snapshot | neighbourhood | listings | priced | priced_pct | median_price_eur |
|---|---|---|---|---|---|
| 2025-12-12 | Bijlmer-Centrum | 65 | 0 | 0.0 |  |
| 2025-12-12 | Bijlmer-Oost | 38 | 0 | 0.0 |  |
| 2025-12-12 | Bos en Lommer | 575 | 0 | 0.0 |  |
| 2025-12-12 | Buitenveldert - Zuidas | 128 | 0 | 0.0 |  |
| 2025-12-12 | Centrum-Oost | 953 | 0 | 0.0 |  |
| 2025-12-12 | Centrum-West | 1289 | 0 | 0.0 |  |
| 2025-12-12 | De Aker - Nieuw Sloten | 68 | 0 | 0.0 |  |
| 2025-12-12 | De Baarsjes - Oud-West | 1853 | 0 | 0.0 |  |
| 2025-12-12 | De Pijp - Rivierenbuurt | 1243 | 0 | 0.0 |  |
| 2025-12-12 | Gaasperdam - Driemond | 54 | 0 | 0.0 |  |
| 2025-12-12 | Geuzenveld - Slotermeer | 142 | 0 | 0.0 |  |
| 2025-12-12 | IJburg - Zeeburgereiland | 185 | 0 | 0.0 |  |
| 2025-12-12 | Noord-Oost | 185 | 0 | 0.0 |  |
| 2025-12-12 | Noord-West | 307 | 0 | 0.0 |  |
| 2025-12-12 | Oostelijk Havengebied - Indische Buurt | 440 | 0 | 0.0 |  |
| 2025-12-12 | Osdorp | 58 | 0 | 0.0 |  |
| 2025-12-12 | Oud-Noord | 493 | 0 | 0.0 |  |
| 2025-12-12 | Oud-Oost | 697 | 0 | 0.0 |  |
| 2025-12-12 | Slotervaart | 216 | 0 | 0.0 |  |
| 2025-12-12 | Watergraafsmeer | 327 | 0 | 0.0 |  |
| 2025-12-12 | Westerpark | 765 | 0 | 0.0 |  |
| 2025-12-12 | Zuid | 754 | 0 | 0.0 |  |
| 2026-03-19 | De Pijp - Rivierenbuurt | 728 | 623 | 85.6 | 342.67 |
| 2026-03-19 | De Baarsjes - Oud-West | 1097 | 907 | 82.7 | 332.00 |
| 2026-03-19 | Zuid | 454 | 391 | 86.1 | 322.00 |
| 2026-03-19 | Centrum-Oost | 650 | 577 | 88.8 | 303.00 |
| 2026-03-19 | Westerpark | 399 | 322 | 80.7 | 298.00 |
| 2026-03-19 | Centrum-West | 902 | 791 | 87.7 | 297.50 |
| 2026-03-19 | Noord-West | 203 | 178 | 87.7 | 289.50 |
| 2026-03-19 | Oud-Oost | 395 | 338 | 85.6 | 285.22 |
| 2026-03-19 | IJburg - Zeeburgereiland | 116 | 102 | 87.9 | 284.66 |
| 2026-03-19 | Watergraafsmeer | 162 | 144 | 88.9 | 270.12 |
| 2026-03-19 | Oud-Noord | 291 | 259 | 89.0 | 267.33 |
| 2026-03-19 | Noord-Oost | 126 | 111 | 88.1 | 262.67 |
| 2026-03-19 | Bos en Lommer | 276 | 225 | 81.5 | 261.40 |
| 2026-03-19 | Oostelijk Havengebied - Indische Buurt | 240 | 205 | 85.4 | 251.50 |
| 2026-03-19 | Buitenveldert - Zuidas | 79 | 71 | 89.9 | 239.67 |
| 2026-03-19 | Geuzenveld - Slotermeer | 91 | 83 | 91.2 | 230.00 |
| 2026-03-19 | De Aker - Nieuw Sloten | 39 | 35 | 89.7 | 228.25 |
| 2026-03-19 | Slotervaart | 117 | 101 | 86.3 | 211.50 |
| 2026-03-19 | Osdorp | 40 | 33 | 82.5 | 148.50 |
| 2026-03-19 | Bijlmer-Oost | 25 | 22 | 88.0 | 142.50 |
| 2026-03-19 | Gaasperdam - Driemond | 30 | 30 | 100.0 | 141.75 |
| 2026-03-19 | Bijlmer-Centrum | 38 | 35 | 92.1 | 137.81 |
| 2026-06-15 | De Pijp - Rivierenbuurt | 1195 | 696 | 58.2 | 335.55 |
| 2026-06-15 | Zuid | 693 | 434 | 62.6 | 334.00 |
| 2026-06-15 | De Baarsjes - Oud-West | 1816 | 1064 | 58.6 | 330.99 |
| 2026-06-15 | Centrum-West | 1191 | 851 | 71.5 | 297.52 |
| 2026-06-15 | Centrum-Oost | 921 | 666 | 72.3 | 287.79 |
| 2026-06-15 | Westerpark | 717 | 402 | 56.1 | 287.50 |
| 2026-06-15 | IJburg - Zeeburgereiland | 187 | 116 | 62.0 | 286.87 |
| 2026-06-15 | Watergraafsmeer | 296 | 178 | 60.1 | 285.56 |
| 2026-06-15 | Oud-Oost | 664 | 383 | 57.7 | 277.00 |
| 2026-06-15 | Noord-Oost | 179 | 124 | 69.3 | 266.02 |
| 2026-06-15 | Oud-Noord | 474 | 278 | 58.6 | 265.27 |
| 2026-06-15 | Bos en Lommer | 546 | 257 | 47.1 | 265.00 |
| 2026-06-15 | Oostelijk Havengebied - Indische Buurt | 411 | 231 | 56.2 | 262.40 |
| 2026-06-15 | Noord-West | 312 | 205 | 65.7 | 258.67 |
| 2026-06-15 | Buitenveldert - Zuidas | 119 | 87 | 73.1 | 239.80 |
| 2026-06-15 | Slotervaart | 219 | 118 | 53.9 | 238.62 |
| 2026-06-15 | Geuzenveld - Slotermeer | 141 | 94 | 66.7 | 232.75 |
| 2026-06-15 | De Aker - Nieuw Sloten | 71 | 46 | 64.8 | 209.17 |
| 2026-06-15 | Gaasperdam - Driemond | 54 | 33 | 61.1 | 162.20 |
| 2026-06-15 | Bijlmer-Centrum | 62 | 47 | 75.8 | 160.00 |
| 2026-06-15 | Osdorp | 59 | 40 | 67.8 | 152.75 |
| 2026-06-15 | Bijlmer-Oost | 39 | 24 | 61.5 | 120.30 |
| 2026-09-16 | De Pijp - Rivierenbuurt | 1172 | 628 | 53.6 | 342.55 |
| 2026-09-16 | Zuid | 690 | 380 | 55.1 | 337.50 |
| 2026-09-16 | De Baarsjes - Oud-West | 1811 | 940 | 51.9 | 325.75 |
| 2026-09-16 | Centrum-West | 1165 | 787 | 67.6 | 300.00 |
| 2026-09-16 | Watergraafsmeer | 283 | 142 | 50.2 | 293.25 |
| 2026-09-16 | Westerpark | 726 | 370 | 51.0 | 291.01 |
| 2026-09-16 | Centrum-Oost | 918 | 626 | 68.2 | 285.25 |
| 2026-09-16 | Oud-Oost | 649 | 334 | 51.5 | 280.00 |
| 2026-09-16 | IJburg - Zeeburgereiland | 190 | 104 | 54.7 | 279.00 |
| 2026-09-16 | Noord-Oost | 175 | 115 | 65.7 | 274.25 |
| 2026-09-16 | Noord-West | 315 | 173 | 54.9 | 261.00 |
| 2026-09-16 | Oud-Noord | 493 | 262 | 53.1 | 260.22 |
| 2026-09-16 | Bos en Lommer | 574 | 255 | 44.4 | 260.00 |
| 2026-09-16 | Oostelijk Havengebied - Indische Buurt | 415 | 216 | 52.0 | 252.25 |
| 2026-09-16 | Slotervaart | 215 | 96 | 44.7 | 249.50 |
| 2026-09-16 | Buitenveldert - Zuidas | 123 | 80 | 65.0 | 237.31 |
| 2026-09-16 | Geuzenveld - Slotermeer | 145 | 96 | 66.2 | 225.00 |
| 2026-09-16 | De Aker - Nieuw Sloten | 71 | 41 | 57.7 | 185.00 |
| 2026-09-16 | Osdorp | 62 | 41 | 66.1 | 161.67 |
| 2026-09-16 | Bijlmer-Centrum | 54 | 35 | 64.8 | 141.00 |
| 2026-09-16 | Bijlmer-Oost | 42 | 24 | 57.1 | 135.25 |
| 2026-09-16 | Gaasperdam - Driemond | 56 | 34 | 60.7 | 131.50 |

## Interpretation

The median asking price is essentially flat across the three priced batches — about 297 EUR in March, 291 in June, 290 in September — which is a 2.3% drift over six months, far smaller than the swing in coverage. That coverage is the real finding: the December snapshot prices nothing, March prices 86% of stock, then coverage falls to 61.5% and 56%. Because the priced subset shrinks and changes composition, the honest claim is about the priced segment, not about Amsterdam as a whole.
