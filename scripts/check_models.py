"""Check that the configured Gemini models work with your API key.

Reads the same settings as the proxy (.env or environment variables), so no
extra packages are needed. Run from the project root:

    python scripts/check_models.py
    python scripts/check_models.py gemini-3.5-flash gemini-3.5-flash-lite   # try other models too
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from google import genai  # noqa: E402

from app.config import settings  # noqa: E402


def main(extra_models: list[str]) -> int:
    client = genai.Client(api_key=settings.gemini_api_key)
    failures = 0

    for model in [settings.gemini_model, *extra_models]:
        print(f"Generation  {model}: ", end="", flush=True)
        try:
            response = client.models.generate_content(model=model, contents="Reply with the word OK.")
            print(f"OK ({(response.text or '').strip()[:40]!r})")
        except Exception as e:
            failures += 1
            print(f"FAILED: {e}")

    print(f"Embedding   {settings.embedding_model}: ", end="", flush=True)
    try:
        result = client.models.embed_content(model=settings.embedding_model, contents="hello")
        dim = len(result.embeddings[0].values)
        if dim == settings.embedding_dim:
            print(f"OK (dimension {dim})")
        else:
            failures += 1
            print(f"MISMATCH: dimension {dim}, but EMBEDDING_DIM and the Redis schema expect {settings.embedding_dim}")
    except Exception as e:
        failures += 1
        print(f"FAILED: {e}")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
