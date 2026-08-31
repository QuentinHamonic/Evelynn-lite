"""Turning notes into memories.

This is the pass that makes the difference between a transcript and a memory. It reads
what has not been digested yet, and writes two things of different natures: one episode
(the moment, told) and a handful of facts (knowledge, detached from the moment).

The decision to run and the work itself are kept apart. Deciding needs no model and no
network, so it can be tested exhaustively in microseconds - including the cases where the
right answer is to do nothing.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app import ollama, storage

#: Below this, there is not enough material for a summary worth the name.
MIN_NOTES = 2

NOTHING_NEW = "nothing new since the last pass"
TOO_SHORT = "not enough new material yet"
READY = "ready to consolidate"

PROMPT = """You are the memory of a conversational agent, reviewing a transcript.

Return JSON with exactly two keys:
  "episode": one sentence describing what happened, in the third person, as a memory.
  "facts": a list of objects, each with:
      "statement": a short standalone statement worth remembering later.
      "quote": the exact words from the transcript that support it, copied verbatim.

Rules:
- Each statement must make sense on its own, months from now, without the conversation.
- The quote must be copied word for word from the transcript. Do not paraphrase it.
- Only what was actually said. Never add knowledge of your own about people, companies
  or places, however confident you are - if it is not in the transcript, it is not a
  memory of this conversation.
- Skip pleasantries, and skip anything the agent said about itself.
- Return an empty list if nothing is worth keeping. That is a valid answer.

Transcript:
{transcript}
"""


@dataclass(frozen=True)
class Decision:
    """Whether to run a pass, and why - including when the answer is no."""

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


def _evidence(notes: list[storage.Note]) -> str:
    """What may serve as proof: only what the person actually said.

    Observed on 2026-08-30, and the reason this exists. The model invented a laboratory's
    research areas *in its own reply*, then quoted that reply as evidence during
    consolidation. Every quote checked out, and the memory was still fabricated.

    An agent cannot attest to its own inventions. Its replies stay in the transcript it
    reads - context matters for writing a decent summary - but they are not admissible
    as proof of anything.
    """
    return "\n".join(n.content for n in notes if n.role == "user")


def _normalise(text: str) -> str:
    """Flatten a string so two spellings of the same words compare equal.

    Models routinely swap straight quotes for typographic ones and reflow whitespace
    when copying. Those differences say nothing about whether the words were really
    said, so they must not decide whether a memory is trusted.
    """
    lowered = text.lower()
    for fancy, plain in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'),
                         ("–", "-"), ("-", "-")):
        lowered = lowered.replace(fancy, plain)
    return " ".join(lowered.split())


@dataclass(frozen=True)
class ExtractedFact:
    """A candidate memory, and whether the transcript actually backs it."""

    statement: str
    quote: str
    #: True when the quote is found in the transcript. False means the model wrote
    #: something the conversation never contained.
    grounded: bool


def _check_facts(raw: object, transcript: str) -> list[ExtractedFact]:
    """Keep usable facts, and mark each one grounded or not.

    Nothing is discarded for being ungrounded: an invented memory is the most
    interesting thing this demo can show, and hiding it would only make the problem
    invisible - which is exactly how it gets shipped. It is labelled instead, and
    step 5 can then decide whether to recall it.

    The check is deliberately strict - the quote must appear in the transcript. A model
    that paraphrases its own evidence is a model that is no longer quoting.
    """
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        return []

    haystack = _normalise(transcript)
    facts: list[ExtractedFact] = []
    for item in raw[:10]:
        # Tolerate a model that ignored the schema and returned a plain string:
        # the statement is usable, it simply arrives with no evidence at all.
        if isinstance(item, str):
            item = {"statement": item, "quote": ""}
        if not isinstance(item, dict):
            continue

        statement = str(item.get("statement") or "").strip()
        quote = str(item.get("quote") or "").strip()
        if not statement:
            continue

        needle = _normalise(quote)
        grounded = bool(needle) and needle in haystack
        facts.append(ExtractedFact(statement=statement, quote=quote, grounded=grounded))
    return facts


async def run(model: str, embedding_model: str | None = None) -> dict:
    """Digest everything not yet digested. Safe to call twice."""
    notes = storage.undigested_notes()
    decision = decide(len(notes))
    if not decision.should_run:
        return {"ran": False, "reason": decision.reason}

    # The model reads the whole exchange - its own replies included, because they carry
    # context. But quotes are checked against the person's words only: an agent must not
    # be able to certify what it made up itself.
    transcript = _transcript(notes)
    answer = await ollama.extract_json(model, PROMPT.format(transcript=transcript))

    summary = str(answer.get("episode") or "").strip()
    if not summary:
        # No episode means nothing was understood. Leaving the cursor where it is lets
        # the next attempt try again on the same material instead of losing it.
        raise RuntimeError("The model returned no episode for this transcript.")

    facts = _check_facts(answer.get("facts"), _evidence(notes))

    # Embed each fact as it is written, so recall never has to embed the whole store
    # at question time. Without an embedding model the vector is simply absent and
    # recall falls back to keywords - the fact is still worth keeping.
    rows = []
    for fact in facts:
        vector = None
        if embedding_model:
            try:
                values = await ollama.embed(embedding_model, fact.statement)
                vector = np.array(values, dtype=np.float32).tobytes()
            except RuntimeError:
                vector = None
        rows.append((fact.statement, fact.quote, fact.grounded, vector))

    episode = storage.save_memories(
        summary=summary,
        facts=rows,
        note_count=len(notes),
        last_note_id=notes[-1].id,
    )
    return {
        "ran": True,
        "reason": READY,
        "episode": episode.summary,
        "facts": [
            {"statement": f.statement, "quote": f.quote, "grounded": f.grounded} for f in facts
        ],
        "ungrounded": sum(1 for f in facts if not f.grounded),
        "notes_digested": len(notes),
    }
