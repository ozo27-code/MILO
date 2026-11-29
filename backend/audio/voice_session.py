"""Wake-word ('Hey MILO') and continuous follow-up conversation manager."""

import random
import re
import threading
import time
from typing import Callable, Optional

from ..core import config
from .listener import MicError, MicListener

_END_CHAT_PHRASES = (
    "خلاص",
    "سلام",
    "كفاية",
    "كفايه",
    "شكرا يا مايلو",
    "شكراً يا مايلو",
    "اقفل الشات",
    "اقفل المحادثة",
    "اقفل",
    "نام يا مايلو",
    "تصبح على خير",
    "stop listening",
    "close chat",
    "go to sleep",
    "goodbye milo",
    "bye milo",
)

_WAKE_REPLIES = (
    "أيوة يا عم، إيه الدنيا؟",
    "صاحي والله، ارغي!",
    "معاك يا اسطى، قول.",
    "ها، خير يا رب؟",
    "سمعتك، شبيك لبيك لا بهزر قول عايز إيه.",
)

_GOODBYE_REPLIES = (
    "خلصانة، هروح ألعب شوية لحد ما تحتاجني.",
    "قشطا، فصلت وداني، لما تعوزني اندهلي.",
    "تمام يا عم، سلام مؤقت.",
    "ماشي، هرجع أريح شوية ع المكتب.",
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
        """Manually wake MILO into active conversation mode."""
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
        return any(
            lowered == p or lowered.startswith(p + " ") or lowered.endswith(" " + p)
            for p in _END_CHAT_PHRASES
        )

    def _wait_until_done_speaking(self) -> bool:
        """Wait only if MILO is currently speaking. Returns True if speech was awaited."""
        speaker = getattr(self.app, "speaker", None)
        if speaker is None or not speaker.is_speaking:
            return False
        while speaker.is_speaking and not self._stop_event.is_set():
            self._set_state("speaking")
            time.sleep(0.08)
        if not self._stop_event.is_set():
            time.sleep(0.60)
        return True

    def _loop(self) -> None:
        self._log("Mic active: say 'Hey MILO' or 'يا مايلو' to start talking.")
        need_drain = True

        while not self._stop_event.is_set() and getattr(self.app, "running", True):
            if not self.enabled:
                time.sleep(0.2)
                continue

            if self._wait_until_done_speaking():
                need_drain = True

            if self.in_conversation:
                self._set_state("listening")
                silence_timeout = max(10.0, float(config.CHAT_SILENCE_TIMEOUT))
                deadline = time.monotonic() + silence_timeout
                spoken: Optional[str] = None

                while not self._stop_event.is_set() and self.in_conversation:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break

                    speaker = getattr(self.app, "speaker", None)
                    if speaker is not None and speaker.is_speaking:
                        break

                    try:
                        spoken = self.listener.listen_once(
                            timeout=remaining,
                            stop_check=lambda: self._stop_event.is_set() or not self.enabled,
                            wake_mode=False,
                            drain_stale=need_drain,
                        )
                        need_drain = False
                    except MicError as error:
                        self._log(str(error))
                        self.enabled = False
                        self.in_conversation = False
                        self._set_state("idle")
                        spoken = None
                        break

                    if spoken:
                        break

                if not self.enabled:
                    break

                speaker = getattr(self.app, "speaker", None)
                if speaker is not None and speaker.is_speaking:
                    continue

                if not spoken:
                    self.in_conversation = False
                    self._set_state("idle")
                    need_drain = True
                    self._log(f"Chat closed after {silence_timeout:g}s of silence. Say 'يا مايلو' to wake me.")
                    continue

                if self._is_end_phrase(spoken):
                    self.in_conversation = False
                    self._set_state("idle")
                    self._log(f"Heard '{spoken}' -> chat closed. Waiting for wake word ('يا مايلو')...")
                    if speaker and speaker.enabled:
                        speaker.speak_async(random.choice(_GOODBYE_REPLIES))
                        time.sleep(0.25)
                        self._wait_until_done_speaking()
                    need_drain = True
                    continue

                _, clean_command = self._extract_after_wake_word(spoken)
                if clean_command and self.on_utterance:
                    self._set_state("thinking")
                    self.on_utterance(clean_command)
                    time.sleep(0.20)
                    need_drain = True
            else:
                self._set_state("idle")
                hardware = getattr(self.app, "hardware", None)
                if hardware is not None and not hardware.connected:
                    time.sleep(0.4)
                    need_drain = True
                    continue

                try:
                    heard = self.listener.listen_once(
                        timeout=8.0,
                        stop_check=lambda: self._stop_event.is_set() or not self.enabled,
                        wake_mode=True,
                        drain_stale=need_drain,
                    )
                    need_drain = False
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
                        time.sleep(0.20)
                    else:
                        self._log("Wake word detected! Listening...")
                        speaker = getattr(self.app, "speaker", None)
                        if speaker and speaker.enabled:
                            speaker.speak_async(random.choice(_WAKE_REPLIES))
                            time.sleep(0.25)
                            self._wait_until_done_speaking()
                    need_drain = True