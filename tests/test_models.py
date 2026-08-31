"""Acceptance tests for step 1 - plugging in your own model.

Ollama is replaced here, on purpose: these tests must pass on a machine that does not
run it. What they guard is our behaviour - what we show, what we refuse - not Ollama's.
"""

import pytest
from fastapi.testclient import TestClient

from app import ollama
from app.main import app

client = TestClient(app)


@pytest.fixture
def ollama_with(monkeypatch):
    """Pretend the user's Ollama holds exactly these models."""

    def _install(chat=(), embedding=(), error=None):
        async def fake_list():
            return ollama.Models(chat=list(chat), embedding=list(embedding), error=error)

        monkeypatch.setattr(ollama, "list_models", fake_list)

    return _install


def test_models_are_split_by_what_they_can_do(ollama_with):
    """A chat model and an embedding model are not interchangeable."""
    ollama_with(chat=["qwen3:8b"], embedding=["nomic-embed-text"])

    data = client.get("/api/models").json()

    assert data["chat"] == ["qwen3:8b"]
    assert data["embedding"] == ["nomic-embed-text"]
    assert data["error"] is None


def test_unreachable_ollama_is_reported_not_hidden(ollama_with):
    """The failure must travel to the page as a readable reason.

    Guards the rule we care most about: an empty list and a broken connection must
    never look the same to the visitor.
    """
    ollama_with(error="Could not reach Ollama at http://host.docker.internal:11434.")

    response = client.get("/api/models")
    data = response.json()

    # Still 200: the page needs the reason, not a stack trace.
    assert response.status_code == 200
    assert data["chat"] == []
    assert "Could not reach Ollama" in data["error"]


def test_the_address_we_tried_is_shown(ollama_with):
    """Telling someone it failed is useless if they cannot tell where it looked."""
    ollama_with(chat=["qwen3:8b"])

    assert client.get("/api/models").json()["base_url"].startswith("http")


def test_a_model_the_user_does_not_have_is_refused(ollama_with):
    """The browser does not get to choose what the server asks Ollama for."""
    ollama_with(chat=["qwen3:8b"])

    response = client.post("/api/models/test", json={"model": "something-else"})

    assert response.status_code == 400
    assert "Unknown chat model" in response.json()["error"]


def test_an_embedding_model_is_not_accepted_as_a_chat_model(ollama_with):
    """Picking the wrong kind must fail clearly, not produce a confusing generation."""
    ollama_with(chat=["qwen3:8b"], embedding=["nomic-embed-text"])

    response = client.post("/api/models/test", json={"model": "nomic-embed-text"})

    assert response.status_code == 400


def test_saying_hello_returns_what_the_model_answered(ollama_with, monkeypatch):
    """Listing a model proves nothing; generating with it does."""
    ollama_with(chat=["qwen3:8b"])

    async def fake_hello(model):
        return "I am a language model."

    monkeypatch.setattr(ollama, "say_hello", fake_hello)

    data = client.post("/api/models/test", json={"model": "qwen3:8b"}).json()

    assert data["reply"] == "I am a language model."


def test_a_generation_failure_is_explained(ollama_with, monkeypatch):
    """A model that stops answering must say so, not return an empty reply."""
    ollama_with(chat=["qwen3:8b"])

    async def failing_hello(model):
        raise RuntimeError("Ollama did not answer within 120s.")

    monkeypatch.setattr(ollama, "say_hello", failing_hello)

    response = client.post("/api/models/test", json={"model": "qwen3:8b"})

    assert response.status_code == 503
    assert "did not answer" in response.json()["error"]


def test_the_page_guides_when_no_embedding_model_is_installed():
    """Most visitors will not have one, and will not know they need one."""
    body = client.get("/").text

    assert "ollama pull" in body, "the page must say how to install a missing model"
    # Matched on the stable part of the sentence, so rewording the message does not
    # break a test that is about the promise, not the phrasing.
    assert "back to keyword search" in body, "and what happens without it"
