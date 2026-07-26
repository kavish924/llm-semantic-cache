"""
Phase 5.2 — Generate a realistic mix of unique and repeated/paraphrased
queries to simulate real usage patterns, rather than just hammering the
same exact string (which would trivially hit an exact-match cache and
prove nothing about *semantic* matching).
"""
import json
import random

BASE_TOPICS = [
    ("What is Python?", ["Explain Python to me", "Can you tell me about Python?", "Describe the Python programming language"]),
    ("How does photosynthesis work?", ["Explain photosynthesis", "What's the process of photosynthesis?", "Tell me how plants make food from sunlight"]),
    ("What is the capital of France?", ["What's France's capital city?", "Tell me the capital of France"]),
    ("How do I reverse a linked list?", ["Explain how to reverse a linked list", "What's the algorithm to reverse a linked list?"]),
    ("What is machine learning?", ["Explain machine learning", "Can you describe what machine learning is?", "Define machine learning for me"]),
    ("How do I center a div in CSS?", ["What's the best way to center a div?", "Explain CSS centering techniques"]),
    ("What's the weather like today?", []),          # intentionally time-sensitive, should get short TTL / low reuse
    ("What are today's top news stories?", []),       # time-sensitive
    ("Write a short poem about the ocean", []),       # creative — high threshold, low expected hit rate
    ("Classify this sentiment: I love this product", ["Is this sentence positive or negative: I love this product"]),
]

UNIQUE_FILLER_TOPICS = [
    "Explain quantum entanglement",
    "What is the Krebs cycle?",
    "How does a car engine work?",
    "What caused the fall of the Roman Empire?",
    "Explain the difference between TCP and UDP",
    "What is a black hole?",
    "How do vaccines work?",
    "Explain Newton's second law",
    "What is blockchain technology?",
    "How does encryption work?",
]


def generate_queries(total: int = 2000, repeat_ratio: float = 0.6) -> list[str]:
    """
    repeat_ratio controls the mix: e.g. 0.6 means ~60% of queries are
    drawn from the repeated/paraphrased topic pool (to exercise cache
    hits) and the rest are unique one-off queries (guaranteed misses).
    """
    queries = []
    n_repeated = int(total * repeat_ratio)
    n_unique = total - n_repeated

    for _ in range(n_repeated):
        base, paraphrases = random.choice(BASE_TOPICS)
        pool = [base] + paraphrases
        queries.append(random.choice(pool))

    for i in range(n_unique):
        topic = random.choice(UNIQUE_FILLER_TOPICS)
        # add slight uniqueness so these don't accidentally cluster into hits
        queries.append(f"{topic} (variant {i})")

    random.shuffle(queries)
    return queries


if __name__ == "__main__":
    qs = generate_queries()
    with open("load_test/results/generated_queries.json", "w") as f:
        json.dump(qs, f, indent=2)
    print(f"Generated {len(qs)} queries -> load_test/results/generated_queries.json")
