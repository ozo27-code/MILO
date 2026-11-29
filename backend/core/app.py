"""The MILO application: startup, voice/text command loop, and shutdown."""

import queue
import threading
from typing import Optional

from . import config
from .command_handler import CommandHandler, extract_emotion
from .display import prepare_for_terminal
from .memory import MemoryStore
from ..audio.listener import MicListener
from ..audio.player import WindowsMp3Player
from ..audio.speaker import Speaker
from ..audio.tts import EdgeTTS, GeminiTTS
from ..audio.voice_session import VoiceSession
from ..hardware.service import HardwareService
from ..integrations.gemini_client import AIError, GeminiChat
from ..integrations.tools import DEFAULT_TOOLS, set_memory_store

_BUILTIN_PREFIXES = (
    "exit", "quit", "help", "time", "status", "memory", "hello",
    "esp32", "reset", "wake", "say", "speak", "voice", "mic",
)


class _HybridAudioPlayer:
    """Routes audio to the ESP32 speaker when connected, otherwise laptop speakers."""

    def __init__(self, hardware, fallback_player):
        self.hardware = hardware
        self.fallback_player = fallback_player

    def play(self, audio: bytes) -> None:
        if self.hardware is not None and self.hardware.connected:
            self.hardware.play_audio(audio)
        else:
            self.fallback_player.play(audio)


class MILO:
    def __init__(self):
        self.name = config.APP_NAME
        self.version = config.APP_VERSION
        self.running = False
        self._turn_lock = threading.Lock()

        self.memory = MemoryStore()
        set_memory_store(self.memory)

        self.hardware = None
        if config.HARDWARE_ENABLED:
            self.hardware = HardwareService(
                config.HARDWARE_HOST, config.HARDWARE_PORT, notify=self._notify)

        self.ai = GeminiChat(
            config.GEMINI_API_KEY,
            config.GEMINI_MODEL,
            config.AI_SYSTEM_PROMPT,
            tools=DEFAULT_TOOLS,
            memory=self.memory,
        )

        edge_tts = EdgeTTS(config.TTS_VOICE_AR, config.TTS_VOICE_EN)
        if config.TTS_PROVIDER == "gemini" and (
            config.GEMINI_TTS_API_KEY or config.GEMINI_TTS_BACKUP_API_KEY
        ):
            self._tts_engine = GeminiTTS(
                config.GEMINI_TTS_API_KEY,
                voice_name=config.GEMINI_TTS_VOICE,
                fallback=edge_tts,
                backup_api_key=config.GEMINI_TTS_BACKUP_API_KEY,
            )
        else:
            self._tts_engine = edge_tts

        self.speaker = Speaker(
            self._tts_engine,
            _HybridAudioPlayer(self.hardware, WindowsMp3Player()),
            enabled=config.TTS_ENABLED,
            on_error=self._notify_voice)

        self.voice_session = VoiceSession(
            self,
            listener=MicListener(hardware=self.hardware),
            on_utterance=self._handle_spoken_input,
            on_log=self._notify_mic,
        )

        self.commands = CommandHandler(self)

    def start(self):
        self.running = True

        print("\n" + "=" * 45)
        print(f"       {self.name} AI ASSISTANT")
        print(f"       Version {self.version}")
        print("=" * 45)

        self._start_hardware()
        self._show_ai_state()
        facts_count = len(self.memory.get_facts())
        print(f"MILO: Memory loaded ({facts_count} saved fact(s)).")
        if self.speaker.enabled:
            keys_count = len(getattr(self._tts_engine, "api_keys", []))
            tts_info = f"on (Gemini TTS, {keys_count} key(s))" if keys_count else "on (EdgeTTS)"
            print(f"MILO: Voice is {tts_info}.")
        else:
            print("MILO: Voice is off.")
        print(f"MILO: Mic wake-word ('Hey MILO') is {'on' if self.voice_session.enabled else 'off'}.")

        if self.speaker.enabled and hasattr(self._tts_engine, "warmup"):
            threading.Thread(target=self._tts_engine.warmup, daemon=True).start()

        self.voice_session.start()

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

    def _is_builtin(self, raw: str) -> bool:
        first_word = raw.strip().lower().split(maxsplit=1)[0] if raw.strip() else ""
        return first_word in _BUILTIN_PREFIXES

    def _handle_streaming_chat(self, text: str) -> None:
        audio_q: queue.Queue[Optional[str]] = queue.Queue()

        def chunk_iter():
            while True:
                item = audio_q.get()
                if item is None:
                    break
                yield item

        self.speaker.speak_stream(chunk_iter())

        full_chunks: list[str] = []
        prefix_buf = ""
        header_parsed = False

        try:
            for piece in self.ai.ask_stream(text):
                if not header_parsed:
                    prefix_buf += piece
                    stripped = prefix_buf.lstrip()
                    if not stripped:
                        continue
                    if not stripped.startswith("["):
                        header_parsed = True
                        if self.hardware is not None:
                            self.hardware.send_emotion("neutral")
                        full_chunks.append(prefix_buf)
                        audio_q.put(prefix_buf)
                    elif "]" in stripped or len(stripped) > 22:
                        header_parsed = True
                        emotion, clean_part = extract_emotion(prefix_buf)
                        if self.hardware is not None:
                            self.hardware.send_emotion(emotion)
                        if clean_part:
                            full_chunks.append(clean_part)
                            audio_q.put(clean_part)
                else:
                    full_chunks.append(piece)
                    audio_q.put(piece)

            if not header_parsed and prefix_buf.strip():
                emotion, clean_part = extract_emotion(prefix_buf)
                if self.hardware is not None:
                    self.hardware.send_emotion(emotion)
                if clean_part:
                    full_chunks.append(clean_part)
                    audio_q.put(clean_part)

        except AIError as error:
            audio_q.put(None)
            print(f"MILO > Sorry, the AI failed: {error}")
            return
        finally:
            audio_q.put(None)

        reply = "".join(full_chunks).strip()
        if reply:
            print("MILO > " + prepare_for_terminal(reply, indent=7))

    def process_input(self, command: str) -> bool:
        """Process one user command (from keyboard or voice). Returns True if exit requested."""
        with self._turn_lock:
            if (
                command.strip()
                and not self._is_builtin(command)
                and self.ai.available
                and self.speaker.enabled
            ):
                self._handle_streaming_chat(command.strip())
                return False

            result = self.commands.handle(command)
            if result.output:
                print(result.output)
            if result.speak:
                self.speaker.speak_async(result.speak)
            return result.exit

    def _handle_spoken_input(self, text: str) -> None:
        print(f"\nYou (Voice) > {prepare_for_terminal(text, indent=14)}")
        self.process_input(text)
        print("You > ", end="", flush=True)

    def command_loop(self):
        while self.running:
            try:
                command = input("You > ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.stop()
                break

            if self.process_input(command):
                self.stop()

    def _notify(self, text):
        print(f"\n[HW] {text}\nYou > ", end="", flush=True)

    def _notify_voice(self, text):
        print(f"\n[VOICE] {text}\nYou > ", end="", flush=True)

    def _notify_mic(self, text):
        print(f"\n[MIC] {text}\nYou > ", end="", flush=True)

    def stop(self):
        print("\nMILO > Shutting down. Goodbye!")
        self.running = False
        self.voice_session.stop()
        if self.hardware is not None:
            self.hardware.stop()