"""Punto de entrada de FastAPI.

Local:   uvicorn app.main:app --reload --port 8000   (desde la carpeta backend/)
Swagger: http://127.0.0.1:8000/docs
"""
import logging
import os
from contextlib import asynccontextmanager
from dataclasses import replace

from dotenv import dotenv_values
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.extras import router as extras_router
from app.api.parking import router as parking_router
from app.api.schemas import HealthResponse
from app.config import get_settings
from app.db import Base, SessionLocal, engine
from app.parking import models  # noqa: F401  (registra las tablas en Base)
from app.parking.seed import sembrar_demo

logging.basicConfig(level=logging.INFO)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Se ejecuta al arrancar. Si algo está mal configurado, el servicio informa el error y no inicia."""
    # 1) Permisos: con auth activada deben existir ambos tokens
    if settings.auth_enabled and not (settings.operator_token and settings.admin_token):
        raise RuntimeError("AUTOVISION_AUTH_ENABLED=true requiere AUTOVISION_OPERATOR_TOKEN y AUTOVISION_ADMIN_TOKEN.")

    # 2) Base de datos: crea las tablas si no existen (y el padrón ficticio si se pidió)
    Base.metadata.create_all(engine)
    if settings.seed_demo:
        with SessionLocal() as session:
            sembrar_demo(session)

    # 3) Modelos de visión: se cargan UNA vez, fuera de la ruta de escaneo
    app.state.lector = None
    if settings.load_models:
        from app.vision import VisionSettings, create_reader

        entorno = {nombre: valor for nombre, valor in dotenv_values(".env").items() if valor is not None}
        entorno.update(os.environ)
        vision = VisionSettings.from_env(entorno)
        limite_api = settings.max_image_mb * 1024 * 1024
        vision = replace(vision, max_upload_bytes=min(vision.max_upload_bytes, limite_api))
        app.state.lector = create_reader(vision)
    yield


app = FastAPI(
    telemetry={"logs": False},
    title="AutoVision API",
    description="Lector automático de placas vehiculares (ALPR) para parqueaderos.",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS: solo los orígenes configurados (ej. el dominio de Vercel) pueden llamar desde el navegador
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(parking_router)
app.include_router(extras_router)


@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Sistema"],
    summary="Comprobación de salud",
    description="Render lo usa para saber si el servicio está vivo.",
)
def health() -> HealthResponse:
    return HealthResponse(status="ok")
