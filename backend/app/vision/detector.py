"""Detección de la placa dentro del fotograma (YOLO con pesos específicos de placas)."""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from app.vision.errors import PlacasAmbiguas
from app.vision.profiles import PerfilModelo

if TYPE_CHECKING:
    from app.config import Settings

logger = logging.getLogger("autovision.detector")

# (x1, y1, x2, y2, confianza)
Deteccion = tuple[int, int, int, int, float]


def iou(a: tuple, b: tuple) -> float:
    """Solapamiento entre dos cajas (x1, y1, x2, y2): 0 = separadas, 1 = idénticas."""
    ancho = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    alto = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    interseccion = ancho * alto
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - interseccion
    return interseccion / union if union else 0.0


def huella_sha256(ruta: Path) -> str:
    """Huella del archivo de pesos, para dejar constancia de qué versión se cargó."""
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


class DetectorPlacas:
    def __init__(self, perfil: PerfilModelo, settings: Settings) -> None:
        self.perfil = perfil
        self.modelo = None
        ruta = self._resolver_pesos(settings)
        if ruta is None:
            if settings.require_weights:
                raise RuntimeError("Faltan los pesos del detector (AUTOVISION_REQUIRE_WEIGHTS=true).")
            logger.warning("Sin pesos de detector: se usará la imagen completa como recorte (solo desarrollo).")
            return

        from ultralytics import YOLO  # import tardío: solo se carga si hay pesos

        self.modelo = YOLO(str(ruta))  # pesos inválidos => excepción => el servicio informa el error de inicio
        # Registro de procedencia de los pesos del perfil activo
        logger.info(
            "Detector cargado | perfil=%s detector=%s pesos=%s sha256=%s fuente=%s licencia=%s",
            perfil.nombre, perfil.detector, ruta, huella_sha256(ruta),
            settings.plate_weights_source or "sin registrar", settings.plate_weights_license or "sin registrar",
        )

    @staticmethod
    def _resolver_pesos(settings: Settings) -> Path | None:
        """Usa el archivo local si existe; si no, intenta descargarlo de la fuente aprobada (Hugging Face)."""
        ruta = Path(settings.plate_weights_path)
        if ruta.exists():
            return ruta
        if settings.plate_weights_repo and settings.plate_weights_file:
            from huggingface_hub import hf_hub_download

            ruta.parent.mkdir(parents=True, exist_ok=True)
            return Path(
                hf_hub_download(
                    repo_id=settings.plate_weights_repo,
                    filename=settings.plate_weights_file,
                    local_dir=str(ruta.parent),
                )
            )
        return None

    def detectar(self, imagen: np.ndarray) -> Deteccion | None:
        """Devuelve la placa con mayor confianza, None si no hay ninguna, o falla si son ambiguas."""
        alto, ancho = imagen.shape[:2]

        # Sin modelo: se trata toda la imagen como si fuera la placa (modo de respaldo)
        if self.modelo is None:
            return (0, 0, ancho, alto, 0.0)

        resultado = self.modelo.predict(
            imagen, imgsz=self.perfil.imgsz, conf=self.perfil.conf_deteccion, device="cpu", verbose=False
        )[0]
        cajas = sorted(resultado.boxes, key=lambda b: float(b.conf[0]), reverse=True)
        if not cajas:
            return None

        mejor = cajas[0]
        x1, y1, x2, y2 = (int(v) for v in mejor.xyxy[0].tolist())

        # Varias placas distintas con confianza parecida => no adivinamos, se pide otra captura
        if len(cajas) > 1:
            segunda = cajas[1]
            otra = tuple(int(v) for v in segunda.xyxy[0].tolist())
            if float(segunda.conf[0]) >= 0.7 * float(mejor.conf[0]) and iou((x1, y1, x2, y2), otra) < 0.3:
                raise PlacasAmbiguas("Hay varias placas en el fotograma; se requiere otra captura.")

        # Margen de ~8 % alrededor de la placa para no cortar caracteres
        mx, my = int((x2 - x1) * 0.08), int((y2 - y1) * 0.08)
        return (max(0, x1 - mx), max(0, y1 - my), min(ancho, x2 + mx), min(alto, y2 + my), float(mejor.conf[0]))
