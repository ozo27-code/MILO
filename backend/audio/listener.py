"""Microphone listener supporting both ESP32 I2S mic and laptop fallback mic."""

import time
from typing import Optional


class MicError(Exception):
    """Raised when microphone recording or transcription fails."""


class MicListener:
    SAMPLE_RATE = 16000
    BLOCK_MS = 100

    def __init__(self, pause_seconds: float = 0.75, hardware=None):
        self.pause_seconds = pause_seconds
        self.hardware = hardware
        self._noise_floor: Optional[float] = None

    def listen_once(
        self,
        timeout: Optional[float] = None,
        stop_check=None,
    ) -> Optional[str]:
        """Record one spoken utterance and transcribe it to text.

        Returns None if `timeout` elapses with silence or `stop_check()` becomes True.
        """
        try:
            import numpy as np
            import speech_recognition as sr
        except ImportError as error:
            raise MicError(
                "Missing voice input packages. Run: pip install SpeechRecognition numpy"
            ) from error

        if self.hardware is not None and self.hardware.connected:
            return self._listen_from_esp32(np, sr, timeout, stop_check)
        return self._listen_from_laptop(np, sr, timeout, stop_check)

    def _listen_from_esp32(self, np, sr, timeout: Optional[float], stop_check) -> Optional[str]:
        block_bytes = int(self.SAMPLE_RATE * self.BLOCK_MS / 1000) * 2
        max_pause_blocks = max(1, int(self.pause_seconds * 1000 / self.BLOCK_MS))
        max_utterance_blocks = int(15.0 * 1000 / self.BLOCK_MS)

        # Drain old buffered audio so we always listen to real-time speech
        while True:
            stale = self.hardware.read_audio_chunk(timeout=0.0)
            if not stale:
                break

        frames: list[bytes] = []
        pre_roll: list[bytes] = []
        buf = bytearray()
        started = False
        silent_blocks = 0
        start_time = time.monotonic()

        if self._noise_floor is None:
            self._noise_floor = 120.0
        threshold = max(220.0, self._noise_floor * 2.0)

        while True:
            if stop_check and stop_check():
                return None
            if not self.hardware.connected:
                return None
            if not started and timeout is not None and (time.monotonic() - start_time) >= timeout:
                return None

            raw = self.hardware.read_audio_chunk(timeout=0.08)
            if not raw:
                continue
            buf.extend(raw)

            while len(buf) >= block_bytes:
                raw_bytes = bytes(buf[:block_bytes])
                del buf[:block_bytes]

                samples = np.frombuffer(raw_bytes, dtype=np.int16)
                energy = float(np.abs(samples).mean())

                if not started:
                    pre_roll.append(raw_bytes)
                    if len(pre_roll) > 6:
                        pre_roll.pop(0)

                    if energy > threshold:
                        started = True
                        frames.extend(pre_roll)
                        silent_blocks = 0
                    else:
                        self._noise_floor = 0.92 * self._noise_floor + 0.08 * max(60.0, min(energy, 400.0))
                        threshold = max(220.0, self._noise_floor * 2.0)
                else:
                    frames.append(raw_bytes)
                    if energy > threshold * 0.72:
                        silent_blocks = 0
                    else:
                        silent_blocks += 1

                    if silent_blocks >= max_pause_blocks or len(frames) >= max_utterance_blocks:
                        pcm_data = b"".join(frames)
                        audio_data = sr.AudioData(
                            pcm_data, sample_rate=self.SAMPLE_RATE, sample_width=2
                        )
                        return self._transcribe(sr, audio_data)

    def _listen_from_laptop(self, np, sr, timeout: Optional[float], stop_check) -> Optional[str]:
        try:
            import sounddevice as sd
        except ImportError as error:
            raise MicError("Missing sounddevice package. Run: pip install sounddevice") from error

        block_samples = int(self.SAMPLE_RATE * self.BLOCK_MS / 1000)
        max_pause_blocks = max(1, int(self.pause_seconds * 1000 / self.BLOCK_MS))
        max_utterance_blocks = int(15.0 * 1000 / self.BLOCK_MS)

        frames: list[bytes] = []
        pre_roll: list[bytes] = []
        started = False
        silent_blocks = 0
        start_time = time.monotonic()

        try:
            with sd.InputStream(
                samplerate=self.SAMPLE_RATE,
                channels=1,
                dtype="int16",
                blocksize=block_samples,
            ) as stream:
                if self._noise_floor is None:
                    calib = []
                    for _ in range(3):
                        chunk, _ = stream.read(block_samples)
                        calib.append(float(np.abs(chunk).mean()))
                    self._noise_floor = max(120.0, sum(calib) / len(calib))

                threshold = self._noise_floor * 2.2

                while True:
                    if stop_check and stop_check():
                        return None
                    if not started and timeout is not None and (time.monotonic() - start_time) >= timeout:
                        return None

                    chunk, _ = stream.read(block_samples)
                    raw_bytes = chunk.tobytes()
                    energy = float(np.abs(chunk).mean())

                    if not started:
                        pre_roll.append(raw_bytes)
                        if len(pre_roll) > 5:
                            pre_roll.pop(0)
                        if energy > threshold:
                            started = True
                            frames.extend(pre_roll)
                            silent_blocks = 0
                        else:
                            self._noise_floor = 0.95 * self._noise_floor + 0.05 * max(80.0, energy)
                            threshold = self._noise_floor * 2.2
                    else:
                        frames.append(raw_bytes)
                        if energy > threshold * 0.75:
                            silent_blocks = 0
                        else:
                            silent_blocks += 1
                        if silent_blocks >= max_pause_blocks or len(frames) >= max_utterance_blocks:
                            break
        except Exception as error:
            raise MicError(f"Microphone error: {error}") from error

        if not frames:
            return None
        pcm_data = b"".join(frames)
        audio_data = sr.AudioData(pcm_data, sample_rate=self.SAMPLE_RATE, sample_width=2)
        return self._transcribe(sr, audio_data)

    def _transcribe(self, sr, audio_data) -> Optional[str]:
        recognizer = sr.Recognizer()
        for lang in ("ar-EG", "en-US"):
            try:
                text = recognizer.recognize_google(audio_data, language=lang)
                if text and text.strip():
                    return text.strip()
            except sr.UnknownValueError:
                continue
            except sr.RequestError as error:
                raise MicError(f"Speech recognition service unreachable: {error}") from error
        return None