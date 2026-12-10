"""Validation and cleaning of event data.

``validate_and_clean`` takes a DataFrame that already uses schema column names
(see ``data_loader.apply_column_mapping``) and returns a cleaned DataFrame plus
a :class:`ValidationReport` describing everything that was detected or removed.

Cleaning rules (documented in docs/DATA_SCHEMA.md):

* Rows missing ``user_id``, ``timestamp`` or ``event_name`` are removed.
* Timestamps that cannot be parsed are counted as invalid and removed.
* Exact duplicate rows are removed (first occurrence kept).
* If ``event_id`` exists, rows that reuse an already seen ``event_id`` are
  removed (first occurrence kept). Otherwise rows with identical
  user/timestamp/event/session are treated as duplicates.
* Optional columns are never filled in: missing values stay missing.
* Events are sorted by timestamp; the original file row (``_row``) is kept as a
  deterministic tie-breaker for identical timestamps.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from core.schema import OPTIONAL_COLUMNS, REQUIRED_COLUMNS, ROW_ORDER_COLUMN

CATEGORICAL_COLUMNS = ["session_id", "device_type", "country", "traffic_source", "experiment_group",
                       "product_id", "page_url", "error_code", "event_id"]


@dataclass
class ValidationIssue:
    severity: str  # "error", "warning" or "info"
    code: str  # stable identifier, also the translation key suffix
    count: int = 0
    detail: str = ""


@dataclass
class ValidationReport:
    input_rows: int = 0
    input_columns: int = 0
    output_rows: int = 0
    missing_required_columns: list[str] = field(default_factory=list)
    present_optional_columns: list[str] = field(default_factory=list)
    missing_values: dict[str, int] = field(default_factory=dict)
    rows_missing_required_values: int = 0
    invalid_timestamps: int = 0
    exact_duplicate_rows: int = 0
    duplicate_event_ids: int = 0
    non_numeric_revenue: int = 0
    suspicious_timestamps: int = 0
    users_in_multiple_experiment_groups: int = 0
    min_timestamp: pd.Timestamp | None = None
    max_timestamp: pd.Timestamp | None = None
    n_users: int = 0
    n_event_types: int = 0
    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def is_usable(self) -> bool:
        """True when the cleaned data can be analysed."""
        return not self.missing_required_columns and self.output_rows > 0

    @property
    def removed_rows(self) -> int:
        return self.input_rows - self.output_rows


def _clean_identifier(series: pd.Series) -> pd.Series:
    """Convert IDs to strings; integer-valued floats (Excel) become '123' not '123.0'."""
    if pd.api.types.is_float_dtype(series):
        non_null = series.dropna()
        if len(non_null) and np.all(np.mod(non_null, 1) == 0):
            series = series.astype("Int64")
    out = series.astype("string").str.strip()
    return out.mask(out == "", pd.NA)


def parse_timestamps(series: pd.Series) -> pd.Series:
    """Parse timestamps to timezone-naive UTC ``datetime64[ns]``.

    * Numeric values are interpreted as Unix epoch seconds (or milliseconds when
      larger than 1e11).
    * Strings are parsed with pandas' mixed-format parser.
    * Timezone-aware values are converted to UTC; naive values are kept as-is
      (assumed to share one consistent time zone).
    Unparseable values become ``NaT``.
    """
    if pd.api.types.is_datetime64_any_dtype(series):
        parsed = series
        if getattr(parsed.dt, "tz", None) is not None:
            parsed = parsed.dt.tz_convert("UTC").dt.tz_localize(None)
        return parsed.astype("datetime64[ns]")

    numeric = pd.to_numeric(series, errors="coerce")
    if series.notna().any() and numeric.notna().sum() == series.notna().sum():
        unit = "ms" if numeric.abs().max() > 1e11 else "s"
        return pd.to_datetime(numeric, unit=unit, errors="coerce").astype("datetime64[ns]")

    text = series.astype("string").str.strip()
    parsed = pd.to_datetime(text, errors="coerce", format="mixed", utc=True)
    return parsed.dt.tz_localize(None).astype("datetime64[ns]")


def validate_and_clean(df: pd.DataFrame, now: pd.Timestamp | None = None) -> tuple[pd.DataFrame, ValidationReport]:
    """Validate an event table and return ``(clean_events, report)``."""
    report = ValidationReport(input_rows=len(df), input_columns=len(df.columns))
    report.missing_required_columns = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    report.present_optional_columns = [c for c in OPTIONAL_COLUMNS if c in df.columns]

    if report.missing_required_columns:
        report.issues.append(ValidationIssue("error", "missing_required_columns",
                                             len(report.missing_required_columns),
                                             ", ".join(report.missing_required_columns)))
        return df.iloc[0:0].copy(), report

    work = df.copy()
    work[ROW_ORDER_COLUMN] = np.arange(len(work), dtype=np.int64)

    # Normalise text-like columns so that blanks count as missing.
    work["user_id"] = _clean_identifier(work["user_id"])
    work["event_name"] = work["event_name"].astype("string").str.strip()
    work["event_name"] = work["event_name"].mask(work["event_name"] == "", pd.NA)
    for col in CATEGORICAL_COLUMNS:
        if col in work.columns:
            work[col] = _clean_identifier(work[col])

    report.missing_values = {c: int(work[c].isna().sum()) for c in df.columns if c in work.columns}

    # Timestamps: count values that are present but cannot be parsed.
    raw_ts = work["timestamp"]
    raw_present = raw_ts.notna() & (raw_ts.astype("string").str.strip() != "")
    parsed = parse_timestamps(raw_ts)
    work["timestamp"] = parsed

    # The two removal reasons are mutually exclusive, so the counts add up:
    # a row missing any required value is "missing"; otherwise an unparseable
    # timestamp makes it "invalid".
    missing_required_mask = work["user_id"].isna() | work["event_name"].isna() | (~raw_present)
    invalid_mask = ~missing_required_mask & parsed.isna()
    report.invalid_timestamps = int(invalid_mask.sum())
    report.rows_missing_required_values = int(missing_required_mask.sum())
    work = work[~missing_required_mask & ~invalid_mask]

    # Exact duplicate rows (all original columns identical).
    original_cols = [c for c in df.columns if c in work.columns]
    exact_dup = work.duplicated(subset=original_cols, keep="first")
    report.exact_duplicate_rows = int(exact_dup.sum())
    work = work[~exact_dup]

    # Duplicate event identifiers (or duplicate logical events when no ID exists).
    if "event_id" in work.columns and work["event_id"].notna().any():
        has_id = work["event_id"].notna()
        dup_id = has_id & work.duplicated(subset=["event_id"], keep="first")
    else:
        # Without IDs, a duplicate is the same action by the same user at the same time on the
        # same object. Product/page are part of the key: e.g. a multi-item order logs one
        # purchase per product with the same timestamp, and those are distinct events.
        key = ["user_id", "timestamp", "event_name"] + [c for c in ("session_id", "product_id", "page_url")
                                                        if c in work.columns]
        dup_id = work.duplicated(subset=key, keep="first")
    report.duplicate_event_ids = int(dup_id.sum())
    work = work[~dup_id]

    if "revenue" in work.columns:
        rev_present = work["revenue"].notna() & (work["revenue"].astype("string").str.strip() != "")
        numeric = pd.to_numeric(work["revenue"], errors="coerce")
        report.non_numeric_revenue = int((rev_present & numeric.isna()).sum())
        work["revenue"] = numeric

    now = now or pd.Timestamp.now(tz="UTC").tz_localize(None)
    suspicious = (work["timestamp"] < pd.Timestamp("1990-01-01")) | (work["timestamp"] > now + pd.Timedelta(days=1))
    report.suspicious_timestamps = int(suspicious.sum())

    if "experiment_group" in work.columns:
        groups_per_user = work.dropna(subset=["experiment_group"]).groupby("user_id")["experiment_group"].nunique()
        report.users_in_multiple_experiment_groups = int((groups_per_user > 1).sum())

    work = work.sort_values(["timestamp", ROW_ORDER_COLUMN], kind="mergesort").reset_index(drop=True)
    work["event_name"] = work["event_name"].astype(str)
    work["user_id"] = work["user_id"].astype(str)

    report.output_rows = len(work)
    if len(work):
        report.min_timestamp = work["timestamp"].min()
        report.max_timestamp = work["timestamp"].max()
        report.n_users = int(work["user_id"].nunique())
        report.n_event_types = int(work["event_name"].nunique())

    _collect_issues(report)
    return work, report


def _collect_issues(report: ValidationReport) -> None:
    def add(severity: str, code: str, count: int) -> None:
        if count:
            report.issues.append(ValidationIssue(severity, code, count))

    add("warning", "rows_missing_required_values", report.rows_missing_required_values)
    add("warning", "invalid_timestamps", report.invalid_timestamps)
    add("info", "exact_duplicate_rows", report.exact_duplicate_rows)
    add("warning", "duplicate_event_ids", report.duplicate_event_ids)
    add("warning", "non_numeric_revenue", report.non_numeric_revenue)
    add("warning", "suspicious_timestamps", report.suspicious_timestamps)
    add("warning", "users_in_multiple_experiment_groups", report.users_in_multiple_experiment_groups)
    for col, n_missing in report.missing_values.items():
        if col in OPTIONAL_COLUMNS and n_missing:
            report.issues.append(ValidationIssue("info", "optional_missing_values", n_missing, col))
    if report.output_rows == 0:
        report.issues.append(ValidationIssue("error", "no_valid_rows", 0))


def column_type_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Per-column profile: detected type, missing values, distinct values, example."""
    rows = []
    for col in df.columns:
        series = df[col]
        non_null = series.dropna()
        rows.append({
            "column": col,
            "dtype": str(series.dtype),
            "missing": int(series.isna().sum()),
            "missing_pct": float(series.isna().mean()) if len(series) else 0.0,
            "distinct": int(non_null.nunique()),
            "example": str(non_null.iloc[0]) if len(non_null) else "",
        })
    return pd.DataFrame(rows)
