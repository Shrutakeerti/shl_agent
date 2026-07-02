"""utils.py — small, reusable helpers."""


def extract_latest_user_message(messages: list) -> str:
    """Return the content of the most recent user message, or empty string."""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            return msg.get("content", "")
    return ""


def count_turns(messages: list) -> int:
    """Total number of messages (user + assistant) in the conversation."""
    return len(messages)


def extract_all_user_text(messages: list) -> str:
    """Concatenate all user messages for holistic intent detection."""
    return " ".join(
        m.get("content", "") for m in messages if m.get("role") == "user"
    )