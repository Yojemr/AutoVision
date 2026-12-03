"""Configuración del backend.

Todo se lee de variables de entorno con prefijo AUTOVISION_ (o del archivo .env).
Ejemplo: AUTOVISION_MODEL_PROFILE=lite
"""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # protected_namespaces=() evita un aviso de pydantic por campos que empiezan con "model_"
    model_config = SettingsConfigDict(
        env_prefix="AUTOVISION_", env_file=".env", extra="ignore", protected_namespaces=()
    )

    # ---------- CORS ----------
    # Orígenes del frontend permitidos, separados por coma (en producción: el dominio de Vercel)
    cors_origins: str = "http://127.0.0.1:8001,http://localhost:8001"

    # ---------- Base de datos ----------
    # SQLite para uso local; en Render usar PostgreSQL (el disco del plan Free es efímero)
    database_url: str = "sqlite:///./autovision.db"
    # Carga el padrón con DATOS FICTICIOS si está vacío (solo demostración y pruebas)
    seed_demo: bool = False

    # ---------- Permisos ----------
    # Si auth_enabled=false (solo desarrollo local) todas las solicitudes actúan como administrador.
    auth_enabled: bool = False
    operator_token: str = ""   # escanear, ingresar, salir, ver activos, consultar estado del padrón
    admin_token: str = ""      # además: ver nombre/relación del padrón y el reporte de uso

    # ---------- Modelos de visión ----------
    load_models: bool = True               # false = arrancar sin modelos (pruebas y desarrollo de la API)

    # ---------- Límites de la imagen ----------
    max_image_mb: int = Field(default=5, gt=0)

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Una sola instancia de configuración para toda la app."""
    return Settings()
