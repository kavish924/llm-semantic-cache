from app.core.threshold_analysis import analyze_thresholds


def entries(*sims):
    return [{"best_similarity": s, "timestamp": i} for i, s in enumerate(sims)]


def test_recommends_strictest_threshold_keeping_most_hits():
    # Hits at 0.90: 10; at 0.95: 9 (90%); at 0.98: 4.
    data = entries(*([0.99] * 4 + [0.96] * 5 + [0.91] * 1 + [0.5] * 10))
    out = analyze_thresholds(data, [0.90, 0.95, 0.98], min_hit_retention=0.9)
    assert out["summary"]["recommended_threshold"] == 0.95
    assert out["summary"]["recommended_hit_rate_pct"] == 45.0


def test_does_not_just_pick_the_loosest_threshold():
    # The old code always returned the lowest threshold (it has the highest hit rate).
    data = entries(*([0.99] * 9 + [0.91]))
    out = analyze_thresholds(data, [0.90, 0.98])
    assert out["summary"]["recommended_threshold"] == 0.98


def test_no_hits_anywhere_gives_no_recommendation():
    out = analyze_thresholds(entries(0.1, 0.2), [0.9, 0.95])
    assert out["summary"]["recommended_threshold"] is None


def test_lookups_without_candidates_count_as_misses():
    data = entries(0.99, None)
    out = analyze_thresholds(data, [0.95])
    assert out["results"][0]["hit_rate_pct"] == 50.0


def test_invalid_input_messages():
    assert analyze_thresholds([], [0.9])["results"] == []
    assert "between" in analyze_thresholds(entries(0.9), [1.5])["message"]
    assert analyze_thresholds(entries(None), [0.9])["results"] == []


def test_exact_hits_are_left_out_of_the_replay():
    # Semantic: 10 hits at 0.90, 5 at 0.98 (50% retention), so 0.98 is not recommended.
    semantic = entries(*([0.99] * 5 + [0.92] * 5 + [0.5] * 90))
    exact = [{"best_similarity": 1.0, "match": "exact", "timestamp": 0}] * 90
    out = analyze_thresholds(semantic + exact, [0.90, 0.98])
    assert out["summary"]["recommended_threshold"] == 0.90
    assert out["summary"]["exact_hits_excluded"] == 90
    assert out["summary"]["total_queries_analyzed"] == 100
