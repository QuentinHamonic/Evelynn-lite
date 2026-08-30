# Evelynn Lite

[![CI](https://github.com/QuentinHamonic/evelynn-lite/actions/workflows/ci.yml/badge.svg)](https://github.com/QuentinHamonic/evelynn-lite/actions/workflows/ci.yml)

**Watch an agent's memory being built, recalled and forgotten.**

A single page. You bring your own model. Every decision the memory makes is shown on
screen, with its reason.

> This is not an AI workspace, and not a chatbot with a database bolted on. It shows one
> thing: how an agent's memory actually works, and why it is designed the way it is.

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

## What you see in five minutes

This section exists so the project can be understood without running it.

**You talk, and nothing is learned.** The memory panel fills with raw notes and stays
empty of memories. What the model appears to remember at this stage is just the transcript
being replayed to it on every turn. That is repetition, not memory, and it disappears the
moment the conversation outgrows the context window. The page says so, in as many words.

![Four notes, zero memories. The panel says why, instead of just being empty.](docs/images/01-notes-only.png)

*Four notes, zero memories. The panel says why, instead of just being empty.*

**You press Digest, and notes become memories.** One pass reads what has not been digested
yet and writes two things of different natures: one *episode* (the moment, told: "the
person discussed restoring a 1972 Folkboat") and a handful of *facts* (knowledge detached
from the moment: "the hull needs new planking"). Press it again and nothing happens, by
design. A cursor records how far digestion got.

![One episode and three facts, each shown with the words that produced it.](docs/images/02-memories-with-evidence.png)

*One episode and three facts, each shown with the words that produced it.*

**Each memory shows where it came from.** A fact is written only with the words that
support it, copied from the transcript. When those words cannot be found there, the fact is
still kept, flagged in red: *no evidence in the transcript, the model added this on its
own*. This is the most useful thing on the screen, and the section below explains why.

**You ask a question in different words, and the memory still answers.** Two searches run
over the same question, keyword and semantic, and both scores are shown side by side. Ask
*"what vessel is being repaired"* about a memory that says *restoring a 1972 Folkboat* and
the words column scores 0.00 while the meaning column scores 0.75. Seeing one column at
zero while the other finds the memory is the clearest way to show what an embedding buys
you.

![“what vessel is being repaired” finds a memory about restoring a 1972 Folkboat. Words: 0.00. Meaning: 0.75.](docs/images/03-recall-with-reasons.png)

*“what vessel is being repaired” finds a memory about restoring a 1972 Folkboat. Words: 0.00. Meaning: 0.75.*

**You switch a memory off, and it stops coming back.** It stays on screen, struck through
and dated, with its evidence intact. Switch it on again and it returns. Forgetting is a
decision the system records, not data quietly going missing.

![The same search, one memory switched off. Struck through, still on screen, and gone from the results below.](docs/images/04-forgetting.png)

*The same search, one memory switched off. Struck through, still on screen, and gone from the results below.*

---

## Why it is built this way

**Talking does not write a memory.** Consolidation is a separate pass, deliberately, and it
is the least intuitive part of the design. Writing memories inside the conversation loop
means paying for extraction on every turn, on material that is not finished yet, with no
way to revisit a decision made mid-sentence. Separating them also means the decision to run
can be tested exhaustively without a model running at all, including the cases where the
correct answer is to do nothing.

**Episodes and facts are not the same thing.** An episode ages like a story and stays tied
to its moment. A fact is meant to outlive the conversation that produced it. They are
stored apart because they are recalled differently and become wrong in different ways.

**Nothing is remembered without evidence.** Every fact carries the exact words that
produced it, and a flag saying whether those words were really in the transcript. Nothing
is discarded for failing the check: a fabricated memory is the most interesting thing this
demo can show, and hiding it is how the problem ships to production.

**A memory nobody can prove is never put in front of the model.** It is displayed, labelled
as held back, but it stays out of the prompt. If an invention were injected, the next reply
would repeat it, the next consolidation would read that reply, and the invention would
quietly become evidence for itself. Fail closed, and stay visible while doing it.

**Recall explains itself.** Every memory that comes back carries both scores and the reason
it surfaced. The standard complaint about vector memory is that nobody can say why a result
appeared. That is a design choice, not a law, and this project makes the other one.

**Forgetting is not deleting.** The row stays. Deleting would have been three lines shorter
and strictly worse: nothing could then distinguish a memory dropped on purpose from one
that was never learned, and nothing could be undone.

Note the difference between the last two rules, which is easy to miss. An *unproven* memory
is shown in recall and kept out of the prompt, because that is a judgement the system makes
and therefore owes you. A *forgotten* memory does not come back at all, because that is a
decision you made and it should hold.

---

## What building it actually taught

Two findings that came out of measurement rather than design, both kept in the code where
someone would otherwise repeat the mistake.

**A model can invent something, then cite itself as proof.** The first real provenance run
flagged seven fabricated facts out of seven. A small model had been asked about a research
lab, invented its research areas in its own reply, and consolidation then quoted that reply
as evidence. Every quote checked out. Every memory was fabricated. The fix is that an agent
cannot attest to its own inventions: its replies stay in the transcript it reads, because
context helps write a decent summary, but only the person's own words are admissible as
proof.

**A similarity threshold is a property of the model, not of the code.** The semantic floor
was set at 0.45, a number carried over from elsewhere, and a plausible question came back
empty. Rather than lower it until the result looked right, the scores were measured. Real
reformulations landed at 0.75 and 0.57. Unrelated questions about sourdough, Peru and
Kubernetes topped out at 0.35. The threshold was well placed after all.

The interesting part was the question that failed: *"remind me what I said my project
was?"* scored 0.368, sitting exactly among the unrelated ones. No threshold separates
those, because that question is about nothing. It has no subject to match against. Lowering
the floor to catch it would have let sourdough into the agent's memory. Semantic search
answers questions that have a subject, and that limit is worth knowing before trusting a
number someone else picked.

---

## What this is not

It holds hundreds of memories, not millions. It is single user, has no authentication, and
binds to loopback for that reason. Consolidation is triggered by a button rather than
running on its own, because the point here is to make the pass visible, and a scheduler
would hide the one thing worth watching.

Recall reads every stored fact and scores it. That is instant at this size and the wrong
approach at a hundred thousand, where the honest answer is an index rather than a cleverer
loop. Facts are never merged or superseded: tell it two contradictory things and it will
keep both, which is the correct behaviour for a transcript and an open problem for a
memory. The quality of what gets remembered is the model's, not the code's, and a 4B model
listens noticeably worse than a 24B one.

---

## Design notes

**No model is bundled.** The image ships no weights and downloads none. It asks your Ollama
which models you already have and lets you choose.

**The browser never picks what the server calls.** The Ollama address comes from server
configuration only, and any model name arriving from the page is checked against what
Ollama itself reported before being forwarded. Otherwise the page would be an open proxy
for anything reachable from the container.

**Embeddings go through Ollama too.** The same server that answers chat also serves
embeddings, so the container needs no machine learning stack of its own: no PyTorch, no
model library, nothing to download at build time. Facts are embedded as they are written,
so a question never pays to embed the whole store.

**No vector database.** Vectors live in SQLite and similarity is computed directly over
them with numpy. At this size that is instant, and a vector store would add a moving part
with nothing to show for it.

**The schema only ever grows.** Migrations add columns and never drop or rewrite them, so
an existing volume keeps its memories across versions. Step 6 was verified on the database
step 5 had already filled, which is the only test of a migration that means anything.

**Security by default.** The container runs as a non-root user, the port is bound to
loopback, and no interactive API docs or schema are exposed. There is no authentication,
which is exactly why it must not be reachable from your network. If you change the port
binding, that is on you.

---

## Use the memory from another agent (MCP)

The memory is also reachable over the [Model Context Protocol](https://modelcontextprotocol.io),
so an agent that is not this one can search it. Point an MCP client at:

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

Install the extra first with `pip install -e ".[mcp]"`, and keep the container running.
The server is a facade over the same HTTP API the browser uses, so ranking, provenance
and forgetting live in one place and cannot drift apart from it.

Two tools, and **no way to write**. `search_memory` returns memories relevant to a
question, each with the words that support it and the two scores that made it surface.
`inspect_memory` shows the whole store for auditing, including entries that were never
verified and entries that were switched off.

Read-only is a decision, not an omission. An external agent able to write here would be
the cleanest possible path for memory poisoning: text it read anywhere becomes a memory,
that memory is recalled later, and it shapes answers nobody authorised. A test asserts the
exact set of exposed tools, so adding a writing one has to be deliberate.

The same reasoning applies one level down. `search_memory` returns only memories whose
evidence was verified, and reports how many it held back. A calling agent puts whatever it
receives into its reply, so handing it an unverified memory with a warning attached would
be asking a label to do a boundary's job. Forgetting holds here too: a memory switched off
in the browser does not come back over the protocol.

---

## How it is tested

```bash
pip install -e ".[dev]"
pytest
```

Seventy-seven tests, and they start from the real entry point, the app as a browser reaches it,
rather than from internal functions. A test proving a component works does not prove the
product ever calls it. That rule is here because the opposite cost real time in the larger
project this one is drawn from: a memory subsystem with a green test suite that nothing in
production ever called, so it sat there working and unreached until someone went looking.

Continuous integration runs the suite and the lint on every push, on both Python versions
the project claims to support, and separately builds the image and asks the running
container for a live response. What it cannot do is exercise anything that needs a model:
there is no Ollama on a runner. Every measurement quoted in this README was taken by hand
against a real one, and no green badge stands in for that.

The rules that matter are also checked by breaking the code on purpose and counting what
turns red. Making recall ignore forgotten memories: red. Replacing forgetting with a
`DELETE`: red. Moving the semantic threshold off its measured gap: red. A green suite says
nothing about what it actually protects until you have watched it fail.

---

## Build log

Built one step at a time, each with a criterion that had to be observed in a running
container before the step counted as done. [PLAN.md](PLAN.md) has the full reasoning.

- [x] **Step 0** the skeleton runs: Docker, one page, a health probe *(container healthy, non-root, loopback only)*
- [x] **Step 1** plug in your own model *(15 chat models and 1 embedding model listed from a real Ollama through the container)*
- [x] **Step 2** talk, and store nothing but notes *(a real exchange produced 2 notes and 0 memories, and survived a restart)*
- [x] **Step 3** consolidate: notes become memories *(4 real notes became 1 episode and 6 facts; pressing Digest again does nothing, by design)*
- [x] **Step 4** provenance: where a memory came from *(a real run flagged 7 fabricated facts out of 7, the model was summarising its own replies)*
- [x] **Step 5** recall, with reasons *(a question sharing no word with the memory found it anyway, 0.00 on words and 0.75 on meaning)*
- [x] **Step 6** forgetting *(a recall returning 2 memories returns 1 after one is switched off, and the switched-off memory is still on screen)*
- [x] **Step 7** write it up

---

## Related

**[Mnemis](https://github.com/QuentinHamonic/Mnemis)** is the retrieval layer as a
standalone, tested component: BM25 over SQLite FTS5, fused with embeddings through
Reciprocal Rank Fusion. Where this project shows the memory *cycle*, Mnemis shows how
retrieval itself is built.

This is a small, self-contained rewrite of ideas explored in a larger private project on
persistent memory for conversational agents.

---

## License

MIT
