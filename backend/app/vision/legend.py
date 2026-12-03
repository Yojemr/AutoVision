"""Interpretación de la leyenda inferior de la placa (municipio o distrito de matrícula)."""
import difflib
import re
import unicodedata
from dataclasses import dataclass

from app.parking.localidades import LOCALIDADES


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


# {"MEDELLIN": "Medellín", ...}
_CONOCIDAS = {_sin_tildes(nombre).upper(): nombre for nombre in LOCALIDADES}


@dataclass
class Leyenda:
    estado: str              # determined | undetermined | unreadable
    texto: str | None        # texto leído, conservado por separado
    municipio: str | None    # solo si estado == determined


def interpretar_leyenda(texto: str | None) -> Leyenda:
    """Solo se determina el municipio si el texto es legible y corresponde a una localidad reconocida.

    - Texto vacío -> unreadable.
    - 'COLOMBIA' (o ambiguo / no reconocido) -> undetermined, sin municipio.
    """
    limpio = re.sub(r"[^A-Z ]", " ", _sin_tildes(texto or "").upper())
    limpio = " ".join(limpio.split())
    if not limpio:
        return Leyenda("unreadable", None, None)
    if "COLOMBIA" in limpio:
        return Leyenda("undetermined", limpio, None)
    coincidencias = difflib.get_close_matches(limpio, list(_CONOCIDAS), n=2, cutoff=0.85)
    if len(coincidencias) == 1:
        return Leyenda("determined", limpio, _CONOCIDAS[coincidencias[0]])
    return Leyenda("undetermined", limpio, None)  # varias coincidencias o ninguna = ambiguo
