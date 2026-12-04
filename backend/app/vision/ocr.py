"""Normalización de matrículas y adaptadores de OCR.

Los motores de OCR cumplen el mismo contrato y reciben imágenes preparadas
en escala de grises.
La corrección de caracteres parecidos es responsabilidad del operario: aquí
solo se normaliza a mayúsculas y se retiran separadores. Una lectura que no
cumple el formato colombiano se conserva como candidata y queda marcada como
no válida para que la interfaz mantenga la edición habilitada.
"""

from __future__ import annotations

import re
import string
import unicodedata
from dataclasses import dataclass
from threading import Lock
from typing import Protocol

import numpy as np

from .errors import OcrError, ProfileError
from .profiles import DEFAULT_WEIGHTS_DIR, OcrConfig
from .weights import RAPID_OCR_DETECTION, RAPID_OCR_RECOGNITION, ensure_weights

PLATE_ALLOWLIST = string.ascii_uppercase + string.digits
LEGEND_ALLOWLIST = "ABCDEFGHIJKLMNOPQRSTUVWXYZÁÉÍÓÚÑÜ "
LETTER = frozenset(string.ascii_uppercase)
DIGIT = frozenset(string.digits)

PLATE_PATTERNS = (
    re.compile(r"^[A-Z]{3}[0-9]{3}$"),
    re.compile(r"^[A-Z]{3}[0-9]{2}[A-Z]$"),
)


@dataclass(frozen=True)
class TextLine:
    """Línea de texto reconocida, con su confianza y su caja."""

    text: str
    confidence: float
    box: tuple[tuple[float, float], ...] | None = None


@dataclass(frozen=True)
class PlateText:
    """Mejor candidata de matrícula y su confianza de OCR."""

    text: str
    confidence: float
    valid: bool


class TextRecognizer(Protocol):
    """Contrato mínimo que el lector usa de cualquier motor de OCR."""

    def read(
        self,
        image: np.ndarray,
        *,
        allowlist: str | None = None,
        context: str = "plate",
    ) -> list[TextLine]:
        """Devuelve las líneas encontradas en la imagen preparada."""


def normalize_plate(raw: str) -> str:
    """Mayúsculas sin tildes y solo letras o dígitos, sin reinterpretar."""

    if not raw:
        return ""
    decomposed = unicodedata.normalize("NFKD", raw)
    without_marks = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )
    return "".join(
        char for char in without_marks.upper() if char in LETTER or char in DIGIT
    )


def is_valid_plate(text: str) -> bool:
    """Formatos colombianos: ``ABC123`` y ``ABC12D``."""

    return any(pattern.match(text) for pattern in PLATE_PATTERNS)


def _weighted_confidence(pairs: list[tuple[TextLine, str]]) -> float:
    total_weight = sum(max(1, len(text)) for _, text in pairs)
    weighted = sum(line.confidence * max(1, len(text)) for line, text in pairs)
    return float(weighted / total_weight) if total_weight else 0.0


def pick_plate_candidate(lines: list[TextLine]) -> PlateText:
    """Prefiere una línea con formato válido; de lo contrario concatena."""

    valid: PlateText | None = None
    for line in lines:
        candidate = normalize_plate(line.text)
        if is_valid_plate(candidate) and (
            valid is None or line.confidence > valid.confidence
        ):
            valid = PlateText(candidate, round(float(line.confidence), 3), True)
    if valid is not None:
        return valid

    kept = [
        (line, normalize_plate(line.text))
        for line in lines
        if normalize_plate(line.text)
    ]
    if not kept:
        return PlateText("", 0.0, False)
    text = "".join(normalized for _, normalized in kept)
    confidence = _weighted_confidence(kept)
    return PlateText(text, round(confidence, 3), is_valid_plate(text))


class EasyOcrRecognizer:
    """EasyOCR en CPU, cargado una sola vez durante el arranque."""

    engine = "easyocr"

    def __init__(self, config: OcrConfig) -> None:
        try:
            import easyocr
        except ImportError as exc:
            raise ProfileError(
                "EasyOCR no está instalado. Instala backend/requirements.txt "
                "antes de iniciar el servicio."
            ) from exc

        model_dir = config.model_dir
        if model_dir is not None:
            model_dir.mkdir(parents=True, exist_ok=True)
        try:
            self._reader = easyocr.Reader(
                list(config.langs),
                gpu=config.gpu,
                model_storage_directory=(
                    str(model_dir) if model_dir is not None else None
                ),
                download_enabled=config.download_enabled,
                verbose=False,
            )
        except Exception as exc:
            raise ProfileError(f"No fue posible cargar EasyOCR: {exc}") from exc
        self._config = config

    def read(
        self,
        image: np.ndarray,
        *,
        allowlist: str | None = None,
        context: str = "plate",
    ) -> list[TextLine]:
        try:
            result = self._reader.readtext(
                image,
                detail=1,
                paragraph=self._config.paragraph and context == "legend",
                allowlist=allowlist,
                mag_ratio=1.0,
            )
        except Exception as exc:
            raise OcrError(f"El OCR no pudo procesar el recorte: {exc}") from exc

        lines: list[TextLine] = []
        for item in result or []:
            box, text, confidence = item
            if not text or not text.strip():
                continue
            points = (
                tuple((float(x), float(y)) for x, y in box) if box is not None else None
            )
            lines.append(
                TextLine(
                    text=str(text).strip(),
                    confidence=float(confidence),
                    box=points,
                )
            )
        return lines


class PaddleOcrRecognizer:
    """PaddleOCR en CPU, cargado una sola vez durante el arranque.

    Para la matrícula se usa solo el reconocedor sobre el recorte preparado;
    para la leyenda se usa detección y reconocimiento porque el texto inferior
    puede ocupar varias líneas. El adaptador traduce ambas salidas al mismo
    ``TextLine`` que consume el resto del módulo.
    """

    engine = "paddleocr"

    def __init__(self, config: OcrConfig) -> None:
        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:
            raise ProfileError(
                "PaddleOCR no está instalado. Instala backend/requirements.txt "
                "antes de iniciar el servicio."
            ) from exc

        model_dir = config.model_dir
        options: dict[str, object] = {
            "use_angle_cls": False,
            "lang": config.langs[0] if config.langs else "en",
            "use_gpu": config.gpu,
            "show_log": False,
        }
        if model_dir is not None:
            directories = {name: model_dir / name for name in ("det", "rec", "cls")}
            if not config.download_enabled and not all(
                directory.is_dir() and any(directory.iterdir())
                for directory in directories.values()
            ):
                raise ProfileError(
                    f"Faltan los modelos de PaddleOCR en {model_dir} y la "
                    "descarga está deshabilitada."
                )
            model_dir.mkdir(parents=True, exist_ok=True)
            options.update(
                det_model_dir=str(directories["det"]),
                rec_model_dir=str(directories["rec"]),
                cls_model_dir=str(directories["cls"]),
            )

        try:
            self._reader = PaddleOCR(**options)
        except Exception as exc:
            raise ProfileError(f"No fue posible cargar PaddleOCR: {exc}") from exc
        self._config = config

    def read(
        self,
        image: np.ndarray,
        *,
        allowlist: str | None = None,
        context: str = "plate",
    ) -> list[TextLine]:
        detect = context == "legend"
        try:
            result = self._reader.ocr(image, det=detect, rec=True, cls=False)
        except Exception as exc:
            raise OcrError(f"El OCR no pudo procesar el recorte: {exc}") from exc

        lines: list[TextLine] = []
        for page in result or []:
            entries = page if isinstance(page, list) else [page]
            for entry in entries:
                line = self._parse_entry(entry)
                if line is not None:
                    lines.append(line)
        return lines

    @staticmethod
    def _parse_entry(entry: object) -> TextLine | None:
        if not isinstance(entry, (list, tuple)) or len(entry) != 2:
            return None
        first, second = entry
        if isinstance(first, str) and isinstance(second, (int, float)):
            text, confidence, box = first, second, None
        elif (
            isinstance(second, (list, tuple))
            and len(second) == 2
            and isinstance(second[0], str)
            and isinstance(second[1], (int, float))
        ):
            text, confidence = second
            box = (
                tuple((float(point[0]), float(point[1])) for point in first)
                if first is not None
                else None
            )
        else:
            return None
        if not text or not text.strip():
            return None
        return TextLine(
            text=str(text).strip(),
            confidence=float(confidence),
            box=box,
        )


class RapidOcrRecognizer:
    """PP-OCRv4 móvil en CPU con detección de líneas y reconocimiento alfanumérico."""

    engine = "rapidocr"

    def __init__(self, config: OcrConfig) -> None:
        if config.gpu or config.langs != ("en",):
            raise ProfileError("RapidOCR en ultralite requiere CPU y AUTOVISION_OCR_LANGS=en.")
        try:
            import cv2
            from rapidocr import RapidOCR
        except ImportError as exc:
            raise ProfileError("Instala backend/requirements-ultralite.txt para usar RapidOCR.") from exc

        model_dir = config.model_dir or DEFAULT_WEIGHTS_DIR / self.engine
        det_model = ensure_weights(RAPID_OCR_DETECTION, model_dir, allow_download=config.download_enabled)
        rec_model = ensure_weights(RAPID_OCR_RECOGNITION, model_dir, allow_download=config.download_enabled)
        self._lock = Lock()
        try:
            self._reader = RapidOCR(params={
                "Global.use_cls": False,
                "Global.text_score": 0.0,
                "Global.max_side_len": 640,
                "Global.log_level": "warning",
                "Det.model_path": str(det_model),
                "Det.limit_type": "max",
                "Det.limit_side_len": 640,
                "Rec.model_path": str(rec_model),
                "EngineConfig.onnxruntime.intra_op_num_threads": 1,
                "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            })
            # RapidOCR carga los modelos al primer uso. La muestra precarga ambos en el arranque.
            warmup = np.full((88, 320), 255, dtype=np.uint8)
            cv2.putText(warmup, "ABC123", (24, 63), cv2.FONT_HERSHEY_SIMPLEX, 1.9, 0, 3)
            if not self.read(warmup):
                raise ProfileError("La verificación de arranque de RapidOCR no produjo texto.")
        except Exception as exc:
            raise ProfileError(f"No fue posible cargar RapidOCR: {exc}") from exc

    def read(
        self,
        image: np.ndarray,
        *,
        allowlist: str | None = None,
        context: str = "plate",
    ) -> list[TextLine]:
        try:
            with self._lock:
                result = self._reader(image)
            texts = getattr(result, "txts", None)
            if texts is None:
                return []
            return [
                TextLine(
                    text=text.strip(),
                    confidence=float(score),
                    box=tuple((float(x), float(y)) for x, y in box),
                )
                for text, score, box in zip(texts, result.scores, result.boxes, strict=True)
                if text.strip()
            ]
        except Exception as exc:
            raise OcrError(f"RapidOCR no pudo procesar el recorte: {exc}") from exc


RECOGNIZERS = {
    EasyOcrRecognizer.engine: EasyOcrRecognizer,
    PaddleOcrRecognizer.engine: PaddleOcrRecognizer,
    RapidOcrRecognizer.engine: RapidOcrRecognizer,
}


def create_recognizer(config: OcrConfig) -> TextRecognizer:
    """Construye el motor de OCR declarado por el perfil activo."""

    engine = RECOGNIZERS.get(config.engine)
    if engine is None:
        known = ", ".join(sorted(RECOGNIZERS))
        raise ProfileError(
            f"Motor de OCR desconocido: {config.engine!r}. Valores admitidos: {known}."
        )
    return engine(config)
