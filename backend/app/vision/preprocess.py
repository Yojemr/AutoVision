"""Recorte, geometría y preparación de imágenes para cada etapa.

El OCR trabaja sobre una versión en escala de grises. El color se analiza por
separado, sobre el recorte original, para no perder la evidencia del fondo de
la placa.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageFilter, ImageOps

RING_RATIO = 0.18
DEFAULT_MIN_SIDE = 4


def _clamp(value: float, low: int, high: int) -> int:
    return max(low, min(high, round(value)))


@dataclass(frozen=True)
class BBox:
    """Rectángulo en píxeles con ``x2``/``y2`` exclusivos."""

    x1: int
    y1: int
    x2: int
    y2: int

    @property
    def width(self) -> int:
        return max(0, self.x2 - self.x1)

    @property
    def height(self) -> int:
        return max(0, self.y2 - self.y1)

    @property
    def area(self) -> int:
        return self.width * self.height

    def is_valid(self, min_side: int = DEFAULT_MIN_SIDE) -> bool:
        return self.width >= min_side and self.height >= min_side

    def as_tuple(self) -> tuple[int, int, int, int]:
        return (self.x1, self.y1, self.x2, self.y2)

    def clip(self, width: int, height: int) -> BBox:
        x1 = _clamp(self.x1, 0, width)
        y1 = _clamp(self.y1, 0, height)
        x2 = _clamp(self.x2, 0, width)
        y2 = _clamp(self.y2, 0, height)
        return BBox(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))

    def pad(self, ratio: float, width: int, height: int) -> BBox:
        pad_x = self.width * ratio
        pad_y = self.height * ratio
        return BBox(
            x1=_clamp(self.x1 - pad_x, 0, width),
            y1=_clamp(self.y1 - pad_y, 0, height),
            x2=_clamp(self.x2 + pad_x, 0, width),
            y2=_clamp(self.y2 + pad_y, 0, height),
        )

    def iou(self, other: BBox) -> float:
        inter_x1 = max(self.x1, other.x1)
        inter_y1 = max(self.y1, other.y1)
        inter_x2 = min(self.x2, other.x2)
        inter_y2 = min(self.y2, other.y2)
        intersection = max(0, inter_x2 - inter_x1) * max(0, inter_y2 - inter_y1)
        union = self.area + other.area - intersection
        return 0.0 if union <= 0 else intersection / union


def crop_rgb(image: Image.Image, bbox: BBox) -> Image.Image:
    """Recorte en color dentro de los límites de la imagen."""

    clipped = bbox.clip(image.width, image.height)
    if not clipped.is_valid(1):
        return Image.new("RGB", (1, 1), "black")
    return image.crop(clipped.as_tuple())


def _resize_height(
    image: Image.Image, min_height: int, max_height: int | None = None
) -> Image.Image:
    """Ajusta la altura al rango pedido, conservando la proporción."""

    if image.height <= 0:
        return image
    target = image.height
    if target < min_height:
        target = min_height
    elif max_height is not None and target > max_height:
        target = max_height
    if target == image.height:
        return image
    scale = target / image.height
    size = (
        max(1, round(image.width * scale)),
        max(1, target),
    )
    return image.resize(size, Image.LANCZOS)


def prepare_plate_crop(
    crop: Image.Image,
    min_height: int,
    *,
    fraction: float = 1.0,
    max_height: int | None = None,
) -> np.ndarray:
    """Versión en escala de grises para el OCR de la matrícula.

    ``fraction`` permite excluir la franja inferior cuando el OCR mezcla la
    leyenda con la matrícula en una sola línea. ``max_height`` limita el
    aumento de recortes de alta resolución para acotar el costo del OCR.
    """

    if fraction < 1.0:
        height = max(1, round(crop.height * fraction))
        crop = crop.crop((0, 0, crop.width, height))
    gray = ImageOps.grayscale(crop)
    gray = ImageOps.autocontrast(gray, cutoff=1)
    gray = _resize_height(gray, min_height, max_height)
    return np.asarray(gray.convert("RGB"), dtype=np.uint8)


def prepare_legend_crop(
    crop: Image.Image,
    *,
    fraction: float,
    min_height: int,
    max_height: int | None = None,
) -> np.ndarray:
    """Texto inferior en escala de grises, con realce y aumento propios."""

    height = max(1, round(crop.height * fraction))
    strip = crop.crop((0, max(0, crop.height - height), crop.width, crop.height))
    gray = ImageOps.grayscale(strip)
    gray = ImageOps.autocontrast(gray, cutoff=1)
    gray = _resize_height(gray, min_height, max_height)
    gray = gray.filter(ImageFilter.SHARPEN)
    return np.asarray(gray.convert("RGB"), dtype=np.uint8)


@dataclass(frozen=True)
class BackgroundStats:
    """Medidas de color del borde del recorte de placa."""

    pixels: int
    white_fraction: float
    yellow_fraction: float
    glare_fraction: float
    dark_fraction: float
    mean_saturation: float
    mean_value: float


def _ring_mask(height: int, width: int) -> np.ndarray:
    ring_x = max(1, round(width * RING_RATIO))
    ring_y = max(1, round(height * RING_RATIO))
    mask = np.zeros((height, width), dtype=bool)
    mask[:ring_y, :] = True
    mask[-ring_y:, :] = True
    mask[:, :ring_x] = True
    mask[:, -ring_x:] = True
    if not mask.any():  # pragma: no cover - imágenes de 1 px
        mask[:] = True
    return mask


def _hsv(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    data = rgb.astype(np.float32) / 255.0
    red, green, blue = data[..., 0], data[..., 1], data[..., 2]
    max_c = data.max(axis=2)
    min_c = data.min(axis=2)
    delta = max_c - min_c
    saturation = np.divide(delta, max_c, out=np.zeros_like(delta), where=max_c > 0)
    hue = np.zeros_like(max_c)
    safe = delta > 0
    red_max = safe & (max_c == red)
    green_max = safe & (max_c == green) & ~red_max
    blue_max = safe & ~red_max & ~green_max
    hue[red_max] = 60 * ((green[red_max] - blue[red_max]) / delta[red_max]) % 360
    hue[green_max] = 60 * ((blue[green_max] - red[green_max]) / delta[green_max] + 2)
    hue[blue_max] = 60 * ((red[blue_max] - green[blue_max]) / delta[blue_max] + 4)
    return hue, saturation, max_c


def background_stats(crop: Image.Image) -> BackgroundStats:
    """Fracciones de blanco, amarillo, reflejo y oscuro en el borde.

    Se analiza el marco del recorte para evitar los caracteres de la
    matrícula. El resultado es solo una medida; la interpretación vive en
    ``service.py``.
    """

    rgb = np.asarray(crop.convert("RGB"), dtype=np.uint8)
    if rgb.ndim != 3 or rgb.shape[0] == 0 or rgb.shape[1] == 0:
        return BackgroundStats(0, 0, 0, 0, 0, 0, 0)

    ring = _ring_mask(rgb.shape[0], rgb.shape[1])
    hue, saturation, value = _hsv(rgb)
    hue, saturation, value = hue[ring], saturation[ring], value[ring]
    total = int(ring.sum())
    if total == 0:  # pragma: no cover - cubierto por _ring_mask
        return BackgroundStats(0, 0, 0, 0, 0, 0, 0)

    white = (value >= 0.55) & (saturation <= 0.25)
    yellow = (hue >= 35) & (hue <= 70) & (saturation >= 0.45) & (value >= 0.40)
    # Un fondo saturado y brillante (por ejemplo amarillo) no es un reflejo:
    # solo la pérdida de saturación con valor máximo indica sobreexposición.
    glare = (value >= 0.97) & (saturation <= 0.10)
    dark = value <= 0.25

    return BackgroundStats(
        pixels=total,
        white_fraction=float(white.mean()),
        yellow_fraction=float(yellow.mean()),
        glare_fraction=float(glare.mean()),
        dark_fraction=float(dark.mean()),
        mean_saturation=float(saturation.mean()),
        mean_value=float(value.mean()),
    )
