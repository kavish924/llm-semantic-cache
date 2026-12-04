from app.core.cache_key import build_namespace, extract_user_prompt, system_prompt_hash
from app.models.schemas import ChatRequest, ChatMessage, ChatOptions


def _req(system=None, user="hello", model="llama3.1:8b", temperature=0.8):
    messages = []
    if system:
        messages.append(ChatMessage(role="system", content=system))
    messages.append(ChatMessage(role="user", content=user))
    return ChatRequest(model=model, messages=messages, options=ChatOptions(temperature=temperature))


def test_same_inputs_same_namespace():
    r1 = _req(system="You are a helpful assistant")
    r2 = _req(system="You are a helpful assistant")
    assert build_namespace(r1) == build_namespace(r2)


def test_different_system_prompt_different_namespace():
    r1 = _req(system="You are a pirate")
    r2 = _req(system="You are a lawyer")
    assert build_namespace(r1) != build_namespace(r2)


def test_different_temperature_different_namespace():
    r1 = _req(temperature=0.2)
    r2 = _req(temperature=0.9)
    assert build_namespace(r1) != build_namespace(r2)


def test_extract_user_prompt_gets_latest_user_turn():
    req = _req(user="what is redis?")
    assert extract_user_prompt(req) == "what is redis?"


def test_system_prompt_hash_is_deterministic():
    assert system_prompt_hash("hello") == system_prompt_hash("hello")
    assert system_prompt_hash("hello") != system_prompt_hash("world")


def test_normalize_prompt_ignores_case_spacing_and_trailing_punctuation():
    from app.core.cache_key import normalize_prompt

    assert normalize_prompt("  What is   Redis? ") == "what is redis"
    assert normalize_prompt("WHAT IS REDIS!!") == "what is redis"
    assert normalize_prompt("what is redis") != normalize_prompt("what is python")


def test_exact_key_is_scoped_by_namespace_and_outside_index_prefix():
    from app.core.cache_key import exact_key

    assert exact_key("ns", "What is Redis?") == exact_key("ns", "what is redis")
    assert exact_key("ns", "What is Redis?") != exact_key("other", "What is Redis?")
    assert exact_key("ns", "x").startswith("exact:ns:")
