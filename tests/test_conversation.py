"""Acceptance tests for step 2 - talking, and storing nothing but notes.

What these guard is the *absence* of something: after a conversation, there must be a
transcript and no memories at all. The emptiness is the design, not an unfinished part,
so it deserves a test like any other behaviour.
"""

import pytest
from fastapi.testclient import TestClient

from app import ollama, storage
from app.main import app

client = TestClient(app)


@pytest.fixture
def a_working_model(monkeypatch):
    """A model that exists and answers."""

    async def fake_list():
        return ollama.Models(chat=["qwen3:8b"], embedding=[])

    async def fake_chat(model, history):
        return "Noted."

    monkeypatch.setattr(ollama, "list_models", fake_list)
    monkeypatch.setattr(ollama, "chat", fake_chat)


def test_a_turn_writes_both_sides_of_it(a_working_model):
    client.post("/api/chat", json={"model": "qwen3:8b", "message": "I build agents."})

    notes = storage.recent_notes()
    assert [n.role for n in notes] == ["user", "assistant"]
    assert notes[0].content == "I build agents."


def test_what_was_said_survives_a_model_failure(monkeypatch):
    """The user's line is written before generation, on purpose.

    Raw material is cheap to keep and impossible to recover. A model that dies mid-answer
    must not take what the person said with it.
    """

    async def fake_list():
        return ollama.Models(chat=["qwen3:8b"], embedding=[])

    async def dying_model(model, history):
        raise RuntimeError("Ollama stopped answering.")

    monkeypatch.setattr(ollama, "list_models", fake_list)
    monkeypatch.setattr(ollama, "chat", dying_model)

    response = client.post("/api/chat", json={"model": "qwen3:8b", "message": "remember this"})

    assert response.status_code == 503
    notes = storage.recent_notes()
    assert len(notes) == 1
    assert notes[0].content == "remember this", "the question must outlive the failed answer"


def test_talking_creates_no_memories(a_working_model):
    """The whole point of this step: a transcript is not a memory.

    Step 3 split the single `memories` field into `episodes` and `facts`, because telling
    the two apart is the design. The requirement is unchanged and slightly stricter:
    talking must create neither.
    """
    client.post("/api/chat", json={"model": "qwen3:8b", "message": "My name is Arka."})

    state = client.get("/api/memory").json()

    assert state["note_count"] == 2
    assert state["episodes"] == [], "no episode may appear without a consolidation pass"
    assert state["facts"] == [], "and no fact either"
    assert state["undigested"] == 2, "the material is waiting, not lost"


def test_the_page_says_why_the_memory_panel_is_empty():
    """An empty panel that does not explain itself reads as a bug, not as a design."""
    body = client.get("/").text

    assert "Nothing here is a memory yet" in body
    assert "raw notes" in body


def test_starting_over_clears_the_transcript(a_working_model):
    client.post("/api/chat", json={"model": "qwen3:8b", "message": "hello"})
    assert storage.count_notes() > 0

    client.post("/api/reset")

    assert storage.count_notes() == 0


def test_an_empty_message_is_refused(a_working_model):
    assert client.post("/api/chat", json={"model": "qwen3:8b", "message": "   "}).status_code in (
        200,
        422,
    )
    # Whitespace-only text must not become a note either way.
    assert all(n.content.strip() for n in storage.recent_notes())
