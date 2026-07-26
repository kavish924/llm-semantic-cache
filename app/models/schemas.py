"""
Request/response models. Deliberately shaped to match Ollama's native
/api/chat contract so any app using Ollama can point its base URL at
this proxy with zero code changes.
"""
from typing import List, Optional, Literal
from pydantic import BaseModel
from pydantic import Field


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatOptions(BaseModel):
    temperature: Optional[float] = 0.8
    num_predict: Optional[int] = None  # Ollama's equivalent of max_tokens


class ChatRequest(BaseModel):
    model: str = Field(..., description="Ollama model tag, e.g. llama3.1:8b")
    messages: List[ChatMessage]
    stream: bool = False
    options: ChatOptions = Field(default_factory=ChatOptions)


class ChatResponseMessage(BaseModel):
    role: str
    content: str


class ChatResponse(BaseModel):
    provider: Literal[
    "ollama",
    "openai",
    "anthropic"
] = "ollama"
    created_at: str
    message: ChatResponseMessage
    done: bool = True
    total_duration: Optional[int] = None
    prompt_eval_count: Optional[int] = None
    eval_count: Optional[int] = None
    
    cache_status: Literal["hit", "miss"] = "miss"
    similarity_score: Optional[float] = None


class InvalidationRequest(BaseModel):
    prefix: Optional[str] = None
    tag: Optional[str] = None
    system_prompt_hash: Optional[str] = None
    model: Optional[str] = None


class ThresholdTestRequest(BaseModel):
    thresholds: List[float] = [0.90, 0.93, 0.95, 0.97, 0.98]
