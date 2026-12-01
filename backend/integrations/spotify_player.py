"""Spotify controller: launches Spotify Desktop/Web and plays/controls music."""

import ctypes
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
from typing import Optional

from ..core import activity, config
from .browser_launcher import open_url


def _find_spotify_track_id_web(query: str) -> Optional[str]:
    """Lightweight lookup to grab a Spotify track ID without needing API keys."""
    try:
        search_q = urllib.parse.quote(f"site:open.spotify.com/track {query}")
        url = f"https://html.duckduckgo.com/html/?q={search_q}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        )
        with urllib.request.urlopen(req, timeout=4) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        match = re.search(r"open\.spotify\.com/track/([a-zA-Z0-9]{22})", html)
        if match:
            return match.group(1)
    except Exception:
        pass
    return None


class SpotifyController:
    def __init__(self):
        self.client_id = config.SPOTIFY_CLIENT_ID
        self.client_secret = config.SPOTIFY_CLIENT_SECRET
        self.redirect_uri = config.SPOTIFY_REDIRECT_URI or "http://127.0.0.1:8888/callback"
        self._sp = None

    def _get_api_client(self):
        """Return authenticated spotipy client if credentials & spotipy package exist."""
        if not (self.client_id and self.client_secret):
            return None
        if self._sp is not None:
            return self._sp
        try:
            import spotipy
            from spotipy.oauth2 import SpotifyOAuth

            cache_path = config.PROJECT_ROOT / ".spotify_cache"
            auth_manager = SpotifyOAuth(
                client_id=self.client_id,
                client_secret=self.client_secret,
                redirect_uri=self.redirect_uri,
                scope="user-read-playback-state user-modify-playback-state user-read-currently-playing",
                cache_path=str(cache_path),
                open_browser=True,
            )
            self._sp = spotipy.Spotify(auth_manager=auth_manager)
            return self._sp
        except Exception:
            return None

    def open_app(self) -> str:
        """Open Spotify Desktop app (or web player if desktop app isn't installed)."""
        if os.name == "nt":
            try:
                # The Spotify protocol handler launches the desktop app even when closed.
                os.startfile("spotify:")
                return "Opened Spotify desktop app."
            except OSError:
                pass
        if open_url("https://open.spotify.com"):
            return "Opened Spotify in the browser."
        return "ERROR: Could not open Spotify or start the web browser."

    def _ensure_active_device(self, sp) -> Optional[str]:
        """Find an active Spotify device, launching Spotify Desktop if none is running."""
        devices = sp.devices().get("devices", [])
        if devices:
            for d in devices:
                if d.get("is_active"):
                    return d["id"]
            return devices[0]["id"]

        # No active device -> launch Spotify Desktop and wait for it to register
        self.open_app()
        deadline = time.monotonic() + 12.0
        while time.monotonic() < deadline:
            time.sleep(0.75)
            devices = sp.devices().get("devices", [])
            if devices:
                return devices[0]["id"]
        return None

    def play(self, query: str) -> str:
        """Search and play a song, artist, or playlist on Spotify."""
        query = query.strip()
        if not query:
            return self.open_app()

        # 1. Try official Spotify Web API first
        sp = self._get_api_client()
        if sp is not None:
            try:
                results = sp.search(q=query, type="track,playlist,artist", limit=1)
                tracks = results.get("tracks", {}).get("items", [])
                playlists = results.get("playlists", {}).get("items", [])
                artists = results.get("artists", {}).get("items", [])

                device_id = self._ensure_active_device(sp)
                if device_id:
                    if tracks:
                        track = tracks[0]
                        artist_name = track["artists"][0]["name"]
                        sp.start_playback(device_id=device_id, uris=[track["uri"]])
                        return f"Now playing '{track['name']}' by {artist_name} on Spotify."
                    if playlists:
                        pl = playlists[0]
                        sp.start_playback(device_id=device_id, context_uri=pl["uri"])
                        return f"Now playing playlist '{pl['name']}' on Spotify."
                    if artists:
                        ar = artists[0]
                        sp.start_playback(device_id=device_id, context_uri=ar["uri"])
                        return f"Now playing {ar['name']} on Spotify."
            except Exception:
                # Fall through to desktop URI launcher (works even on Spotify Free)
                pass

        # 2. Fallback: Spotify URI (works without API keys or Premium)
        track_id = _find_spotify_track_id_web(query)
        encoded = urllib.parse.quote(query)
        spotify_uri = f"spotify:track:{track_id}" if track_id else f"spotify:search:{encoded}"
        if os.name == "nt":
            try:
                # A registered Spotify URI launches the desktop app from a closed state.
                os.startfile(spotify_uri)
                if track_id:
                    return f"Opened the requested track in Spotify: '{query}'."
                return f"Opened Spotify search for '{query}'."
            except OSError:
                pass

        if open_url(f"https://open.spotify.com/search/{encoded}"):
            return f"Opened Spotify web search for '{query}'."
        return "ERROR: Could not open Spotify or start the web browser."

    def control(self, action: str) -> str:
        """Control playback: pause, resume, next, previous."""
        act = action.strip().lower()
        sp = self._get_api_client()
        if sp is not None:
            try:
                if act in ("pause", "stop"):
                    sp.pause_playback()
                    return "Paused Spotify."
                if act in ("play", "resume", "continue"):
                    device_id = self._ensure_active_device(sp)
                    sp.start_playback(device_id=device_id)
                    return "Resumed Spotify playback."
                if act in ("next", "skip"):
                    sp.next_track()
                    return "Skipped to the next track on Spotify."
                if act in ("previous", "prev", "back"):
                    sp.previous_track()
                    return "Went back to the previous track on Spotify."
            except Exception as error:
                return f"Spotify control failed: {error}"

        # Windows Media Key fallback if API isn't configured
        VK_MEDIA_NEXT_TRACK = 0xB0
        VK_MEDIA_PREV_TRACK = 0xB1
        VK_MEDIA_PLAY_PAUSE = 0xB3
        KEYEVENTF_KEYUP = 0x0002
        key_map = {
            "pause": VK_MEDIA_PLAY_PAUSE,
            "stop": VK_MEDIA_PLAY_PAUSE,
            "resume": VK_MEDIA_PLAY_PAUSE,
            "continue": VK_MEDIA_PLAY_PAUSE,
            "play": VK_MEDIA_PLAY_PAUSE,
            "next": VK_MEDIA_NEXT_TRACK,
            "skip": VK_MEDIA_NEXT_TRACK,
            "previous": VK_MEDIA_PREV_TRACK,
            "prev": VK_MEDIA_PREV_TRACK,
            "back": VK_MEDIA_PREV_TRACK,
        }
        vk = key_map.get(act)
        if vk:
            user32 = ctypes.windll.user32
            user32.keybd_event(vk, 0, 0, 0)
            time.sleep(0.05)
            user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
            return f"Sent '{act}' media command to Spotify."
        return f"Unknown Spotify action: {action}"


_spotify = SpotifyController()


def open_spotify() -> str:
    """Open the Spotify application on the user's computer."""
    return _spotify.open_app()


def play_spotify(query: str) -> str:
    """Search and play a song, artist, or playlist on Spotify.

    Args:
        query: Song name, artist name, or playlist name to play on Spotify.
    """
    result = _spotify.play(query)
    if str(result).startswith(("Now playing", "Opened and started playing")):
        activity.set_music(True)
    return result


def control_spotify(action: str) -> str:
    """Control Spotify playback: 'pause', 'resume', 'next', or 'previous'.

    Args:
        action: One of 'pause', 'resume', 'next', 'previous'.
    """
    result = _spotify.control(action)
    act = action.strip().lower()
    if "failed" not in str(result).lower():
        if act in ("pause", "stop"):
            activity.set_music(False)
        elif act in ("play", "resume", "continue", "next", "skip", "previous", "prev", "back"):
            activity.set_music(True)
    return result
