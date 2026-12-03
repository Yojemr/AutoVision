"""Rutas del parqueadero: /api/v1/parking/...

Regla importante: escanear NUNCA crea ni cierra una visita.
Solo /entry y /exit (confirmados por el operario) cambian el estado.
"""
from fastapi import APIRouter, Depends, File, Request, UploadFile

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
from app.config import Settings, get_settings
from app.db import get_session
from app.parking.models import ParkingVisit
from app.parking.repository import ParkingRepository, PlacaYaActiva, VisitaNoEncontrada
from app.parking.timecalc import a_bogota, ahora_utc, duracion_segundos
from app.vision.errors import ImagenInvalida, LecturaNoConcluyente, PlacaNoDetectada, PlacasAmbiguas

# Todas las rutas de este archivo exigen al menos rol de operador
router = APIRouter(prefix="/api/v1/parking", tags=["Parqueadero"], dependencies=[Depends(requiere_operador)])

TIPOS_IMAGEN = {"image/jpeg", "image/png", "image/webp"}

ERRORES_AUTH = {
    401: {"model": ErrorResponse, "description": "Falta el token o no es válido."},
    403: {"model": ErrorResponse, "description": "El rol no tiene permiso."},
}


# ---------- dependencias y utilidades ----------
def get_repo(session=Depends(get_session)) -> ParkingRepository:
    return ParkingRepository(session)


def get_lector(request: Request):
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
        503: {"model": ErrorResponse, "description": "MODELS_NOT_LOADED: modelos no cargados en el servidor."},
    },
)
def scan_plate(
    file: UploadFile = File(..., description="Fotograma del vehículo (JPEG, PNG o WebP)."),
    lector=Depends(get_lector),
    settings: Settings = Depends(get_settings),
) -> ScanPlateResponse:
    # Se limitan formato y tamaño ANTES de inferir
    if file.content_type not in TIPOS_IMAGEN:
        raise error(415, "UNSUPPORTED_MEDIA_TYPE", "Solo se admiten imágenes JPEG, PNG o WebP.")
    limite = settings.max_image_mb * 1024 * 1024
    datos = file.file.read(limite + 1)  # un byte de más para detectar si se pasó
    if len(datos) > limite:
        raise error(413, "IMAGE_TOO_LARGE", f"La imagen supera los {settings.max_image_mb} MB.")

    try:
        r = lector.escanear(datos)
    except ImagenInvalida as e:
        raise error(400, "INVALID_IMAGE", str(e))
    except PlacaNoDetectada as e:
        raise error(422, "PLATE_NOT_FOUND", str(e))
    except PlacasAmbiguas as e:
        raise error(422, "MULTIPLE_PLATES", str(e))
    except LecturaNoConcluyente as e:
        raise error(422, "OCR_INCONCLUSIVE", str(e))

    return ScanPlateResponse(
        plate=r.placa,
        vehicle_type=r.vehicle_type,
        confidence=r.confianza,
        detection_confidence=r.confianza_deteccion,
        bbox=list(r.bbox),
        needs_review=r.necesita_revision,
        plate_image=r.recorte_b64,
        legend=LegendResult(status=r.leyenda.estado, text=r.leyenda.texto, municipality=r.leyenda.municipio),
        service=ServiceResult(status=r.servicio.estado, source="visual_estimate", detail=r.servicio.detalle),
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
def registrar_entrada(datos: EntryRequest, repo: ParkingRepository = Depends(get_repo)) -> VisitResponse:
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
def listar_activos(repo: ParkingRepository = Depends(get_repo)) -> list[ActiveVisit]:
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
def registrar_salida(datos: ExitRequest, repo: ParkingRepository = Depends(get_repo)) -> VisitResponse:
    try:
        visita = repo.registrar_salida(datos.visit_id)
    except VisitaNoEncontrada:
        raise error(404, "VISIT_NOT_FOUND", f"No existe la visita {datos.visit_id}.")
    return a_respuesta(visita)
