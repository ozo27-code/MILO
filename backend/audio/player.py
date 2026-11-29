"""Plays WAV (in-memory) and MP3 audio through the laptop speakers on Windows."""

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

        if not audio:
            raise SpeechError("no audio data to play")

        # Fast zero-disk playback for WAV audio returned by Gemini TTS
        if audio[:4] == b"RIFF":
            import winsound
            winsound.PlaySound(audio, winsound.SND_MEMORY)
            return

        import ctypes
        winmm = ctypes.windll.winmm

        def mci(command: str) -> int:
            return winmm.mciSendStringW(command, None, 0, None)

        fd, path = tempfile.mkstemp(suffix=".mp3")
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(audio)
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