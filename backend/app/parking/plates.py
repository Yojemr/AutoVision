"""Normalización y validación de placas colombianas."""
import re

# Carros y similares: 3 letras + 3 números (KLM456)
PATRON_CARRO = re.compile(r"^[A-Z]{3}\d{3}$")
# Motos: 3 letras + 2 números + 1 letra (ABC12D)
PATRON_MOTO = re.compile(r"^[A-Z]{3}\d{2}[A-Z]$")


def normalizar_placa(texto: str) -> str:
    """Mayúsculas y sin espacios, guiones ni otros separadores: 'klm-456' -> 'KLM456'."""
    return re.sub(r"[^A-Za-z0-9]", "", texto).upper()


def es_placa_valida(placa: str) -> bool:
    """True si la placa (ya normalizada) cumple alguno de los formatos admitidos."""
    return bool(PATRON_CARRO.match(placa) or PATRON_MOTO.match(placa))
