"""Procedencia, descarga y verificación de los pesos de detección.

Las huellas SHA-256 se registran en el manifiesto y se comprueban antes de
cargar el modelo. Una descarga incompleta o alterada nunca llega a la ruta de
escaneo: se descarta el archivo temporal y se informa el error de arranque.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import tempfile
import urllib.error
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path

from .errors import WeightsError

CHUNK_SIZE = 1024 * 1024
HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")
ULTRALITE_ONNX_FILENAME = "yolov8n-license-plate-de-640.onnx"


@dataclass(frozen=True)
class WeightsRef:
    """Artefacto de pesos con su procedencia y su huella verificable."""

    key: str
    filename: str
    url: str | None
    sha256: str
    license: str
    origin: str
    version: str
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.key or not self.key.strip():
            raise WeightsError("El manifiesto de pesos tiene una clave vacía.")
        if not self.filename or Path(self.filename).name != self.filename:
            raise WeightsError(
                f"Nombre de archivo de pesos inválido para {self.key!r}: "
                f"{self.filename!r}. Debe ser un nombre simple."
            )
        if self.url is not None and not self.url.startswith(("https://", "http://", "file://")):
            raise WeightsError(f"La URL de {self.key!r} debe usar http, https o file.")
        if not HASH_PATTERN.match(self.sha256):
            raise WeightsError(
                f"La huella de {self.key!r} debe ser SHA-256 en hexadecimal "
                "minúscula de 64 caracteres."
            )
        if not self.license.strip() or not self.origin.strip():
            raise WeightsError(
                f"Registra la licencia y el origen de los pesos {self.key!r}."
            )


# Perfil `lite`: YOLOv8n entrenado para regiones de placa. El conjunto de
# datos declara dominio público y el repositorio del modelo declara MIT.
YOLOV8N_LICENSE_PLATE = WeightsRef(
    key="yolov8n-license-plate-de",
    filename="yolov8n-license-plate-de.pt",
    url=(
        "https://huggingface.co/manitriesCV/License-Plate-Reader/resolve/main/best.pt"
    ),
    sha256="85f007de4d9c5f300d496ffb7d9fd6ca100a689bc6a22b631707756549b55f97",
    license="MIT (repositorio del modelo); dataset Public Domain",
    origin="Hugging Face: manitriesCV/License-Plate-Reader",
    version=(
        "YOLOv8n, 39 épocas, mAP50 0.992 sobre german-license-plates "
        "(600 imágenes, Roboflow v3)"
    ),
    notes=(
        "Detecta la región de la placa, no el tipo de vehículo. Revisar con "
        "placas colombianas antes de adoptarlo en producción."
    ),
)

YOLOV8N_ONNX_LICENSE_PLATE = replace(
    YOLOV8N_LICENSE_PLATE,
    key="yolov8n-license-plate-de-onnx",
    filename=ULTRALITE_ONNX_FILENAME,
    url=None,
    sha256="e7edf1cdcf103610fd31bd17c8e7cee7db454ca64d3415580442f5d3c3dc4c11",
    version="YOLOv8n original de lite exportado a ONNX FP32, 640 px, opset 17, sin NMS",
)

RAPID_OCR_DETECTION = WeightsRef(
    key="rapidocr-ppocrv4-mobile-det",
    filename="ch_PP-OCRv4_det_mobile.onnx",
    url=(
        "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/"
        "onnx/PP-OCRv4/det/ch_PP-OCRv4_det_mobile.onnx"
    ),
    sha256="d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9",
    license="Apache-2.0 (PaddleOCR)",
    origin="RapidAI/RapidOCR · ModelScope",
    version="PP-OCRv4 mobile, detector de texto en ONNX",
)

RAPID_OCR_RECOGNITION = WeightsRef(
    key="rapidocr-ppocrv4-mobile-en-rec",
    filename="en_PP-OCRv4_rec_mobile.onnx",
    url=(
        "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/"
        "onnx/PP-OCRv4/rec/en_PP-OCRv4_rec_mobile.onnx"
    ),
    sha256="e8770c967605983d1570cdf5352041dfb68fa0c21664f49f47b155abd3e0e318",
    license="Apache-2.0 (PaddleOCR)",
    origin="RapidAI/RapidOCR · ModelScope",
    version="PP-OCRv4 mobile, reconocedor en inglés y alfanuméricos en ONNX",
)


# Perfil `full`: YOLOv8m ajustado para regiones de placa. El repositorio del
# modelo declara AGPL-3.0 y el conjunto de datos de ajuste es de placas de Irán;
# la comparación local con placas colombianas se registra en evidence/.
YOLOV8M_LICENSE_PLATE = WeightsRef(
    key="yolov8m-iran-license-plate",
    filename="yolov8m-iran-license-plate.pt",
    url=(
        "https://huggingface.co/shalchianmh/"
        "Iran_license_plate_detection_YOLOv8m/resolve/main/"
        "YOLOv8m_Iran_license_plate_detection.pt"
    ),
    sha256="bdd33de7fb5d32cc502a922433a0f65af8857b7196759a2dfa77da8ff3477926",
    license="AGPL-3.0",
    origin=("Hugging Face: shalchianmh/Iran_license_plate_detection_YOLOv8m"),
    version=(
        "YOLOv8m, ajuste fino sobre Iran Vehicle Plate Dataset "
        "(Kaggle: samyarr/iranvehicleplatedataset)"
    ),
    notes=(
        "Detecta la región de la placa, no el tipo de vehículo. Se eligió "
        "frente a YOLOv8s y YOLOv8n por la comparación local registrada en "
        "app/vision/evidence/evaluacion-full-deteccion.md."
    ),
)


def available_weights() -> dict[str, WeightsRef]:
    """Artefactos declarados en el manifiesto."""

    return {
        YOLOV8N_LICENSE_PLATE.key: YOLOV8N_LICENSE_PLATE,
        YOLOV8M_LICENSE_PLATE.key: YOLOV8M_LICENSE_PLATE,
    }


def sha256_file(path: Path) -> str:
    """Huella SHA-256 de un archivo, leído por bloques."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_weights(path: Path, expected_sha256: str) -> None:
    """Comprueba la huella; falla con ``WeightsError`` si no coincide."""

    if not path.is_file():
        raise WeightsError(f"No existe el archivo de pesos {path.name}.")
    actual = sha256_file(path)
    if actual != expected_sha256:
        raise WeightsError(
            f"La huella de {path.name} no coincide. Esperada "
            f"{expected_sha256[:12]}…, obtenida {actual[:12]}…."
        )


def _download(ref: WeightsRef, destination: Path, timeout: float) -> None:
    if ref.url is None:
        raise WeightsError(f"No hay URL para {ref.key}. Prepara el artefacto local antes de arrancar.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp_name: str | None = None
    try:
        with urllib.request.urlopen(ref.url, timeout=timeout) as response:
            status = getattr(response, "status", None)
            if status is not None and status != 200:
                raise WeightsError(f"La descarga de {ref.key} respondió {status}.")
            with tempfile.NamedTemporaryFile(
                dir=destination.parent,
                prefix=f".{destination.name}.",
                suffix=".part",
                delete=False,
            ) as handle:
                tmp_name = handle.name
                for chunk in iter(lambda: response.read(CHUNK_SIZE), b""):
                    handle.write(chunk)
        tmp_path = Path(tmp_name)
        verify_weights(tmp_path, ref.sha256)
        os.replace(tmp_path, destination)
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise WeightsError(
            f"No se pudieron obtener los pesos {ref.key} desde {ref.url}: {exc}."
        ) from exc
    finally:
        if tmp_name is not None:
            Path(tmp_name).unlink(missing_ok=True)


def ensure_weights(
    ref: WeightsRef,
    directory: Path,
    *,
    allow_download: bool = True,
    timeout: float = 60.0,
) -> Path:
    """Devuelve la ruta local de los pesos, descargándolos si hace falta.

    Si el archivo existe se verifica igualmente su huella. Con
    ``allow_download=False`` un artefacto ausente produce ``WeightsError``,
    comportamiento útil para probar el arranque sin red.
    """

    destination = directory / ref.filename
    if destination.is_file():
        verify_weights(destination, ref.sha256)
        return destination
    if not allow_download:
        raise WeightsError(
            f"Faltan los pesos {ref.key} en {directory} y la descarga está "
            "deshabilitada."
        )
    _download(ref, destination, timeout)
    verify_weights(destination, ref.sha256)
    return destination


def describe(weights: Iterable[WeightsRef]) -> str:
    """Tabla de texto con la procedencia registrada de cada artefacto."""

    lines = ["Artefacto | Versión | Licencia | SHA-256 | Origen"]
    for ref in weights:
        lines.append(
            f"{ref.key} | {ref.version} | {ref.license} | "
            f"{ref.sha256[:12]}… | {ref.origin}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """CLI de apoyo: ``python -m app.vision.weights --help``."""

    parser = argparse.ArgumentParser(
        description="Consulta o descarga los pesos declarados de AutoVision."
    )
    parser.add_argument(
        "--fetch",
        metavar="CLAVE",
        help="Descarga y verifica un artefacto; usa 'all' para todos.",
    )
    parser.add_argument(
        "--directory",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "weights",
        help="Carpeta local de pesos (por defecto backend/weights).",
    )
    parser.add_argument(
        "--record",
        type=Path,
        metavar="ARCHIVO",
        help="Calcula la huella de un archivo local para fijarla en el manifiesto.",
    )
    args = parser.parse_args(argv)

    if args.record is not None:
        if not args.record.is_file():
            parser.error(f"No existe el archivo {args.record}.")
        print(sha256_file(args.record))
        return 0

    manifest = available_weights()
    if args.fetch is None:
        print(describe(manifest.values()))
        return 0

    selected = (
        list(manifest.values()) if args.fetch == "all" else [manifest.get(args.fetch)]
    )
    if any(ref is None for ref in selected):
        known = ", ".join(sorted(manifest))
        parser.error(f"Artefacto desconocido. Opciones: {known} o all.")
    for ref in selected:
        path = ensure_weights(ref, args.directory)
        print(f"{ref.key}: {path} ({ref.sha256[:12]}…)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
