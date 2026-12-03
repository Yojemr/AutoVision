"""Perfiles de inferencia. AUTOVISION_MODEL_PROFILE elige UNO al arrancar el servidor.

Cada perfil define el detector, el motor de OCR y los parámetros de resolución.
Los pesos concretos se configuran por entorno (ver .env.example) y se registran al arrancar.
Todos los perfiles devuelven el mismo esquema en POST /scan-plate.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class PerfilModelo:
    nombre: str
    detector: str           # familia del detector (informativo; los pesos vienen del entorno)
    ocr_motor: str          # motor de OCR
    imgsz: int              # resolución de entrada del detector
    conf_deteccion: float   # confianza mínima para aceptar una placa detectada


PERFILES = {
    # Perfil inicial: equipos de recursos limitados y candidato para Render
    "lite": PerfilModelo("lite", detector="yolov8n", ocr_motor="easyocr", imgsz=640, conf_deteccion=0.35),
    # Equipos con más capacidad: detector más grande (YOLOv8s/m si hay pesos aptos) y mayor resolución
    "full": PerfilModelo("full", detector="yolov8s", ocr_motor="easyocr", imgsz=960, conf_deteccion=0.30),
}


def obtener_perfil(nombre: str) -> PerfilModelo:
    if nombre not in PERFILES:
        # Falla al arrancar, como pide AGENTS.md ante un perfil desconocido
        raise ValueError(f"Perfil desconocido '{nombre}'. Opciones: {', '.join(PERFILES)}")
    return PERFILES[nombre]
