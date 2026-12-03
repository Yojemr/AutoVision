"""Lectura de texto con EasyOCR (CPU): matrícula y leyenda inferior, con ajustes independientes."""
from itertools import combinations

import cv2
import numpy as np

from app.parking.plates import es_placa_valida, normalizar_placa

ALLOWLIST_PLACA = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
ALLOWLIST_LEYENDA = "ABCDEFGHIJKLMNOPQRSTUVWXYZ "  # la leyenda no lleva números


def elegir_mejor_lectura(resultados: list) -> tuple[str, float]:
    """Elige la mejor lectura entre los segmentos que devuelve EasyOCR.

    `resultados` es una lista de (puntos_caja, texto, confianza).
    1) Se prueban segmentos sueltos y combinaciones (por si leyó 'KLM' y '456' aparte,
       con la leyenda 'COLOMBIA' por en medio).
    2) Si alguna combinación tiene formato de placa, gana la de mayor confianza.
    3) Si ninguna lo tiene, se devuelve el segmento de caracteres más grandes (la matrícula)
       y la API marcará la lectura para revisión del operario.
    No se corrigen caracteres parecidos (O/0, I/1): eso corresponde al operario.
    """
    segmentos = []
    for puntos, texto, conf in resultados:
        limpio = normalizar_placa(texto)
        if limpio:
            alto = max(p[1] for p in puntos) - min(p[1] for p in puntos)
            x = min(p[0] for p in puntos)
            segmentos.append((x, limpio, float(conf), alto))
    if not segmentos:
        return "", 0.0

    # Máximo 6 segmentos (los de caracteres más grandes) para no generar demasiadas combinaciones
    segmentos = sorted(segmentos, key=lambda s: s[3], reverse=True)[:6]
    segmentos.sort(key=lambda s: s[0])  # de izquierda a derecha

    candidatos = []
    for tamano in range(1, len(segmentos) + 1):
        for grupo in combinations(segmentos, tamano):  # respeta el orden izquierda -> derecha
            texto = "".join(s[1] for s in grupo)
            confianza = sum(s[2] for s in grupo) / len(grupo)
            candidatos.append((texto, confianza))

    validos = [c for c in candidatos if es_placa_valida(c[0])]
    if validos:
        return max(validos, key=lambda c: c[1])

    mas_grande = max(segmentos, key=lambda s: s[3])
    return mas_grande[1], mas_grande[2]


def _agrandar(gris: np.ndarray, ancho_minimo: int) -> np.ndarray:
    """Si la imagen es pequeña se agranda: el OCR lee mejor con más píxeles."""
    if gris.shape[1] < ancho_minimo:
        factor = ancho_minimo / gris.shape[1]
        gris = cv2.resize(gris, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
    return gris


class LectorOCR:
    def __init__(self) -> None:
        import easyocr  # import tardío: es pesado

        # Se crea una sola vez al arrancar, nunca dentro de la ruta de escaneo
        self.reader = easyocr.Reader(["en"], gpu=False, verbose=False)

    def leer_placa(self, recorte: np.ndarray) -> tuple[str, float]:
        """Matrícula: OCR sobre el recorte en escala de grises."""
        gris = _agrandar(cv2.cvtColor(recorte, cv2.COLOR_BGR2GRAY), 300)
        return elegir_mejor_lectura(self.reader.readtext(gris, allowlist=ALLOWLIST_PLACA))

    def leer_leyenda(self, recorte: np.ndarray) -> str:
        """Texto inferior: segundo recorte (franja baja de la placa) con ajustes propios."""
        alto = recorte.shape[0]
        franja = recorte[int(alto * 0.70):, :]
        if franja.size == 0:
            return ""
        gris = _agrandar(cv2.cvtColor(franja, cv2.COLOR_BGR2GRAY), 400)
        resultados = self.reader.readtext(gris, allowlist=ALLOWLIST_LEYENDA)
        return " ".join(texto for _, texto, _ in resultados)
