"""Query mix for the load test.

Each query is labelled so results can be checked, not just counted:

- "repeat": a base question or a paraphrase of it. The first time a topic is
  asked it should miss; later asks should hit.
- "unique": a question asked once, on a topic nothing else covers. It should miss.
  A hit here is a false positive (the cache served an answer to a different question).

The old generator made "unique" queries by appending "(variant N)" to ten fixed
topics. A semantic cache rightly treats "Explain quantum entanglement (variant 3)"
and "(variant 7)" as the same question, so those queries hit and inflated the
hit rate. Unique queries are now distinct questions, each used at most once.
"""

import json
import random
from dataclasses import asdict, dataclass

BASE_TOPICS = [
    ("What is Python?", ["Explain Python to me", "Can you tell me about Python?", "Describe the Python programming language"]),
    ("How does photosynthesis work?", ["Explain photosynthesis", "What's the process of photosynthesis?", "Tell me how plants make food from sunlight"]),
    ("What is the capital of France?", ["What's France's capital city?", "Tell me the capital of France"]),
    ("How do I reverse a linked list?", ["Explain how to reverse a linked list", "What's the algorithm to reverse a linked list?"]),
    ("What is machine learning?", ["Explain machine learning", "Can you describe what machine learning is?", "Define machine learning for me"]),
    ("How do I center a div in CSS?", ["What's the best way to center a div?", "Explain CSS centering techniques"]),
    ("What's the weather like today?", []),           # time-sensitive: strict 0.99 threshold, short TTL
    ("What are today's top news stories?", []),        # time-sensitive
    ("Write a short poem about the ocean", []),        # creative: bypasses the cache
    ("Classify this sentiment: I love this product", ["Is this sentence positive or negative: I love this product"]),
]

# Distinct one-off questions. Keep them on unrelated subjects so that no two of
# them (or any base topic) are paraphrases of each other.
UNIQUE_QUESTIONS = [
    "Explain quantum entanglement",
    "What is the Krebs cycle?",
    "How does a car engine work?",
    "What caused the fall of the Roman Empire?",
    "Explain the difference between TCP and UDP",
    "What is a black hole?",
    "How do vaccines train the immune system?",
    "Explain Newton's second law of motion",
    "What is blockchain technology?",
    "How does public-key encryption work?",
    "Why is the sky blue?",
    "How do tides form?",
    "What is the theory of plate tectonics?",
    "How does a refrigerator keep food cold?",
    "What is inflation in economics?",
    "Who painted the Mona Lisa?",
    "How do bees make honey?",
    "What is the difference between weather and climate?",
    "How does GPS determine your location?",
    "What is the Pythagorean theorem?",
    "How do solar panels generate electricity?",
    "What was the Industrial Revolution?",
    "How does the human heart pump blood?",
    "What is a prime number?",
    "Why do leaves change colour in autumn?",
    "How does a bill become a law in India?",
    "What is the function of mitochondria?",
    "How do airplanes stay in the air?",
    "What is the difference between a virus and a bacterium?",
    "How does compound interest work?",
    "What is the speed of light?",
    "How are rainbows formed?",
    "What is the role of DNA in heredity?",
    "How does a nuclear reactor produce energy?",
    "What is supply and demand?",
    "How do earthquakes happen?",
    "What is the greenhouse effect?",
    "Who was Mahatma Gandhi?",
    "How does the stock exchange work?",
    "What is the difference between RAM and storage?",
    "How do noise-cancelling headphones work?",
    "What is a neural network?",
    "How is glass made?",
    "What causes the phases of the Moon?",
    "How does a lithium-ion battery store energy?",
    "What is the water cycle?",
    "How does the internet route data between countries?",
    "What is the difference between an atom and a molecule?",
    "How do antibiotics kill bacteria?",
    "What is the Fibonacci sequence?",
]


@dataclass
class LoadQuery:
    text: str
    kind: str   # "repeat" or "unique"
    topic: str  # base question for repeats, the question itself for uniques


def generate_queries(total: int = 100, repeat_ratio: float = 0.6, seed: int | None = None) -> list[LoadQuery]:
    rng = random.Random(seed)

    n_repeated = int(total * repeat_ratio)
    n_unique = total - n_repeated

    if n_unique > len(UNIQUE_QUESTIONS):
        raise ValueError(
            f"{n_unique} unique queries requested but only {len(UNIQUE_QUESTIONS)} distinct "
            "questions are available. Lower --requests or raise --repeat-ratio."
        )

    queries: list[LoadQuery] = []

    for _ in range(n_repeated):
        base, paraphrases = rng.choice(BASE_TOPICS)
        queries.append(LoadQuery(rng.choice([base] + paraphrases), "repeat", base))

    for question in rng.sample(UNIQUE_QUESTIONS, n_unique):
        queries.append(LoadQuery(question, "unique", question))

    rng.shuffle(queries)
    return queries


if __name__ == "__main__":
    qs = generate_queries(seed=42)
    with open("load_test/results/generated_queries.json", "w", encoding="utf-8") as f:
        json.dump([asdict(q) for q in qs], f, indent=2)
    print(f"Generated {len(qs)} queries -> load_test/results/generated_queries.json")
