"""Loading event files (CSV, XLSX, JSON) and mapping user columns onto the
Funnel Detective event schema.

All processing happens locally in memory; nothing is sent to external services.
"""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import BinaryIO

import pandas as pd

from core.schema import ALL_SCHEMA_COLUMNS, COLUMN_SYNONYMS, REQUIRED_COLUMNS

SUPPORTED_EXTENSIONS = (".csv", ".xlsx", ".json")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DIR = PROJECT_ROOT / "data" / "sample"
TEMPLATE_DIR = PROJECT_ROOT / "data" / "templates"


class DataLoadError(ValueError):
    """Raised when a file cannot be parsed into a table of events."""


def _read_csv_bytes(raw: bytes) -> pd.DataFrame:
    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "cp1251", "latin-1"):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        # Fast path: comma-separated (C parser). If that yields a single column,
        # let pandas sniff the delimiter (semicolon, tab...) with the Python engine.
        try:
            df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=True)
            if len(df.columns) > 1:
                return df
        except Exception as exc:  # noqa: BLE001 - try the sniffing parser below
            last_error = exc
        try:
            df = pd.read_csv(io.StringIO(text), sep=None, engine="python", dtype=str, keep_default_na=True)
        except Exception as exc:  # noqa: BLE001 - surface a friendly error below
            last_error = exc
            continue
        return df
    raise DataLoadError(f"Could not parse CSV file: {last_error}")


def _read_json_bytes(raw: bytes) -> pd.DataFrame:
    text = raw.decode("utf-8-sig")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        # Fall back to JSON Lines (one object per line).
        try:
            return pd.read_json(io.StringIO(text), lines=True, dtype=False)
        except ValueError as exc:
            raise DataLoadError(f"Could not parse JSON file: {exc}") from exc
    if isinstance(payload, dict):
        # Accept {"events": [...]} or {"data": [...]} wrappers, or a column-oriented dict.
        for key in ("events", "data", "records", "rows"):
            if isinstance(payload.get(key), list):
                payload = payload[key]
                break
        else:
            try:
                return pd.DataFrame(payload)
            except ValueError as exc:
                raise DataLoadError(f"Unsupported JSON structure: {exc}") from exc
    if not isinstance(payload, list):
        raise DataLoadError("JSON file must contain a list of event objects.")
    return pd.json_normalize(payload)


def load_event_file(source: str | Path | BinaryIO | bytes, filename: str | None = None) -> pd.DataFrame:
    """Read a CSV, XLSX or JSON file into a DataFrame without altering values.

    ``source`` may be a path, raw bytes or a file-like object (e.g. a Streamlit
    ``UploadedFile``). ``filename`` is used to detect the format when ``source``
    is not a path.
    """
    if isinstance(source, (str, Path)):
        path = Path(source)
        filename = filename or path.name
        raw = path.read_bytes()
    elif isinstance(source, bytes):
        raw = source
    else:
        raw = source.read()
        filename = filename or getattr(source, "name", None)
    if not filename:
        raise DataLoadError("A file name is required to detect the file format.")

    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise DataLoadError(f"Unsupported file type '{extension}'. Use CSV, XLSX or JSON.")
    if not raw:
        raise DataLoadError("The file is empty.")

    if extension == ".csv":
        df = _read_csv_bytes(raw)
    elif extension == ".xlsx":
        try:
            df = pd.read_excel(io.BytesIO(raw), engine="openpyxl")
        except Exception as exc:  # noqa: BLE001
            raise DataLoadError(f"Could not read Excel file: {exc}") from exc
    else:
        df = _read_json_bytes(raw)

    if df.empty and len(df.columns) == 0:
        raise DataLoadError("No columns were found in the file.")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _normalise(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def suggest_column_mapping(columns: list[str]) -> dict[str, str | None]:
    """Suggest which uploaded column corresponds to each schema field.

    Returns ``{schema_field: uploaded_column_or_None}``. Each uploaded column is
    used at most once; exact matches win over synonyms.
    """
    normalised = {_normalise(c): c for c in columns}
    used: set[str] = set()
    mapping: dict[str, str | None] = {}
    for field in ALL_SCHEMA_COLUMNS:
        match = None
        for synonym in COLUMN_SYNONYMS.get(field, [field]):
            candidate = normalised.get(_normalise(synonym))
            if candidate is not None and candidate not in used:
                match = candidate
                break
        mapping[field] = match
        if match is not None:
            used.add(match)
    return mapping


def apply_column_mapping(df: pd.DataFrame, mapping: dict[str, str | None]) -> pd.DataFrame:
    """Return a new DataFrame whose columns follow the schema names.

    Only mapped schema fields are kept; unmapped optional fields are simply
    absent (they are never invented).
    """
    selected: dict[str, pd.Series] = {}
    for field, column in mapping.items():
        if column is None or column == "":
            continue
        if column not in df.columns:
            raise DataLoadError(f"Mapped column '{column}' does not exist in the file.")
        selected[field] = df[column]
    return pd.DataFrame(selected)


def missing_required_fields(mapping: dict[str, str | None]) -> list[str]:
    return [field for field in REQUIRED_COLUMNS if not mapping.get(field)]


def empty_template() -> pd.DataFrame:
    """An empty DataFrame with the full recommended + optional schema."""
    return pd.DataFrame(columns=ALL_SCHEMA_COLUMNS)
