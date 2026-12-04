import hashlib
import re

from app.models.schemas import ChatRequest

_WHITESPACE = re.compile(r"\s+")
_TRAILING_PUNCTUATION = re.compile(r"[\s?.!]+$")


def normalize_prompt(prompt: str) -> str:
    """Canonical form for exact matching: case, spacing and trailing ?.! don't matter."""
    text = _WHITESPACE.sub(" ", prompt.strip().lower())
    return _TRAILING_PUNCTUATION.sub("", text)


def exact_key(namespace: str, prompt: str) -> str:
    """Redis key pointing at the cache entry for this exact (normalised) prompt.

    Deliberately not under the "cache" prefix, so the vector index ignores it.
    """
    digest = hashlib.sha256(normalize_prompt(prompt).encode("utf-8")).hexdigest()[:32]
    return f"exact:{namespace}:{digest}"


def system_prompt_hash(system_prompt: str) -> str:
    return hashlib.sha256(system_prompt.strip().encode("utf-8")).hexdigest()[:16]


def build_namespace(request: ChatRequest) -> str:

    system_msgs = [m.content for m in request.messages if m.role == "system"]
    system_prompt = "\n".join(system_msgs)
    sp_hash = system_prompt_hash(system_prompt)

    options = request.options or None
    temperature = getattr(options, "temperature", 0.8)
    num_predict = getattr(options, "num_predict", None)

    raw = f"{sp_hash}:{request.model}:{temperature}:{num_predict}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def extract_user_prompt(request: ChatRequest) -> str:
    """The actual text we embed and match on — the latest user turn."""
    user_msgs = [m.content for m in request.messages if m.role == "user"]
    return user_msgs[-1] if user_msgs else ""
