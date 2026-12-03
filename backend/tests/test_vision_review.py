import json
import sys
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.vision.detector import Detection
from app.vision.errors import InvalidImage
from app.vision.image_input import decode_image
from app.vision.ocr import TextLine
from app.vision.preprocess import BBox
from app.vision.profiles import VisionSettings, load_profile
from app.vision.reader import PlateReader, select_detection
from PIL import Image


class LegendOcr:
    def __init__(self, confidence, *, legend="BOGOTA"):
        self.confidence = confidence
        self.legend = legend

    def read(self, image, *, allowlist=None, context="plate"):
        if context == "legend":
            return [TextLine(self.legend, self.confidence)]
        return [TextLine("ABC123", 0.95)]


@pytest.mark.parametrize(
    ("profile_name", "confidence", "expected_status", "expected_municipality"),
    [
        ("lite", 0.01, "undetermined", None),
        ("lite", 0.55, "read", "Bogotá D.C."),
        ("full", 0.59, "undetermined", None),
        ("full", 0.60, "read", "Bogotá D.C."),
    ],
)
def test_municipality_requires_confident_legend(
    profile_name, confidence, expected_status, expected_municipality
):
    profile = load_profile(VisionSettings(profile=profile_name))
    detector = SimpleNamespace(detect=lambda image: [])
    reader = PlateReader(profile, detector, LegendOcr(confidence))
    image = Image.new("RGB", (420, 240), "white")

    result = reader.read_region(image, BBox(30, 35, 150, 90))

    assert result.plate == "ABC123"
    assert result.status == "ok"
    assert result.legend.text == "BOGOTA"
    assert result.legend.confidence == confidence
    assert result.legend.status == expected_status
    assert result.legend.municipality == expected_municipality


@pytest.mark.parametrize(
    ("text", "status", "municipality"),
    [
        ("BOGOTA MEDELLIN", "undetermined", None),
        ("BOGOTA DC BOGOTA", "read", "Bogotá D.C."),
        ("SAN ANDRES Y PROVIDENCIA", "read", "San Andrés"),
    ],
)
def test_municipality_remains_uncertain_for_distinct_recognized_places(
    text, status, municipality
):
    profile = load_profile(VisionSettings(profile="full"))
    detector = SimpleNamespace(detect=lambda image: [])
    reader = PlateReader(profile, detector, LegendOcr(0.95, legend=text))
    image = Image.new("RGB", (420, 240), "white")

    result = reader.read_region(image, BBox(30, 35, 150, 90))

    assert result.legend.text == text
    assert result.legend.confidence == 0.95
    assert result.legend.status == status
    assert result.legend.municipality == municipality


@pytest.mark.parametrize("during_decode", [False, True], ids=["probe", "decode"])
def test_image_dimension_guard_returns_invalid_image(monkeypatch, during_decode):
    buffer = BytesIO()
    Image.new("RGB", (48, 32), "white").save(buffer, format="PNG")
    data = buffer.getvalue()
    blocked = Image.DecompressionBombError("rechazo de dimensiones simulado")
    steps = [Image.open(BytesIO(data)), blocked] if during_decode else [blocked]
    monkeypatch.setattr(Image, "open", Mock(side_effect=steps))

    with pytest.raises(InvalidImage) as error:
        decode_image(data, max_bytes=4096, max_pixels=4096, content_type="image/png")

    assert error.value.code == "imagen_invalida"
    assert error.value.__cause__ is blocked


@pytest.mark.parametrize(
    ("profile_name", "engine", "weights_key"),
    [
        ("lite", "easyocr", "yolov8n-license-plate-de"),
        ("full", "paddleocr", "yolov8m-iran-license-plate"),
    ],
)
def test_profiles_load_only_their_detector_and_ocr(profile_name, engine, weights_key):
    profile = load_profile(VisionSettings(profile=profile_name))

    assert profile.ocr.engine == engine
    assert profile.detector.weights.key == weights_key
    if profile_name == "full":
        assert "YOLOv8m" in profile.detector.weights.version


def test_unknown_ocr_engine_fails_before_loading_models():
    from app.vision.errors import ProfileError
    from app.vision.ocr import create_recognizer
    from app.vision.profiles import OcrConfig

    with pytest.raises(ProfileError, match="Motor de OCR desconocido"):
        create_recognizer(OcrConfig(engine="otro"))


@pytest.mark.parametrize(("confidence", "ambiguous"), [(0.88, True), (0.55, False)])
def test_duplicate_detection_preserves_ambiguity_of_comparable_plates(
    confidence, ambiguous
):
    primary = Detection(BBox(30, 35, 150, 90), 0.91)
    duplicate = Detection(BBox(87, 35, 207, 90), 0.90)
    separate = Detection(BBox(230, 115, 350, 170), confidence)

    selected = select_detection(
        [separate, duplicate, primary], margin=0.15, iou_limit=0.30
    )

    assert selected is (None if ambiguous else primary)


@pytest.mark.parametrize("with_bbox", [False, True], ids=["unboxed", "mixed-labels"])
def test_end_to_end_metrics_include_labelled_scan_failures(tmp_path, with_bbox):
    from app.vision.evaluation import _summary, evaluate

    box = BBox(30, 35, 150, 90)
    detection = Detection(box, 0.91)

    def detect(image):
        return [detection] if image.getpixel((0, 0)) == (238, 238, 238) else []

    profile = load_profile(VisionSettings(profile="lite"))
    reader = PlateReader(profile, SimpleNamespace(detect=detect), LegendOcr(0.95))
    Image.new("RGB", (420, 240), (238, 238, 238)).save(tmp_path / "found.png")
    Image.new("RGB", (420, 240), "black").save(tmp_path / "missed.png")
    labels = [
        {
            "file": name,
            "plate": "ABC123",
            "municipality": "Bogotá D.C.",
            "service": "publico",
        }
        for name in ("found.png", "missed.png")
    ]
    if with_bbox:
        labels[1]["bbox"] = [30, 35, 150, 90]
    labels.append({"file": "missed.png"})

    rows = evaluate(labels, tmp_path, reader, mode="fotograma completo")
    summary = _summary(rows, {}, profile.name)

    assert summary["errors"] == 2
    assert summary["plate"] == {
        "evaluated": 2,
        "exact": 1,
        "accuracy": 0.5,
        "mean_cer": 0.5,
    }
    for metric in ("legend", "service"):
        assert summary[metric]["evaluated"] == 2
        assert summary[metric]["accuracy"] == 0.5
    assert summary["latency_ms"]["mean"] == rows[0]["latency_ms"]


@pytest.mark.parametrize("use_bbox", [True, False], ids=["crop", "full-frame"])
@pytest.mark.parametrize(
    ("env_download", "no_download", "allow_download"),
    [(None, False, True), ("true", True, False), ("false", False, False)],
    ids=["default", "flag", "environment"],
)
def test_evaluation_applies_download_policy(
    tmp_path, monkeypatch, use_bbox, env_download, no_download, allow_download
):
    from app.vision import evaluation
    from app.vision import reader as reader_module
    from app.vision.errors import ProfileError

    monkeypatch.setenv("AUTOVISION_MODEL_PROFILE", "lite")
    monkeypatch.delenv("AUTOVISION_ALLOW_WEIGHTS_DOWNLOAD", raising=False)
    if env_download is not None:
        monkeypatch.setenv("AUTOVISION_ALLOW_WEIGHTS_DOWNLOAD", env_download)

    sample = {"file": "sample.png", "plate": "ABC123"}
    if use_bbox:
        sample["bbox"] = [30, 35, 150, 90]
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps([sample]), encoding="utf-8")
    model_dir = tmp_path / "models"
    detector_policies = []
    ocr_policies = []

    def cached_detector(ref, directory, *, allow_download):
        detector_policies.append(allow_download)
        return directory / ref.filename

    def missing_ocr(langs, *, download_enabled, **kwargs):
        ocr_policies.append(download_enabled)
        raise FileNotFoundError("modelo OCR ausente")

    monkeypatch.setattr(reader_module, "ensure_weights", cached_detector)
    monkeypatch.setattr(reader_module, "YoloPlateDetector", lambda *_: object())
    monkeypatch.setitem(sys.modules, "easyocr", SimpleNamespace(Reader=missing_ocr))

    args = [
        "--images",
        str(tmp_path),
        "--labels",
        str(labels),
        "--weights-dir",
        str(model_dir),
    ]
    if no_download:
        args.append("--no-download")

    with pytest.raises(ProfileError, match="modelo OCR ausente"):
        evaluation.main(args)

    assert detector_policies == ([] if use_bbox else [allow_download])
    assert ocr_policies == [allow_download]


@pytest.mark.parametrize("use_cli_overrides", [False, True], ids=["env", "cli"])
def test_evaluation_preserves_environment_settings(tmp_path, monkeypatch, use_cli_overrides):
    from app.vision import evaluation
    from app.vision.errors import ProfileError

    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps([{"file": "sample.png"}]), encoding="utf-8")
    env_weights = tmp_path / "env-models"
    cli_weights = tmp_path / "cli-models"
    monkeypatch.setenv("AUTOVISION_MODEL_PROFILE", "full")
    monkeypatch.setenv("AUTOVISION_WEIGHTS_DIR", str(env_weights))
    monkeypatch.setenv("AUTOVISION_OCR_LANGS", "es,en")
    for profile in ("lite", "full"):
        monkeypatch.setenv(
            f"AUTOVISION_WEIGHTS_{profile.upper()}_URL", f"https://example.invalid/{profile}.pt"
        )
        monkeypatch.setenv(f"AUTOVISION_WEIGHTS_{profile.upper()}_SHA256", "a" * 64)

    received = []

    def capture_settings(settings):
        received.append(settings)
        raise ProfileError("inicio simulado")

    monkeypatch.setattr(evaluation, "create_reader", capture_settings)
    args = ["--images", str(tmp_path), "--labels", str(labels)]
    if use_cli_overrides:
        args.extend(["--profile", "lite", "--weights-dir", str(cli_weights)])

    with pytest.raises(ProfileError, match="inicio simulado"):
        evaluation.main(args)

    settings, = received
    expected_profile = "lite" if use_cli_overrides else "full"
    assert settings.profile == expected_profile
    assert settings.weights_dir == (cli_weights if use_cli_overrides else env_weights)
    assert settings.ocr_langs == ("es", "en")
    assert settings.weights_url == f"https://example.invalid/{expected_profile}.pt"
    assert settings.weights_sha256 == "a" * 64
