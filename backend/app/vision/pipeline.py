"""Flujo completo de escaneo: decodificar -> detectar -> recortar -> OCR (matrícula, leyenda) -> servicio."""
from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import TYPE_CHECKING

import cv2
import numpy as np

from app.parking.plates import es_placa_valida
from app.vision.detector import DetectorPlacas
from app.vision.errors import ImagenInvalida, LecturaNoConcluyente, PlacaNoDetectada
from app.vision.legend import Leyenda, interpretar_leyenda
from app.vision.ocr import LectorOCR
from app.vision.profiles import obtener_perfil
from app.vision.service_color import Servicio, estimar_servicio

if TYPE_CHECKING:
    from app.config import Settings

LADO_MAXIMO_PX = 4000        # se rechazan imágenes más grandes
LADO_MINIMO_PX = 32          # y las demasiado pequeñas
CONFIANZA_OCR_MINIMA = 0.60  # por debajo, el operario debe revisar el texto


@dataclass
class ResultadoEscaneo:
    placa: str
    confianza: float                    # confianza del OCR de la matrícula
    confianza_deteccion: float          # puntuación del detector (otra etapa, se documenta aparte)
    bbox: tuple[int, int, int, int]     # recorte respecto al fotograma enviado
    necesita_revision: bool
    recorte_b64: str                    # recorte de la placa en JPEG/base64
    leyenda: Leyenda
    servicio: Servicio
    vehicle_type: str = "unknown"       # sin clasificador del vehículo, AGENTS.md pide "unknown"


class LectorPlacas:
    """Carga los modelos UNA vez (al arrancar) y se reutiliza en cada solicitud."""

    def __init__(self, settings: Settings) -> None:
        self.perfil = obtener_perfil(settings.model_profile)
        self.detector = DetectorPlacas(self.perfil, settings)
        self.ocr = LectorOCR()

    def escanear(self, datos: bytes) -> ResultadoEscaneo:
        # 1) Decodificar y validar la imagen
        imagen = cv2.imdecode(np.frombuffer(datos, np.uint8), cv2.IMREAD_COLOR)
        if imagen is None:
            raise ImagenInvalida("El archivo no es una imagen legible.")
        alto, ancho = imagen.shape[:2]
        if max(alto, ancho) > LADO_MAXIMO_PX or min(alto, ancho) < LADO_MINIMO_PX:
            raise ImagenInvalida(f"Dimensiones no válidas ({ancho}x{alto}).")

        # 2) Detectar y recortar la placa (puede lanzar PlacasAmbiguas)
        deteccion = self.detector.detectar(imagen)
        por_respaldo = deteccion is None
        if por_respaldo:
            # Respaldo para primeros planos (la placa llena la foto y el detector no la ve):
            # se intenta el OCR sobre la imagen completa y solo se acepta si queda una placa VÁLIDA.
            deteccion = (0, 0, ancho, alto, 0.0)
        x1, y1, x2, y2, conf_det = deteccion
        recorte = imagen[y1:y2, x1:x2]

        # 3) Matrícula (OCR sobre grises)
        placa, confianza = self.ocr.leer_placa(recorte)
        if por_respaldo and not es_placa_valida(placa):
            raise PlacaNoDetectada("No se detectó ninguna placa en el fotograma.")
        if not placa:
            raise LecturaNoConcluyente("Se detectó una placa pero no se pudo leer su texto.")

        # 4) Leyenda inferior (segundo recorte, ajustes propios) y servicio (recorte en color)
        leyenda = interpretar_leyenda(self.ocr.leer_leyenda(recorte))
        servicio = estimar_servicio(recorte)

        _, jpeg = cv2.imencode(".jpg", recorte)
        return ResultadoEscaneo(
            placa=placa,
            confianza=round(confianza, 2),
            confianza_deteccion=round(conf_det, 2),
            bbox=(x1, y1, x2, y2),
            necesita_revision=por_respaldo or (not es_placa_valida(placa)) or confianza < CONFIANZA_OCR_MINIMA,
            recorte_b64=base64.b64encode(jpeg.tobytes()).decode("ascii"),
            leyenda=leyenda,
            servicio=servicio,
        )