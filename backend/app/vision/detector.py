"""Detección de la región de la placa.

El adaptador traduce la salida de Ultralytics a ``Detection`` con cajas en
píxeles del fotograma original. Los modelos se importan de forma diferida para
que las pruebas unitarias no necesiten torch ni ultralytics.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
from PIL import Image

from .errors import ProfileError, WeightsError
from .preprocess import BBox
from .profiles import DetectorConfig

DEFAULT_DEVICE = "cpu"
MIN_DETECTION_SIDE = 8


@dataclass(frozen=True)
class Detection:
    """Placa candidata dentro del fotograma."""

    bbox: BBox
    confidence: float
    class_id: int = 0
    class_name: str = ""


class PlateDetector(Protocol):
    """Contrato mínimo del detector usado por el lector."""

    def detect(self, image: Image.Image) -> list[Detection]:
        """Devuelve las placas encontradas, de mayor a menor confianza."""


class YoloPlateDetector:
    """Detector YOLOv8 ejecutado en CPU con los pesos del perfil."""

    def __init__(
        self,
        config: DetectorConfig,
        weights_path: Path,
        *,
        device: str = DEFAULT_DEVICE,
    ) -> None:
        if not Path(weights_path).is_file():
            raise WeightsError(f"No existe el archivo de pesos {weights_path.name}.")
        try:
            from ultralytics import YOLO
        except ImportError as exc:
            raise ProfileError(
                "Ultralytics no está instalado. Instala "
                "backend/requirements.txt antes de iniciar el servicio."
            ) from exc

        try:
            self._model = YOLO(str(weights_path))
            self._model.to(device)
        except Exception as exc:
            raise WeightsError(
                f"No fue posible cargar los pesos {weights_path.name}: {exc}"
            ) from exc

        self._config = config
        self._device = device
        self._names = self._model.names

    def _class_name(self, class_id: int) -> str:
        names = self._names
        if isinstance(names, dict):
            return str(names.get(class_id, class_id))
        if isinstance(names, (list, tuple)) and 0 <= class_id < len(names):
            return str(names[class_id])
        return str(class_id)

    def detect(self, image: Image.Image) -> list[Detection]:
        array = np.asarray(image.convert("RGB"), dtype=np.uint8)[:, :, ::-1]
        try:
            results = self._model.predict(
                source=array,
                imgsz=self._config.image_size,
                conf=self._config.confidence,
                iou=self._config.iou,
                max_det=self._config.max_detections,
                classes=list(self._config.classes) or None,
                device=self._device,
                verbose=False,
            )
        except Exception as exc:
            raise WeightsError(f"Falló la detección de placas: {exc}") from exc

        width, height = image.size
        detections: list[Detection] = []
        for result in results or []:
            boxes = getattr(result, "boxes", None)
            if boxes is None or len(boxes) == 0:
                continue
            xyxy = boxes.xyxy.cpu().numpy()
            confidences = boxes.conf.cpu().numpy()
            classes = boxes.cls.cpu().numpy().astype(int)
            for raw_box, confidence, class_id in zip(
                xyxy, confidences, classes, strict=True
            ):
                bbox = BBox(
                    x1=round(float(raw_box[0])),
                    y1=round(float(raw_box[1])),
                    x2=round(float(raw_box[2])),
                    y2=round(float(raw_box[3])),
                ).clip(width, height)
                if not bbox.is_valid(MIN_DETECTION_SIDE):
                    continue
                detections.append(
                    Detection(
                        bbox=bbox,
                        confidence=float(confidence),
                        class_id=int(class_id),
                        class_name=self._class_name(int(class_id)),
                    )
                )

        detections.sort(key=lambda item: item.confidence, reverse=True)
        return detections[: self._config.max_detections]
