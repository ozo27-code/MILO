"""Handles the text typed by the user: built-in commands first, then the AI.

handle() does not print anything: it returns a CommandResult, and the app
prints it. This makes the commands easy to test.
"""

from dataclasses import dataclass
from datetime import datetime

from ..integrations.gemini_client import AIError
from .display import prepare_for_terminal


@dataclass
class CommandResult:
    output: str = ""     # text to print (empty = print nothing)
    exit: bool = False   # True = shut MILO down


HELP_TEXT = """
MILO COMMANDS
-------------------------
help        - Show commands
time        - Show current time
status      - Show system status
hello       - Say hello
esp32       - Show ESP32 connection details
say <text>  - Send text to the ESP32 display
reset       - Clear the AI conversation
exit        - Shutdown MILO

Anything else you type is sent to the AI.
-------------------------
"""


class CommandHandler:
    def __init__(self, app):
        # needs: name, version, running, hardware (HardwareService or None),
        #        ai (GeminiChat or None)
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

        return CommandResult(self._chat(raw))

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

    def _status(self) -> str:
        return f"""
MILO SYSTEM STATUS
-------------------------
Name: {self.app.name}
Version: {self.app.version}
Running: {self.app.running}
ESP32: {self._hardware_summary()}
AI: {self._ai_summary()}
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

    # ---- AI -------------------------------------------------------------
    def _reset(self) -> str:
        ai = getattr(self.app, "ai", None)
        if ai is not None:
            ai.reset()
        return "MILO > Conversation cleared."

    def _chat(self, text: str) -> str:
        ai = getattr(self.app, "ai", None)
        if ai is None or not ai.available:
            message = (f"MILO > I don't understand '{text.lower()}'.\n"
                       "MILO > Type 'help' to see available commands.")
            if ai is not None:
                message += "\nMILO > (To chat with me, add GEMINI_API_KEY to your .env file.)"
            return message
        try:
            return "MILO > " + prepare_for_terminal(ai.ask(text), indent=7)
        except AIError as error:
            return f"MILO > Sorry, the AI failed: {error}"
