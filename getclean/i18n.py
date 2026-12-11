"""Interface language. Source strings are Russian; English comes from getclean/locale_en.py.

The language is chosen once at startup (see app.main) and applies to everything created after that.
"""
from __future__ import annotations

LANGUAGES = {"system": "Как в Windows · System", "en": "English", "ru": "Русский"}
DEFAULT_LANGUAGE = "system"

_language = "ru"


def normalize_language(value) -> str:
    return value if value in LANGUAGES else DEFAULT_LANGUAGE


def system_language() -> str:
    """Russian for a Russian Windows display language, English otherwise."""
    try:
        from PySide6.QtCore import QLocale
        languages = QLocale.system().uiLanguages() or [QLocale.system().name()]
    except Exception:  # Qt is always present in the app; stay safe in tools.
        languages = []
    first = (languages[0] if languages else "").replace("_", "-").casefold()
    return "ru" if first.split("-")[0] == "ru" else "en"


def resolve(setting) -> str:
    setting = normalize_language(setting)
    return system_language() if setting == "system" else setting


def set_language(code: str):
    global _language
    _language = "en" if code == "en" else "ru"


def language() -> str:
    return _language


def tr(text: str, *args, **values) -> str:
    """Translate a Russian source string and fill in {0}/{name} placeholders."""
    if _language == "en":
        from .locale_en import EN
        text = EN.get(text, text)
    return text.format(*args, **values) if args or values else text
