# Data dictionary

Types come from the schemas; the notes are the parts a schema cannot express.

## `bronze/listings`

**Grain.** one row per listing per snapshot.

| column | type | notes |
|---|---|---|
| `id` | PrimitiveType("string") |  |
| `listing_url` | PrimitiveType("string") |  |
| `scrape_id` | PrimitiveType("string") |  |
| `last_scraped` | PrimitiveType("string") |  |
| `source` | PrimitiveType("string") |  |
| `name` | PrimitiveType("string") |  |
| `description` | PrimitiveType("string") |  |
| `neighborhood_overview` | PrimitiveType("string") |  |
| `picture_url` | PrimitiveType("string") |  |
| `host_id` | PrimitiveType("string") |  |
| `host_url` | PrimitiveType("string") |  |
| `host_profile_id` | PrimitiveType("string") |  |
| `host_profile_url` | PrimitiveType("string") |  |
| `host_name` | PrimitiveType("string") |  |
| `host_since` | PrimitiveType("string") |  |
| `hosts_time_as_user_years` | PrimitiveType("string") |  |
| `hosts_time_as_user_months` | PrimitiveType("string") |  |
| `hosts_time_as_host_years` | PrimitiveType("string") |  |
| `hosts_time_as_host_months` | PrimitiveType("string") |  |
| `host_location` | PrimitiveType("string") |  |
| `host_about` | PrimitiveType("string") |  |
| `host_response_time` | PrimitiveType("string") |  |
| `host_response_rate` | PrimitiveType("string") |  |
| `host_acceptance_rate` | PrimitiveType("string") |  |
| `host_is_superhost` | PrimitiveType("string") |  |
| `host_thumbnail_url` | PrimitiveType("string") |  |
| `host_picture_url` | PrimitiveType("string") |  |
| `host_neighbourhood` | PrimitiveType("string") |  |
| `host_listings_count` | PrimitiveType("string") |  |
| `host_total_listings_count` | PrimitiveType("string") |  |
| `host_verifications` | PrimitiveType("string") |  |
| `host_has_profile_pic` | PrimitiveType("string") |  |
| `host_identity_verified` | PrimitiveType("string") |  |
| `neighbourhood` | PrimitiveType("string") |  |
| `neighbourhood_cleansed` | PrimitiveType("string") |  |
| `neighbourhood_group_cleansed` | PrimitiveType("string") |  |
| `latitude` | PrimitiveType("string") |  |
| `longitude` | PrimitiveType("string") |  |
| `property_type` | PrimitiveType("string") |  |
| `room_type` | PrimitiveType("string") |  |
| `accommodates` | PrimitiveType("string") |  |
| `bathrooms` | PrimitiveType("string") |  |
| `bathrooms_text` | PrimitiveType("string") |  |
| `bedrooms` | PrimitiveType("string") |  |
| `beds` | PrimitiveType("string") |  |
| `amenities` | PrimitiveType("string") |  |
| `price` | PrimitiveType("string") | asking price per night, parsed from a string with a currency symbol |
| `minimum_nights` | PrimitiveType("string") | minimum bookable stay; blank upstream for 276 rows, which are quarantined |
| `maximum_nights` | PrimitiveType("string") |  |
| `minimum_minimum_nights` | PrimitiveType("string") |  |
| `maximum_minimum_nights` | PrimitiveType("string") |  |
| `minimum_maximum_nights` | PrimitiveType("string") |  |
| `maximum_maximum_nights` | PrimitiveType("string") |  |
| `minimum_nights_avg_ntm` | PrimitiveType("string") |  |
| `maximum_nights_avg_ntm` | PrimitiveType("string") |  |
| `calendar_updated` | PrimitiveType("string") |  |
| `has_availability` | PrimitiveType("string") |  |
| `availability_30` | PrimitiveType("string") |  |
| `availability_60` | PrimitiveType("string") |  |
| `availability_90` | PrimitiveType("string") |  |
| `availability_365` | PrimitiveType("string") |  |
| `calendar_last_scraped` | PrimitiveType("string") |  |
| `number_of_reviews` | PrimitiveType("string") |  |
| `number_of_reviews_ltm` | PrimitiveType("string") |  |
| `number_of_reviews_l30d` | PrimitiveType("string") |  |
| `availability_eoy` | PrimitiveType("string") |  |
| `number_of_reviews_ly` | PrimitiveType("string") |  |
| `estimated_occupancy_l365d` | PrimitiveType("string") |  |
| `estimated_revenue_l365d` | PrimitiveType("string") |  |
| `first_review` | PrimitiveType("string") |  |
| `last_review` | PrimitiveType("string") |  |
| `review_scores_rating` | PrimitiveType("string") |  |
| `review_scores_accuracy` | PrimitiveType("string") |  |
| `review_scores_cleanliness` | PrimitiveType("string") |  |
| `review_scores_checkin` | PrimitiveType("string") |  |
| `review_scores_communication` | PrimitiveType("string") |  |
| `review_scores_location` | PrimitiveType("string") |  |
| `review_scores_value` | PrimitiveType("string") |  |
| `license` | PrimitiveType("string") |  |
| `instant_bookable` | PrimitiveType("string") |  |
| `calculated_host_listings_count` | PrimitiveType("string") |  |
| `calculated_host_listings_count_entire_homes` | PrimitiveType("string") |  |
| `calculated_host_listings_count_private_rooms` | PrimitiveType("string") |  |
| `calculated_host_listings_count_shared_rooms` | PrimitiveType("string") |  |
| `reviews_per_month` | PrimitiveType("string") |  |
| `_source_file` | PrimitiveType("string") |  |
| `_source_sha256` | PrimitiveType("string") | sha256 of the source file; a change in this value marks a corrected batch |
| `_ingested_at` | PrimitiveType("string") |  |
| `_batch_id` | PrimitiveType("string") | the snapshot the row arrived in; the partition key and the incremental key |
| `price_quote_checkin_date` | PrimitiveType("string") |  |
| `price_quote_checkout_date` | PrimitiveType("string") |  |
| `price_quote_total_price` | PrimitiveType("string") |  |
| `price_quote_price_per_night` | PrimitiveType("string") |  |
| `price_quote_raw` | PrimitiveType("string") |  |

## `bronze/reviews`

**Grain.** one row per review, per snapshot that re-published it.

| column | type | notes |
|---|---|---|
| `listing_id` | PrimitiveType("string") | the platform identifier of the listing; stable across snapshots |
| `id` | PrimitiveType("string") |  |
| `date` | PrimitiveType("string") |  |
| `reviewer_id` | PrimitiveType("string") |  |
| `reviewer_name` | PrimitiveType("string") |  |
| `comments` | PrimitiveType("string") |  |
| `_source_file` | PrimitiveType("string") |  |
| `_source_sha256` | PrimitiveType("string") | sha256 of the source file; a change in this value marks a corrected batch |
| `_ingested_at` | PrimitiveType("string") |  |
| `_batch_id` | PrimitiveType("string") | the snapshot the row arrived in; the partition key and the incremental key |

## `silver/listings`

**Grain.** one row per listing per snapshot, valid rows only.

| column | type | notes |
|---|---|---|
| `listing_id` | PrimitiveType("string") | the platform identifier of the listing; stable across snapshots |
| `_batch_id` | PrimitiveType("string") | the snapshot the row arrived in; the partition key and the incremental key |
| `snapshot_date` | PrimitiveType("date") | the inside Airbnb publication date; never derived from a month string |
| `name` | PrimitiveType("string") |  |
| `price` | PrimitiveType("decimal(12,2)") | asking price per night, parsed from a string with a currency symbol |
| `room_type` | PrimitiveType("string") |  |
| `accommodates` | PrimitiveType("integer") |  |
| `bedrooms` | PrimitiveType("integer") |  |
| `beds` | PrimitiveType("integer") |  |
| `latitude` | PrimitiveType("double") |  |
| `longitude` | PrimitiveType("double") |  |
| `neighbourhood` | PrimitiveType("string") |  |
| `district` | PrimitiveType("string") |  |
| `property_type` | PrimitiveType("string") |  |
| `minimum_nights` | PrimitiveType("integer") | minimum bookable stay; blank upstream for 276 rows, which are quarantined |
| `availability_365` | PrimitiveType("integer") |  |
| `number_of_reviews` | PrimitiveType("integer") |  |
| `review_scores_rating` | PrimitiveType("double") |  |
| `license` | PrimitiveType("string") |  |
| `host_listings_count` | PrimitiveType("integer") |  |
| `host_key` | PrimitiveType("string") | pseudonymous host identifier; the join key for host-level questions |
| `price_per_person` | PrimitiveType("double") | price divided by accommodates; null when either side is null or zero |
| `is_professional_host` | PrimitiveType("boolean") | true when the host lists ten or more properties in the same snapshot |
| `has_license` | PrimitiveType("boolean") | true when a municipal registration number is present |
| `price_quote_per_night` | PrimitiveType("decimal(12,2)") |  |
| `_source_sha256` | PrimitiveType("string") | sha256 of the source file; a change in this value marks a corrected batch |
| `_ingested_at` | PrimitiveType("string") |  |

## `silver/listings_quarantine`

**Grain.** one rejected listing per snapshot.

| column | type | notes |
|---|---|---|
| `_rule` | PrimitiveType("string") |  |
| `listing_id` | PrimitiveType("string") | the platform identifier of the listing; stable across snapshots |
| `_batch_id` | PrimitiveType("string") | the snapshot the row arrived in; the partition key and the incremental key |
| `snapshot_date` | PrimitiveType("date") | the inside Airbnb publication date; never derived from a month string |
| `name` | PrimitiveType("string") |  |
| `price` | PrimitiveType("decimal(12,2)") | asking price per night, parsed from a string with a currency symbol |
| `room_type` | PrimitiveType("string") |  |
| `accommodates` | PrimitiveType("integer") |  |
| `bedrooms` | PrimitiveType("integer") |  |
| `beds` | PrimitiveType("integer") |  |
| `latitude` | PrimitiveType("double") |  |
| `longitude` | PrimitiveType("double") |  |
| `neighbourhood` | PrimitiveType("string") |  |
| `district` | PrimitiveType("string") |  |
| `property_type` | PrimitiveType("string") |  |
| `minimum_nights` | PrimitiveType("integer") | minimum bookable stay; blank upstream for 276 rows, which are quarantined |
| `availability_365` | PrimitiveType("integer") |  |
| `number_of_reviews` | PrimitiveType("integer") |  |
| `review_scores_rating` | PrimitiveType("double") |  |
| `license` | PrimitiveType("string") |  |
| `host_listings_count` | PrimitiveType("integer") |  |
| `host_key` | PrimitiveType("string") | pseudonymous host identifier; the join key for host-level questions |
| `price_per_person` | PrimitiveType("double") | price divided by accommodates; null when either side is null or zero |
| `is_professional_host` | PrimitiveType("boolean") | true when the host lists ten or more properties in the same snapshot |
| `has_license` | PrimitiveType("boolean") | true when a municipal registration number is present |
| `price_quote_per_night` | PrimitiveType("decimal(12,2)") |  |
| `_source_sha256` | PrimitiveType("string") | sha256 of the source file; a change in this value marks a corrected batch |
| `_ingested_at` | PrimitiveType("string") |  |

## `silver/listing_prices`

**Grain.** one listing per snapshot carrying a parseable price.

| column | type | notes |
|---|---|---|
| `listing_id` | PrimitiveType("string") | the platform identifier of the listing; stable across snapshots |
| `_batch_id` | PrimitiveType("string") | the snapshot the row arrived in; the partition key and the incremental key |
| `snapshot_date` | PrimitiveType("date") | the inside Airbnb publication date; never derived from a month string |
| `name` | PrimitiveType("string") |  |
| `price` | PrimitiveType("decimal(12,2)") | asking price per night, parsed from a string with a currency symbol |
| `room_type` | PrimitiveType("string") |  |
| `accommodates` | PrimitiveType("integer") |  |
| `bedrooms` | PrimitiveType("integer") |  |
| `beds` | PrimitiveType("integer") |  |
| `latitude` | PrimitiveType("double") |  |
| `longitude` | PrimitiveType("double") |  |
| `neighbourhood` | PrimitiveType("string") |  |
| `district` | PrimitiveType("string") |  |
| `property_type` | PrimitiveType("string") |  |
| `minimum_nights` | PrimitiveType("integer") | minimum bookable stay; blank upstream for 276 rows, which are quarantined |
| `availability_365` | PrimitiveType("integer") |  |
| `number_of_reviews` | PrimitiveType("integer") |  |
| `review_scores_rating` | PrimitiveType("double") |  |
| `license` | PrimitiveType("string") |  |
| `host_listings_count` | PrimitiveType("integer") |  |
| `host_key` | PrimitiveType("string") | pseudonymous host identifier; the join key for host-level questions |
| `price_per_person` | PrimitiveType("double") | price divided by accommodates; null when either side is null or zero |
| `is_professional_host` | PrimitiveType("boolean") | true when the host lists ten or more properties in the same snapshot |
| `has_license` | PrimitiveType("boolean") | true when a municipal registration number is present |
| `price_quote_per_night` | PrimitiveType("decimal(12,2)") |  |
| `_source_sha256` | PrimitiveType("string") | sha256 of the source file; a change in this value marks a corrected batch |
| `_ingested_at` | PrimitiveType("string") |  |

## `silver/listing_prices_excluded`

**Grain.** one valid listing per snapshot with no price.

| column | type | notes |
|---|---|---|
| `listing_id` | PrimitiveType("string") | the platform identifier of the listing; stable across snapshots |
| `_batch_id` | PrimitiveType("string") | the snapshot the row arrived in; the partition key and the incremental key |
| `snapshot_date` | PrimitiveType("date") | the inside Airbnb publication date; never derived from a month string |
| `room_type` | PrimitiveType("string") |  |
| `neighbourhood` | PrimitiveType("string") |  |
| `_exclusion_reason` | PrimitiveType("string") |  |

## `silver/dim_neighbourhood`

**Grain.** one row per neighbourhood.

| column | type | notes |
|---|---|---|
| `neighbourhood` | PrimitiveType("string") |  |
| `district` | PrimitiveType("string") |  |
| `distinct_listings` | PrimitiveType("long") |  |
| `distinct_hosts` | PrimitiveType("long") |  |
| `centroid_latitude` | PrimitiveType("double") |  |
| `centroid_longitude` | PrimitiveType("double") |  |

## `silver/reviews`

**Grain.** one row per distinct review id, across all snapshots.

| column | type | notes |
|---|---|---|
| `id` | PrimitiveType("string") |  |
| `listing_id` | PrimitiveType("string") | the platform identifier of the listing; stable across snapshots |
| `review_date` | PrimitiveType("string") |  |
| `reviewer_id` | PrimitiveType("string") |  |
| `reviewer_name` | PrimitiveType("string") |  |
| `first_seen_batch` | PrimitiveType("string") |  |
| `last_seen_batch` | PrimitiveType("string") |  |
| `occurrences` | PrimitiveType("long") |  |

## `gold/price_by_neighbourhood`

**Grain.** one neighbourhood per snapshot.

| column | type | notes |
|---|---|---|
| `_batch_id` | PrimitiveType("string") | the snapshot the row arrived in; the partition key and the incremental key |
| `snapshot_date` | PrimitiveType("date") | the inside Airbnb publication date; never derived from a month string |
| `neighbourhood` | PrimitiveType("string") |  |
| `listings` | PrimitiveType("long") |  |
| `priced` | PrimitiveType("long") |  |
| `priced_share` | PrimitiveType("double") | the fraction of listings the price statistic was computed over |
| `median_price` | PrimitiveType("decimal(12,2)") | median asking price of the priced subset only; null when nothing is priced |
| `p25_price` | PrimitiveType("decimal(12,2)") |  |
| `p75_price` | PrimitiveType("decimal(12,2)") |  |
| `mean_price` | PrimitiveType("double") |  |
| `_source_sha256` | PrimitiveType("string") | sha256 of the source file; a change in this value marks a corrected batch |

## `gold/host_concentration`

**Grain.** one row per snapshot.

| column | type | notes |
|---|---|---|
| `_batch_id` | PrimitiveType("string") | the snapshot the row arrived in; the partition key and the incremental key |
| `snapshot_date` | PrimitiveType("date") | the inside Airbnb publication date; never derived from a month string |
| `listings` | PrimitiveType("long") |  |
| `hosts` | PrimitiveType("long") |  |
| `per_host` | PrimitiveType("double") |  |
| `pro_host_listings` | PrimitiveType("long") |  |
| `pro_share` | PrimitiveType("double") |  |
| `_source_sha256` | PrimitiveType("string") | sha256 of the source file; a change in this value marks a corrected batch |

## `gold/availability_pressure`

**Grain.** one neighbourhood per snapshot.

| column | type | notes |
|---|---|---|
| `_batch_id` | PrimitiveType("string") | the snapshot the row arrived in; the partition key and the incremental key |
| `snapshot_date` | PrimitiveType("date") | the inside Airbnb publication date; never derived from a month string |
| `neighbourhood` | PrimitiveType("string") |  |
| `listings` | PrimitiveType("long") |  |
| `avg_available_days` | PrimitiveType("double") |  |
| `median_available_days` | PrimitiveType("double") |  |
| `never_available` | PrimitiveType("long") |  |
| `almost_always` | PrimitiveType("long") |  |
| `_source_sha256` | PrimitiveType("string") | sha256 of the source file; a change in this value marks a corrected batch |

## `gold/license_compliance`

**Grain.** one neighbourhood per snapshot.

| column | type | notes |
|---|---|---|
| `_batch_id` | PrimitiveType("string") | the snapshot the row arrived in; the partition key and the incremental key |
| `snapshot_date` | PrimitiveType("date") | the inside Airbnb publication date; never derived from a month string |
| `neighbourhood` | PrimitiveType("string") |  |
| `listings` | PrimitiveType("long") |  |
| `with_license` | PrimitiveType("long") |  |
| `license_share` | PrimitiveType("double") |  |
| `_source_sha256` | PrimitiveType("string") | sha256 of the source file; a change in this value marks a corrected batch |

## `gold/review_velocity`

**Grain.** one room type per snapshot.

| column | type | notes |
|---|---|---|
| `_batch_id` | PrimitiveType("string") | the snapshot the row arrived in; the partition key and the incremental key |
| `snapshot_date` | PrimitiveType("date") | the inside Airbnb publication date; never derived from a month string |
| `room_type` | PrimitiveType("string") |  |
| `listings` | PrimitiveType("long") |  |
| `reviews_total` | PrimitiveType("decimal(38,0)") |  |
| `reviews_per_listing` | PrimitiveType("double") |  |
| `never_reviewed` | PrimitiveType("long") |  |
| `avg_rating` | PrimitiveType("double") |  |
| `_source_sha256` | PrimitiveType("string") | sha256 of the source file; a change in this value marks a corrected batch |

## `meta/quality_log`

**Grain.** one row per snapshot per validity rule.

| column | type | notes |
|---|---|---|
| `batch_id` | PrimitiveType("string") |  |
| `rule` | PrimitiveType("string") |  |
| `evaluated` | PrimitiveType("long") |  |
| `violations` | PrimitiveType("long") |  |
| `violation_pct` | PrimitiveType("double") |  |
| `quarantined` | PrimitiveType("long") |  |
| `generated_at` | PrimitiveType("timestamp_ntz") |  |

## `meta/lineage`

**Grain.** one row per commit of every table, with its source.

| column | type | notes |
|---|---|---|
| `target_table` | PrimitiveType("string") |  |
| `target_layer` | PrimitiveType("string") |  |
| `target_version` | PrimitiveType("long") |  |
| `committed_at` | PrimitiveType("timestamp_ntz") |  |
| `operation` | PrimitiveType("string") |  |
| `predicate` | PrimitiveType("string") |  |
| `rows_written` | PrimitiveType("long") |  |
| `source_table` | PrimitiveType("string") |  |
| `source_version` | PrimitiveType("long") |  |
| `source_detail` | PrimitiveType("string") |  |
| `source_version_method` | PrimitiveType("string") |  |

## `governance/erasure_register`

**Grain.** one row per erasure request.

| column | type | notes |
|---|---|---|
| `subject_key` | PrimitiveType("string") |  |
| `table_name` | PrimitiveType("string") |  |
| `rows_removed` | PrimitiveType("long") |  |
| `files_purged` | PrimitiveType("long") |  |
| `request_reference` | PrimitiveType("string") |  |
| `erased_at` | PrimitiveType("string") |  |

## Known gaps

- **The 2025-12-12 snapshot carries no prices.** Every price statistic is computed over the
  priced subset, and `price_by_neighbourhood` contains 22 rows for that snapshot with
  `priced = 0` and a null median. They are kept, not dropped, because absence is the finding.
- **Bronze is text by design.** Every source column stays VARCHAR so the schema difference
  between snapshots survives; casting happens once, in silver.
- **The 85 → 90 column change is a source-column change.** Silver has 27 columns because it
  projects a subset; the 89 → 94 figures quoted by demo 1 count the four technical columns.
  Both numbers are correct and describe different things.
- **Review dumps are cumulative.** Each snapshot re-publishes the whole review history, so
  bronze holds 2,078,940 rows for 604,786 distinct review ids — 70.9% of the rows are
  repeats. `silver/reviews` deduplicates on `id` and records `first_seen_batch`,
  `last_seen_batch` and `occurrences`. Any count taken over bronze reviews overstates the
  population by 3.4x, and a city- or country-level review metric would inherit that error.
- **Article 17 is demonstrated, not enforced upstream.** Inside Airbnb republishes the person
  each quarter; the ingest guard drops them, but the source cannot be obliged to forget.
