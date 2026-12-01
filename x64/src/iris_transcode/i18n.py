"""Minimal translation layer: Portuguese source strings are the keys, English/Spanish tables translate them.

``tr("Baixar")`` returns the text in the active language (falls back to the Portuguese original).
``tr("{n} itens", n=3)`` formats after translating.
"""

from __future__ import annotations

import locale
import os

LANGUAGES: tuple[tuple[str, str], ...] = (("pt", "Português (Brasil)"), ("en", "English"), ("es", "Español"))

_lang = "pt"


def detect_system_language() -> str:
    """Best guess of the user's language among the supported ones (default: English)."""
    candidates: list[str] = []
    try:
        from PySide6.QtCore import QLocale

        candidates.append(QLocale.system().name())
    except Exception:  # noqa: BLE001
        pass
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(var):
            candidates.append(os.environ[var])
    try:
        candidates.append(locale.getlocale()[0] or "")
    except Exception:  # noqa: BLE001
        pass
    for c in candidates:
        c = (c or "").lower()
        if c.startswith(("pt", "portuguese")):
            return "pt"
        if c.startswith(("es", "spanish")):
            return "es"
        if c.startswith(("en", "english")):
            return "en"
    return "en"


def set_language(code: str) -> str:
    """Activate a language ('' = system). Returns the code actually used."""
    global _lang
    code = (code or "").lower()
    if code not in {k for k, _ in LANGUAGES}:
        code = detect_system_language()
    _lang = code
    return code


def language() -> str:
    """Code of the active language (``pt``, ``en`` or ``es``)."""
    return _lang


def tr(text: str, **kwargs: object) -> str:
    """Translate a Portuguese source string into the active language and fill ``{placeholders}``."""
    if _lang != "pt":
        from .i18n_data import TABLES

        text = TABLES.get(_lang, {}).get(text, text)
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return text
    return text
