"""Text-to-speech: Gemini Native Audio (Primary -> Backup) -> ElevenLabs -> EdgeTTS."""

import asyncio
import base64
import http.client
import io
import json
import os
import re
import threading
import time
from typing import Callable, Optional
import urllib.request
import wave


class SpeechError(Exception):
    """Raised when speech could not be made or played. The message is safe to show."""


_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_UNSAFE_CHARS = re.compile(r"[*_#`~>|&<$^\\]+")

# تحويل الأرقام لـ نطق عربي واضح لما تكون الجملة عربية عشان متتنطقش هيروغليفي
_ONES = ["صفر", "واحد", "اتنين", "تلاتة", "أربعة", "خمسة", "ستة", "سبعة", "تمانية", "تسعة"]
_TEENS = ["عشرة", "حداشر", "اتناشر", "تلتاشر", "أربعتاشر", "خمستاشر", "ستاشر", "سبعتاشر", "تمنتاشر", "تسعتاشر"]
_TENS = ["", "", "عشرين", "تلاتين", "أربعين", "خمسين", "ستين", "سبعين", "تمانين", "تسعين"]
_HUNDREDS = ["", "مية", "ميتين", "تلتمية", "ربعمية", "خمسمية", "ستمية", "سبعمية", "تمنمية", "تسعمية"]


def _int_to_egyptian_ar(n: int) -> str:
    if n < 0:
        return "سالب " + _int_to_egyptian_ar(-n)
    if n < 10:
        return _ONES[n]
    if n < 20:
        return _TEENS[n - 10]
    if n < 100:
        t, o = divmod(n, 10)
        return f"{_ONES[o]} و{_TENS[t]}" if o else _TENS[t]
    if n < 1000:
        h, rem = divmod(n, 100)
        if rem == 0:
            return _HUNDREDS[h]
        return f"{_HUNDREDS[h]} و{_int_to_egyptian_ar(rem)}"
    if n < 10000:
        th, rem = divmod(n, 1000)
        if th == 1:
            th_str = "ألف"
        elif th == 2:
            th_str = "ألفين"
        elif 3 <= th <= 10:
            th_str = f"{_ONES[th]} آلاف"
        else:
            th_str = f"{_int_to_egyptian_ar(th)} ألف"
        return f"{th_str} و{_int_to_egyptian_ar(rem)}" if rem else th_str
    return str(n)


def _normalize_mixed_arabic_text(text: str) -> str:
    """Make numbers, percentages, and decimals read cleanly inside Arabic sentences."""
    if not _ARABIC.search(text):
        return text

    # تحويل الأرقام الهندية (٠١٢٣) لأرقام عادية الأول
    hindi_to_en = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
    text = text.translate(hindi_to_en)

    # النسب المئوية: 50% -> خمسين في المية
    text = re.sub(
        r"\b(\d{1,4})\s*%",
        lambda m: f"{_int_to_egyptian_ar(int(m.group(1)))} في المية",
        text,
    )

    # الأرقام العشرية: 3.5 -> تلاتة ونص / 4.2 -> أربعة فاصلة اتنين
    def _dec_repl(m: re.Match) -> str:
        whole = int(m.group(1))
        frac = m.group(2)
        if frac == "5":
            return f"{_int_to_egyptian_ar(whole)} ونص"
        return f"{_int_to_egyptian_ar(whole)} فاصلة {_int_to_egyptian_ar(int(frac))}"

    text = re.sub(r"\b(\d{1,4})\.(\d{1,2})\b", _dec_repl, text)

    # فصل الـ "الـ" العربية عن الكلمة الإنجليزي (زي: الـSpotify أو الSpotify -> ال Spotify)
    text = re.sub(r"\bالـ?([A-Za-z]{2,})", r"ال \1", text)

    # إحاطة الكلمات الإنجليزي وسط العربي بـ "..." عشان محرك الصوت يبدّل النطق للإنجليزي في الكلمة دي بس
    text = re.sub(
        r"(?<=[\u0600-\u06FF\s])([A-Za-z][A-Za-z0-9\-\+']*(?:\s+[A-Za-z][A-Za-z0-9\-\+']*){0,3})(?=[\u0600-\u06FF\s،.!?؟]|$)",
        lambda m: f' "{m.group(1).strip()}" ',
        text,
    )
    text = re.sub(r"\s+", " ", text).strip()

    # الأرقام الصحيحة من 0 لـ 9999 وسط الكلام العربي
    text = re.sub(
        r"\b(\d{1,4})\b",
        lambda m: _int_to_egyptian_ar(int(m.group(1))),
        text,
    )
    return text


def _clean_for_speech(text: str) -> str:
    # شيل تاجات المشاعر زي [HAPPY] أو [SARCASTIC] لو اتسربت للنطق
    cleaned = re.sub(r"\[[A-Z_]+\]", " ", text)
    cleaned = _UNSAFE_CHARS.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return _normalize_mixed_arabic_text(cleaned)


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
    """Unlimited free fallback synthesizer using Microsoft's online voices (edge-tts)."""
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
    """Primary Gemini Native Audio (Primary + Backup keys) -> ElevenLabs -> EdgeTTS."""

    HOST = "generativelanguage.googleapis.com"
    TTS_MODEL = "gemini-2.5-flash-preview-tts"
    VOICE_LOCK_INSTRUCTION = (
        "You are MILO, an adult Egyptian male speaker. Read the text aloud verbatim in a steady, "
        "natural, warm Egyptian Arabic male voice. When English brand names or technical terms appear "
        "inside an Arabic sentence, pronounce them smoothly and clearly without distorting the Arabic "
        "flow or switching to a robotic accent. Never switch to a female voice, never change pitch "
        "mid-sentence, and never reply to the text."
    )

    def __init__(
        self,
        api_key: str,
        voice_name: str = "Fenrir",
        fallback: Optional[EdgeTTS] = None,
        client=None,
        backup_api_key: str = "",
    ):
        primary = os.getenv("GEMINI_TTS_API_KEY", "").strip() or api_key.strip()
        backup = (
            backup_api_key.strip()
            or os.getenv("GEMINI_TTS_BACKUP_API_KEY", "").strip()
            or os.getenv("GEMINI_BACKUP_API_KEY", "").strip()
        )
        env_multi = [
            k.strip() for k in os.getenv("GEMINI_TTS_KEYS", "").split(",") if k.strip()
        ]

        self.api_keys: list[str] = []
        for key in (primary, backup, *env_multi):
            if key and key not in self.api_keys:
                self.api_keys.append(key)

        self.api_key = self.api_keys[0] if self.api_keys else ""
        self.voice_name = voice_name
        self.fallback = fallback
        self._client = client
        self._conn: Optional[http.client.HTTPSConnection] = None
        self._conn_lock = threading.Lock()
        self._cooldowns: dict[str, float] = {}
        self._eleven_cooldown_until: float = 0.0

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

    def _request_audio(self, text_to_read: str, api_key: str) -> tuple[bytes, str]:
        if not api_key:
            raise SpeechError("missing GEMINI_API_KEY")

        path = f"/v1beta/models/{self.TTS_MODEL}:generateContent"
        payload = json.dumps({
            "systemInstruction": {
                "parts": [{"text": self.VOICE_LOCK_INSTRUCTION}]
            },
            "contents": [{"parts": [{"text": text_to_read}]}],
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
            "x-goog-api-key": api_key,
            "Connection": "keep-alive",
        }

        status, raw = self._post_json(path, payload, headers)
        if status == 429:
            self._cooldowns[api_key] = time.monotonic() + 300.0
            raise SpeechError("QUOTA_429")
        if status >= 400:
            detail = raw.decode("utf-8", errors="ignore")
            raise SpeechError(f"HTTP {status}: {detail[:120]}")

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

        now = time.monotonic()
        eleven_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
        has_eleven = bool(eleven_key and now >= self._eleven_cooldown_until)

        active_keys = [k for k in self.api_keys if now >= self._cooldowns.get(k, 0.0)]
        last_error: Optional[Exception] = None

        for idx, key in enumerate(active_keys):
            key_label = "Primary" if key == self.api_key else f"Backup #{idx}"
            try:
                audio, reason = self._request_audio(cleaned, api_key=key)
                if not audio:
                    statement = cleaned.replace("؟", ".").replace("?", ".").strip()
                    prefix = (
                        "اقرأ النص التالي بصوت شاب مصري طبيعي وثابت:"
                        if _ARABIC.search(statement)
                        else "Read aloud in a steady male voice:"
                    )
                    audio, reason = self._request_audio(f"{prefix} {statement}", api_key=key)
                if audio:
                    return audio
                last_error = SpeechError(f"{key_label} empty audio (finishReason={reason})")
            except Exception as error:
                last_error = error
                next_target = (
                    "next Gemini key"
                    if idx + 1 < len(active_keys)
                    else ("ElevenLabs" if has_eleven else "EdgeTTS")
                )
                if "QUOTA_429" in str(error):
                    print(f"\n[VOICE] Gemini {key_label} key quota reached -> switching to {next_target}...")
                else:
                    print(f"\n[VOICE] Gemini {key_label} key failed -> switching to {next_target}...")

        if has_eleven:
            try:
                return _elevenlabs_synth(cleaned, eleven_key)
            except Exception as err:
                self._eleven_cooldown_until = now + 600.0
                print(f"\n[VOICE] ElevenLabs failed/quota -> falling back to EdgeTTS ({str(err)[:60]})")

        if self.fallback is not None:
            return self.fallback.synthesize(cleaned)
        raise SpeechError(f"TTS error: {last_error}")


def _elevenlabs_synth(text: str, api_key: str) -> bytes:
    """Backup realistic male voice via ElevenLabs (used only when Gemini keys are exhausted)."""
    voice_id = os.getenv("ELEVENLABS_VOICE_ID", "pNInz6obpgDQGcFmaJgB").strip()
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    payload = json.dumps({
        "text": text,
        "model_id": "eleven_flash_v2_5",
        "voice_settings": {"stability": 0.55, "similarity_boost": 0.75},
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

