"""Validación y decodificación del fotograma recibido.

Los límites de tamaño, formato y dimensiones se aplican antes de inferir.
El resultado siempre es una imagen RGB en memoria: no se guardan fotogramas
ni recortes en disco.
"""

from __future__ import annotations

from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from .errors import InvalidImage

ALLOWED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
ALLOWED_CONTENT_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
MIN_SIDE = 24
INVALID_DIMENSIONS_MESSAGE = "La imagen excede las dimensiones admitidas."


def decode_image(
    data: bytes,
    *,
    max_bytes: int,
    max_pixels: int,
    content_type: str | None = None,
) -> Image.Image:
    """Decodifica y normaliza un fotograma admitido.

    ``content_type`` se comprueba solo si la capa HTTP lo entrega; el formato
    real se valida siempre con la cabecera de la imagen.
    """

    if not isinstance(data, (bytes, bytearray)) or not data:
        raise InvalidImage("El fotograma está vacío.")
    if len(data) > max_bytes:
        raise InvalidImage(
            f"El fotograma excede el límite de {max_bytes // (1024 * 1024)} MiB."
        )
    if content_type is not None:
        media_type = content_type.split(";", 1)[0].strip().lower()
        if media_type not in ALLOWED_CONTENT_TYPES:
            raise InvalidImage(
                f"Tipo de contenido no admitido: {media_type!r}. Usa JPEG, PNG o WEBP."
            )

    try:
        with Image.open(BytesIO(data)) as probe:
            image_format = (probe.format or "").upper()
            width, height = probe.size
    except Image.DecompressionBombError as exc:
        raise InvalidImage(INVALID_DIMENSIONS_MESSAGE) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidImage("El archivo recibido no es una imagen válida.") from exc

    if image_format not in ALLOWED_FORMATS:
        allowed = ", ".join(sorted(ALLOWED_FORMATS))
        raise InvalidImage(
            f"Formato de imagen no admitido: {image_format or 'desconocido'}. "
            f"Usa {allowed}."
        )
    if width < MIN_SIDE or height < MIN_SIDE:
        raise InvalidImage(f"La imagen es demasiado pequeña ({width}x{height}).")
    if width * height > max_pixels:
        raise InvalidImage(f"La imagen excede {max_pixels} píxeles ({width}x{height}).")

    try:
        with Image.open(BytesIO(data)) as opened:
            image = ImageOps.exif_transpose(opened)
            image.load()
            return image if image.mode == "RGB" else image.convert("RGB")
    except Image.DecompressionBombError as exc:
        raise InvalidImage(INVALID_DIMENSIONS_MESSAGE) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidImage("No fue posible decodificar la imagen.") from exc
