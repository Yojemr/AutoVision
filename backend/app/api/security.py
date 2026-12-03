"""Permisos validados en el SERVIDOR (independientes de CORS, que solo limita al navegador).

Dos roles, cada uno con su token (Authorization: Bearer <token>):
- operador:       escanear, registrar ingreso/salida, ver activos, consultar el ESTADO del padrón.
- administrador:  además, ver nombre/relación del padrón y el reporte de uso (historial).

Con AUTOVISION_AUTH_ENABLED=false (solo desarrollo local) todas las solicitudes actúan como administrador.
"""
import secrets
from enum import IntEnum
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.errors import error
from app.config import Settings, get_settings

# auto_error=False: respondemos nosotros con el formato de error uniforme
esquema_bearer = HTTPBearer(auto_error=False, description="Token de operador o de administrador.")


class Rol(IntEnum):
    OPERADOR = 1
    ADMIN = 2


def _coincide(recibido: str, esperado: str) -> bool:
    # compare_digest evita ataques por tiempo de respuesta; esperado vacío nunca coincide
    return bool(esperado) and secrets.compare_digest(recibido.encode(), esperado.encode())


def obtener_rol(
    credenciales: Annotated[HTTPAuthorizationCredentials | None, Depends(esquema_bearer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Rol:
    if not settings.auth_enabled:
        return Rol.ADMIN
    if credenciales is None:
        raise error(401, "UNAUTHENTICATED", "Falta el token de acceso.", headers={"WWW-Authenticate": "Bearer"})
    if _coincide(credenciales.credentials, settings.admin_token):
        return Rol.ADMIN
    if _coincide(credenciales.credentials, settings.operator_token):
        return Rol.OPERADOR
    raise error(401, "INVALID_TOKEN", "Token no válido.", headers={"WWW-Authenticate": "Bearer"})


def requiere_operador(rol: Annotated[Rol, Depends(obtener_rol)]) -> Rol:
    """Cualquier rol autenticado (operador o administrador)."""
    return rol


def requiere_admin(rol: Annotated[Rol, Depends(obtener_rol)]) -> Rol:
    if rol < Rol.ADMIN:
        raise error(403, "FORBIDDEN", "Tu rol no tiene permiso para esta operación.")
    return rol
