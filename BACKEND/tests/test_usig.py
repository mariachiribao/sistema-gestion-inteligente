"""Comprueba que el parser de USIG acepte JSON normal y respuestas JSONP."""

from app.integrations.usig import USIGClient


def test_json():
    assert USIGClient.parse_response('{"x":"1"}')["x"] == "1"


def test_jsonp():
    assert USIGClient.parse_response('({"x":"1"})')["x"] == "1"
