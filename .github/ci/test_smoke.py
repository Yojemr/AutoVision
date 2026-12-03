import subprocess
import sys
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_fastapi_health():
    if not (ROOT / "backend/app/main.py").is_file():
        pytest.skip("El proyecto todavía no incluye el módulo principal de FastAPI")

    from fastapi.testclient import TestClient

    app = import_module("app.main").app
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_django_system_check():
    if not (ROOT / "frontend/manage.py").is_file():
        pytest.skip("El proyecto todavía no incluye el punto de entrada de Django")

    subprocess.run(
        [sys.executable, "manage.py", "check"],
        cwd=ROOT / "frontend",
        check=True,
        timeout=60,
    )
