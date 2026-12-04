import os

# Settings require a Gemini key at import time; unit tests never call Gemini.
os.environ.setdefault("GEMINI_API_KEY", "test-key")

# Integration tests (tests/test_redis_integration.py) run only when this is set,
# e.g. TEST_REDIS_URL=redis://localhost:6380. They write to and clear that Redis,
# so point it at a throwaway instance, never a real cache.
if os.environ.get("TEST_REDIS_URL"):
    os.environ["REDIS_URL"] = os.environ["TEST_REDIS_URL"]
