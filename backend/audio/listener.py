"""Single-pass bandpass-filtered microphone listener with uniform gain and 1.15s end-of-speech."""

from collections import deque
import time
from typing import Callable, Optional

from ..core import config


class MicError(Exception):
    """Raised when microphone recording or transcription fails."""


class MicListener:
    SAMPLE_RATE = 16000
    BLOCK_MS = 50  # 50ms = 800 samples per block

    def __init__(self, pause_seconds: float = 1.15, hardware=None):
        self.pause_seconds = pause_seconds
        self.hardware = hardware
        self._noise_history: deque[float] = deque(maxlen=60)
        self._noise_floor: Optional[float] = None
        self._min_floor = config.MIC_MIN_FLOOR
        self._start_offset = config.MIC_START_OFFSET
        self._stop_offset = config.MIC_STOP_OFFSET
        # FFT bin indices for 800 samples at 16kHz (20 Hz per bin)
        self._low_bin = 4     # 80 Hz (cuts 50Hz AC hum & fan rumble, keeps male voice fundamental)
        self._high_bin = 190  # 3800 Hz (cuts high-frequency hiss)

    def drain_buffer(self) -> None:
        """Discard any stale audio frames queued before entering listening mode."""
        if self.hardware is not None and self.hardware.connected:
            while True:
                stale = self.hardware.read_audio_chunk(timeout=0.0)
                if not stale:
                    break

    def listen_once(
        self,
        timeout: Optional[float] = None,
        stop_check=None,
        wake_mode: bool = False,
        drain_stale: bool = False,
        on_speech_start: Optional[Callable[[], None]] = None,
    ) -> Optional[str]:
        """Record one complete spoken utterance and transcribe it in a single pass."""
        try:
            import numpy as np
            import speech_recognition as sr
        except ImportError as error:
            raise MicError(
                "Missing voice input packages. Run: pip install SpeechRecognition numpy"
            ) from error

        if self.hardware is not None and self.hardware.connected:
            return self._listen_from_esp32(
                np, sr, timeout, stop_check, wake_mode, drain_stale, on_speech_start
            )
        return self._listen_from_laptop(np, sr, timeout, stop_check, wake_mode, on_speech_start)

    def _voice_band_rms(self, np, raw_bytes: bytes) -> float:
        """Compute RMS energy strictly inside human speech band (80Hz-3800Hz)."""
        samples = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32)
        n = samples.size
        if n == 0:
            return 0.0
        samples -= np.mean(samples)
        spec = np.fft.rfft(samples)
        spec[: self._low_bin] = 0.0
        spec[self._high_bin :] = 0.0
        filtered = np.fft.irfft(spec, n=n)
        return float(np.sqrt(np.mean(filtered * filtered)))

    def _clean_and_normalize(self, np, pcm_data: bytes) -> tuple[bytes, float]:
        """Remove DC + low rumble (<100 Hz), then apply ONE uniform gain to the whole clip.

        The gain is computed from the cleaned audio, so low-frequency rumble can no longer
        'use up' the volume headroom and leave your voice too quiet for Google.
        """
        samples = np.frombuffer(pcm_data, dtype=np.int16).astype(np.float32)
        if samples.size == 0:
            return pcm_data, 1.0
        samples -= np.mean(samples)
        spec = np.fft.rfft(samples)
        freqs = np.fft.rfftfreq(samples.size, 1.0 / self.SAMPLE_RATE)
        spec[freqs < 100.0] = 0.0
        samples = np.fft.irfft(spec, n=samples.size).astype(np.float32)

        p98 = float(np.percentile(np.abs(samples), 98.0))
        gain = 1.0
        if p98 >= 30.0:
            gain = min(config.MIC_MAX_GAIN, max(1.0, 22000.0 / p98))
        if gain > 1.02:
            samples = samples * gain
        samples = np.clip(samples, -32000.0, 32000.0)
        return samples.astype(np.int16).tobytes(), gain

    def _listen_from_esp32(
        self,
        np,
        sr,
        timeout: Optional[float],
        stop_check,
        wake_mode: bool,
        drain_stale: bool,
        on_speech_start: Optional[Callable[[], None]] = None,
    ) -> Optional[str]:
        block_bytes = int(self.SAMPLE_RATE * self.BLOCK_MS / 1000) * 2
        pause_s = 0.95 if wake_mode else max(1.15, self.pause_seconds)
        max_utt_s = 8.5 if wake_mode else 60.0

        max_pause_blocks = max(1, int(pause_s * 1000 / self.BLOCK_MS))
        max_utterance_blocks = int(max_utt_s * 1000 / self.BLOCK_MS)

        if drain_stale:
            self.drain_buffer()

        frames: list[bytes] = []
        pre_roll: list[bytes] = []
        buf = bytearray()
        started = False
        speech_blocks = 0
        voiced_blocks = 0
        resume_blocks = 0
        silent_blocks = 0
        start_time = time.monotonic()

        start_mult = 1.95 if wake_mode else 1.80
        stop_mult = 1.38
        dbg_blocks = 0
        speech_ref = 0.0  # running loudness of YOUR voice in this sentence

        while True:
            if stop_check and stop_check():
                return None
            if not self.hardware.connected:
                return None
            if not started and timeout is not None and (time.monotonic() - start_time) >= timeout:
                return None

            raw = self.hardware.read_audio_chunk(timeout=0.025)
            if not raw:
                continue
            buf.extend(raw)

            while len(buf) >= block_bytes:
                raw_bytes = bytes(buf[:block_bytes])
                del buf[:block_bytes]

                energy = self._voice_band_rms(np, raw_bytes)

                # Calibrate actual room ambient voice-band noise over the first 6 blocks (300ms)
                if len(self._noise_history) < 6:
                    self._noise_history.append(energy)
                    pre_roll.append(raw_bytes)
                    if len(self._noise_history) >= 6:
                        self._noise_floor = max(self._min_floor, float(np.percentile(self._noise_history, 65)))
                    continue

                if self._noise_floor is None:
                    self._noise_floor = max(self._min_floor, float(np.percentile(self._noise_history, 65)))

                start_threshold = max(self._noise_floor + self._start_offset, self._noise_floor * start_mult)
                stop_threshold = max(self._noise_floor + self._stop_offset, self._noise_floor * stop_mult)

                dbg_blocks += 1
                if config.MIC_DEBUG and not started and dbg_blocks % 20 == 0:
                    print(f"[MIC dbg] voice={energy:.0f} floor={self._noise_floor:.0f} "
                          f"need>{start_threshold:.0f}", flush=True)

                if not started:
                    pre_roll.append(raw_bytes)
                    if len(pre_roll) > 15:  # 750ms pre-roll so the first word is never clipped
                        pre_roll.pop(0)

                    if energy > start_threshold:
                        speech_blocks += 1
                        if speech_blocks >= 3:  # 150ms of sustained speech
                            started = True
                            speech_ref = energy
                            frames.extend(pre_roll)
                            voiced_blocks = speech_blocks
                            silent_blocks = 0
                            resume_blocks = 0
                            if on_speech_start:
                                try:
                                    on_speech_start()
                                except Exception:
                                    pass
                            if not wake_mode:
                                print(
                                    f"\n[MIC] Speaking (voice={energy:.0f}, floor={self._noise_floor:.0f})...",
                                    end="",
                                    flush=True,
                                )
                    else:
                        speech_blocks = 0
                        self._noise_history.append(min(energy, self._noise_floor * 1.8))
                        self._noise_floor = max(self._min_floor, float(np.percentile(self._noise_history, 65)))
                else:
                    frames.append(raw_bytes)
                    if energy > start_threshold:
                        voiced_blocks += 1
                        speech_ref += (energy - speech_ref) / max(1, voiced_blocks)  # running average

                    # End-of-sentence gate: the fixed "room noise" level, OR a fraction of how
                    # loud you were. Without the second part, any background noise that got
                    # louder than the calibrated floor (TV, music, fan) kept the recording
                    # open for the full 15 seconds and Google could not understand it.
                    gate = max(stop_threshold, 0.24 * speech_ref)

                    if energy > gate:
                        resume_blocks += 1
                        if resume_blocks >= 2 or energy > start_threshold:
                            silent_blocks = 0
                        else:
                            silent_blocks = max(0, silent_blocks - 1)
                    else:
                        resume_blocks = 0
                        silent_blocks += 1
                        if energy <= stop_threshold:
                            self._noise_history.append(energy)
                            self._noise_floor = max(self._min_floor, float(np.percentile(self._noise_history, 65)))

                    if silent_blocks >= max_pause_blocks or len(frames) >= max_utterance_blocks:
                        # Ignore transient clicks/coughs without calling Google STT
                        if voiced_blocks < 4:
                            frames.clear()
                            pre_roll.clear()
                            started = False
                            speech_blocks = 0
                            voiced_blocks = 0
                            resume_blocks = 0
                            silent_blocks = 0
                            continue

                        # Keep 300ms (6 blocks) trailing tail so the final syllable isn't cut off
                        trim = max(0, silent_blocks - 6)
                        if trim > 0 and len(frames) > trim + 6:
                            del frames[-trim:]

                        dur_s = len(frames) * self.BLOCK_MS / 1000.0
                        pcm_data, gain = self._clean_and_normalize(np, b"".join(frames))
                        if not wake_mode:
                            print(f" done ({dur_s:.1f}s, gain={gain:.1f}x), transcribing...", flush=True)

                        audio_data = sr.AudioData(
                            pcm_data, sample_rate=self.SAMPLE_RATE, sample_width=2
                        )
                        text = self._transcribe(sr, audio_data)
                        if text:
                            print(f"[MIC] Heard: {text}")
                        elif not wake_mode:
                            print("[MIC] Nothing recognized.")
                        return text

    def _listen_from_laptop(
        self,
        np,
        sr,
        timeout: Optional[float],
        stop_check,
        wake_mode: bool,
        on_speech_start: Optional[Callable[[], None]] = None,
    ) -> Optional[str]:
        try:
            import sounddevice as sd
        except ImportError as error:
            raise MicError("Missing sounddevice package. Run: pip install sounddevice") from error

        pause_s = 0.95 if wake_mode else max(1.15, self.pause_seconds)
        max_utt_s = 8.5 if wake_mode else 60.0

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
                    self._noise_floor = max(60.0, sum(calib) / len(calib))

                threshold = max(self._noise_floor + 80.0, self._noise_floor * 1.65)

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
                        if len(pre_roll) > 15:
                            pre_roll.pop(0)
                        if energy > threshold:
                            started = True
                            frames.extend(pre_roll)
                            silent_blocks = 0
                            if on_speech_start:
                                try:
                                    on_speech_start()
                                except Exception:
                                    pass
                        else:
                            self._noise_floor = 0.90 * self._noise_floor + 0.10 * max(40.0, energy)
                            threshold = max(self._noise_floor + 80.0, self._noise_floor * 1.65)
                    else:
                        frames.append(raw_bytes)
                        if energy > max(self._noise_floor + 50.0, self._noise_floor * 1.30):
                            silent_blocks = 0
                        else:
                            silent_blocks += 1
                        if silent_blocks >= max_pause_blocks or len(frames) >= max_utterance_blocks:
                            break
        except Exception as error:
            raise MicError(f"Microphone error: {error}") from error

        if not frames:
            return None
        pcm_data, _ = self._clean_and_normalize(np, b"".join(frames))
        audio_data = sr.AudioData(pcm_data, sample_rate=self.SAMPLE_RATE, sample_width=2)
        return self._transcribe(sr, audio_data)

    def _save_debug_wav(self, audio_data) -> None:
        try:
            (config.PROJECT_ROOT / "last_mic.wav").write_bytes(audio_data.get_wav_data())
        except Exception:
            pass

    def _transcribe_long_pcm(self, np, sr, pcm_data: bytes) -> Optional[str]:
        """Split long speech (>7.5s) at natural quiet pauses so Google STT never drops early words."""
        bytes_per_sec = self.SAMPLE_RATE * 2
        max_chunk_bytes = int(7.5 * bytes_per_sec)
        min_chunk_bytes = int(3.5 * bytes_per_sec)

        if len(pcm_data) <= max_chunk_bytes:
            audio_data = sr.AudioData(pcm_data, sample_rate=self.SAMPLE_RATE, sample_width=2)
            return self._transcribe(sr, audio_data)

        samples = np.frombuffer(pcm_data, dtype=np.int16)
        win = int(0.15 * self.SAMPLE_RATE)  # 150ms window to find breath pause
        chunks: list[bytes] = []
        pos = 0
        total = len(samples)

        while pos < total:
            end = min(total, pos + int(7.5 * self.SAMPLE_RATE))
            if end < total:
                search_start = pos + int(3.5 * self.SAMPLE_RATE)
                best_split = end
                lowest_rms = float("inf")
                for idx in range(search_start, end - win, win // 2):
                    seg = samples[idx : idx + win].astype(np.float32)
                    rms = float(np.sqrt(np.mean(seg * seg)))
                    if rms < lowest_rms:
                        lowest_rms = rms
                        best_split = idx + (win // 2)
                end = best_split

            chunk_bytes = samples[pos:end].tobytes()
            if len(chunk_bytes) >= int(0.4 * bytes_per_sec):
                chunks.append(chunk_bytes)
            pos = end

        parts: list[str] = []
        for ch in chunks:
            audio_data = sr.AudioData(ch, sample_rate=self.SAMPLE_RATE, sample_width=2)
            part_text = self._transcribe(sr, audio_data)
            if part_text:
                parts.append(part_text)

        merged = " ".join(parts).strip()
        return merged if merged else None

    def _transcribe(self, sr, audio_data) -> Optional[str]:
        recognizer = sr.Recognizer()
        recognizer.operation_timeout = 8.0
        if config.MIC_SAVE_DEBUG:
            self._save_debug_wav(audio_data)
        for lang in ("ar-EG", "en-US"):
            for attempt in range(2):
                try:
                    text = recognizer.recognize_google(audio_data, language=lang)
                    if text and text.strip():
                        return text.strip()
                    break
                except sr.UnknownValueError:
                    break
                except Exception as error:
                    if attempt == 0:
                        time.sleep(0.15)
                        continue
                    # Before: this failure was silent, so a network/quota problem looked
                    # exactly like "MILO can't hear me". Now it is shown.
                    print(f"\n[MIC] Google speech service failed ({type(error).__name__}): "
                          f"{str(error)[:120]}", flush=True)
                    return None
        return None



