"""Contrato HTTP del expediente simulado (servicio reemplazado por un doble)."""

from __future__ import annotations

import uuid

from app.core.config import settings
from app.services.case_file import CaseFileError

CONV = "7f3c2a10-5b1e-4c8a-9d2f-6a1b0c9e8d71"
HEADERS = {"X-SGI-Case-Token": "t0k3n"}


def test_create_returns_token_once_and_routes_pass_the_header(client, fakes):
    created = client.post(f"/api/v1/chat/{CONV}/case-file")
    assert created.status_code == 201 and created.json()["token"] == "t0k3n"
    assert client.get(f"/api/v1/case-files/{CONV}", headers=HEADERS).status_code == 200
    assert fakes["case_files"].calls[-1] == ("get", (uuid.UUID(CONV), "t0k3n"))


def test_patch_validates_body_and_forwards_premises(client, fakes):
    body = {"surface_m2": 40, "premises": {"has_mezzanine": False, "location_type": "galeria"},
            "declarations": {"DDJJ_RUBRO": True}, "documents": {"contrato": {"confirm": True}}}
    assert client.patch(f"/api/v1/case-files/{CONV}", json=body, headers=HEADERS).status_code == 200
    sent = fakes["case_files"].calls[-1][1][2]
    assert sent["premises"] == {"has_mezzanine": False, "location_type": "galeria"} and sent["surface_m2"] == 40
    bad = client.patch(f"/api/v1/case-files/{CONV}", json={"premises": {"location_type": "luna"}}, headers=HEADERS)
    assert bad.status_code == 422
    assert client.patch(f"/api/v1/case-files/{CONV}", json={"inventado": 1}, headers=HEADERS).status_code == 422


def test_upload_is_multipart_and_too_large_is_413(client, fakes, monkeypatch):
    response = client.post(f"/api/v1/case-files/{CONV}/documents", headers=HEADERS,
                           data={"slot": "dni"}, files={"file": ("dni.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert response.status_code == 200
    assert fakes["case_files"].calls[-1] == ("upload", (uuid.UUID(CONV), "t0k3n", "dni", 10))
    monkeypatch.setattr(settings, "case_file_max_upload_bytes", 100)
    big = client.post(f"/api/v1/case-files/{CONV}/documents", headers=HEADERS,
                      data={"slot": "dni"}, files={"file": ("dni.pdf", b"%PDF" + b"x" * 200_000, "application/pdf")})
    assert big.status_code == 413 and big.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_service_errors_keep_their_code_and_status(client, fakes):
    fakes["case_files"].error = CaseFileError(422, "NOT_SAMPLE_DOCUMENT", "Usá el kit de muestra.")
    response = client.post(f"/api/v1/case-files/{CONV}/documents", headers=HEADERS,
                           data={"slot": "dni"}, files={"file": ("x.pdf", b"%PDF-1.4", "application/pdf")})
    assert response.status_code == 422 and response.json()["error"]["code"] == "NOT_SAMPLE_DOCUMENT"
    fakes["case_files"].error = CaseFileError(409, "CASE_FILE_NOT_READY", "No.", {"blocking": 2})
    response = client.post(f"/api/v1/case-files/{CONV}/submit", headers=HEADERS)
    assert response.status_code == 409 and response.json()["error"]["details"]["blocking"] == 2


def test_close_is_204_and_flow_is_public(client):
    assert client.delete(f"/api/v1/case-files/{CONV}", headers=HEADERS).status_code == 204
    flow = client.get("/api/v1/flows/ddrr_expres_1_5_3").json()
    assert len(flow["steps"]) == 18 and flow["cost"]["label"] == "Gratuito"
    assert client.get("/api/v1/flows/otro").status_code == 404


def test_disabled_is_503(client, monkeypatch):
    monkeypatch.setattr(settings, "case_files_enabled", False)
    assert client.get(f"/api/v1/case-files/{CONV}", headers=HEADERS).status_code == 503
