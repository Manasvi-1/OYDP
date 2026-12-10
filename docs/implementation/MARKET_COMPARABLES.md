# Market comparables

The engine directory links to the private `/market-comparables` worksheet. Members enter a subject and up to 100 dated observations. Each observation requires a unique source record reference, its source rights category, and a confirmation of permission to use it. The worksheet calculates from the submitted sample and does not store observations.

`POST /v1/market-comparables/range` uses the active API bearer token and tenant context. Its OpenAPI contract lists the four region values, supported property types and area bases. District and locality are entered together as the market area. Matching requires the same region, case-insensitive market area, property type, area basis and observation type. Observations must fall inside the inclusive lookback window and have a normalized area between half and twice the subject area. Closed sales and asking prices are evaluated separately.

The calculation uses 0.09290304 square metres per square foot. It derives each match's unit price in INR paise per square metre and applies the linearly interpolated 25th, 50th and 75th percentiles to the subject area. Results round to whole paise. Samples with fewer than five matches carry a sparse-sample warning. The API returns no range for fewer than three matches.

The workflow accepts authorized manual and licensed observations entered by the member. A licensed data feed, provenance verification by a data owner and independent valuation acceptance remain pending.
