"""Text-to-speech using Gemini Native Audio with persistent HTTPS connection."""

import asyncio
import base64
import http.client
import io
import json
import os
import re
import threading
from typing import Callable, Optional
import urllib.request
import wave


class SpeechError(Exception):
    """Raised when speech could not be made or played. The message is safe to show."""


_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_UNSAFE_CHARS = re.compile(r"[*_#`~>|&<$^\\]+")


def _clean_for_speech(text: str) -> str:
    cleaned = _UNSAFE_CHARS.sub(" ", text)
    return re.sub(r"\s+", " ", cleaned).strip()


def _format_tts_prompt(text: str) -> str:
    """Wrap text in quotes so Gemini TTS vocalizes it verbatim instead of treating it as chat."""
    safe_quote = text.replace('"', "'").strip()
    return (
        "Read the exact text inside the quotes out loud naturally "
        "without answering or adding words:\n"
        f'"{safe_quote}"'
    )


def _pcm_to_wav(pcm_data: bytes, sample_rate: int = 24000) -> bytes:
    """Wrap raw 16-bit mono PCM bytes in a standard WAV header for Windows playback."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm_data)
    return buf.getvalue()


def _edge_synth(text: str, voice: str) -> bytes:
    """Fallback synthesizer using Microsoft's online voices (edge-tts)."""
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
    def __init__(
        self,
        voice_ar: str,
        voice_en: str,
        synth: Optional[Callable[[str, str], bytes]] = None,
    ):
        self.voice_ar = voice_ar
        self.voice_en = voice_en
        self._synth = synth or _edge_synth

    def pick_voice(self, text: str) -> str:
        return self.voice_ar if _ARABIC.search(text) else self.voice_en

    def synthesize(self, text: str) -> bytes:
        """Return MP3 bytes for the text."""
        text = _clean_for_speech(text)
        if not text:
            raise SpeechError("nothing to say")
        voice = self.pick_voice(text)
        try:
            audio = self._synth(text, voice)
        except SpeechError:
            raise
        except Exception as error:
            raise SpeechError(
                "could not reach the voice service "
                f"(check your internet): {str(error)[:150]}") from error
        if not audio:
            raise SpeechError(f"no audio came back (is the voice name '{voice}' correct?)")
        return audio


class GeminiTTS:
    """Expressive male voice via Gemini Native Audio with Keep-Alive connection reuse."""

    HOST = "generativelanguage.googleapis.com"
    TTS_MODEL = "gemini-2.5-flash-preview-tts"

    def __init__(
        self,
        api_key: str,
        voice_name: str = "Fenrir",
        fallback: Optional[EdgeTTS] = None,
        client=None,
    ):
        self.api_key = api_key
        self.voice_name = voice_name
        self.fallback = fallback
        self._client = client
        self._conn: Optional[http.client.HTTPSConnection] = None
        self._conn_lock = threading.Lock()

    def warmup(self) -> None:
        """Pre-establish TLS connection in the background so the first reply is fast."""
        with self._conn_lock:
            try:
                if self._conn is None:
                    self._conn = http.client.HTTPSConnection(self.HOST, timeout=15)
                self._conn.connect()
            except Exception:
                self._conn = None

    def _post_json(self, path: str, body_bytes: bytes, headers: dict) -> tuple[int, bytes]:
        with self._conn_lock:
            for attempt in range(2):
                try:
                    if self._conn is None:
                        self._conn = http.client.HTTPSConnection(self.HOST, timeout=15)
                    self._conn.request("POST", path, body=body_bytes, headers=headers)
                    resp = self._conn.getresponse()
                    status = resp.status
                    raw = resp.read()
                    return status, raw
                except (http.client.HTTPException, OSError):
                    if self._conn is not None:
                        try:
                            self._conn.close()
                        except Exception:
                            pass
                        self._conn = None
                    if attempt == 1:
                        raise
        raise SpeechError("connection failed")

    def _request_audio(self, prompt_text: str) -> tuple[bytes, str]:
        if not self.api_key:
            raise SpeechError("missing GEMINI_API_KEY")

        path = f"/v1beta/models/{self.TTS_MODEL}:generateContent"
        payload = json.dumps({
            "contents": [{"parts": [{"text": prompt_text}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {
                            "voiceName": self.voice_name,
                        }
                    }
                },
            },
        }).encode("utf-8")

        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
            "Connection": "keep-alive",
        }

        status, raw = self._post_json(path, payload, headers)
        if status >= 400:
            detail = raw.decode("utf-8", errors="ignore")
            raise SpeechError(f"HTTP {status}: {detail[:180]}")

        data = json.loads(raw.decode("utf-8"))
        pcm_chunks = bytearray()
        finish_reason = "UNKNOWN"

        for candidate in data.get("candidates", []):
            finish_reason = candidate.get("finishReason", finish_reason)
            for part in candidate.get("content", {}).get("parts", []):
                inline = part.get("inlineData") or part.get("inline_data") or {}
                b64_audio = inline.get("data")
                if b64_audio:
                    pcm_chunks += base64.b64decode(b64_audio)

        wav_bytes = _pcm_to_wav(bytes(pcm_chunks)) if pcm_chunks else b""
        return wav_bytes, finish_reason

    def synthesize(self, text: str) -> bytes:
        cleaned = _clean_for_speech(text)
        if not cleaned:
            raise SpeechError("nothing to say")

        eleven_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
        if eleven_key:
            try:
                return _elevenlabs_synth(cleaned, eleven_key)
            except Exception as err:
                print(f"\n[VOICE] ElevenLabs fallback: {err}")

        try:
            audio, reason = self._request_audio(_format_tts_prompt(cleaned))
            if not audio:
                statement = cleaned.replace("؟", ".").replace("?", ".").replace('"', "'").strip()
                audio, reason = self._request_audio(f'Say verbatim: "{statement}"')
            if audio:
                return audio
            raise SpeechError(f"empty audio from Gemini TTS (finishReason={reason})")
        except Exception as error:
            if self.fallback is not None:
                print(f"\n[VOICE] Gemini TTS fallback -> EdgeTTS: {error}")
                return self.fallback.synthesize(cleaned)
            if isinstance(error, SpeechError):
                raise
            raise SpeechError(f"Gemini TTS error: {error}") from error


def _elevenlabs_synth(text: str, api_key: str) -> bytes:
    """Optional ultra-realistic male voice via ElevenLabs free tier."""
    voice_id = os.getenv("ELEVENLABS_VOICE_ID", "pNInz6obpgDQGcFmaJgB").strip()
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    payload = json.dumps({
        "text": text,
        "model_id": "eleven_flash_v2_5",
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.read()