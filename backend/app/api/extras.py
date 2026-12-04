"""Rutas ampliadas de AutoVision: consulta del padrón y uso acumulado por placa."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.errors import error
from app.api.parking import ERRORES_AUTH, get_repo
from app.api.schemas import ErrorResponse, LookupRequest, LookupResponse, UsageResponse
from app.api.security import Rol, obtener_rol, requiere_admin, requiere_operador
from app.parking.plates import es_placa_valida, normalizar_placa
from app.parking.repository import ParkingRepository
from app.parking.timecalc import a_bogota, a_utc, ahora_utc

router = APIRouter(prefix="/api/v1/parking", tags=["Padrón y reportes"])

ETIQUETAS = {"registered": "registrado", "not_registered": "no registrado", "inactive": "registro inactivo"}


# ---------- POST /registry/lookup ----------
@router.post(
    "/registry/lookup",
    response_model=LookupResponse,
    summary="Consultar el padrón interno por placa",
    description=(
        "Compara la placa confirmada con el padrón interno. Cualquier operador autenticado obtiene el **estado** "
        "(`registrado`, `no registrado` o `registro inactivo`). El nombre, la relación y el servicio verificado "
        "solo se devuelven con rol de administrador. Los datos de ejemplo son ficticios."
    ),
    responses=ERRORES_AUTH,
    dependencies=[Depends(requiere_operador)],
)
def consultar_padron(
    datos: LookupRequest,
    rol: Annotated[Rol, Depends(obtener_rol)],
    repo: Annotated[ParkingRepository, Depends(get_repo)],
) -> LookupResponse:
    registro = repo.buscar_registro(datos.plate)
    if registro is None:
        estado = "not_registered"
    else:
        estado = "registered" if registro.autorizado else "inactive"

    respuesta = LookupResponse(plate=datos.plate, status=estado, label=ETIQUETAS[estado])
    # Los datos personales solo salen con el permiso correspondiente
    if registro is not None and rol >= Rol.ADMIN:
        respuesta.name = registro.nombre
        respuesta.relationship = registro.relacion
        respuesta.verified_service = registro.servicio_verificado
    return respuesta


# ---------- GET /usage ----------
@router.get(
    "/usage",
    response_model=UsageResponse,
    summary="Uso acumulado por placa y periodo",
    description=(
        "Suma, para el periodo `[start, end)`, la parte de cada visita **cerrada** que se solapa con él. "
        "La permanencia de una visita abierta se informa aparte (`open_visit_seconds`). "
        "Fechas sin zona horaria se interpretan como hora de Bogotá. Sin `start` se toma el inicio del día de hoy; "
        "sin `end`, el instante actual. Requiere rol de administrador."
    ),
    responses={
        **ERRORES_AUTH,
        422: {"model": ErrorResponse, "description": "INVALID_PERIOD o INVALID_PLATE."},
    },
    dependencies=[Depends(requiere_admin)],
)
def uso_por_placa(
    plate: Annotated[str, Query(description="Placa a consultar.", examples=["KLM456"])],
    repo: Annotated[ParkingRepository, Depends(get_repo)],
    start: Annotated[datetime | None, Query(description="Inicio del periodo (incluido).")] = None,
    end: Annotated[datetime | None, Query(description="Fin del periodo (excluido).")] = None,
) -> UsageResponse:
    placa = normalizar_placa(plate)
    if not es_placa_valida(placa):
        raise error(422, "INVALID_PLATE", "Formato de placa no válido (ej. KLM456 o ABC12D).")

    ahora = ahora_utc()
    fin = a_utc(end) if end else ahora
    if start:
        inicio = a_utc(start)
    else:  # inicio del día de hoy en Bogotá
        hoy = a_bogota(ahora)
        inicio = hoy.replace(hour=0, minute=0, second=0, microsecond=0)
    if fin <= inicio:
        raise error(422, "INVALID_PERIOD", "El fin del periodo debe ser posterior al inicio.")

    uso = repo.uso_por_placa(placa, inicio, fin, ahora)
    return UsageResponse(
        plate=placa, period_start=a_bogota(inicio), period_end=a_bogota(fin), **uso
    )
