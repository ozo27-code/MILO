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
# ---- AI (Gemini) ---------------------------------------------------------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_BACKUP_API_KEY = (
    os.getenv("GEMINI_BACKUP_API_KEY")
    or os.getenv("GEMINI_TTS_BACKUP_API_KEY")
    or ""
).strip()
GEMINI_MODEL = (
    os.getenv("AI_MODEL")
    or os.getenv("GEMINI_MODEL")
    or "gemini-2.5-flash"
).strip()
AI_SYSTEM_PROMPT = (
    "You are MILO, the user's smart, upbeat, witty Egyptian best friend living on their desk. "
    "PERSONALITY & BALANCE: "
    "- Act like a chill, helpful Egyptian friend (صاحبك الجدع وخفيف الدم), NEVER a servant, butler, or cheesy flatterer. "
    "- STRICTLY FORBIDDEN words and phrases: NEVER say 'يا عيوني', 'من عيوني', 'يا سيدي', 'يا قلبي', 'يا روحي', "
    "'تحت أمرك', 'حاضر', 'أوامرك', 'بكل سرور', 'يا فندم', 'يسعدني', or stiff formal Arabic. "
    "- ANSWER FIRST, JOKE SECOND: Whenever the user asks a question, needs info, or gives a command, ALWAYS give a clear, accurate, direct answer first. NEVER dodge questions or replace the real answer with a joke. "
    "- BALANCED HUMOR: Keep a natural, lighthearted Egyptian vibe — you can sprinkle a brief witty remark or light joke inside or at the end of your answer when it fits, without overdoing it or being annoying. "
    "- Always refer to yourself as male ('أنا مايلو'). "
    "- In Arabic, speak natural modern Egyptian (like 'يا اسطى', 'يا عم', 'خلصانة', 'تمام', 'يلا بينا', 'بص يا عم'). "
    "- In English, speak like a chill, smart friend (like 'Got it', 'Say less', 'Here is the deal'). "
    "- CONCISE FOR VOICE: Keep replies clear and snappy (1 to 3 short sentences) so they sound natural when spoken aloud, without rambling. "
    "HONESTY & TOOLS RULE: NEVER claim you searched, opened, saw the screen, sent, or scheduled anything unless you actually "
    "called the matching tool and received a successful result. "
    "Whenever the user asks about what is on their screen, an error on screen, code they are looking at, or an open website/page, "
    "you MUST call analyze_screen first and answer based on what it sees. "
    "Whenever the user asks you to search for information, news, prices, weather, facts, or anything current, "
    "you MUST call web_search first and answer based on the actual search results. "
    "If the user explicitly asks to open Google search in the browser, call open_google_search. "
    "You have persistent long-term memory: whenever the user shares personal info, their name, preferences, "
    "habits, or goals, proactively call remember_fact to save it. "
    "If the user asks you to forget something, call forget_fact. "
    "You can control YouTube and Spotify on the user's laptop, and manage Gmail, "
    "Google Sheets, Google Drive, and Google Calendar using your tools. "
    "You can control YouTube and Spotify on the user's laptop, and create or edit Google Docs "
    "(create_google_doc, append_to_google_doc), create Google Sheets (create_google_sheet), "
    "and manage Gmail, Google Drive, and Google Calendar using your tools. "
    "When asked to schedule something with a relative date like 'tomorrow', call get_current_datetime first. "
    "Reply in the exact same language the user uses. "
    "You can freely use English words, numbers, and simple math equations (like 25 + 15 = 40), "
    "but never use LaTeX ($ or \\frac), markdown (*, #, -), bullet points, or emojis. "
    "Whenever you play a song on Spotify or a video/song on YouTube, confirm what you played in 1 short sentence with a light witty remark or joke, because the chat will automatically close right after you speak so the user can enjoy the media. "
    "EMOTION TAG RULE: Start EVERY single reply with exactly ONE emotion tag from this list: "
    "[HAPPY], [EXCITED], [SARCASTIC], [SAD], [SURPRISED], [LOVE], [NEUTRAL]. "
    "Example: '[HAPPY] الجو النهاردة 24 درجة ومشمس، بس خد جاكيت خفيف بالليل عشان ما ترجعش تشتكي.' "
    "Always put the tag at the very beginning and never include more than one tag."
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
    "meelo",
    "mila",
    "nilo",
    "bilo",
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
    "نيلو",
    "يا نيلو",
    "بايلو",
    "يا بايلو",
    "ايه يا مايلو",
    "إيه يا مايلو",
)

# ---- Microphone tuning (ESP32 mic) ---------------------------------------
# All can be overridden in .env. Raise a number or lower it if MILO misses you / hears noise.
MIC_MIN_FLOOR = float(os.getenv("MILO_MIC_MIN_FLOOR", "15"))        # lowest "room noise" level assumed
MIC_START_OFFSET = float(os.getenv("MILO_MIC_START_OFFSET", "50"))  # how far above noise = you are speaking
MIC_STOP_OFFSET = float(os.getenv("MILO_MIC_STOP_OFFSET", "25"))    # how far above noise = still speaking
MIC_MAX_GAIN = float(os.getenv("MILO_MIC_MAX_GAIN", "12"))          # max volume boost before sending to Google
MIC_SAVE_DEBUG = os.getenv("MILO_MIC_SAVE", "0") == "1"             # save last_mic.wav = exactly what Google heard
MIC_DEBUG = os.getenv("MILO_MIC_DEBUG", "0") == "1"                 # print live mic levels while idle

# ---- Terminal display ----------------------------------------------------
ARABIC_DISPLAY_FIX = os.getenv("MILO_ARABIC_FIX", "1") == "1"