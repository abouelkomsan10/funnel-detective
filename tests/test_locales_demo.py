"""Translation completeness and demo-data properties."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from core.demo_data import generate_ecommerce_demo, generate_education_demo
from core.insights import TOPIC_KEYWORDS
from core.segmentation import available_dimensions

ROOT = Path(__file__).resolve().parent.parent
EN = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))
RU = json.loads((ROOT / "locales" / "ru.json").read_text(encoding="utf-8"))
KEY_PATTERN = re.compile(r"""\b(?:tr|t|_tl)\(\s*["']([a-z_]+(?:\.[A-Za-z0-9_]+)+)["']""")


def code_files() -> list[Path]:
    return [ROOT / "app.py", *(ROOT / "app_pages").glob("*.py"), *(ROOT / "components").glob("*.py"),
            *(ROOT / "core").glob("*.py")]


def test_all_static_keys_exist():
    missing = set()
    for path in code_files():
        for key in KEY_PATTERN.findall(path.read_text(encoding="utf-8")):
            if key not in EN:
                missing.add(f"{path.name}: {key}")
    assert not missing, sorted(missing)


def test_russian_has_same_keys_and_types():
    assert set(EN) == set(RU), sorted(set(EN) ^ set(RU))
    for key in EN:
        assert type(EN[key]) is type(RU[key]), key


def test_placeholders_match_between_languages():
    field = re.compile(r"\{(\w+)\}")
    for key, value in EN.items():
        if isinstance(value, str):
            assert set(field.findall(value)) == set(field.findall(RU[key])), key


def test_dynamic_key_families_exist():
    topics = [t for t, _ in TOPIC_KEYWORDS] + ["generic", "mobile", "source", "segment"]
    for topic in topics:
        assert f"expl.{topic}" in EN and f"invest.{topic}" in EN, topic
    families = {
        "source": ["demo_ecommerce", "demo_education", "upload"],
        "dim": ["device_type", "traffic_source", "country", "experiment_group", "user_type"],
        "priority": ["high", "medium", "low"], "sample": ["ok", "small", "insufficient"],
        "unit": ["minutes", "hours", "days"], "entity": ["user", "session"], "freq": ["W", "D"],
        "template": ["ecommerce", "saas", "education", "custom"], "ret.mode": ["exact", "rolling"],
        "ret.def": ["exact", "rolling"], "ab.method": ["auto", "z_test", "fisher_exact"],
        "ab.effect": ["absolute", "relative"], "rep.ab": ["auto", "saved", "none"],
        "ab.warn": ["small_expected_counts", "small_sample", "few_conversions"],
        "ab.error": ["not_integer", "negative", "empty_group", "conversions_exceed_users", "bad_alpha",
                     "bad_baseline", "bad_effect", "no_group_column"],
        "kpi": ["total_users", "total_events", "active_users", "returning_rate", "conversions",
                "overall_conversion", "avg_time", "bottleneck"],
    }
    for prefix, names in families.items():
        for name in names:
            assert f"{prefix}.{name}" in EN, f"{prefix}.{name}"
    for name in families["kpi"]:
        assert f"def.{name}" in EN


def test_demo_data_is_deterministic_and_large_enough():
    first = generate_ecommerce_demo(n_users=300)
    second = generate_ecommerce_demo(n_users=300)
    pd.testing.assert_frame_equal(first, second)
    for df in (pd.read_csv(ROOT / "data" / "sample" / "demo_ecommerce.csv"),
               pd.read_csv(ROOT / "data" / "sample" / "demo_education.csv")):
        assert len(df) >= 30_000
        assert 5_000 <= df["user_id"].nunique() <= 10_000
        ts = pd.to_datetime(df["timestamp"], errors="coerce")
        assert (ts.max() - ts.min()).days >= 60
        assert set(df["experiment_group"].dropna()) == {"A", "B"}
        assert df["traffic_source"].nunique() >= 3 and df["device_type"].nunique() >= 3
        assert df["country"].nunique() >= 3


def test_education_demo_contains_funnel_events():
    df = generate_education_demo(n_users=400)
    names = set(df["event_name"])
    assert {"landing_page", "registration", "activation", "first_lesson", "lesson_completed",
            "return_visit", "subscription"} <= names
    assert "user_type" in available_dimensions(df.assign(timestamp=pd.to_datetime(df["timestamp"], errors="coerce")))


def test_demo_exports_are_labelled_synthetic():
    from components.state import Dataset, export_name
    from core.validation import ValidationReport
    demo = Dataset(key="demo", source="demo_ecommerce", name="Demo", events=pd.DataFrame(),
                   report=ValidationReport(), is_synthetic=True)
    upload = Dataset(key="u", source="upload", name="mine.csv", events=pd.DataFrame(),
                     report=ValidationReport(), is_synthetic=False)
    assert export_name(demo, "funnel_stages.csv") == "SYNTHETIC_demo_funnel_stages.csv"
    assert export_name(upload, "funnel_stages.csv") == "funnel_stages.csv"
