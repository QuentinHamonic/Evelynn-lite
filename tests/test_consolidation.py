"""Acceptance tests for step 3 - notes become memories.

Two of these guard lessons that cost real time on the larger project this one is drawn
from: pressing the button twice must not duplicate anything, and a model failing must
not consume the material it failed on.
"""

import pytest
from fastapi.testclient import TestClient

from app import consolidation, ollama, storage
from app.consolidation import NOTHING_NEW, READY, TOO_SHORT
from app.main import app

client = TestClient(app)


def a_conversation(turns: int = 1) -> None:
    """Write raw notes directly - this step is about digesting them, not producing them."""
    for i in range(turns):
        storage.write_note("user", f"My name is Arka and I work on project {i}.")
        storage.write_note("assistant", f"Good to know, Arka. Project {i} sounds interesting.")


@pytest.fixture
def a_model_that_extracts(monkeypatch):
    """A model that returns a usable episode and facts."""

    async def fake_list():
        return ollama.Models(chat=["qwen3:8b"], embedding=[])

    async def fake_extract(model, prompt):
        return {
            "episode": "Arka introduced himself and described his project.",
            "facts": ["Arka works on project 0.", "The person is called Arka."],
        }

    monkeypatch.setattr(ollama, "list_models", fake_list)
    monkeypatch.setattr(ollama, "extract_json", fake_extract)


# ─── The decision, on its own ────────────────────────────────────────────────


def test_nothing_new_means_nothing_to_do():
    decision = consolidation.decide(0)

    assert decision.should_run is False
    assert decision.reason == NOTHING_NEW


def test_a_single_line_is_not_enough_material():
    assert consolidation.decide(1).reason == TOO_SHORT


def test_a_full_exchange_is_enough():
    decision = consolidation.decide(2)

    assert decision.should_run is True
    assert decision.reason == READY


# ─── The pass itself ─────────────────────────────────────────────────────────


def test_digesting_produces_an_episode_and_facts(a_model_that_extracts):
    a_conversation()

    result = client.post("/api/consolidate", json={"model": "qwen3:8b"}).json()

    assert result["ran"] is True
    assert result["notes_digested"] == 2
    assert len(storage.all_episodes()) == 1
    assert len(storage.all_facts()) == 2


def test_pressing_digest_twice_changes_nothing(a_model_that_extracts):
    """The lesson from the parent project: a second pass over digested notes is waste.

    Without a cursor, the same transcript would be summarised again and the memories
    duplicated - or the guard would catch it after having already paid for a generation.
    """
    a_conversation()
    client.post("/api/consolidate", json={"model": "qwen3:8b"})

    second = client.post("/api/consolidate", json={"model": "qwen3:8b"}).json()

    assert second["ran"] is False
    assert second["reason"] == NOTHING_NEW
    assert len(storage.all_episodes()) == 1, "no second episode for the same material"


def test_new_notes_after_a_pass_can_be_digested(a_model_that_extracts):
    """Coming back to talk must make the transcript worth digesting again."""
    a_conversation()
    client.post("/api/consolidate", json={"model": "qwen3:8b"})
    a_conversation()

    result = client.post("/api/consolidate", json={"model": "qwen3:8b"}).json()

    assert result["ran"] is True
    assert result["notes_digested"] == 2, "only the new notes, not the whole transcript"


def test_a_failed_pass_keeps_the_material(monkeypatch):
    """A model that fails must not silently consume what it failed to read."""

    async def fake_list():
        return ollama.Models(chat=["qwen3:8b"], embedding=[])

    async def failing_extract(model, prompt):
        raise RuntimeError("The model did not return usable JSON.")

    monkeypatch.setattr(ollama, "list_models", fake_list)
    monkeypatch.setattr(ollama, "extract_json", failing_extract)
    a_conversation()

    response = client.post("/api/consolidate", json={"model": "qwen3:8b"})

    assert response.status_code == 503
    assert storage.digested_up_to() == 0, "the cursor must not move on failure"
    assert len(storage.undigested_notes()) == 2, "the material is still there to retry"


def test_an_empty_episode_is_refused(monkeypatch):
    """No summary means nothing was understood - better to retry than to store noise."""

    async def fake_list():
        return ollama.Models(chat=["qwen3:8b"], embedding=[])

    async def empty_extract(model, prompt):
        return {"episode": "   ", "facts": ["something"]}

    monkeypatch.setattr(ollama, "list_models", fake_list)
    monkeypatch.setattr(ollama, "extract_json", empty_extract)
    a_conversation()

    assert client.post("/api/consolidate", json={"model": "qwen3:8b"}).status_code == 503
    assert storage.all_episodes() == []


def test_facts_survive_a_sloppy_model(monkeypatch):
    """Constrained JSON still lets a model answer with a string, or with blanks."""

    async def fake_list():
        return ollama.Models(chat=["qwen3:8b"], embedding=[])

    async def sloppy_extract(model, prompt):
        return {"episode": "They talked.", "facts": ["  ", "Arka builds agents.", 42, ""]}

    monkeypatch.setattr(ollama, "list_models", fake_list)
    monkeypatch.setattr(ollama, "extract_json", sloppy_extract)
    a_conversation()

    client.post("/api/consolidate", json={"model": "qwen3:8b"})

    assert [f.content for f in storage.all_facts()] == ["Arka builds agents."]


def test_a_fact_can_be_traced_back_to_its_episode(a_model_that_extracts):
    """A memory with no provenance cannot be judged later."""
    a_conversation()
    client.post("/api/consolidate", json={"model": "qwen3:8b"})

    episode = storage.all_episodes()[0]
    assert all(f.episode_id == episode.id for f in storage.all_facts())


# ─── What the page shows ─────────────────────────────────────────────────────


def test_the_panel_explains_itself_before_anything_is_digested():
    a_conversation()

    state = client.get("/api/memory").json()

    assert state["episodes"] == []
    assert state["can_consolidate"] is True
    assert state["undigested"] == 2


def test_the_panel_says_why_digesting_would_do_nothing():
    """A disabled button with no reason reads as a bug."""
    state = client.get("/api/memory").json()

    assert state["can_consolidate"] is False
    assert state["consolidate_reason"] == NOTHING_NEW
