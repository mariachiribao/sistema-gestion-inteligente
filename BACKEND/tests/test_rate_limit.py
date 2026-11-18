"""Rate limiting por IP y grupo de rutas."""

from __future__ import annotations

from types import SimpleNamespace

from app.core.rate_limit import SlidingWindowRateLimiter
from app.main import app


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def fake_request(path: str, ip: str = "1.1.1.1", forwarded: str | None = None, method: str = "POST", extra=None):
    headers = {"x-forwarded-for": forwarded} if forwarded else {}
    headers.update(extra or {})
    return SimpleNamespace(
        url=SimpleNamespace(path=path),
        method=method,
        headers=headers,
        client=SimpleNamespace(host=ip),
    )


def test_limit_applies_per_group_and_resets_after_window():
    clock = FakeClock()
    limiter = SlidingWindowRateLimiter(limits_per_minute={"territory": 2}, default_per_minute=100, clock=clock)
    assert limiter.check(fake_request("/api/v1/territory")).allowed
    assert limiter.check(fake_request("/api/v1/territory")).allowed
    blocked = limiter.check(fake_request("/api/v1/territory"))
    assert not blocked.allowed and blocked.retry_after_seconds == 60
    # Otro grupo y otra IP no comparten el contador.
    assert limiter.check(fake_request("/api/v1/activities", method="GET")).allowed
    assert limiter.check(fake_request("/api/v1/territory", ip="2.2.2.2")).allowed
    clock.now += 61
    assert limiter.check(fake_request("/api/v1/territory")).allowed


def test_health_ready_and_preflight_are_exempt():
    limiter = SlidingWindowRateLimiter(limits_per_minute={}, default_per_minute=1)
    for _ in range(5):
        assert limiter.check(fake_request("/api/v1/health", method="GET")) is None
        assert limiter.check(fake_request("/api/v1/ready", method="GET")) is None
        assert limiter.check(fake_request("/api/v1/territory", method="OPTIONS")) is None


def test_spoofed_forwarded_for_is_ignored_without_trusted_proxies():
    limiter = SlidingWindowRateLimiter(limits_per_minute={"territory": 1}, default_per_minute=100)
    assert limiter.check(fake_request("/api/v1/territory", forwarded="9.9.9.1")).allowed
    # Cambiar X-Forwarded-For no da un contador nuevo: se usa la IP de la conexión.
    assert not limiter.check(fake_request("/api/v1/territory", forwarded="9.9.9.2")).allowed


def test_trusted_proxy_hop_uses_rightmost_entry_not_client_controlled_ones():
    limiter = SlidingWindowRateLimiter(limits_per_minute={"territory": 1}, default_per_minute=100, trusted_proxy_hops=1)
    assert limiter.client_ip(fake_request("/x", forwarded="6.6.6.6, 203.0.113.7")) == "203.0.113.7"
    assert limiter.check(fake_request("/api/v1/territory", forwarded="1.0.0.1, 203.0.113.7")).allowed
    assert not limiter.check(fake_request("/api/v1/territory", forwarded="1.0.0.2, 203.0.113.7")).allowed


def test_tracked_keys_are_bounded():
    limiter = SlidingWindowRateLimiter(limits_per_minute={}, default_per_minute=10, max_tracked_keys=3)
    for i in range(10):
        limiter.check(fake_request("/api/v1/activities", ip=f"10.0.0.{i}", method="GET"))
    assert len(limiter._hits) == 3


def test_api_returns_429_envelope_with_retry_after_and_cors(client):
    app.state.rate_limiter = SlidingWindowRateLimiter(limits_per_minute={"territory": 1}, default_per_minute=100)
    body = {"activity": "Cafetería", "address": "Corrientes 2500"}
    origin = {"Origin": "http://localhost:3000"}
    assert client.post("/api/v1/territory", json=body, headers=origin).status_code == 200
    response = client.post("/api/v1/territory", json=body, headers=origin)
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "RATE_LIMITED"
    assert int(response.headers["Retry-After"]) >= 1
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    # /health sigue disponible para el monitoreo de Render.
    assert client.get("/api/v1/health").status_code == 200


def test_rate_limit_can_be_disabled(client, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    app.state.rate_limiter = SlidingWindowRateLimiter(limits_per_minute={"territory": 1}, default_per_minute=1)
    for _ in range(3):
        assert client.post("/api/v1/territory", json={"activity": "Cafetería"}).status_code == 200


SECRET = "s" * 40


def from_frontend(user_ip: str, token: str = SECRET):
    # Todas las llamadas del frontend llegan desde la misma IP (Cloudflare).
    return fake_request("/api/v1/assistant", ip="104.16.0.1", extra={"x-sgi-proxy-token": token, "x-sgi-client-ip": user_ip})


def test_frontend_secret_limits_per_real_user_ip():
    limiter = SlidingWindowRateLimiter(limits_per_minute={"assistant": 1}, default_per_minute=100, proxy_secret=SECRET)
    assert limiter.check(from_frontend("190.1.1.1")).allowed
    assert not limiter.check(from_frontend("190.1.1.1")).allowed
    # Otro usuario detrás del mismo Cloudflare tiene su propio contador.
    assert limiter.check(from_frontend("2800:810::1")).allowed


def test_client_ip_header_is_ignored_without_valid_secret():
    limiter = SlidingWindowRateLimiter(limits_per_minute={}, default_per_minute=100, proxy_secret=SECRET)
    assert limiter.client_ip(from_frontend("190.1.1.1", token="otro-token")) == "104.16.0.1"
    assert limiter.client_ip(from_frontend("no-es-una-ip")) == "104.16.0.1"
    without_secret = SlidingWindowRateLimiter(limits_per_minute={}, default_per_minute=100)
    assert without_secret.client_ip(from_frontend("190.1.1.1")) == "104.16.0.1"
