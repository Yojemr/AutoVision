"""Inferencia YOLOv8n ONNX en CPU para el detector de placas de una sola clase."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from .detector import MIN_DETECTION_SIDE, Detection
from .errors import ProfileError, WeightsError
from .preprocess import BBox
from .profiles import DetectorConfig


def _letterbox(image: Image.Image, size: int) -> tuple[np.ndarray, float, int, int]:
    import cv2

    width, height = image.size
    scale = min(size / width, size / height)
    resized = (max(1, round(width * scale)), max(1, round(height * scale)))
    rgb = image if image.mode == "RGB" else image.convert("RGB")
    pixels = cv2.resize(np.asarray(rgb), resized, interpolation=cv2.INTER_LINEAR)
    left = (size - resized[0]) // 2
    top = (size - resized[1]) // 2
    padded = np.full((size, size, 3), 114, dtype=np.uint8)
    padded[top : top + resized[1], left : left + resized[0]] = pixels
    batch = np.ascontiguousarray(padded.transpose(2, 0, 1)[None], dtype=np.float32)
    batch /= 255.0
    return batch, scale, left, top


def _decode_detections(
    prediction: np.ndarray,
    config: DetectorConfig,
    frame_size: tuple[int, int],
    scale: float,
    left: int,
    top: int,
) -> list[Detection]:
    rows = prediction[0].T
    rows = rows[np.isfinite(rows).all(axis=1) & (rows[:, 4] > config.confidence)]
    rows = rows[np.argsort(-rows[:, 4], kind="stable")]
    detections: list[Detection] = []
    for x, y, width, height, score in rows:
        raw_box = (
            (x - width / 2 - left) / scale,
            (y - height / 2 - top) / scale,
            (x + width / 2 - left) / scale,
            (y + height / 2 - top) / scale,
        )
        bbox = BBox(*(round(float(value)) for value in raw_box)).clip(*frame_size)
        if width <= 0 or height <= 0 or not bbox.is_valid(MIN_DETECTION_SIDE):
            continue
        if any(bbox.iou(kept.bbox) > config.iou for kept in detections):
            continue
        detections.append(Detection(bbox=bbox, confidence=float(score), class_name="plate"))
        if len(detections) == config.max_detections:
            break
    return detections


class OnnxPlateDetector:
    """Carga únicamente una exportación fija YOLOv8n de una clase y sin NMS."""

    def __init__(self, config: DetectorConfig, weights_path: Path) -> None:
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise ProfileError("Instala backend/requirements-ultralite.txt para usar ultralite.") from exc

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        options.enable_mem_pattern = False
        try:
            session = ort.InferenceSession(
                str(weights_path), sess_options=options, providers=["CPUExecutionProvider"]
            )
        except Exception as exc:
            raise WeightsError(f"No fue posible cargar el detector ONNX: {exc}") from exc

        inputs = session.get_inputs()
        outputs = session.get_outputs()
        shape = [1, 3, config.image_size, config.image_size]
        if (
            len(inputs) != 1
            or inputs[0].type != "tensor(float)"
            or inputs[0].shape != shape
            or len(outputs) != 1
            or outputs[0].type != "tensor(float)"
            or outputs[0].shape[:2] != [1, 5]
            or len(outputs[0].shape) != 3
        ):
            raise WeightsError(
                f"El detector ONNX requiere una entrada fija {shape} y una salida [1, 5, N] sin NMS."
            )
        if config.classes not in ((), (0,)):
            raise ProfileError("El detector ONNX de ultralite solo admite la clase 0 (placa).")
        self._config = config
        self._session = session
        self._input = inputs[0].name
        self._output = outputs[0].name

    def detect(self, image: Image.Image) -> list[Detection]:
        batch, scale, left, top = _letterbox(image, self._config.image_size)
        try:
            (prediction,) = self._session.run([self._output], {self._input: batch})
        except Exception as exc:
            raise WeightsError(f"Falló la detección de placas con ONNX: {exc}") from exc
        return _decode_detections(prediction, self._config, image.size, scale, left, top)
