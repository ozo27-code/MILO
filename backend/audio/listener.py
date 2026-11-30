"""Responsive microphone listener with uncapped adaptive noise floor and fast end-of-speech."""

import time
from typing import Optional


class MicError(Exception):
    """Raised when microphone recording or transcription fails."""


class MicListener:
    SAMPLE_RATE = 16000
    BLOCK_MS = 50  # 50ms blocks for instant speech onset detection

    def __init__(self, pause_seconds: float = 0.80, hardware=None):
        self.pause_seconds = pause_seconds
        self.hardware = hardware
        self._noise_floor: Optional[float] = None

    def listen_once(
        self,
        timeout: Optional[float] = None,
        stop_check=None,
        wake_mode: bool = False,
        drain_stale: bool = False,
    ) -> Optional[str]:
        """Record one spoken utterance and transcribe it to text."""
        try:
            import numpy as np
            import speech_recognition as sr
        except ImportError as error:
            raise MicError(
                "Missing voice input packages. Run: pip install SpeechRecognition numpy"
            ) from error

        if self.hardware is not None and self.hardware.connected:
            return self._listen_from_esp32(np, sr, timeout, stop_check, wake_mode, drain_stale)
        return self._listen_from_laptop(np, sr, timeout, stop_check, wake_mode)

    def _normalize_far_field_pcm(self, np, pcm_data: bytes) -> bytes:
        """Boost quiet desk-distance speech cleanly so Google STT hears clearly from 2-3 meters."""
        samples = np.frombuffer(pcm_data, dtype=np.int16).astype(np.float32)
        if samples.size == 0:
            return pcm_data
        samples -= np.mean(samples)
        peak = float(np.max(np.abs(samples)))
        if peak < 100.0:
            return pcm_data
        target_peak = 23500.0
        gain = min(8.0, max(1.0, target_peak / peak))
        boosted = np.clip(samples * gain, -32767.0, 32767.0).astype(np.int16)
        return boosted.tobytes()

    def _listen_from_esp32(
        self,
        np,
        sr,
        timeout: Optional[float],
        stop_check,
        wake_mode: bool,
        drain_stale: bool,
    ) -> Optional[str]:
        block_bytes = int(self.SAMPLE_RATE * self.BLOCK_MS / 1000) * 2
        pause_s = 0.65 if wake_mode else min(self.pause_seconds, 0.80)
        max_utt_s = 4.2 if wake_mode else 18.0

        max_pause_blocks = max(1, int(pause_s * 1000 / self.BLOCK_MS))
        max_utterance_blocks = int(max_utt_s * 1000 / self.BLOCK_MS)

        if drain_stale:
            while True:
                stale = self.hardware.read_audio_chunk(timeout=0.0)
                if not stale:
                    break

        frames: list[bytes] = []
        pre_roll: list[bytes] = []
        buf = bytearray()
        started = False
        speech_blocks = 0
        resume_blocks = 0
        silent_blocks = 0
        peak_energy = 0.0
        utterance_min = 0.0
        start_time = time.monotonic()

        if self._noise_floor is None:
            self._noise_floor = 120.0

        mult = 1.45 if wake_mode else 1.40
        threshold = max(125.0, self._noise_floor * mult)

        while True:
            if stop_check and stop_check():
                return None
            if not self.hardware.connected:
                return None
            if not started and timeout is not None and (time.monotonic() - start_time) >= timeout:
                return None

            raw = self.hardware.read_audio_chunk(timeout=0.03)
            if not raw:
                continue
            buf.extend(raw)

            while len(buf) >= block_bytes:
                raw_bytes = bytes(buf[:block_bytes])
                del buf[:block_bytes]

                samples = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32)
                samples -= np.mean(samples)
                energy = float(np.sqrt(np.mean(samples * samples)))

                if not started:
                    # Keep 650ms (13 x 50ms) pre-roll so the first syllable is never clipped
                    pre_roll.append(raw_bytes)
                    if len(pre_roll) > 13:
                        pre_roll.pop(0)

                    if energy > threshold:
                        speech_blocks += 1
                        if energy > threshold * 1.22 or speech_blocks >= 2:
                            started = True
                            frames.extend(pre_roll)
                            peak_energy = energy
                            utterance_min = self._noise_floor
                            silent_blocks = 0
                            resume_blocks = 0
                    else:
                        speech_blocks = 0
                        # Adapt to the real room ambient noise without any low artificial ceiling
                        self._noise_floor = (
                            0.82 * self._noise_floor + 0.18 * max(35.0, min(energy, 2500.0))
                        )
                        threshold = max(125.0, self._noise_floor * mult)
                else:
                    frames.append(raw_bytes)
                    if energy > peak_energy:
                        peak_energy = energy
                    if energy < utterance_min:
                        utterance_min = energy

                    baseline = max(self._noise_floor, utterance_min)
                    peak_floor = baseline + (peak_energy - baseline) * 0.22
                    stop_floor = max(baseline * 1.22, peak_floor)
                    if peak_energy > baseline * 1.30:
                        stop_floor = min(stop_floor, peak_energy * 0.65)

                    if energy > stop_floor:
                        resume_blocks += 1
                        if resume_blocks >= 2 or energy > stop_floor * 1.30:
                            silent_blocks = 0
                        else:
                            silent_blocks = max(0, silent_blocks - 1)
                    else:
                        resume_blocks = 0
                        silent_blocks += 1
                        self._noise_floor = (
                            0.90 * self._noise_floor + 0.10 * max(35.0, min(energy, 2500.0))
                        )

                    if silent_blocks >= max_pause_blocks or len(frames) >= max_utterance_blocks:
                        if len(frames) < 8 or peak_energy < baseline * 1.20:
                            frames.clear()
                            pre_roll.clear()
                            started = False
                            speech_blocks = 0
                            resume_blocks = 0
                            silent_blocks = 0
                            peak_energy = 0.0
                            continue

                        pcm_data = self._normalize_far_field_pcm(np, b"".join(frames))
                        audio_data = sr.AudioData(
                            pcm_data, sample_rate=self.SAMPLE_RATE, sample_width=2
                        )
                        text = self._transcribe(sr, audio_data)
                        if text:
                            print(f"\n[MIC] Heard: {text}")
                        return text

    def _listen_from_laptop(
        self, np, sr, timeout: Optional[float], stop_check, wake_mode: bool
    ) -> Optional[str]:
        try:
            import sounddevice as sd
        except ImportError as error:
            raise MicError("Missing sounddevice package. Run: pip install sounddevice") from error

        pause_s = 0.65 if wake_mode else min(self.pause_seconds, 0.80)
        max_utt_s = 4.2 if wake_mode else 18.0

        block_samples = int(self.SAMPLE_RATE * self.BLOCK_MS / 1000)
        max_pause_blocks = max(1, int(pause_s * 1000 / self.BLOCK_MS))
        max_utterance_blocks = int(max_utt_s * 1000 / self.BLOCK_MS)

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
                    for _ in range(4):
                        chunk, _ = stream.read(block_samples)
                        calib.append(float(np.abs(chunk).mean()))
                    self._noise_floor = max(80.0, sum(calib) / len(calib))

                threshold = self._noise_floor * 1.65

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
                        if len(pre_roll) > 12:
                            pre_roll.pop(0)
                        if energy > threshold:
                            started = True
                            frames.extend(pre_roll)
                            silent_blocks = 0
                        else:
                            self._noise_floor = 0.90 * self._noise_floor + 0.10 * max(50.0, energy)
                            threshold = self._noise_floor * 1.65
                    else:
                        frames.append(raw_bytes)
                        if energy > max(self._noise_floor * 1.25, threshold * 0.82):
                            silent_blocks = 0
                        else:
                            silent_blocks += 1
                        if silent_blocks >= max_pause_blocks or len(frames) >= max_utterance_blocks:
                            break
        except Exception as error:
            raise MicError(f"Microphone error: {error}") from error

        if not frames:
            return None
        pcm_data = self._normalize_far_field_pcm(np, b"".join(frames))
        audio_data = sr.AudioData(pcm_data, sample_rate=self.SAMPLE_RATE, sample_width=2)
        return self._transcribe(sr, audio_data)

    def _transcribe(self, sr, audio_data) -> Optional[str]:
        recognizer = sr.Recognizer()
        recognizer.operation_timeout = 8.0
        for lang in ("ar-EG", "en-US"):
            for attempt in range(2):
                try:
                    text = recognizer.recognize_google(audio_data, language=lang)
                    if text and text.strip():
                        return text.strip()
                    break
                except sr.UnknownValueError:
                    break
                except Exception:
                    if attempt == 0:
                        time.sleep(0.15)
                        continue
                    return None
        return None