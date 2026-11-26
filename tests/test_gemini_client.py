"""Tests for the Gemini wrapper using a fake client (no internet, no API key)."""

import pytest

from backend.integrations.gemini_client import AIError, GeminiChat


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeChat:
    def __init__(self, answers):
        self.answers = list(answers)
        self.sent = []

    def send_message(self, text):
        self.sent.append(text)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return FakeResponse(answer)


class FakeClient:
    def __init__(self, answers):
        self.created = []
        self._answers = answers
        self.chats = self

    def create(self, model, config):
        self.created.append((model, config))
        self.chat = FakeChat(self._answers)
        return self.chat


def make_ai(answers, **kwargs):
    client = FakeClient(answers)
    return GeminiChat("key", "model-x", "Be short.", client=client), client


def test_ask_returns_reply_and_keeps_one_chat():
    ai, client = make_ai(["Hi!", "  Fine.  "])
    assert ai.ask("hello") == "Hi!"
    assert ai.ask("how are you") == "Fine."
    assert len(client.created) == 1
    assert client.created[0] == ("model-x", {"system_instruction": "Be short."})
    assert client.chat.sent == ["hello", "how are you"]


def test_reset_starts_a_new_chat():
    ai, client = make_ai(["a"])
    ai.ask("one")
    ai.reset()
    client._answers = ["b"]
    ai.ask("two")
    assert len(client.created) == 2


def test_no_api_key():
    ai = GeminiChat("", "model-x", "prompt")
    assert not ai.available
    with pytest.raises(AIError, match="GEMINI_API_KEY"):
        ai.ask("hello")


def test_empty_reply_is_an_error():
    ai, _ = make_ai([""])
    with pytest.raises(AIError, match="empty"):
        ai.ask("hello")


@pytest.mark.parametrize("raw_error, expected", [
    ("429 RESOURCE_EXHAUSTED quota", "rate limit"),
    ("404 NOT_FOUND model", "list_models"),
    ("400 API key not valid", "API key was rejected"),
    ("503 UNAVAILABLE overloaded", "503"),
])
def test_errors_are_explained(raw_error, expected):
    ai, _ = make_ai([Exception(raw_error)])
    with pytest.raises(AIError, match=expected):
        ai.ask("hello")
