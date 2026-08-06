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

### Grafana Dashboards
Prometheus metrics can be visualized through Grafana for monitoring cache effectiveness and latency.

### Load Testing
The project contains a load-testing utility for measuring:

- Cache hit rate
- Cache miss rate
- Errors
- P50 latency
- P95 latency
- P99 latency
- Average cache-hit latency
- Average cache-miss latency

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

Create a `.env` file in the project root:

```env
# ===========================
# Gemini
# ===========================
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=your_gemini_model

# ===========================
# Embeddings
# ===========================
EMBEDDING_MODEL=gemini-embedding-001
EMBEDDING_DIM=3072

# ===========================
# Redis
# ===========================
REDIS_URL=redis://redis:6379
REDIS_INDEX_NAME=llm_cache_idx

# ===========================
# Cache Policy
# ===========================
SIMILARITY_THRESHOLD=0.80
DEFAULT_TTL_SECONDS=86400
SHORT_TTL_SECONDS=3600
NEAR_MISS_MARGIN=0.05

# ===========================
# Proxy
# ===========================
APP_HOST=0.0.0.0
APP_PORT=8001

# ===========================
# Monitoring
# ===========================
PROMETHEUS_PORT=9090
GRAFANA_PORT=3000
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

Create a `.env` file and add the required Gemini, Redis, cache, and application configuration.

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

**Or start the complete stack:**

```bash
docker compose up -d
```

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

The load test sends repeated and unique queries to measure semantic-cache performance.

```bash
python load_test/run_load_test.py
```

**Example metrics:**

```json
{
  "total_requests": 20,
  "hits": 12,
  "misses": 7,
  "errors": 1,
  "overall_hit_rate_pct": 60.0,
  "latency": {
    "hit_p50": 0.1612,
    "hit_p95": 62.4238,
    "miss_p50": 13.7399,
    "miss_p95": 18.0527
  },
  "avg_hit_latency_seconds": 5.6737,
  "avg_miss_latency_seconds": 12.6406
}
```

**Another test produced:**

```json
{
  "total_requests": 50,
  "hits": 21,
  "misses": 9,
  "errors": 20,
  "overall_hit_rate_pct": 42.0,
  "latency": {
    "hit_p50": 0.1117,
    "hit_p95": 1.9928,
    "hit_p99": 2.2449,
    "miss_p50": 10.0245,
    "miss_p95": 13.3208,
    "miss_p99": 13.3208
  },
  "avg_hit_latency_seconds": 0.3193,
  "avg_miss_latency_seconds": 8.9136
}
```

> These are development/load-test observations rather than production benchmarks. API quota errors and outliers should be removed or separately analyzed before publishing final performance claims.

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

---

## Security

Do not commit secrets. Never commit:

- `.env`
- API keys
- Credentials
- Tokens

Use environment variables or a secret-management system in deployed environments. If an API key is accidentally committed to Git, revoke/rotate the key rather than merely deleting it from the latest commit.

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
- Circuit breakers and provider retries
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

