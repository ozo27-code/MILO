"""MILO settings. Change values here, or in the .env file (never put secrets in code)."""

import os
from pathlib import Path

# Load the private settings from the .env file in the project root (if it exists).
PROJECT_ROOT = Path(__file__).resolve().parents[2]
try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass  # python-dotenv not installed: environment variables still work

APP_NAME = "MILO"
APP_VERSION = "1.0.0"

# ---- ESP32 hardware server ---------------------------------------------
# Set MILO_HARDWARE_ENABLED=0 to run MILO without the hardware server.
HARDWARE_ENABLED = os.getenv("MILO_HARDWARE_ENABLED", "1") == "1"
HARDWARE_HOST = os.getenv("MILO_HARDWARE_HOST", "0.0.0.0")
HARDWARE_PORT = int(os.getenv("MILO_HARDWARE_PORT", "8765"))  # keep equal to SERVER_PORT in config.h

# ---- AI (Gemini) ---------------------------------------------------------
# The key goes in the .env file:  GEMINI_API_KEY=...
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
# Model names change often. To see the ones your key can use, run:
#   python -m backend.integrations.list_models
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

AI_SYSTEM_PROMPT = (
    "You are MILO, a friendly personal AI assistant that lives on the user's desk. "
    "Reply in the same language the user writes in. "
    "Keep answers short (one to three sentences), because they will be spoken aloud later. "
    "Do not use markdown, lists or emojis."
)

# ---- Voice output (Microsoft online voices via edge-tts) ------------------
# Set MILO_TTS=0 in .env to start with the voice off (you can also type: voice off).
TTS_ENABLED = os.getenv("MILO_TTS", "1") == "1"
# Arabic text uses the Arabic voice, everything else uses the English voice.
TTS_VOICE_AR = os.getenv("MILO_VOICE_AR", "ar-EG-SalmaNeural").strip()
TTS_VOICE_EN = os.getenv("MILO_VOICE_EN", "en-US-AriaNeural").strip()

# ---- Terminal display ------------------------------------------------------
# Most Windows terminals cannot show Arabic right-to-left, so letters look reversed.
# With this ON, MILO fixes how Arabic is DRAWN on screen (the real text is not changed).
# Set MILO_ARABIC_FIX=0 in .env if your terminal already shows Arabic correctly.
ARABIC_DISPLAY_FIX = os.getenv("MILO_ARABIC_FIX", "1") == "1"
