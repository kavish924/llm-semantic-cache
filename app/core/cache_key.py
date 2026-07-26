"""
Phase 1.4 — Handle system prompt and parameters.

Two identical user prompts with different system prompts or temperature
settings must NOT share a cache entry. We hash the system prompt +
key generation params (temperature, num_predict, model) into a
"namespace" that scopes every similarity search, so the vector lookup
only ever compares against entries from the same namespace.
"""
import hashlib

from app.models.schemas import ChatRequest


def system_prompt_hash(system_prompt: str) -> str:
    return hashlib.sha256(system_prompt.strip().encode("utf-8")).hexdigest()[:16]


def build_namespace(request: ChatRequest) -> str:
    """
    Namespace = hash of (system_prompt + model + temperature + num_predict).
    Used as a Redis key prefix / tag so entries never cross-contaminate
    between different use cases.
    """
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
