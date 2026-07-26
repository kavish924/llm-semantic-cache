
import asyncio
import csv
import json
from pathlib import Path
import statistics
import time

import httpx

from generate_queries import generate_queries


PROXY_URL = "http://localhost:8001/api/chat"

MODEL = "llama3.2:latest"

TOTAL_REQUESTS = 1

REPEAT_RATIO = 0.60

CONCURRENCY = 1

REQUEST_TIMEOUT = 120.0

RESULTS_DIR = Path(__file__).parent / "results"

METRICS_ENDPOINT = "http://localhost:8001/metrics"

COST_PER_API_CALL = 0.002

async def send_query(client: httpx.AsyncClient, query: str, index: int):

    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "user",
                "content": query
            }
        ],
        "stream": False,
    }

    start = time.perf_counter()

    try:

        response = await client.post(
            PROXY_URL,
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )

        elapsed = time.perf_counter() - start

        response.raise_for_status()

        data = response.json()

        return {
            "index": index,
            "query": query,
            "status_code": response.status_code,
            "cache_status": data.get("cache_status", "error"),
            "similarity_score": data.get("similarity_score"),
            "latency_seconds": elapsed,
            "timestamp": time.time(),
        }

    except Exception as e:

        elapsed = time.perf_counter() - start

        return {
            "index": index,
            "query": query,
            "status_code": None,
            "cache_status": "error",
            "similarity_score": None,
            "latency_seconds": elapsed,
            "timestamp": time.time(),
            "error": str(e),
        }


async def run_load_test(queries: list[str]):
    semaphore = asyncio.Semaphore(CONCURRENCY)
    results = []

    async def bound_send(client, query, idx):
        async with semaphore:
            return await send_query(client, query, idx)

    async with httpx.AsyncClient() as client:
        tasks = [bound_send(client, q, i) for i, q in enumerate(queries)]
        for coro in asyncio.as_completed(tasks):
            result = await coro
            results.append(result)
            if len(results) % 100 == 0:
                print(f"  ...{len(results)}/{len(queries)} requests completed")

    return results


def summarize(results: list[dict]):
    results.sort(key=lambda r: r["index"])

    total = len(results)
    hits = [r for r in results if r["cache_status"] == "hit"]
    misses = [r for r in results if r["cache_status"] == "miss"]
    errors = [r for r in results if r["cache_status"] == "error"]

    hit_rate = 100 * len(hits) / total if total else 0

    hit_latencies = sorted(r["latency_seconds"] for r in hits)
    miss_latencies = sorted(r["latency_seconds"] for r in misses)

    def pct(data, p):
        if not data:
            return None
        idx = min(int(len(data) * p), len(data) - 1)
        return round(data[idx], 4)

    avg_miss = statistics.mean(miss_latencies) if miss_latencies else 0
    avg_hit = statistics.mean(hit_latencies) if hit_latencies else 0
    estimated_time_saved = len(hits) * (avg_miss - avg_hit) if hits and misses else 0

    # Hit rate convergence over time: hit rate in successive 200-request windows
    window = 200
    convergence = []
    for i in range(0, total, window):
        chunk = results[i:i + window]
        chunk_hits = sum(1 for r in chunk if r["cache_status"] == "hit")
        convergence.append({
            "window_start": i,
            "window_end": min(i + window, total),
            "hit_rate_pct": round(100 * chunk_hits / len(chunk), 2),
        })

    summary = {
        "total_requests": total,
        "hits": len(hits),
        "misses": len(misses),
        "errors": len(errors),
        "overall_hit_rate_pct": round(hit_rate, 2),
        "latency": {
            "hit_p50": pct(hit_latencies, 0.50),
            "hit_p95": pct(hit_latencies, 0.95),
            "hit_p99": pct(hit_latencies, 0.99),
            "miss_p50": pct(miss_latencies, 0.50),
            "miss_p95": pct(miss_latencies, 0.95),
            "miss_p99": pct(miss_latencies, 0.99),
        },
        "avg_hit_latency_seconds": round(avg_hit, 4),
        "avg_miss_latency_seconds": round(avg_miss, 4),
        "estimated_total_time_saved_seconds": round(estimated_time_saved, 2),
        "hit_rate_convergence": convergence,
    }
    return summary


def main():
    RESULTS_DIR.mkdir(exist_ok=True)
    print("Generating queries...")
    queries = generate_queries(
    total=TOTAL_REQUESTS,
    repeat_ratio=REPEAT_RATIO,
)

    print(f"Firing {len(queries)} requests at {PROXY_URL} (concurrency={CONCURRENCY})...")
    results = asyncio.run(run_load_test(queries))

    print("Writing raw results CSV...")
    csv_path = RESULTS_DIR / "load_test_raw.csv"
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "index", "query", "cache_status", "similarity_score", "latency_seconds", "timestamp"
        ])
        writer.writeheader()
        for r in results:
            writer.writerow({k: r.get(k) for k in writer.fieldnames})

    print("Computing summary...")
    summary = summarize(results)
    summary_path = RESULTS_DIR / "load_test_summary.json"
    with open(summary_path, "w") as f:
        json.dump(summary, f, indent=2)

    print("\n--- LOAD TEST SUMMARY ---")
    print(json.dumps(summary, indent=2))
    print(f"\nRaw results: {csv_path}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    main()
