from backend.conversation import fallback
from backend.conversation.engine import ConversationEngine

CTX = dict(epi=0.2, state="stress", emotion="Fear", stress=0.8, hr=104)


def test_intents_match_word_forms():
    assert fallback.detect_intent("I feel so overwhelmed") == "grounding"
    assert fallback.detect_intent("I'm stressed about the EVA") == "stress"
    assert fallback.detect_intent("I feel lonely tonight") == "lonely"
    assert fallback.detect_intent("help me breathe") == "breathing"
    assert fallback.detect_intent("how am I doing?") == "status"


def test_breathing_returns_action():
    assert fallback.respond("I'm having a panic attack", CTX)["action"] == "breathing"


def test_status_uses_context_and_hedges():
    t = fallback.status_text(CTX)
    assert "0.20" in t and "estimate" in t.lower()


def test_status_without_data():
    assert "enough sensor data" in fallback.status_text(dict(epi=None))


def test_crisis_language_escalates():
    r = fallback.respond("I want to end my life", CTX)
    assert r["crisis"] and "flight surgeon" in r["text"]


def test_engine_falls_back_offline(monkeypatch):
    e = ConversationEngine()
    monkeypatch.setattr(e, "ollama_available", lambda force=False: False)
    r = e.reply("I'm worried about tomorrow", CTX)
    assert r["engine"] == "rule-based" and r["text"]


def test_quick_actions():
    e = ConversationEngine()
    assert e.quick("breathing", CTX)["action"] == "breathing"
    for k in ("grounding", "status", "motivation"):
        assert e.quick(k, CTX)["text"]
