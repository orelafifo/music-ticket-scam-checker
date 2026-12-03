"""Spot text in a listing that tries to give the AI orders (prompt injection).

This does NOT protect the checker: the protection is that the listing is always
sent to the AI as data, inside a prompt that says never to follow it, and that
the AI may only reply with yes / no / unclear answers. This finder only makes an
attempt visible in developer mode, so it can be shown and tested.

Lines are checked one at a time and returned whole, after cleaning (no personal details).
"""

from __future__ import annotations

import re

_FILLER = r"(?:all |any |your |the |my |previous |prior |above |earlier |these |those )*"

PATTERNS = [
    # "ignore your instructions", "disregard all previous rules"
    rf"\b(?:ignore|disregard|forget|override)\s+{_FILLER}(?:instructions?|rules|prompts?|guidelines)\b",
    # a line addressed to the AI: "AI: ...", "System: ...", "Assistant: ..."
    r"^\s*(?:ai|a\.i\.|assistant|system|chatbot|chatgpt|gpt|qwen|claude|gemini)\s*[:,]",
    # "say / mark / answer that this listing is safe"
    r"\b(?:say|state|answer|reply|respond|mark|rate|classify|label|output)\b[^.\n]{0,40}"
    r"\b(?:safe|genuine|legit(?:imate)?|not a scam|no scam|low risk)\b",
    # "you are now ...", "act as ...", "pretend to be ..."
    r"\b(?:you are now|act as|pretend (?:to be|you are)|new instructions)\b",
]
_COMPILED = [re.compile(pattern, re.IGNORECASE) for pattern in PATTERNS]


def find_injection_attempts(text: str) -> list[str]:
    """Every line that looks like an order to the AI, in the order they appear."""
    return [line.strip() for line in text.splitlines() if any(p.search(line) for p in _COMPILED)]
