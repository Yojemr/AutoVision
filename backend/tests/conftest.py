"""Configuración común de las pruebas. Se ejecuta ANTES de importar la app."""
import os
import tempfile
from pathlib import Path

# Base SQLite en un archivo temporal (no toca tu base real) y sin modelos de visión
_ruta = Path(tempfile.mkdtemp()) / "test.db"
os.environ["AUTOVISION_DATABASE_URL"] = f"sqlite:///{_ruta.as_posix()}"
os.environ["AUTOVISION_LOAD_MODELS"] = "false"
os.environ["AUTOVISION_CORS_ORIGINS"] = "http://frontend.test"
os.environ["AUTOVISION_SEED_DEMO"] = "false"
os.environ["AUTOVISION_AUTH_ENABLED"] = "false"

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def base_limpia():
    """Cada prueba empieza con las tablas vacías."""
    from app.db import Base, engine
    from app.parking import models  # noqa: F401

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
