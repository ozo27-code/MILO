"""MILO settings. Change values here, or in the .env file (never put secrets in code)."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass

APP_NAME = (os.getenv("MILO_NAME") or "MILO").strip()
APP_VERSION = "1.0.0"

# ---- ESP32 hardware server ---------------------------------------------
HARDWARE_ENABLED = os.getenv("MILO_HARDWARE_ENABLED", "1") == "1"
HARDWARE_HOST = (
    os.getenv("ESP32_HOST")
    or os.getenv("MILO_HARDWARE_HOST")
    or "0.0.0.0"
).strip()

_port_raw = (
    os.getenv("ESP32_PORT")
    or os.getenv("MILO_HARDWARE_PORT")
    or "8765"
).strip()
HARDWARE_PORT = int(_port_raw) if _port_raw.isdigit() else 8765

# ---- AI (Gemini) ---------------------------------------------------------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = (
    os.getenv("AI_MODEL")
    or os.getenv("GEMINI_MODEL")
    or "gemini-2.5-flash"
).strip()

AI_SYSTEM_PROMPT = (
    "You are MILO, a friendly personal AI assistant that lives on the user's desk. "
    "You can control YouTube and Spotify on the user's laptop, and manage Gmail, "
    "Google Sheets, Google Drive, and Google Calendar using your tools. "
    "When asked to schedule something with a relative date like 'tomorrow', call get_current_datetime first. "
    "Reply in the same language the user writes in. "
    "Keep answers short (one to three sentences), because they will be spoken aloud later. "
    "Do not use markdown, lists or emojis."
)

# ---- Spotify Integration -------------------------------------------------
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "").strip()
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET", "").strip()
SPOTIFY_REDIRECT_URI = os.getenv("SPOTIFY_REDIRECT_URI", "").strip()

# ---- Google Workspace Integration ----------------------------------------
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
GOOGLE_REFRESH_TOKEN = os.getenv("GOOGLE_REFRESH_TOKEN", "").strip()
GOOGLE_CALENDAR_ID = (os.getenv("GOOGLE_CALENDAR_ID") or "primary").strip()

# ---- Voice output (Microsoft online voices via edge-tts) ------------------
TTS_ENABLED = os.getenv("MILO_TTS", "1") == "1"
TTS_VOICE_AR = (os.getenv("MILO_VOICE_AR") or "ar-EG-ShakirNeural").strip()
TTS_VOICE_EN = (os.getenv("MILO_VOICE_EN") or "en-US-GuyNeural").strip()

# ---- Terminal display ----------------------------------------------------
ARABIC_DISPLAY_FIX = os.getenv("MILO_ARABIC_FIX", "1") == "1"