#!/usr/bin/env python3
"""Genera placas ficticias y sus etiquetas para evaluar el perfil de visión.

Las imágenes se crean en memoria y se guardan en la carpeta indicada. No
contienen matrículas, nombres ni fotogramas reales.

Ejemplo:

    python -m app.vision.samples --output /tmp/autovision-placas
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SIZE = (640, 220)
WHITE = (245, 245, 245)
YELLOW = (252, 205, 0)
FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in FONT_CANDIDATES:
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def make_plate(
    text: str,
    legend: str | None,
    *,
    background: tuple[int, int, int] = WHITE,
    glare: float = 0.0,
    blur: float = 0.0,
) -> Image.Image:
    image = Image.new("RGB", SIZE, background)
    draw = ImageDraw.Draw(image)
    draw.text(
        (SIZE[0] / 2, SIZE[1] * 0.35),
        text,
        fill=(18, 18, 18),
        font=_font(int(SIZE[1] * 0.42)),
        anchor="mm",
    )
    if legend:
        draw.text(
            (SIZE[0] / 2, SIZE[1] * 0.82),
            legend,
            fill=(18, 18, 18),
            font=_font(int(SIZE[1] * 0.18)),
            anchor="mm",
        )
    if glare > 0:
        white = Image.new("RGB", SIZE, (255, 255, 255))
        image = Image.blend(image, white, glare)
    if blur > 0:
        image = image.filter(ImageFilter.GaussianBlur(blur))
    return image


CASES: tuple[dict[str, Any], ...] = (
    {
        "file": "01_blanca_bogota.png",
        "text": "ABC123",
        "legend": "BOGOTA",
        "background": WHITE,
        "plate": "ABC123",
        "municipality": "Bogotá D.C.",
        "service": "publico",
        "note": "Caso claro: fondo blanco y leyenda con localidad.",
    },
    {
        "file": "02_amarilla_medellin.png",
        "text": "XYZ78D",
        "legend": "MEDELLIN",
        "background": YELLOW,
        "plate": "XYZ78D",
        "municipality": "Medellín",
        "service": "indeterminado",
        "note": (
            "Formato de moto sobre amarillo. EasyOCR puede confundir 7 con Z; "
            "la lectura queda no concluyente y el operario corrige."
        ),
    },
    {
        "file": "03_blanca_colombia.png",
        "text": "QWE456",
        "legend": "COLOMBIA",
        "background": WHITE,
        "plate": "QWE456",
        "municipality": None,
        "service": "publico",
        "note": "La leyenda COLOMBIA no identifica municipio.",
    },
    {
        "file": "04_sin_leyenda.png",
        "text": "JKL321",
        "legend": None,
        "background": YELLOW,
        "plate": "JKL321",
        "municipality": None,
        "service": "indeterminado",
        "note": "Sin texto inferior y fondo amarillo.",
    },
    {
        "file": "05_reflejo.png",
        "text": "MNO789",
        "legend": "CALI",
        "background": WHITE,
        "plate": "MNO789",
        "service": "indeterminado",
        "glare": 0.35,
        "note": "Reflejo: el servicio y la leyenda quedan indeterminados.",
    },
    {
        "file": "06_desenfocada.png",
        "text": "PQR654",
        "legend": "BOGOTA",
        "background": WHITE,
        "plate": "PQR654",
        "service": "publico",
        "blur": 3.0,
        "note": "Caso difícil: desenfoque para registrar errores de OCR.",
    },
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Carpeta donde se escriben las placas y labels.json.",
    )
    args = parser.parse_args(argv)

    args.output.mkdir(parents=True, exist_ok=True)
    samples = []
    for case in CASES:
        image = make_plate(
            case["text"],
            case["legend"],
            background=case["background"],
            glare=case.get("glare", 0.0),
            blur=case.get("blur", 0.0),
        )
        image.save(args.output / case["file"])
        sample = {
            "file": case["file"],
            "plate": case["plate"],
            "bbox": [0, 0, SIZE[0], SIZE[1]],
            "service": case["service"],
            "note": case["note"],
        }
        if "municipality" in case:
            sample["municipality"] = case["municipality"]
        samples.append(sample)

    payload = {
        "description": (
            "Placas ficticias generadas para la evaluación del hito "
            "feat(ai-core). No contienen datos reales."
        ),
        "images": samples,
    }
    (args.output / "labels.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"{len(samples)} placas de prueba en {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
