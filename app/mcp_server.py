"""Expose the memory to other agents, over the Model Context Protocol.

This is a facade, not a second implementation. Every tool below calls the running app's
own HTTP API, so there is exactly one place where memory behaves, and this file cannot
drift away from it. Duplicating the ranking here would have been faster to write and
guaranteed to diverge within a week.

**Read only, deliberately.** Nothing here writes, consolidates or forgets. An external
agent that could write into the memory would be the cleanest possible path for memory
poisoning: text the agent read anywhere becomes a memory, that memory is recalled later,
and it shapes answers nobody ever authorised. The demo has nothing to gain from that risk,
and refusing it is easier to defend than containing it.

Run it against a running container:

    python -m app.mcp_server

Configure it in an MCP client with that command, plus EVELYNN_LITE_URL if the app is not
on the default port.
"""

from __future__ import annotations

import os

import httpx
from mcp.server.mcpserver import MCPServer

#: Where the running app is. The server talks to the same HTTP API a browser uses.
APP_URL = os.environ.get("EVELYNN_LITE_URL", "http://127.0.0.1:8080").rstrip("/")

#: Recall may have to embed the question, which is the slow part.
TIMEOUT_S = 60.0

server = MCPServer(
    name="evelynn-lite-memory",
    version="0.1.0",
    instructions=(
        "Read-only access to an agent memory that records where each of its memories "
        "came from. Use search_memory before answering questions about the person; use "
        "inspect_memory when asked what the memory holds or why it holds it. Nothing "
        "here can write to the memory."
    ),
)


def _unreachable(exc: Exception) -> dict[str, object]:
    """Report a dead app as an answer, not as a crash.

    A tool that raises leaves the calling agent guessing. One that says what is wrong,
    and where it tried, can be acted on.
    """
    return {
        "error": f"Could not reach Evelynn Lite at {APP_URL}: {exc}",
        "hint": "Start it with `docker compose up`, or set EVELYNN_LITE_URL.",
    }


@server.tool(
    name="search_memory",
    description=(
        "Search what is remembered about the person, by meaning as well as by words. "
        "Returns each memory with the exact words from the original conversation that "
        "support it, and the two scores that made it surface. Only memories whose "
        "evidence was verified are returned."
    ),
)
async def search_memory(question: str, embedding_model: str | None = None) -> dict[str, object]:
    """Find memories relevant to a question.

    Unverified memories are withheld here, and only counted. This mirrors the rule the app
    applies to its own model: a memory nobody can prove was ever said does not get to shape
    an answer. An external agent will put whatever it receives into its reply, so handing it
    an unverified memory with a warning attached would be trusting a label to do the work of
    a boundary. `inspect_memory` is where those can be looked at, on purpose.
    """
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
            response = await client.post(
                f"{APP_URL}/api/search",
                json={"question": question, "embedding_model": embedding_model},
            )
            response.raise_for_status()
            payload = response.json()
    except Exception as exc:  # noqa: BLE001 - every failure is reported, never swallowed
        return _unreachable(exc)

    results = payload.get("results") or []
    verified = [r for r in results if r.get("grounded")]

    return {
        "question": question,
        "memories": [
            {
                "memory": r["content"],
                "evidence": r["quote"],
                "matched_words": r["keyword_score"],
                "matched_meaning": r["semantic_score"],
                "why": ", ".join(r.get("reasons") or []),
            }
            for r in verified
        ],
        # Said out loud rather than hidden: a caller should know something was held back.
        "withheld_unverified": len(results) - len(verified),
        "searched_by_meaning": bool(payload.get("semantic")),
    }


@server.tool(
    name="inspect_memory",
    description=(
        "Show everything the memory holds, for auditing: episodes, facts, which facts "
        "lack evidence, and which have been switched off. Use this to answer questions "
        "about the memory itself. Do not treat unverified entries as true."
    ),
)
async def inspect_memory() -> dict[str, object]:
    """Show the whole store, including what search_memory refuses to return.

    The two tools answer different questions on purpose. One asks *what is true about this
    person*, and must be conservative. This one asks *what does this system hold, and how
    did it get there*, and must hide nothing: a fabricated memory that cannot be inspected
    is a fabricated memory nobody will ever find.
    """
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
            response = await client.get(f"{APP_URL}/api/memory")
            response.raise_for_status()
            payload = response.json()
    except Exception as exc:  # noqa: BLE001
        return _unreachable(exc)

    facts = payload.get("facts") or []
    return {
        "episodes": [e["summary"] for e in payload.get("episodes") or []],
        "facts": [
            {
                "memory": f["content"],
                "evidence": f["quote"],
                "verified": f["grounded"],
                "switched_off": f["forgotten"],
            }
            for f in facts
        ],
        "note_count": payload.get("note_count"),
        "unverified_count": sum(1 for f in facts if not f["grounded"]),
        "switched_off_count": sum(1 for f in facts if f["forgotten"]),
    }


def main() -> None:
    """Speak the protocol over stdin and stdout, the way MCP clients launch a server."""
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
