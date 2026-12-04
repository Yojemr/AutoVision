"""Perfiles de inferencia en CPU.

``AUTOVISION_MODEL_PROFILE`` elige el perfil activo. Cada perfil fija el
detector, sus pesos, el motor de OCR y los parámetros de resolución y
procesamiento. El esquema de resultado no cambia entre perfiles: solo cambia
la evidencia con la que se obtiene.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from .errors import ProfileError
from .weights import (
    YOLOV8M_LICENSE_PLATE,
    YOLOV8N_LICENSE_PLATE,
    YOLOV8N_ONNX_LICENSE_PLATE,
    WeightsRef,
)

PROFILE_ENV = "AUTOVISION_MODEL_PROFILE"
DEFAULT_PROFILE = "lite"
ULTRALITE_IMAGE_SIZE = 640
PROFILE_NAMES = ("lite", "full", "ultralite")
DEFAULT_WEIGHTS_DIR = Path(__file__).resolve().parents[2] / "weights"
DEFAULT_MIN_LEGEND_CONFIDENCE = 0.55
TRUTHY = frozenset({"1", "true", "yes", "si", "sí", "on"})


@dataclass(frozen=True)
class OcrConfig:
    """Parámetros del motor de OCR.

    ``engine`` selecciona el adaptador. Cada perfil carga solo el motor que
    declara: EasyOCR en ``lite`` y PaddleOCR en ``full``.
    """

    engine: str = "easyocr"
    langs: tuple[str, ...] = ("en",)
    gpu: bool = False
    model_dir: Path | None = None
    download_enabled: bool = True
    paragraph: bool = False


@dataclass(frozen=True)
class DetectorConfig:
    """Parámetros del detector de placas."""

    weights: WeightsRef
    image_size: int
    confidence: float
    iou: float
    max_detections: int = 10
    classes: tuple[int, ...] = ()
    engine: str = "ultralytics"


@dataclass(frozen=True)
class Profile:
    """Perfil completo de inferencia."""

    name: str
    detector: DetectorConfig
    ocr: OcrConfig
    plate_min_height: int
    plate_max_height: int
    legend_fraction: float
    legend_min_height: int
    legend_max_height: int
    min_ocr_confidence: float
    ambiguity_margin: float
    ambiguity_iou: float
    plate_fraction: float = 0.72
    notes: str = ""
    min_legend_confidence: float = DEFAULT_MIN_LEGEND_CONFIDENCE


_LITE = Profile(
    name="lite",
    detector=DetectorConfig(
        weights=YOLOV8N_LICENSE_PLATE,
        image_size=640,
        confidence=0.25,
        iou=0.45,
    ),
    ocr=OcrConfig(),
    plate_min_height=128,
    plate_max_height=256,
    legend_fraction=0.34,
    legend_min_height=96,
    legend_max_height=128,
    min_ocr_confidence=0.55,
    ambiguity_margin=0.15,
    ambiguity_iou=0.30,
    notes=(
        "YOLOv8n con pesos de placa y EasyOCR en CPU. Perfil inicial para "
        "equipos de recursos limitados y candidato para el despliegue."
    ),
)

_FULL = Profile(
    name="full",
    detector=DetectorConfig(
        weights=YOLOV8M_LICENSE_PLATE,
        image_size=640,
        confidence=0.30,
        iou=0.50,
    ),
    ocr=OcrConfig(engine="paddleocr"),
    plate_min_height=192,
    plate_max_height=320,
    legend_fraction=0.34,
    legend_min_height=128,
    legend_max_height=160,
    min_ocr_confidence=0.60,
    min_legend_confidence=0.60,
    ambiguity_margin=0.15,
    ambiguity_iou=0.30,
    notes=(
        "YOLOv8m con resolución de entrada 640 y PaddleOCR en CPU. El motor "
        "de OCR de este perfil se eligió por evaluación local: PaddleOCR "
        "obtuvo 6/6 matrículas exactas con 467 ms de latencia media frente a "
        "5/6 y unos 14 s de EasyOCR. El detector YOLOv8m conservó 7/8 "
        "detecciones en fotogramas colombianos a 640; a 1280 bajó a 6/8, por "
        "eso el perfil usa 640. Las pruebas están en evidence/."
    ),
)

_ULTRALITE = replace(
    _LITE,
    name="ultralite",
    detector=replace(
        _LITE.detector,
        weights=YOLOV8N_ONNX_LICENSE_PLATE,
        image_size=ULTRALITE_IMAGE_SIZE,
        engine="onnxruntime",
    ),
    ocr=OcrConfig(engine="rapidocr"),
    notes="YOLOv8n ONNX y PP-OCRv4 mobile en CPU con ONNX Runtime.",
)

_BASE_PROFILES = {"lite": _LITE, "full": _FULL, "ultralite": _ULTRALITE}


@dataclass(frozen=True)
class VisionSettings:
    """Configuración leída del entorno, sin secretos ni datos personales."""

    profile: str = DEFAULT_PROFILE
    weights_dir: Path = DEFAULT_WEIGHTS_DIR
    allow_weights_download: bool = True
    max_upload_bytes: int = 8 * 1024 * 1024
    max_image_pixels: int = 16_000_000
    ocr_langs: tuple[str, ...] = ("en",)
    ocr_gpu: bool = False
    weights_url: str | None = None
    weights_sha256: str | None = None
    env_names: tuple[str, ...] = field(default=(), compare=False)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> VisionSettings:
        source = os.environ if env is None else env
        profile = source.get(PROFILE_ENV, DEFAULT_PROFILE).strip() or (DEFAULT_PROFILE)
        profile = profile.lower()
        if profile not in _BASE_PROFILES:
            known = ", ".join(PROFILE_NAMES)
            raise ProfileError(
                f"Perfil de inferencia desconocido: {profile!r}. "
                f"Valores admitidos: {known}."
            )

        upper = profile.upper()
        weights_url = _clean(source.get(f"AUTOVISION_WEIGHTS_{upper}_URL"))
        weights_sha256 = _clean(source.get(f"AUTOVISION_WEIGHTS_{upper}_SHA256"))
        if (weights_url is None) != (weights_sha256 is None) and not (
            profile == "ultralite" and weights_sha256 is not None
        ):
            raise ProfileError(
                f"Para {profile} define juntos AUTOVISION_WEIGHTS_{upper}_URL "
                f"y AUTOVISION_WEIGHTS_{upper}_SHA256."
            )

        langs = _parse_langs(source.get("AUTOVISION_OCR_LANGS"))
        weights_dir = Path(
            _clean(source.get("AUTOVISION_WEIGHTS_DIR")) or DEFAULT_WEIGHTS_DIR
        ).expanduser()

        return cls(
            profile=profile,
            weights_dir=weights_dir,
            allow_weights_download=_parse_bool(
                source.get("AUTOVISION_ALLOW_WEIGHTS_DOWNLOAD"), True
            ),
            max_upload_bytes=_parse_int(
                source.get("AUTOVISION_MAX_UPLOAD_BYTES"),
                8 * 1024 * 1024,
                "AUTOVISION_MAX_UPLOAD_BYTES",
            ),
            max_image_pixels=_parse_int(
                source.get("AUTOVISION_MAX_IMAGE_PIXELS"),
                16_000_000,
                "AUTOVISION_MAX_IMAGE_PIXELS",
            ),
            ocr_langs=langs,
            ocr_gpu=_parse_bool(source.get("AUTOVISION_OCR_GPU"), False),
            weights_url=weights_url,
            weights_sha256=weights_sha256,
            env_names=tuple(sorted(source.keys())),
        )


def load_profile(settings: VisionSettings | None = None) -> Profile:
    """Resuelve el perfil activo y aplica los ajustes del entorno."""

    config = settings or VisionSettings.from_env()
    base = _BASE_PROFILES.get(config.profile)
    if base is None:
        known = ", ".join(PROFILE_NAMES)
        raise ProfileError(
            f"Perfil de inferencia desconocido: {config.profile!r}. "
            f"Valores admitidos: {known}."
        )

    weights = base.detector.weights
    if config.weights_sha256 is not None and (config.weights_url is not None or config.profile == "ultralite"):
        weights = replace(
            weights,
            url=config.weights_url or weights.url,
            sha256=config.weights_sha256.lower(),
        )

    ocr = replace(
        base.ocr,
        langs=config.ocr_langs,
        gpu=config.ocr_gpu,
        model_dir=config.weights_dir / base.ocr.engine,
        download_enabled=base.ocr.download_enabled and config.allow_weights_download,
    )
    detector = replace(base.detector, weights=weights)
    return replace(base, detector=detector, ocr=ocr)


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None or not value.strip():
        return default
    return value.strip().lower() in TRUTHY


def _parse_int(value: str | None, default: int, name: str) -> int:
    if value is None or not value.strip():
        return default
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ProfileError(f"{name} debe ser un entero.") from exc
    if parsed <= 0:
        raise ProfileError(f"{name} debe ser mayor que cero.")
    return parsed


def _parse_langs(value: str | None) -> tuple[str, ...]:
    if value is None or not value.strip():
        return ("en",)
    langs = tuple(item.strip().lower() for item in value.split(",") if item.strip())
    if not langs:
        raise ProfileError("AUTOVISION_OCR_LANGS no contiene idiomas.")
    return langs
