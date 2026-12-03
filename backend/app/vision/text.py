"""Normalización de texto compartida por leyenda y clase de vehículo."""

from __future__ import annotations

import unicodedata


def normalize_name(value: str) -> str:
    """Mayúsculas sin tildes y solo letras separadas por espacios."""

    decomposed = unicodedata.normalize("NFKD", value)
    without_marks = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )
    cleaned = "".join(char if char.isalpha() else " " for char in without_marks.upper())
    return " ".join(cleaned.split())
