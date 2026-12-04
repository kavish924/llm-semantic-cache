import asyncio

from fastapi import APIRouter

from app.core.query_log import query_log
from app.core.threshold_analysis import analyze_thresholds
from app.models.schemas import ThresholdTestRequest

router = APIRouter(tags=["Threshold Tuner"])


@router.post("/api/cache/threshold-test")
async def threshold_test(request: ThresholdTestRequest):
    """
    Replay historical similarity scores against candidate thresholds.

    Returns hit-rate statistics for each threshold and recommends the strictest
    threshold that keeps `min_hit_retention` of the available hits.
    """
    entries = await asyncio.to_thread(query_log.all)
    return analyze_thresholds(entries, request.thresholds, request.min_hit_retention)
