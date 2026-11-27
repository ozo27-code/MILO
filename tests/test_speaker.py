"""Tests for the voice output using fakes (no internet, no sound)."""

from types import SimpleNamespace

import pytest

from backend.audio.speaker import Speaker
from backend.audio.tts import EdgeTTS, SpeechError
from backend.core.command_handler import CommandHandler


class FakePlayer:
    def __init__(self):
        self.played = []

    def play(self, mp3):
        self.played.append(mp3)


def make_tts(synth=None):
    return EdgeTTS("ar-voice", "en-voice", synth=synth or (lambda text, voice: b"MP3:" + voice.encode()))


def test_arabic_text_uses_arabic_voice():
    tts = make_tts()
    assert tts.pick_voice("مرحبا") == "ar-voice"
    assert tts.pick_voice("Hello") == "en-voice"


def test_synthesize_returns_audio():
    assert make_tts().synthesize("Hello") == b"MP3:en-voice"


def test_empty_text_is_an_error():
    with pytest.raises(SpeechError, match="nothing"):
        make_tts().synthesize("   ")


def test_network_failure_becomes_speech_error():
    def broken(text, voice):
        raise OSError("no route")
    with pytest.raises(SpeechError, match="internet"):
        make_tts(broken).synthesize("Hello")


def test_empty_audio_is_an_error():
    with pytest.raises(SpeechError, match="no audio"):
        make_tts(lambda text, voice: b"").synthesize("Hello")


def test_speaker_plays_audio():
    player = FakePlayer()
    speaker = Speaker(make_tts(), player)
    speaker.speak_async("Hello").join(timeout=2)
    assert player.played == [b"MP3:en-voice"]


def test_speaker_off_does_nothing():
    player = FakePlayer()
    speaker = Speaker(make_tts(), player, enabled=False)
    assert speaker.speak_async("Hello") is None
    assert player.played == []


def test_speaker_reports_errors_instead_of_crashing():
    errors = []
    def broken(text, voice):
        raise OSError("down")
    speaker = Speaker(make_tts(broken), FakePlayer(), on_error=errors.append)
    speaker.speak_async("Hello").join(timeout=2)
    assert len(errors) == 1 and "internet" in errors[0]


# ---- the commands -------------------------------------------------------
class FakeSpeaker:
    def __init__(self, enabled=True):
        self.enabled = enabled


def make_handler(speaker=None, ai=None):
    app = SimpleNamespace(name="MILO", version="1.0.0", running=True,
                          hardware=None, ai=ai, speaker=speaker)
    return CommandHandler(app)


def test_speak_command_asks_app_to_say_the_text():
    result = make_handler(FakeSpeaker()).handle("speak Hello Milo")
    assert result.speak == "Hello Milo"


def test_speak_command_when_voice_off():
    result = make_handler(FakeSpeaker(False)).handle("speak hi")
    assert result.speak == "" and "voice on" in result.output


def test_voice_on_off():
    speaker = FakeSpeaker(True)
    handler = make_handler(speaker)
    assert "off" in handler.handle("voice off").output and not speaker.enabled
    assert "on" in handler.handle("voice on").output and speaker.enabled
    assert "Usage" in handler.handle("voice banana").output


def test_ai_reply_is_also_spoken():
    class AI:
        available = True
        model = "m"
        def ask(self, text):
            return "pong"
    result = make_handler(FakeSpeaker(), AI()).handle("ping")
    assert result.output == "MILO > pong" and result.speak == "pong"


def test_status_shows_voice():
    assert "Voice: on" in make_handler(FakeSpeaker(True)).handle("status").output
    assert "Voice: not available" in make_handler().handle("status").output
