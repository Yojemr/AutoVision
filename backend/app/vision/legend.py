"""Lectura de la leyenda inferior de la placa.

El recorte inferior se procesa aparte del texto principal y con su propia
preparación. Un municipio solo se informa cuando el texto es legible y
corresponde a una localidad reconocida. ``COLOMBIA``, un texto ausente o una
lectura ambigua dejan el municipio sin determinar.
"""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher

from PIL import Image

from .municipalities import (
    CANONICAL_NAMES,
    MUNICIPALITY_INDEX,
    NORMALIZED_NAMES,
)
from .ocr import LEGEND_ALLOWLIST, TextLine, TextRecognizer
from .preprocess import prepare_legend_crop
from .profiles import DEFAULT_MIN_LEGEND_CONFIDENCE
from .text import normalize_name

READ = "read"
UNDETERMINED = "undetermined"
MISSING = "missing"

REASON_COLOMBIA = "leyenda_colombia"
REASON_EMPTY = "sin_texto_inferior"
REASON_SHORT = "recorte_inferior_insuficiente"
REASON_UNKNOWN = "localidad_no_reconocida"
REASON_AMBIGUOUS = "varias_localidades_reconocidas"
REASON_READ = "localidad_reconocida"
REASON_LOW_CONFIDENCE = "leyenda_baja_confianza"

MIN_FUZZY_LENGTH = 5
FUZZY_THRESHOLD = 0.86


@dataclass(frozen=True)
class LegendReading:
    """Texto inferior leído y municipio reconocido, si lo hay."""

    text: str = ""
    municipality: str | None = None
    status: str = MISSING
    confidence: float | None = None
    reason: str = REASON_EMPTY

    def to_dict(self) -> dict[str, object]:
        return {
            "text": self.text,
            "municipality": self.municipality,
            "status": self.status,
            "confidence": self.confidence,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class MunicipalityMatch:
    name: str | None
    status: str
    confidence: float | None
    reason: str


def _tokens(text: str) -> list[str]:
    return normalize_name(text).split()


def _lookup_ngrams(tokens: list[str]) -> MunicipalityMatch | None:
    """Reconoce nombres y alias completos en segmentos consecutivos de la leyenda."""

    matches: set[str] = set()
    start = 0
    while start < len(tokens):
        for end in range(min(start + 5, len(tokens)), start, -1):
            name = MUNICIPALITY_INDEX.get(" ".join(tokens[start:end]))
            if name is not None:
                matches.add(name)
                start = end
                break
        else:
            start += 1

    if len(matches) > 1:
        return MunicipalityMatch(None, UNDETERMINED, None, REASON_AMBIGUOUS)
    if matches:
        return MunicipalityMatch(matches.pop(), READ, 1.0, REASON_READ)
    return None


def _fuzzy_match(text: str) -> MunicipalityMatch | None:
    best_name: str | None = None
    best_ratio = 0.0
    for normalized in NORMALIZED_NAMES:
        if len(normalized) < MIN_FUZZY_LENGTH:
            continue
        ratio = SequenceMatcher(None, text, normalized).ratio()
        if ratio > best_ratio:
            best_ratio, best_name = ratio, normalized
    if best_name is not None and best_ratio >= FUZZY_THRESHOLD:
        return MunicipalityMatch(
            MUNICIPALITY_INDEX[best_name], READ, round(best_ratio, 2), REASON_READ
        )
    return None


def recognize_municipality(raw_text: str) -> MunicipalityMatch:
    """Interpreta el texto inferior sin inventar una localidad."""

    normalized = normalize_name(raw_text)
    if not normalized:
        return MunicipalityMatch(None, MISSING, None, REASON_EMPTY)
    if normalized in {"COLOMBIA", "REPUBLICA DE COLOMBIA"}:
        return MunicipalityMatch(None, UNDETERMINED, None, REASON_COLOMBIA)

    tokens = normalized.split()
    match = _lookup_ngrams(tokens)
    if match is not None:
        return match
    match = _fuzzy_match(normalized)
    if match is not None:
        return match
    return MunicipalityMatch(None, UNDETERMINED, None, REASON_UNKNOWN)


def _join_lines(lines: list[TextLine]) -> tuple[str, float | None]:
    kept = [line for line in lines if line.text.strip()]
    if not kept:
        return "", None
    parts = [" ".join(line.text.split()) for line in kept]
    weights = [max(1, len(line.text.strip())) for line in kept]
    total_weight = sum(weights)
    confidence = (
        sum(
            line.confidence * weight for line, weight in zip(kept, weights, strict=True)
        )
        / total_weight
    )
    return " ".join(parts).strip(), round(float(confidence), 3)


def read_legend(
    recognizer: TextRecognizer,
    plate_crop: Image.Image,
    *,
    fraction: float,
    min_height: int,
    max_height: int | None = None,
    min_confidence: float = DEFAULT_MIN_LEGEND_CONFIDENCE,
) -> LegendReading:
    """Recorta la franja inferior, la lee y clasifica su contenido."""

    strip_height = round(plate_crop.height * fraction)
    if strip_height < 6:
        return LegendReading(status=MISSING, reason=REASON_SHORT)

    prepared = prepare_legend_crop(
        plate_crop,
        fraction=fraction,
        min_height=min_height,
        max_height=max_height,
    )
    lines = recognizer.read(prepared, allowlist=LEGEND_ALLOWLIST, context="legend")
    text, confidence = _join_lines(lines)
    if not text:
        return LegendReading(status=MISSING, reason=REASON_EMPTY)

    match = recognize_municipality(text)
    if match.name is not None and (confidence is None or confidence < min_confidence):
        return LegendReading(
            text=text.upper(),
            status=UNDETERMINED,
            confidence=confidence,
            reason=REASON_LOW_CONFIDENCE,
        )
    return LegendReading(
        text=text.upper(),
        municipality=match.name,
        status=match.status,
        confidence=confidence,
        reason=match.reason,
    )


def known_municipalities() -> tuple[str, ...]:
    """Nombres canónicos admitidos, útil para documentación y pruebas."""

    return CANONICAL_NAMES
