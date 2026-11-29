"""Handles the text typed or spoken by the user: built-in commands first, then the AI."""

from dataclasses import dataclass
from datetime import datetime
import re

from ..integrations.gemini_client import AIError
from .display import prepare_for_terminal

_EMOTION_RE = re.compile(r"^\s*\[([A-Za-z_]+)\]\s*")


def extract_emotion(text: str) -> tuple[str, str]:
    """Strip leading [EMOTION] tag from AI reply and return (emotion, clean_text)."""
    match = _EMOTION_RE.match(text)
    if match:
        return match.group(1).lower(), text[match.end():].strip()
    return "neutral", text.strip()


@dataclass
class CommandResult:
    output: str = ""
    exit: bool = False
    speak: str = ""


HELP_TEXT = """
MILO COMMANDS
-------------------------
help        - Show commands
time        - Show current time
status      - Show system status
memory      - Show what MILO remembers about you
hello       - Say hello
esp32       - Show ESP32 connection details
say <text>  - Send text to the ESP32 display
speak <text>- Say a text out loud (tests the voice)
voice       - Show if the voice is on  (voice on / voice off)
mic         - Show if the mic is on    (mic on / mic off)
wake        - Wake MILO into active conversation mode
reset       - Clear the current AI chat (keeps saved facts)
exit        - Shutdown MILO

Anything else you type or say is sent to the AI.
-------------------------
"""


class CommandHandler:
    def __init__(self, app):
        self.app = app

    def handle(self, raw: str) -> CommandResult:
        raw = raw.strip()
        lowered = raw.lower()

        if not raw:
            return CommandResult()
        if lowered in ("exit", "quit"):
            return CommandResult(exit=True)
        if lowered == "help":
            return CommandResult(HELP_TEXT)
        if lowered == "time":
            return CommandResult(f"MILO > Current time: {datetime.now():%I:%M:%S %p}")
        if lowered == "status":
            return CommandResult(self._status())
        if lowered == "memory":
            return CommandResult(self._memory())
        if lowered == "hello":
            return CommandResult("MILO > Hello! How can I help you?")
        if lowered == "esp32":
            return CommandResult(self._esp32())
        if lowered == "reset":
            return CommandResult(self._reset())
        if lowered == "wake":
            return self._wake()
        if lowered == "say" or lowered.startswith("say "):
            return CommandResult(self._say(raw[3:].strip()))
        if lowered == "speak" or lowered.startswith("speak "):
            return self._speak(raw[5:].strip())
        if lowered == "voice" or lowered.startswith("voice "):
            return CommandResult(self._voice(lowered[5:].strip()))
        if lowered == "mic" or lowered.startswith("mic "):
            return CommandResult(self._mic(lowered[3:].strip()))

        return self._chat(raw)

    # ---- status & memory ------------------------------------------------
    def _hardware_summary(self) -> str:
        hardware = self.app.hardware
        return "hardware server disabled" if hardware is None else hardware.summary()

    def _ai_summary(self) -> str:
        ai = getattr(self.app, "ai", None)
        if ai is None:
            return "off"
        if not ai.available:
            return "off (no GEMINI_API_KEY)"
        return f"ready ({ai.model})"

    def _voice_summary(self) -> str:
        speaker = getattr(self.app, "speaker", None)
        if speaker is None:
            return "not available"
        return "on" if speaker.enabled else "off"

    def _mic_summary(self) -> str:
        session = getattr(self.app, "voice_session", None)
        if session is None:
            return "not available"
        if not session.enabled:
            return "off"
        mode = "active chat" if session.in_conversation else "waiting for 'Hey MILO'"
        return f"on ({mode})"

    def _memory(self) -> str:
        memory = getattr(self.app, "memory", None)
        if memory is None:
            return "MILO > Memory is not enabled."
        facts = memory.get_facts()
        if not facts:
            return "MILO > I don't have any saved facts about you yet. Just tell me about yourself!"
        lines = "\n".join(f"  - {prepare_for_terminal(fact, indent=4)}" for fact in facts)
        return f"MILO > What I remember about you:\n{lines}"

    def _status(self) -> str:
        memory = getattr(self.app, "memory", None)
        mem_count = len(memory.get_facts()) if memory is not None else 0
        return f"""
MILO SYSTEM STATUS
-------------------------
Name: {self.app.name}
Version: {self.app.version}
Running: {self.app.running}
ESP32: {self._hardware_summary()}
AI: {self._ai_summary()}
Voice: {self._voice_summary()}
Mic: {self._mic_summary()}
Memory: {mem_count} saved fact(s)
-------------------------
"""

    # ---- hardware commands ----------------------------------------------
    def _esp32(self) -> str:
        hardware = self.app.hardware
        if hardware is None:
            return "MILO > Hardware server is disabled."
        return "MILO > ESP32: " + hardware.details()

    def _say(self, text: str) -> str:
        if not text:
            return "MILO > Usage: say <text>"
        hardware = self.app.hardware
        if hardware is None:
            return "MILO > Hardware server is disabled."
        if hardware.send_display(text):
            return f"MILO > Sent to ESP32: {text}"
        return "MILO > No ESP32 connected."

    # ---- voice & mic ----------------------------------------------------
    def _speak(self, text: str) -> CommandResult:
        speaker = getattr(self.app, "speaker", None)
        if speaker is None:
            return CommandResult("MILO > Voice is not available.")
        if not text:
            return CommandResult("MILO > Usage: speak <text>")
        if not speaker.enabled:
            return CommandResult("MILO > Voice is off. Type: voice on")
        return CommandResult(f"MILO > Speaking: {prepare_for_terminal(text, indent=17)}",
                             speak=text)

    def _voice(self, argument: str) -> str:
        speaker = getattr(self.app, "speaker", None)
        if speaker is None:
            return "MILO > Voice is not available."
        if argument == "on":
            speaker.enabled = True
        elif argument == "off":
            speaker.enabled = False
        elif argument:
            return "MILO > Usage: voice  |  voice on  |  voice off"
        return f"MILO > Voice is {'on' if speaker.enabled else 'off'}."

    def _mic(self, argument: str) -> str:
        session = getattr(self.app, "voice_session", None)
        if session is None:
            return "MILO > Mic is not available."
        if argument == "on":
            session.enabled = True
            session.start()
        elif argument == "off":
            session.enabled = False
            session.in_conversation = False
        elif argument:
            return "MILO > Usage: mic  |  mic on  |  mic off"
        return f"MILO > Mic is {'on' if session.enabled else 'off'}."

    def _wake(self) -> CommandResult:
        session = getattr(self.app, "voice_session", None)
        if session is None:
            return CommandResult("MILO > Voice session is not available.")
        session.wake_now()
        return CommandResult("MILO > Awake and listening...", speak="أيوة يا عم، إيه الدنيا؟")

    # ---- AI -------------------------------------------------------------
    def _reset(self) -> str:
        ai = getattr(self.app, "ai", None)
        if ai is not None:
            ai.reset()
        return "MILO > Conversation cleared."

    def _chat(self, text: str) -> CommandResult:
        ai = getattr(self.app, "ai", None)
        if ai is None or not ai.available:
            message = (f"MILO > I don't understand '{text.lower()}'.\n"
                       "MILO > Type 'help' to see available commands.")
            if ai is not None:
                message += "\nMILO > (To chat with me, add GEMINI_API_KEY to your .env file.)"
            return CommandResult(message)
        try:
            raw_reply = ai.ask(text)
        except AIError as error:
            return CommandResult(f"MILO > Sorry, the AI failed: {error}")

        emotion, reply = extract_emotion(raw_reply)
        hardware = getattr(self.app, "hardware", None)
        if hardware is not None:
            hardware.send_emotion(emotion)

        return CommandResult("MILO > " + prepare_for_terminal(reply, indent=7), speak=reply)