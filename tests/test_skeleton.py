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


def test_the_page_reports_the_server_state():
    """The page must be able to say 'unreachable' instead of looking empty.

    Guards the rule that came out of auditing the parent project: an empty screen and
    a broken backend must never look the same to the user.
    """
    body = client.get("/").text

    assert "/health" in body, "the page must probe the server"
    assert "unreachable" in body, "the page must have a way to report failure"


def test_no_interactive_docs_are_exposed():
    """Reduce surface: this is a demo page, not a public API."""
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
