"""Fórmulas de tiempo: visitas abiertas, cerradas y que cruzan el inicio o el fin del periodo."""
from datetime import datetime, timedelta, timezone

from app.parking.timecalc import a_bogota, a_utc, duracion_segundos, solapamiento_segundos

UTC = timezone.utc


def t(h, m=0, dia=1):
    return datetime(2026, 12, dia, h, m, tzinfo=UTC)


def test_duracion_visita_cerrada_y_abierta():
    assert duracion_segundos(t(8), t(9, 30), t(23)) == 5400          # cerrada: salida - ingreso
    assert duracion_segundos(t(8), None, t(8, 10)) == 600            # abierta: ahora - ingreso


def test_solapamiento_dentro_cruzando_inicio_cruzando_fin_y_sin_solape():
    inicio, fin = t(10), t(20)
    assert solapamiento_segundos(t(12), t(14), inicio, fin) == 7200   # completamente dentro
    assert solapamiento_segundos(t(8), t(12), inicio, fin) == 7200    # cruza el inicio: cuenta 10-12
    assert solapamiento_segundos(t(18), t(23), inicio, fin) == 7200   # cruza el fin: cuenta 18-20
    assert solapamiento_segundos(t(1), t(5), inicio, fin) == 0        # sin solape
    assert solapamiento_segundos(t(20), t(22), inicio, fin) == 0      # el fin está excluido


def test_zonas_horarias():
    # 15:00 UTC = 10:00 en Bogotá (UTC-5)
    assert a_bogota(t(15)).hour == 10
    # Una fecha sin zona se interpreta como hora de Bogotá: 10:00 Bogotá = 15:00 UTC
    assert a_utc(datetime(2026, 12, 1, 10, 0)) == t(15)
    assert a_bogota(None) is None
