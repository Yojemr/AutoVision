"""Estimación VISUAL del tipo de servicio por el color de fondo de la placa.

Se hace sobre el recorte en COLOR (no sobre la imagen en grises del OCR).
Reglas de AGENTS.md:
- Fondo blanco compatible con el diseño admitido: indicio de servicio público.
- Fondo amarillo: compatible con particular y oficial; por sí solo NO los distingue.
- Reflejos o señales débiles: indeterminado.
Es una heurística: siempre se informa como estimación visual, nunca como verificación.
"""
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Servicio:
    estado: str    # public_service_hint | undetermined
    detalle: str


def estimar_servicio(recorte_bgr: np.ndarray) -> Servicio:
    pequeno = cv2.resize(recorte_bgr, (120, 40), interpolation=cv2.INTER_AREA)
    h, s, v = cv2.split(cv2.cvtColor(pequeno, cv2.COLOR_BGR2HSV))

    # Quitamos los píxeles oscuros (los caracteres): el resto es el fondo de la placa
    fondo = v > 90
    if fondo.sum() < 100:
        return Servicio("undetermined", "Fondo insuficiente para estimar el color.")

    # Reflejo: demasiados píxeles quemados (blanco saturado) => el color no es confiable
    quemados = ((v >= 250) & (s <= 20) & fondo).sum() / fondo.sum()
    if quemados > 0.5:
        return Servicio("undetermined", "Posible reflejo: el color no es confiable.")

    amarillo = ((h >= 15) & (h <= 40) & (s >= 90) & fondo).sum() / fondo.sum()
    blanco = ((s <= 40) & (v >= 150) & fondo).sum() / fondo.sum()

    if amarillo >= 0.5:
        return Servicio("undetermined", "Fondo amarillo: compatible con particular y oficial; requiere evidencia adicional.")
    if blanco >= 0.6 and amarillo < 0.1:
        return Servicio("public_service_hint", "Fondo blanco compatible con el diseño de servicio público (estimación visual).")
    return Servicio("undetermined", "Señal de color débil o formato no reconocido.")
