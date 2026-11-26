"""Rate limiting en memoria por IP y grupo de rutas (ventana deslizante).

Alcance: un proceso (Render Free corre una sola instancia). Con varias réplicas
hace falta un almacén compartido (p. ej. Redis); ver docs/api/SEGURIDAD.md.

IP del cliente: por defecto `request.client.host`. Detrás de proxies confiables,
`TRUSTED_PROXY_HOPS=N` toma la N-ésima entrada desde la derecha de
`X-Forwarded-For` (la que agregó el primer proxy confiable). Las entradas más a la
izquierda las controla el cliente y nunca se usan, para no permitir que alguien
evada el límite enviando un `X-Forwarded-For` falso.

Frontend con server actions: todas sus llamadas llegan desde la IP de Cloudflare, así
que sin más información todos los usuarios compartirían el límite. Si se configura
`FRONTEND_PROXY_SECRET`, el servidor del frontend envía `X-SGI-Proxy-Token` (el secreto)
y `X-SGI-Client-IP` (la IP real del usuario, de `CF-Connecting-IP`), y el límite se
aplica a esa IP. Sin el secreto correcto, `X-SGI-Client-IP` se ignora: un cliente no
puede elegir su propia clave de límite.
"""

from __future__ import annotations

import hmac
import ipaddress
import math
import time
from collections import OrderedDict, deque
from dataclasses import dataclass

from starlette.requests import Request

WINDOW_SECONDS = 60.0
PROXY_TOKEN_HEADER = "x-sgi-proxy-token"
CLIENT_IP_HEADER = "x-sgi-client-ip"


@dataclass(frozen=True, slots=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


class SlidingWindowRateLimiter:
    def __init__(
        self,
        *,
        limits_per_minute: dict[str, int],
        default_per_minute: int,
        trusted_proxy_hops: int = 0,
        proxy_secret: str | None = None,
        max_tracked_keys: int = 10_000,
        clock=time.monotonic,
    ) -> None:
        self.limits = dict(limits_per_minute)
        self.default = default_per_minute
        self.trusted_proxy_hops = max(0, trusted_proxy_hops)
        self._proxy_secret = proxy_secret.encode() if proxy_secret else None
        self.max_tracked_keys = max_tracked_keys
        self._clock = clock
        self._hits: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()

    @staticmethod
    def group_for(path: str) -> str | None:
        """Grupo de límite por ruta. `None` = ruta exenta (health/ready para monitoreo)."""
        if path in ("/api/v1/health", "/api/v1/ready"):
            return None
        if path.startswith("/api/v1/assistant"):
            return "assistant"
        if path.startswith("/api/v1/case-files") or path.endswith("/case-file"):
            return "case_files"
        if path.startswith("/api/v1/chat"):
            return "chat"
        if path.startswith("/api/v1/territory"):
            return "territory"
        return "default"

    def _forwarded_user_ip(self, request: Request) -> str | None:
        """IP del usuario informada por el servidor del frontend, solo con el secreto correcto."""
        if self._proxy_secret is None:
            return None
        token = request.headers.get(PROXY_TOKEN_HEADER)
        if not token or not hmac.compare_digest(token.encode(), self._proxy_secret):
            return None
        raw = (request.headers.get(CLIENT_IP_HEADER) or "").strip()
        try:
            return str(ipaddress.ip_address(raw))
        except ValueError:
            return None

    def client_ip(self, request: Request) -> str:
        user_ip = self._forwarded_user_ip(request)
        if user_ip is not None:
            return user_ip
        if self.trusted_proxy_hops:
            forwarded = request.headers.get("x-forwarded-for", "")
            chain = [part.strip() for part in forwarded.split(",") if part.strip()]
            if len(chain) >= self.trusted_proxy_hops:
                return chain[-self.trusted_proxy_hops]
        return request.client.host if request.client else "unknown"

    def check(self, request: Request) -> RateLimitDecision | None:
        group = self.group_for(request.url.path)
        if group is None or request.method == "OPTIONS":
            return None
        limit = self.limits.get(group, self.default)
        key = (group, self.client_ip(request))
        now = self._clock()
        window_start = now - WINDOW_SECONDS

        hits = self._hits.get(key)
        if hits is None:
            hits = deque()
            self._hits[key] = hits
            self._evict_if_needed()
        else:
            self._hits.move_to_end(key)
        while hits and hits[0] <= window_start:
            hits.popleft()

        if len(hits) >= limit:
            retry_after = max(1, math.ceil(hits[0] + WINDOW_SECONDS - now))
            return RateLimitDecision(False, limit, 0, retry_after)
        hits.append(now)
        return RateLimitDecision(True, limit, limit - len(hits), 0)

    def _evict_if_needed(self) -> None:
        # Memoria acotada: descarta las claves menos recientes.
        while len(self._hits) > self.max_tracked_keys:
            self._hits.popitem(last=False)
