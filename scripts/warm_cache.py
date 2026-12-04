
import asyncio
import httpx

PROXY_URL = "http://localhost:8001/api/chat"  # port published by docker-compose
MODEL = "gemini"

DEMO_SEED_QUERIES = [
    "What is Python?",
    "How does photosynthesis work?",
    "What is machine learning?",
]


async def warm():
    async with httpx.AsyncClient(timeout=120.0) as client:
        for q in DEMO_SEED_QUERIES:
            print(f"Seeding: {q}")
            resp = await client.post(PROXY_URL, json={
                "model": MODEL,
                "messages": [{"role": "user", "content": q}],
                "stream": False,
            })
            data = resp.json()
            print(f"  -> cache_status={data.get('cache_status')}")


if __name__ == "__main__":
    asyncio.run(warm())
