"""Errores del dominio de visión.

Cada error expone un ``code`` estable para que la capa HTTP del hito
``feat(api)`` decida el estado de respuesta sin acoplar el adaptador de
visión a FastAPI. El mensaje siempre está en español y no incluye datos del
padrón ni rutas internas.
"""

from __future__ import annotations


class VisionError(Exception):
    """Error base del módulo de visión."""

    code = "vision_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidImage(VisionError):
    """El cuerpo recibido no es una imagen admitida o excede los límites."""

    code = "imagen_invalida"


class NoPlateDetected(VisionError):
    """No se localizó ninguna placa en el fotograma."""

    code = "placa_no_detectada"


class AmbiguousPlates(VisionError):
    """Hay varias placas con evidencia comparable; se requiere otra captura."""

    code = "varias_placas"


class ProfileError(VisionError):
    """El perfil de inferencia solicitado no existe o está mal configurado."""

    code = "perfil_invalido"


class WeightsError(VisionError):
    """Los pesos no están disponibles, no coinciden con su huella o su
    manifiesto es inválido."""

    code = "pesos_invalidos"


class ReaderNotInitialized(VisionError):
    """La capa HTTP intentó escanear antes de cargar los modelos."""

    code = "lector_no_inicializado"


class OcrError(VisionError):
    """El motor de OCR falló durante la lectura."""

    code = "ocr_error"
