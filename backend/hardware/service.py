"""Runs the ESP32 WebSocket server in a background thread."""

from array import array
import asyncio
import io
import queue
import threading
import time
from typing import Callable, Optional
import wave

from . import protocol
from .server import HardwareServer


def _resample_pcm16_mono(pcm_bytes: bytes, src_rate: int, dst_rate: int = 16000) -> bytes:
    """Fast linear resampler for 16-bit mono PCM."""
    if src_rate == dst_rate or not pcm_bytes:
        return pcm_bytes
    src = array("h")
    src.frombytes(pcm_bytes)
    n_src = len(src)
    if n_src == 0:
        return b""
    n_dst = int(n_src * dst_rate / src_rate)
    dst = array("h", [0] * n_dst)
    ratio = (n_src - 1) / max(1, n_dst - 1)
    for i in range(n_dst):
        pos = i * ratio
        idx = int(pos)
        frac = pos - idx
        s0 = src[idx]
        s1 = src[idx + 1] if idx + 1 < n_src else s0
        dst[i] = int(s0 + (s1 - s0) * frac)
    return dst.tobytes()


def _audio_to_pcm16_16k(audio: bytes) -> bytes:
    """Convert WAV (GeminiTTS) or MP3 (EdgeTTS/ElevenLabs) bytes to 16kHz 16-bit mono PCM."""
    if audio[:4] == b"RIFF":
        with wave.open(io.BytesIO(audio), "rb") as wf:
            rate = wf.getframerate()
            channels = wf.getnchannels()
            frames = wf.readframes(wf.getnframes())
            if channels == 2:
                stereo = array("h")
                stereo.frombytes(frames)
                mono = array("h", (stereo[i] for i in range(0, len(stereo), 2)))
                frames = mono.tobytes()
            return _resample_pcm16_mono(frames, rate, protocol.AUDIO_SAMPLE_RATE)

    import av
    container = av.open(io.BytesIO(audio), format="mp3")
    resampler = av.AudioResampler(format="s16", layout="mono", rate=protocol.AUDIO_SAMPLE_RATE)
    chunks = []
    for frame in container.decode(audio=0):
        for r_frame in resampler.resample(frame):
            chunks.append(r_frame.to_ndarray().tobytes())
    for r_frame in resampler.resample(None):
        chunks.append(r_frame.to_ndarray().tobytes())
    return b"".join(chunks)


class HardwareService:
    def __init__(self, host: str, port: int, notify: Optional[Callable[[str], None]] = None):
        self.host = host
        self.port = port
        self.notify = notify
        self.error: Optional[str] = None
        self.device_info: dict = {}
        self.sensors: dict = {}
        self.last_heartbeat: Optional[float] = None
        self.audio_bytes = 0
        self.is_playing_audio = False

        self._audio_queue: queue.Queue[bytes] = queue.Queue(maxsize=120)
        self._server = HardwareServer(
            host, port, on_message=self._on_message, on_audio=self._on_audio
        )
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._task: Optional[asyncio.Task] = None
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and self.error is None

    @property
    def connected(self) -> bool:
        return self.is_running and self._server.connected

    def start(self) -> bool:
        if self.is_running:
            return True
        self.error = None
        self._ready.clear()
        self._thread = threading.Thread(target=self._thread_main, name="milo-hardware", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3)
        time.sleep(0.3)
        return self.is_running

    def stop(self) -> None:
        loop, task = self._loop, self._task
        if loop is not None and task is not None and not loop.is_closed():
            loop.call_soon_threadsafe(task.cancel)
        if self._thread is not None:
            self._thread.join(timeout=3)

    def _thread_main(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        self._task = loop.create_task(self._server.run())
        self._ready.set()
        try:
            loop.run_until_complete(self._task)
        except asyncio.CancelledError:
            pass
        except Exception as error:
            self.error = str(error)
        finally:
            loop.close()

    # ---- sending --------------------------------------------------------
    def send_display(self, text: str) -> bool:
        if not self.connected or self._loop is None:
            return False
        future = asyncio.run_coroutine_threadsafe(
            self._server.send(protocol.DISPLAY, text=text), self._loop
        )
        try:
            return future.result(timeout=3)
        except Exception:
            return False

    def send_state(self, state: str) -> bool:
        if not self.connected or self._loop is None:
            return False
        future = asyncio.run_coroutine_threadsafe(
            self._server.send(protocol.STATE, state=state), self._loop
        )
        try:
            return future.result(timeout=1)
        except Exception:
            return False

    def send_activity(self, name: str, on: bool) -> bool:
        """Tell the ESP32 what the user is doing (e.g. music on/off) so the face can react."""
        if not self.connected or self._loop is None:
            return False
        future = asyncio.run_coroutine_threadsafe(
            self._server.send(protocol.ACTIVITY, name=name, on=bool(on)), self._loop
        )
        try:
            return future.result(timeout=1)
        except Exception:
            return False

    def send_emotion(self, emotion: str) -> bool:
        """Send Gemini reply emotion so ESP32 updates eyes & expression while speaking."""
        if not self.connected or self._loop is None:
            return False
        future = asyncio.run_coroutine_threadsafe(
            self._server.send(protocol.EMOTION, emotion=emotion.strip().lower()), self._loop
        )
        try:
            return future.result(timeout=1)
        except Exception:
            return False

    def play_audio(self, audio: bytes) -> None:
        """Stream synthesized WAV/MP3 audio to the ESP32 ring buffer smoothly."""
        if not self.connected or self._loop is None or not audio:
            return
        pcm_16k = _audio_to_pcm16_16k(audio)
        if not pcm_16k:
            return

        self.is_playing_audio = True
        self.clear_audio_queue()
        try:
            future = asyncio.run_coroutine_threadsafe(
                self._stream_pcm_coro(pcm_16k), self._loop
            )
            future.result(timeout=60)
        finally:
            self.is_playing_audio = False
            self.clear_audio_queue()

    async def _stream_pcm_coro(self, pcm_16k: bytes) -> None:
        chunk_size = 4096
        bytes_per_sec = protocol.AUDIO_SAMPLE_RATE * protocol.AUDIO_SAMPLE_WIDTH
        chunk_duration = chunk_size / bytes_per_sec
        total_len = len(pcm_16k)
        offset = 0

        burst_chunks = 3
        sent_chunks = 0
        pace_start = time.monotonic()

        while offset < total_len:
            if not self._server.connected:
                break
            chunk = pcm_16k[offset:offset + chunk_size]
            await self._server.send_audio(chunk)
            offset += chunk_size
            sent_chunks += 1

            if sent_chunks == burst_chunks:
                pace_start = time.monotonic()
            elif sent_chunks > burst_chunks:
                target_time = pace_start + (sent_chunks - burst_chunks) * (chunk_duration * 0.90)
                delay = target_time - time.monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)

        await self._server.send(protocol.AUDIO_END)
        await asyncio.sleep(0.42)

    # ---- receiving mic audio from ESP32 ---------------------------------
    def read_audio_chunk(self, timeout: float = 0.1) -> Optional[bytes]:
        try:
            return self._audio_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def clear_audio_queue(self) -> None:
        while not self._audio_queue.empty():
            try:
                self._audio_queue.get_nowait()
            except queue.Empty:
                break

    # ---- information ----------------------------------------------------
    def summary(self) -> str:
        if self.error:
            return "hardware server failed to start"
        if not self.is_running:
            return "hardware server not running"
        if not self._server.connected:
            return "not connected (waiting)"
        return "connected"

    def details(self) -> str:
        lines = [self.summary()]
        if self.error:
            lines.append(f"  reason: {self.error}")
        elif self.is_running and not self._server.connected:
            lines.append(f"  listening on port {self.port}")
        elif self.connected:
            name = self.device_info.get("device", "?")
            firmware = self.device_info.get("firmware", "?")
            lines.append(f"  device: {name} (firmware {firmware})")
            if self.last_heartbeat is not None:
                age = time.monotonic() - self.last_heartbeat
                lines.append(f"  last heartbeat: {age:.1f} s ago")
            seconds = self.audio_bytes / (protocol.AUDIO_SAMPLE_RATE * protocol.AUDIO_SAMPLE_WIDTH)
            lines.append(f"  audio received: {seconds:.1f} s")
            if self.sensors:
                values = ", ".join(f"{k}={v}" for k, v in self.sensors.items())
                lines.append(f"  sensors: {values}")
        return "\n".join(lines)

    async def _on_message(self, data: dict) -> None:
        kind = data.get("type")
        if kind == protocol.HELLO:
            self.device_info = data
            self.audio_bytes = 0
            self.last_heartbeat = time.monotonic()
            self.clear_audio_queue()
            if self.notify:
                self.notify(
                    f"ESP32 connected: {data.get('device', '?')} "
                    f"(firmware {data.get('firmware', '?')})"
                )
        elif kind == protocol.HEARTBEAT:
            self.last_heartbeat = time.monotonic()
        elif kind == protocol.SENSOR:
            self.sensors[str(data.get("name"))] = data.get("value")

    async def _on_audio(self, chunk: bytes) -> None:
        self.audio_bytes += len(chunk)
        if self.is_playing_audio:
            return
        if self._audio_queue.full():
            try:
                self._audio_queue.get_nowait()
            except queue.Empty:
                pass
        self._audio_queue.put_nowait(chunk)