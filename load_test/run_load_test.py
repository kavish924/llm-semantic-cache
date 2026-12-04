"""Load test for the semantic cache proxy.

Starts from an empty cache (unless --keep-cache), sends a labelled mix of repeated
and one-off questions, and reports hits, misses, bypasses and errors separately.

    python load_test/run_load_test.py --requests 100 --concurrency 2 --rpm 30

The defaults stay under the Gemini free-tier limits; raise --rpm and
--concurrency for a paid key.
"""

import argparse
import asyncio
import csv
import json
import os
import statistics
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from generate_queries import LoadQuery, generate_queries

RESULTS_DIR = Path(__file__).parent / "results"
CSV_FIELDS = [
    "index", "kind", "topic", "query", "status_code", "cache_status",
    "similarity_score", "latency_seconds", "error", "answer_preview",
]


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", default="http://localhost:8001", help="proxy base URL")
    p.add_argument("--model", default="gemini")
    p.add_argument("--requests", type=int, default=100)
    p.add_argument("--repeat-ratio", type=float, default=0.6)
    p.add_argument("--concurrency", type=int, default=2)
    p.add_argument("--rpm", type=float, default=30, help="max requests started per minute (0 = no limit)")
    p.add_argument("--timeout", type=float, default=180.0, help="per-request timeout in seconds")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--keep-cache", action="store_true", help="do not clear the cache before the run")
    p.add_argument("--admin-key", default=os.environ.get("ADMIN_API_KEY"),
                   help="X-Admin-Key for clearing the cache (default: $ADMIN_API_KEY)")
    p.add_argument("--out", type=Path, default=RESULTS_DIR)
    return p.parse_args(argv)


class RateLimiter:
    """Spaces request starts so at most `rpm` begin per minute."""

    def __init__(self, rpm: float):
        self.interval = 60.0 / rpm if rpm > 0 else 0.0
        self.next_start = 0.0
        self.lock = asyncio.Lock()

    async def wait(self):
        if not self.interval:
            return
        async with self.lock:
            now = time.monotonic()
            delay = self.next_start - now
            self.next_start = max(now, self.next_start) + self.interval
        if delay > 0:
            await asyncio.sleep(delay)


async def send_query(client: httpx.AsyncClient, url: str, model: str, q: LoadQuery, index: int, timeout: float) -> dict:
    row = {"index": index, "kind": q.kind, "topic": q.topic, "query": q.text, "status_code": None,
           "cache_status": "error", "similarity_score": None, "error": "", "answer_preview": ""}
    payload = {"model": model, "messages": [{"role": "user", "content": q.text}], "stream": False}
    start = time.perf_counter()
    try:
        response = await client.post(f"{url}/api/chat", json=payload, timeout=timeout)
        row["status_code"] = response.status_code
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code == 200:
            row["cache_status"] = data.get("cache_status", "unknown")
            row["similarity_score"] = data.get("similarity_score")
            row["answer_preview"] = (data.get("message") or {}).get("content", "")[:120].replace("\n", " ")
        else:
            row["error"] = data.get("error") or data.get("detail") or response.text[:200]
    except Exception as exc:  # network failure, timeout
        row["error"] = f"{type(exc).__name__}: {exc}"[:200]
    row["latency_seconds"] = round(time.perf_counter() - start, 4)
    return row


async def run(args, queries: list[LoadQuery]) -> list[dict]:
    semaphore = asyncio.Semaphore(args.concurrency)
    limiter = RateLimiter(args.rpm)

    async with httpx.AsyncClient() as client:
        health = await client.get(f"{args.url}/health", timeout=10)
        health.raise_for_status()

        if not args.keep_cache:
            headers = {"X-Admin-Key": args.admin_key} if args.admin_key else {}
            cleared = await client.delete(f"{args.url}/api/cache/all", headers=headers, timeout=30)
            cleared.raise_for_status()
            print(f"Cleared cache: {cleared.json()}")

        async def worker(q, idx):
            async with semaphore:
                await limiter.wait()
                return await send_query(client, args.url, args.model, q, idx, args.timeout)

        results = []
        for future in asyncio.as_completed([worker(q, i) for i, q in enumerate(queries)]):
            results.append(await future)
            if len(results) % 10 == 0:
                print(f"...{len(results)}/{len(queries)} completed")
    return sorted(results, key=lambda r: r["index"])


def percentile(values, pct):
    if not values:
        return None
    values = sorted(values)
    return round(values[min(int(len(values) * pct), len(values) - 1)], 4)


def latency_block(rows):
    lat = [r["latency_seconds"] for r in rows]
    return {"count": len(lat), "p50": percentile(lat, 0.50), "p95": percentile(lat, 0.95),
            "p99": percentile(lat, 0.99), "mean": round(statistics.mean(lat), 4) if lat else None}


def summarize(results: list[dict]) -> dict:
    by_status = {s: [r for r in results if r["cache_status"] == s] for s in ("hit", "miss", "bypass", "error")}
    hits, misses = by_status["hit"], by_status["miss"]
    cacheable = len(hits) + len(misses)

    # The first ask of each repeated topic can only miss; every later ask could hit.
    seen, repeat_reasks = set(), 0
    for r in results:
        if r["kind"] == "repeat" and r["cache_status"] in ("hit", "miss"):
            if r["topic"] in seen:
                repeat_reasks += 1
            seen.add(r["topic"])
    repeat_hits = sum(1 for r in hits if r["kind"] == "repeat")

    return {
        "total_requests": len(results),
        "hits": len(hits),
        "misses": len(misses),
        "bypasses": len(by_status["bypass"]),
        "errors": len(by_status["error"]),
        "errors_by_status": dict(Counter(str(r["status_code"]) for r in by_status["error"])),
        # Hit rate over requests that went through the cache and succeeded.
        "hit_rate_pct": round(len(hits) * 100 / cacheable, 2) if cacheable else 0,
        # Of the repeat asks that could have hit, how many did.
        "repeat_hit_rate_pct": round(repeat_hits * 100 / repeat_reasks, 2) if repeat_reasks else None,
        # A one-off question answered from the cache got someone else's answer.
        "false_hits_on_unique_queries": sum(1 for r in hits if r["kind"] == "unique"),
        "latency_seconds": {"hit": latency_block(hits), "miss": latency_block(misses),
                            "bypass": latency_block(by_status["bypass"])},
    }


def main(argv=None):
    args = parse_args(argv)
    host = urlsplit(args.url).hostname
    queries = generate_queries(total=args.requests, repeat_ratio=args.repeat_ratio, seed=args.seed)
    print(f"Sending {len(queries)} requests to {host} (concurrency={args.concurrency}, rpm={args.rpm or 'unlimited'})...")

    started = time.time()
    results = asyncio.run(run(args, queries))
    summary = summarize(results)
    summary["run"] = {
        "started_at_unix": round(started), "duration_seconds": round(time.time() - started, 1),
        "concurrency": args.concurrency, "rpm": args.rpm, "seed": args.seed,
        "repeat_ratio": args.repeat_ratio, "cache_cleared_first": not args.keep_cache,
    }

    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "load_test_raw.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(results)
    with open(args.out / "load_test_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("\n===== LOAD TEST SUMMARY =====\n")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    main()
