"""Minimal translation helper.

Translations live in ``locales/<lang>.json`` as flat ``key -> text`` maps.
Missing keys fall back to English, then to the key itself, so a missing
translation never breaks the application.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

LOCALES_DIR = Path(__file__).resolve().parent.parent / "locales"
SUPPORTED_LANGUAGES: dict[str, str] = {"en": "English", "ru": "Русский"}
DEFAULT_LANGUAGE = "en"


@lru_cache(maxsize=None)
def load_locale(lang: str) -> dict[str, str]:
    """Load a locale file, returning an empty dict when it does not exist."""
    path = LOCALES_DIR / f"{lang}.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def t(key: str, lang: str = DEFAULT_LANGUAGE, **params: object) -> str:
    """Translate ``key`` into ``lang`` and format it with ``params``."""
    text = load_locale(lang).get(key)
    if text is None:
        text = load_locale(DEFAULT_LANGUAGE).get(key, key)
    if params:
        try:
            return text.format(**params)
        except (KeyError, IndexError, ValueError):
            return text
    return text
