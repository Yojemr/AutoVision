"""Estimación visual del tipo de servicio por el color de la placa.

Reglas del taller:

- Un fondo blanco compatible con el diseño admitido es un indicio de
  servicio público.
- El amarillo es compatible con particular y oficial; por sí solo no los
  distingue, así que el resultado queda indeterminado con esas dos
  alternativas.
- Reflejos, formatos especiales o señales débiles quedan indeterminados.

La estimación es visual. La verificación contra el padrón corresponde a la
consulta de registro y se informa con ``evidence="registry"`` desde allí.
"""

from __future__ import annotations

from dataclasses import dataclass

from .preprocess import BackgroundStats

PUBLICO = "publico"
PARTICULAR = "particular"
OFICIAL = "oficial"
INDETERMINADO = "indeterminado"

MIN_BACKGROUND_FRACTION = 0.30
MAX_GLARE_FRACTION = 0.35
MIN_VALUE = 0.40

REASON_WHITE = "fondo_blanco_compatible_publico"
REASON_YELLOW = "amarillo_compatible_particular_y_oficial"
REASON_GLARE = "reflejo_en_el_recorte"
REASON_DARK = "fondo_oscuro_sin_evidencia"
REASON_WEAK = "evidencia_de_color_insuficiente"
REASON_EMPTY = "sin_pixeles_de_fondo"


@dataclass(frozen=True)
class ServiceEstimate:
    """Resultado de la estimación visual del servicio."""

    value: str = INDETERMINADO
    evidence: str = "none"
    confidence: float | None = None
    candidates: tuple[str, ...] = ()
    reason: str = REASON_WEAK

    def to_dict(self) -> dict[str, object]:
        return {
            "value": self.value,
            "evidence": self.evidence,
            "confidence": self.confidence,
            "candidates": list(self.candidates),
            "reason": self.reason,
        }


def estimate_service(stats: BackgroundStats) -> ServiceEstimate:
    """Traduce las medidas del fondo a un valor con su justificación."""

    if stats.pixels <= 0:
        return ServiceEstimate(reason=REASON_EMPTY)
    if stats.glare_fraction > MAX_GLARE_FRACTION:
        return ServiceEstimate(reason=REASON_GLARE)
    if stats.white_fraction >= MIN_BACKGROUND_FRACTION:
        confidence = min(0.95, 0.55 + stats.white_fraction * 0.5)
        return ServiceEstimate(
            value=PUBLICO,
            evidence="visual",
            confidence=round(confidence, 2),
            candidates=(PUBLICO,),
            reason=REASON_WHITE,
        )
    if stats.yellow_fraction >= MIN_BACKGROUND_FRACTION:
        return ServiceEstimate(
            value=INDETERMINADO,
            evidence="visual",
            candidates=(PARTICULAR, OFICIAL),
            reason=REASON_YELLOW,
        )
    if stats.dark_fraction >= MIN_BACKGROUND_FRACTION:
        return ServiceEstimate(reason=REASON_DARK)
    return ServiceEstimate(reason=REASON_WEAK)
