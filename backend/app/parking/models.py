"""Tablas de la base de datos: `vehicle_registry` (padrón) y `parking_visit` (visitas)."""
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.db import Base


class FechaUTC(TypeDecorator):
    """Guarda siempre en UTC y devuelve siempre fechas con zona horaria (SQLite no conserva la zona)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("La fecha debe incluir zona horaria")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class VehicleRegistry(Base):
    """Padrón interno. Solo los datos necesarios para el control de acceso (FICTICIOS en demo/pruebas)."""

    __tablename__ = "vehicle_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    placa: Mapped[str] = mapped_column(String(10), unique=True, index=True)   # placa normalizada, única
    nombre: Mapped[str] = mapped_column(String(120))
    # propietario declarado | responsable | autorizado
    relacion: Mapped[str] = mapped_column(String(30))
    # Tipo de servicio verificado (solo si existe un registro habilitado); si no, queda vacío
    servicio_verificado: Mapped[str | None] = mapped_column(String(30), default=None)
    autorizado: Mapped[bool] = mapped_column(Boolean, default=True)           # False = registro inactivo


class ParkingVisit(Base):
    __tablename__ = "parking_visit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    placa: Mapped[str] = mapped_column(String(10), index=True)
    ingreso: Mapped[datetime] = mapped_column(FechaUTC)
    salida: Mapped[datetime | None] = mapped_column(FechaUTC, default=None)
    registry_id: Mapped[int | None] = mapped_column(ForeignKey("vehicle_registry.id"), default=None)

    __table_args__ = (
        # Una placa tiene como máximo UNA visita abierta. Lo exige la BASE DE DATOS (no solo el código),
        # así dos solicitudes simultáneas no pueden duplicarla. Índice parcial: solo aplica si salida es NULL.
        Index(
            "uq_visita_abierta_por_placa",
            "placa",
            unique=True,
            sqlite_where=text("salida IS NULL"),
            postgresql_where=text("salida IS NULL"),
        ),
        # La salida nunca puede ser anterior al ingreso
        CheckConstraint("salida IS NULL OR salida >= ingreso", name="ck_salida_posterior_al_ingreso"),
    )
