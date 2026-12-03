"""Operaciones sobre visitas y padrón. Toda la lógica de estado vive aquí (no en las rutas)."""
from datetime import datetime

from sqlalchemy import case, literal, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.parking.models import ParkingVisit, VehicleRegistry
from app.parking.timecalc import ahora_utc, solapamiento_segundos


class PlacaYaActiva(Exception):
    """La placa ya tiene una visita abierta."""


class VisitaNoEncontrada(Exception):
    """No existe una visita con ese identificador."""


class ParkingRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    # ---------- padrón ----------
    def buscar_registro(self, placa: str) -> VehicleRegistry | None:
        return self.session.scalar(select(VehicleRegistry).where(VehicleRegistry.placa == placa))

    # ---------- visitas ----------
    def registrar_ingreso(self, placa: str) -> ParkingVisit:
        registro = self.buscar_registro(placa)  # referencia opcional al padrón
        visita = ParkingVisit(placa=placa, ingreso=ahora_utc(), registry_id=registro.id if registro else None)
        self.session.add(visita)
        try:
            self.session.commit()
        except IntegrityError:
            # El índice único parcial rechazó la visita: la placa ya estaba adentro
            self.session.rollback()
            raise PlacaYaActiva(placa)
        return visita

    def listar_activas(self) -> list[ParkingVisit]:
        consulta = select(ParkingVisit).where(ParkingVisit.salida.is_(None)).order_by(ParkingVisit.ingreso)
        return list(self.session.scalars(consulta))

    def registrar_salida(self, visit_id: int) -> ParkingVisit:
        salida = literal(ahora_utc(), type_=ParkingVisit.ingreso.type)
        self.session.execute(
            update(ParkingVisit)
            .where(ParkingVisit.id == visit_id, ParkingVisit.salida.is_(None))
            .values(salida=case((ParkingVisit.ingreso > salida, ParkingVisit.ingreso), else_=salida))
            .execution_options(synchronize_session=False)
        )
        self.session.commit()
        visita = self.session.get(ParkingVisit, visit_id, populate_existing=True)
        if visita is None:
            raise VisitaNoEncontrada(visit_id)
        return visita

    # ---------- uso acumulado ----------
    def uso_por_placa(self, placa: str, inicio: datetime, fin: datetime, ahora: datetime) -> dict:
        """Visitas y segundos acumulados de una placa en [inicio, fin).

        - Las visitas CERRADAS aportan solo la parte que se solapa con el periodo.
        - La visita ABIERTA no se suma: su permanencia actual se informa aparte.
        """
        visitas = self.session.scalars(select(ParkingVisit).where(ParkingVisit.placa == placa))
        total = 0.0
        cantidad = 0
        permanencia_abierta = None
        for v in visitas:
            if v.salida is None:
                permanencia_abierta = int((ahora - v.ingreso).total_seconds())
                if v.ingreso < fin:
                    cantidad += 1
            elif v.ingreso < fin and v.salida > inicio:
                cantidad += 1
                total += solapamiento_segundos(v.ingreso, v.salida, inicio, fin)
        return {
            "visits": cantidad,
            "accumulated_seconds": round(total),
            "open_visit_seconds": permanencia_abierta,
        }
