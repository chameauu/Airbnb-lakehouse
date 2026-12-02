# Quality log

Each rule is evaluated **independently** against every bronze row, not as a fall-through
chain. Silver reports the first rule a row breaks; this table answers a different question:
does the rule fire at all?

| Rule | What it protects | 2025-12-12 | 2026-03-19 | 2026-06-15 | 2026-09-16 | total |
|---|---|---|---|---|---|---|
| `id_missing` | the row cannot be attributed to a listing, so it cannot be joined or deduplicated | 0 | 0 | 0 | 0 | 0 |
| `price_unparseable` | a price is present but not a number, so any price statistic would be wrong | 0 | 0 | 0 | 0 | 0 |
| `price_negative` | a negative asking price is impossible and would corrupt averages | 0 | 0 | 0 | 0 | 0 |
| `coordinates_out_of_range` | the listing has no usable location, so every spatial aggregate fails | 0 | 0 | 0 | 0 | 0 |
| `room_type_missing` | the listing cannot be segmented by the one attribute every analysis uses | 0 | 0 | 0 | 0 | 0 |
| `minimum_nights_missing` | the field is blank, so the listing cannot be booked at all | 0 | 5 | 3 | 268 | 276 |
| **rows evaluated** |  | 10835 | 6503 | 10369 | 10612 | 38319 |

## Reading this honestly

One rule carries the whole rejection rate; five fire on nothing. That is a property of
this source: inside Airbnb already normalises identifiers, prices, coordinates and room
types, so those guards are **untested against a violation**, not proven correct. They stay
in place because the pipeline exists to survive a worse batch, and because a guard that
has never fired must never be described as validated.

The one rule that does fire, `minimum_nights_missing`, is missing data rather than a bad
value: the field is blank, so the listing cannot be booked. It is quarantined because no
minimum stay can be computed, not because the row is dishonest.
