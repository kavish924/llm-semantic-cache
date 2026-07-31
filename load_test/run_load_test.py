import asyncio
import csv
import json
import statistics
import time
from pathlib import Path

import httpx

from generate_queries import generate_queries


# ==========================================================
# Configuration
# ==========================================================

PROXY_URL = "http://localhost:8001/api/chat"

# Backend provider (not actual Gemini model name)
MODEL = "gemini"

TOTAL_REQUESTS = 100
REPEAT_RATIO = 0.60
CONCURRENCY = 5

REQUEST_TIMEOUT = 120.0

RESULTS_DIR = Path(__file__).parent / "results"

# ==========================================================
# Send Request
# ==========================================================


async def send_query(client: httpx.AsyncClient, query: str, index: int):

    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "user",
                "content": query,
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

        latency = time.perf_counter() - start

        print("=" * 80)
        print("STATUS :", response.status_code)
        print("HEADERS:", response.headers.get("content-type"))
        print("BODY:")
        print(response.text)
        print("=" * 80)

        response.raise_for_status()

        data = response.json()

        if response.status_code != 200:

            return {
                "index": index,
                "query": query,
                "status_code": response.status_code,
                "cache_status": "error",
                "similarity_score": None,
                "latency_seconds": latency,
                "timestamp": time.time(),
                "response": json.dumps(data),
                "error": f"HTTP {response.status_code}",
            }

        return {
            "index": index,
            "query": query,
            "status_code": response.status_code,
            "cache_status": data.get("cache_status", "unknown"),
            "similarity_score": data.get("similarity_score"),
            "latency_seconds": latency,
            "timestamp": time.time(),
            "response": json.dumps(data),
            "error": "",
        }

    except Exception as e:

        latency = time.perf_counter() - start

        print("=" * 70)
        print("REQUEST FAILED")
        print("Query :", query)
        print(type(e).__name__)
        print(str(e))
        print("=" * 70)

        return {
            "index": index,
            "query": query,
            "status_code": None,
            "cache_status": "error",
            "similarity_score": None,
            "latency_seconds": latency,
            "timestamp": time.time(),
            "response": "",
            "error": str(e),
        }


# ==========================================================
# Load Test
# ==========================================================


async def run_load_test(queries):

    semaphore = asyncio.Semaphore(CONCURRENCY)

    async with httpx.AsyncClient() as client:

        async def worker(query, idx):

            async with semaphore:
                return await send_query(client, query, idx)

        tasks = [
            worker(query, idx)
            for idx, query in enumerate(queries)
        ]

        results = []

        for future in asyncio.as_completed(tasks):

            results.append(await future)

            if len(results) % 10 == 0:
                print(f"...{len(results)}/{len(tasks)} completed")

        return results


# ==========================================================
# Summary
# ==========================================================


def percentile(values, pct):

    if not values:
        return None

    values = sorted(values)

    k = min(int(len(values) * pct), len(values) - 1)

    return round(values[k], 4)


def summarize(results):

    hits = [
        r
        for r in results
        if r["cache_status"] == "hit"
    ]

    misses = [
        r
        for r in results
        if r["cache_status"] == "miss"
    ]

    errors = [
        r
        for r in results
        if r["cache_status"] == "error"
    ]

    hit_lat = [r["latency_seconds"] for r in hits]
    miss_lat = [r["latency_seconds"] for r in misses]

    summary = {

        "total_requests": len(results),

        "hits": len(hits),

        "misses": len(misses),

        "errors": len(errors),

        "overall_hit_rate_pct":
            round(
                len(hits) * 100 / len(results),
                2,
            ) if results else 0,

        "latency": {

            "hit_p50": percentile(hit_lat, 0.50),
            "hit_p95": percentile(hit_lat, 0.95),
            "hit_p99": percentile(hit_lat, 0.99),

            "miss_p50": percentile(miss_lat, 0.50),
            "miss_p95": percentile(miss_lat, 0.95),
            "miss_p99": percentile(miss_lat, 0.99),

        },

        "avg_hit_latency_seconds":
            round(statistics.mean(hit_lat), 4)
            if hit_lat else 0,

        "avg_miss_latency_seconds":
            round(statistics.mean(miss_lat), 4)
            if miss_lat else 0,

    }

    return summary


# ==========================================================
# Main
# ==========================================================


def main():

    RESULTS_DIR.mkdir(exist_ok=True)

    print("Generating queries...")

    queries = generate_queries(
        total=TOTAL_REQUESTS,
        repeat_ratio=REPEAT_RATIO,
    )

    print(
        f"Firing {len(queries)} requests "
        f"(concurrency={CONCURRENCY})..."
    )

    results = asyncio.run(
        run_load_test(queries)
    )

    csv_file = RESULTS_DIR / "load_test_raw.csv"

    with open(csv_file, "w", newline="", encoding="utf-8") as f:

        writer = csv.DictWriter(

            f,

            fieldnames=[

                "index",
                "query",
                "status_code",
                "cache_status",
                "similarity_score",
                "latency_seconds",
                "timestamp",
                "response",
                "error",

            ],

        )

        writer.writeheader()

        writer.writerows(results)

    summary = summarize(results)

    summary_file = RESULTS_DIR / "load_test_summary.json"

    with open(summary_file, "w") as f:
        json.dump(summary, f, indent=2)

    print("\n===== LOAD TEST SUMMARY =====\n")

    print(json.dumps(summary, indent=2))

    print("\nCSV :", csv_file)

    print("Summary :", summary_file)


if __name__ == "__main__":
    main()