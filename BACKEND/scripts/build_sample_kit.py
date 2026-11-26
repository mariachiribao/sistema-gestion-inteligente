"""Genera el kit de documentos de muestra (ficticios) para la tramitación simulada.

Uso (desde BACKEND/):  python scripts/build_sample_kit.py

Escribe los PDF y `manifest.json` en `sample_kit/` y copia los PDF a
`FRONTEND/app/public/kit/` para que la persona los descargue. La salida es determinista
(sin fechas de generación), así que los sha256 del manifiesto no cambian entre corridas.

Reglas del kit (plan aprobado 25/11/2026):
  - Persona, local y documentos FICTICIOS, con la marca "MUESTRA FICTICIA" en cada página.
  - Sin logos ni formato de ARCA, RENAPER ni GCBA: diseño genérico.
  - Algunos documentos traen un error a propósito (dirección distinta, contrato vencido, CUIT que
    no coincide, entrepiso y superficie excedida) para mostrar la pre-revisión.
  - El backend solo acepta archivos cuyo hash esté en el manifiesto (CASE_FILES_KIT_ONLY).

Sin dependencias: escribe PDF 1.4 mínimos con la fuente Helvetica (WinAnsi).
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT_DIR = ROOT / "sample_kit"
FRONT_KIT_DIR = ROOT.parent / "FRONTEND" / "app" / "public" / "kit"

PERSONA = {"nombre": "María", "apellido": "Ejemplo Muestra", "dni": "11111111", "cuit": None}
WATERMARK = "MUESTRA FICTICIA - SIN VALIDEZ - SOLO PARA EL SIMULADOR TADiA"


def cuit_check_digit(base10: str) -> int:
    weights = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]
    total = sum(int(d) * w for d, w in zip(base10, weights, strict=True))
    digit = 11 - (total % 11)
    return 0 if digit == 11 else 9 if digit == 10 else digit


def make_cuit(prefix: str, dni: str) -> str:
    base = f"{prefix}{dni.zfill(8)}"
    return f"{prefix}-{dni.zfill(8)}-{cuit_check_digit(base)}"


PERSONA["cuit"] = make_cuit("27", PERSONA["dni"])
OTRO_CUIT = make_cuit("27", "22222222")


# --------------------------------------------------------------------------- PDF mínimo
def _esc(text: str) -> bytes:
    raw = text.encode("cp1252", errors="replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def build_pdf(title: str, lines: list[str]) -> bytes:
    """PDF de una página: marca de agua, título y líneas de texto."""
    ops: list[bytes] = []
    # Marca de agua diagonal, gris claro.
    ops.append(b"q 0.85 g BT /F1 22 Tf 0.7071 0.7071 -0.7071 0.7071 90 160 Tm (" + _esc(WATERMARK) + b") Tj ET Q")
    # Banda superior con la advertencia.
    ops.append(b"q 0.9 0.2 0.2 rg 40 790 515 22 re f Q")
    ops.append(b"BT /F2 11 Tf 1 1 1 rg 48 797 Td (" + _esc("MUESTRA FICTICIA - documento de prueba, no es un documento real") + b") Tj ET")
    ops.append(b"BT /F2 16 Tf 0 0 0 rg 40 755 Td (" + _esc(title) + b") Tj ET")
    y = 725
    for line in lines:
        font = b"/F2 11 Tf" if line.startswith("## ") else b"/F1 11 Tf"
        text = line[3:] if line.startswith("## ") else line
        ops.append(b"BT " + font + b" 0 0 0 rg 40 " + str(y).encode() + b" Td (" + _esc(text) + b") Tj ET")
        y -= 18 if line else 10
    ops.append(b"BT /F1 8 Tf 0.4 0.4 0.4 rg 40 40 Td (" + _esc("Generado por scripts/build_sample_kit.py (TADiA). Datos inventados.") + b") Tj ET")
    stream = b"\n".join(ops)

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


# --------------------------------------------------------------------------- documentos
NOMBRE = f"{PERSONA['nombre']} {PERSONA['apellido']}"


def dni_lines() -> list[str]:
    return [
        "## Documento de identidad (formato genérico de muestra)",
        "",
        f"Apellido: {PERSONA['apellido'].upper()}",
        f"Nombre: {PERSONA['nombre'].upper()}",
        "Número de documento: 11.111.111",
        "Fecha de nacimiento: 01/01/1990",
        "Nacionalidad: Argentina",
        "",
        "Este documento es inventado para practicar en el simulador.",
    ]


def constancia_lines(cuit: str) -> list[str]:
    return [
        "## Constancia de inscripción impositiva (formato genérico de muestra)",
        "",
        f"Apellido y nombre: {NOMBRE.upper()}",
        f"CUIT: {cuit}",
        "Régimen: Monotributo (Régimen Simplificado de Ingresos Brutos)",
        "Categoría: A",
        "Actividad principal: Venta de café, bebidas y alimentos para llevar",
        "Código de actividad: 000000 (código ficticio de muestra)",
        "Fecha de emisión: 01/11/2026",
    ]


def contrato_lines(domicilio: str, superficie: str, inicio: str, fin: str, extra: list[str] | None = None) -> list[str]:
    return [
        "## Contrato de locación comercial (muestra)",
        "",
        "Locador: INMOBILIARIA FICTICIA S.A.",
        f"Locataria: {NOMBRE.upper()}, DNI 11.111.111",
        f"Inmueble: local comercial ubicado en {domicilio}, Ciudad Autónoma de Buenos Aires.",
        f"Superficie cubierta del local: {superficie}.",
        *(extra or []),
        "Destino: comercio de venta de café y alimentos para llevar.",
        f"Plazo: desde el {inicio} hasta el {fin}.",
        "",
        "Firmas: (firmas de muestra)",
    ]


DOCS = [
    {
        "id": "dni_ok", "slot": "dni", "title": "DNI (muestra)", "lines": dni_lines(),
        "description": "DNI correcto de la persona de muestra.", "errors": [],
        "expected": {"nombre": "María", "apellido": "Ejemplo Muestra", "numero": "11111111"},
    },
    {
        "id": "constancia_ok", "slot": "constancia", "title": "Constancia de inscripción (muestra)",
        "lines": constancia_lines(PERSONA["cuit"]),
        "description": "Constancia con el CUIT de la titular.", "errors": [],
        "expected": {"cuit": PERSONA["cuit"].replace("-", ""), "nombre": NOMBRE},
    },
    {
        "id": "constancia_cuit_distinto", "slot": "constancia", "title": "Constancia de inscripción (muestra)",
        "lines": constancia_lines(OTRO_CUIT),
        "description": "Error a propósito: el CUIT no es el de la titular.", "errors": ["constancia_cuit_matches_holder", "cuit_contains_dni"],
        "expected": {"cuit": OTRO_CUIT.replace("-", ""), "nombre": NOMBRE},
    },
    {
        "id": "contrato_ok", "slot": "contrato", "title": "Contrato de locación (muestra)",
        "lines": contrato_lines("Av. Corrientes 2500", "40 m2", "01/10/2026", "30/09/2029"),
        "description": "Contrato vigente del local de Av. Corrientes 2500, 40 m².", "errors": [],
        "expected": {"domicilio": "Av. Corrientes 2500", "superficie_m2": 40, "fin": "2029-09-30", "menciona_entrepiso": False},
    },
    {
        "id": "contrato_otra_direccion", "slot": "contrato", "title": "Contrato de locación (muestra)",
        "lines": contrato_lines("Av. Corrientes 2650", "40 m2", "01/10/2026", "30/09/2029"),
        "description": "Error a propósito: el contrato es de otra dirección (otra parcela).", "errors": ["contract_address_same_parcel"],
        "expected": {"domicilio": "Av. Corrientes 2650", "superficie_m2": 40, "fin": "2029-09-30", "menciona_entrepiso": False},
    },
    {
        "id": "contrato_vencido", "slot": "contrato", "title": "Contrato de locación (muestra)",
        "lines": contrato_lines("Av. Corrientes 2500", "40 m2", "01/06/2023", "31/05/2026"),
        "description": "Error a propósito: el contrato venció el 31/05/2026.", "errors": ["contract_in_force"],
        "expected": {"domicilio": "Av. Corrientes 2500", "superficie_m2": 40, "fin": "2026-05-31", "menciona_entrepiso": False},
    },
    {
        "id": "contrato_entrepiso_240m2", "slot": "contrato", "title": "Contrato de locación (muestra)",
        "lines": contrato_lines("Av. Corrientes 2500", "240 m2", "01/10/2026", "30/09/2029",
                                extra=["El local cuenta con un entrepiso de 30 m2 destinado a depósito."]),
        "description": "Error a propósito: 240 m² (supera los 200 m² de la vía exprés) y con entrepiso.",
        "errors": ["contract_surface_consistent", "contract_mezzanine_consistent"],
        "expected": {"domicilio": "Av. Corrientes 2500", "superficie_m2": 240, "fin": "2029-09-30", "menciona_entrepiso": True},
    },
    {
        "id": "reglamento_ph", "slot": "reglamento", "title": "Reglamento de copropiedad (muestra)",
        "lines": [
            "## Reglamento de copropiedad y administración - Edificio Ficticio",
            "",
            "Inmueble: Av. Corrientes 2500, Ciudad Autónoma de Buenos Aires.",
            "Artículo 5: Las unidades funcionales de planta baja podrán destinarse a uso",
            "comercial, incluida la venta de alimentos y bebidas.",
            "Artículo 6: Las unidades de los pisos altos son de uso exclusivo de vivienda.",
        ],
        "description": "Reglamento de un PH que permite el uso comercial en planta baja.", "errors": [],
        "expected": {"prohibe_actividad": "no"},
    },
]


def main() -> None:
    KIT_DIR.mkdir(parents=True, exist_ok=True)
    FRONT_KIT_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    for doc in DOCS:
        data = build_pdf(doc["title"], doc["lines"])
        name = f"{doc['id']}.pdf"
        (KIT_DIR / name).write_bytes(data)
        shutil.copyfile(KIT_DIR / name, FRONT_KIT_DIR / name)
        items.append({
            "id": doc["id"], "file": name, "slot": doc["slot"], "mime_type": "application/pdf",
            "sha256": hashlib.sha256(data).hexdigest(), "size": len(data),
            "description": doc["description"], "expected_errors": doc["errors"], "expected_fields": doc["expected"],
        })
    manifest = {
        "version": 1,
        "notice": "Documentos FICTICIOS para el simulador. No son documentos reales ni tienen validez.",
        "persona": {"nombre": PERSONA["nombre"], "apellido": PERSONA["apellido"], "dni": PERSONA["dni"], "cuit": PERSONA["cuit"]},
        "local": {"direccion": "Av. Corrientes 2500", "superficie_m2": 40},
        "items": items,
    }
    (KIT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(items)} documentos en {KIT_DIR} (copiados a {FRONT_KIT_DIR})")


if __name__ == "__main__":
    main()
