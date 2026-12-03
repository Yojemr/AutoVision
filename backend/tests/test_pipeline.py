"""Flujo de escaneo con detector y OCR falsos (no necesita modelos ni EasyOCR)."""
import cv2
import numpy as np
import pytest

from app.vision.errors import LecturaNoConcluyente, PlacaNoDetectada
from app.vision.pipeline import LectorPlacas


class DetectorFalso:
    def __init__(self, resultado):
        self.resultado = resultado

    def detectar(self, imagen):
        return self.resultado


class OCRFalso:
    def __init__(self, placa, confianza, leyenda=""):
        self.placa, self.confianza, self.leyenda = placa, confianza, leyenda

    def leer_placa(self, recorte):
        return self.placa, self.confianza

    def leer_leyenda(self, recorte):
        return self.leyenda


def crear_lector(deteccion, ocr):
    lector = LectorPlacas.__new__(LectorPlacas)  # sin cargar modelos reales
    lector.detector = DetectorFalso(deteccion)
    lector.ocr = ocr
    return lector


def imagen_jpeg():
    """Foto sintética amarilla de 100x200 (como bytes JPEG)."""
    img = np.full((100, 200, 3), (0, 215, 255), np.uint8)
    return cv2.imencode(".jpg", img)[1].tobytes()


def test_deteccion_normal():
    lector = crear_lector((10, 10, 190, 90, 0.9), OCRFalso("KLM456", 0.9, "MEDELLIN"))
    r = lector.escanear(imagen_jpeg())
    assert r.placa == "KLM456" and not r.necesita_revision
    assert r.leyenda.municipio == "Medellín"


def test_primer_plano_sin_deteccion_se_lee_por_respaldo_y_pide_revision():
    lector = crear_lector(None, OCRFalso("OMG650", 0.9))
    r = lector.escanear(imagen_jpeg())
    assert r.placa == "OMG650"
    assert r.necesita_revision            # no la detectó el modelo: el operario debe revisar
    assert r.confianza_deteccion == 0.0


def test_foto_sin_placa_sigue_siendo_no_detectada():
    # Sin detección y el OCR no obtiene nada con formato de placa
    with pytest.raises(PlacaNoDetectada):
        crear_lector(None, OCRFalso("COLOMBIA", 0.9)).escanear(imagen_jpeg())
    with pytest.raises(PlacaNoDetectada):
        crear_lector(None, OCRFalso("", 0.0)).escanear(imagen_jpeg())


def test_placa_detectada_pero_sin_texto():
    with pytest.raises(LecturaNoConcluyente):
        crear_lector((10, 10, 190, 90, 0.9), OCRFalso("", 0.0)).escanear(imagen_jpeg())