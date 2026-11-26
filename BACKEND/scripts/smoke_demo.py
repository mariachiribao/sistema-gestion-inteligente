"""Smoke de la demo del MVP contra una API corriendo (local o Render).

Recorre la demo completa por HTTP, como el frontend:
  1. chat: "quiero abrir una cafeteria en av corrientes 2500" → rubro ambiguo (mesas o para llevar);
  2. "Para llevar. El local tiene 40 m2" → caso listo, 1.5.3, vía exprés, requisitos y costo;
  3. "el local no tiene entrepiso, es un local a la calle y es accesible" → datos del local declarados;
  4. expediente: crear (token), titular de muestra, documentos del kit con error (contrato de otra
     dirección) → bloquea; contrato correcto → ok; confirmar, declaraciones, presentar;
  5. checklist de la etapa C y cierre del expediente.

Uso:  python -m scripts.smoke_demo [--base-url http://127.0.0.1:8000] [--keep]
Gasta llamadas a la IA (chat y lectura de documentos que no estén en caché).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "sample_kit"


def check(cond: bool, label: str) -> None:
    print(("  OK  " if cond else "  FAIL ") + label)
    if not cond:
        raise SystemExit(1)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--keep", action="store_true", help="no cerrar el expediente al final")
    args = parser.parse_args()
    api = httpx.Client(base_url=args.base_url.rstrip("/") + "/api/v1", timeout=90)
    manifest = json.loads((KIT / "manifest.json").read_text(encoding="utf-8"))
    persona = manifest["persona"]

    def chat(message: str, cid: str | None) -> dict:
        started = time.monotonic()
        r = api.post("/chat", json={"conversation_id": cid, "message": message})
        check(r.status_code == 200, f"chat '{message[:40]}' → {r.status_code} ({time.monotonic() - started:.1f} s)")
        body = r.json()
        print(f"       [{body['state']}/{body['reply']['kind']}] {body['reply']['text'][:160]}")
        return body

    print("1. Chat")
    first = chat("quiero abrir una cafeteria en av corrientes 2500", None)
    cid = first["conversation_id"]
    check("activity_choice" in first["missing"], "rubro ambiguo: pide elegir")
    check({q["option_id"] for q in first["quick_replies"]} == {"1.5", "1.5.3"}, "botones 1.5 y 1.5.3")
    ready = chat("Para llevar. El local tiene 40 m2", cid)
    case = ready["case"]
    check(ready["state"] == "case_ready" and case["activity"]["code"] == "1.5.3", "caso listo con 1.5.3")
    check(case["procedure_type_mapping"]["procedure_type_code"] == "DDRR_E", "vía exprés")
    check((case.get("case_requirements") or {}).get("cost", {}).get("label") == "Gratuito", "costo con fuente (Gratuito)")
    check(ready["case_fields"]["surface_m2"]["value"] == 40, "superficie en case_fields")
    local = chat("el local no tiene entrepiso, es un local a la calle y es accesible", cid)
    check(local["case_fields"].get("has_mezzanine", {}).get("value") is False, "entrepiso declarado en el chat")

    print("2. Expediente")
    r = api.post(f"/chat/{cid}/case-file")
    check(r.status_code == 201, f"crear expediente → {r.status_code} {r.text[:200] if r.status_code != 201 else ''}")
    token = r.json()["token"]
    h = {"X-SGI-Case-Token": token}
    check(api.get(f"/case-files/{cid}").status_code == 403, "sin token → 403")
    r = api.patch(f"/case-files/{cid}", headers=h, json={
        "holder": {"kind": "humana", "nombre": persona["nombre"], "apellido": persona["apellido"],
                   "dni": persona["dni"], "cuit": persona["cuit"]},
        "premises": {"sells_excluded_products": False, "requires_specific_regime": False, "is_ph": False},
    })
    check(r.status_code == 200, f"titular y datos del local → {r.status_code}")

    def upload(item_id: str, slot: str) -> dict:
        started = time.monotonic()
        data = (KIT / f"{item_id}.pdf").read_bytes()
        r = api.post(f"/case-files/{cid}/documents", headers=h, data={"slot": slot},
                     files={"file": (f"{item_id}.pdf", data, "application/pdf")})
        check(r.status_code == 200, f"subir {item_id} → {r.status_code} ({time.monotonic() - started:.1f} s) {r.text[:200] if r.status_code != 200 else ''}")
        return r.json()

    r = api.post(f"/case-files/{cid}/documents", headers=h, data={"slot": "dni"},
                 files={"file": ("real.pdf", b"%PDF-1.4 documento real", "application/pdf")})
    check(r.status_code == 422 and r.json()["error"]["code"] == "NOT_SAMPLE_DOCUMENT", "documento fuera del kit → 422")
    upload("dni_ok", "dni")
    upload("constancia_ok", "constancia")
    view = upload("contrato_otra_direccion", "contrato")
    levels = {o["rule_id"]: o["level"] for o in view["review"]["observations"]}
    check(levels.get("contract_address_same_parcel") == "block", "contrato de otra dirección → bloquea (por SMP)")
    view = upload("contrato_ok", "contrato")
    levels = {o["rule_id"]: o["level"] for o in view["review"]["observations"]}
    check(levels.get("contract_address_same_parcel") == "ok", "contrato correcto → ok")
    r = api.post(f"/case-files/{cid}/submit", headers=h)
    check(r.status_code == 409, "presentar sin confirmar → 409")
    view = api.patch(f"/case-files/{cid}", headers=h, json={
        "documents": {s: {"confirm": True} for s in ("dni", "constancia", "contrato")},
        "declarations": {code: True for code, d in view["declarations"].items() if d["required"]},
    }).json()
    pending = [o for o in view["review"]["observations"] if o["level"] in ("block", "missing")]
    for o in pending:
        print(f"       pendiente: {o['rule_id']} {o['level']} {o['reason']}")
    check(view["review"]["ready_to_submit"], "listo para presentar")
    sub = api.post(f"/case-files/{cid}/submit", headers=h).json()["submission"]
    check(sub["number"].startswith("SIM-2228-") and "sin validez oficial" in sub["notice"], f"presentado {sub['number']}")
    view = api.patch(f"/case-files/{cid}", headers=h, json={"stage_acks": {f"C{i}": True for i in range(1, 7)}}).json()
    check(view["state"] == "completed", "checklist etapa C completo")

    print("3. Chat con el expediente")
    chat("¿Qué hago después de que me autoricen?", cid)
    history = api.get(f"/chat/{cid}").json()
    check(history["case"] is not None, "GET /chat restaura el caso")

    if not args.keep:
        check(api.delete(f"/case-files/{cid}", headers=h).status_code == 204, "cerrar expediente → 204")
    print(f"\nDemo completa OK (conversation_id {cid})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
