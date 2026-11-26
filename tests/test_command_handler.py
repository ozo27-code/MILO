"""Tests for the MILO commands. Run from the project root:  python -m pytest"""

from types import SimpleNamespace

from backend.core.command_handler import CommandHandler
from backend.integrations.gemini_client import AIError


class FakeHardware:
    def __init__(self, connected):
        self.connected = connected
        self.sent = []

    def summary(self):
        return "connected" if self.connected else "not connected (waiting)"

    def details(self):
        return self.summary()

    def send_display(self, text):
        if self.connected:
            self.sent.append(text)
        return self.connected


class FakeAI:
    model = "fake-model"

    def __init__(self, available=True, error=None):
        self.available = available
        self.error = error
        self.asked = []
        self.was_reset = False

    def ask(self, text):
        if self.error:
            raise AIError(self.error)
        self.asked.append(text)
        return "pong"

    def reset(self):
        self.was_reset = True


def make_handler(hardware=None, ai=None):
    app = SimpleNamespace(name="MILO", version="1.0.0", running=True, hardware=hardware, ai=ai)
    return CommandHandler(app)


def test_basic_commands():
    handler = make_handler()
    assert "Hello" in handler.handle("hello").output
    assert "MILO COMMANDS" in handler.handle("help").output
    assert "Current time" in handler.handle("time").output
    assert handler.handle("").output == ""


def test_exit_and_quit():
    handler = make_handler()
    assert handler.handle("exit").exit
    assert handler.handle("QUIT").exit


def test_unknown_command_without_ai():
    assert "don't understand" in make_handler().handle("banana").output


def test_unknown_command_with_ai_off_shows_hint():
    output = make_handler(ai=FakeAI(available=False)).handle("banana").output
    assert "don't understand" in output and "GEMINI_API_KEY" in output


def test_text_goes_to_the_ai():
    ai = FakeAI()
    output = make_handler(ai=ai).handle("  What is Python?  ").output
    assert output == "MILO > pong"
    assert ai.asked == ["What is Python?"]


def test_ai_error_is_shown_not_raised():
    output = make_handler(ai=FakeAI(error="rate limit")).handle("hi").output
    assert "Sorry" in output and "rate limit" in output


def test_reset_clears_conversation():
    ai = FakeAI()
    make_handler(ai=ai).handle("reset")
    assert ai.was_reset


def test_status_lines():
    out = make_handler().handle("status").output
    assert "ESP32: hardware server disabled" in out and "AI: off" in out
    out = make_handler(FakeHardware(True), FakeAI()).handle("status").output
    assert "ESP32: connected" in out and "AI: ready (fake-model)" in out
    assert "no GEMINI_API_KEY" in make_handler(ai=FakeAI(False)).handle("status").output


def test_say_keeps_letter_case():
    hardware = FakeHardware(True)
    make_handler(hardware).handle("say Hello Milo")
    assert hardware.sent == ["Hello Milo"]


def test_say_without_esp32():
    assert "No ESP32" in make_handler(FakeHardware(False)).handle("say hi").output
    assert "Usage" in make_handler(FakeHardware(True)).handle("say").output
