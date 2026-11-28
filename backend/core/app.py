"""The MILO application: startup, command loop and shutdown."""

from . import config
from .command_handler import CommandHandler
from ..audio.player import WindowsMp3Player
from ..audio.speaker import Speaker
from ..audio.tts import EdgeTTS
from ..hardware.service import HardwareService
from ..integrations.gemini_client import GeminiChat
from ..integrations.tools import DEFAULT_TOOLS


class MILO:
    def __init__(self):
        self.name = config.APP_NAME
        self.version = config.APP_VERSION
        self.running = False

        self.hardware = None
        if config.HARDWARE_ENABLED:
            self.hardware = HardwareService(
                config.HARDWARE_HOST, config.HARDWARE_PORT, notify=self._notify)

        self.ai = GeminiChat(
            config.GEMINI_API_KEY,
            config.GEMINI_MODEL,
            config.AI_SYSTEM_PROMPT,
            tools=DEFAULT_TOOLS,
        )

        self.speaker = Speaker(
            EdgeTTS(config.TTS_VOICE_AR, config.TTS_VOICE_EN),
            WindowsMp3Player(),
            enabled=config.TTS_ENABLED,
            on_error=self._notify_voice)

        self.commands = CommandHandler(self)

    def start(self):
        self.running = True

        print("\n" + "=" * 45)
        print(f"       {self.name} AI ASSISTANT")
        print(f"       Version {self.version}")
        print("=" * 45)

        self._start_hardware()
        self._show_ai_state()
        print(f"MILO: Voice is {'on' if self.speaker.enabled else 'off'}.")

        print("\nMILO: Hello! I'm ready to assist you.")
        print("Type 'help' to see available commands.\n")

        self.command_loop()

    def _start_hardware(self):
        if self.hardware is None:
            print("\nMILO: Hardware server is disabled.")
        elif self.hardware.start():
            print(f"\nMILO: Waiting for the ESP32 on port {config.HARDWARE_PORT}...")
        else:
            print(f"\nMILO: Could not start the hardware server ({self.hardware.error}).")
            print("MILO: Continuing without hardware. Is another MILO window still open?")

    def _show_ai_state(self):
        if self.ai.available:
            print(f"MILO: AI ready ({self.ai.model}).")
        else:
            print("MILO: AI is off. Add GEMINI_API_KEY to your .env file to chat with me.")

    def command_loop(self):
        while self.running:
            try:
                command = input("You > ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.stop()
                break

            result = self.commands.handle(command)
            if result.output:
                print(result.output)
            if result.speak:
                self.speaker.speak_async(result.speak)
            if result.exit:
                self.stop()

    def _notify(self, text):
        # called from the hardware thread; redraw the prompt afterwards
        print(f"\n[HW] {text}\nYou > ", end="", flush=True)

    def _notify_voice(self, text):
        # called from the speaker thread; redraw the prompt afterwards
        print(f"\n[VOICE] {text}\nYou > ", end="", flush=True)

    def stop(self):
        print("\nMILO > Shutting down. Goodbye!")
        self.running = False
        if self.hardware is not None:
            self.hardware.stop()