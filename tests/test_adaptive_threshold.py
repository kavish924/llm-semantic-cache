from app.core.adaptive_threshold import AdaptiveThreshold
from app.config import settings


class _FakeRedis:
    """Minimal stand-in so this test doesn't require a running Redis."""
    def __init__(self):
        self.store = {}

    def hget(self, key, field):
        return self.store.get((key, field))

    def hset(self, key, field, value):
        self.store[(key, field)] = value


def _fresh_adaptive():
    at = AdaptiveThreshold.__new__(AdaptiveThreshold)
    at.client = _FakeRedis()
    return at


def test_classification_prompt_gets_lower_threshold():
    at = _fresh_adaptive()
    t = at.suggest_threshold("Classify this sentiment: I love it", namespace="ns1")
    assert t == settings.classification_threshold


def test_creative_prompt_gets_higher_threshold():
    at = _fresh_adaptive()
    t = at.suggest_threshold("Write a short poem about the sea", namespace="ns1")
    assert t == settings.creative_threshold


def test_generic_prompt_gets_default_threshold():
    at = _fresh_adaptive()
    t = at.suggest_threshold("What is the capital of Spain?", namespace="ns1")
    assert t == settings.similarity_threshold


def test_learn_from_feedback_raises_threshold_on_wrong_hit():
    at = _fresh_adaptive()
    at.learn_from_feedback("ns1", was_correct=False, current_threshold=0.95)
    new_val = float(at.client.hget("cache:threshold_overrides", "ns1"))
    assert new_val > 0.95
