"""Runs the real cache engine and /api/chat against Redis Stack, with Gemini faked.

Skipped unless TEST_REDIS_URL is set (see conftest.py). It clears that Redis.

    docker run -d --name semcache-test-redis -p 6380:6379 redis/redis-stack-server:latest
    TEST_REDIS_URL=redis://localhost:6380 pytest tests/test_redis_integration.py
"""

import asyncio
import json
import os
import time

import numpy as np
import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_REDIS_URL"), reason="TEST_REDIS_URL not set")

if os.environ.get("TEST_REDIS_URL"):
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.core.query_log import QUERY_LOG_KEY
    from app.core.similarity import similarity_engine as engine

DIM = 3072


def run(coro):
    return asyncio.run(coro)


def unit(seed: int) -> np.ndarray:
    v = np.random.default_rng(seed).normal(size=DIM).astype(np.float32)
    return v / np.linalg.norm(v)


def near(v: np.ndarray, noise: float, seed: int = 99) -> np.ndarray:
    w = v + noise * np.random.default_rng(seed).normal(size=DIM).astype(np.float32) / np.sqrt(DIM)
    return w / np.linalg.norm(w)


def store(vec, ns="ns1", model="m1", ttl=3600, text="answer"):
    return run(engine.store(embedding=vec, namespace=ns, prompt_text="q", response_text=text,
                            model=model, ttl_tier="long", ttl_seconds=ttl))


@pytest.fixture(autouse=True)
def clean():
    run(engine.invalidate_all())
    engine.client.delete(QUERY_LOG_KEY)
    yield
    run(engine.invalidate_all())


def test_store_sets_redis_ttl_and_lookup_hits_with_key():
    v = unit(1)
    key = store(v, ttl=600)
    assert 0 < engine.client.ttl(key) <= 600

    result = run(engine.lookup(v, "ns1", 0.9))
    assert result["hit"]["id"] == key
    assert result["hit"]["similarity"] > 0.999


def test_hit_count_increments():
    key = store(unit(2))
    run(engine.increment_hit_count(key))
    run(engine.increment_hit_count(key))
    assert int(engine.client.hget(key, "hit_count")) == 2


def test_hit_count_does_not_recreate_an_expired_entry():
    key = store(unit(12))
    engine.client.delete(key)  # as if its TTL fired between the search and the increment
    assert run(engine.increment_hit_count(key)) is None
    assert not engine.client.exists(key)
    assert run(engine.count_entries()) == 0


def test_invalidations_work_across_batches(monkeypatch):
    import app.core.similarity as similarity

    monkeypatch.setattr(similarity, "BATCH_SIZE", 2)
    for i in range(5):
        store(unit(20 + i), model="m1" if i % 2 == 0 else "m2")
    engine.client.lpush(QUERY_LOG_KEY, "{}")

    assert run(engine.invalidate_by_model("m1")) == 3
    assert run(engine.count_entries()) == 2
    assert run(engine.invalidate_all()) == 2
    assert engine.client.llen(QUERY_LOG_KEY) == 1


def test_index_vector_dim_parses_ft_info():
    from app.core.similarity import index_vector_dim

    info = {"attributes": [
        ["identifier", "namespace", "attribute", "namespace", "type", "TAG"],
        [b"identifier", b"embedding", b"attribute", b"embedding", b"type", b"VECTOR", b"DIM", 768],
    ]}
    assert index_vector_dim(info) == 768
    assert index_vector_dim({"attributes": []}) is None
    assert index_vector_dim(engine.index.info()) == DIM


def test_startup_refuses_an_index_with_other_dimensions(monkeypatch):
    monkeypatch.setattr(engine.index.schema.fields["embedding"].attrs, "dims", 768)
    with pytest.raises(RuntimeError, match="3072-dimension vectors"):
        engine._check_vector_dim()


def test_streaming_miss_is_sent_and_cached(monkeypatch):
    from app.api import chat as chat_module
    from app.main import app

    vec = unit(30)

    async def fake_embed(text):
        return vec

    class Chunk:
        def __init__(self, text):
            self.text = text

    async def chunks():
        for part in ["Hel", "lo"]:
            await asyncio.sleep(0)
            yield Chunk(part)

    class FakeAioModels:
        async def generate_content_stream(self, model, contents):
            return chunks()

    class FakeClient:
        class aio:
            models = FakeAioModels()

    monkeypatch.setattr(chat_module.embedding_client, "embed", fake_embed)
    monkeypatch.setattr(chat_module.ollama_client, "client", FakeClient())

    body = {"model": "gemini", "stream": True,
            "messages": [{"role": "user", "content": "Say hello"}]}
    with TestClient(app).stream("POST", "/api/chat", json=body) as response:
        lines = [line for line in response.iter_lines() if line]

    import json
    parts = [json.loads(line) for line in lines]
    assert "".join(p.get("message", {}).get("content", "") for p in parts) == "Hello"
    assert parts[-1] == {"done": True}
    assert run(engine.count_entries()) == 1


def _fake_gemini(monkeypatch, vec, answer="Paris", delay=0.0):
    """Fake the embedding and generation calls; returns call counters."""
    from app.api import chat as chat_module

    calls = {"embed": 0, "llm": 0}

    async def fake_embed(text):
        calls["embed"] += 1
        return vec

    async def fake_complete(request):
        calls["llm"] += 1
        await asyncio.sleep(delay)
        return {"message": {"role": "assistant", "content": answer}, "done": True}

    monkeypatch.setattr(chat_module.embedding_client, "embed", fake_embed)
    monkeypatch.setattr(chat_module.ollama_client, "chat_complete", fake_complete)
    return calls


def _body(text, **extra):
    return {"model": "gemini", "messages": [{"role": "user", "content": text}], **extra}


def test_exact_repeat_skips_the_embedding_call(monkeypatch):
    from app.main import app

    calls = _fake_gemini(monkeypatch, unit(40))
    client = TestClient(app)

    first = client.post("/api/chat", json=_body("What is the capital of France?")).json()
    second = client.post("/api/chat", json=_body("  What is the  capital of France? ")).json()

    assert first["cache_status"] == "miss"
    assert second["cache_status"] == "hit" and second["similarity_score"] == 1.0
    assert second["message"]["content"] == "Paris"
    assert calls == {"embed": 1, "llm": 1}
    key = next(iter(engine._entry_keys()))
    assert int(engine.client.hget(key, "hit_count")) == 1

    # A different case is not an exact match; it goes through the embedding instead.
    client.post("/api/chat", json=_body("what is the capital of FRANCE?"))
    assert calls["embed"] == 2

    logged = [json.loads(e) for e in engine.client.lrange(QUERY_LOG_KEY, 0, -1)]
    assert sorted(e["match"] for e in logged) == ["exact", "semantic", "semantic"]


def test_streaming_hits_are_sent_as_ndjson(monkeypatch):
    from app.main import app

    _fake_gemini(monkeypatch, unit(45))
    client = TestClient(app)
    client.post("/api/chat", json=_body("What is the capital of France?"))  # cache it

    with client.stream("POST", "/api/chat", json=_body("What is the capital of France?", stream=True)) as r:
        assert r.headers["content-type"].startswith("application/x-ndjson")
        lines = [json.loads(line) for line in r.iter_lines() if line]
    assert lines[0]["message"]["content"] == "Paris" and lines[0]["done"] is False
    assert lines[-1]["done"] is True and lines[-1]["cache_status"] == "hit"


def test_stalled_stream_ends_with_an_error(monkeypatch):
    from app.api import chat as chat_module
    from app.main import app

    async def fake_embed(text):
        return unit(46)

    class Chunk:
        text = "partial"

    async def stalls():
        yield Chunk()
        await asyncio.sleep(10)  # never sends the rest
        yield Chunk()

    class FakeAioModels:
        async def generate_content_stream(self, model, contents):
            return stalls()

    class FakeClient:
        class aio:
            models = FakeAioModels()

    monkeypatch.setattr(settings, "request_timeout_seconds", 0.2)
    monkeypatch.setattr(chat_module.embedding_client, "embed", fake_embed)
    monkeypatch.setattr(chat_module.ollama_client, "client", FakeClient())

    start = time.time()
    with TestClient(app).stream("POST", "/api/chat", json=_body("Say hello", stream=True)) as r:
        lines = [json.loads(line) for line in r.iter_lines() if line]
    assert time.time() - start < 5
    assert lines[0]["message"]["content"] == "partial"
    assert lines[-1] == {"error": "Streaming interrupted", "done": True}
    assert run(engine.count_entries()) == 0  # an incomplete answer is not cached


def test_followers_of_an_uncached_answer_are_misses(monkeypatch):
    import httpx

    from app.main import app

    calls = _fake_gemini(monkeypatch, unit(47), answer="", delay=0.3)  # e.g. a blocked reply

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            responses = await asyncio.gather(*(
                client.post("/api/chat", json=_body("What is the capital of France?")) for _ in range(3)
            ))
        return [r.json() for r in responses]

    results = run(scenario())
    assert [r["cache_status"] for r in results] == ["miss"] * 3
    assert all(r["similarity_score"] is None for r in results)
    assert calls["llm"] == 1


def test_multi_turn_requests_do_not_share_answers(monkeypatch):
    from app.main import app

    calls = _fake_gemini(monkeypatch, unit(48))
    client = TestClient(app)

    def ask(city):
        return client.post("/api/chat", json={"model": "gemini", "messages": [
            {"role": "user", "content": f"Tell me about {city}"},
            {"role": "assistant", "content": f"{city} is a city."},
            {"role": "user", "content": "What is its population?"},
        ]}).json()

    assert ask("Paris")["cache_status"] == "miss"
    assert ask("Tokyo")["cache_status"] == "miss"
    assert ask("Paris")["cache_status"] == "hit"
    assert calls["llm"] == 2


def test_exact_pointer_to_an_invalidated_entry_is_ignored(monkeypatch):
    from app.main import app

    calls = _fake_gemini(monkeypatch, unit(41))
    client = TestClient(app)
    client.post("/api/chat", json=_body("What is the capital of France?"))
    run(engine.invalidate_by_model("gemini"))  # leaves the pointer behind

    again = client.post("/api/chat", json=_body("What is the capital of France?")).json()
    assert again["cache_status"] == "miss"
    assert calls == {"embed": 2, "llm": 2}


def test_invalidate_all_removes_exact_pointers():
    store(unit(42))
    assert list(engine.client.scan_iter(match="exact:*"))
    run(engine.invalidate_all())
    assert not list(engine.client.scan_iter(match="exact:*"))


def test_identical_concurrent_requests_make_one_gemini_call(monkeypatch):
    import httpx

    from app.main import app

    calls = _fake_gemini(monkeypatch, unit(43), delay=0.3)

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            responses = await asyncio.gather(*(
                client.post("/api/chat", json=_body("What is the capital of France?")) for _ in range(5)
            ))
        return [r.json() for r in responses]

    results = run(scenario())
    statuses = sorted(r["cache_status"] for r in results)
    assert statuses == ["hit", "hit", "hit", "hit", "miss"]
    assert all(r["message"]["content"] == "Paris" for r in results)
    assert calls["llm"] == 1 and calls["embed"] == 1
    assert run(engine.count_entries()) == 1


def test_real_client_classes_use_the_async_gemini_api(monkeypatch):
    from app.api import chat as chat_module
    from app.main import app

    vec = unit(44)

    class Embeddings:
        def __init__(self, values):
            self.embeddings = [type("E", (), {"values": values})()]

    class Response:
        text = "Async answer"

    class AioModels:
        async def embed_content(self, model, contents):
            return Embeddings(vec.tolist())

        async def generate_content(self, model, contents):
            return Response()

    class FakeClient:
        class aio:
            models = AioModels()

        class models:  # the sync API must no longer be used
            @staticmethod
            def embed_content(**kwargs):
                raise AssertionError("sync embed_content called")

            @staticmethod
            def generate_content(**kwargs):
                raise AssertionError("sync generate_content called")

    monkeypatch.setattr(chat_module.embedding_client, "client", FakeClient())
    monkeypatch.setattr(chat_module.ollama_client, "client", FakeClient())

    out = TestClient(app).post("/api/chat", json=_body("Explain photosynthesis")).json()
    assert out["cache_status"] == "miss" and out["message"]["content"] == "Async answer"


def test_expired_entry_does_not_hide_a_valid_one():
    v = unit(3)
    # An exact-match entry that is past its expires_at but still in Redis...
    engine.index.load([{
        "namespace": "ns1", "prompt_text": "q", "response_text": "stale", "model": "m1",
        "ttl_tier": "long", "created_at": time.time() - 100, "expires_at": time.time() - 10,
        "hit_count": 0, "prompt_tokens": 0, "completion_tokens": 0, "finish_reason": "stop",
        "embedding": v.tobytes(),
    }], keys=["cache:ns1:stale"])
    # ...and a slightly less similar entry that is still valid.
    store(near(v, 0.3), text="fresh")

    result = run(engine.lookup(v, "ns1", 0.9))
    assert result["hit"] is not None
    assert result["hit"]["response_text"] == "fresh"


def test_namespaces_are_isolated():
    v = unit(4)
    store(v, ns="other")
    assert run(engine.lookup(v, "ns1", 0.9))["hit"] is None


def test_invalidate_by_model_ignores_log_lists_and_keeps_them():
    store(unit(5), model="m1")
    store(unit(6), model="m2")
    engine.client.lpush(QUERY_LOG_KEY, "{}")  # used to raise WRONGTYPE on hget

    assert run(engine.invalidate_by_model("m1")) == 1
    assert run(engine.count_entries()) == 1
    assert engine.client.llen(QUERY_LOG_KEY) == 1


def test_invalidate_namespace_does_not_touch_namespace_sharing_its_prefix():
    store(unit(7), ns="abc")
    store(unit(8), ns="abcd")
    assert run(engine.invalidate_by_namespace("abc")) == 1
    assert run(engine.count_entries()) == 1


def test_index_is_not_rebuilt_on_restart():
    from app.core.similarity import SimilarityEngine

    store(unit(9))
    SimilarityEngine()  # simulates an app restart
    assert run(engine.count_entries()) == 1


def test_admin_key_protects_delete_endpoints(monkeypatch):
    from app.main import app

    client = TestClient(app)
    store(unit(11))

    # Unset: open, as before.
    monkeypatch.setattr(settings, "admin_api_key", None)
    assert client.delete("/api/cache/prefix/nothing-matches").status_code == 200

    monkeypatch.setattr(settings, "admin_api_key", "s3cret")
    assert client.delete("/api/cache/all").status_code == 401
    assert client.delete("/api/cache/all", headers={"X-Admin-Key": "wrong"}).status_code == 401
    assert run(engine.count_entries()) == 1
    ok = client.delete("/api/cache/all", headers={"X-Admin-Key": "s3cret"})
    assert ok.status_code == 200 and ok.json()["deleted"] == 1

    # Read-only endpoints stay open.
    assert client.get("/api/cache/stats").status_code == 200


def test_chat_miss_then_hit(monkeypatch):
    from app.api import chat as chat_module
    from app.main import app

    vec = unit(10)
    calls = {"llm": 0}

    async def fake_embed(text):
        return vec

    async def fake_complete(request):
        calls["llm"] += 1
        return {"message": {"role": "assistant", "content": "Paris"}, "done": True}

    monkeypatch.setattr(chat_module.embedding_client, "embed", fake_embed)
    monkeypatch.setattr(chat_module.ollama_client, "chat_complete", fake_complete)

    client = TestClient(app)
    body = {"model": "gemini", "messages": [{"role": "user", "content": "What is the capital of France?"}]}

    first = client.post("/api/chat", json=body).json()
    second = client.post("/api/chat", json=body).json()

    assert first["cache_status"] == "miss" and first["model"] == "gemini"
    assert second["cache_status"] == "hit" and second["message"]["content"] == "Paris"
    assert second["model"] == "gemini"
    assert first["namespace"] and first["namespace"] == second["namespace"]
    assert calls["llm"] == 1

    key = next(iter(engine._entry_keys()))
    assert int(engine.client.hget(key, "hit_count")) == 1

    stats = client.get("/api/cache/stats").json()
    assert stats["cache_entries"] == 1  # the query log list is not counted
    # Counters are process-wide, so other tests may have added to them.
    assert stats["hits"] >= 1 and stats["misses"] >= 1 and stats["requests"] >= 2
    assert stats["hit_rate_pct"] is not None

    metrics = client.get("/metrics").text
    assert 'cache_threshold_selected_total{threshold="0.85"}' in metrics or settings.similarity_threshold != 0.85
