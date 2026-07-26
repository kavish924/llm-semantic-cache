"""
Phase 3.1 — Smart TTL Classifier.

Classifies prompts into cache TTL tiers.

Returns:
    ("long", ttl_seconds)
    ("medium", ttl_seconds)
    ("short", ttl_seconds)
    ("none", 0)
"""

import re

from app.config import settings


# -------------------------
# Time-sensitive patterns
# -------------------------

TIME_PATTERNS = [
    r"\btoday\b",
    r"\byesterday\b",
    r"\btomorrow\b",
    r"\bcurrent\b",
    r"\blatest\b",
    r"\brecent\b",
    r"\bnews\b",
    r"\bweather\b",
    r"\bstock\b",
    r"\bprice\b",
    r"\blive\b",
    r"\bthis week\b",
    r"\bthis month\b",
]


# -------------------------
# Creative prompts
# -------------------------

CREATIVE_PATTERNS = [
    r"\bwrite\b",
    r"\bpoem\b",
    r"\bstory\b",
    r"\bessay\b",
    r"\blyrics\b",
    r"\bnovel\b",
    r"\bcreative\b",
    r"\broleplay\b",
]


# -------------------------
# Programming
# -------------------------

CODE_PATTERNS = [
    r"\bpython\b",
    r"\bjava\b",
    r"\bc\+\+\b",
    r"\bjavascript\b",
    r"\bbug\b",
    r"\berror\b",
    r"\bexception\b",
    r"\balgorithm\b",
    r"\bleetcode\b",
]


def _matches(prompt: str, patterns: list[str]) -> bool:
    return any(
        re.search(pattern, prompt)
        for pattern in patterns
    )


def classify_ttl(prompt: str) -> tuple[str, int]:
    """
    Returns:

    ("long", seconds)
    ("medium", seconds)
    ("short", seconds)
    ("none", 0)
    """

    prompt = prompt.lower().strip()

    # --------------------------------
    # Creative content
    # --------------------------------
    if _matches(prompt, CREATIVE_PATTERNS):
        return "none", 0

    # --------------------------------
    # Time-sensitive
    # --------------------------------
    if _matches(prompt, TIME_PATTERNS):
        return "short", settings.short_ttl_seconds

    # --------------------------------
    # Programming / technical
    # --------------------------------
    if _matches(prompt, CODE_PATTERNS):
        return "medium", settings.medium_ttl_seconds

    # --------------------------------
    # Stable knowledge
    # --------------------------------
    return "long", settings.long_ttl_seconds