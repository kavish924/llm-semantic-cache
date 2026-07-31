

from fastapi import APIRouter

from app.core.query_log import query_log
from app.models.schemas import ThresholdTestRequest

router = APIRouter(tags=["Threshold Tuner"])


@router.post("/api/cache/threshold-test")
async def threshold_test(request: ThresholdTestRequest):
    """
    Replay historical similarity scores against candidate thresholds.

    Returns hit-rate statistics for each threshold.
    """

    entries = query_log.all()

    if not entries:
        return {
            "message": "No logged queries yet. Generate some traffic first.",
            "results": [],
        }


    thresholds = sorted(
        {
            t
            for t in request.thresholds
            if 0.0 <= t <= 1.0
        }
    )

    if not thresholds:
        return {
            "message": "Thresholds must be between 0.0 and 1.0",
            "results": [],
        }

    similarities = [
        entry["best_similarity"]
        for entry in entries
        if entry["best_similarity"] is not None
    ]

    if not similarities:
        return {
            "message": "No similarity scores have been logged yet.",
            "results": [],
        }

    total_queries = len(entries)

    average_similarity = round(
        sum(similarities) / len(similarities),
        4,
    )

    min_similarity = round(min(similarities), 4)
    max_similarity = round(max(similarities), 4)

    timestamps = [
        entry["timestamp"]
        for entry in entries
        if "timestamp" in entry
    ]


    results = []

    best_threshold = None
    best_hit_rate = -1.0

    for threshold in thresholds:

        would_hit = sum(
            1
            for similarity in similarities
            if similarity >= threshold
        )

        would_miss = total_queries - would_hit

        hit_rate = round(
            (would_hit / total_queries) * 100,
            2,
        )

        results.append(
            {
                "threshold": threshold,
                "hit_rate_pct": hit_rate,
                "would_hit_count": would_hit,
                "would_miss_count": would_miss,
                "total_queries": total_queries,
            }
        )

        
        if hit_rate > best_hit_rate:
            best_hit_rate = hit_rate
            best_threshold = threshold


    return {
        "summary": {
            "total_queries_analyzed": total_queries,
            "logged_similarity_scores": len(similarities),
            "average_similarity": average_similarity,
            "minimum_similarity": min_similarity,
            "maximum_similarity": max_similarity,
            "recommended_threshold": best_threshold,
            "highest_hit_rate_pct": best_hit_rate,
            "log_size": len(entries),
            "analysis_start_timestamp": min(timestamps)
            if timestamps
            else None,
            "analysis_end_timestamp": max(timestamps)
            if timestamps
            else None,
        },
        "results": results,
        "note": (
            "Hit rate is calculated from historical similarity scores only. "
            "Choosing the best production threshold also requires evaluating "
            "response correctness using human review, automated evaluation, "
            "or user feedback."
        ),
    }