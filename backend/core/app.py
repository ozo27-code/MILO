"""The MILO application: startup, voice/text command loop, and clean shutdown."""

import atexit
import os
import queue
import signal
import threading
import time
from typing import Optional

from . import activity, config
from .command_handler import CommandHandler, extract_emotion
from .display import prepare_for_terminal
from .media_monitor import MediaMonitor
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

_DISMISS_PHRASES = {
    "اقفل", "اقفل يا مايلو", "خلاص", "خلاص شكرا", "خلاص شكراً",
    "اسكت", "بس خلاص", "close", "stop", "nevermind", "never mind",
    "dismiss", "sleep", "نام",
}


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
        self._stop_lock = threading.Lock()
        self._stopped = False

        self.memory = MemoryStore()
        set_memory_store(self.memory)

        self.hardware = None
        if config.HARDWARE_ENABLED:
            self.hardware = HardwareService(
                config.HARDWARE_HOST, config.HARDWARE_PORT, notify=self._notify)
        activity.set_listener(self._send_activity)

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

        self.media_monitor = MediaMonitor(on_media_started=self._on_media_started)
        self.commands = CommandHandler(self)
        self._register_shutdown_hooks()

    def _register_shutdown_hooks(self) -> None:
        atexit.register(self._cleanup_only)
        for sig_name in ("SIGINT", "SIGTERM", "SIGBREAK"):
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                try:
                    signal.signal(sig, self._on_os_signal)
                except Exception:
                    pass

    def _on_os_signal(self, signum, frame) -> None:
        self.stop(force_exit=True)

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
        self.media_monitor.start()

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

    def _send_activity(self, name: str, on: bool) -> None:
        if self.hardware is not None and not self._stopped:
            try:
                self.hardware.send_activity(name, on)
            except Exception:
                pass

    def _close_open_chat(self) -> None:
        """Close active conversation window and return ESP32 to IDLE (or active media face)."""
        for attr in ("end_conversation", "exit_chat", "stop_listening", "cancel_chat"):
            fn = getattr(self.voice_session, attr, None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass
        if hasattr(self.voice_session, "_in_chat"):
            self.voice_session._in_chat = False
        if hasattr(self.voice_session, "in_chat"):
            self.voice_session.in_chat = False

        if self.hardware is not None and not self._stopped:
            try:
                self.hardware.send_state("idle")
                if activity.is_music():
                    self.hardware.send_activity("music", True)
                elif activity.is_youtube():
                    self.hardware.send_activity("youtube", True)
            except Exception:
                pass

    def _on_media_started(self) -> None:
        """Called automatically whenever Spotify or YouTube starts playing (voice or manual)."""
        if not self._stopped and not self._turn_lock.locked():
            self._close_open_chat()

    def _is_builtin(self, raw: str) -> bool:
        first_word = raw.strip().lower().split(maxsplit=1)[0] if raw.strip() else ""
        return first_word in _BUILTIN_PREFIXES

    def _wait_for_speaker(self) -> None:
        wait_fn = getattr(self.speaker, "wait_until_done", None) or getattr(self.speaker, "join", None)
        if callable(wait_fn):
            try:
                wait_fn()
                return
            except Exception:
                pass
        deadline = time.time() + 12.0
        while time.time() < deadline:
            busy = getattr(self.speaker, "is_speaking", False) or getattr(self.speaker, "busy", False)
            if not busy:
                break
            time.sleep(0.1)

    def _handle_streaming_chat(self, text: str) -> None:
        if self._stopped or not self.running:
            return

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
                if self._stopped or not self.running:
                    break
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
        except Exception as error:
            audio_q.put(None)
            print(f"MILO > Error while responding: {error}")
            return
        finally:
            audio_q.put(None)

        reply = "".join(full_chunks).strip()
        if reply:
            print("MILO > " + prepare_for_terminal(reply, indent=7))

        # If Spotify or YouTube was started during this turn, close chat cleanly after speaking
        is_media = getattr(activity, "is_any_media", activity.is_music)()
        if is_media:
            self._wait_for_speaker()
            self._close_open_chat()

    def process_input(self, command: str) -> bool:
        """Process one user command (from keyboard or voice). Returns True if exit requested."""
        if self._stopped:
            return True

        clean = command.strip()
        if not clean:
            return False

        # Dismiss / close active conversation immediately without reopening
        if clean.lower().rstrip(".!؟?") in _DISMISS_PHRASES:
            self._close_open_chat()
            print("MILO > Okay, standing by.")
            return False

        with self._turn_lock:
            try:
                if (
                    not self._is_builtin(clean)
                    and self.ai.available
                    and self.speaker.enabled
                ):
                    self._handle_streaming_chat(clean)
                    return False

                result = self.commands.handle(clean)
                if result.output:
                    print(result.output)
                if result.speak:
                    self.speaker.speak_async(result.speak)
                return result.exit
            except Exception as error:
                print(f"MILO > Command error: {error}")
                return False

    def _handle_spoken_input(self, text: str) -> None:
        if self._stopped or not self.running:
            return
        print(f"\nYou (Voice) > {prepare_for_terminal(text, indent=14)}")
        if self.process_input(text):
            self.stop(force_exit=True)
            return
        if self.running and not self._stopped:
            print("You > ", end="", flush=True)

    def command_loop(self):
        while self.running and not self._stopped:
            try:
                command = input("You > ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.stop(force_exit=True)
                break

            if self.process_input(command):
                self.stop(force_exit=True)
                break

    def _notify(self, text):
        if not self._stopped:
            print(f"\n[HW] {text}\nYou > ", end="", flush=True)

    def _notify_voice(self, text):
        if not self._stopped:
            print(f"\n[VOICE] {text}\nYou > ", end="", flush=True)

    def _notify_mic(self, text):
        if not self._stopped:
            print(f"\n[MIC] {text}\nYou > ", end="", flush=True)

    def _cleanup_only(self) -> None:
        with self._stop_lock:
            if self._stopped:
                return
            self._stopped = True
            self.running = False

        activity.set_listener(None)
        try:
            activity.clear_all()
        except Exception:
            pass

        try:
            self.media_monitor.stop()
        except Exception:
            pass

        try:
            self.voice_session.stop()
        except Exception:
            pass

        for fn_name in ("stop", "close"):
            fn = getattr(self.speaker, fn_name, None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass

        if self.hardware is not None:
            try:
                self.hardware.send_activity("music", False)
                self.hardware.send_activity("youtube", False)
                self.hardware.send_state("idle")
                self.hardware.stop()
            except Exception:
                pass

    def stop(self, force_exit: bool = True):
        if not self._stopped:
            print("\nMILO > Shutting down. Goodbye!")
        self._cleanup_only()
        if force_exit:
            os._exit(0)