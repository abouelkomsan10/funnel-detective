"""Event schema definitions shared by the loader, validator and analysis modules."""

from __future__ import annotations

REQUIRED_COLUMNS: list[str] = ["user_id", "timestamp", "event_name"]

RECOMMENDED_COLUMNS: list[str] = [
    "event_id",
    "user_id",
    "timestamp",
    "event_name",
    "session_id",
    "device_type",
    "country",
    "traffic_source",
    "experiment_group",
]

OPTIONAL_COLUMNS: list[str] = [
    "event_id",
    "session_id",
    "device_type",
    "country",
    "traffic_source",
    "experiment_group",
    "product_id",
    "page_url",
    "revenue",
    "error_code",
]

ALL_SCHEMA_COLUMNS: list[str] = REQUIRED_COLUMNS + [c for c in OPTIONAL_COLUMNS if c not in REQUIRED_COLUMNS]

# Columns that can be used to split users into segments.
SEGMENT_COLUMNS: list[str] = ["device_type", "country", "traffic_source", "experiment_group"]

# Internal helper column: original row position in the uploaded file.
# Used as the deterministic tie-breaker for events with identical timestamps.
ROW_ORDER_COLUMN = "_row"

# Synonyms used to auto-suggest a column mapping for uploaded files.
COLUMN_SYNONYMS: dict[str, list[str]] = {
    "event_id": ["event_id", "eventid", "id", "event_uuid", "uuid", "insert_id"],
    "user_id": ["user_id", "userid", "user", "uid", "customer_id", "client_id", "visitor_id", "distinct_id", "account_id",
                "customer", "client", "member", "visitor"],
    "timestamp": ["timestamp", "time", "datetime", "event_time", "event_timestamp", "ts", "date", "created_at", "event_date",
                  "when", "occurred_at", "logged_at"],
    "event_name": ["event_name", "event", "eventname", "event_type", "action", "name", "event_action"],
    "session_id": ["session_id", "sessionid", "session", "visit_id"],
    "device_type": ["device_type", "device", "devicecategory", "device_category", "platform"],
    "country": ["country", "country_code", "geo", "region"],
    "traffic_source": ["traffic_source", "source", "utm_source", "channel", "acquisition_channel", "referrer"],
    "experiment_group": ["experiment_group", "variant", "group", "ab_group", "test_group", "experiment_variant"],
    "product_id": ["product_id", "productid", "sku", "item_id"],
    "page_url": ["page_url", "url", "page", "path", "page_path"],
    "revenue": ["revenue", "amount", "price", "value", "order_value"],
    "error_code": ["error_code", "error", "errorcode", "error_type"],
}
