"""Shared thread-safe activity board for Spotify (music) and YouTube playback states."""

import threading
from typing import Callable, Optional

_lock = threading.Lock()
_music = False
_youtube = False
_listener: Optional[Callable[[str, bool], None]] = None


def set_listener(listener: Optional[Callable[[str, bool], None]]) -> None:
    global _listener
    with _lock:
        _listener = listener


def is_music() -> bool:
    with _lock:
        return _music


def is_youtube() -> bool:
    with _lock:
        return _youtube


def is_any_media() -> bool:
    with _lock:
        return _music or _youtube


def _emit(name: str, on: bool) -> None:
    cb = _listener
    if cb is not None:
        try:
            cb(name, on)
        except Exception:
            pass


def set_music(on: bool) -> None:
    """Tell MILO that Spotify music started (True) or stopped (False)."""
    global _music, _youtube
    on = bool(on)
    turned_off_yt = False
    changed = False

    with _lock:
        if on and _youtube:
            _youtube = False
            turned_off_yt = True
        if on != _music:
            _music = on
            changed = True

    if turned_off_yt:
        _emit("youtube", False)
    if changed:
        _emit("music", on)


def set_youtube(on: bool) -> None:
    """Tell MILO that YouTube playback started (True) or stopped (False)."""
    global _youtube, _music
    on = bool(on)
    turned_off_music = False
    changed = False

    with _lock:
        if on and _music:
            _music = False
            turned_off_music = True
        if on != _youtube:
            _youtube = on
            changed = True

    if turned_off_music:
        _emit("music", False)
    if changed:
        _emit("youtube", on)


def clear_all() -> None:
    """Reset all active media states (used on shutdown)."""
    set_music(False)
    set_youtube(False)