"""Runs the ESP32 WebSocket server in a background thread.

MILO's command loop uses a normal blocking input(), so the (asynchronous)
hardware server lives in its own thread. The rest of the program only uses the
simple methods below: start(), stop(), send_display(), summary(), details().
"""

import asyncio
import threading
import time
from typing import Callable, Optional

from . import protocol
from .server import HardwareServer


class HardwareService:
    def __init__(self, host: str, port: int, notify: Optional[Callable[[str], None]] = None):
        self.host = host
        self.port = port
        self.notify = notify  # called with a short text when something important happens
        self.error: Optional[str] = None
        self.device_info: dict = {}
        self.sensors: dict = {}
        self.last_heartbeat: Optional[float] = None
        self.audio_bytes = 0

        self._server = HardwareServer(
            host, port, on_message=self._on_message, on_audio=self._on_audio)
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._task: Optional[asyncio.Task] = None
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()

    # ---- start / stop ---------------------------------------------------
    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and self.error is None

    @property
    def connected(self) -> bool:
        return self.is_running and self._server.connected

    def start(self) -> bool:
        """Start the server. Returns False if it could not start (e.g. port busy)."""
        if self.is_running:
            return True
        self.error = None
        self._ready.clear()
        self._thread = threading.Thread(target=self._thread_main, name="milo-hardware", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3)
        time.sleep(0.3)  # give the server a moment to fail if the port is already used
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
        except Exception as error:  # for example: port already in use
            self.error = str(error)
        finally:
            loop.close()

    # ---- sending --------------------------------------------------------
    def send_display(self, text: str) -> bool:
        """Send text for the OLED. Returns False if the ESP32 is not connected."""
        if not self.connected or self._loop is None:
            return False
        future = asyncio.run_coroutine_threadsafe(
            self._server.send(protocol.DISPLAY, text=text), self._loop)
        try:
            return future.result(timeout=3)
        except Exception:
            return False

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

    # ---- callbacks from the server (run inside the hardware thread) -----
    async def _on_message(self, data: dict) -> None:
        kind = data.get("type")
        if kind == protocol.HELLO:
            self.device_info = data
            self.audio_bytes = 0
            self.last_heartbeat = time.monotonic()
            if self.notify:
                self.notify(f"ESP32 connected: {data.get('device', '?')} "
                            f"(firmware {data.get('firmware', '?')})")
        elif kind == protocol.HEARTBEAT:
            self.last_heartbeat = time.monotonic()
        elif kind == protocol.SENSOR:
            self.sensors[str(data.get("name"))] = data.get("value")

    async def _on_audio(self, chunk: bytes) -> None:
        self.audio_bytes += len(chunk)
