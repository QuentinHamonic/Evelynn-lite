"""Produce the README screenshots, by driving the real app in a real browser.

Screenshots go stale silently. A picture of an interface that no longer exists is worse
than no picture, because nobody can tell by reading. So this is a script rather than a
folder of files somebody once saved: when the page changes, the images are regenerated
instead of quietly lying.

It also means the images show a genuine run. The conversation is really held with a real
model, the memories are really extracted, and the recall scores are whatever the embedding
model actually returned. Nothing here is mocked up for the camera.

Usage, with the container running and Ollama up:

    python tools/capture_screenshots.py --model mistral-small:24b --embedding qwen3-embedding:0.6b
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

APP = "http://127.0.0.1:8080"
OUT = Path(__file__).resolve().parent.parent / "docs" / "images"

#: Wide enough to show both panels side by side, which is the point of the layout.
VIEWPORT = {"width": 1440, "height": 900}

# Brevity is requested out loud rather than faked afterwards: a wall of advice fills the
# panel and buries what the screenshot is meant to show. The exchange is still real.
BREVITY = " Reply in one short sentence."

CONVERSATION = [
    "I am restoring an old sailboat in my garage, a 1972 Folkboat." + BREVITY,
    # The request is made once and the model keeps the register, so the transcript does
    # not read like someone nagging a chatbot in every message.
    "The hull needs new planking before spring, and I only have weekends to work on it.",
]

#: Deliberately shares no word with the memories it should find.
QUESTION = "what vessel is being repaired"


def seed(model: str, embedding: str) -> None:
    """Hold a real conversation through the API, so the page has something true to show."""
    with httpx.Client(timeout=300.0) as client:
        client.post(f"{APP}/api/reset").raise_for_status()
        for message in CONVERSATION:
            print(f"  saying: {message[:60]}...")
            client.post(
                f"{APP}/api/chat",
                json={"model": model, "message": message, "embedding_model": embedding},
            ).raise_for_status()


def digest(model: str, embedding: str) -> None:
    with httpx.Client(timeout=300.0) as client:
        answer = client.post(
            f"{APP}/api/consolidate",
            json={"model": model, "embedding_model": embedding},
        )
        answer.raise_for_status()
        body = answer.json()
        facts = body.get("facts", [])
        print(f"  digested: {body.get('notes_digested')} notes -> {len(facts)} facts")


def shot(page, name: str) -> None:
    path = OUT / name
    page.screenshot(path=str(path))
    print(f"  wrote {path.relative_to(OUT.parent.parent)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="a chat model your Ollama has")
    parser.add_argument("--embedding", required=True, help="an embedding model your Ollama has")
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)

    print("1. holding a real conversation")
    seed(args.model, args.embedding)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        # Deliberately 1x. At device_scale_factor=2 Chromium paints ghost copies of
        # right-aligned text into the left column: the score values and the Search
        # button appear in the conversation panel, at the same heights as the real
        # ones. The DOM is clean (measured: nothing overflows, every box is where it
        # should be), so this is a compositing artefact of the doubled backing store
        # rather than a layout bug. It shows in headless and windowed mode alike.
        # 1440px wide is plenty for a README, which renders at roughly 900.
        page = browser.new_page(viewport=VIEWPORT)
        page.goto(APP)

        # The pickers fill in from /api/models; nothing is worth photographing before that.
        page.wait_for_selector("#chat-model:not([disabled])", timeout=30_000)
        page.select_option("#chat-model", args.model)
        page.select_option("#embed-model", args.embedding)
        page.wait_for_timeout(1200)

        print("2. talking writes notes, not memories")
        shot(page, "01-notes-only.png")

        print("3. consolidating")
        digest(args.model, args.embedding)
        page.reload()
        page.wait_for_selector("#chat-model:not([disabled])", timeout=30_000)
        # Both pickers, every time. Reloading resets them to the first name in the list,
        # and a screenshot naming a model that did not write those memories is a lie.
        page.select_option("#chat-model", args.model)
        page.select_option("#embed-model", args.embedding)
        page.wait_for_selector(".fact", timeout=10_000)
        page.wait_for_timeout(1200)
        shot(page, "02-memories-with-evidence.png")

        print("4. asking in different words")
        page.fill("#question", QUESTION)
        page.click("#search")
        page.wait_for_selector(".hit", timeout=60_000)
        page.wait_for_timeout(1200)
        shot(page, "03-recall-with-reasons.png")

        print("5. switching one memory off")
        # Switch off the memory the search above actually returned, so the picture shows
        # the consequence: the results below it go from two to one. Forgetting a memory
        # that was not being recalled would demonstrate nothing.
        page.click(".fact:has-text('Folkboat') .toggle")
        page.wait_for_selector(".fact.forgotten", timeout=15_000)
        page.wait_for_timeout(1200)
        shot(page, "04-forgetting.png")

        browser.close()

    print("\ndone. Look at them before trusting them: a screenshot nobody checked")
    print("is a claim nobody checked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
