"""MILO <-> ESP32 communication protocol helpers.

The full description of the protocol is in docs/PROTOCOL.md.
This file has NO hardware code: it only builds and parses messages.
"""

import json

# ---- Network settings -------------------------------------------------
PORT = 8765  # the laptop listens on this port, the ESP32 connects to it

# ---- Audio format (ESP32 -> laptop, binary frames) --------------------
AUDIO_SAMPLE_RATE = 16000  # samples per second
AUDIO_SAMPLE_WIDTH = 2     # bytes per sample (16-bit)
AUDIO_CHANNELS = 1         # mono

# ---- Message types: ESP32 -> laptop -----------------------------------
HELLO = "hello"          # sent once after connecting
HEARTBEAT = "heartbeat"  # sent every few seconds ("I am alive")
SENSOR = "sensor"        # sensor reading (added later, when sensors exist)

# ---- Message types: laptop -> ESP32 -----------------------------------
WELCOME = "welcome"      # reply to "hello"
DISPLAY = "display"      # text to show on the OLED
STATE = "state"          # state update: idle, listening, thinking, speaking
EMOTION = "emotion"      # emotion update: happy, excited, sarcastic, sad, surprised, love, neutral
AUDIO_END = "audio_end"  # end of TTS audio stream
ACTIVITY = "activity"    # what the user is doing: {"name": "music", "on": true/false}


def build_message(msg_type: str, **fields) -> str:
    """Create a JSON text message, e.g. build_message("display", text="Hi")."""
    return json.dumps({"type": msg_type, **fields}, ensure_ascii=False)


def parse_message(raw: str) -> dict:
    """Turn a JSON text message into a dict. Raises ValueError if invalid."""
    data = json.loads(raw)
    if not isinstance(data, dict) or "type" not in data:
        raise ValueError("message must be a JSON object with a 'type' field")
    return data