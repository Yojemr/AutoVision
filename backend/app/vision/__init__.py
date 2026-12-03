"""Adaptador de visión de AutoVision: detección, recorte, OCR y evidencias."""

from __future__ import annotations

from .detector import Detection, PlateDetector, YoloPlateDetector
from .errors import (
    AmbiguousPlates,
    InvalidImage,
    NoPlateDetected,
    OcrError,
    ProfileError,
    ReaderNotInitialized,
    VisionError,
    WeightsError,
)
from .image_input import decode_image
from .legend import LegendReading, read_legend, recognize_municipality
from .ocr import (
    EasyOcrRecognizer,
    PaddleOcrRecognizer,
    PlateText,
    TextLine,
    TextRecognizer,
    create_recognizer,
    is_valid_plate,
    normalize_plate,
    pick_plate_candidate,
)
from .preprocess import BackgroundStats, BBox, background_stats
from .profiles import (
    PROFILE_ENV,
    Profile,
    VisionSettings,
    load_profile,
)
from .reader import (
    PlateReader,
    ScanResult,
    create_reader,
    get_reader,
    init_reader,
    reset_reader,
    select_detection,
)
from .service import ServiceEstimate, estimate_service
from .vehicle import (
    ALLOWED_VEHICLE_TYPES,
    VehicleTypeEstimate,
    estimate_vehicle_type,
    normalize_vehicle_type,
)
from .weights import WeightsRef, ensure_weights, sha256_file

__all__ = [
    "ALLOWED_VEHICLE_TYPES",
    "PROFILE_ENV",
    "AmbiguousPlates",
    "BBox",
    "BackgroundStats",
    "Detection",
    "EasyOcrRecognizer",
    "InvalidImage",
    "LegendReading",
    "NoPlateDetected",
    "OcrError",
    "PaddleOcrRecognizer",
    "PlateDetector",
    "PlateReader",
    "PlateText",
    "Profile",
    "ProfileError",
    "ReaderNotInitialized",
    "ScanResult",
    "ServiceEstimate",
    "TextLine",
    "TextRecognizer",
    "VehicleTypeEstimate",
    "VisionError",
    "VisionSettings",
    "WeightsError",
    "WeightsRef",
    "YoloPlateDetector",
    "background_stats",
    "create_reader",
    "create_recognizer",
    "decode_image",
    "ensure_weights",
    "estimate_service",
    "estimate_vehicle_type",
    "get_reader",
    "init_reader",
    "is_valid_plate",
    "load_profile",
    "normalize_plate",
    "normalize_vehicle_type",
    "pick_plate_candidate",
    "read_legend",
    "recognize_municipality",
    "reset_reader",
    "select_detection",
    "sha256_file",
]
