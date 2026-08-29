"""Evelynn Lite — a small, self-contained demo of how an agent's memory works.

This module is deliberately thin. It is the *walking skeleton*: the whole path from
the browser to the server exists and runs before any memory logic is written. Wiring
first, features second — a component that works but is never reached is worth nothing.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(
    title="Evelynn Lite",
    description="Watch an agent's memory being built, forgotten and recalled.",
    version="0.1.0",
    # No interactive docs *and* no schema: this is a demo page, not a public API.
    # Disabling docs_url alone still serves /openapi.json, which lists every route —
    # the test caught that. Reducing surface means closing all three.
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe.

    Used by Docker's healthcheck and by the acceptance test. It answers a single
    question — *is the server actually reachable?* — and nothing else, so that a
    failure here always means the same thing.
    """
    return {"status": "ok", "service": "evelynn-lite"}


@app.get("/")
def index() -> FileResponse:
    """Serve the single page. There is only one, on purpose."""
    return FileResponse(STATIC_DIR / "index.html")
