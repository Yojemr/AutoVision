"""Datos FICTICIOS para demostración y pruebas. Nunca usar datos reales aquí."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.parking.models import VehicleRegistry


def sembrar_demo(session: Session) -> None:
    """Carga el padrón de ejemplo solo si la tabla está vacía."""
    if session.scalar(select(func.count()).select_from(VehicleRegistry)):
        return
    session.add_all(
        [
            VehicleRegistry(placa="KLM456", nombre="Persona Demo Uno", relacion="propietario declarado",
                            servicio_verificado="particular", autorizado=True),
            VehicleRegistry(placa="ABC12D", nombre="Persona Demo Dos", relacion="autorizado", autorizado=True),
            VehicleRegistry(placa="XYZ789", nombre="Persona Demo Tres", relacion="responsable", autorizado=False),
        ]
    )
    session.commit()
