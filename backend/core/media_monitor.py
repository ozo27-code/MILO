import asyncio
import ctypes
from ctypes import wintypes
import inspect
import json
import logging
import threading
import time
from typing import Any, Callable, Optional, Tuple

logger = logging.getLogger(__name__)

STATUS_PLAYING = 4

try:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as MediaManager,
    )
    HAS_WINSDK = True
except ImportError:
    try:
        from winsdk.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as MediaManager,
        )
        HAS_WINSDK = True
    except ImportError:
        HAS_WINSDK = False

BROWSER_KEYWORDS = ("chrome", "msedge", "brave", "firefox", "opera", "vivaldi", "arc")


def _scan_windows() -> Tuple[bool, bool]:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

    spotify_win_playing = False
    youtube_tab_present = False

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_cb(hwnd, _lparam):
        nonlocal spotify_win_playing, youtube_tab_present
        if not user32.IsWindowVisible(hwnd):
            return True

        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True

        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if not title:
            return True

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        proc_name = ""
        h_proc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if h_proc:
            try:
                exe_buf = ctypes.create_unicode_buffer(260)
                size = wintypes.DWORD(260)
                if kernel32.QueryFullProcessImageNameW(h_proc, 0, exe_buf, ctypes.byref(size)):
                    proc_name = exe_buf.value.lower()
            finally:
                kernel32.CloseHandle(h_proc)

        title_lower = title.lower()

        if "spotify.exe" in proc_name:
            if title_lower not in ("spotify", "spotify free", "spotify premium", "anglehiddenwindow"):
                if " - " in title:
                    spotify_win_playing = True

        if any(b in proc_name for b in BROWSER_KEYWORDS):
            if "- youtube" in title_lower or title_lower.startswith("youtube"):
                youtube_tab_present = True

        return True

    user32.EnumWindows(enum_cb, 0)
    return spotify_win_playing, youtube_tab_present


async def _detect_via_gsmtc() -> Tuple[bool, bool]:
    manager = await MediaManager.request_async()
    sessions = manager.get_sessions()

    spotify_win_playing, youtube_tab_present = _scan_windows()
    music_active = False
    youtube_active = False

    for session in sessions:
        try:
            info = session.get_playback_info()
            if info is None or int(info.playback_status) != STATUS_PLAYING:
                continue

            app_id = (session.source_app_user_model_id or "").lower()
            title = ""
            artist = ""
            try:
                props = await session.try_get_media_properties_async()
                if props:
                    title = (props.title or "").lower()
                    artist = (props.artist or "").lower()
            except Exception:
                pass

            if "spotify" in app_id:
                music_active = True
            elif any(b in app_id for b in BROWSER_KEYWORDS):
                if (
                    "youtube" in title
                    or "youtube" in artist
                    or "youtube" in app_id
                    or youtube_tab_present
                ):
                    youtube_active = True
                else:
                    music_active = True
            else:
                music_active = True
        except Exception:
            continue

    if not music_active and spotify_win_playing:
        music_active = True

    if youtube_active and not music_active:
        return False, True
    return music_active, youtube_active


def _invoke_flexible(cb: Callable[..., Any], name: str, is_on: bool) -> None:
    try:
        params = len(inspect.signature(cb).parameters)
    except (TypeError, ValueError):
        params = 1
    if params == 0:
        cb()
    elif params == 1:
        cb(name)
    else:
        cb(name, is_on)


def _send_to_hardware_obj(hw: Any, name: str, is_on: bool) -> bool:
    if hw is None:
        return False

    for m in ("send_activity", "set_activity", "update_activity"):
        fn = getattr(hw, m, None)
        if callable(fn):
            fn(name, bool(is_on))
            return True

    msg_dict = {"type": "activity", "name": name, "on": bool(is_on)}
    msg_text = json.dumps(msg_dict)

    candidates = [hw]
    for sub in ("_server", "server", "ws_server", "_ws_server", "hardware", "_hardware"):
        s = getattr(hw, sub, None)
        if s is not None and s not in candidates:
            candidates.append(s)

    loop = None
    for t in candidates:
        lp = getattr(t, "_loop", None) or getattr(t, "loop", None)
        if lp is not None and getattr(lp, "is_running", lambda: False)():
            loop = lp
            break

    for t in candidates:
        for m in ("_send_json", "send_json", "broadcast_json", "_broadcast_json"):
            fn = getattr(t, m, None)
            if callable(fn):
                if inspect.iscoroutinefunction(fn) and loop is not None:
                    asyncio.run_coroutine_threadsafe(fn(msg_dict), loop)
                else:
                    fn(msg_dict)
                return True

        for m in ("_broadcast", "broadcast", "_send_text", "send_text", "broadcast_text"):
            fn = getattr(t, m, None)
            if callable(fn):
                if inspect.iscoroutinefunction(fn) and loop is not None:
                    asyncio.run_coroutine_threadsafe(fn(msg_text), loop)
                else:
                    fn(msg_text)
                return True

        clients = getattr(t, "clients", None) or getattr(t, "_clients", None)
        if clients and loop is not None:
            async def _send_all(conns, text):
                for ws in list(conns):
                    try:
                        await ws.send(text)
                    except Exception:
                        pass

            asyncio.run_coroutine_threadsafe(_send_all(clients, msg_text), loop)
            return True

    return False


class MediaMonitor:
    def __init__(
        self,
        on_media_started: Optional[Callable[..., Any]] = None,
        on_media_stopped: Optional[Callable[..., Any]] = None,
        on_activity: Optional[Callable[..., Any]] = None,
        poll_interval: float = 1.0,
        keepalive_interval: float = 2.5,
        **kwargs: Any,
    ):
        self.on_media_started = on_media_started
        self.on_media_stopped = on_media_stopped
        self.on_activity = on_activity
        self.poll_interval = float(poll_interval)
        self.keepalive_interval = float(keepalive_interval)

        self.is_music_playing = False
        self.is_youtube_playing = False

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_music_keepalive = 0.0
        self._last_yt_keepalive = 0.0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="MediaMonitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _push_to_esp(self, name: str, is_on: bool) -> bool:
        owner = getattr(self.on_media_started, "__self__", None)
        if owner is None:
            return False

        visited = set()
        queue = [owner]
        depth = 0
        while queue and depth < 3:
            next_queue = []
            for item in queue:
                if item is None or id(item) in visited:
                    continue
                visited.add(id(item))
                if item is not owner and _send_to_hardware_obj(item, name, is_on):
                    return True
                try:
                    for v in vars(item).values():
                        if v is not None and not isinstance(v, (int, float, str, bool, bytes, list, dict, tuple, set)):
                            next_queue.append(v)
                except TypeError:
                    pass
            queue = next_queue
            depth += 1
        return False

    def _emit(self, name: str, is_on: bool, is_keepalive: bool = False) -> None:
        try:
            self._push_to_esp(name, is_on)

            if self.on_activity:
                _invoke_flexible(self.on_activity, name, is_on)
                return

            if not is_keepalive:
                if is_on and self.on_media_started:
                    _invoke_flexible(self.on_media_started, name, True)
                elif not is_on and self.on_media_stopped:
                    _invoke_flexible(self.on_media_stopped, name, False)
        except Exception as exc:
            logger.debug("MediaMonitor callback error: %s", exc)

    def _poll_once(self, loop: Optional[asyncio.AbstractEventLoop]) -> Tuple[bool, bool]:
        if HAS_WINSDK and loop is not None:
            try:
                return loop.run_until_complete(_detect_via_gsmtc())
            except Exception as exc:
                logger.debug("GSMTC fallback: %s", exc)
        return _scan_windows()

    def _run_loop(self) -> None:
        loop = asyncio.new_event_loop() if HAS_WINSDK else None
        if loop:
            asyncio.set_event_loop(loop)

        try:
            while not self._stop_event.is_set():
                now = time.monotonic()
                music_now, yt_now = self._poll_once(loop)

                if music_now != self.is_music_playing:
                    self.is_music_playing = music_now
                    self._last_music_keepalive = now
                    self._emit("music", music_now, is_keepalive=False)
                elif music_now and (now - self._last_music_keepalive) >= self.keepalive_interval:
                    self._last_music_keepalive = now
                    self._emit("music", True, is_keepalive=True)

                if yt_now != self.is_youtube_playing:
                    self.is_youtube_playing = yt_now
                    self._last_yt_keepalive = now
                    self._emit("youtube", yt_now, is_keepalive=False)
                elif yt_now and (now - self._last_yt_keepalive) >= self.keepalive_interval:
                    self._last_yt_keepalive = now
                    self._emit("youtube", True, is_keepalive=True)

                self._stop_event.wait(self.poll_interval)
        finally:
            if loop:
                loop.close()