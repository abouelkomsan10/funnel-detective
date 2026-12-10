"""Loading files, column mapping and validation/cleaning."""

from __future__ import annotations

import io
import json

import pandas as pd
import pytest

from core.data_loader import (DataLoadError, apply_column_mapping, load_event_file, missing_required_fields,
                              suggest_column_mapping)
from core.validation import parse_timestamps, validate_and_clean

CSV = "user_id,timestamp,event_name\nu1,2026-01-01 10:00:00,visit\nu1,2026-01-01 10:05:00,purchase\n"


def test_load_csv_bytes():
    df = load_event_file(CSV.encode(), "events.csv")
    assert list(df.columns) == ["user_id", "timestamp", "event_name"]
    assert len(df) == 2


def test_load_semicolon_csv_and_cp1251():
    text = "user_id;timestamp;event_name\nпользователь;2026-01-01 10:00:00;визит\n"
    df = load_event_file(text.encode("cp1251"), "ru.csv")
    assert df.iloc[0]["user_id"] == "пользователь"
    assert df.iloc[0]["event_name"] == "визит"


def test_load_json_array_wrapper_and_lines():
    records = [{"user_id": "u1", "timestamp": "2026-01-01T10:00:00Z", "event_name": "visit"}]
    assert len(load_event_file(json.dumps(records).encode(), "a.json")) == 1
    assert len(load_event_file(json.dumps({"events": records}).encode(), "b.json")) == 1
    lines = "\n".join(json.dumps(r) for r in records * 3)
    assert len(load_event_file(lines.encode(), "c.json")) == 3


def test_load_xlsx_roundtrip():
    buffer = io.BytesIO()
    pd.DataFrame({"user_id": [1, 2], "timestamp": ["2026-01-01", "2026-01-02"], "event_name": ["a", "b"]}).to_excel(
        buffer, index=False)
    df = load_event_file(buffer.getvalue(), "data.xlsx")
    assert len(df) == 2


def test_unsupported_and_empty_files():
    with pytest.raises(DataLoadError):
        load_event_file(b"x", "data.txt")
    with pytest.raises(DataLoadError):
        load_event_file(b"", "data.csv")


def test_column_mapping_suggestion_and_application():
    columns = ["UserID", "Event Time", "Action", "Device", "utm_source", "Variant"]
    mapping = suggest_column_mapping(columns)
    assert mapping["user_id"] == "UserID"
    assert mapping["timestamp"] == "Event Time"
    assert mapping["event_name"] == "Action"
    assert mapping["device_type"] == "Device"
    assert mapping["traffic_source"] == "utm_source"
    assert mapping["experiment_group"] == "Variant"
    assert missing_required_fields(mapping) == []
    other = suggest_column_mapping(["Customer", "When", "Action"])
    assert (other["user_id"], other["timestamp"], other["event_name"]) == ("Customer", "When", "Action")
    raw = pd.DataFrame([[1, "2026-01-01", "visit", "mobile", "ads", "A"]], columns=columns)
    mapped = apply_column_mapping(raw, mapping)
    assert "user_id" in mapped and "session_id" not in mapped  # unmapped optional fields are not invented


def test_required_columns_validation():
    df = pd.DataFrame({"user_id": ["u1"], "event_name": ["visit"]})
    events, report = validate_and_clean(df)
    assert report.missing_required_columns == ["timestamp"]
    assert not report.is_usable
    assert events.empty


def test_invalid_timestamps_counted_and_removed():
    df = pd.DataFrame({"user_id": ["u1", "u2", "u3", "u4"],
                       "timestamp": ["2026-01-01 10:00", "not a date", "2026-13-45", None],
                       "event_name": ["visit"] * 4})
    events, report = validate_and_clean(df)
    assert report.invalid_timestamps == 2
    assert report.rows_missing_required_values == 1  # missing timestamp is "missing", not "invalid"
    assert len(events) == 1


def test_removal_reasons_add_up():
    df = pd.DataFrame({"user_id": [None, "u2", "u3"], "timestamp": ["bad", "bad", "2026-01-01"],
                       "event_name": ["a", "a", "a"]})
    events, report = validate_and_clean(df)
    assert report.rows_missing_required_values == 1  # u-less row is not also "invalid"
    assert report.invalid_timestamps == 1
    assert report.removed_rows == report.rows_missing_required_values + report.invalid_timestamps


def test_missing_required_values_removed():
    df = pd.DataFrame({"user_id": ["u1", "", None], "timestamp": ["2026-01-01"] * 3,
                       "event_name": ["visit", "visit", "visit"]})
    events, report = validate_and_clean(df)
    assert report.rows_missing_required_values == 2
    assert len(events) == 1


def test_duplicate_handling_with_event_id():
    df = pd.DataFrame({
        "event_id": ["e1", "e1", "e2", "e2"],
        "user_id": ["u1", "u1", "u1", "u1"],
        "timestamp": ["2026-01-01 10:00", "2026-01-01 10:00", "2026-01-01 11:00", "2026-01-01 11:30"],
        "event_name": ["visit", "visit", "purchase", "purchase"],
    })
    events, report = validate_and_clean(df)
    assert report.exact_duplicate_rows == 1  # row 2 is identical to row 1
    assert report.duplicate_event_ids == 1  # row 4 reuses id e2 with a different time
    assert len(events) == 2


def test_duplicate_handling_without_event_id():
    df = pd.DataFrame({"user_id": ["u1", "u1", "u1"],
                       "timestamp": ["2026-01-01 10:00", "2026-01-01 10:00", "2026-01-01 10:01"],
                       "event_name": ["visit", "visit", "visit"]})
    events, report = validate_and_clean(df)
    assert report.exact_duplicate_rows == 1
    assert len(events) == 2


def test_multi_item_purchase_is_not_a_duplicate():
    # Found with the real Retailrocket data: one order logs a purchase per item at the same millisecond.
    df = pd.DataFrame({"user_id": ["u1", "u1", "u1"],
                       "timestamp": ["2015-07-25 05:57:12.529"] * 3,
                       "event_name": ["purchase"] * 3,
                       "product_id": ["item_1", "item_2", "item_2"]})
    events, report = validate_and_clean(df)
    assert len(events) == 2  # item_1 and item_2 kept; the repeated item_2 row is an exact duplicate
    assert report.exact_duplicate_rows == 1 and report.duplicate_event_ids == 0


def test_optional_values_not_invented_and_types():
    df = pd.DataFrame({"user_id": [1.0, 2.0], "timestamp": ["2026-01-01", "2026-01-02"], "event_name": ["a", "b"],
                       "device_type": ["mobile", None], "revenue": ["10.5", "abc"]})
    events, report = validate_and_clean(df)
    assert events["user_id"].tolist() == ["1", "2"]  # Excel-style floats become clean IDs
    assert events["device_type"].isna().sum() == 1
    assert report.non_numeric_revenue == 1
    assert events["revenue"].iloc[0] == 10.5


def test_timestamp_parsing_variants():
    epoch = parse_timestamps(pd.Series([1767261600, 1767265200]))
    assert epoch.iloc[0] == pd.Timestamp("2026-01-01 10:00:00")
    epoch_ms = parse_timestamps(pd.Series([1767261600000]))
    assert epoch_ms.iloc[0] == pd.Timestamp("2026-01-01 10:00:00")
    tz = parse_timestamps(pd.Series(["2026-01-01T12:00:00+02:00", "2026-01-01T10:00:00Z"]))
    assert tz.iloc[0] == tz.iloc[1] == pd.Timestamp("2026-01-01 10:00:00")


def test_events_sorted_with_row_tiebreak():
    df = pd.DataFrame({"user_id": ["u1", "u1", "u1"],
                       "timestamp": ["2026-01-01 10:05", "2026-01-01 10:00", "2026-01-01 10:00"],
                       "event_name": ["c", "a", "b"]})
    events, _ = validate_and_clean(df)
    assert events["event_name"].tolist() == ["a", "b", "c"]
    assert events["_row"].tolist() == [1, 2, 0]


def test_multiple_experiment_groups_detected():
    df = pd.DataFrame({"user_id": ["u1", "u1", "u2"], "timestamp": ["2026-01-01"] * 3,
                       "event_name": ["a", "b", "a"], "experiment_group": ["A", "B", "A"]})
    _, report = validate_and_clean(df)
    assert report.users_in_multiple_experiment_groups == 1


def test_demo_dataset_quality_issues_detected(demo_ecommerce):
    events, report = demo_ecommerce
    assert report.invalid_timestamps > 0
    assert report.exact_duplicate_rows == 40
    assert report.output_rows == len(events)
    assert events["event_id"].is_unique
