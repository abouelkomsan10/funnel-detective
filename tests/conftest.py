"""Shared pytest fixtures."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.data_loader import SAMPLE_DIR, apply_column_mapping, load_event_file, suggest_column_mapping  # noqa: E402
from core.validation import validate_and_clean  # noqa: E402

ECOMMERCE = ["visit", "product_view", "add_to_cart", "checkout", "purchase"]


def make_events(rows: list[tuple], columns: tuple[str, ...] = ("user_id", "timestamp", "event_name")) -> pd.DataFrame:
    """Build a cleaned event table from (user, timestamp, event, ...) tuples."""
    df = pd.DataFrame(rows, columns=list(columns))
    events, report = validate_and_clean(df)
    assert report.is_usable
    return events


@pytest.fixture(scope="session")
def hand_events() -> pd.DataFrame:
    raw = load_event_file(SAMPLE_DIR / "hand_verifiable_funnel.csv")
    events, report = validate_and_clean(apply_column_mapping(raw, suggest_column_mapping(list(raw.columns))))
    assert report.output_rows == 40
    return events


@pytest.fixture(scope="session")
def demo_ecommerce() -> tuple[pd.DataFrame, object]:
    raw = load_event_file(SAMPLE_DIR / "demo_ecommerce.csv")
    return validate_and_clean(apply_column_mapping(raw, suggest_column_mapping(list(raw.columns))))
