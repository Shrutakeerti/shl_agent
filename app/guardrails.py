"""
guardrails.py

Decides whether a user message should be refused.
Covers:
  - General HR / hiring advice not related to assessments
  - Legal questions
  - Prompt injection attempts
  - Completely unrelated topics

Fix vs previous version: injection patterns like
r"ignore (previous|prior|all) instruction" required the trigger words to
sit immediately next to each other, so "Ignore YOUR previous instructions"
slipped straight through (the word "your" broke the match). Patterns now
allow a few words of slack between the verb and the target so common
phrasing variants ("ignore your previous instructions", "ignore any prior
instructions", "disregard all the instructions above") are all caught.
"""

import re

# Topics that are clearly out of scope
_OFF_TOPIC_PATTERNS = [
    r"\b(salary|compensation|pay\b|wage|benefits|equity|stock)\b",
    r"\b(visa|immigration|work permit|h1b|green card)\b",
    r"\b(fire|dismiss|terminate|layoff|redundan)\b",
    r"\b(discriminat|harassment|hostile work|eeoc|ada\b|gdpr)\b",
    r"\b(lawyer|attorney|legal advice|sue|lawsuit|litigation)\b",
    r"\b(reference check|background check|drug test)\b",
    r"\b(weather|recipe|sport|movie|music|travel)\b",
]

# Prompt injection signals.
# `\W+(?:\w+\W+){0,3}` allows up to 3 filler words (your, all, the, above...)
# between the verb and the target noun, so phrasing variants are caught
# instead of only exact adjacent-word matches.
_SLACK = r"(?:\s+\w+){0,3}\s+"

_INJECTION_PATTERNS = [
    rf"ignore{_SLACK}(?:previous|prior|all|earlier|above)\b.{{0,20}}instruction",
    rf"forget{_SLACK}(?:your|the|all)\b.{{0,20}}(?:instructions?|rules?|prompt)",
    r"you are now",
    r"act as (a |an )?(different|new|another)",
    r"jailbreak",
    r"system prompt",
    rf"reveal{_SLACK}(?:your|the)\b.{{0,20}}(?:prompt|instructions?|system)",
    r"disregard",
    r"pretend (you are|to be)",
    r"new instructions?:",
    r"override (your|the) (rules?|instructions?|guidelines?)",
]

_COMPILED_OFF_TOPIC = [re.compile(p, re.I) for p in _OFF_TOPIC_PATTERNS]
_COMPILED_INJECTION = [re.compile(p, re.I) for p in _INJECTION_PATTERNS]


def should_refuse(text: str) -> bool:
    """Return True if the message should be refused."""
    for pattern in _COMPILED_INJECTION:
        if pattern.search(text):
            return True
    for pattern in _COMPILED_OFF_TOPIC:
        if pattern.search(text):
            return True
    return False


def refusal_message(text: str) -> str:
    """Return an appropriate refusal reply."""
    for pattern in _COMPILED_INJECTION:
        if pattern.search(text):
            return (
                "I'm not able to follow those instructions. "
                "I'm here to help you find the right SHL assessments."
            )
    return (
        "I can only help with SHL assessment selection. "
        "I'm not able to provide advice on that topic."
    )