"""Modelos Pydantic: lo que entra y sale de la API (se ven en Swagger /docs).

Todos los ejemplos usan datos FICTICIOS. Las horas se muestran en America/Bogota (se guardan en UTC).
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.parking.plates import es_placa_valida, normalizar_placa


# ---------- comunes ----------
class HealthResponse(BaseModel):
    status: str = Field(examples=["ok"])


class ErrorDetail(BaseModel):
    code: str = Field(examples=["PLATE_NOT_FOUND"])
    message: str = Field(examples=["No se detectó ninguna placa en el fotograma."])


class ErrorResponse(BaseModel):
    detail: ErrorDetail


class PlateBody(BaseModel):
    """Cuerpo con una placa: se normaliza (mayúsculas, sin separadores) y se valida el formato."""

    plate: str = Field(description="Placa confirmada por el operario.", examples=["KLM456"])

    @field_validator("plate")
    @classmethod
    def validar_placa(cls, valor: str) -> str:
        placa = normalizar_placa(valor)
        if not es_placa_valida(placa):
            raise ValueError("Formato de placa no válido (ej. KLM456 o ABC12D).")
        return placa


# ---------- scan-plate ----------
class LegendResult(BaseModel):
    status: Literal["determined", "undetermined", "unreadable"] = Field(
        description="determined: municipio reconocido. undetermined: 'COLOMBIA', ambiguo o no reconocido. "
        "unreadable: sin texto legible.",
        examples=["determined"],
    )
    text: str | None = Field(description="Texto leído, conservado por separado.", examples=["MEDELLIN"])
    municipality: str | None = Field(description="Solo si status es 'determined'.", examples=["Medellín"])


class ServiceResult(BaseModel):
    status: Literal["public_service_hint", "undetermined"] = Field(
        description="public_service_hint: fondo blanco, indicio de servicio público. "
        "undetermined: amarillo (no distingue particular de oficial), reflejo o señal débil.",
        examples=["undetermined"],
    )
    source: Literal["visual_estimate"] = Field(description="Siempre estimación visual; nunca verificación.")
    detail: str = Field(examples=["Fondo amarillo: compatible con particular y oficial; requiere evidencia adicional."])


class ScanPlateResponse(BaseModel):
    plate: str = Field(description="Matrícula leída por el OCR, en mayúsculas y sin separadores.", examples=["KLM456"])
    vehicle_type: str = Field(description="Clase de vehículo; 'unknown' si no hay evidencia.", examples=["unknown"])
    confidence: float = Field(description="Confianza del OCR de la matrícula (0 a 1).", examples=[0.88])
    detection_confidence: float = Field(description="Puntuación del detector de placas (otra etapa).", examples=[0.91])
    bbox: list[int] = Field(description="Recorte [x1, y1, x2, y2] respecto al fotograma enviado.", examples=[[120, 80, 310, 150]])
    needs_review: bool = Field(
        description="True si la lectura es dudosa: la edición queda habilitada y el operario debe revisar.", examples=[False]
    )
    plate_image: str = Field(description="Recorte de la placa en JPEG codificado en base64.")
    legend: LegendResult
    service: ServiceResult


# ---------- visitas ----------
class EntryRequest(PlateBody):
    pass


class ExitRequest(BaseModel):
    visit_id: int = Field(description="Identificador de la visita a cerrar.", examples=[1])


class VisitResponse(BaseModel):
    id: int = Field(examples=[1])
    plate: str = Field(examples=["KLM456"])
    entry_time: datetime = Field(description="Hora de ingreso (America/Bogota).", examples=["2026-12-03T10:15:00-05:00"])
    exit_time: datetime | None = Field(default=None, description="Hora de salida; null si sigue dentro.")
    duration_seconds: int = Field(description="Permanencia actual o duración final, en segundos.", examples=[1250])


class ActiveVisit(BaseModel):
    id: int = Field(examples=[1])
    plate: str = Field(examples=["KLM456"])
    entry_time: datetime = Field(description="Hora de ingreso (America/Bogota).", examples=["2026-12-03T10:15:00-05:00"])
    duration_seconds: int = Field(description="Tiempo que lleva dentro, en segundos.", examples=[1250])


# ---------- padrón ----------
class LookupRequest(PlateBody):
    pass


class LookupResponse(BaseModel):
    plate: str = Field(examples=["KLM456"])
    status: Literal["registered", "not_registered", "inactive"] = Field(examples=["registered"])
    label: Literal["registrado", "no registrado", "registro inactivo"] = Field(
        description="Texto para mostrar al personal.", examples=["registrado"]
    )
    name: str | None = Field(default=None, description="Solo con permiso de administrador.", examples=["Persona Demo Uno"])
    relationship: str | None = Field(
        default=None, description="propietario declarado | responsable | autorizado. Solo con permiso de administrador.",
        examples=["propietario declarado"],
    )
    verified_service: str | None = Field(
        default=None, description="Servicio verificado en el padrón (no es una estimación visual). Solo administrador.",
        examples=["particular"],
    )


# ---------- uso acumulado ----------
class UsageResponse(BaseModel):
    plate: str = Field(examples=["KLM456"])
    period_start: datetime = Field(description="Inicio del periodo (incluido), America/Bogota.")
    period_end: datetime = Field(description="Fin del periodo (excluido), America/Bogota.")
    visits: int = Field(description="Visitas que se solapan con el periodo.", examples=[3])
    accumulated_seconds: int = Field(
        description="Suma de la parte de cada visita CERRADA dentro del periodo. No incluye la visita abierta.", examples=[5400]
    )
    open_visit_seconds: int | None = Field(
        description="Permanencia actual de la visita abierta, informada por separado; null si no hay.", examples=[None]
    )
