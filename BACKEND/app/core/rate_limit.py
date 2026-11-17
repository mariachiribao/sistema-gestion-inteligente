"""Rate limiting en memoria por IP y grupo de rutas (ventana deslizante).

Alcance: un proceso (Render Free corre una sola instancia). Con varias réplicas
hace falta un almacén compartido (p. ej. Redis); ver docs/SEGURIDAD.md.

IP del cliente: por defecto `request.client.host`. Detrás de proxies confiables,
`TRUSTED_PROXY_HOPS=N` toma la N-ésima entrada desde la derecha de
`X-Forwarded-For` (la que agregó el primer proxy confiable). Las entradas más a la
izquierda las controla el cliente y nunca se usan, para no permitir que alguien
evada el límite enviando un `X-Forwarded-For` falso.
"""

from __future__ import annotations

import math
import time
from collections import OrderedDict, deque
from dataclasses import dataclass

from starlette.requests import Request

WINDOW_SECONDS = 60.0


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
        max_tracked_keys: int = 10_000,
        clock=time.monotonic,
    ) -> None:
        self.limits = dict(limits_per_minute)
        self.default = default_per_minute
        self.trusted_proxy_hops = max(0, trusted_proxy_hops)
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
        if path.startswith("/api/v1/territory"):
            return "territory"
        return "default"

    def client_ip(self, request: Request) -> str:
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
