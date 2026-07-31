
import hashlib

from app.models.schemas import ChatRequest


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
