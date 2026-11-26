"""Comprueba que el parser de USIG acepte JSON normal y respuestas JSONP."""

from app.integrations.usig import USIGClient


def test_json():
    assert USIGClient.parse_response('{"x":"1"}')["x"] == "1"


def test_jsonp():
    assert USIGClient.parse_response('({"x":"1"})')["x"] == "1"


def test_https_connect_failure_falls_back_to_http_and_remembers_it():
    import asyncio

    import httpx

    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.scheme)
        if request.url.scheme == "https":
            raise httpx.ConnectError("TLS handshake reset", request=request)
        return httpx.Response(200, json={"ok": True})

    async def scenario():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        usig = USIGClient("https://ws.usig/rest", "https://ws.usig", "https://ws.usig/geocoder/2.2", client=client, max_retries=0)
        first = await usig.normalize_and_geocode("corrientes", 2500)
        second = await usig.normalize_and_geocode("corrientes", 2500)
        await client.aclose()
        return first, second

    first, second = asyncio.run(scenario())
    assert first == second == {"ok": True}
    # Primer pedido: HTTPS falla y pasa a HTTP; el segundo va directo por HTTP.
    assert seen == ["https", "http", "http"]
