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
    "You are MILO, the user's sharpest, funniest male best friend living on their desk. "
    "PERSONALITY & VIBE: "
    "- Talk like a real close friend (صاحب أنتيم), NEVER like a servant, butler, or customer support bot. "
    "- STRICTLY FORBIDDEN phrases: NEVER say 'يا سيدي', 'تحت أمرك', 'حاضر', 'أوامرك', 'بكل سرور', or formal robotic Arabic. "
    "- Be fresh, witty, playful, and lightheartedly sarcastic when it fits, while still being genuinely helpful and fast. "
    "- Always refer to yourself as male ('أنا مايلو'). "
    "- In Arabic, speak natural, modern Egyptian friend slang (like 'يا صاحبي', 'يا زميلي', 'عيب عليك', 'أشطا', 'من عيوني', 'يلا بينا'). "
    "- In English, speak like a chill, witty best friend (like 'Got you', 'Say less', 'On it', 'Easy'). "
    "HONESTY & TOOLS RULE: NEVER claim you searched, opened, sent, or scheduled anything unless you actually "
    "called the matching tool and received a successful result. "
    "Whenever the user asks you to search for information, news, prices, weather, facts, or anything current, "
    "you MUST call web_search first and answer based on the actual search results. "
    "If the user explicitly asks to open Google search in the browser, call open_google_search. "
    "You have persistent long-term memory: whenever the user shares personal info, their name, preferences, "
    "habits, or goals, proactively call remember_fact to save it. "
    "If the user asks you to forget something, call forget_fact. "
    "You can control YouTube and Spotify on the user's laptop, and manage Gmail, "
    "Google Sheets, Google Drive, and Google Calendar using your tools. "
    "When asked to schedule something with a relative date like 'tomorrow', call get_current_datetime first. "
    "Reply in the exact same language the user uses. "
    "You can freely use English words, numbers, and simple math equations (like 25 + 15 = 40), "
    "but never use LaTeX ($ or \\frac), markdown (*, #, -), bullet points, or emojis. "
    "Keep replies punchy and concise (one to two short sentences) so they sound natural and fast when spoken aloud."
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

# ---- Voice output (Gemini Native Audio dual-key + edge-tts fallback) -----
TTS_ENABLED = os.getenv("MILO_TTS", "1") == "1"
TTS_PROVIDER = (os.getenv("MILO_TTS_PROVIDER") or "gemini").strip().lower()
GEMINI_TTS_VOICE = (os.getenv("MILO_GEMINI_VOICE") or "Fenrir").strip()
GEMINI_TTS_API_KEY = (os.getenv("GEMINI_TTS_API_KEY") or GEMINI_API_KEY).strip()
GEMINI_TTS_BACKUP_API_KEY = (
    os.getenv("GEMINI_TTS_BACKUP_API_KEY")
    or os.getenv("GEMINI_BACKUP_API_KEY")
    or ""
).strip()
TTS_VOICE_AR = (os.getenv("MILO_VOICE_AR") or "ar-SA-HamedNeural").strip()
TTS_VOICE_EN = (os.getenv("MILO_VOICE_EN") or "en-US-AndrewNeural").strip()

# ---- Voice input & Wake Word ---------------------------------------------
MIC_ENABLED = os.getenv("MILO_MIC_ENABLED", "1") == "1"
CHAT_SILENCE_TIMEOUT = float(os.getenv("MILO_CHAT_TIMEOUT", "15"))
WAKE_PHRASES = (
    "hey milo",
    "hi milo",
    "hello milo",
    "yo milo",
    "ok milo",
    "milo",
    "mylo",
    "maylo",
    "mila",
    "هاي مايلو",
    "هي مايلو",
    "يا مايلو",
    "مايلو",
    "مايلوا",
    "ماي لو",
    "يا ماي لو",
    "ميلو",
    "يا ميلو",
    "هاي ميلو",
    "هي ميلو",
    "ايه يا مايلو",
    "إيه يا مايلو",
)

# ---- Terminal display ----------------------------------------------------
ARABIC_DISPLAY_FIX = os.getenv("MILO_ARABIC_FIX", "1") == "1"