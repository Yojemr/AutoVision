"""Configuración del backend.

Todo se lee de variables de entorno con prefijo AUTOVISION_ (o del archivo .env).
Ejemplo: AUTOVISION_MODEL_PROFILE=lite
"""
from functools import lru_cache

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
    model_profile: str = "lite"            # "lite" | "full" (ver app/vision/profiles.py)
    load_models: bool = True               # false = arrancar sin modelos (pruebas y desarrollo de la API)
    require_weights: bool = False          # true = si faltan los pesos del detector, el arranque falla
    plate_weights_path: str = "weights/plate_detector.pt"
    plate_weights_repo: str = ""           # repo de Hugging Face (fuente aprobada) si el archivo no existe
    plate_weights_file: str = ""
    plate_weights_source: str = ""         # procedencia y versión de los pesos (se registra al arrancar)
    plate_weights_license: str = ""        # condiciones de uso de los pesos (se registra al arrancar)

    # ---------- Límites de la imagen ----------
    max_image_mb: int = 5

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Una sola instancia de configuración para toda la app."""
    return Settings()
