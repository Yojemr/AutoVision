from types import SimpleNamespace

import pytest
from app.vision.ocr import TextLine
from app.vision.preprocess import BBox
from app.vision.profiles import VisionSettings, load_profile
from app.vision.reader import PlateReader
from PIL import Image


class LegendOcr:
    def __init__(self, confidence):
        self.confidence = confidence

    def read(self, image, *, allowlist=None, context="plate"):
        if context == "legend":
            return [TextLine("BOGOTA", self.confidence)]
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
