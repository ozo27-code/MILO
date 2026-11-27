"""Speaker = text-to-speech + player. The rest of MILO only uses Speaker.speak_async()."""

import threading
from typing import Callable, Optional

from .tts import SpeechError


class Speaker:
    def __init__(self, tts, player, enabled: bool = True,
                 on_error: Optional[Callable[[str], None]] = None):
        self.tts = tts
        self.player = player
        self.enabled = enabled
        self.on_error = on_error
        self._lock = threading.Lock()  # replies are spoken one after another, never mixed

    def speak(self, text: str) -> None:
        """Say the text and wait until it is finished. Raises SpeechError on failure."""
        with self._lock:
            self.player.play(self.tts.synthesize(text))

    def speak_async(self, text: str) -> Optional[threading.Thread]:
        """Say the text in the background so you can keep typing."""
        if not self.enabled or not text.strip():
            return None

        def work() -> None:
            try:
                self.speak(text)
            except SpeechError as error:
                if self.on_error:
                    self.on_error(str(error))

        thread = threading.Thread(target=work, name="milo-speaker", daemon=True)
        thread.start()
        return thread
