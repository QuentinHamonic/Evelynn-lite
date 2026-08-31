"""Talking to the user's own Ollama.

This project ships no model. It asks the Ollama already running on the user's machine
which models *they* have, and lets them pick one. Nothing to configure, nothing to guess.

The base URL comes from the server's configuration only - never from the browser. Letting
a page choose which address the server calls would turn this demo into an open proxy for
anything reachable from the container.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

import httpx

# From inside a container, "localhost" is the container itself; the host running Ollama is
# reached through host.docker.internal (mapped to the gateway in docker-compose.yml).
BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://host.docker.internal:11434").rstrip("/")

# Short on purpose: an unreachable Ollama must fail fast and visibly, not hang the page.
LIST_TIMEOUT_S = 5.0
# Generation is slower, especially on the first call when the model is loaded into memory.
GENERATE_TIMEOUT_S = 120.0


@dataclass(frozen=True)
class Models:
    """What the user has available, split by what it can actually do."""

    chat: list[str] = field(default_factory=list)
    embedding: list[str] = field(default_factory=list)
    #: Human-readable reason when the list could not be fetched. None means success.
    error: str | None = None

    @property
    def reachable(self) -> bool:
        return self.error is None


def _friendly_error(exc: Exception) -> str:
    """Turn a connection failure into something a visitor can act on.

    An error the user cannot act on is barely better than an empty screen.
    """
    if isinstance(exc, httpx.ConnectError):
        return (
            f"Could not reach Ollama at {BASE_URL}. Is it running? "
            "If this app runs in Docker, the host is reached via host.docker.internal."
        )
    if isinstance(exc, httpx.TimeoutException):
        return f"Ollama did not answer within {LIST_TIMEOUT_S:.0f}s at {BASE_URL}."
    return f"Unexpected error talking to Ollama: {exc}"


async def list_models() -> Models:
    """Ask Ollama what is installed, split into chat models and embedding models.

    Ollama reports a `capabilities` list per model, so this is read from the source
    rather than guessed from names - "nomic-embed-text" happens to say what it is, but
    plenty of models do not.
    """
    try:
        async with httpx.AsyncClient(timeout=LIST_TIMEOUT_S) as client:
            response = await client.get(f"{BASE_URL}/api/tags")
            response.raise_for_status()
            payload = response.json()
    except Exception as exc:  # noqa: BLE001 - every failure here is reported, never swallowed
        return Models(error=_friendly_error(exc))

    chat: list[str] = []
    embedding: list[str] = []
    for entry in payload.get("models") or []:
        name = entry.get("name")
        if not name:
            continue
        capabilities = entry.get("capabilities") or []
        if "embedding" in capabilities:
            embedding.append(name)
        # A model can be listed with no capabilities at all on older Ollama versions.
        # Treat it as a chat model: being slightly too permissive in a picker is harmless,
        # being empty is not.
        if "completion" in capabilities or not capabilities:
            chat.append(name)

    return Models(chat=sorted(chat), embedding=sorted(embedding))


async def chat(model: str, history: list[dict[str, str]]) -> str:
    """Answer, given the raw transcript so far.

    Note what this does *not* do: it looks up nothing. The continuity a visitor feels at
    this step comes entirely from replaying the transcript - which is exactly how a plain
    chatbot works, and exactly what a memory is not. Once the transcript scrolls past the
    window, that continuity is gone. Step 3 is where something durable starts to exist.
    """
    try:
        async with httpx.AsyncClient(timeout=GENERATE_TIMEOUT_S) as client:
            response = await client.post(
                f"{BASE_URL}/api/chat",
                json={"model": model, "messages": history, "stream": False},
            )
            response.raise_for_status()
            return (response.json().get("message", {}).get("content") or "").strip()
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(_friendly_error(exc)) from exc


async def extract_json(model: str, prompt: str) -> dict:
    """Ask the model for structured output, and insist on getting it.

    Ollama's `format: "json"` constrains generation to valid JSON, which small models
    otherwise get wrong often enough to be unusable - a stray sentence before the object,
    a trailing comma, a code fence. Constraining the decoder is far more reliable than
    asking politely in the prompt and repairing the mess afterwards.
    """
    try:
        async with httpx.AsyncClient(timeout=GENERATE_TIMEOUT_S) as client:
            response = await client.post(
                f"{BASE_URL}/api/generate",
                json={"model": model, "prompt": prompt, "stream": False, "format": "json"},
            )
            response.raise_for_status()
            raw = response.json().get("response") or "{}"
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(_friendly_error(exc)) from exc

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        # Even constrained, a model can stop mid-object when it runs out of tokens.
        raise RuntimeError(f"The model did not return usable JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise RuntimeError("The model returned JSON, but not an object.")
    return parsed


async def embed(model: str, text: str) -> list[float]:
    """Turn text into a vector, using the user's own embedding model.

    Going through Ollama means the container needs no machine-learning stack of its own:
    no PyTorch, no model library, nothing to download at build time. The user already has
    a model server running - it may as well do this too.
    """
    try:
        async with httpx.AsyncClient(timeout=GENERATE_TIMEOUT_S) as client:
            response = await client.post(
                f"{BASE_URL}/api/embeddings", json={"model": model, "prompt": text}
            )
            response.raise_for_status()
            vector = response.json().get("embedding") or []
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(_friendly_error(exc)) from exc

    if not vector:
        raise RuntimeError(f"{model} returned an empty embedding.")
    return [float(value) for value in vector]


async def say_hello(model: str) -> str:
    """Send one tiny prompt, to prove the chosen model really answers.

    This is the end-to-end proof of step 1: the picker showing a name only means Ollama
    listed it, not that generation works.
    """
    try:
        async with httpx.AsyncClient(timeout=GENERATE_TIMEOUT_S) as client:
            response = await client.post(
                f"{BASE_URL}/api/generate",
                json={
                    "model": model,
                    "prompt": "Reply with exactly one short sentence: introduce yourself.",
                    "stream": False,
                    "options": {"num_predict": 40},
                },
            )
            response.raise_for_status()
            return (response.json().get("response") or "").strip()
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(_friendly_error(exc)) from exc
