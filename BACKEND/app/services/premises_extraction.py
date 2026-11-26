"""Extracción determinista de los datos del local que deciden la vía exprés.

Res. 96/AGC/25, Anexo I, art. 23 a): sin entrepiso, fuera de galerías, centros comerciales,
mercados, patios gastronómicos y estaciones, con condiciones de accesibilidad. Estos datos no
los conoce el sistema: los declara la persona ("el local no tiene entrepiso", "está en una
galería"). Solo se acepta lo que el mensaje dice de forma explícita; ante una negación ambigua
no se infiere nada (queda "a verificar").
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.services.procedure_eligibility import LOCATION_TYPE_NONE


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


_NEG = r"(?:no|sin|ni)"

_MEZZANINE_NO = re.compile(r"\b(?:sin\s+(?:un\s+)?entrepiso|no\s+(?:tiene|tenemos|tengo|hay|cuenta\s+con)\s+(?:un\s+)?entrepiso)\b")
_MEZZANINE_YES = re.compile(r"\b(?:con|tiene|tenemos|tengo|hay|cuenta\s+con)\s+(?:un\s+)?entrepiso\b")

# Ubicaciones excluidas: la mención afirmativa ("está en una galería") declara la ubicación.
_LOCATIONS = (
    ("galeria", re.compile(r"\bgalerias?\b(?!\s+de\s+arte)")),
    ("centro_comercial", re.compile(r"\b(?:shopping|centro\s+comercial)\b")),
    ("paseo_compras", re.compile(r"\bpaseo\s+de\s+compras\b")),
    ("patio_gastronomico", re.compile(r"\b(?:patio|mercado)\s+(?:gastronomico|de\s+comidas)\b")),
    ("mercado", re.compile(r"\bmercado\b(?!\s+(?:gastronomico|de\s+comidas|libre|pago))")),
    ("estacion_subte", re.compile(r"\bestacion\s+(?:de\s+)?(?:subte|subterraneo)\b")),
    ("estacion_tren", re.compile(r"\bestacion\s+(?:de\s+)?(?:tren|ferrocarril)\b")),
    ("aeropuerto", re.compile(r"\baeropuerto\b")),
    ("complejo_comercial", re.compile(r"\bcomplejo\s+comercial\b")),
)
_LOCATION_STREET = re.compile(r"\b(?:local\s+)?(?:a|sobre|da\s+a)\s+la\s+calle\b|\bcon\s+frente\s+a\s+la\s+calle\b")

_PH_NO = re.compile(r"\bno\s+es\s+(?:un\s+)?(?:ph|propiedad\s+horizontal)\b")
_PH_YES = re.compile(r"\b(?:es|en)\s+(?:un\s+|una\s+)?(?:ph|propiedad\s+horizontal)\b")

_ACCESS_NO = re.compile(rf"\b(?:no\s+es\s+accesible|no\s+cumple\s+(?:con\s+)?(?:la\s+)?accesibilidad|{_NEG}\s+rampa)\b")
_ACCESS_YES = re.compile(r"\b(?:es\s+accesible|cumple\s+(?:con\s+)?(?:la\s+|las\s+condiciones\s+de\s+)?accesibilidad|tiene\s+rampa)\b")


def _negated_before(text: str, start: int) -> bool:
    """True si hay una negación en las 3 palabras previas ("no está en una galería")."""
    window = text[max(0, start - 30):start].split()[-4:]
    return any(word in ("no", "ni", "sin", "nunca") for word in window)


def extract_premises(message: str) -> dict[str, Any]:
    """Datos del local declarados explícitamente en el mensaje (campos de `premises`)."""
    text = _norm(message or "")
    if not text:
        return {}
    found: dict[str, Any] = {}

    if _MEZZANINE_NO.search(text):
        found["has_mezzanine"] = False
    elif (match := _MEZZANINE_YES.search(text)) and not _negated_before(text, match.start()):
        found["has_mezzanine"] = True

    for code, pattern in _LOCATIONS:
        match = pattern.search(text)
        if match and not _negated_before(text, match.start()):
            found["location_type"] = code
            break
    else:
        if _LOCATION_STREET.search(text):
            found["location_type"] = LOCATION_TYPE_NONE

    if _PH_NO.search(text):
        found["is_ph"] = False
    elif _PH_YES.search(text):
        found["is_ph"] = True

    if _ACCESS_NO.search(text):
        found["accessibility_compliant"] = False
    elif _ACCESS_YES.search(text):
        found["accessibility_compliant"] = True

    return found
