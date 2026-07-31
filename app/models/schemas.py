"""
Request/response models.

The request model mirrors Ollama's /api/chat contract so existing
Ollama-compatible applications can use this proxy without changes.

The response model includes additional semantic cache metadata.
"""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


# ==========================================================
# Chat Request Models
# ==========================================================

class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatOptions(BaseModel):
    temperature: Optional[float] = 0.8
    num_predict: Optional[int] = None


class ChatRequest(BaseModel):
    model: str = Field(
        ...,
        description="Logical model/provider name (e.g. gemini, llama3.1:8b)",
    )

    messages: List[ChatMessage]

    stream: bool = False

    options: ChatOptions = Field(default_factory=ChatOptions)


# ==========================================================
# Chat Response Models
# ==========================================================

class ChatResponseMessage(BaseModel):
    role: Literal["assistant"]
    content: str


class ChatResponse(BaseModel):
    provider: Literal[
        "gemini",
        "ollama",
        "openai",
        "anthropic",
    ] = "gemini"

    created_at: str

    message: ChatResponseMessage

    done: bool = True

    total_duration: Optional[int] = None

    prompt_eval_count: Optional[int] = None

    eval_count: Optional[int] = None

    cache_status: Literal["hit", "miss"] = "miss"

    similarity_score: Optional[float] = None


# ==========================================================
# Cache Invalidation
# ==========================================================

class InvalidationRequest(BaseModel):
    prefix: Optional[str] = None
    tag: Optional[str] = None
    system_prompt_hash: Optional[str] = None
    model: Optional[str] = None


# ==========================================================
# Threshold Evaluation
# ==========================================================

class ThresholdTestRequest(BaseModel):
    thresholds: List[float] = Field(
        default_factory=lambda: [
            0.90,
            0.93,
            0.95,
            0.97,
            0.98,
        ]
    )