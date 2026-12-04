import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "load_test"))

from generate_queries import BASE_TOPICS, UNIQUE_QUESTIONS, generate_queries  # noqa: E402
from run_load_test import summarize  # noqa: E402


def test_mix_and_uniqueness():
    qs = generate_queries(total=100, repeat_ratio=0.6, seed=1)
    unique = [q.text for q in qs if q.kind == "unique"]
    assert len(qs) == 100 and len(unique) == 40
    assert len(set(unique)) == 40  # each one-off question asked once
    base_texts = {b for b, ps in BASE_TOPICS} | {p for _, ps in BASE_TOPICS for p in ps}
    assert not set(unique) & base_texts


def test_seed_is_reproducible():
    assert generate_queries(seed=7) == generate_queries(seed=7)


def test_too_many_unique_queries_is_an_error():
    with pytest.raises(ValueError):
        generate_queries(total=len(UNIQUE_QUESTIONS) * 2, repeat_ratio=0.1)


def row(i, kind, topic, status, code=200, lat=1.0):
    return {"index": i, "kind": kind, "topic": topic, "cache_status": status,
            "status_code": code, "latency_seconds": lat}


def test_summary_separates_outcomes():
    results = [
        row(0, "repeat", "A", "miss", lat=5),
        row(1, "repeat", "A", "hit", lat=0.2),
        row(2, "repeat", "A", "miss", lat=5),     # re-ask that missed
        row(3, "unique", "B", "miss", lat=4),
        row(4, "unique", "C", "hit", lat=0.1),    # false hit
        row(5, "repeat", "P", "bypass", lat=3),
        row(6, "unique", "D", "error", code=429),
    ]
    s = summarize(results)
    assert (s["hits"], s["misses"], s["bypasses"], s["errors"]) == (2, 3, 1, 1)
    assert s["errors_by_status"] == {"429": 1}
    assert s["hit_rate_pct"] == 40.0                 # 2 of 5 cacheable
    assert s["repeat_hit_rate_pct"] == 50.0          # 1 of 2 re-asks
    assert s["false_hits_on_unique_queries"] == 1
    assert s["latency_seconds"]["bypass"]["count"] == 1
