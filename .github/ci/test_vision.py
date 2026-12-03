from importlib import import_module
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

VISION = Path(__file__).resolve().parents[2] / "backend/app/vision"


@pytest.fixture
def vision():
    if not (VISION / "reader.py").is_file():
        pytest.skip("El proyecto todavía no incluye un lector de placas")
    return import_module("app.vision.reader")


@pytest.fixture(params=["lite", "full"])
def profile(vision, request):
    settings = vision.VisionSettings.from_env({"AUTOVISION_MODEL_PROFILE": request.param})
    return vision.load_profile(settings)


class Detector:
    def __init__(self, *detections):
        self.detections = detections

    def detect(self, image):
        assert image.size == (420, 240)
        return list(self.detections)


class Ocr:
    def __init__(self, legend="BOGOTA", confidence=0.94):
        self.legend = legend
        self.confidence = confidence

    def read(self, image, *, allowlist=None, context="plate"):
        from app.vision.ocr import TextLine

        assert image.size > 0
        if context == "plate":
            return [TextLine("ABC-123", self.confidence)]
        return [TextLine(self.legend, 0.94)]


def frame(color=(238, 238, 238)):
    image = Image.new("RGB", (420, 240), (35, 45, 55))
    ImageDraw.Draw(image).rectangle((30, 35, 150, 90), fill=color)
    stream = BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


@pytest.mark.parametrize(
    ("legend", "color", "municipality", "service"),
    [
        ("BOGOTA", (238, 238, 238), "Bogotá D.C.", "publico"),
        ("COLOMBIA", (252, 205, 0), None, "indeterminado"),
    ],
)
def test_full_frame_contract(vision, profile, legend, color, municipality, service):
    box = vision.BBox(30, 35, 150, 90)
    reader = vision.PlateReader(profile, Detector(vision.Detection(box, 0.93)), Ocr(legend))

    result = reader.read_bytes(frame(color), content_type="image/png").to_dict()

    assert result["plate"] == "ABC123"
    assert result["status"] == "ok"
    assert result["confidence"] == pytest.approx(0.94)
    assert result["frame_size"] == [420, 240]
    assert result["bbox"] == [28, 34, 152, 91]
    assert result["legend"]["municipality"] == municipality
    assert result["service"]["value"] == service
    assert result["vehicle_type"] == "unknown"


def test_invalid_image_and_no_plate(vision, profile):
    reader = vision.PlateReader(profile, Detector(), Ocr())

    with pytest.raises(vision.InvalidImage):
        reader.read_bytes(b"invalid", content_type="image/png")
    with pytest.raises(vision.NoPlateDetected):
        reader.read_bytes(frame(), content_type="image/png")


def test_uncertain_reading(vision, profile):
    box = vision.BBox(30, 35, 150, 90)
    reader = vision.PlateReader(
        profile, Detector(vision.Detection(box, 0.93)), Ocr(confidence=0.4)
    )

    assert reader.read_bytes(frame()).status == "inconclusive"


def test_duplicate_detection_does_not_mask_two_plates(vision, profile):
    detector = Detector(
        vision.Detection(vision.BBox(30, 35, 150, 90), 0.91),
        vision.Detection(vision.BBox(87, 35, 207, 90), 0.90),
        vision.Detection(vision.BBox(230, 115, 350, 170), 0.88),
    )
    reader = vision.PlateReader(profile, detector, Ocr())

    with pytest.raises(vision.AmbiguousPlates):
        reader.read_bytes(frame(), content_type="image/png")


def test_end_to_end_accuracy_counts_missed_detection(vision):
    evaluation = import_module("app.vision.evaluation")
    rows = [
        {
            "plate_scored": True,
            "exact_match": True,
            "cer": 0.0,
            "latency_ms": 100,
            "legend_ok": None,
            "service_ok": None,
        },
        {
            "plate_scored": True,
            "exact_match": False,
            "cer": 1.0,
            "error": "NoPlateDetected",
        },
    ]

    summary = evaluation._summary(rows, {}, "lite")

    assert summary["plate"]["accuracy"] == pytest.approx(0.5)
