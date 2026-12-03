from __future__ import annotations

import numpy as np
import pytest
from app.vision import VisionSettings, load_profile
from app.vision.detector_onnx import _decode_detections
from app.vision.errors import ProfileError
from app.vision.preprocess import BBox
from app.vision.reader import create_reader
from app.vision.weights import YOLOV8N_ONNX_LICENSE_PLATE


def test_ultralite_selects_onnx_and_rapidocr(monkeypatch, tmp_path):
    profile_settings = VisionSettings.from_env(
        {"AUTOVISION_MODEL_PROFILE": "ultralite", "AUTOVISION_ALLOW_WEIGHTS_DOWNLOAD": "false"}
    )
    expected_model = tmp_path / YOLOV8N_ONNX_LICENSE_PLATE.filename
    detector = object()
    recognizer = object()

    def ensure(ref, directory, *, allow_download):
        assert ref == YOLOV8N_ONNX_LICENSE_PLATE
        assert directory == profile_settings.weights_dir
        assert not allow_download
        return expected_model

    def build_detector(config, path):
        assert config.engine == "onnxruntime"
        assert config.image_size == 640
        assert path == expected_model
        return detector

    def build_recognizer(config):
        assert config.engine == "rapidocr"
        assert not config.gpu and not config.download_enabled
        return recognizer

    monkeypatch.setattr("app.vision.reader.ensure_weights", ensure)
    monkeypatch.setattr("app.vision.reader.OnnxPlateDetector", build_detector)
    monkeypatch.setattr("app.vision.reader.create_recognizer", build_recognizer)
    reader = create_reader(profile_settings)
    assert reader._detector is detector
    assert reader._recognizer is recognizer


def test_local_onnx_can_use_exported_hash_but_remote_override_requires_it():
    env = {"AUTOVISION_MODEL_PROFILE": "ultralite"}
    with pytest.raises(ProfileError, match="define juntos"):
        VisionSettings.from_env({**env, "AUTOVISION_WEIGHTS_ULTRALITE_URL": "https://example.org/model.onnx"})
    local_hash = "a" * 64
    config = VisionSettings.from_env({**env, "AUTOVISION_WEIGHTS_ULTRALITE_SHA256": local_hash})
    weights = load_profile(config).detector.weights
    assert weights.url is None and weights.sha256 == local_hash


def test_onnx_decodes_original_frame_and_suppresses_overlapping_boxes():
    config = load_profile(VisionSettings(profile="ultralite")).detector
    predictions = np.array(
        [
            [320, 320, 240, 80, 0.91],
            [324, 322, 240, 80, 0.85],
            [80, 240, 80, 40, 0.80],
            [570, 300, 80, 40, 0.15],
            [300, 300, -80, 40, 0.99],
            [550, 300, 80, 40, np.nan],
        ],
        dtype=np.float32,
    ).T[None]

    detections = _decode_detections(predictions, config, (320, 160), 2.0, 0, 160)

    assert [item.bbox for item in detections] == [
        BBox(100, 60, 220, 100),
        BBox(20, 30, 60, 50),
    ]
    assert [item.confidence for item in detections] == pytest.approx([0.91, 0.80])
