"""Speaker = text-to-speech + player with smart chunking and speaking-state tracking."""

from concurrent.futures import ThreadPoolExecutor
import queue
import re
import threading
from typing import Callable, Iterable, Optional

from .tts import SpeechError

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?؟])\s+|\n+")


def _split_sentences(text: str, min_chars: int = 85) -> list[str]:
    raw_parts = [p.strip() for p in _SENTENCE_SPLIT.split(text.strip()) if p.strip()]
    if not raw_parts:
        return [text.strip()]

    # Merge very short sentences so TTS doesn't make multiple slow API calls
    merged: list[str] = []
    buf = ""
    for part in raw_parts:
        buf = f"{buf} {part}".strip() if buf else part
        if len(buf) >= min_chars:
            merged.append(buf)
            buf = ""
    if buf:
        if merged and len(buf) < 35:
            merged[-1] = f"{merged[-1]} {buf}".strip()
        else:
            merged.append(buf)
    return merged


class Speaker:
    def __init__(self, tts, player, enabled: bool = True,
                 on_error: Optional[Callable[[str], None]] = None):
        self.tts = tts
        self.player = player
        self.enabled = enabled
        self.on_error = on_error
        self._lock = threading.Lock()
        self._speaking_event = threading.Event()

    @property
    def is_speaking(self) -> bool:
        """True while MILO is synthesizing or playing audio (used to pause mic listening)."""
        return self._speaking_event.is_set()

    def speak(self, text: str) -> None:
        """Synthesize and play sentence-by-sentence so speech starts immediately."""
        sentences = _split_sentences(text)
        with self._lock:
            self._speaking_event.set()
            try:
                if len(sentences) == 1:
                    self.player.play(self.tts.synthesize(sentences[0]))
                    return

                with ThreadPoolExecutor(max_workers=1) as pool:
                    next_future = pool.submit(self.tts.synthesize, sentences[0])
                    for index in range(len(sentences)):
                        audio = next_future.result()
                        if index + 1 < len(sentences):
                            next_future = pool.submit(self.tts.synthesize, sentences[index + 1])
                        self.player.play(audio)
            finally:
                self._speaking_event.clear()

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

    def speak_stream(self, chunks: Iterable[str], min_chars: int = 85) -> Optional[threading.Thread]:
        """Synthesize and speak chunks incrementally as streamed text arrives."""
        if not self.enabled:
            return None

        sentence_q: queue.Queue[Optional[str]] = queue.Queue()

        def producer() -> None:
            buf = ""
            try:
                for piece in chunks:
                    buf += piece
                    while len(buf) >= min_chars:
                        match = _SENTENCE_SPLIT.search(buf)
                        if not match:
                            break
                        sentence = buf[:match.start()].strip()
                        buf = buf[match.end():]
                        if sentence:
                            sentence_q.put(sentence)
                tail = buf.strip()
                if tail:
                    sentence_q.put(tail)
            finally:
                sentence_q.put(None)

        def consumer() -> None:
            with self._lock:
                self._speaking_event.set()
                try:
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        first = sentence_q.get()
                        if first is None:
                            return
                        current_future = pool.submit(self.tts.synthesize, first)
                        while True:
                            next_sentence = sentence_q.get()
                            next_future = (
                                pool.submit(self.tts.synthesize, next_sentence)
                                if next_sentence is not None
                                else None
                            )
                            audio = current_future.result()
                            self.player.play(audio)
                            if next_future is None:
                                break
                            current_future = next_future
                except SpeechError as error:
                    if self.on_error:
                        self.on_error(str(error))
                finally:
                    self._speaking_event.clear()

        threading.Thread(target=producer, name="milo-tts-feed", daemon=True).start()
        player_thread = threading.Thread(target=consumer, name="milo-speaker", daemon=True)
        player_thread.start()
        return player_thread