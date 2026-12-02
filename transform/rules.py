"""The validity rules, defined once.

Silver uses these to quarantine rows; the governance report uses the same list to count what each
rule rejects on its own. Keeping two copies would let the log disagree with the pipeline, which is
the one thing a quality log must never do.

A rule is `(name, predicate_sql)`. The predicate is evaluated against a bronze-shaped row — every
column text — so it must cast before comparing. Rules are ordered: silver reports the *first*
rule a row breaks, while the governance log counts each rule independently, because a rule that
never fires alone is untested rather than satisfied.
"""

from __future__ import annotations

RULES: list[tuple[str, str]] = [
    (
        "id_missing",
        "id IS NULL OR trim(id) = ''",
    ),
    (
        "price_unparseable",
        "price IS NOT NULL AND trim(price) <> '' "
        "AND TRY_CAST(regexp_replace(price, '[$,]', '', 'g') AS DECIMAL(12,2)) IS NULL",
    ),
    (
        "price_negative",
        "TRY_CAST(regexp_replace(price, '[$,]', '', 'g') AS DECIMAL(12,2)) < 0",
    ),
    (
        "coordinates_out_of_range",
        "TRY_CAST(latitude AS DOUBLE) IS NULL "
        "OR TRY_CAST(latitude AS DOUBLE) NOT BETWEEN -90 AND 90 "
        "OR TRY_CAST(longitude AS DOUBLE) IS NULL "
        "OR TRY_CAST(longitude AS DOUBLE) NOT BETWEEN -180 AND 180",
    ),
    (
        "room_type_missing",
        "room_type IS NULL OR trim(room_type) = ''",
    ),
    (
        "minimum_nights_missing",
        "TRY_CAST(minimum_nights AS INTEGER) IS NULL OR TRY_CAST(minimum_nights AS INTEGER) < 1",
    ),
]

# One sentence per rule, for the data dictionary. Written out because a rule name alone does not
# tell a reader what business question it protects.
MEANING: dict[str, str] = {
    "id_missing": (
        "the row cannot be attributed to a listing, so it cannot be joined or deduplicated"
    ),
    "price_unparseable": (
        "a price is present but not a number, so any price statistic would be wrong"
    ),
    "price_negative": "a negative asking price is impossible and would corrupt averages",
    "coordinates_out_of_range": (
        "the listing has no usable location, so every spatial aggregate fails"
    ),
    "room_type_missing": (
        "the listing cannot be segmented by the one attribute every analysis uses"
    ),
    "minimum_nights_missing": "the field is blank, so the listing cannot be booked at all",
}


def first_match_case(column_map: dict[str, str] | None = None) -> str:
    """The `CASE` expression silver uses: the first rule a row breaks, or NULL.

    `column_map` allows renaming a column in the surrounding query, e.g. reading a silver table
    where `id` is already `listing_id`.
    """
    lines = ["CASE"]
    for name, predicate in RULES:
        text = predicate
        for source, target in (column_map or {}).items():
            text = text.replace(source, target)
        lines.append(f"    WHEN {text} THEN '{name}'")
    lines.append("END")
    return "\n".join(lines)
