"""Contrato HTTP del escaneo con el lector de visión y motores simulados."""

from base64 import b64decode
from io import BytesIO
from unittest.mock import Mock

import pytest
from app.main import app, settings
from app.vision import (
    Detection,
    PlateReader,
    TextLine,
    VisionSettings,
    WeightsError,
    load_profile,
)
from app.vision.preprocess import BBox
from fastapi.testclient import TestClient
from PIL import Image

PARKING = "/api/v1/parking"
PLATE_BOX = BBox(10, 10, 190, 90)


@pytest.fixture
def escaner():
    config = VisionSettings(max_upload_bytes=4096)
    detector = Mock()
    detector.detect.return_value = [Detection(PLATE_BOX, 0.82)]
    ocr = Mock()
    ocr.read.side_effect = lambda image, *, allowlist, context: [
        TextLine("MEDELLIN", 0.96) if context == "legend" else TextLine("KLM456", 0.91)
    ]
    with TestClient(app) as client:
        app.state.lector = PlateReader(load_profile(config), detector, ocr, settings=config)
        yield client, detector, ocr


def imagen_png():
    with BytesIO() as archivo:
        Image.new("RGB", (200, 100), (255, 215, 0)).save(archivo, format="PNG")
        return archivo.getvalue()


def escanear(client, datos, tipo="image/png"):
    return client.post(f"{PARKING}/scan-plate", files={"file": ("placa.png", datos, tipo)})


def test_escaneo_devuelve_lectura_y_recorte_sin_crear_visitas(escaner):
    client, _, _ = escaner
    respuesta = escanear(client, imagen_png())
    assert respuesta.status_code == 200
    lectura = respuesta.json()
    assert lectura["plate"] == "KLM456"
    assert lectura["vehicle_type"] == "unknown"
    assert lectura["confidence"] == 0.91
    assert lectura["detection_confidence"] == 0.82
    assert lectura["needs_review"] is False
    assert lectura["legend"] == {"status": "determined", "text": "MEDELLIN", "municipality": "Medellín"}
    assert lectura["service"]["status"] == "undetermined"
    assert lectura["service"]["source"] == "visual_estimate"
    x1, y1, x2, y2 = lectura["bbox"]
    with Image.open(BytesIO(b64decode(lectura["plate_image"]))) as recorte:
        assert recorte.format == "JPEG"
        assert recorte.size == (x2 - x1, y2 - y1)
    assert client.get(f"{PARKING}/active").json() == []


@pytest.mark.parametrize("datos", [b"", b"archivo corrupto"], ids=["vacia", "corrupta"])
def test_imagen_invalida_devuelve_400_sin_inferir(escaner, datos):
    client, detector, ocr = escaner
    respuesta = escanear(client, datos)
    assert respuesta.status_code == 400
    assert respuesta.json()["detail"]["code"] == "INVALID_IMAGE"
    detector.detect.assert_not_called()
    ocr.read.assert_not_called()


@pytest.mark.parametrize(
    ("datos", "mime", "estado", "codigo"),
    [
        (b"x", "text/plain", 415, "UNSUPPORTED_MEDIA_TYPE"),
        (b"x" * 4097, "image/png", 413, "IMAGE_TOO_LARGE"),
    ],
    ids=["formato", "tamano"],
)
def test_rechazo_antes_de_detectar(escaner, datos, mime, estado, codigo):
    client, detector, _ = escaner
    respuesta = escanear(client, datos, mime)
    assert respuesta.status_code == estado
    assert respuesta.json()["detail"]["code"] == codigo
    detector.detect.assert_not_called()


def test_fotograma_sin_deteccion_no_se_acepta_aunque_el_ocr_pudiera_leerlo(escaner):
    client, detector, ocr = escaner
    detector.detect.return_value = []
    respuesta = escanear(client, imagen_png())
    assert respuesta.status_code == 422
    assert respuesta.json()["detail"]["code"] == "PLATE_NOT_FOUND"
    ocr.read.assert_not_called()


def test_placa_sin_texto_devuelve_lectura_no_concluyente(escaner):
    client, _, ocr = escaner
    ocr.read.side_effect = None
    ocr.read.return_value = []
    respuesta = escanear(client, imagen_png())
    assert respuesta.status_code == 422
    assert respuesta.json()["detail"]["code"] == "OCR_INCONCLUSIVE"


def test_lectura_dudosa_permanece_editable(escaner):
    client, _, ocr = escaner
    ocr.read.side_effect = None
    ocr.read.return_value = [TextLine("KLM456", 0.30)]
    respuesta = escanear(client, imagen_png())
    assert respuesta.status_code == 200
    assert respuesta.json()["needs_review"] is True


def test_arranque_con_modelos_exige_pesos_validos(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "load_models", True)
    monkeypatch.setenv("AUTOVISION_MODEL_PROFILE", "lite")
    monkeypatch.setenv("AUTOVISION_WEIGHTS_DIR", str(tmp_path))
    monkeypatch.setenv("AUTOVISION_ALLOW_WEIGHTS_DOWNLOAD", "false")

    with pytest.raises(WeightsError), TestClient(app):
        pass
