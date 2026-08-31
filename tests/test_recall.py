"""Acceptance tests for step 5 - memories come back, and say why.

The claim being defended here is narrow and checkable: a question that shares no words
with a memory still finds it, and the screen can explain which of the two searches did
the work. Everything else on this step follows from that.

The vectors below are written by hand rather than produced by a model. A test that needs
Ollama running tests Ollama; these test the ranking rules, which are ours.
"""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import ollama, recall, storage
from app.main import app
from app.recall import BOTH, KEYWORD_MATCH, NO_EMBEDDING, SEMANTIC_MATCH, UNPROVEN

client = TestClient(app)


def a_fact(
    content: str,
    *,
    fact_id: int = 1,
    quote: str = "",
    grounded: bool = True,
    vector: list[float] | None = None,
) -> storage.Fact:
    return storage.Fact(
        id=fact_id,
        content=content,
        episode_id=1,
        quote=quote or content,
        grounded=grounded,
        created_at="2026-08-30T00:00:00Z",
        embedding=np.array(vector, dtype=np.float32).tobytes() if vector else None,
    )


def as_vector(values: list[float]) -> np.ndarray:
    return np.array(values, dtype=np.float32)


# ─── The two searches, side by side ──────────────────────────────────────────


def test_shared_words_are_enough_to_find_a_memory():
    found = recall.rank("what is Arka building", [a_fact("Arka is building an agent")])

    assert len(found) == 1
    assert found[0].keyword_score > 0
    assert KEYWORD_MATCH in found[0].reasons


def test_a_question_with_no_words_in_common_still_finds_the_memory():
    """The headline claim of this step, and the only reason vectors are here at all."""
    fact = a_fact("Arka is building an agent", vector=[1.0, 0.0, 0.0])
    question = "tell me about his project"

    # Words alone find nothing: not one term of the question appears in the memory.
    assert recall.keyword_score(question, fact.content) == 0

    found = recall.rank(question, [fact], question_vector=as_vector([0.97, 0.24, 0.0]))

    assert len(found) == 1
    assert found[0].keyword_score == 0
    assert found[0].semantic_score > recall.SEMANTIC_FLOOR
    assert SEMANTIC_MATCH in found[0].reasons


def test_a_memory_found_by_both_searches_says_so():
    fact = a_fact("Arka is building an agent", vector=[1.0, 0.0, 0.0])
    found = recall.rank("what agent", [fact], question_vector=as_vector([1.0, 0.0, 0.0]))

    assert BOTH in found[0].reasons


def test_an_unrelated_memory_is_left_alone():
    """A recall that returns everything explains nothing."""
    fact = a_fact("The cat is asleep", vector=[0.0, 1.0, 0.0])
    found = recall.rank("deployment pipeline", [fact], question_vector=as_vector([1.0, 0.0, 0.0]))

    assert found == []


@pytest.mark.parametrize(
    ("similarity", "should_be_found", "what_it_was"),
    [
        (0.75, True, "a genuine reformulation - 'what vessel is being repaired'"),
        (0.57, True, "a related memory in the same conversation"),
        (0.37, False, "a question about nothing - 'remind me what I said'"),
        (0.35, False, "an unrelated question - 'explain kubernetes'"),
        (0.29, False, "an unrelated question - 'what is the capital of Peru'"),
    ],
)
def test_the_threshold_sits_in_the_gap_that_was_measured(similarity, should_be_found, what_it_was):
    """Guards the calibration in recall.SEMANTIC_FLOOR against being nudged blindly.

    Every number here was measured against qwen3-embedding:0.6b on 2026-08-30, with real
    memories about restoring a boat. They are angles, not opinions: moving the threshold
    off the measured gap turns one of these red.
    """
    fact = a_fact("The person is restoring a 1972 Folkboat", vector=[1.0, 0.0])
    # A vector at exactly this cosine distance from the memory's own.
    question = as_vector([similarity, float(np.sqrt(1 - similarity**2))])

    found = recall.rank("zzz nomatch", [fact], question_vector=question)

    assert bool(found) is should_be_found, what_it_was


def test_a_question_of_nothing_but_common_words_scores_zero():
    assert recall.keyword_score("what is it about", "Arka is building an agent") == 0


def test_only_a_handful_of_memories_come_back():
    facts = [a_fact(f"Arka is building agent number {i}", fact_id=i) for i in range(10)]
    assert len(recall.rank("agent", facts)) == recall.MAX_RECALLED


def test_without_an_embedding_model_words_still_answer():
    """Degrading beats failing: a visitor with no embedding model must still see recall."""
    found = recall.rank("what agent", [a_fact("Arka is building an agent")], question_vector=None)

    assert len(found) == 1
    assert found[0].semantic_score == 0
    assert NO_EMBEDDING in found[0].reasons


# ─── What reaches the model ──────────────────────────────────────────────────


def test_an_unproven_memory_is_shown_but_never_injected():
    """Fail-closed. An invention that shapes the next answer would reinforce itself."""
    invented = a_fact("Arka lives in Berlin", grounded=False)
    found = recall.rank("where does Arka live", [invented])

    assert len(found) == 1, "an unproven memory must still be visible"
    assert found[0].injected is False
    assert UNPROVEN in found[0].reasons


def test_a_proven_memory_is_injected():
    found = recall.rank("what agent", [a_fact("Arka is building an agent")])
    assert found[0].injected is True


# ─── Through the running app ─────────────────────────────────────────────────


@pytest.fixture
def a_reachable_ollama(monkeypatch):
    """An Ollama with one chat model and one embedding model, and no real network."""

    async def fake_list():
        return ollama.Models(chat=["qwen3:8b"], embedding=["nomic-embed-text"])

    async def fake_embed(model, text):
        # Everything points the same way, so any stored fact matches any question: this
        # fixture is about the plumbing, not about ranking quality.
        return [1.0, 0.0, 0.0]

    monkeypatch.setattr(ollama, "list_models", fake_list)
    monkeypatch.setattr(ollama, "embed", fake_embed)


def test_the_memory_can_be_questioned_without_generating_anything(a_reachable_ollama):
    storage.save_memories(
        summary="They talked about the project.",
        facts=[("Arka is building an agent", "building an agent", True, None)],
        note_count=2,
        last_note_id=2,
    )

    response = client.post(
        "/api/search",
        json={"question": "what agent", "embedding_model": "nomic-embed-text"},
    )

    assert response.status_code == 200
    results = response.json()["results"]
    assert len(results) == 1
    # Both scores travel to the browser: the screen shows the reasoning, not a verdict.
    assert "keyword_score" in results[0] and "semantic_score" in results[0]
    assert results[0]["reasons"]


def test_an_embedding_model_the_browser_invented_is_not_forwarded(a_reachable_ollama, monkeypatch):
    """The browser asks; Ollama's own list decides. Same rule as chat models."""
    calls = []

    async def watched_embed(model, text):
        calls.append(model)
        return [1.0, 0.0, 0.0]

    monkeypatch.setattr(ollama, "embed", watched_embed)
    storage.save_memories(
        summary="They talked.",
        facts=[("Arka is building an agent", "building an agent", True, None)],
        note_count=1,
        last_note_id=1,
    )

    response = client.post(
        "/api/search",
        json={"question": "what agent", "embedding_model": "../../etc/passwd"},
    )

    assert response.status_code == 200
    assert calls == [], "an unlisted model name must never reach Ollama"
    assert response.json()["semantic"] is None


def test_only_proven_memories_reach_the_prompt(a_reachable_ollama, monkeypatch):
    """The end-to-end version of the fail-closed rule, observed at the model's door."""
    sent = {}

    async def watching_chat(model, history):
        sent["history"] = history
        return "Understood."

    monkeypatch.setattr(ollama, "chat", watching_chat)
    storage.save_memories(
        summary="They talked.",
        facts=[
            ("Arka is building an agent", "building an agent", True, None),
            # On topic - it shares the question's words, so it is held back for the
            # only reason being tested here: nothing proves it was ever said.
            ("Arka is building the agent in Berlin", "", False, None),
        ],
        note_count=2,
        last_note_id=2,
    )

    response = client.post(
        "/api/chat",
        json={
            "model": "qwen3:8b",
            "message": "what agent am I building",
            "embedding_model": "nomic-embed-text",
        },
    )

    assert response.status_code == 200
    system = "".join(m["content"] for m in sent["history"] if m["role"] == "system")
    assert "building an agent" in system
    assert "Berlin" not in system, "an unproven memory must not shape the answer"

    # ... and yet the page is told it was found, with the reason it was held back.
    recalled = response.json()["recalled"]
    berlin = [r for r in recalled if "Berlin" in r["content"]]
    assert berlin and berlin[0]["injected"] is False


def test_facts_are_vectorised_as_they_are_written(a_reachable_ollama, monkeypatch):
    """Embedding at write time, so a question never pays for the whole store."""

    async def fake_extract(model, prompt):
        return {
            "episode": "Arka described his project.",
            "facts": [{"statement": "Arka is building an agent", "quote": "building an agent"}],
        }

    monkeypatch.setattr(ollama, "extract_json", fake_extract)
    storage.write_note("user", "I am building an agent.")
    storage.write_note("assistant", "Tell me more.")

    response = client.post(
        "/api/consolidate",
        json={"model": "qwen3:8b", "embedding_model": "nomic-embed-text"},
    )

    assert response.status_code == 200
    facts = storage.all_facts()
    assert facts and facts[0].embedding, "a fact written with an embedding model carries a vector"


def test_a_fact_written_without_an_embedding_model_is_still_kept(monkeypatch):
    """No embedding model is a reason to search differently, never a reason to forget."""

    async def fake_list():
        return ollama.Models(chat=["qwen3:8b"], embedding=[])

    async def fake_extract(model, prompt):
        return {
            "episode": "Arka described his project.",
            "facts": [{"statement": "Arka is building an agent", "quote": "building an agent"}],
        }

    monkeypatch.setattr(ollama, "list_models", fake_list)
    monkeypatch.setattr(ollama, "extract_json", fake_extract)
    storage.write_note("user", "I am building an agent.")
    storage.write_note("assistant", "Tell me more.")

    assert client.post("/api/consolidate", json={"model": "qwen3:8b"}).status_code == 200

    facts = storage.all_facts()
    assert len(facts) == 1
    assert facts[0].embedding is None
    assert recall.rank("what agent", facts), "keywords must still find it"


def test_consolidation_survives_an_embedding_model_that_breaks(monkeypatch):
    """A vector is an improvement to recall, not a condition for remembering."""

    async def fake_list():
        return ollama.Models(chat=["qwen3:8b"], embedding=["nomic-embed-text"])

    async def failing_embed(model, text):
        raise RuntimeError("embedding model crashed")

    async def fake_extract(model, prompt):
        return {
            "episode": "Arka described his project.",
            "facts": [{"statement": "Arka is building an agent", "quote": "building an agent"}],
        }

    monkeypatch.setattr(ollama, "list_models", fake_list)
    monkeypatch.setattr(ollama, "embed", failing_embed)
    monkeypatch.setattr(ollama, "extract_json", fake_extract)
    storage.write_note("user", "I am building an agent.")
    storage.write_note("assistant", "Tell me more.")

    response = client.post(
        "/api/consolidate",
        json={"model": "qwen3:8b", "embedding_model": "nomic-embed-text"},
    )

    assert response.status_code == 200
    assert len(storage.all_facts()) == 1, "the memory must survive the vector failing"
