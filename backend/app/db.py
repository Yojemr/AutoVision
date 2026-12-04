"""Conexión a la base de datos (SQLAlchemy). SQLite en local, PostgreSQL en Render."""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings


class Base(DeclarativeBase):
    """Clase base de los modelos (tablas)."""


def crear_motor(url: str):
    # Render entrega "postgres://..." o "postgresql://..."; SQLAlchemy necesita indicar el driver psycopg 3
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)

    opciones: dict = {}
    if url.startswith("sqlite"):
        # FastAPI atiende cada solicitud en un hilo distinto: SQLite debe permitirlo
        opciones["connect_args"] = {"check_same_thread": False}
        if url in ("sqlite://", "sqlite:///:memory:"):
            opciones["poolclass"] = StaticPool  # una sola conexión para la base en memoria
    else:
        opciones["pool_pre_ping"] = True  # evita conexiones caídas tras la suspensión del servicio
    return create_engine(url, **opciones)


engine = crear_motor(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_session():
    """Dependencia de FastAPI: una sesión por solicitud, cerrada al terminar."""
    with SessionLocal() as session:
        yield session
