"""Plays MP3 audio through the laptop speakers (Windows only, no extra packages).

Later, when the MAX98357A amplifier arrives, a second player can send the audio
to the ESP32 instead. It only needs the same method:  play(mp3_bytes).
"""

import os
import sys
import tempfile

from .tts import SpeechError


class WindowsMp3Player:
    ALIAS = "milo_tts"

    def play(self, mp3: bytes) -> None:
        """Play the sound and wait until it finishes."""
        if sys.platform != "win32":
            raise SpeechError("playing sound is only supported on Windows for now")

        import ctypes
        winmm = ctypes.windll.winmm

        def mci(command: str) -> int:
            return winmm.mciSendStringW(command, None, 0, None)

        fd, path = tempfile.mkstemp(suffix=".mp3")
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(mp3)
            if mci(f'open "{path}" type mpegvideo alias {self.ALIAS}') != 0:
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
