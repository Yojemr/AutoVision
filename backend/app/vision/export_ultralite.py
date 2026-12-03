"""Exporta a ONNX los pesos verificados de YOLOv8n en un entorno de preparación."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from .profiles import DEFAULT_WEIGHTS_DIR, ULTRALITE_IMAGE_SIZE
from .weights import (
    ULTRALITE_ONNX_FILENAME,
    YOLOV8N_LICENSE_PLATE,
    ensure_weights,
    sha256_file,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_WEIGHTS_DIR)
    parser.add_argument("--no-download", action="store_true")
    args = parser.parse_args()
    weights = ensure_weights(
        YOLOV8N_LICENSE_PLATE, args.directory, allow_download=not args.no_download
    )

    os.environ["ULTRALYTICS_SAFE_LOAD"] = "true"
    os.environ["YOLO_AUTOINSTALL"] = "false"
    os.environ.setdefault("YOLO_CONFIG_DIR", str(args.directory / "ultralytics"))
    import onnx
    from ultralytics import YOLO

    exported = Path(
        YOLO(str(weights), task="detect").export(
            format="onnx", device="cpu", imgsz=ULTRALITE_IMAGE_SIZE, batch=1,
            dynamic=False, simplify=False, half=False, nms=False, opset=17,
        )
    )
    graph = onnx.load(exported)
    for index in reversed(range(len(graph.metadata_props))):
        if graph.metadata_props[index].key == "date":
            del graph.metadata_props[index]
    onnx.checker.check_model(graph)
    destination = args.directory / ULTRALITE_ONNX_FILENAME
    onnx.save(graph, destination)
    if exported != destination:
        exported.unlink()
    print(f"{destination.name}\nAUTOVISION_WEIGHTS_ULTRALITE_SHA256={sha256_file(destination)}")


if __name__ == "__main__":
    main()
