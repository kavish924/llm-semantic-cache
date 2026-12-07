"""Replay logged similarity scores against candidate thresholds.

Kept free of Redis and settings so it can be tested on its own.

A lower threshold can only give the same or more hits, so "the threshold with the
highest hit rate" is always the loosest one tested, which says nothing useful (it
is also the one most likely to serve wrong answers). Instead the recommendation is
the strictest threshold that still keeps `min_hit_retention` of the hits the
loosest threshold would get: past that point, loosening buys few extra hits for
more risk of false matches.
"""


def analyze_thresholds(entries: list[dict], thresholds: list[float], min_hit_retention: float = 0.9) -> dict:
    thresholds = sorted({t for t in thresholds if 0.0 <= t <= 1.0})
    if not thresholds:
        return {"message": "Thresholds must be between 0.0 and 1.0", "results": []}

    # Exact-prompt hits never went through the vector search, so they would count as
    # hits at every threshold and pull the recommendation towards the strictest one.
    exact_hits = sum(1 for e in entries if e.get("match") == "exact")
    entries = [e for e in entries if e.get("match") != "exact"]

    if not entries:
        return {"message": "No logged queries yet. Generate some traffic first.", "results": []}

    similarities = [e["best_similarity"] for e in entries if e.get("best_similarity") is not None]
    if not similarities:
        return {"message": "No similarity scores have been logged yet.", "results": []}

    # Lookups that found no candidate at all would miss at every threshold.
    total_queries = len(entries)
    hits_at = {t: sum(1 for s in similarities if s >= t) for t in thresholds}

    results = [
        {
            "threshold": t,
            "hit_rate_pct": round(hits_at[t] * 100 / total_queries, 2),
            "would_hit_count": hits_at[t],
            "would_miss_count": total_queries - hits_at[t],
            "total_queries": total_queries,
        }
        for t in thresholds
    ]

    loosest_hits = hits_at[thresholds[0]]
    recommended = None
    if loosest_hits:
        # Strictest first: the first one that keeps enough of the available hits.
        for t in reversed(thresholds):
            if hits_at[t] / loosest_hits >= min_hit_retention:
                recommended = t
                break

    timestamps = [e["timestamp"] for e in entries if "timestamp" in e]

    return {
        "summary": {
            "total_queries_analyzed": total_queries,
            "exact_hits_excluded": exact_hits,
            "logged_similarity_scores": len(similarities),
            "average_similarity": round(sum(similarities) / len(similarities), 4),
            "minimum_similarity": round(min(similarities), 4),
            "maximum_similarity": round(max(similarities), 4),
            "recommended_threshold": recommended,
            "recommended_hit_rate_pct": (
                round(hits_at[recommended] * 100 / total_queries, 2) if recommended is not None else None
            ),
            "recommendation_rule": (
                f"strictest threshold keeping >= {round(min_hit_retention * 100)}% of the hits "
                f"at the loosest tested threshold ({thresholds[0]})"
            ),
            "log_size": len(entries),
            "analysis_start_timestamp": min(timestamps) if timestamps else None,
            "analysis_end_timestamp": max(timestamps) if timestamps else None,
        },
        "results": results,
        "note": (
            "Hit rate is calculated from historical similarity scores only. "
            "Choosing the best production threshold also requires evaluating "
            "response correctness using human review, automated evaluation, "
            "or user feedback."
        ),
    }
