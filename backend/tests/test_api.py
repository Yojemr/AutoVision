"""Pruebas de la API (sin modelos de visión). Se ejecutan con: pytest"""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from app.config import Settings, get_settings
from app.db import SessionLocal
from app.main import app
from app.parking.models import ParkingVisit
from app.parking.repository import ParkingRepository, PlacaYaActiva
from app.parking.seed import sembrar_demo
from fastapi.testclient import TestClient

BASE = "/api/v1/parking"

@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def con_auth():
    """Activa permisos con dos tokens de prueba."""
    app.dependency_overrides[get_settings] = lambda: Settings(
        auth_enabled=True, operator_token="tok-operador", admin_token="tok-admin"
    )
    yield
    app.dependency_overrides.clear()


def cabecera(token):
    return {"Authorization": f"Bearer {token}"}


# ---------- salud y CORS ----------
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_openapi_expone_las_rutas(client):
    rutas = client.get("/openapi.json").json()["paths"]
    for ruta in ("/health", f"{BASE}/scan-plate", f"{BASE}/entry", f"{BASE}/active", f"{BASE}/exit",
                 f"{BASE}/registry/lookup", f"{BASE}/usage"):
        assert ruta in rutas


def test_cors(client):
    ok = client.get("/health", headers={"Origin": "http://frontend.test"})
    assert ok.headers.get("access-control-allow-origin") == "http://frontend.test"
    no = client.get("/health", headers={"Origin": "http://otro.test"})
    assert "access-control-allow-origin" not in no.headers


# ---------- visitas ----------
def test_flujo_entrada_activos_salida(client):
    r = client.post(f"{BASE}/entry", json={"plate": "klm-456"})
    assert r.status_code == 201
    visita = r.json()
    assert visita["plate"] == "KLM456"                    # se normaliza
    assert visita["entry_time"].endswith("-05:00")        # se muestra en hora de Bogotá

    activos = client.get(f"{BASE}/active").json()
    assert [a["plate"] for a in activos] == ["KLM456"]
    assert activos[0]["duration_seconds"] >= 0

    salida = client.post(f"{BASE}/exit", json={"visit_id": visita["id"]})
    assert salida.status_code == 200 and salida.json()["exit_time"] is not None
    assert client.get(f"{BASE}/active").json() == []

    # Salida repetida: conserva la hora original
    repetida = client.post(f"{BASE}/exit", json={"visit_id": visita["id"]})
    assert repetida.json()["exit_time"] == salida.json()["exit_time"]


def test_placa_ya_activa_409_y_se_puede_reingresar_tras_salir(client):
    primera = client.post(f"{BASE}/entry", json={"plate": "KLM456"}).json()
    r = client.post(f"{BASE}/entry", json={"plate": "KLM456"})   # clic repetido
    assert r.status_code == 409 and r.json()["detail"]["code"] == "PLATE_ALREADY_ACTIVE"

    client.post(f"{BASE}/exit", json={"visit_id": primera["id"]})
    assert client.post(f"{BASE}/entry", json={"plate": "KLM456"}).status_code == 201


def test_placa_invalida_422(client):
    assert client.post(f"{BASE}/entry", json={"plate": "12"}).status_code == 422


def test_salida_inexistente_404(client):
    assert client.post(f"{BASE}/exit", json={"visit_id": 999}).status_code == 404


def test_escanear_sin_modelos_503_y_no_crea_visitas(client):
    r = client.post(f"{BASE}/scan-plate", files={"file": ("a.jpg", b"x", "image/jpeg")})
    assert r.status_code == 503
    assert client.get(f"{BASE}/active").json() == []     # un escaneo jamás crea una visita


def test_concurrencia_solo_una_visita_abierta_por_placa():
    """Varias entradas simultáneas de la misma placa: la base de datos deja pasar solo una."""

    def intentar(_):
        with SessionLocal() as sesion:
            try:
                ParkingRepository(sesion).registrar_ingreso("KLM456")
                return "ok"
            except PlacaYaActiva:
                return "duplicada"

    with ThreadPoolExecutor(max_workers=8) as pool:
        resultados = list(pool.map(intentar, range(8)))
    assert resultados.count("ok") == 1 and resultados.count("duplicada") == 7


def test_salidas_concurrentes_conservan_la_primera_hora(monkeypatch):
    instante = datetime(2026, 12, 3, 15, tzinfo=UTC)
    with SessionLocal() as sesion:
        visita = ParkingVisit(placa="KLM456", ingreso=instante)
        sesion.add(visita)
        sesion.commit()
        visit_id = visita.id

    horas = [instante + timedelta(seconds=10), instante + timedelta(seconds=20)]
    reloj = iter(horas)
    monkeypatch.setattr("app.parking.repository.ahora_utc", lambda: next(reloj))
    barrera = Barrier(2, timeout=5)

    def cerrar():
        with SessionLocal() as sesion:
            visita = sesion.get(ParkingVisit, visit_id)
            assert visita.salida is None
            barrera.wait()
            return ParkingRepository(sesion).registrar_salida(visit_id).salida

    with ThreadPoolExecutor(max_workers=2) as pool:
        solicitudes = [pool.submit(cerrar) for _ in range(2)]
        salidas = [solicitud.result() for solicitud in solicitudes]

    with SessionLocal() as sesion:
        guardada = sesion.get(ParkingVisit, visit_id).salida
    assert guardada in horas
    assert salidas == [guardada, guardada]


def test_cierre_no_precede_al_ingreso(monkeypatch):
    instante = datetime(2026, 12, 3, 15, tzinfo=UTC)
    monkeypatch.setattr("app.parking.repository.ahora_utc", lambda: instante - timedelta(seconds=1))
    with SessionLocal() as sesion:
        visita = ParkingVisit(placa="KLM456", ingreso=instante)
        sesion.add(visita)
        sesion.commit()
        assert ParkingRepository(sesion).registrar_salida(visita.id).salida == instante


# ---------- permisos ----------
def test_permisos_por_rol(client, con_auth):
    assert client.get(f"{BASE}/active").status_code == 401                              # sin token
    assert client.get(f"{BASE}/active", headers=cabecera("falso")).status_code == 401   # token inválido
    assert client.get(f"{BASE}/active", headers=cabecera("tok-operador")).status_code == 200
    # El reporte de uso exige administrador
    consulta = {"plate": "KLM456"}
    assert client.get(f"{BASE}/usage", params=consulta, headers=cabecera("tok-operador")).status_code == 403
    assert client.get(f"{BASE}/usage", params=consulta, headers=cabecera("tok-admin")).status_code == 200


def test_arranque_falla_si_auth_activa_sin_tokens(monkeypatch):
    from app import main

    monkeypatch.setattr(main.settings, "auth_enabled", True)
    monkeypatch.setattr(main.settings, "operator_token", "")
    with pytest.raises(RuntimeError), TestClient(app):
        pass


# ---------- padrón ----------
def test_padron_estado_y_datos_segun_rol(client, con_auth):
    with SessionLocal() as s:
        sembrar_demo(s)

    def consultar(placa, token):
        return client.post(f"{BASE}/registry/lookup", json={"plate": placa}, headers=cabecera(token)).json()

    operador = consultar("KLM456", "tok-operador")
    assert operador["status"] == "registered" and operador["label"] == "registrado"
    assert operador["name"] is None and operador["relationship"] is None      # sin permiso: sin datos personales

    admin = consultar("KLM456", "tok-admin")
    assert admin["name"] == "Persona Demo Uno" and admin["relationship"] == "propietario declarado"

    assert consultar("XYZ789", "tok-operador")["label"] == "registro inactivo"
    assert consultar("AAA111", "tok-operador")["label"] == "no registrado"


# ---------- uso acumulado ----------
def test_uso_acumulado_suma_manual(client):
    """Periodo [2026-12-01 00:00, 2026-12-02 00:00) hora de Bogotá = [05:00Z, 05:00Z del día siguiente)."""
    visitas = [
        (datetime(2026, 11, 30, 23, tzinfo=UTC), datetime(2026, 12, 1, 7, tzinfo=UTC)),   # cruza el inicio: 05-07 = 2 h
        (datetime(2026, 12, 1, 10, tzinfo=UTC), datetime(2026, 12, 1, 12, 30, tzinfo=UTC)),  # dentro: 2,5 h
        (datetime(2026, 12, 2, 4, tzinfo=UTC), datetime(2026, 12, 2, 9, tzinfo=UTC)),     # cruza el fin: 04-05 = 1 h
        (datetime(2026, 12, 5, 8, tzinfo=UTC), datetime(2026, 12, 5, 9, tzinfo=UTC)),     # sin solape: 0
    ]
    with SessionLocal() as s:
        for ingreso, salida in visitas:
            s.add(ParkingVisit(placa="KLM456", ingreso=ingreso, salida=salida))
        # Una visita abierta: se informa aparte y no se suma
        s.add(ParkingVisit(placa="KLM456", ingreso=datetime.now(UTC) - timedelta(seconds=600)))
        s.commit()

    r = client.get(f"{BASE}/usage", params={"plate": "KLM456", "start": "2026-12-01T00:00:00", "end": "2026-12-02T00:00:00"})
    assert r.status_code == 200
    uso = r.json()
    assert uso["visits"] == 3
    assert uso["accumulated_seconds"] == (2 + 2.5 + 1) * 3600      # 19800, igual a la suma manual
    assert uso["open_visit_seconds"] >= 600
    assert uso["period_start"].startswith("2026-12-01T00:00:00-05:00")


def test_uso_periodo_invalido_422(client):
    r = client.get(f"{BASE}/usage", params={"plate": "KLM456", "start": "2026-12-02T00:00:00", "end": "2026-12-01T00:00:00"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "INVALID_PERIOD"
