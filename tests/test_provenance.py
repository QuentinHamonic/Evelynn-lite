"""Acceptance tests for step 4 — where a memory came from.

This step exists because of something that happened, not something imagined: on the very
first real run of step 3, the model wrote a fact the conversation never contained. The
test below reproduces it exactly.
"""

import pytest
from fastapi.testclient import TestClient

from app import consolidation, ollama, storage
from app.main import app

client = TestClient(app)

TRANSCRIPT_LINE = "I am applying for an internship at Naver Labs Europe in October."


def a_conversation() -> None:
    storage.write_note("user", TRANSCRIPT_LINE)
    storage.write_note("assistant", "That sounds like an exciting opportunity.")


@pytest.fixture
def a_model_returning(monkeypatch):
    """Install a model that answers with exactly these facts."""

    def _install(facts):
        async def fake_list():
            return ollama.Models(chat=["qwen3:8b"], embedding=[])

        async def fake_extract(model, prompt):
            return {"episode": "They discussed an internship.", "facts": facts}

        monkeypatch.setattr(ollama, "list_models", fake_list)
        monkeypatch.setattr(ollama, "extract_json", fake_extract)

    return _install


def test_a_quoted_fact_is_grounded(a_model_returning):
    a_conversation()
    a_model_returning([
        {
            "statement": "Arka is applying to Naver Labs Europe.",
            "quote": "applying for an internship at Naver Labs Europe",
        }
    ])

    client.post("/api/consolidate", json={"model": "qwen3:8b"})

    fact = storage.all_facts()[0]
    assert fact.grounded is True
    assert fact.quote


def test_the_invention_that_caused_this_step_is_caught(a_model_returning):
    """The exact hallucination observed on 2026-08-30, reproduced.

    The model added a laboratory's research areas from its own knowledge. Nothing in the
    conversation mentioned them. The quote it offers cannot be found in the transcript,
    so the fact is stored flagged rather than passed off as something that was said.
    """
    a_conversation()
    a_model_returning([
        {
            "statement": "Naver Labs Europe focuses on LLMs, robotics and semantic search.",
            "quote": "Naver Labs Europe works on large language models and robotics",
        }
    ])

    result = client.post("/api/consolidate", json={"model": "qwen3:8b"}).json()

    assert result["ungrounded"] == 1
    assert storage.all_facts()[0].grounded is False


def test_an_ungrounded_fact_is_kept_not_dropped(a_model_returning):
    """Hiding the invention would make the problem invisible, which is how it ships."""
    a_conversation()
    a_model_returning([{"statement": "Something invented.", "quote": "never said this"}])

    client.post("/api/consolidate", json={"model": "qwen3:8b"})

    assert len(storage.all_facts()) == 1, "the fact is stored, and labelled"


def test_a_fact_with_no_quote_at_all_is_not_grounded(a_model_returning):
    """Silence is not evidence."""
    a_conversation()
    a_model_returning([{"statement": "Arka applies somewhere.", "quote": ""}])

    client.post("/api/consolidate", json={"model": "qwen3:8b"})

    assert storage.all_facts()[0].grounded is False


def test_a_model_ignoring_the_schema_still_works(a_model_returning):
    """A plain string means a usable statement arriving with no evidence."""
    a_conversation()
    a_model_returning(["Arka is applying somewhere."])

    client.post("/api/consolidate", json={"model": "qwen3:8b"})

    fact = storage.all_facts()[0]
    assert fact.content == "Arka is applying somewhere."
    assert fact.grounded is False


# ─── Matching rules, tested on their own ─────────────────────────────────────


def test_typography_does_not_decide_whether_a_memory_is_trusted():
    """Models swap straight quotes for curly ones when copying. That says nothing."""
    facts = consolidation._check_facts(
        [{"statement": "s", "quote": "Arka’s project — Evelynn"}],
        "Person: Arka's project - Evelynn is a memory agent.",
    )

    assert facts[0].grounded is True


def test_reflowed_whitespace_still_matches():
    facts = consolidation._check_facts(
        [{"statement": "s", "quote": "an   internship\n  at Naver"}],
        "Person: applying for an internship at Naver Labs Europe.",
    )

    assert facts[0].grounded is True


def test_a_paraphrase_is_not_a_quote():
    """A model rewording its own evidence has stopped quoting."""
    facts = consolidation._check_facts(
        [{"statement": "s", "quote": "Arka seeks an internship at Naver"}],
        "Person: I am applying for an internship at Naver Labs Europe.",
    )

    assert facts[0].grounded is False


def test_the_page_explains_an_unproven_memory():
    """A red mark with no words teaches nothing."""
    body = client.get("/").text

    assert "no evidence in the transcript" in body

# --- An agent cannot certify its own inventions (observed 2026-08-30) ---
#
# The first run of this step reported "0 facts without evidence" and was wrong. The model
# had invented a laboratory's research areas *in its own reply*, then quoted that reply
# during consolidation. Every quote was genuinely in the transcript. The memory was still
# fabricated. Evidence now comes from the person's words only.

def test_the_agent_cannot_quote_itself_as_proof(a_model_returning):
    """The exact two-step hallucination that made this rule necessary."""
    storage.write_note("user", "I am applying for an internship at Naver Labs Europe.")
    storage.write_note(
        "assistant",
        "Naver Labs Europe focuses on large language models and robotics — a great fit!",
    )
    a_model_returning([
        {
            "statement": "Naver Labs Europe focuses on large language models.",
            # Really present in the exchange — but the agent said it, not the person.
            "quote": "Naver Labs Europe focuses on large language models and robotics",
        }
    ])

    result = client.post("/api/consolidate", json={"model": "qwen3:8b"}).json()

    assert result["ungrounded"] == 1, "the agent's own words are not evidence"
    assert storage.all_facts()[0].grounded is False


def test_what_the_person_said_is_still_valid_evidence(a_model_returning):
    """Tightening the rule must not make every memory unprovable."""
    storage.write_note("user", "I am applying for an internship at Naver Labs Europe.")
    storage.write_note("assistant", "Good luck with it!")
    a_model_returning([
        {
            "statement": "Arka is applying to Naver Labs Europe.",
            "quote": "applying for an internship at Naver Labs Europe",
        }
    ])

    result = client.post("/api/consolidate", json={"model": "qwen3:8b"}).json()

    assert result["ungrounded"] == 0
