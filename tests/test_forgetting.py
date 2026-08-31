"""Acceptance tests for step 6 - a memory can be switched off without being erased.

The distinction being defended is the whole point of the step: *forgotten* and *deleted*
look the same from the outside and are not the same thing at all. A forgotten memory stops
coming back, stays on screen, keeps its provenance, and can be switched on again.

Deleting would have been three lines shorter and would have thrown away the only thing
that makes memory governable - the ability to see what the agent used to hold, and why it
stopped holding it.
"""

import pytest
from fastapi.testclient import TestClient

from app import ollama, recall, storage
from app.main import app

client = TestClient(app)


@pytest.fixture
def two_memories() -> list[storage.Fact]:
    """Two live memories about the same subject, written the normal way."""
    storage.save_memories(
        summary="They talked about the boat.",
        facts=[
            ("Arka is restoring a 1972 Folkboat", "restoring a 1972 Folkboat", True, None),
            ("The hull needs new planking", "hull needs new planking", True, None),
        ],
        note_count=2,
        last_note_id=2,
    )
    # Oldest first: `all_facts` returns newest first for the screen, which makes
    # positional indexing in a test read backwards from how the memories were written.
    return sorted(storage.all_facts(), key=lambda f: f.id)


def forget(fact_id: int, forgotten: bool = True):
    return client.post(
        f"/api/memory/facts/{fact_id}/forget", json={"forgotten": forgotten}
    )


# ─── The claim of the step ───────────────────────────────────────────────────


def test_a_forgotten_memory_stops_coming_back(two_memories):
    target = two_memories[0]
    assert any(f.id == target.id for f in storage.active_facts())

    assert forget(target.id).status_code == 200

    assert target.id not in [f.id for f in storage.active_facts()]
    # And the search that would have found it now cannot: it is not among the candidates.
    found = recall.rank(target.content, storage.active_facts())
    assert all(r.fact.id != target.id for r in found)


def test_a_forgotten_memory_does_not_disappear_from_the_screen(two_memories):
    """The other half of the criterion, and the half that is easy to get wrong."""
    target = two_memories[0]
    forget(target.id)

    shown = client.get("/api/memory").json()["facts"]
    still_there = [f for f in shown if f["id"] == target.id]

    assert still_there, "a forgotten memory must remain visible"
    assert still_there[0]["forgotten"] is True
    assert still_there[0]["forgotten_at"], "the screen can say when it was switched off"
    # Provenance survives forgetting: what it was based on is still auditable.
    assert still_there[0]["quote"]


def test_the_row_is_never_deleted(two_memories):
    forget(two_memories[0].id)
    assert len(storage.all_facts()) == 2, "forgetting must not remove anything"


def test_a_memory_can_be_switched_back_on(two_memories):
    target = two_memories[0]
    forget(target.id)
    assert target.id not in [f.id for f in storage.active_facts()]

    assert forget(target.id, forgotten=False).status_code == 200
    assert target.id in [f.id for f in storage.active_facts()]


def test_the_other_memories_are_untouched(two_memories):
    """Forgetting is one memory at a time, never a category."""
    forget(two_memories[0].id)

    live = storage.active_facts()
    assert len(live) == 1
    assert live[0].id == two_memories[1].id


# ─── Edges ───────────────────────────────────────────────────────────────────


def test_forgetting_twice_keeps_the_original_date(two_memories):
    """Idempotent: a double click must not rewrite when the memory was switched off."""
    target = two_memories[0]
    first = forget(target.id).json()["forgotten_at"]
    second = forget(target.id).json()["forgotten_at"]

    assert first == second


def test_forgetting_a_memory_that_does_not_exist_says_so():
    response = forget(9999)
    assert response.status_code == 404
    assert "9999" in response.json()["error"]


def test_a_forgotten_memory_is_never_put_in_front_of_the_model(two_memories, monkeypatch):
    """End-to-end: the effect observed at the model's door, not just in the database."""
    sent = {}

    async def fake_list():
        return ollama.Models(chat=["qwen3:8b"], embedding=[])

    async def watching_chat(model, history):
        sent["history"] = history
        return "Understood."

    monkeypatch.setattr(ollama, "list_models", fake_list)
    monkeypatch.setattr(ollama, "chat", watching_chat)

    folkboat = next(f for f in two_memories if "Folkboat" in f.content)
    forget(folkboat.id)
    response = client.post(
        "/api/chat", json={"model": "qwen3:8b", "message": "tell me about my Folkboat"}
    )

    assert response.status_code == 200
    system = "".join(m["content"] for m in sent["history"] if m["role"] == "system")
    assert "Folkboat" not in system, "a forgotten memory must not reach the prompt"
    assert all(r["id"] != folkboat.id for r in response.json()["recalled"])


def test_forgetting_survives_a_restart(two_memories):
    """The switch is written down, not held in memory - it must outlive the process."""
    target = two_memories[0]
    forget(target.id)

    # Drop the shared connection and open a fresh one, as a restart would.
    storage._conn.close()
    storage._conn = None

    assert target.id not in [f.id for f in storage.active_facts()]
    assert target.id in [f.id for f in storage.all_facts()]
