"""Redacción de datos personales en texto libre antes de enviarlo a la IA o guardarlo.

Plan gratuito de Gemini: el proveedor puede usar el contenido (ver docs/api/SEGURIDAD.md §3).
Se reemplazan correos y secuencias de 7 o más dígitos (DNI, CUIT/CUIL, teléfonos, tarjetas).
No afecta alturas de calle ("Corrientes 2500"), superficies ("80 m2") ni fechas ("05/11/2026"):
tienen menos de 7 dígitos seguidos o separadores que no se consideran parte del número.
"""

from __future__ import annotations

import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Dígitos con separadores típicos de documentos y teléfonos (espacio, punto, guion, paréntesis, +).
_NUMBER_RUN = re.compile(r"\+?\(?\d[\d\s.()\-]*\d")
_MIN_DIGITS = 7


def redact_personal_data(text: str) -> tuple[str, bool]:
    """Devuelve (texto redactado, si se redactó algo)."""
    changed = False

    def email(_match: re.Match) -> str:
        nonlocal changed
        changed = True
        return "[correo]"

    def number(match: re.Match) -> str:
        nonlocal changed
        value = match.group(0)
        if sum(ch.isdigit() for ch in value) >= _MIN_DIGITS:
            changed = True
            return "[número]"
        return value

    redacted = _EMAIL.sub(email, text)
    redacted = _NUMBER_RUN.sub(number, redacted)
    return redacted, changed
