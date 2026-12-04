from app.models.schemas import ChatResponse, ChatResponseMessage


def test_bypass_status_is_allowed():
    # Creative prompts skip the cache; this status used to fail validation and return a 500.
    r = ChatResponse(created_at="now", message=ChatResponseMessage(role="assistant", content="x"),
                     cache_status="bypass")
    assert r.cache_status == "bypass"
