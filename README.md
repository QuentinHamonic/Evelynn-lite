# Evelynn Lite

**Watch an agent's memory being built, forgotten and recalled.**

A single page. You bring your own model. Nothing is hidden behind an API you cannot see.

> This project does not try to be an AI workspace. It shows one thing: how an agent's
> memory is built, forgotten and recalled — and why it is designed that way.

---

## Quick start

```bash
git clone https://github.com/QuentinHamonic/evelynn-lite.git
cd evelynn-lite
docker compose up
```

Then open **http://localhost:8080**.

No API key, no account, no model download from us. You point it at your own
[Ollama](https://ollama.com) and pick a model you already have.

---

## What it demonstrates

Most memory demos show a chatbot that remembers. This one shows **why remembering is
harder than storing**, by making each design decision visible on screen.

**Talking does not write a memory.** A conversation produces raw notes and nothing else.
A separate pass, later, turns those notes into knowledge. This is the least intuitive part
of the design, so it is the part the interface puts in front of you.

**Memories are not all of one kind.** A told episode ("we talked about X yesterday") is not
a detached fact ("X is true"). They are stored apart because they age and are recalled
differently.

**Recall explains itself.** Every memory that comes back shows *why* it was chosen — its
score and the reason. The usual complaint about vector memory is that nobody can say why a
result surfaced. Here you can.

**Relevance is not keyword search.** Keyword search and semantic search run side by side,
so you can see a memory found by meaning when the words do not match at all.

**Forgetting is a decision, not a bug.** A memory can be put to sleep: invisible to recall,
still on disk, reversible.

---

## Status

Built in public, one step at a time. See [PLAN.md](PLAN.md) for the full plan and what
counts as "done" for each step.

- [x] **Step 0** — the skeleton runs: Docker, one page, a health probe *(verified: container healthy, non-root, loopback-only)*
- [x] **Step 1** — plug in your own model *(verified: 15 chat models + 1 embedding model listed from a real Ollama through the container, generation answered in 10s)*
- [x] **Step 2** — talk, and store nothing but notes *(verified: a real exchange produced 2 notes and 0 memories, and survived a restart)*
- [x] **Step 3** — consolidate: notes become memories *(verified: 4 real notes became 1 episode and 6 facts; pressing Digest again does nothing, by design)*
- [x] **Step 4** — provenance: where a memory came from *(verified: a real run flagged 7 fabricated facts out of 7 — the model was summarising its own replies)*
- [x] **Step 5** — recall, with reasons *(verified: a question sharing no word with the memory found it anyway — 0.00 on words, 0.75 on meaning — and the page shows both scores and why a memory was held back)*
- [x] **Step 6** — forgetting *(verified on the database step 5 had already filled: a recall returning 2 memories returns 1 after one is switched off — and the switched-off memory is still on screen, struck through, dated, with its evidence intact)*
- [ ] **Step 7** — write it up

---

## Design notes

**No model is bundled.** The image ships no weights and downloads none. It asks your Ollama
which models you already have and lets you choose. Nothing to configure, nothing to guess.

**Embeddings go through Ollama too.** The same server you use for chat also serves
embeddings, so the container needs no machine-learning stack of its own — no PyTorch, no
model library. The image stays small and starts instantly.

**No vector database.** Vectors live in SQLite and similarity is computed directly over
them. For a demo holding a few hundred memories this is instant, and a vector store would
only add a moving part with nothing to show for it.

**Security by default.** The container runs as a non-root user, the port is bound to
loopback only, and no interactive API docs are exposed. There is no authentication, which
is exactly why it must not be reachable from your network — if you change the port binding,
you are on your own.

---

## Running the tests

```bash
pip install -e ".[dev]"
pytest
```

The tests start from the real entry point — the app as a browser reaches it — rather than
from internal functions. A test proving a component works does not prove the product ever
calls it.

---

## Related

**[Mnemis](https://github.com/QuentinHamonic/Mnemis)** — the retrieval layer as a standalone,
tested component: BM25 over SQLite FTS5, fused with embeddings through Reciprocal Rank
Fusion. Where this project shows the memory *cycle*, Mnemis shows how retrieval itself is
built.

This is a small, self-contained rewrite of ideas explored in a larger private project on
persistent memory for conversational agents.

---

## License

MIT
