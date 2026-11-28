"""Plays WAV and MP3 audio through the laptop speakers (Windows native winmm.dll)."""

import os
import sys
import tempfile

from .tts import SpeechError


class WindowsMp3Player:
    ALIAS = "milo_tts"

    def play(self, audio: bytes) -> None:
        """Play WAV or MP3 bytes and wait until finished."""
        if sys.platform != "win32":
            raise SpeechError("playing sound is only supported on Windows for now")

        import ctypes
        winmm = ctypes.windll.winmm

        def mci(command: str) -> int:
            return winmm.mciSendStringW(command, None, 0, None)

        is_wav = audio[:4] == b"RIFF"
        suffix = ".wav" if is_wav else ".mp3"
        media_type = "waveaudio" if is_wav else "mpegvideo"

        fd, path = tempfile.mkstemp(suffix=suffix)
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(audio)
            if mci(f'open "{path}" type {media_type} alias {self.ALIAS}') != 0:
                raise SpeechError("Windows could not open the audio")
            try:
                mci(f"play {self.ALIAS} wait")
            finally:
                mci(f"close {self.ALIAS}")
        finally:
            try:
                os.remove(path)
            except OSError:
                pass