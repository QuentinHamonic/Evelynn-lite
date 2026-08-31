# Evelynn Lite

[![CI](https://github.com/QuentinHamonic/evelynn-lite/actions/workflows/ci.yml/badge.svg)](https://github.com/QuentinHamonic/evelynn-lite/actions/workflows/ci.yml)

**Watch an agent's memory being built, recalled and forgotten.**

A single page. You bring your own model. Every decision the memory makes is shown on
screen, with its reason.

---

## Quick start

```bash
git clone https://github.com/QuentinHamonic/evelynn-lite.git
cd evelynn-lite
docker compose up
```

Then open **http://localhost:8080**.

No API key, no account, no weights downloaded from us. You point it at your own
[Ollama](https://ollama.com) and pick a model you already have. For the semantic side of
recall you also want an embedding model (`ollama pull nomic-embed-text` will do). Without
one the page still works and says so: recall falls back to keyword search.

---

## What you see

**You talk, and nothing is learned.** The panel fills with raw notes and stays empty of
memories. What the model appears to remember at this stage is just the transcript being
replayed to it every turn. That is repetition, not memory, and it ends the moment the
conversation outgrows the context window.

![Four notes, zero memories. The panel says why, instead of just being empty.](docs/images/01-notes-only.png)

**You press Digest, and notes become memories.** One pass writes two things of different
natures: one *episode* (the moment, told) and a handful of *facts* (knowledge detached from
it). Each fact carries the exact words that produced it, and when those words are nowhere in
the transcript it is kept and flagged in red: the model added it on its own. Press Digest
again and nothing happens, by design.

![One episode and three facts, each shown with the words that produced it.](docs/images/02-memories-with-evidence.png)

**You ask in different words, and it still answers.** Two searches run over the same
question, keyword and semantic, and both scores are shown. Ask *"what vessel is being
repaired"* about a memory that says *restoring a 1972 Folkboat*: words score 0.00, meaning
scores 0.75. One column at zero while the other finds the memory is the clearest way to
show what an embedding buys you.

![“what vessel is being repaired” finds a memory about restoring a 1972 Folkboat. Words: 0.00. Meaning: 0.75.](docs/images/03-recall-with-reasons.png)

**You switch a memory off, and it stops coming back.** It stays on screen, struck through
and dated, evidence intact. Switch it on again and it returns.

![The same search, one memory switched off. Struck through, still on screen, and gone from the results below.](docs/images/04-forgetting.png)

---

## Why it is built this way

**Talking does not write a memory.** Consolidation is a separate pass, deliberately.
Extracting inside the conversation loop means paying on every turn, on material that is not
finished yet. Separating them also lets the decision to run be tested exhaustively without a
model, including the cases where the right answer is to do nothing.

**Episodes and facts are not the same thing.** An episode stays tied to its moment; a fact
is meant to outlive the conversation that produced it. They are stored apart because they
are recalled differently and go wrong differently.

**A memory nobody can prove is never put in front of the model.** It is displayed, labelled
as held back, but it stays out of the prompt. If an invention were injected, the next reply
would repeat it, the next consolidation would read that reply, and the invention would
quietly become evidence for itself. Fail closed, and stay visible while doing it.

**Forgetting is not deleting.** The row stays. Deleting would have been three lines shorter
and strictly worse: nothing could then distinguish a memory dropped on purpose from one that
was never learned, and nothing could be undone.

Those last two are easy to confuse. An *unproven* memory is shown in recall and kept out of
the prompt, because that is a judgement the system makes and therefore owes you. A
*forgotten* memory does not come back at all, because that is a decision you made and it
should hold.

Underneath: embeddings go through your Ollama, so the container ships no ML stack of its
own, and vectors live in SQLite with similarity computed over them directly. At this size a
vector store would add a moving part with nothing to show for it. The container runs
non-root on loopback, and the browser never decides what the server calls.

---

## What building it actually taught

Two findings that came out of measurement rather than design.

**A model can invent something, then cite itself as proof.** The first real provenance run
flagged seven fabricated facts out of seven. A small model had been asked about a research
lab, invented its research areas in its own reply, and consolidation then quoted that reply
as evidence. Every quote checked out. Every memory was fabricated. The fix: an agent cannot
attest to its own inventions. Its replies stay in the transcript it reads, because context
helps write a decent summary, but only the person's words are admissible as proof.

**A similarity threshold is a property of the model, not of the code.** The semantic floor
was set at 0.45, carried over from elsewhere, and a plausible question came back empty.
Rather than lower it until the result looked right, the scores were measured. Real
reformulations landed at 0.75 and 0.57; unrelated questions about sourdough, Peru and
Kubernetes topped out at 0.35. The threshold was well placed after all.

The interesting part was the question that failed. *"Remind me what I said my project was?"*
scored 0.368, sitting exactly among the unrelated ones. No threshold separates those,
because that question is about nothing: it has no subject to match against. Lowering the
floor to catch it would have let sourdough into the agent's memory.

---

## What this is not

It holds hundreds of memories, not millions. Single user, no authentication, bound to
loopback for that reason. Consolidation is triggered by a button rather than a scheduler,
because a scheduler would hide the one pass worth watching.

Recall scores every stored fact, which is instant here and the wrong approach at a hundred
thousand, where the honest answer is an index. Facts are never merged or superseded: tell it
two contradictory things and it keeps both, which is correct for a transcript and an open
problem for a memory. The quality of what gets remembered is the model's, not the code's.

---

## Use it from another agent (MCP)

The memory is reachable over the [Model Context Protocol](https://modelcontextprotocol.io),
read only. Install the extra with `pip install -e ".[mcp]"`, keep the container running, and
point an MCP client at:

```json
{
  "mcpServers": {
    "evelynn-lite-memory": {
      "command": "python",
      "args": ["-m", "app.mcp_server"],
      "env": { "EVELYNN_LITE_URL": "http://127.0.0.1:8080" }
    }
  }
}
```

`search_memory` returns relevant memories with their evidence and scores; `inspect_memory`
shows the whole store for auditing. Neither can write, and that is a decision rather than an
omission: an agent able to write here would be the cleanest path for memory poisoning. A
test pins the exact set of exposed tools.

---

## How it is tested

```bash
pip install -e ".[dev]"
pytest
```

Seventy-seven tests, starting from the real entry point rather than internal functions. A
test proving a component works does not prove the product ever calls it, and the opposite
cost real time in the larger project this one is drawn from: a memory subsystem with a green
suite that nothing in production ever called.

The rules that matter are also checked by breaking the code on purpose. Making recall ignore
forgotten memories: red. Replacing forgetting with a `DELETE`: red. Moving the semantic
threshold off its measured gap: red.

CI runs both on every push, on both supported Python versions, and builds the image to ask
the running container for a live response. It cannot exercise anything needing a model:
there is no Ollama on a runner. Every figure above was measured by hand against a real one,
and no green badge stands in for that.

---

## Build log

Each step had a criterion observed in a running container before it counted as done.
[PLAN.md](PLAN.md) has the reasoning.

- [x] **Step 0** the skeleton runs: Docker, one page, a health probe
- [x] **Step 1** plug in your own model
- [x] **Step 2** talk, and store nothing but notes *(survived a restart)*
- [x] **Step 3** consolidate: notes become memories *(pressing Digest twice does nothing)*
- [x] **Step 4** provenance *(a real run flagged 7 fabricated facts out of 7)*
- [x] **Step 5** recall, with reasons *(0.00 on words, 0.75 on meaning)*
- [x] **Step 6** forgetting *(2 recalled memories become 1, and the other stays on screen)*
- [x] **Step 7** write it up

---

## Related

**[Mnemis](https://github.com/QuentinHamonic/Mnemis)** is the retrieval layer as a
standalone component: BM25 over SQLite FTS5, fused with embeddings through Reciprocal Rank
Fusion. Where this project shows the memory *cycle*, Mnemis shows how retrieval is built.

Both are drawn from a larger private project on persistent memory for conversational
agents.

---

## License

MIT
