"""Acceptance tests for the walking skeleton.

These start from the real entry point — the ASGI app itself, mounted as a browser
would reach it — not from an internal function. A test that proves a component works
does not prove the product ever calls it.
"""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint_answers():
    """The liveness probe used by Docker and by the page must answer."""
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_the_page_is_served_at_the_root():
    """Someone who opens the URL gets the page, not a 404."""
    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_the_page_tells_a_dead_server_from_a_dead_ollama():
    """An empty screen and a broken backend must never look the same to the visitor.

    Step 0 checked that the page probed /health. Step 1 replaced that probe with
    /api/models, which carries the same signal plus the model list — so the assertion
    moved with it. The requirement did not weaken, it got stricter: the page must now
    distinguish *two* failures, our server being down and Ollama being down, because
    they call for different actions from the user.
    """
    body = client.get("/").text

    assert "/api/models" in body, "the page must probe the server"
    assert "reach this app's server" in body, "it must report our server being down"
    assert "data.error" in body, "and surface Ollama's own failure separately"


def test_no_interactive_docs_are_exposed():
    """Reduce surface: this is a demo page, not a public API."""
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
