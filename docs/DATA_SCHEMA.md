# Data Schema

One row = one event. Column names in your file can differ; map them on the *Data Upload* page.

## Columns

| Column | Required | Type | Description | Used by |
|---|---|---|---|---|
| `user_id` | **yes** | text | Stable identifier of the person/account | everything |
| `timestamp` | **yes** | date-time | When the event happened | everything |
| `event_name` | **yes** | text | Name of the action, e.g. `checkout` | funnels, retention |
| `event_id` | no | text | Unique event identifier | duplicate detection |
| `session_id` | no | text | Session/visit identifier | session-based funnels |
| `device_type` | no | text | e.g. `mobile`, `desktop` | filters, segmentation, insights |
| `country` | no | text | Country or region | filters, segmentation |
| `traffic_source` | no | text | Acquisition channel | filters, segmentation, insights |
| `experiment_group` | no | text | A/B variant, e.g. `A`, `B` | A/B lab, insights |
| `product_id` | no | text | Product/item identifier | preview only |
| `page_url` | no | text | Page path | preview only |
| `revenue` | no | number | Monetary value | type validation, export |
| `error_code` | no | text | Error identifier on error events | error insight |

Missing optional columns simply disable the features that need them. **Values are never invented.**

## Accepted formats

- **CSV**: comma, semicolon or tab separated; UTF-8 (with or without BOM), Windows-1251 or Latin-1.
- **XLSX**: first sheet.
- **JSON**: an array of objects, an object wrapping the array (`{"events": [...]}`), or JSON Lines.

## Timestamps

- ISO 8601 strings are recommended: `2026-07-01 10:23:45` or `2026-07-01T10:23:45Z`.
- Values with a time zone are converted to UTC; values without a time zone are kept as-is (they should all share one time zone).
- Numbers are interpreted as Unix epoch **seconds**, or **milliseconds** when larger than 10¹¹.
- Unparseable values are counted as *invalid timestamps* and the row is removed.

## Cleaning rules

| Rule | Action | Reported as |
|---|---|---|
| `user_id`, `timestamp` or `event_name` empty | row removed | Rows missing required values |
| timestamp present but unparseable (and no other required value missing) | row removed | Invalid timestamps |
| row identical to an earlier row | removed (first kept) | Exact duplicate rows |
| `event_id` reused by a different row | removed (first kept) | Duplicate event IDs |
| no `event_id`: same user + timestamp + event (+ session, product, page when present) | removed (first kept) | Duplicate event IDs |
| `revenue` not numeric | value set to empty | Non-numeric revenue values |
| timestamp before 1990 or in the future | kept, flagged | Suspicious timestamps |
| user in more than one experiment group | kept, flagged; excluded from A/B analysis | Users in more than one experiment group |
| IDs stored as `123.0` (Excel) | converted to `123` | — |

The two removal reasons are mutually exclusive, so *rows removed* = missing + invalid + duplicates.

After cleaning, events are sorted by `timestamp` and then by their original file row (`_row`), which is the deterministic tie-breaker for identical timestamps.

## Example

```csv
event_id,user_id,timestamp,event_name,session_id,device_type,country,traffic_source,experiment_group,revenue
e1,u1,2026-07-01 10:00:00,visit,s1,mobile,Northland,paid_ads,A,
e2,u1,2026-07-01 10:01:10,product_view,s1,mobile,Northland,paid_ads,A,
e3,u1,2026-07-01 10:04:00,purchase,s1,mobile,Northland,paid_ads,A,49.90
```

An empty template with every column: [`data/templates/event_template.csv`](../data/templates/event_template.csv).

## Included datasets (synthetic)

| File | Description |
|---|---|
| `data/sample/demo_ecommerce.csv` | 8,000 fictional users, 44,997 raw rows, 2026-07-01 – 2026-09-29, with injected data-quality issues |
| `data/sample/demo_education.csv` | 8,500 fictional users, 32,267 raw rows, online-learning events |
| `data/sample/hand_verifiable_funnel.csv` | 10 users / 40 events with hand-computed expected results (see TEST_REPORT.md) |

See also [`data/sample/README.md`](../data/sample/README.md). Files exported from the app while a demo dataset is active are named `SYNTHETIC_demo_*`.

Countries (`Northland`, `Southmere`, `Eastvale`, `Westoria`, `Centralia`), users and products are fictional.
