"""Generate the synthetic demonstration datasets and the empty data template.

Usage (from the project root):
    python scripts/generate_demo_data.py

Outputs:
    data/sample/demo_ecommerce.csv   – synthetic e-commerce events
    data/sample/demo_education.csv   – synthetic online-learning events
    data/templates/event_template.csv – empty template with the full schema
All generated data is SYNTHETIC and uses a fixed random seed (reproducible).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.data_loader import SAMPLE_DIR, TEMPLATE_DIR, empty_template  # noqa: E402
from core.demo_data import generate_ecommerce_demo, generate_education_demo  # noqa: E402


def main() -> None:
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    for name, generator in (("demo_ecommerce.csv", generate_ecommerce_demo),
                            ("demo_education.csv", generate_education_demo)):
        df = generator()
        path = SAMPLE_DIR / name
        df.to_csv(path, index=False)
        print(f"{path.relative_to(ROOT)}: {len(df):,} rows, {df['user_id'].nunique():,} users "
              f"(SYNTHETIC demonstration data)")
    template_path = TEMPLATE_DIR / "event_template.csv"
    empty_template().to_csv(template_path, index=False)
    print(f"{template_path.relative_to(ROOT)}: empty template")


if __name__ == "__main__":
    main()
