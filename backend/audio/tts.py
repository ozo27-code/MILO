"""Text-to-speech: turns text into MP3 audio using Microsoft's online voices (edge-tts).

Needs internet. No API key is required.
Only this file knows about edge-tts, so it is easy to replace later (for example by Gemini).
"""

import asyncio
import re
from typing import Callable, Optional


class SpeechError(Exception):
    """Raised when speech could not be made or played. The message is safe to show."""


_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")


def _edge_synth(text: str, voice: str) -> bytes:
    """Ask Microsoft for the MP3 of `text`. Real network call."""
    try:
        import edge_tts
    except ImportError as error:
        raise SpeechError(
            "the 'edge-tts' package is not installed (run: pip install edge-tts)") from error

    async def run() -> bytes:
        data = bytearray()
        async for chunk in edge_tts.Communicate(text, voice).stream():
            if chunk["type"] == "audio":
                data += chunk["data"]
        return bytes(data)

    return asyncio.run(run())


class EdgeTTS:
    def __init__(self, voice_ar: str, voice_en: str,
                 synth: Optional[Callable[[str, str], bytes]] = None):
        self.voice_ar = voice_ar
        self.voice_en = voice_en
        self._synth = synth or _edge_synth  # a fake can be injected (used by the tests)

    def pick_voice(self, text: str) -> str:
        return self.voice_ar if _ARABIC.search(text) else self.voice_en

    def synthesize(self, text: str) -> bytes:
        """Return MP3 bytes for the text."""
        text = text.strip()
        if not text:
            raise SpeechError("nothing to say")
        voice = self.pick_voice(text)
        try:
            audio = self._synth(text, voice)
        except SpeechError:
            raise
        except Exception as error:
            raise SpeechError(
                "could not reach the Microsoft voice service "
                f"(check your internet): {str(error)[:150]}") from error
        if not audio:
            raise SpeechError(f"no audio came back (is the voice name '{voice}' correct?)")
        return audio
