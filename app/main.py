"""Evelynn Lite — a small, self-contained demo of how an agent's memory works.

This module is deliberately thin. It is the *walking skeleton*: the whole path from
the browser to the server exists and runs before any memory logic is written. Wiring
first, features second — a component that works but is never reached is worth nothing.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app import ollama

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


class TestModelRequest(BaseModel):
    """A model the user picked in the browser."""

    model: str = Field(min_length=1, max_length=200)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe.

    Used by Docker's healthcheck and by the acceptance test. It answers a single
    question — *is the server actually reachable?* — and nothing else, so that a
    failure here always means the same thing.
    """
    return {"status": "ok", "service": "evelynn-lite"}


@app.get("/api/models")
async def models() -> dict[str, object]:
    """List the models the user already has, split by what they can do.

    Always answers 200, even when Ollama is unreachable: the failure travels as a
    readable `error` the page can show. A 500 here would only give the browser a stack
    trace to hide.
    """
    found = await ollama.list_models()
    return {
        "chat": found.chat,
        "embedding": found.embedding,
        "error": found.error,
        "base_url": ollama.BASE_URL,
    }


@app.post("/api/models/test")
async def test_model(request: TestModelRequest) -> JSONResponse:
    """Prove the chosen model actually answers, not just that it was listed."""
    available = await ollama.list_models()
    if available.error:
        return JSONResponse(status_code=503, content={"error": available.error})

    # Only ever forward a name Ollama itself reported. The browser does not get to
    # decide what the server asks for.
    if request.model not in available.chat:
        return JSONResponse(
            status_code=400,
            content={"error": f"Unknown chat model: {request.model}"},
        )

    try:
        reply = await ollama.say_hello(request.model)
    except RuntimeError as exc:
        return JSONResponse(status_code=503, content={"error": str(exc)})

    return JSONResponse(content={"model": request.model, "reply": reply})


@app.get("/")
def index() -> FileResponse:
    """Serve the single page. There is only one, on purpose."""
    return FileResponse(STATIC_DIR / "index.html")
