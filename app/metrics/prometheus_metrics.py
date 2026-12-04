from prometheus_client import Counter, Gauge, Histogram



CACHE_REQUESTS_TOTAL = Counter(
    "cache_requests_total",
    "Total requests received",
    ["model"],
)

CACHE_HITS_TOTAL = Counter(
    "cache_hits_total",
    "Total semantic cache hits",
    ["model"],
)

CACHE_MISSES_TOTAL = Counter(
    "cache_misses_total",
    "Total semantic cache misses",
    ["model"],
)

CACHE_LOOKUPS_TOTAL = Counter(
    "cache_lookups_total",
    "Total semantic cache lookups",
)

CACHE_STORES_TOTAL = Counter(
    "cache_store_total",
    "Total responses stored in cache",
)


LATENCY_HIT_SECONDS = Histogram(
    "cache_hit_latency_seconds",
    "Latency of cache-hit responses",
    ["model"],
    buckets=(
        0.001,
        0.005,
        0.01,
        0.025,
        0.05,
        0.1,
        0.25,
        0.5,
        1,
    ),
)

LATENCY_MISS_SECONDS = Histogram(
    "cache_miss_latency_seconds",
    "Latency of cache-miss responses",
    ["model"],
    buckets=(
        0.1,
        0.25,
        0.5,
        1,
        2,
        5,
        10,
        20,
        40,
    ),
)

AVG_MISS_LATENCY_SECONDS = Gauge(
    "cache_avg_miss_latency_seconds",
    "Rolling average miss latency",
    ["model"],
)

ESTIMATED_TIME_SAVED_SECONDS = Counter(
    "cache_estimated_time_saved_seconds_total",
    "Estimated compute time saved",
    ["model"],
)



SIMILARITY_SCORE = Histogram(
    "cache_similarity_score",
    "Similarity score distribution",
    ["outcome"],      # hit / near_miss
    buckets=(
        0.80,
        0.85,
        0.90,
        0.92,
        0.94,
        0.95,
        0.96,
        0.97,
        0.98,
        0.99,
        1.00,
    ),
)

NEAR_MISS_TOTAL = Counter(
    "cache_near_miss_total",
    "Queries that nearly became cache hits",
)



CACHE_SIZE = Gauge(
    "cache_size_entries",
    "Current cache entries",
)

CACHE_MEMORY_BYTES = Gauge(
    "cache_memory_bytes",
    "Approximate Redis memory used by cache",
)

CACHE_EVICTIONS_TOTAL = Counter(
    "cache_evictions_total",
    "Total cache invalidations",
)

THRESHOLD_SELECTED = Counter(
    "cache_threshold_selected_total",
    "Threshold selected by adaptive threshold engine",
    ["threshold"],
)

CACHE_BYPASS_TOTAL = Counter(
    "cache_bypass_total",
    "Requests that skipped semantic cache",
)

EXACT_HITS_TOTAL = Counter(
    "cache_exact_hits_total",
    "Hits answered by exact prompt match, without an embedding call",
)

COALESCED_REQUESTS_TOTAL = Counter(
    "cache_coalesced_requests_total",
    "Requests answered by an identical request already in flight",
)

UPSTREAM_ERRORS_TOTAL = Counter(
    "cache_upstream_errors_total",
    "Requests that failed because the model provider failed after retries",
    ["status"],
)



STREAM_REQUESTS_TOTAL = Counter(
    "cache_stream_requests_total",
    "Streaming requests",
)

STREAM_CACHE_STORES_TOTAL = Counter(
    "cache_stream_cache_store_total",
    "Streaming responses stored",
)


def counter_total(counter: Counter) -> float:
    """Sum of a counter across all its labels, since this process started."""
    return sum(
        sample.value
        for family in counter.collect()
        for sample in family.samples
        if sample.name.endswith("_total")
    )


def avg_miss_latency(model: str) -> float:
    """Current rolling-average miss latency for a model (0 before the first miss)."""
    return AVG_MISS_LATENCY_SECONDS.labels(model=model)._value.get() or 0.0


def record_miss_latency(model: str, elapsed: float) -> None:
    """Observe one miss and update the exponential moving average used to estimate time saved."""
    LATENCY_MISS_SECONDS.labels(model=model).observe(elapsed)
    previous = avg_miss_latency(model) or elapsed
    AVG_MISS_LATENCY_SECONDS.labels(model=model).set(previous * 0.9 + elapsed * 0.1)