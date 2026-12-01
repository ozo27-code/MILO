"""Background Windows media detector distinguishing Spotify vs YouTube."""

import ctypes
from ctypes import wintypes
import threading
from typing import Callable, Optional

from . import activity

_BROWSER_PROCS = ("chrome.exe", "msedge.exe", "brave.exe", "firefox.exe", "opera.exe")


def _get_window_titles() -> list[tuple[str, int]]:
    results: list[tuple[str, int]] = []
    try:
        user32 = ctypes.windll.user32
        EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

        def callback(hwnd, _lparam):
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    pid = wintypes.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    results.append((buf.value, pid.value))
            return True

        user32.EnumWindows(EnumWindowsProc(callback), 0)
    except Exception:
        pass
    return results


def detect_active_media() -> tuple[bool, bool]:
    """Return (spotify_playing, youtube_playing)."""
    try:
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation

        sessions = AudioUtilities.GetAllSessions()
        youtube_tab_open = any("youtube" in title.lower() for title, _ in _get_window_titles())
        spotify_on = False
        youtube_on = False

        for session in sessions:
            if session.Process is None or getattr(session, "State", 0) != 1:
                continue
            name = (session.Process.name() or "").lower()
            peak = 0.0
            try:
                meter = session._ctl.QueryInterface(IAudioMeterInformation)
                peak = float(meter.GetPeakValue())
            except Exception:
                peak = 0.05

            if peak <= 0.001:
                continue

            if name == "spotify.exe":
                spotify_on = True
            elif name in _BROWSER_PROCS and youtube_tab_open:
                youtube_on = True

        return spotify_on, youtube_on
    except Exception:
        spotify_on = False
        youtube_on = False
        for title, _ in _get_window_titles():
            t = title.strip()
            tl = t.lower()
            if " - youtube" in tl:
                youtube_on = True
            elif " - " in t and not any(
                x in tl for x in ("visual studio", "chrome", "edge", "firefox", "brave", "opera", "explorer")
            ):
                spotify_on = True
        return spotify_on, youtube_on


class MediaMonitor:
    """Polls Windows every 1.5s and syncs Spotify & YouTube state with MILO & ESP32."""

    def __init__(self, on_media_started: Optional[Callable[[], None]] = None):
        self.on_media_started = on_media_started
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._sp_state = False
        self._yt_state = False
        self._sp_off_streak = 0
        self._yt_off_streak = 0

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="milo-media-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def _run(self) -> None:
        com_initialized = False
        try:
            ctypes.windll.ole32.CoInitialize(None)
            com_initialized = True
        except Exception:
            pass

        try:
            while not self._stop_event.is_set():
                try:
                    sp_now, yt_now = detect_active_media()

                    if sp_now:
                        self._sp_off_streak = 0
                        if not self._sp_state:
                            self._sp_state = True
                            activity.set_music(True)
                            if self.on_media_started:
                                try:
                                    self.on_media_started()
                                except Exception:
                                    pass
                    elif self._sp_state:
                        self._sp_off_streak += 1
                        if self._sp_off_streak >= 2:
                            self._sp_state = False
                            self._sp_off_streak = 0
                            activity.set_music(False)

                    if yt_now:
                        self._yt_off_streak = 0
                        if not self._yt_state:
                            self._yt_state = True
                            activity.set_youtube(True)
                            if self.on_media_started:
                                try:
                                    self.on_media_started()
                                except Exception:
                                    pass
                    elif self._yt_state:
                        self._yt_off_streak += 1
                        if self._yt_off_streak >= 2:
                            self._yt_state = False
                            self._yt_off_streak = 0
                            activity.set_youtube(False)
                except Exception:
                    pass

                self._stop_event.wait(1.5)
        finally:
            if com_initialized:
                try:
                    ctypes.windll.ole32.CoUninitialize()
                except Exception:
                    pass