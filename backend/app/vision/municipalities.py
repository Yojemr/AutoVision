"""Municipios y distritos usados para interpretar la leyenda inferior.

La lista reúne capitales departamentales y municipios frecuentes. Un texto
que no corresponde a una localidad reconocida queda sin determinar. La
comparación ignora tildes, mayúsculas y separadores como guiones o puntos.
"""

from __future__ import annotations

from .text import normalize_name

CANONICAL_MUNICIPALITIES: tuple[str, ...] = (
    "Aguachica",
    "Apartadó",
    "Arauca",
    "Armenia",
    "Barrancabermeja",
    "Barranquilla",
    "Bello",
    "Bogotá D.C.",
    "Bucaramanga",
    "Buenaventura",
    "Buga",
    "Cali",
    "Cartagena",
    "Cartago",
    "Chía",
    "Cúcuta",
    "Dosquebradas",
    "Duitama",
    "Envigado",
    "Facatativá",
    "Florencia",
    "Girardot",
    "Honda",
    "Ibagué",
    "Inírida",
    "Ipiales",
    "Itagüí",
    "La Dorada",
    "Leticia",
    "Lorica",
    "Magangué",
    "Maicao",
    "Manizales",
    "Medellín",
    "Mitú",
    "Mocoa",
    "Montería",
    "Neiva",
    "Ocaña",
    "Palmira",
    "Pamplona",
    "Pasto",
    "Pereira",
    "Popayán",
    "Providencia",
    "Puerto Carreño",
    "Quibdó",
    "Riohacha",
    "Rionegro",
    "San Andrés",
    "San José del Guaviare",
    "Santa Marta",
    "Sincelejo",
    "Soacha",
    "Sogamoso",
    "Tuluá",
    "Tumaco",
    "Tunja",
    "Turbo",
    "Valledupar",
    "Villavicencio",
    "Yopal",
    "Zipaquirá",
)

# Alias frecuentes en la leyenda o producidos por el OCR.
RAW_ALIASES: tuple[tuple[str, str], ...] = (
    ("Bogotá", "Bogotá D.C."),
    ("Bogotá DC", "Bogotá D.C."),
    ("Bogotá D C", "Bogotá D.C."),
    ("Santa Fe de Bogotá", "Bogotá D.C."),
    ("Bogotá Distrito Capital", "Bogotá D.C."),
    ("Cartagena de Indias", "Cartagena"),
    ("San José de Cúcuta", "Cúcuta"),
    ("San Juan de Pasto", "Pasto"),
    ("San Andrés Islas", "San Andrés"),
    ("San Andrés y Providencia", "San Andrés"),
    ("Barranquilla Atlántico", "Barranquilla"),
)


def _build_indexes() -> tuple[dict[str, str], tuple[str, ...]]:
    index: dict[str, str] = {}
    for name in CANONICAL_MUNICIPALITIES:
        index[normalize_name(name)] = name
    for alias, target in RAW_ALIASES:
        index.setdefault(normalize_name(alias), target)
    canonical = tuple(sorted(set(CANONICAL_MUNICIPALITIES)))
    return index, canonical


MUNICIPALITY_INDEX, CANONICAL_NAMES = _build_indexes()
NORMALIZED_NAMES = tuple(sorted(MUNICIPALITY_INDEX))
