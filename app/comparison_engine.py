"""
comparison_engine.py

Grounded comparison engine using ONLY SHL catalog data.
"""

import re
from app.catalog_loader import get_catalog


CATALOG = get_catalog()


# -------------------------------------------------------------------
# Helpers
# -------------------------------------------------------------------

def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", text.lower()).strip()


def _find_item(name_fragment: str) -> dict | None:
    """
    Robust fuzzy-ish catalog lookup.
    """

    fragment = _normalize(name_fragment)

    best_match = None
    best_score = 0

    for item in CATALOG:

        name = item.get("name", "")
        normalized = _normalize(name)

        # exact containment
        if fragment in normalized:
            score = len(fragment)

        else:
            # token overlap
            fragment_tokens = set(fragment.split())
            name_tokens = set(normalized.split())

            overlap = fragment_tokens.intersection(name_tokens)

            score = len(overlap)

        if score > best_score:
            best_score = score
            best_match = item

    return best_match


def _extract_names_from_query(query: str) -> list[str]:
    """
    Extract assessment names from comparison queries.

    Handles:
    - difference between OPQ and Verify
    - compare Java 8 vs Core Java
    - OPQ32r versus GSA
    """

    q = query.lower()

    patterns = [
        "what is the difference between",
        "difference between",
        "compare",
        "what is",
        "what are",
        "the",
    ]

    for p in patterns:
        q = q.replace(p, "")

    parts = re.split(r"\band\b|\bvs\b|\bversus\b|,", q)

    cleaned = []

    for p in parts:

        p = p.strip()

        if p:
            cleaned.append(p)

    return cleaned


def _plain_description(item: dict, max_chars: int = 220) -> str:
    """
    Clean description for response.
    """

    desc = item.get("description", "No description available.")

    # remove markdown links
    desc = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', desc)

    # remove raw urls
    desc = re.sub(r'https?://\S+', '', desc)

    desc = desc.strip()

    if len(desc) > max_chars:
        desc = desc[:max_chars].rsplit(" ", 1)[0] + "..."

    return desc


# -------------------------------------------------------------------
# Main comparison logic
# -------------------------------------------------------------------

def compare_products(names_or_items) -> str:
    """
    Build grounded comparison text.
    """

    if not names_or_items:
        return "Please specify which SHL assessments you would like to compare."

    # names -> catalog items
    if isinstance(names_or_items[0], str):

        items = []

        for name in names_or_items:

            item = _find_item(name)

            if item:
                items.append(item)

    else:
        items = list(names_or_items)

    if not items:
        return (
            "I could not find those assessments in the SHL catalog."
        )

    # single item
    if len(items) == 1:

        item = items[0]

        return (
            f"{item.get('name', 'Unknown')}: "
            f"{_plain_description(item)}"
        )

    # comparison
    lines = [
        "Here is a comparison based on the SHL catalog:"
    ]

    for item in items:

        name = item.get("name", "Unknown")

        desc = _plain_description(item)

        lines.append(f"\n{name}: {desc}")

    return "\n".join(lines)


def compare_from_query(query: str) -> str:
    """
    End-to-end comparison pipeline.
    """

    names = _extract_names_from_query(query)

    return compare_products(names)