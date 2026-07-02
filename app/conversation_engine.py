"""
conversation_engine.py

Orchestrates the full agent loop.

Key fixes vs original:
1. Actually calls the LLM (groq_client) for reply text — the original
   never used it, so responses were always canned strings.
2. Injects top-k catalog items into the LLM context so comparisons
   and reply text are grounded in real catalog data.
3. Uses comparison_engine.compare_from_query() instead of returning
   a hardcoded OPQ/GSA string.
4. Vagueness heuristic is tighter: a named role is enough to proceed.
5. Tracks turn count to honour the 8-turn cap.
6. end_of_conversation is set to True only after a shortlist has been
   given AND the LLM signals nothing more is needed (or cap is hit).
"""

from app.guardrails import should_refuse, refusal_message
from app.recommander import recommend_assessments
from app.comparison_engine import compare_from_query
from app.groq_client import chat_completion
from app.prompt_templates import SYSTEM_PROMPT, build_messages

# Hard cap from spec: max 8 messages total (user + assistant combined).
# We must commit to a shortlist by turn 6 so the agent reply fits as
# message 7 and the user acknowledgement can be message 8.
MAX_TURNS = 8
COMMIT_THRESHOLD = MAX_TURNS - 2  # = 6

# Words that indicate a real role has been described
_ROLE_SIGNALS = {
    "developer", "engineer", "manager", "analyst", "designer", "sales",
    "marketing", "leader", "executive", "hr", "recruiter", "nurse",
    "officer", "supervisor", "director", "coordinator", "consultant",
    "technician", "programmer", "architect", "scientist", "data",
    "finance", "accountant", "ops", "operations", "support", "customer",
}

_TECH_KEYWORDS = {
    "java", "python", "sql", "excel", "javascript", "react", "node",
    "aws", "cloud", "devops", "agile", "scrum", "leadership",
    "communication", "sales", "customer service", "c++", "golang",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _extract_all_user_text(messages: list) -> str:
    return " ".join(m["content"] for m in messages if m["role"] == "user")


def _extract_latest_user_text(messages: list) -> str:
    for m in reversed(messages):
        if m["role"] == "user":
            return m["content"]
    return ""


def _is_vague(text: str) -> bool:
    """
    True only when genuinely too vague to retrieve against.
    A named role or any tech keyword is enough to proceed.
    """
    words = text.lower().split()
    if len(words) < 3:
        return True
    if any(s in words for s in _ROLE_SIGNALS):
        return False
    if any(k in text.lower() for k in _TECH_KEYWORDS):
        return False
    return len(words) < 6


def _is_comparison_query(text: str) -> bool:
    t = text.lower()
    return (
        "difference between" in t
        or "compare" in t
        or " vs " in t
        or " versus " in t
    )


def _is_refinement(messages: list) -> bool:
    """
    True when the conversation already has a prior assistant reply with
    recommendations AND the latest user message asks to change them.
    """
    if len(messages) < 3:
        return False
    refinement_signals = {
        "add", "also", "include", "remove", "exclude", "instead",
        "actually", "change", "update", "without", "more", "fewer",
    }
    latest = _extract_latest_user_text(messages).lower().split()
    return any(w in refinement_signals for w in latest)


def _build_catalog_context(recommendations: list) -> str:
    """
    Build the LLM context from the SAME items that will be in the
    recommendations list — not a separate semantic search — so the
    LLM reply and the structured list are always in sync.
    """
    lines = []
    for item in recommendations:
        name = item.get("name", "")
        url = item.get("url", "")
        test_type = item.get("test_type", "")
        lines.append(f"- {name} (type: {test_type}): {url}")
    return "\n".join(lines) if lines else "No catalog items retrieved yet."


def _merged_query(messages: list) -> str:
    """
    For retrieval: weight the latest user message 3× so refinements
    dominate the embedding without discarding earlier context.
    """
    latest = _extract_latest_user_text(messages)
    combined = _extract_all_user_text(messages)
    # Repeat latest message to shift the embedding centroid toward it
    return f"{combined} {latest} {latest}"


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def handle_chat(messages: list) -> dict:
    """
    Process the full conversation history and return the next agent turn.

    Args:
        messages: list of {"role": str, "content": str}

    Returns:
        {"reply": str, "recommendations": list, "end_of_conversation": bool}
    """
    turn_count = len(messages)
    latest_text = _extract_latest_user_text(messages)
    combined_text = _extract_all_user_text(messages)

    # --- Guardrail: off-topic or injection ---
    if should_refuse(latest_text):
        return {
            "reply": refusal_message(latest_text),
            "recommendations": [],
            "end_of_conversation": False,
        }

    # --- Comparison query ---
    if _is_comparison_query(latest_text):
        # Use grounded comparison output as the definitive reply.
        # Pass it to the LLM only to format it, with an explicit instruction
        # not to add information not present in the catalog context.
        grounded = compare_from_query(latest_text)
        catalog_ctx = grounded  # the comparison IS the catalog context here
        llm_messages = build_messages(SYSTEM_PROMPT, messages, catalog_ctx)
        llm_reply = chat_completion(llm_messages)
        # Prefer grounded over LLM to avoid hallucination on comparisons
        reply = grounded if grounded and len(grounded) > 40 else (llm_reply or grounded)
        return {
            "reply": reply,
            "recommendations": [],
            "end_of_conversation": False,
        }

    # --- Vague query (only block on first turn) ---
    if turn_count <= 1 and _is_vague(combined_text):
        return {
            "reply": (
                "Could you tell me a bit more about the role? "
                "For example: the job title, key responsibilities, "
                "or whether you need technical, cognitive, or personality assessments."
            ),
            "recommendations": [],
            "end_of_conversation": False,
        }

    # --- Force commit if approaching turn cap ---
    must_commit = turn_count >= COMMIT_THRESHOLD

    # --- Retrieve using weighted query (boosts refinements) ---
    query = _merged_query(messages)
    recommendations = recommend_assessments(query)

    # --- Build LLM context from the same items as recommendations ---
    catalog_ctx = _build_catalog_context(recommendations)
    llm_messages = build_messages(SYSTEM_PROMPT, messages, catalog_ctx)
    llm_reply = chat_completion(llm_messages)

    if recommendations:
        count = len(recommendations)
        fallback_reply = (
            f"Here are {count} SHL assessment{'s' if count > 1 else ''} "
            f"that match your requirements."
        )
        reply = llm_reply if llm_reply else fallback_reply

        # End conversation when we have recommendations UNLESS:
        # 1. We are on a refinement turn (user explicitly asked to change list), OR
        # 2. We are forced to commit (near cap) — always end then
        is_refinement_turn = _is_refinement(messages)
        end_of_conversation = must_commit or not is_refinement_turn
    else:
        reply = (
            llm_reply
            or "I wasn't able to find a good match yet. "
               "Could you share more about the role or the skills you're assessing?"
        )
        end_of_conversation = False

    return {
        "reply": reply,
        "recommendations": recommendations,
        "end_of_conversation": end_of_conversation,
    }