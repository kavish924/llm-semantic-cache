

from typing import List, Literal, Optional

from pydantic import BaseModel, Field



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

    # The model name the client asked for (echoed back, as Ollama does).
    model: Optional[str] = None

    created_at: str

    message: ChatResponseMessage

    done: bool = True

    total_duration: Optional[int] = None

    prompt_eval_count: Optional[int] = None

    eval_count: Optional[int] = None

    cache_status: Literal["hit", "miss", "bypass"] = "miss"

    similarity_score: Optional[float] = None

    # The cache namespace used (hash of system prompt, model and options).
    namespace: Optional[str] = None




class InvalidationRequest(BaseModel):
    prefix: Optional[str] = None
    tag: Optional[str] = None
    system_prompt_hash: Optional[str] = None
    model: Optional[str] = None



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

    min_hit_retention: float = Field(
        default=0.9,
        gt=0.0,
        le=1.0,
        description=(
            "The recommended threshold is the strictest one that still keeps this "
            "share of the hits the loosest tested threshold would get."
        ),
    )