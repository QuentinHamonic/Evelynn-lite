"""Turning notes into memories.

This is the pass that makes the difference between a transcript and a memory. It reads
what has not been digested yet, and writes two things of different natures: one episode
(the moment, told) and a handful of facts (knowledge, detached from the moment).

The decision to run and the work itself are kept apart. Deciding needs no model and no
network, so it can be tested exhaustively in microseconds — including the cases where the
right answer is to do nothing.
"""

from __future__ import annotations

from dataclasses import dataclass

from app import ollama, storage

#: Below this, there is not enough material for a summary worth the name.
MIN_NOTES = 2

NOTHING_NEW = "nothing new since the last pass"
TOO_SHORT = "not enough new material yet"
READY = "ready to consolidate"

PROMPT = """You are the memory of a conversational agent, reviewing a transcript.

Return JSON with exactly two keys:
  "episode": one sentence describing what happened, in the third person, as a memory.
  "facts": a list of short standalone statements worth remembering later.

Rules for facts:
- Each fact must make sense on its own, months from now, without the conversation.
- Only what was actually said. Never invent, never infer beyond the text.
- Skip pleasantries, and skip anything the agent said about itself.
- Return an empty list if nothing is worth keeping. That is a valid answer.

Transcript:
{transcript}
"""


@dataclass(frozen=True)
class Decision:
    """Whether to run a pass, and why — including when the answer is no."""

    should_run: bool
    reason: str
    note_count: int = 0


def decide(new_note_count: int) -> Decision:
    """Is there anything to digest right now?

    Answering "no" with a reason matters as much as answering "yes": a panel that says
    *nothing new since the last pass* teaches something, an unexplained empty screen
    teaches nothing.
    """
    if new_note_count == 0:
        return Decision(should_run=False, reason=NOTHING_NEW)
    if new_note_count < MIN_NOTES:
        return Decision(should_run=False, reason=TOO_SHORT, note_count=new_note_count)
    return Decision(should_run=True, reason=READY, note_count=new_note_count)


def _transcript(notes: list[storage.Note]) -> str:
    speaker = {"user": "Person", "assistant": "Agent"}
    return "\n".join(f"{speaker.get(n.role, n.role)}: {n.content}" for n in notes)


def _clean_facts(raw: object) -> list[str]:
    """Keep only usable strings from whatever the model returned.

    Even with constrained JSON, a model can answer with a string instead of a list, or
    slip an empty entry in. Filtering here keeps every caller from having to doubt.
    """
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    return [item.strip() for item in raw if isinstance(item, str) and item.strip()][:10]


async def run(model: str) -> dict:
    """Digest everything not yet digested. Safe to call twice."""
    notes = storage.undigested_notes()
    decision = decide(len(notes))
    if not decision.should_run:
        return {"ran": False, "reason": decision.reason}

    answer = await ollama.extract_json(model, PROMPT.format(transcript=_transcript(notes)))

    summary = str(answer.get("episode") or "").strip()
    if not summary:
        # No episode means nothing was understood. Leaving the cursor where it is lets
        # the next attempt try again on the same material instead of losing it.
        raise RuntimeError("The model returned no episode for this transcript.")

    facts = _clean_facts(answer.get("facts"))
    episode = storage.save_memories(
        summary=summary,
        facts=facts,
        note_count=len(notes),
        last_note_id=notes[-1].id,
    )
    return {
        "ran": True,
        "reason": READY,
        "episode": episode.summary,
        "facts": facts,
        "notes_digested": len(notes),
    }
