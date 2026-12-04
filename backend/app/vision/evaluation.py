#!/usr/bin/env python3
"""Evaluación reproducible del perfil de visión.

Mide coincidencia exacta de la matrícula, error por carácter, aciertos de
leyenda y servicio, latencia por etapa, tiempo de carga y memoria máxima.
Las imágenes y las etiquetas deben ser ficticias o estar autorizadas.

Ejemplo:

    python -m app.vision.samples --output /tmp/autovision-placas
    python -m app.vision.evaluation \\
        --images /tmp/autovision-placas \\
        --labels /tmp/autovision-placas/labels.json \\
        --output-json /tmp/autovision-placas/reporte.json \\
        --output-md /tmp/autovision-placas/reporte.md
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import time
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from PIL import Image

from app.vision.errors import VisionError
from app.vision.ocr import create_recognizer, normalize_plate
from app.vision.preprocess import BBox
from app.vision.profiles import PROFILE_NAMES, VisionSettings, load_profile
from app.vision.reader import PlateReader, create_reader
from app.vision.text import normalize_name

INDETERMINATE = "indeterminado"
MODE_LABELLED_CROP = "recorte etiquetado"
MODE_FULL_FRAME = "fotograma completo"


class _UnusedDetector:
    """Detector de relleno cuando se evalúan recortes etiquetados."""

    def detect(self, image: Image.Image):  # pragma: no cover - no se llama
        raise RuntimeError("Esta evaluación no usa detección automática.")


def _levenshtein(first: str, second: str) -> int:
    if not first:
        return len(second)
    if not second:
        return len(first)
    previous = list(range(len(second) + 1))
    for row, first_char in enumerate(first, start=1):
        current = [row]
        for column, second_char in enumerate(second, start=1):
            cost = 0 if first_char == second_char else 1
            current.append(
                min(
                    previous[column] + 1,
                    current[column - 1] + 1,
                    previous[column - 1] + cost,
                )
            )
        previous = current
    return previous[-1]


def _cer(expected: str, predicted: str) -> float:
    if not expected:
        return 0.0 if not predicted else 1.0
    return round(_levenshtein(expected, predicted) / len(expected), 4)


def _load_labels(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    samples = payload.get("images") if isinstance(payload, dict) else payload
    if not isinstance(samples, list) or not samples:
        raise SystemExit("El archivo de etiquetas no contiene muestras.")
    for sample in samples:
        if "file" not in sample:
            raise SystemExit("Cada muestra necesita la clave 'file'.")
    return samples


def _bbox_of(sample: dict[str, Any]) -> BBox | None:
    raw = sample.get("bbox")
    if raw is None:
        return None
    if len(raw) != 4:
        raise SystemExit(f"bbox inválido en {sample['file']}: {raw}")
    return BBox(*(int(value) for value in raw))


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))
    return round(ordered[index], 2)


def _peak_rss_mb() -> float | None:
    try:
        import resource
    except ImportError:
        return None

    divisor = 1024**2 if sys.platform == "darwin" else 1024
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor, 1)


def _versions() -> dict[str, str]:
    versions = {"python": platform.python_version()}
    packages = {
        "torch": ("torch",),
        "easyocr": ("easyocr",),
        "paddleocr": ("paddleocr",),
        "paddle": ("paddlepaddle",),
        "ultralytics": ("ultralytics-opencv-headless", "ultralytics"),
        "onnxruntime": ("onnxruntime",),
        "rapidocr": ("rapidocr",),
        "numpy": ("numpy",),
        "PIL": ("Pillow",),
    }
    for name, distributions in packages.items():
        versions[name] = "no instalado"
        for distribution in distributions:
            try:
                versions[name] = version(distribution)
            except PackageNotFoundError:
                continue
            break
    return versions


def _service_ok(expected: str | None, predicted: str) -> bool | None:
    if expected is None:
        return None
    expected_norm = normalize_name(expected).lower()
    if expected_norm == INDETERMINATE:
        return predicted == INDETERMINATE
    return expected_norm == predicted


def _legend_ok(expected: dict[str, Any], predicted: str | None) -> bool | None:
    if "municipality" not in expected:
        return None
    if expected["municipality"] is None:
        return predicted is None
    if predicted is None:
        return False
    return normalize_name(expected["municipality"]) == normalize_name(predicted)


def evaluate(
    labels: list[dict[str, Any]],
    images_dir: Path,
    reader: PlateReader,
    *,
    mode: str,
) -> list[dict[str, Any]]:
    use_bboxes = mode == MODE_LABELLED_CROP
    rows: list[dict[str, Any]] = []
    for sample in labels:
        path = images_dir / sample["file"]
        plate_scored = "plate" in sample
        expected_plate = normalize_plate(sample["plate"]) if plate_scored else None
        row: dict[str, Any] = {
            "file": sample["file"],
            "mode": mode,
            "plate_scored": plate_scored,
            "expected_plate": expected_plate,
            "expected_service": sample.get("service"),
            "expected_municipality": sample.get("municipality"),
            "note": sample.get("note", ""),
        }
        try:
            with Image.open(path) as opened:
                image = opened.convert("RGB")
            bbox = _bbox_of(sample) if use_bboxes else None
            if use_bboxes and bbox is None:
                raise ValueError(f"Falta bbox en {sample['file']} para evaluar el recorte.")
            started = time.perf_counter()
            result = (
                reader.read_region(image, bbox)
                if bbox is not None
                else reader.read_image(image)
            )
            row["latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
            row["status"] = result.status
            row["predicted_plate"] = result.plate
            row["confidence"] = result.ocr_confidence
            row["predicted_municipality"] = result.legend.municipality
            row["legend_status"] = result.legend.status
            row["service"] = result.service.value
            row["service_candidates"] = list(result.service.candidates)
            row["service_reason"] = result.service.reason
            row["timings_ms"] = result.timings_ms
            row["legend_ok"] = _legend_ok(sample, result.legend.municipality)
            row["service_ok"] = _service_ok(sample.get("service"), result.service.value)
            if plate_scored:
                row["exact_match"] = result.plate == expected_plate
                row["cer"] = _cer(expected_plate, result.plate)
        except (VisionError, OSError, ValueError) as exc:
            row["error"] = str(exc)
            row["exact_match"] = False if plate_scored else None
            row["cer"] = 1.0 if plate_scored else None
            row["legend_ok"] = False if "municipality" in sample else None
            row["service_ok"] = False if sample.get("service") is not None else None
        rows.append(row)
    return rows


def _summary(
    rows: list[dict[str, Any]], load_ms: dict[str, float], profile_name: str
) -> dict[str, Any]:
    valid = [row for row in rows if "error" not in row]
    plate_rows = [row for row in rows if row.get("plate_scored")]
    exact = sum(1 for row in plate_rows if row["exact_match"])
    latencies = [row["latency_ms"] for row in valid]
    legend_rows = [row for row in rows if row.get("legend_ok") is not None]
    service_rows = [row for row in rows if row.get("service_ok") is not None]
    indeterminate = [
        row for row in service_rows if row["expected_service"] == INDETERMINATE
    ]
    clear = [row for row in service_rows if row["expected_service"] != INDETERMINATE]

    def accuracy(items: list[dict[str, Any]], key: str) -> float | None:
        return (
            round(sum(1 for row in items if row[key]) / len(items), 4)
            if items
            else None
        )

    return {
        "profile": profile_name,
        "samples": len(rows),
        "errors": len(rows) - len(valid),
        "plate": {
            "evaluated": len(plate_rows),
            "exact": exact,
            "accuracy": round(exact / len(plate_rows), 4) if plate_rows else None,
            "mean_cer": (
                round(statistics.fmean(row["cer"] for row in plate_rows), 4)
                if plate_rows
                else None
            ),
        },
        "legend": {
            "evaluated": len(legend_rows),
            "accuracy": accuracy(legend_rows, "legend_ok"),
            "clear_cases": sum(
                1 for row in legend_rows if row["expected_municipality"]
            ),
            "indeterminate_cases": sum(
                1 for row in legend_rows if row["expected_municipality"] is None
            ),
        },
        "service": {
            "evaluated": len(service_rows),
            "accuracy": accuracy(service_rows, "service_ok"),
            "clear_cases": len(clear),
            "clear_accuracy": accuracy(clear, "service_ok"),
            "indeterminate_cases": len(indeterminate),
            "indeterminate_accuracy": accuracy(indeterminate, "service_ok"),
        },
        "latency_ms": {
            "mean": round(statistics.fmean(latencies), 2) if latencies else None,
            "p50": _percentile(latencies, 0.50),
            "p95": _percentile(latencies, 0.95),
            "max": round(max(latencies), 2) if latencies else None,
        },
        "load_ms": {key: round(value, 2) for key, value in load_ms.items()},
        "peak_rss_mb": _peak_rss_mb(),
    }


def _markdown(report: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    summary = report["summary"]
    plate = summary["plate"]
    legend = summary["legend"]
    service = summary["service"]
    latency = summary["latency_ms"]
    peak_rss = summary["peak_rss_mb"]
    peak_rss_label = f"{_fmt(peak_rss)} MB" if peak_rss is not None else "—"
    lines = [
        f"# Evaluación del perfil `{summary['profile']}`",
        "",
        f"- Fecha UTC: {report['timestamp']}",
        f"- Modo: {report['mode']}",
        f"- Muestras: {summary['samples']}",
        f"- Errores de escaneo: {summary['errors']}",
        "",
        "## Matrícula (OCR)",
        "",
        "| Métrica | Valor |",
        "| --- | --- |",
        f"| Coincidencia exacta | {plate['exact']}/{plate['evaluated']} ({_pct(plate['accuracy'])}) |",
        f"| CER medio | {_fmt(plate['mean_cer'])} |",
        "",
        "## Leyenda inferior",
        "",
        "| Casos | Acierto |",
        "| --- | --- |",
        f"| Totales | {legend['evaluated']} |",
        f"| Con localidad esperada | {legend['clear_cases']} |",
        f"| Sin determinar esperados | {legend['indeterminate_cases']} |",
        f"| Exactitud | {_pct(legend['accuracy'])} |",
        "",
        "## Tipo de servicio",
        "",
        "| Casos | Exactitud |",
        "| --- | --- |",
        f"| Determinados esperados | {service['clear_cases']} ({_pct(service['clear_accuracy'])}) |",
        f"| Indeterminados esperados | {service['indeterminate_cases']} ({_pct(service['indeterminate_accuracy'])}) |",
        "",
        "## Latencia (ms)",
        "",
        "| Media | p50 | p95 | Máxima |",
        "| --- | --- | --- | --- |",
        f"| {_fmt(latency['mean'])} | {_fmt(latency['p50'])} | {_fmt(latency['p95'])} | {_fmt(latency['max'])} |",
        "",
        "| Carga | ms |",
        "| --- | --- |",
        *[f"| {name} | {_fmt(value)} |" for name, value in summary["load_ms"].items()],
        f"| Memoria máxima del proceso | {peak_rss_label} |",
        "",
        "## Detalle por muestra",
        "",
        "| Archivo | Esperada | Leída | Estado | CER | Conf. | Leyenda | Servicio | ms |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        lines.append(
            "| {file} | {exp} | {pred} | {status} | {cer} | {conf} | {legend} | {service} | {ms} |".format(
                file=row["file"],
                exp=row.get("expected_plate") or "—",
                pred=row.get("predicted_plate") or "—",
                status=row.get("status") or row.get("error", "error"),
                cer=_fmt(row.get("cer")),
                conf=_fmt(row.get("confidence")),
                legend=row.get("predicted_municipality") or "sin determinar",
                service=row.get("service") or "—",
                ms=_fmt(row.get("latency_ms")),
            )
        )
    model = report["model"]
    lines += [
        "",
        "## Procedencia del modelo",
        "",
        f"- Artefacto: `{model['weights']['key']}`",
        f"- Versión: {model['weights']['version']}",
        f"- Licencia: {model['weights']['license']}",
        f"- Origen: {model['weights']['origin']}",
        f"- SHA-256: `{model['weights']['sha256']}`",
        f"- OCR: {model['ocr_engine']} {model['versions'].get(model['ocr_engine'], 'desconocida')} (idiomas: {', '.join(model['ocr_langs'])}, GPU: {model['gpu']})",
        "",
        "Las muestras no incluyen nombres ni datos del padrón.",
        "",
    ]
    return "\n".join(lines)


def _fmt(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.1f} %"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--profile", choices=PROFILE_NAMES)
    parser.add_argument("--weights-dir", type=Path)
    parser.add_argument("--output-json", type=Path)
    parser.add_argument("--output-md", type=Path)
    parser.add_argument(
        "--no-download",
        action="store_true",
        help="No descarga pesos ni modelos de OCR ausentes.",
    )
    args = parser.parse_args(argv)

    labels = _load_labels(args.labels)
    env = os.environ.copy()
    if args.profile:
        env["AUTOVISION_MODEL_PROFILE"] = args.profile
    if args.weights_dir:
        env["AUTOVISION_WEIGHTS_DIR"] = str(args.weights_dir)
    if args.no_download:
        env["AUTOVISION_ALLOW_WEIGHTS_DOWNLOAD"] = "0"
    settings = VisionSettings.from_env(env)
    profile = load_profile(settings)

    use_bboxes = all(_bbox_of(sample) is not None for sample in labels)
    mode = MODE_LABELLED_CROP if use_bboxes else MODE_FULL_FRAME
    load_ms: dict[str, float] = {}

    if use_bboxes:
        started = time.perf_counter()
        recognizer = create_recognizer(profile.ocr)
        load_ms["ocr"] = (time.perf_counter() - started) * 1000
        reader = PlateReader(profile, _UnusedDetector(), recognizer, settings=settings)
    else:
        started = time.perf_counter()
        reader = create_reader(settings)
        load_ms["detector+ocr"] = (time.perf_counter() - started) * 1000

    rows = evaluate(labels, args.images, reader, mode=mode)
    summary = _summary(rows, load_ms, profile.name)
    weights = profile.detector.weights
    report = {
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        "mode": mode,
        "summary": summary,
        "model": {
            "weights": {
                "key": weights.key,
                "version": weights.version,
                "license": weights.license,
                "origin": weights.origin,
                "sha256": weights.sha256,
            },
            "detector_image_size": profile.detector.image_size,
            "ocr_engine": profile.ocr.engine,
            "ocr_langs": list(profile.ocr.langs),
            "gpu": profile.ocr.gpu,
            "versions": _versions(),
        },
        "samples": rows,
    }

    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    markdown = _markdown(report, rows)
    if args.output_md:
        args.output_md.parent.mkdir(parents=True, exist_ok=True)
        args.output_md.write_text(markdown + "\n", encoding="utf-8")

    print(markdown)
    return 0 if summary["errors"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
