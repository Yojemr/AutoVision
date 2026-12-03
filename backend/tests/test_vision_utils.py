"""Funciones puras de visión: placas, elección del OCR, leyenda, color de servicio y solapamiento de cajas."""
import numpy as np

from app.parking.plates import es_placa_valida, normalizar_placa
from app.vision.detector import iou
from app.vision.legend import interpretar_leyenda
from app.vision.ocr import elegir_mejor_lectura
from app.vision.service_color import estimar_servicio


def caja(x, alto=40):
    """Caja falsa con el formato de EasyOCR: 4 puntos (x, y)."""
    return [[x, 0], [x + 100, 0], [x + 100, alto], [x, alto]]


def placa_falsa(color_bgr):
    """Imagen sintética 80x240 de un color de fondo con 'caracteres' negros."""
    img = np.full((80, 240, 3), color_bgr, np.uint8)
    for x in range(20, 220, 40):
        img[15:55, x : x + 20] = 0
    return img


# ---------- placas ----------
def test_normalizar():
    assert normalizar_placa(" klm-456 ") == "KLM456"


def test_formatos_validos_e_invalidos():
    assert es_placa_valida("KLM456")      # carro
    assert es_placa_valida("ABC12D")      # moto
    assert not es_placa_valida("KLM45")
    assert not es_placa_valida("K1M456")  # sin corrección automática: lo corrige el operario


# ---------- OCR ----------
def test_une_segmentos_aunque_haya_leyenda_en_medio():
    resultados = [(caja(0), "KLM", 0.9), (caja(120), "456", 0.8), (caja(0, 10), "COLOMBIA", 0.95)]
    placa, conf = elegir_mejor_lectura(resultados)
    assert placa == "KLM456" and round(conf, 2) == 0.85


def test_sin_formato_devuelve_segmento_mas_grande():
    resultados = [(caja(0, alto=60), "K1M456", 0.7), (caja(0, alto=10), "COLOMBIA", 0.99)]
    assert elegir_mejor_lectura(resultados)[0] == "K1M456"


def test_ocr_sin_texto():
    assert elegir_mejor_lectura([]) == ("", 0.0)


# ---------- leyenda ----------
def test_leyenda_municipio_reconocido():
    r = interpretar_leyenda("MEDELLIN")
    assert (r.estado, r.municipio) == ("determined", "Medellín")
    assert interpretar_leyenda("itagui").municipio == "Itagüí"
    assert interpretar_leyenda("MEDELLN").municipio == "Medellín"   # un carácter perdido por el OCR


def test_leyenda_colombia_no_es_municipio():
    r = interpretar_leyenda("COLOMBIA")
    assert (r.estado, r.municipio) == ("undetermined", None)
    assert r.texto == "COLOMBIA"  # el texto leído se conserva


def test_leyenda_ausente_o_ambigua():
    assert interpretar_leyenda("").estado == "unreadable"
    assert interpretar_leyenda(None).estado == "unreadable"
    assert interpretar_leyenda("XQZWV").estado == "undetermined"


# ---------- servicio por color ----------
def test_blanco_es_indicio_de_servicio_publico():
    assert estimar_servicio(placa_falsa((235, 235, 235))).estado == "public_service_hint"


def test_amarillo_no_distingue_particular_de_oficial():
    r = estimar_servicio(placa_falsa((0, 215, 255)))  # amarillo en BGR
    assert r.estado == "undetermined" and "amarillo" in r.detalle.lower()


def test_reflejo_y_senal_debil_son_indeterminados():
    assert estimar_servicio(placa_falsa((255, 255, 255))).estado == "undetermined"  # blanco quemado
    assert estimar_servicio(placa_falsa((200, 60, 20))).estado == "undetermined"    # azul: no corresponde


# ---------- cajas ----------
def test_iou():
    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
