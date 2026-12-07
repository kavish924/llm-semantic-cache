# LLM Semantic Cache

A production-oriented **semantic caching proxy for LLM applications** that detects semantically similar prompts and reuses previously generated responses instead of making a new LLM API call every time.

The system uses **Gemini** for LLM generation and embeddings, **RedisVL + Redis HNSW** for vector similarity search, **FastAPI** for the proxy API, and **Prometheus + Grafana** for observability.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Request Flow](#request-flow)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Environment Variables](#environment-variables)
- [Redis Vector Dimensions](#redis-vector-dimensions)
- [Installation](#installation)
- [Running with Docker](#running-with-docker)
- [Backend](#backend)
- [Frontend](#frontend)
- [Testing Semantic Caching](#testing-semantic-caching)
- [API Example](#api-example)
- [Redis Inspection](#redis-inspection)
- [Recreating the Redis Vector Index](#recreating-the-redis-vector-index)
- [Monitoring](#monitoring)
- [Load Testing](#load-testing)
- [Cache Hit vs Cache Miss](#cache-hit-vs-cache-miss)
- [Similarity Search](#similarity-search)
- [Observability](#observability)
- [Troubleshooting](#troubleshooting)
- [Security](#security)
- [Production Improvements](#production-improvements)
- [Why Semantic Caching?](#why-semantic-caching)
- [License](#license)
- [Author](#author)

---

## Overview

Traditional caching relies on exact key matching. For example:

```text
"What is semantic search?"
"Explain semantic search"
```

A normal key-value cache treats these as two completely different requests.

A semantic cache converts prompts into embeddings and performs vector similarity search. If a sufficiently similar prompt already exists in the cache, its stored LLM response can be returned directly.

This reduces:

- LLM API calls
- Response latency
- Token consumption
- Inference/API cost

...while improving response time for repeated and semantically similar requests.

---

## Architecture

```text
                    ┌─────────────────────┐
                    │      Frontend       │
                    │    Vite / React     │
                    └──────────┬──────────┘
                               │
                               │ POST /api/chat
                               ▼
                    ┌─────────────────────┐
                    │      FastAPI        │
                    │ Semantic Cache Proxy│
                    └──────────┬──────────┘
                               │
                 ┌─────────────┴─────────────┐
                 │                           │
                 ▼                           ▼
        ┌─────────────────┐         ┌──────────────────┐
        │ Gemini Embedding│         │ Adaptive Cache   │
        │      Model      │         │     Policy       │
        └────────┬────────┘         └──────────────────┘
                 │
                 │ embedding vector
                 ▼
        ┌──────────────────────┐
        │ RedisVL / Redis Stack│
        │     HNSW Index       │
        │   Cosine Similarity  │
        └──────────┬───────────┘
                   │
             similarity search
                   │
          ┌────────┴─────────┐
          │                  │
          ▼                  ▼
     CACHE HIT          CACHE MISS
          │                  │
          │                  ▼
          │          ┌────────────────┐
          │          │   Gemini LLM   │
          │          │ Generate Answer│
          │          └───────┬────────┘
          │                  │
          │                  ▼
          │          Store response +
          │          embedding in Redis
          │                  │
          └──────────┬───────┘
                     ▼
                  Response
```

---

## Request Flow

Every request follows the semantic cache pipeline:

```text
User Query
    │
    ▼
Build Namespace
    │
    ▼
Select Adaptive Similarity Threshold
    │
    ▼
Exact Match Lookup ── same prompt cached? ──► CACHE HIT (no embedding call)
    │
    ▼
Join Identical Request In Flight? ── yes ──► wait, share its answer
    │
    ▼
Generate Query Embedding
    │
    ▼
Redis HNSW Vector Search
    │
    ├── Similarity >= Threshold
    │          │
    │          ▼
    │      CACHE HIT
    │          │
    │          ▼
    │   Return Cached Response
    │
    └── Similarity < Threshold
               │
               ▼
           CACHE MISS
               │
               ▼
        Call Gemini LLM
               │
               ▼
       Classify TTL Policy
               │
               ▼
        Store in Redis
               │
               ▼
        Return Response
```

---

## Features

### Semantic Cache
Instead of requiring identical prompts, the cache searches for semantically similar prompts using embeddings and cosine similarity.

### Exact-Match Fast Path
Each stored entry also gets a pointer keyed by its exact prompt (only runs of
whitespace are collapsed; case and punctuation are kept, since `ls -l` and `ls -L`
are different questions). A repeated question is answered from that pointer
without calling Gemini for an embedding, so it takes one Redis round trip and does
not count against the Gemini rate limit. Anything else, including a change of
case, goes through the embedding and vector search. Exact hits are logged but left
out of the threshold replay, since they never involved a similarity score.

### Multi-turn Conversations
For requests with earlier turns, the namespace also includes those turns, so
"What is its population?" after "Tell me about Paris" never gets the answer given
after "Tell me about Tokyo". Single-turn requests are cached as before.

### Streaming
With `"stream": true`, misses stream from Gemini and cache hits are sent as a short
NDJSON stream (one message line, then a `done` line carrying `cache_status`). A
stream that sends nothing for `REQUEST_TIMEOUT_SECONDS` ends with an error line
instead of hanging.

### Request Coalescing
When identical prompts (same namespace, whitespace aside) arrive while the first
is still being answered, only the first runs the lookup and the Gemini call; the
others wait and return the same answer, as hits when it was cached and as misses
when it wasn't (for example an empty, blocked reply). 20 users asking the same new question at once cost
one Gemini call, not 20. This works per proxy process and does not apply to
streaming requests.

### Non-blocking Gemini Calls
Embedding, generation and streaming use the Gemini SDK's async client, so slow
calls hold no threads and concurrency is not capped by a thread pool.

### Redis HNSW Vector Search
Redis Stack and RedisVL are used to maintain an HNSW vector index for low-latency nearest-neighbor search.

### Gemini Integration
Gemini is used as the external LLM provider. The project can also use Gemini embeddings, removing the requirement to run a local embedding model.

### Adaptive Similarity Thresholds
Different query categories can use different cache thresholds. For example:

```text
General query          → standard threshold
Classification query   → stricter threshold
Creative query         → very strict threshold / bypass
```

This helps reduce incorrect semantic cache hits.

### Namespace Isolation
Cache entries are isolated using namespaces generated from request/model configuration. This prevents responses produced under incompatible configurations from being reused incorrectly.

### TTL-Based Cache Invalidation
Cached responses have expiration times based on the type of query. Example:

```text
Stable factual query       → long TTL
Moderately changing query  → medium TTL
Time-sensitive query       → short TTL
Non-cacheable query        → bypass
```

### Near-Miss Detection
Queries slightly below the configured similarity threshold can be recorded as near misses. This information can be used to tune cache thresholds.

### Cache Administration
The API supports cache invalidation and cache statistics.

### Prometheus Metrics
The backend exports metrics through `/metrics`. Metrics include:

- Total cache requests
- Cache hits
- Cache misses
- Hit latency
- Miss latency
- Similarity score
- Cache stores
- Cache lookups
- Estimated time saved
- Exact-match hits (`cache_exact_hits_total`) and coalesced requests (`cache_coalesced_requests_total`)

### Grafana Dashboards
Prometheus metrics can be visualized through Grafana for monitoring cache effectiveness and latency.

### Load Testing
A reproducible load test that starts from an empty cache and reports hits, misses, bypasses,
errors by status, false hits on one-off questions, and p50/p95/p99 latency. See [Load Testing](#load-testing).

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI |
| LLM Provider | Google Gemini |
| Embeddings | Gemini Embeddings |
| Vector Search | RedisVL |
| Vector Index | Redis HNSW |
| Similarity Metric | Cosine Similarity |
| Cache Store | Redis Stack |
| Validation | Pydantic |
| HTTP Client | HTTPX |
| Metrics | Prometheus |
| Visualization | Grafana |
| Frontend | React / Vite |
| Containerization | Docker / Docker Compose |
| Load Testing | Python / asyncio / HTTPX |

---

## Project Structure

```text
llm-semantic-cache/
│
├── app/
│   ├── api/
│   │   ├── chat.py
│   │   ├── cache_admin.py
│   │   ├── cache_stats.py
│   │   └── threshold_tuner.py
│   │
│   ├── core/
│   │   ├── adaptive_threshold.py
│   │   ├── cache_key.py
│   │   ├── embeddings.py
│   │   ├── near_miss.py
│   │   ├── query_log.py
│   │   ├── similarity.py
│   │   └── ttl_classifier.py
│   │
│   ├── metrics/
│   │   └── prometheus_metrics.py
│   │
│   ├── models/
│   │   └── schemas.py
│   │
│   ├── proxy/
│   │   ├── ollama_client.py
│   │   └── streaming.py
│   │
│   ├── config.py
│   └── main.py
│
├── redis/
│   └── redisvl_schema.yaml
│
├── monitoring/
│   ├── prometheus.yml
│   └── grafana/
│
├── load_test/
│   ├── generate_queries.py
│   ├── run_load_test.py
│   └── results/
│
├── front_end/
│   └── frontend/
│
├── tests/
│
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env
└── README.md
```

> The exact directory structure may vary slightly depending on the current branch/version of the project.

---

## Environment Variables

Copy the example file and set your Gemini key:

```bash
cp .env.example .env
```

Only `GEMINI_API_KEY` is required. [.env.example](.env.example) lists every other
setting with its default, commented out. The ones you are most likely to change:

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_MODEL` | `gemini-3.6-flash` | Generation model |
| `EMBEDDING_MODEL` | `gemini-embedding-001` | Embedding model (its dimension must match `redis/redisvl_schema.yaml`) |
| `REDIS_URL` | `redis://redis:6379` | Set to `redis://localhost:6379` when running the proxy outside Docker |
| `SIMILARITY_THRESHOLD` | `0.85` | Default threshold; see [docs/threshold_tradeoff.md](docs/threshold_tradeoff.md) |
| `ADMIN_API_KEY` | unset | When set, cache-delete endpoints require `X-Admin-Key` |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Browser origins allowed to call the proxy |
| `GRAFANA_ADMIN_PASSWORD` | `admin` | Grafana admin password (Docker Compose) |
| `LOG_LEVEL` | `INFO` | `DEBUG` logs each lookup |

Check that your key and models work:

```bash
python scripts/check_models.py
```

Never commit the real `.env` file or API keys to GitHub. Add it to `.gitignore`:

```gitignore
.env
venv/
__pycache__/
*.pyc
load_test/results/
```

---

## Redis Vector Dimensions

The Redis vector index dimension must exactly match the embedding model output dimension:

```yaml
- name: embedding
  type: vector
  attrs:
    algorithm: hnsw
    dims: 3072
    distance_metric: cosine
    datatype: float32
```

If the embedding model is changed, verify its output dimension and recreate the Redis vector index. A mismatch produces errors similar to:

```text
query vector blob size does not match index's expected size
```

For `float32` vectors:

```text
vector byte size = dimensions × 4
```

Therefore:

```text
768 dimensions  → 3072 bytes
3072 dimensions → 12288 bytes
```

---

## Installation

### 1. Clone the Repository

```bash
git clone <your-repository-url>
cd llm-semantic-cache
```

### 2. Create a Python Virtual Environment

**Windows:**

```powershell
python -m venv venv
venv\Scripts\activate
```

**Linux/macOS:**

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Copy `.env.example` to `.env` and set `GEMINI_API_KEY` (see [Environment Variables](#environment-variables)).

### 5. Run the Tests

```bash
pip install pytest
pytest
```

The Redis integration tests are skipped unless `TEST_REDIS_URL` is set. They clear that
Redis, so give them a throwaway instance:

```bash
docker run -d --name semcache-test-redis -p 6380:6379 redis/redis-stack-server:latest
TEST_REDIS_URL=redis://localhost:6380 pytest
```

---

## Running with Docker

Make sure Docker Desktop is running.

**Build the backend:**

```bash
docker compose build proxy
```

**Start Redis and the backend:**

```bash
docker compose up -d redis proxy
```

**Or start the complete stack** (Redis, proxy, frontend, Prometheus, Grafana):

```bash
docker compose up -d
```

All ports are bound to `127.0.0.1`, so the stack is reachable only from this machine.

**Check running containers:**

```bash
docker compose ps
```

---

## Backend

| Resource | URL |
|---|---|
| Backend | http://localhost:8001 |
| Swagger docs | http://localhost:8001/docs |
| Health endpoint | http://localhost:8001/health |
| Prometheus metrics | http://localhost:8001/metrics |

Check backend logs:

```bash
docker compose logs -f proxy
```

---

## Frontend

Navigate to the frontend directory:

```bash
cd front_end/frontend
```

Install dependencies:

```bash
npm install
```

Start Vite:

```bash
npm run dev
```

Open: http://localhost:5173

The UI talks to `http://localhost:8001`. To use another proxy address, set
`VITE_API_URL` before `npm run dev`, and add the UI's origin to the proxy's `CORS_ORIGINS`.
`docker compose up -d` also starts the frontend, so this step is only needed without Docker.

The page shows whether the proxy is reachable, the cache status of the last answer
(similarity, latency, namespace), and live hit/miss counts from `/api/cache/stats`.
An optional system prompt changes the cache namespace, so answers given under one
system prompt are never served under another.

---

## Testing Semantic Caching

Send an initial query:

```text
What is semantic search?
```

The first request should normally result in a `CACHE MISS`. The LLM response is generated and stored.

Now send a semantically similar query:

```text
Explain semantic search
```

The system generates an embedding and performs nearest-neighbor search. If `similarity >= configured threshold`, the request becomes a `CACHE HIT` and the previously stored response is returned without another LLM generation call.

---

## API Example

**Request:**

```bash
curl -X POST http://localhost:8001/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gemini",
    "messages": [
      {
        "role": "user",
        "content": "What is semantic search?"
      }
    ],
    "stream": false
  }'
```

**Example cache miss:**

```json
{
  "message": {
    "role": "assistant",
    "content": "Semantic search..."
  },
  "done": true,
  "cache_status": "miss",
  "similarity_score": null
}
```

**A subsequent semantically similar request may return:**

```json
{
  "message": {
    "role": "assistant",
    "content": "Semantic search..."
  },
  "done": true,
  "cache_status": "hit",
  "similarity_score": 0.82
}
```

---

## Redis Inspection

Enter Redis CLI:

```bash
docker exec -it llm-cache-redis redis-cli
```

**List indexes:**

```redis
FT._LIST
```

**Inspect the semantic cache index:**

```redis
FT.INFO llm_cache_idx
```

**Check cached keys:**

```redis
SCAN 0 MATCH cache:*
```

**Check the number of cached entries:**

```redis
DBSIZE
```

---

## Recreating the Redis Vector Index

If you change embedding models or vector dimensions, the existing Redis index must be recreated.

Enter Redis:

```bash
docker exec -it llm-cache-redis redis-cli
```

Delete the old index:

```redis
FT.DROPINDEX llm_cache_idx DD
```

Verify:

```redis
FT._LIST
```

Restart/rebuild the backend so RedisVL recreates the index using the current schema:

```bash
docker compose restart proxy
```

Then verify the `embedding` field reports the expected dimension:

```redis
FT.INFO llm_cache_idx
```

---

## Monitoring

### Prometheus

Prometheus is available at http://localhost:9090

The FastAPI backend exposes metrics through http://localhost:8001/metrics

Running the proxy on the host instead of in Docker? Start just Prometheus and Grafana
(with the same dashboard) with:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8001
docker compose -f monitoring/docker-compose.yml up -d
```

On Linux the proxy must listen on `0.0.0.0` (not the default `127.0.0.1`) for
Prometheus in Docker to reach it. That also exposes it to your network, so set
`ADMIN_API_KEY` or firewall port 8001.

### Grafana

Grafana is available at http://localhost:3000

The project can visualize:

- Cache hit ratio
- Cache hit/miss count
- P50/P95/P99 latency
- Semantic similarity
- Cache lookup volume
- Estimated latency savings

---

## Load Testing

The load test starts from an empty cache, sends a labelled mix of repeated questions
(and paraphrases) and one-off questions, and reports each outcome separately.

```bash
python load_test/run_load_test.py --requests 100 --concurrency 2 --rpm 30
```

| Flag | Default | Meaning |
|---|---|---|
| `--url` | `http://localhost:8001` | Proxy base URL |
| `--requests` | 100 | Number of requests |
| `--repeat-ratio` | 0.6 | Share of requests drawn from repeated topics |
| `--concurrency` | 2 | Requests in flight at once |
| `--rpm` | 30 | Max requests started per minute (0 = no limit); keeps a free-tier key under its quota |
| `--seed` | 42 | Makes the query mix reproducible |
| `--keep-cache` | off | Skip clearing the cache before the run |
| `--admin-key` | `$ADMIN_API_KEY` | Sent as `X-Admin-Key` when clearing the cache |

It writes `load_test/results/load_test_raw.csv` (one row per request, with its kind and
topic) and `load_test/results/load_test_summary.json`:

- **hits / misses / bypasses / errors** — creative prompts bypass the cache and are counted on their own.
- **errors_by_status** — e.g. `429` when the provider is still rate limiting after retries.
- **hit_rate_pct** — hits over successful cacheable requests.
- **repeat_hit_rate_pct** — of the repeat asks that *could* hit (every ask of a topic after the first), how many did.
- **false_hits_on_unique_queries** — one-off questions answered from the cache, i.e. someone else's answer. This should be 0.
- **latency_seconds** — p50 / p95 / p99 / mean for hits, misses and bypasses.

### What changed (December 2026)

An earlier run committed here reported 47 hits, 1 miss and 52 errors out of 100. Those numbers were
not meaningful, and the results were removed. The causes, now fixed:

1. **Every creative prompt returned 500.** The response schema did not allow `cache_status: "bypass"`.
2. **Gemini rate limits (429) and overload errors (503) returned 500.** There were no retries. Generation and
   embedding calls now retry transient errors with exponential backoff and a per-attempt timeout, and a final
   failure returns a clear JSON error (`429`, `502`, `503` or `504`) and increments `cache_upstream_errors_total`.
3. **"Unique" queries were not unique.** They were ten topics with `(variant N)` appended, which a semantic
   cache correctly treats as the same question, so they hit and inflated the hit rate. They are now 50 distinct
   questions, each asked at most once.
4. **Results depended on what was already cached.** The test now clears the cache first.

An offline check against a fake Gemini that failed 25% of generation calls with 429 finished 100 requests
with **0 errors** (all retried). Real Gemini numbers will be added after a fresh run with an API key.

---

## Cache Hit vs Cache Miss

**Cache Miss:**

```text
Request → Embedding API → Redis Search → No Match
        → Gemini Generation → Redis Store → Response
```

**Cache Hit:**

```text
Request → Embedding API → Redis Search → Semantic Match
        → Cached Response
```

The expensive LLM generation step is skipped on cache hits.

---

## Similarity Search

Redis HNSW returns cosine distance. The project converts distance to similarity using:

```text
similarity = 1 - cosine_distance
```

A request is considered a cache hit when:

```text
similarity >= threshold
```

For example:

```text
threshold  = 0.80
similarity = 0.82

0.82 >= 0.80

→ CACHE HIT
```

---

## Observability

The project tracks both application and semantic-cache behavior. Important metrics include:

- Cache requests
- Cache hits
- Cache misses
- Cache hit ratio
- Cache hit latency
- Cache miss latency
- P50 latency
- P95 latency
- P99 latency
- Similarity distribution
- Near misses
- Estimated time saved

This makes it possible to evaluate the trade-off between aggressive caching and response correctness.

---

## Troubleshooting

### Docker Hub TLS Timeout

```text
TLS handshake timeout
```

Test:

```bash
docker pull python:3.11-slim
```

If the image pulls successfully, retry the build.

### PyPI Timeout During Docker Build

```text
HTTPSConnectionPool(host='files.pythonhosted.org')
Read timed out
```

Use longer pip timeouts/retries:

```dockerfile
RUN pip install \
    --no-cache-dir \
    --timeout 300 \
    --retries 10 \
    -r requirements.txt
```

### Redis Vector Dimension Mismatch

```text
query vector blob size (...) does not match
index's expected size (...)
```

The embedding model and Redis HNSW index use different dimensions. Verify with `FT.INFO llm_cache_idx`, then recreate the index with the correct dimension.

### Gemini API 429

```text
429 RESOURCE_EXHAUSTED
```

This means the configured Gemini API quota/rate limit has been exceeded. Cache hits avoid LLM generation requests, but cache misses still consume Gemini API quota.

The proxy retries 429 and 5xx responses with exponential backoff (`LLM_MAX_ATTEMPTS` and
`EMBEDDING_MAX_ATTEMPTS`, default 4). If every attempt fails, it returns HTTP 429 with
`{"error": ..., "retryable": true}` and a `Retry-After` header. For load tests on a free-tier
key, keep `--rpm` low.

---

## Security

Do not commit secrets. Never commit:

- `.env`
- API keys
- Credentials
- Tokens

Use environment variables or a secret-management system in deployed environments. If an API key is accidentally committed to Git, revoke/rotate the key rather than merely deleting it from the latest commit.

Before making the proxy reachable from other machines:

- Set `ADMIN_API_KEY`. Without it, anyone who can reach the proxy can call
  `DELETE /api/cache/...` and wipe the cache; the proxy logs a warning at startup.
  With it, those calls need the header `X-Admin-Key: <value>`.
- Set `GRAFANA_ADMIN_PASSWORD` (the default is `admin`). Grafana only reads it when it
  first creates its data volume; if the stack has run before, change the password in
  Grafana's UI or with
  `docker exec llm-cache-grafana grafana cli admin reset-admin-password <new password>`.
- Keep Redis private, or give it a password: it stores every cached prompt and answer.

`docker-compose.yml` binds every port to `127.0.0.1` for this reason.

---

## Production Improvements

Potential production improvements include:

- Managed Redis
- Provider abstraction for multiple LLM providers
- OpenAI/Anthropic support
- API authentication
- Rate limiting
- Distributed tracing with OpenTelemetry
- Structured logging
- Redis persistence/backup strategy
- Cache quality evaluation
- Semantic false-positive monitoring
- Circuit breakers
- Kubernetes deployment
- CI/CD with GitHub Actions
- AWS deployment
- Secret management
- Horizontal scaling
- Automated load testing
- Cache warming
- Cost-savings dashboards

---

## Why Semantic Caching?

A traditional cache answers:

> "Have I seen exactly this key before?"

A semantic cache answers:

> "Have I already answered something that means approximately the same thing?"

That distinction makes semantic caching useful for LLM systems where users frequently express the same intent using different wording.

---

