"""Acceptance tests for the MCP facade.

The facade exists so other agents can read this memory. What it must never become is a
way for them to write to it, so the boundary itself is tested, not just the happy path.

`mcp` is an optional extra, so the whole module skips when it is not installed.
"""

import pytest

pytest.importorskip("mcp", reason="the MCP extra is not installed")

import httpx  # noqa: E402

from app import mcp_server, storage  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def anyio_backend():
    """anyio drives the async tests; asyncio is the only backend this project uses."""
    return "asyncio"


@pytest.fixture
def facade_talks_to_the_app(monkeypatch):
    """Point the facade's HTTP calls at the app in-process.

    The facade deliberately goes through the real HTTP API rather than importing the
    storage layer, and the test keeps it that way: requests are routed to the ASGI app
    instead of a socket, so the route handlers really run.
    """

    class InProcessClient(httpx.AsyncClient):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.ASGITransport(app=app)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(mcp_server.httpx, "AsyncClient", InProcessClient)


@pytest.fixture
def a_mixed_memory():
    """One verified memory, one fabricated, one switched off."""
    storage.save_memories(
        summary="They talked about the boat.",
        facts=[
            ("Arka is restoring a 1972 Folkboat", "restoring a 1972 Folkboat", True, None),
            ("Arka lives in Berlin", "", False, None),
            ("Arka keeps the boat in a garage", "keeps the boat in a garage", True, None),
        ],
        note_count=3,
        last_note_id=3,
    )
    facts = sorted(storage.all_facts(), key=lambda f: f.id)
    storage.set_forgotten(facts[2].id, True)
    return facts


# ─── The boundary ────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_nothing_exposed_can_write_to_the_memory():
    """Guards a decision, not an implementation.

    Read-only was chosen because an agent that can write is the cleanest path for memory
    poisoning: text it read anywhere becomes a memory, gets recalled, and shapes later
    answers. Adding a writing tool must be a deliberate act that turns this test red, not
    something that slips in because it was convenient.
    """
    tools = await mcp_server.server.list_tools()
    names = {tool.name for tool in tools}

    assert names == {"search_memory", "inspect_memory"}


# ─── Searching ───────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_search_returns_verified_memories_with_their_evidence(
    facade_talks_to_the_app, a_mixed_memory
):
    result = await mcp_server.search_memory("what is Arka restoring")

    assert result["memories"], "a matching verified memory must come back"
    first = result["memories"][0]
    assert "Folkboat" in first["memory"]
    assert first["evidence"], "the words that produced it travel with it"
    assert "matched_words" in first and "matched_meaning" in first


@pytest.mark.anyio
async def test_search_never_hands_out_a_memory_it_cannot_prove(
    facade_talks_to_the_app, a_mixed_memory
):
    """The same rule the app applies to its own model, applied at the protocol edge.

    A calling agent puts whatever it receives into its reply. Handing it an unverified
    memory with a warning attached would be asking a label to do a boundary's job.
    """
    result = await mcp_server.search_memory("where does Arka live")

    assert all("Berlin" not in m["memory"] for m in result["memories"])
    assert result["withheld_unverified"] >= 1, "and the caller is told something was held"


@pytest.mark.anyio
async def test_a_switched_off_memory_does_not_come_back_over_the_protocol(
    facade_talks_to_the_app, a_mixed_memory
):
    """Forgetting has to hold on every path out, not just in the browser."""
    result = await mcp_server.search_memory("where does Arka keep the boat")

    assert all("garage" not in m["memory"] for m in result["memories"])


# ─── Inspecting ──────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_inspection_hides_nothing(facade_talks_to_the_app, a_mixed_memory):
    """The audit view exists precisely to show what search refuses to return.

    A fabricated memory that cannot be inspected is one nobody will ever find.
    """
    result = await mcp_server.inspect_memory()
    memories = {f["memory"]: f for f in result["facts"]}

    assert "Arka lives in Berlin" in memories
    assert memories["Arka lives in Berlin"]["verified"] is False
    assert memories["Arka keeps the boat in a garage"]["switched_off"] is True
    assert result["unverified_count"] == 1
    assert result["switched_off_count"] == 1


# ─── When the app is not running ─────────────────────────────────────────────


@pytest.mark.anyio
async def test_a_dead_app_is_reported_not_raised(monkeypatch):
    """A tool that raises leaves the calling agent guessing."""

    class RefusingClient(httpx.AsyncClient):
        async def post(self, *args, **kwargs):
            raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(mcp_server.httpx, "AsyncClient", RefusingClient)

    result = await mcp_server.search_memory("anything")

    assert "error" in result
    assert mcp_server.APP_URL in result["error"], "say where it tried"
    assert "hint" in result, "and what to do about it"
