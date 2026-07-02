"""
eval_traces.py

Replays each labeled sample conversation in data/GenAI_SampleConversations/
against app.conversation_engine.handle_chat, then reports:
  - Recall@10 vs the labeled final shortlist in the trace
  - any recommended URL that is NOT in your scraped catalog (hallucination)

Run:
    python -m scripts.eval_traces            # summary only
    python -m scripts.eval_traces --verbose   # also prints got vs expected names
"""

import re
import glob
import os
import sys

import app.conversation_engine as conversation_engine
from app.conversation_engine import handle_chat
from app.catalog_loader import get_catalog

# IMPORTANT: conversation_engine.py does
#   `from app.groq_client import chat_completion`
# which copies the function into conversation_engine's own namespace at
# import time. Patching app.groq_client.chat_completion after that point
# does NOT affect conversation_engine's already-bound copy. Patch the name
# where it is actually called instead, so eval runs never touch Groq and
# never burn your daily token quota.
conversation_engine.chat_completion = lambda messages, timeout=12.0: "Here are some matching assessments."


TRACE_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "GenAI_SampleConversations")
CATALOG = get_catalog()
VALID_URLS = {item["link"] for item in CATALOG}
URL_TO_NAME = {item["link"]: item["name"] for item in CATALOG}


def parse_trace(path: str):
    text = open(path, encoding="utf-8").read()
    user_turns = re.findall(r"\*\*User\*\*\s*\n>\s*(.+)", text)

    turn_blocks = re.split(r"### Turn \d+", text)
    expected_urls = set()
    for block in turn_blocks:
        urls_in_block = re.findall(r"<(https://[^>]+)>", block)
        if urls_in_block:
            expected_urls = set(urls_in_block)

    return user_turns, expected_urls


def run_trace(path: str, verbose: bool = False):
    user_turns, expected_urls = parse_trace(path)
    if not user_turns:
        return None

    messages = []
    last_response = {}
    for turn_text in user_turns:
        messages.append({"role": "user", "content": turn_text})
        last_response = handle_chat(messages)
        messages.append({"role": "assistant", "content": last_response["reply"]})

    got_recs = last_response.get("recommendations", [])
    got_urls = {r["url"] for r in got_recs}
    hallucinated = got_urls - VALID_URLS

    recall = len(got_urls & expected_urls) / len(expected_urls) if expected_urls else None

    if verbose and recall is not None and recall < 0.6:
        print(f"\n--- {os.path.basename(path)} (recall={recall:.2f}) ---")
        print("Final query text sent to retrieval (all user turns concatenated):")
        print("  " + " | ".join(user_turns))
        print("EXPECTED:")
        for url in expected_urls:
            print(f"  - {URL_TO_NAME.get(url, '?')}  ({url})")
        print("GOT:")
        for r in got_recs:
            hit = "✓" if r["url"] in expected_urls else " "
            print(f"  [{hit}] {r['name']}  ({r['url']})")

    return {
        "trace": os.path.basename(path),
        "turns": len(user_turns),
        "recall_at_10": recall,
        "got_count": len(got_recs),
        "expected_count": len(expected_urls),
        "hallucinated_urls": hallucinated,
    }


def main():
    verbose = "--verbose" in sys.argv
    paths = sorted(glob.glob(os.path.join(TRACE_DIR, "*.md")))

    results = []
    for path in paths:
        result = run_trace(path, verbose=verbose)
        if result is None:
            continue
        results.append(result)
        flag = " ⚠️ HALLUCINATED" if result["hallucinated_urls"] else ""
        print(
            f"{result['trace']:>10} | recall@10={result['recall_at_10']} | "
            f"got={result['got_count']} expected={result['expected_count']}{flag}"
        )

    scored = [r["recall_at_10"] for r in results if r["recall_at_10"] is not None]
    if scored:
        print(f"\nMean Recall@10 across {len(scored)} traces: {sum(scored)/len(scored):.3f}")


if __name__ == "__main__":
    main()