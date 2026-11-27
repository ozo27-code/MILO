"""Handles the text typed by the user: built-in commands first, then the AI.

handle() does not print or speak anything: it returns a CommandResult, and the app
prints it (and speaks result.speak). This makes the commands easy to test.
"""

from dataclasses import dataclass
from datetime import datetime

from ..integrations.gemini_client import AIError
from .display import prepare_for_terminal


@dataclass
class CommandResult:
    output: str = ""     # text to print (empty = print nothing)
    exit: bool = False   # True = shut MILO down
    speak: str = ""      # text to say out loud (empty = say nothing)


HELP_TEXT = """
MILO COMMANDS
-------------------------
help        - Show commands
time        - Show current time
status      - Show system status
hello       - Say hello
esp32       - Show ESP32 connection details
say <text>  - Send text to the ESP32 display
speak <text>- Say a text out loud (tests the voice)
voice       - Show if the voice is on  (voice on / voice off)
reset       - Clear the AI conversation
exit        - Shutdown MILO

Anything else you type is sent to the AI.
-------------------------
"""


class CommandHandler:
    def __init__(self, app):
        # needs: name, version, running, hardware (HardwareService or None),
        #        ai (GeminiChat or None), speaker (Speaker or None)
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
        if lowered == "hello":
            return CommandResult("MILO > Hello! How can I help you?")
        if lowered == "esp32":
            return CommandResult(self._esp32())
        if lowered == "reset":
            return CommandResult(self._reset())
        if lowered == "say" or lowered.startswith("say "):
            return CommandResult(self._say(raw[3:].strip()))
        if lowered == "speak" or lowered.startswith("speak "):
            return self._speak(raw[5:].strip())
        if lowered == "voice" or lowered.startswith("voice "):
            return CommandResult(self._voice(lowered[5:].strip()))

        return self._chat(raw)

    # ---- status ---------------------------------------------------------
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

    def _status(self) -> str:
        return f"""
MILO SYSTEM STATUS
-------------------------
Name: {self.app.name}
Version: {self.app.version}
Running: {self.app.running}
ESP32: {self._hardware_summary()}
AI: {self._ai_summary()}
Voice: {self._voice_summary()}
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

    # ---- voice ----------------------------------------------------------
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
            reply = ai.ask(text)
        except AIError as error:
            return CommandResult(f"MILO > Sorry, the AI failed: {error}")
        return CommandResult("MILO > " + prepare_for_terminal(reply, indent=7), speak=reply)
