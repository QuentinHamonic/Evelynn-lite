"""Bringing memories back — and saying why.

Two searches run over the same question. One looks for the words, the other for the
meaning. Showing both side by side is the point: it takes one line on screen to see why
a vector search finds something a keyword search cannot.

Every recalled memory carries its scores and the reason it surfaced. The usual complaint
about vector memory is that nobody can explain why a result appeared; answering that is
the strongest thing this project has to show.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from app import ollama, storage

#: How many memories may reach the prompt. A recall that returns everything is a dump.
MAX_RECALLED = 4

#: Below this cosine similarity, a memory is not about the question.
#:
#: Calibrated against qwen3-embedding:0.6b on 2026-08-30, not guessed. Two memories about
#: restoring a boat were scored against six questions. Genuine reformulations landed at
#: 0.75 and 0.57; deliberately unrelated questions — sourdough, Peru, Kubernetes — topped
#: out at 0.35. The gap between the two groups is wide, and 0.45 sits inside it.
#:
#: The number is a property of the model, not of this code: cosine scales differ between
#: embedding models, so a value copied from one model means nothing under another. Anyone
#: swapping the model should re-run that measurement rather than trust this constant.
#:
#: One thing the measurement settled: a question with no subject — "remind me what I
#: said" — scored 0.37, indistinguishable from the unrelated ones. That is not a badly
#: placed threshold. Such a question is *about nothing*, so there is nothing to match it
#: against, and no threshold can separate it from noise. Semantic search answers questions
#: that have a subject.
SEMANTIC_FLOOR = 0.45

# Words too common to say anything about what a question is about.
STOP_WORDS = {
    "a", "about", "am", "an", "and", "any", "are", "as", "at", "be", "been", "but", "by",
    "can", "did", "do", "does", "for", "from", "had", "has", "have", "how", "i", "in",
    "is", "it", "its", "me", "my", "of", "on", "or", "she", "so", "than", "that", "the",
    "their", "them", "they", "this", "to", "was", "we", "were", "what", "when", "where",
    "which", "who", "why", "will", "with", "you", "your",
}

KEYWORD_MATCH = "matched words"
SEMANTIC_MATCH = "matched meaning"
BOTH = "matched words and meaning"
UNPROVEN = "unproven — kept out of the prompt"
NO_EMBEDDING = "no embedding stored"


@dataclass(frozen=True)
class Recalled:
    """One memory that came back, with everything needed to justify it."""

    fact: storage.Fact
    keyword_score: float
    semantic_score: float
    reasons: list[str] = field(default_factory=list)
    #: Whether this memory is allowed into the prompt sent to the model.
    injected: bool = False

    @property
    def score(self) -> float:
        """The better of the two searches. A memory only needs one good reason."""
        return max(self.keyword_score, self.semantic_score)


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9']+", text.lower()) if w not in STOP_WORDS}


def keyword_score(question: str, text: str) -> float:
    """How much of the question literally appears in the memory.

    Deliberately naive. Its weakness is the demonstration: ask about "work" when the
    memory says "project" and this returns zero, while the semantic search does not.
    """
    asked = _words(question)
    if not asked:
        return 0.0
    return len(asked & _words(text)) / len(asked)


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    """Similarity between two directions, ignoring their length."""
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denominator) if denominator else 0.0


def _vector(raw: bytes | None) -> np.ndarray | None:
    if not raw:
        return None
    return np.frombuffer(raw, dtype=np.float32)


def rank(
    question: str,
    facts: list[storage.Fact],
    question_vector: np.ndarray | None = None,
) -> list[Recalled]:
    """Score every memory against the question, and explain each one.

    Pure: no database, no network, no clock. Everything it needs arrives as arguments,
    so the ranking rules can be tested exhaustively without a model running.
    """
    scored: list[Recalled] = []
    for fact in facts:
        words = keyword_score(question, f"{fact.content} {fact.quote}")

        meaning = 0.0
        stored = _vector(fact.embedding)
        if question_vector is not None and stored is not None and stored.size:
            meaning = max(0.0, cosine(question_vector, stored))

        by_words = words > 0
        by_meaning = meaning >= SEMANTIC_FLOOR
        if not (by_words or by_meaning):
            continue

        if by_words and by_meaning:
            reasons = [BOTH]
        else:
            reasons = [KEYWORD_MATCH if by_words else SEMANTIC_MATCH]

        # A memory nobody could prove was said does not get to shape the next answer.
        # It is still shown — hiding it would hide the problem — but it stays out of the
        # prompt, so an invention cannot quietly reinforce itself over time.
        injected = fact.grounded
        if not fact.grounded:
            reasons.append(UNPROVEN)
        if stored is None:
            reasons.append(NO_EMBEDDING)

        scored.append(
            Recalled(
                fact=fact,
                keyword_score=round(words, 3),
                semantic_score=round(meaning, 3),
                reasons=reasons,
                injected=injected,
            )
        )

    scored.sort(key=lambda r: r.score, reverse=True)
    return scored[:MAX_RECALLED]


async def for_question(question: str, embedding_model: str | None) -> list[Recalled]:
    """Rank the stored facts against a question, embedding it if we can.

    Without an embedding model the semantic side is simply absent — the keyword search
    still answers. Degrading beats failing: a visitor who has not installed one should
    see less, not nothing.
    """
    # Only live memories are searched. A forgotten one is not filtered out further down
    # with a reason attached, the way an unproven one is — it simply is not looked at.
    # The two mechanisms answer different questions: *can this be trusted* (a judgement
    # the system makes, and must show) versus *should this still come back* (a decision
    # the person made, and expects to hold).
    facts = storage.active_facts()
    if not facts:
        return []

    question_vector = None
    if embedding_model:
        try:
            question_vector = np.array(
                await ollama.embed(embedding_model, question), dtype=np.float32
            )
        except RuntimeError:
            # Reported by the caller, never silently swallowed.
            question_vector = None

    return rank(question, facts, question_vector)
