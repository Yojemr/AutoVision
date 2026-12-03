"""Clase del vehículo.

Una detección de placa no aporta evidencia del tipo de vehículo: en ese caso
el resultado es ``unknown``. El valor solo se informa cuando la clase procede
de un detector de vehículos o de una fuente interna validada, y siempre se
acompaña de su evidencia.
"""

from __future__ import annotations

from dataclasses import dataclass

from .detector import Detection
from .text import normalize_name

UNKNOWN = "unknown"
ALLOWED_VEHICLE_TYPES = ("car", "motorcycle", "truck", "bus", "van", "suv")

_ALIASES = {
    "AUTOMOVIL": "car",
    "AUTO": "car",
    "CARRO": "car",
    "CAR": "car",
    "SEDAN": "car",
    "MOTO": "motorcycle",
    "MOTOCICLETA": "motorcycle",
    "MOTORCYCLE": "motorcycle",
    "CAMION": "truck",
    "TRUCK": "truck",
    "BUS": "bus",
    "BUSETA": "bus",
    "COLECTIVO": "bus",
    "CAMIONETA": "suv",
    "SUV": "suv",
    "VAN": "van",
    "FURGON": "van",
    "VEHICULO UTILITARIO": "van",
}

REASON_DETECTED = "clase_de_vehiculo_detectada"
REASON_NO_EVIDENCE = "deteccion_de_placa_sin_clase_de_vehiculo"
REASON_REGISTRY = "clase_verificada_en_registro"


@dataclass(frozen=True)
class VehicleTypeEstimate:
    value: str = UNKNOWN
    evidence: str = "none"
    confidence: float | None = None
    reason: str = REASON_NO_EVIDENCE

    def to_dict(self) -> dict[str, object]:
        return {
            "value": self.value,
            "evidence": self.evidence,
            "confidence": self.confidence,
            "reason": self.reason,
        }


def normalize_vehicle_type(value: str | None) -> str | None:
    """Normaliza una clase admitida; devuelve ``None`` si no lo es."""

    if value is None:
        return None
    candidate = normalize_name(value).lower()
    if not candidate:
        return None
    if candidate in ALLOWED_VEHICLE_TYPES:
        return candidate
    return _ALIASES.get(normalize_name(value))


def estimate_vehicle_type(
    detections: list[Detection],
) -> VehicleTypeEstimate:
    """Busca evidencia de clase de vehículo entre las detecciones."""

    best: tuple[float, str] | None = None
    for detection in detections:
        value = normalize_vehicle_type(detection.class_name)
        if value is None:
            continue
        if best is None or detection.confidence > best[0]:
            best = (detection.confidence, value)
    if best is None:
        return VehicleTypeEstimate()
    return VehicleTypeEstimate(
        value=best[1],
        evidence="detector",
        confidence=round(best[0], 3),
        reason=REASON_DETECTED,
    )


def vehicle_type_from_registry(
    value: str | None, *, confidence: float | None = None
) -> VehicleTypeEstimate:
    """Valor verificado contra una fuente interna habilitada."""

    normalized = normalize_vehicle_type(value)
    if normalized is None:
        return VehicleTypeEstimate()
    return VehicleTypeEstimate(
        value=normalized,
        evidence="registry",
        confidence=confidence,
        reason=REASON_REGISTRY,
    )
