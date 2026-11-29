"""Wake-word ('Hey MILO') and continuous follow-up conversation manager."""

import re
import threading
import time
from typing import Callable, Optional

from ..core import config
from .listener import MicError, MicListener

_END_CHAT_PHRASES = (
    "خلاص",
    "سلام",
    "شكرا يا مايلو",
    "شكراً يا مايلو",
    "اقفل الشات",
    "stop listening",
    "go to sleep",
    "goodbye milo",
    "bye milo",
)


class VoiceSession:
    """Manages IDLE (wake-word) <-> ACTIVE (continuous chat until silence timeout)."""

    def __init__(
        self,
        app,
        listener: Optional[MicListener] = None,
        on_utterance: Optional[Callable[[str], None]] = None,
        on_log: Optional[Callable[[str], None]] = None,
    ):
        self.app = app
        self.listener = listener or MicListener()
        self.on_utterance = on_utterance
        self.on_log = on_log

        self.enabled = config.MIC_ENABLED
        self.in_conversation = False
        self.state = "idle"
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if not self.enabled:
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop, name="milo-voice-session", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self.in_conversation = False
        self._set_state("idle")

    def wake_now(self) -> None:
        """Manually wake MILO into active conversation mode (e.g. from ESP32 presence or CLI)."""
        self.in_conversation = True
        self._set_state("listening")

    def _set_state(self, new_state: str) -> None:
        if self.state == new_state:
            return
        self.state = new_state
        hardware = getattr(self.app, "hardware", None)
        if hardware is not None:
            send_state = getattr(hardware, "send_state", None)
            if callable(send_state):
                send_state(new_state)

    def _log(self, message: str) -> None:
        if self.on_log:
            self.on_log(message)

    def _extract_after_wake_word(self, text: str) -> tuple[bool, str]:
        """Check if text starts with or contains 'Hey MILO', returning (matched, remaining_command)."""
        lowered = text.lower().strip()
        for phrase in config.WAKE_PHRASES:
            pattern = re.compile(rf"(?:^|\s){re.escape(phrase)}(?:[\s,،.!?؟]+|$)", re.IGNORECASE)
            match = pattern.search(lowered)
            if match:
                remainder = (text[:match.start()] + " " + text[match.end():]).strip(" ,،.!?؟")
                return True, remainder
        return False, text

    def _is_end_phrase(self, text: str) -> bool:
        lowered = text.lower().strip(" ,،.!?؟")
        return any(lowered == p or lowered.startswith(p + " ") for p in _END_CHAT_PHRASES)

    def _wait_until_done_speaking(self) -> None:
        speaker = getattr(self.app, "speaker", None)
        if speaker is None:
            return
        # Wait until speaker actually starts (if triggered just before) and finishes completely
        time.sleep(0.15)
        while speaker.is_speaking and not self._stop_event.is_set():
            self._set_state("speaking")
            time.sleep(0.08)
        # Brief settle pause after speech ends so room echo/tail is ignored before silence timer starts
        if not self._stop_event.is_set():
            time.sleep(0.35)

    def _loop(self) -> None:
        self._log("Mic active: say 'Hey MILO' to start talking.")
        while not self._stop_event.is_set() and getattr(self.app, "running", True):
            if not self.enabled:
                time.sleep(0.2)
                continue

            self._wait_until_done_speaking()

            if self.in_conversation:
                self._set_state("listening")
                silence_timeout = max(5.0, float(config.CHAT_SILENCE_TIMEOUT))
                try:
                    # Countdown starts right here AFTER MILO finishes speaking
                    spoken = self.listener.listen_once(
                        timeout=silence_timeout,
                        stop_check=lambda: self._stop_event.is_set() or not self.enabled,
                    )
                except MicError as error:
                    self._log(str(error))
                    self.enabled = False
                    self.in_conversation = False
                    self._set_state("idle")
                    break

                # If MILO started speaking while we were waiting, don't close the chat yet
                speaker = getattr(self.app, "speaker", None)
                if speaker is not None and speaker.is_speaking:
                    continue

                if not spoken:
                    self.in_conversation = False
                    self._set_state("idle")
                    self._log(f"Chat closed after {silence_timeout:g}s of silence. Say 'Hey MILO' to wake me.")
                    continue

                if self._is_end_phrase(spoken):
                    self.in_conversation = False
                    self._set_state("idle")
                    self._log(f"Heard '{spoken}' -> closing chat.")
                    if speaker:
                        speaker.speak_async("أشطا يا صاحبي، قفلت الشات.")
                    continue

                _, clean_command = self._extract_after_wake_word(spoken)
                if clean_command and self.on_utterance:
                    self._set_state("thinking")
                    self.on_utterance(clean_command)
            else:
                self._set_state("idle")
                try:
                    heard = self.listener.listen_once(
                        timeout=2.0,
                        stop_check=lambda: self._stop_event.is_set() or not self.enabled,
                    )
                except MicError as error:
                    self._log(str(error))
                    self.enabled = False
                    break

                if not heard:
                    continue

                woke, command = self._extract_after_wake_word(heard)
                if woke:
                    self.in_conversation = True
                    self._set_state("listening")
                    if command and self.on_utterance:
                        self._log(f"Wake word detected! Command: {command}")
                        self._set_state("thinking")
                        self.on_utterance(command)
                    else:
                        self._log("Wake word detected! Listening...")
                        speaker = getattr(self.app, "speaker", None)
                        if speaker and speaker.enabled:
                            speaker.speak_async("معاك يا صاحبي، قول.")