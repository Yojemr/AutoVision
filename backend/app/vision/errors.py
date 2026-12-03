"""Errores del módulo de visión. Están aparte para que la API los importe sin cargar torch."""


class ImagenInvalida(Exception):
    """El archivo no es una imagen legible o sus dimensiones no son válidas."""


class PlacaNoDetectada(Exception):
    """El detector no encontró ninguna placa en el fotograma."""


class PlacasAmbiguas(Exception):
    """Hay varias placas con confianza parecida: se debe pedir otra captura."""


class LecturaNoConcluyente(Exception):
    """Se encontró una placa pero el OCR no pudo leer ningún texto."""
