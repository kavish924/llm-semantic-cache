from app.config import settings
from app.core.adaptive_threshold import AdaptiveThreshold

# These tests used to target an older API (suggest_threshold, Redis-backed feedback)
# that no longer exists; they now cover the current threshold() rules.

at = AdaptiveThreshold()


def test_creative_prompt_skips_cache():
    assert at.threshold("Write a short poem about the sea") is None


def test_time_sensitive_prompt_needs_near_exact_match():
    assert at.threshold("What's the weather like today?") == 0.99


def test_code_prompt_gets_stricter_threshold():
    assert at.threshold("How do I fix this Python exception?") == 0.90


def test_generic_prompt_gets_default_threshold():
    assert at.threshold("What is the capital of Spain?") == settings.similarity_threshold


def test_creative_wins_over_time_sensitive():
    assert at.threshold("Write a story about today's news") is None
