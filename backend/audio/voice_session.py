"""Wake-word ('Hey MILO') and continuous conversation manager with true silence tracking."""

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

_EXTRA_WAKE_VARIANTS = (
    "يا مايلو",
    "يا ميلو",
    "يامايلو",
    "ياميلو",
    "يا ماي لو",
    "يا مايلوا",
    "هاي مايلو",
    "هاي ميلو",
    "مايلو",
    "ميلو",
    "hey milo",
    "hi milo",
    "milo",
)

_WAKE_REPLIES = (
    "أيوة؟",
    "معاك.",
    "ها، قول؟",
    "سامعك.",
)

_GOODBYE_REPLIES = (
    "خلصانة، قفلت الشات.",
    "قشطا، لما تعوزني اندهلي.",
    "تمام، سلام مؤقت.",
)


class VoiceSession:
    """Manages IDLE (wake-word) <-> ACTIVE (continuous chat until true silence timeout)."""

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
        """Check if text starts with or contains 'Hey MILO' / 'يا مايلو', returning (matched, remaining_command)."""
        lowered = text.lower().strip()
        all_phrases = list(dict.fromkeys([*config.WAKE_PHRASES, *_EXTRA_WAKE_VARIANTS]))
        for phrase in all_phrases:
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
        """Wait while MILO speaks + allow ESP32 ring buffer tail to finish playing cleanly."""
        speaker = getattr(self.app, "speaker", None)
        if speaker is None or not speaker.is_speaking:
            return False

        while speaker.is_speaking and not self._stop_event.is_set():
            self._set_state("speaking")
            time.sleep(0.04)

        hardware = getattr(self.app, "hardware", None)
        if hardware is not None and hardware.connected:
            time.sleep(1.15)
        else:
            time.sleep(0.20)
        return True

    def _wait_for_tts_start(self, max_wait: float = 0.55) -> None:
        """Give async TTS a moment to start speaking after on_utterance so we don't jump early."""
        speaker = getattr(self.app, "speaker", None)
        if speaker is None or not getattr(speaker, "enabled", True):
            return
        deadline = time.monotonic() + max_wait
        while time.monotonic() < deadline and not self._stop_event.is_set():
            if speaker.is_speaking:
                return
            time.sleep(0.03)

    def _loop(self) -> None:
        self._log("Mic active: say 'Hey MILO' or 'يا مايلو' to start talking.")
        need_drain = True

        while not self._stop_event.is_set() and getattr(self.app, "running", True):
            if not self.enabled:
                time.sleep(0.2)
                continue

            just_spoke = self._wait_until_done_speaking()

            if self.in_conversation:
                was_listening = (self.state == "listening")
                self.state = "listening"
                hw = getattr(self.app, "hardware", None)
                if hw is not None:
                    hw.send_state("listening")
                if not was_listening:
                    time.sleep(0.22)
                self.listener.drain_buffer()

                silence_timeout = max(15.0, float(config.CHAT_SILENCE_TIMEOUT))
                deadline = time.monotonic() + silence_timeout
                spoken: Optional[str] = None
                speech_detected = False
                unrecognized_retries = 0

                def _on_speech_start() -> None:
                    nonlocal speech_detected
                    speech_detected = True

                while not self._stop_event.is_set() and self.in_conversation:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break

                    speaker = getattr(self.app, "speaker", None)
                    if speaker is not None and speaker.is_speaking:
                        break

                    speech_detected = False
                    try:
                        spoken = self.listener.listen_once(
                            timeout=remaining,
                            stop_check=lambda: self._stop_event.is_set() or not self.enabled,
                            wake_mode=False,
                            drain_stale=False,
                            on_speech_start=_on_speech_start,
                        )
                    except MicError as error:
                        self._log(str(error))
                        self.enabled = False
                        self.in_conversation = False
                        self._set_state("idle")
                        spoken = None
                        break

                    if spoken:
                        break

                    # Never count speaking/STT time as silence; grant up to 3 retry windows if unintelligible
                    if speech_detected and unrecognized_retries < 3:
                        unrecognized_retries += 1
                        deadline = time.monotonic() + 12.0
                        self._log("Speech was detected, but I couldn't understand it. Asking you to repeat.")
                        speaker = getattr(self.app, "speaker", None)
                        if speaker is not None and getattr(speaker, "enabled", True):
                            speaker.speak_async("مش واضح كلامك، قولها تاني من فضلك.")
                            self._wait_for_tts_start(0.45)
                            self._wait_until_done_speaking()
                    else:
                        break

                if not self.enabled:
                    break

                speaker = getattr(self.app, "speaker", None)
                if speaker is not None and speaker.is_speaking:
                    continue

                if not spoken:
                    self.in_conversation = False
                    self._set_state("idle")
                    self._log(f"Chat closed after {silence_timeout:g}s of silence. Say 'يا مايلو' to wake me.")
                    continue

                if self._is_end_phrase(spoken):
                    self.in_conversation = False
                    self._set_state("idle")
                    self._log(f"Heard '{spoken}' -> chat closed. Waiting for wake word ('يا مايلو')...")
                    if speaker and speaker.enabled:
                        speaker.speak_async(random.choice(_GOODBYE_REPLIES))
                        self._wait_for_tts_start(0.45)
                        self._wait_until_done_speaking()
                    continue

                _, clean_command = self._extract_after_wake_word(spoken)
                if clean_command and self.on_utterance:
                    self._set_state("thinking")
                    self.on_utterance(clean_command)
                    self._wait_for_tts_start(0.55)
            else:
                self._set_state("idle")
                hardware = getattr(self.app, "hardware", None)
                if hardware is not None and not hardware.connected:
                    time.sleep(0.3)
                    need_drain = True
                    continue

                try:
                    heard = self.listener.listen_once(
                        timeout=8.0,
                        stop_check=lambda: self._stop_event.is_set() or not self.enabled,
                        wake_mode=True,
                        drain_stale=need_drain or just_spoke,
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
                    if command and self.on_utterance:
                        self._log(f"Wake word detected! Command: {command}")
                        self._set_state("thinking")
                        self.on_utterance(command)
                        self._wait_for_tts_start(0.55)
                    else:
                        self._log("Wake word detected! Listening...")
                        speaker = getattr(self.app, "speaker", None)
                        if speaker and speaker.enabled:
                            speaker.speak_async(random.choice(_WAKE_REPLIES))
                            self._wait_for_tts_start(0.45)
                            self._wait_until_done_speaking()
                        self._set_state("listening")
                else:
                    self._log(f"Ignored (no wake word): {heard}")


