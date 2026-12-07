import hashlib
import json
import re

from app.models.schemas import ChatRequest

_WHITESPACE = re.compile(r"\s+")


def normalize_prompt(prompt: str) -> str:
    """Canonical form for exact matching: only runs of whitespace are collapsed.

    Case and punctuation are kept on purpose: "ls -l" vs "ls -L" or "5!" vs "5?"
    are different questions. Looser matches are the semantic search's job.
    """
    return _WHITESPACE.sub(" ", prompt.strip())


def exact_key(namespace: str, prompt: str) -> str:
    """Redis key pointing at the cache entry for this exact (normalised) prompt.

    Deliberately not under the "cache" prefix, so the vector index ignores it.
    """
    digest = hashlib.sha256(normalize_prompt(prompt).encode("utf-8")).hexdigest()[:32]
    return f"exact:{namespace}:{digest}"


def system_prompt_hash(system_prompt: str) -> str:
    return hashlib.sha256(system_prompt.strip().encode("utf-8")).hexdigest()[:16]


def _last_user_index(request: ChatRequest) -> int | None:
    for i in range(len(request.messages) - 1, -1, -1):
        if request.messages[i].role == "user":
            return i
    return None


def conversation_history(request: ChatRequest) -> list[tuple[str, str]]:
    """Every non-system turn except the latest user message, in order."""
    last = _last_user_index(request)
    return [
        (m.role, m.content)
        for i, m in enumerate(request.messages)
        if m.role != "system" and i != last
    ]


def build_namespace(request: ChatRequest) -> str:
    """Requests share cached answers only within the same namespace.

    It covers the system prompt, model, options and, for multi-turn requests, the
    earlier turns: "What is its population?" means different things after
    "Tell me about Paris" and "Tell me about Tokyo", so those must not share answers.
    """
    system_msgs = [m.content for m in request.messages if m.role == "system"]
    system_prompt = "\n".join(system_msgs)
    sp_hash = system_prompt_hash(system_prompt)

    options = request.options or None
    temperature = getattr(options, "temperature", 0.8)
    num_predict = getattr(options, "num_predict", None)

    raw = f"{sp_hash}:{request.model}:{temperature}:{num_predict}"

    history = conversation_history(request)
    if history:
        # Only appended when there is history, so single-turn requests keep the
        # namespace they always had and existing cache entries stay reachable.
        history_hash = hashlib.sha256(json.dumps(history).encode("utf-8")).hexdigest()[:16]
        raw += f":{history_hash}"

    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def extract_user_prompt(request: ChatRequest) -> str:
    """The actual text we embed and match on — the latest user turn."""
    last = _last_user_index(request)
    return request.messages[last].content if last is not None else ""
