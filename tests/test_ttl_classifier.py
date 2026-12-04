from app.core.ttl_classifier import classify_ttl


def test_python():
    assert classify_ttl("Explain Python")[0] == "medium"


def test_weather():
    assert classify_ttl("Weather today")[0] == "short"


def test_poem():
    assert classify_ttl("Write a poem")[0] == "none"


def test_history():
    assert classify_ttl("Who invented the telephone?")[0] == "long"


def test_code_topic_gets_medium_ttl():
    assert classify_ttl("Who invented Python?")[0] == "medium"