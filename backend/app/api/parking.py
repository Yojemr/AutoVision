"""Rutas del parqueadero: /api/v1/parking/...

Regla importante: escanear NUNCA crea ni cierra una visita.
Solo /entry y /exit (confirmados por el operario) cambian el estado.
"""
from base64 import b64encode
from io import BytesIO
from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy.orm import Session

from app.api.errors import error
from app.api.schemas import (
    ActiveVisit,
    EntryRequest,
    ErrorResponse,
    ExitRequest,
    LegendResult,
    ScanPlateResponse,
    ServiceResult,
    VisitResponse,
)
from app.api.security import requiere_operador
from app.db import get_session
from app.parking.models import ParkingVisit
from app.parking.repository import ParkingRepository, PlacaYaActiva, VisitaNoEncontrada
from app.parking.timecalc import a_bogota, ahora_utc, duracion_segundos
from app.vision import PlateReader, decode_image
from app.vision.errors import AmbiguousPlates, InvalidImage, NoPlateDetected, OcrError
from app.vision.image_input import ALLOWED_CONTENT_TYPES
from app.vision.legend import MISSING, READ, UNDETERMINED
from app.vision.preprocess import crop_rgb
from app.vision.reader import STATUS_OK
from app.vision.service import (
    PUBLICO,
    REASON_DARK,
    REASON_EMPTY,
    REASON_GLARE,
    REASON_WEAK,
    REASON_WHITE,
    REASON_YELLOW,
)

# Todas las rutas de este archivo exigen al menos rol de operador
router = APIRouter(prefix="/api/v1/parking", tags=["Parqueadero"], dependencies=[Depends(requiere_operador)])

ESTADOS_LEYENDA = {READ: "determined", UNDETERMINED: "undetermined", MISSING: "unreadable"}
ENUNCIADOS_SERVICIO = {
    REASON_WHITE: "Fondo blanco compatible con servicio público.",
    REASON_YELLOW: "Fondo amarillo compatible con servicio particular y oficial.",
    REASON_GLARE: "El recorte presenta reflejos.",
    REASON_DARK: "Fondo oscuro sin evidencia suficiente.",
    REASON_WEAK: "Evidencia de color insuficiente.",
    REASON_EMPTY: "No se pudo evaluar el fondo del recorte.",
}

ERRORES_AUTH = {
    401: {"model": ErrorResponse, "description": "Falta el token o no es válido."},
    403: {"model": ErrorResponse, "description": "El rol no tiene permiso."},
}


# ---------- dependencias y utilidades ----------
def get_repo(session: Annotated[Session, Depends(get_session)]) -> ParkingRepository:
    return ParkingRepository(session)


def get_lector(request: Request) -> PlateReader:
    lector = request.app.state.lector
    if lector is None:
        raise error(503, "MODELS_NOT_LOADED", "Los modelos de visión no están cargados en este servidor.")
    return lector


def a_respuesta(v: ParkingVisit) -> VisitResponse:
    return VisitResponse(
        id=v.id,
        plate=v.placa,
        entry_time=a_bogota(v.ingreso),
        exit_time=a_bogota(v.salida),
        duration_seconds=duracion_segundos(v.ingreso, v.salida, ahora_utc()),
    )


# ---------- POST /scan-plate ----------
# Se declara con "def" (no "async def") para que FastAPI la ejecute en un hilo aparte
# y la inferencia (CPU) no bloquee al resto de solicitudes.
@router.post(
    "/scan-plate",
    response_model=ScanPlateResponse,
    summary="Escanear placa de un fotograma",
    description=(
        "Recibe una imagen (`multipart/form-data`, campo `file`), detecta la placa, la recorta y lee la matrícula, "
        "la leyenda inferior y una estimación visual del servicio. **No registra ningún movimiento**: el operario "
        "debe confirmar con `POST /entry`. Si `needs_review` es true la lectura es dudosa y el texto debe revisarse. "
        "La respuesta no incluye datos del padrón."
    ),
    responses={
        **ERRORES_AUTH,
        400: {"model": ErrorResponse, "description": "INVALID_IMAGE: imagen ilegible o con dimensiones no permitidas."},
        413: {"model": ErrorResponse, "description": "IMAGE_TOO_LARGE: la imagen supera el tamaño máximo."},
        415: {"model": ErrorResponse, "description": "UNSUPPORTED_MEDIA_TYPE: solo JPEG, PNG o WebP."},
        422: {
            "model": ErrorResponse,
            "description": "PLATE_NOT_FOUND (sin placa), MULTIPLE_PLATES (varias placas: repetir captura) "
            "u OCR_INCONCLUSIVE (placa sin texto legible).",
        },
        503: {"model": ErrorResponse, "description": "MODELS_NOT_LOADED u OCR_UNAVAILABLE."},
    },
)
def scan_plate(
    file: Annotated[UploadFile, File(description="Fotograma del vehículo (JPEG, PNG o WebP).")],
    lector: Annotated[PlateReader, Depends(get_lector)],
) -> ScanPlateResponse:
    # Se limitan formato y tamaño ANTES de inferir
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise error(415, "UNSUPPORTED_MEDIA_TYPE", "Solo se admiten imágenes JPEG, PNG o WebP.")
    limite = lector.settings.max_upload_bytes
    datos = file.file.read(limite + 1)  # un byte de más para detectar si se pasó
    if len(datos) > limite:
        raise error(413, "IMAGE_TOO_LARGE", f"La imagen supera el límite de {limite} bytes.")

    try:
        imagen = decode_image(
            datos,
            max_bytes=limite,
            max_pixels=lector.settings.max_image_pixels,
            content_type=file.content_type,
        )
        r = lector.read_image(imagen)
    except InvalidImage as e:
        raise error(400, "INVALID_IMAGE", str(e)) from e
    except NoPlateDetected as e:
        raise error(422, "PLATE_NOT_FOUND", str(e)) from e
    except AmbiguousPlates as e:
        raise error(422, "MULTIPLE_PLATES", str(e)) from e
    except OcrError as e:
        raise error(503, "OCR_UNAVAILABLE", "El motor de lectura no pudo procesar la imagen.") from e

    if not r.plate:
        raise error(422, "OCR_INCONCLUSIVE", "Se detectó una placa, pero no se pudo leer su texto.")

    with BytesIO() as recorte:
        crop_rgb(imagen, r.bbox).save(recorte, format="JPEG")
        recorte_b64 = b64encode(recorte.getvalue()).decode("ascii")

    return ScanPlateResponse(
        plate=r.plate,
        vehicle_type=r.vehicle.value,
        confidence=r.ocr_confidence,
        detection_confidence=r.detection_confidence,
        bbox=list(r.bbox.as_tuple()),
        needs_review=r.status != STATUS_OK,
        plate_image=recorte_b64,
        legend=LegendResult(
            status=ESTADOS_LEYENDA[r.legend.status],
            text=r.legend.text or None,
            municipality=r.legend.municipality,
        ),
        service=ServiceResult(
            status="public_service_hint" if r.service.value == PUBLICO else "undetermined",
            source="visual_estimate",
            detail=ENUNCIADOS_SERVICIO[r.service.reason],
        ),
    )


# ---------- POST /entry ----------
@router.post(
    "/entry",
    response_model=VisitResponse,
    status_code=201,
    summary="Registrar ingreso de un vehículo",
    description="Crea una visita con la hora del servidor para la placa confirmada. "
    "Una placa solo puede tener una visita abierta (lo garantiza la base de datos).",
    responses={
        **ERRORES_AUTH,
        409: {"model": ErrorResponse, "description": "PLATE_ALREADY_ACTIVE: la placa ya tiene una visita abierta."},
        422: {"description": "Formato de placa no válido."},
    },
)
def registrar_entrada(datos: EntryRequest, repo: Annotated[ParkingRepository, Depends(get_repo)]) -> VisitResponse:
    try:
        visita = repo.registrar_ingreso(datos.plate)
    except PlacaYaActiva:
        raise error(409, "PLATE_ALREADY_ACTIVE", f"La placa {datos.plate} ya tiene una visita abierta.")
    return a_respuesta(visita)


# ---------- GET /active ----------
@router.get(
    "/active",
    response_model=list[ActiveVisit],
    summary="Listar vehículos dentro del parqueadero",
    description="Visitas abiertas con identificador, placa, hora de ingreso y permanencia en segundos.",
    responses=ERRORES_AUTH,
)
def listar_activos(repo: Annotated[ParkingRepository, Depends(get_repo)]) -> list[ActiveVisit]:
    ahora = ahora_utc()
    return [
        ActiveVisit(id=v.id, plate=v.placa, entry_time=a_bogota(v.ingreso),
                    duration_seconds=duracion_segundos(v.ingreso, None, ahora))
        for v in repo.listar_activas()
    ]


# ---------- POST /exit ----------
@router.post(
    "/exit",
    response_model=VisitResponse,
    summary="Registrar salida de un vehículo",
    description="Cierra la visita por su identificador y devuelve la hora de salida y la duración final. "
    "Repetir la solicitud sobre la misma visita conserva la hora de salida original.",
    responses={**ERRORES_AUTH, 404: {"model": ErrorResponse, "description": "VISIT_NOT_FOUND: la visita no existe."}},
)
def registrar_salida(datos: ExitRequest, repo: Annotated[ParkingRepository, Depends(get_repo)]) -> VisitResponse:
    try:
        visita = repo.registrar_salida(datos.visit_id)
    except VisitaNoEncontrada:
        raise error(404, "VISIT_NOT_FOUND", f"No existe la visita {datos.visit_id}.")
    return a_respuesta(visita)
