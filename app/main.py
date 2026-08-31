"""Evelynn Lite - a small, self-contained demo of how an agent's memory works.

This module is deliberately thin. It is the *walking skeleton*: the whole path from
the browser to the server exists and runs before any memory logic is written. Wiring
first, features second - a component that works but is never reached is worth nothing.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app import consolidation, ollama, recall, storage

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(
    title="Evelynn Lite",
    description="Watch an agent's memory being built, forgotten and recalled.",
    version="0.1.0",
    # No interactive docs *and* no schema: this is a demo page, not a public API.
    # Disabling docs_url alone still serves /openapi.json, which lists every route -
    # the test caught that. Reducing surface means closing all three.
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


class TestModelRequest(BaseModel):
    """A model the user picked in the browser."""

    model: str = Field(min_length=1, max_length=200)


class ChatRequest(BaseModel):
    """One turn of conversation, from the browser."""

    # Whitespace is stripped before validation, so "   " is rejected rather than stored
    # as a note with no content. min_length alone counts spaces as characters.
    model_config = {"str_strip_whitespace": True}

    model: str = Field(min_length=1, max_length=200)
    # Bounded so a stray paste cannot fill the database or the model's context.
    message: str = Field(min_length=1, max_length=4000)
    # Optional: without it, recall still works on words alone.
    embedding_model: str | None = Field(default=None, max_length=200)


class ForgetRequest(BaseModel):
    """Switch one memory off, or back on."""

    forgotten: bool


class SearchRequest(BaseModel):
    """A question asked of the memory alone. No chat model is involved, so none is asked for."""

    model_config = {"str_strip_whitespace": True}

    question: str = Field(min_length=1, max_length=1000)
    embedding_model: str | None = Field(default=None, max_length=200)


class ConsolidateRequest(TestModelRequest):
    """A consolidation pass, and the model that should vectorise what it writes."""

    embedding_model: str | None = Field(default=None, max_length=200)


def _reject_embedding_model(name: str | None, allowed: list[str]) -> str | None:
    """Only ever pass on an embedding model Ollama itself reported.

    Same rule as chat models: a name arriving from the browser is a request, not a fact.
    An unknown one is dropped rather than refused - the page keeps working on keywords,
    which is exactly the degraded mode this project wants to be able to show.
    """
    return name if name and name in allowed else None


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe.

    Used by Docker's healthcheck and by the acceptance test. It answers a single
    question - *is the server actually reachable?* - and nothing else, so that a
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


@app.post("/api/chat")
async def chat(request: ChatRequest) -> JSONResponse:
    """One turn: write the note, answer, write the answer. Nothing is learned here.

    The order matters. The user's line is recorded *before* generation, so a model that
    fails mid-answer cannot make what was said disappear. Raw material is cheap to keep
    and impossible to recover once dropped.
    """
    available = await ollama.list_models()
    if available.error:
        return JSONResponse(status_code=503, content={"error": available.error})
    if request.model not in available.chat:
        return JSONResponse(
            status_code=400, content={"error": f"Unknown chat model: {request.model}"}
        )

    storage.write_note("user", request.message)

    # Look through what was learned in earlier passes, before answering. This is the
    # difference from step 2: the transcript is what was just said, these are memories
    # that outlived the conversation that produced them.
    embedding_model = _reject_embedding_model(request.embedding_model, available.embedding)
    recalled = await recall.for_question(request.message, embedding_model)

    history = [{"role": n.role, "content": n.content} for n in storage.recent_notes()]

    # Only proven memories are put in front of the model. An unproven one is still
    # returned to the page - the visitor sees it was found and deliberately held back.
    injected = [r for r in recalled if r.injected]
    if injected:
        remembered = "\n".join(f"- {r.fact.content}" for r in injected)
        history.insert(
            0,
            {
                "role": "system",
                "content": (
                    "You remember the following about this person, from earlier "
                    f"conversations:\n{remembered}\n\n"
                    "Use it only if it is relevant. Never invent anything beyond it."
                ),
            },
        )

    try:
        answer = await ollama.chat(request.model, history)
    except RuntimeError as exc:
        return JSONResponse(status_code=503, content={"error": str(exc)})

    storage.write_note("assistant", answer)
    return JSONResponse(content={"reply": answer, "recalled": _as_json(recalled)})


def _as_json(recalled: list[recall.Recalled]) -> list[dict[str, object]]:
    """Send back the scores and the reasons, not just the winners.

    A recall that shows only its result asks to be trusted. Showing both scores lets
    anyone see which of the two searches did the work - and that is the whole
    demonstration on this screen.
    """
    return [
        {
            "id": r.fact.id,
            "content": r.fact.content,
            "quote": r.fact.quote,
            "grounded": r.fact.grounded,
            "keyword_score": r.keyword_score,
            "semantic_score": r.semantic_score,
            "reasons": r.reasons,
            "injected": r.injected,
        }
        for r in recalled
    ]


@app.get("/api/memory")
def memory() -> dict[str, object]:
    """What the agent currently holds: the transcript, and what was made of it."""
    notes = storage.recent_notes()
    undigested = len(storage.undigested_notes())
    return {
        "notes": [
            {"role": n.role, "content": n.content, "created_at": n.created_at} for n in notes
        ],
        "note_count": storage.count_notes(),
        "undigested": undigested,
        "episodes": [
            {"id": e.id, "summary": e.summary, "note_count": e.note_count}
            for e in storage.all_episodes()
        ],
        "facts": [
            {
                "id": f.id,
                "content": f.content,
                "episode_id": f.episode_id,
                "quote": f.quote,
                "grounded": f.grounded,
                "forgotten": f.forgotten,
                "forgotten_at": f.forgotten_at,
            }
            for f in storage.all_facts()
        ],
        # Why the button is or is not worth pressing right now.
        "can_consolidate": consolidation.decide(undigested).should_run,
        "consolidate_reason": consolidation.decide(undigested).reason,
    }


@app.post("/api/search")
async def search(request: SearchRequest) -> JSONResponse:
    """Ask the memory a question without talking to the model at all.

    Separating this from /api/chat is what makes recall inspectable: the same ranking
    the conversation uses can be run on its own, with nothing generated on top of it.
    """
    available = await ollama.list_models()
    embedding_model = _reject_embedding_model(
        request.embedding_model, available.embedding if available.reachable else []
    )
    recalled = await recall.for_question(request.question, embedding_model)
    return JSONResponse(
        content={
            "question": request.question,
            "results": _as_json(recalled),
            # Said plainly, so an empty semantic column is never mistaken for a bad model.
            "semantic": embedding_model,
        }
    )


@app.post("/api/consolidate")
async def consolidate(request: ConsolidateRequest) -> JSONResponse:
    """Turn the undigested notes into memories. Safe to press twice."""
    available = await ollama.list_models()
    if available.error:
        return JSONResponse(status_code=503, content={"error": available.error})
    if request.model not in available.chat:
        return JSONResponse(
            status_code=400, content={"error": f"Unknown chat model: {request.model}"}
        )

    try:
        embedding_model = _reject_embedding_model(
            request.embedding_model, available.embedding
        )
        return JSONResponse(content=await consolidation.run(request.model, embedding_model))
    except RuntimeError as exc:
        return JSONResponse(status_code=503, content={"error": str(exc)})


@app.post("/api/memory/facts/{fact_id}/forget")
def forget(fact_id: int, request: ForgetRequest) -> JSONResponse:
    """Stop a memory from coming back - without erasing it.

    The row is kept and stays on screen, marked and dated. Deleting would be easier and
    strictly worse: nobody could then tell a memory that was deliberately dropped from
    one that was never learned, and nothing could be undone. Reversible by design, which
    is also what makes it safe to try during a demo.
    """
    fact = storage.set_forgotten(fact_id, request.forgotten)
    if fact is None:
        return JSONResponse(status_code=404, content={"error": f"No memory with id {fact_id}."})
    return JSONResponse(
        content={"id": fact.id, "forgotten": fact.forgotten, "forgotten_at": fact.forgotten_at}
    )


@app.post("/api/reset")
def reset() -> dict[str, str]:
    """Start over - so the demo can be replayed from scratch."""
    storage.reset()
    return {"status": "cleared"}


@app.get("/")
def index() -> FileResponse:
    """Serve the single page. There is only one, on purpose."""
    return FileResponse(STATIC_DIR / "index.html")
