"""Arranca la API en desarrollo local, compatible con Windows.

En Windows, uvicorn usa por defecto `ProactorEventLoop`, que psycopg async no
soporta. Este lanzador fuerza un `SelectorEventLoop`. En Linux (Render/Docker)
no hace falta: el Dockerfile sigue usando `uvicorn app.main:app`.

Uso (PowerShell):
    $env:SGI_ENV_FILE=".env.local"; python scripts/run_local.py --port 8000
"""

from __future__ import annotations

import argparse
import asyncio
import selectors
import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true", help="No soportado con el loop forzado; usar solo en Linux/macOS")
    args = parser.parse_args()

    config = uvicorn.Config("app.main:app", host=args.host, port=args.port, loop="none")
    server = uvicorn.Server(config)

    if sys.platform == "win32":
        asyncio.run(
            server.serve(),
            loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()),
        )
    else:
        asyncio.run(server.serve())


if __name__ == "__main__":
    main()
