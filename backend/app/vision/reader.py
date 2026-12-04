"""Orquestación del escaneo: detección, recorte, OCR y evidencias.

Un escaneo nunca crea ni cierra una visita: solo devuelve una lectura para
que el operario la confirme o la corrija. La confianza de ``plate`` es la del
OCR; las demás etapas informan su propio estado.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from time import perf_counter

from PIL import Image

from .detector import (
    Detection,
    PlateDetector,
    YoloPlateDetector,
)
from .detector_onnx import OnnxPlateDetector
from .errors import (
    AmbiguousPlates,
    InvalidImage,
    NoPlateDetected,
    ReaderNotInitialized,
    VisionError,
)
from .image_input import decode_image
from .legend import LegendReading, read_legend
from .ocr import (
    PLATE_ALLOWLIST,
    PlateText,
    TextRecognizer,
    create_recognizer,
    pick_plate_candidate,
)
from .preprocess import (
    BBox,
    background_stats,
    crop_rgb,
    prepare_plate_crop,
)
from .profiles import Profile, VisionSettings, load_profile
from .service import ServiceEstimate, estimate_service
from .vehicle import VehicleTypeEstimate, estimate_vehicle_type
from .weights import ensure_weights

STATUS_OK = "ok"
STATUS_INCONCLUSIVE = "inconclusive"

REASON_LOW_CONFIDENCE = "lectura_baja_confianza"
REASON_INVALID_FORMAT = "formato_de_matricula_no_reconocido"
REASON_EMPTY_TEXT = "sin_texto_en_la_placa"

DEFAULT_PLATE_PADDING = 0.02


@dataclass(frozen=True)
class ScanResult:
    """Lectura de una placa, sin datos del padrón."""

    status: str
    plate: str
    plate_valid: bool
    ocr_confidence: float
    bbox: BBox
    frame_size: tuple[int, int]
    legend: LegendReading
    service: ServiceEstimate
    vehicle: VehicleTypeEstimate
    detections: int
    timings_ms: dict[str, float] = field(default_factory=dict)
    reason: str = ""
    detection_confidence: float = 0.0

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "plate": self.plate,
            "plate_valid": self.plate_valid,
            "confidence": self.ocr_confidence,
            "bbox": list(self.bbox.as_tuple()),
            "frame_size": list(self.frame_size),
            "legend": self.legend.to_dict(),
            "service": self.service.to_dict(),
            "vehicle_type": self.vehicle.value,
            "vehicle_evidence": self.vehicle.evidence,
            "vehicle_reason": self.vehicle.reason,
            "detections": self.detections,
            "timings_ms": dict(self.timings_ms),
            "reason": self.reason,
        }


def select_detection(
    detections: list[Detection], *, margin: float, iou_limit: float
) -> Detection | None:
    """Elige la placa principal o ``None`` si hay ambigüedad real.

    Dos cajas que se solapan son la misma placa detectada dos veces. Dos
    placas separadas con confianza comparable exigen otra captura.
    """

    if not detections:
        return None
    top = max(detections, key=lambda item: item.confidence)
    if any(
        top.confidence - candidate.confidence < margin
        and top.bbox.iou(candidate.bbox) < iou_limit
        for candidate in detections
        if candidate is not top
    ):
        return None
    return top


class PlateReader:
    """Lector de placas con los modelos cargados fuera de la ruta de escaneo."""

    def __init__(
        self,
        profile: Profile,
        detector: PlateDetector,
        recognizer: TextRecognizer,
        *,
        settings: VisionSettings | None = None,
    ) -> None:
        self.profile = profile
        self.settings = settings or VisionSettings.from_env()
        self._detector = detector
        self._recognizer = recognizer

    def read_bytes(self, data: bytes, *, content_type: str | None = None) -> ScanResult:
        """Procesa el fotograma recibido y aplica los límites de entrada."""

        started = perf_counter()
        image = decode_image(
            data,
            max_bytes=self.settings.max_upload_bytes,
            max_pixels=self.settings.max_image_pixels,
            content_type=content_type,
        )
        decode_ms = (perf_counter() - started) * 1000
        return self._read(image, initial_timings={"decode": decode_ms})

    def read_image(self, image: Image.Image) -> ScanResult:
        """Procesa una imagen ya decodificada, útil en la evaluación."""

        width, height = image.size
        if width * height > self.settings.max_image_pixels:
            raise InvalidImage(
                f"La imagen excede {self.settings.max_image_pixels} píxeles."
            )
        rgb = image if image.mode == "RGB" else image.convert("RGB")
        return self._read(rgb, initial_timings={})

    def _read(
        self, image: Image.Image, *, initial_timings: dict[str, float]
    ) -> ScanResult:
        timings = dict(initial_timings)
        config = self.profile

        mark = perf_counter()
        detections = self._detector.detect(image)
        timings["detect"] = _elapsed(mark)
        if not detections:
            raise NoPlateDetected(
                "No se detectó una placa en el fotograma. Acerca la cámara y "
                "vuelve a capturar."
            )

        selected = select_detection(
            detections,
            margin=config.ambiguity_margin,
            iou_limit=config.ambiguity_iou,
        )
        if selected is None:
            raise AmbiguousPlates(
                "Se detectaron varias placas con evidencia comparable. "
                "Captura un solo vehículo y repite el escaneo."
            )

        mark = perf_counter()
        vehicle = estimate_vehicle_type(detections)
        timings["vehicle"] = _elapsed(mark)

        return self._read_region(
            image,
            selected.bbox,
            detections=len(detections),
            vehicle=vehicle,
            timings=timings,
            detection_confidence=selected.confidence,
        )

    def read_region(self, image: Image.Image, bbox: BBox) -> ScanResult:
        """Procesa una región conocida de la placa.

        Se usa para evaluar OCR, leyenda y color con recortes etiquetados sin
        depender del detector. No crea ni cierra visitas.
        """

        return self._read_region(
            image.convert("RGB"),
            bbox,
            detections=1,
            vehicle=estimate_vehicle_type([]),
            timings={},
        )

    def _read_region(
        self,
        image: Image.Image,
        selected: BBox,
        *,
        detections: int,
        vehicle: VehicleTypeEstimate,
        timings: dict[str, float],
        detection_confidence: float = 0.0,
    ) -> ScanResult:
        config = self.profile
        width, height = image.size

        mark = perf_counter()
        bbox = selected.pad(DEFAULT_PLATE_PADDING, width, height)
        crop = crop_rgb(image, bbox)
        timings["crop"] = _elapsed(mark)

        mark = perf_counter()
        stats = background_stats(crop)
        service = estimate_service(stats)
        timings["service"] = _elapsed(mark)

        mark = perf_counter()
        prepared = prepare_plate_crop(
            crop,
            config.plate_min_height,
            max_height=config.plate_max_height,
        )
        lines = self._recognizer.read(
            prepared, allowlist=PLATE_ALLOWLIST, context="plate"
        )
        plate = pick_plate_candidate(lines)
        if not plate.valid:
            plate = self._retry_without_legend(crop, plate)
        timings["ocr"] = _elapsed(mark)

        mark = perf_counter()
        legend = read_legend(
            self._recognizer,
            crop,
            fraction=config.legend_fraction,
            min_height=config.legend_min_height,
            max_height=config.legend_max_height,
            min_confidence=config.min_legend_confidence,
        )
        timings["legend"] = _elapsed(mark)

        if not plate.text:
            status, reason = STATUS_INCONCLUSIVE, REASON_EMPTY_TEXT
        elif not plate.valid:
            status, reason = STATUS_INCONCLUSIVE, REASON_INVALID_FORMAT
        elif plate.confidence < config.min_ocr_confidence:
            status, reason = STATUS_INCONCLUSIVE, REASON_LOW_CONFIDENCE
        else:
            status, reason = STATUS_OK, ""

        timings["total"] = round(sum(timings.values()), 3)
        return ScanResult(
            status=status,
            plate=plate.text,
            plate_valid=plate.valid,
            ocr_confidence=plate.confidence,
            bbox=bbox,
            frame_size=(width, height),
            legend=legend,
            service=service,
            vehicle=vehicle,
            detections=detections,
            timings_ms={key: round(value, 3) for key, value in timings.items()},
            reason=reason,
            detection_confidence=detection_confidence,
        )

    def _retry_without_legend(self, crop: Image.Image, current: PlateText) -> PlateText:
        """Segundo intento si el OCR unió la matrícula con la leyenda."""

        if crop.height < 24:
            return current
        prepared = prepare_plate_crop(
            crop,
            self.profile.plate_min_height,
            fraction=self.profile.plate_fraction,
            max_height=self.profile.plate_max_height,
        )
        lines = self._recognizer.read(
            prepared, allowlist=PLATE_ALLOWLIST, context="plate"
        )
        retry = pick_plate_candidate(lines)
        if retry.text:
            return retry
        return current


def _elapsed(mark: float) -> float:
    return (perf_counter() - mark) * 1000


def create_reader(
    settings: VisionSettings | None = None,
    *,
    detector: PlateDetector | None = None,
    recognizer: TextRecognizer | None = None,
) -> PlateReader:
    """Construye el lector y carga solo los modelos del perfil activo."""

    config = settings or VisionSettings.from_env()
    profile = load_profile(config)
    if detector is None:
        weights_path = ensure_weights(
            profile.detector.weights,
            config.weights_dir,
            allow_download=config.allow_weights_download,
        )
        detector_class = (
            OnnxPlateDetector if profile.detector.engine == "onnxruntime" else YoloPlateDetector
        )
        detector = detector_class(profile.detector, weights_path)
    if recognizer is None:
        recognizer = create_recognizer(profile.ocr)
    return PlateReader(profile, detector, recognizer, settings=config)


_reader: PlateReader | None = None


def init_reader(
    settings: VisionSettings | None = None,
    *,
    detector: PlateDetector | None = None,
    recognizer: TextRecognizer | None = None,
) -> PlateReader:
    """Carga los modelos durante el arranque del servicio."""

    global _reader
    _reader = create_reader(settings, detector=detector, recognizer=recognizer)
    return _reader


def get_reader() -> PlateReader:
    """Devuelve el lector cargado o falla si el arranque no lo inicializó."""

    if _reader is None:
        raise ReaderNotInitialized(
            "El lector de placas no se inicializó. Llama a init_reader() "
            "durante el arranque del servicio."
        )
    return _reader


def reset_reader() -> None:
    """Libera el lector global, útil en pruebas."""

    global _reader
    _reader = None


__all__ = [
    "PlateReader",
    "ScanResult",
    "VisionError",
    "create_reader",
    "get_reader",
    "init_reader",
    "reset_reader",
    "select_detection",
]
