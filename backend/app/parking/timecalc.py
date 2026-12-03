"""Cálculos de tiempo (funciones puras, fáciles de probar).

Reglas de AGENTS.md:
- Las marcas de tiempo se guardan en UTC y se muestran en America/Bogota.
- Permanencia actual = ahora - ingreso (visita abierta).
- Duración de visita cerrada = salida - ingreso.
- Uso acumulado en [inicio, fin) = suma de la parte de cada visita CERRADA que se solapa con el periodo.
"""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

BOGOTA = ZoneInfo("America/Bogota")


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def a_bogota(fecha: datetime | None) -> datetime | None:
    """Convierte una fecha con zona horaria a America/Bogota (para mostrarla)."""
    return fecha.astimezone(BOGOTA) if fecha else None


def a_utc(fecha: datetime) -> datetime:
    """Convierte a UTC. Una fecha SIN zona horaria se interpreta como hora de Bogotá."""
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=BOGOTA)
    return fecha.astimezone(timezone.utc)


def duracion_segundos(ingreso: datetime, salida: datetime | None, ahora: datetime) -> int:
    """Permanencia actual si la visita está abierta; duración final si está cerrada."""
    fin = salida or ahora
    return max(0, int((fin - ingreso).total_seconds()))


def solapamiento_segundos(ingreso: datetime, salida: datetime, inicio: datetime, fin: datetime) -> float:
    """Segundos de la visita [ingreso, salida) que caen dentro del periodo [inicio, fin)."""
    desde = max(ingreso, inicio)
    hasta = min(salida, fin)
    return max(0.0, (hasta - desde).total_seconds())
