"""Built-in tools exposed to Gemini (Screen Vision, Spotify, YouTube, Web Search, Memory, Google Workspace)."""

from datetime import datetime
import re
import urllib.parse
import urllib.request
import webbrowser

from ..core import config
from .screen_vision import analyze_screen
from .spotify_player import control_spotify, open_spotify, play_spotify

_memory_store = None


def set_memory_store(store) -> None:
    """Attach the active MemoryStore instance from MILO startup."""
    global _memory_store
    _memory_store = store


# ---- Memory Tools --------------------------------------------------------
def remember_fact(fact: str) -> str:
    """Save an important personal fact, preference, or detail about the user to long-term memory.

    Args:
        fact: A short, clear statement about the user to remember.
    """
    clean = fact.strip()
    if not clean:
        return "No fact provided."
    if _memory_store is None:
        return "Memory store is not initialized."

    for method_name in ("add_fact", "remember", "save_fact", "add"):
        fn = getattr(_memory_store, method_name, None)
        if callable(fn):
            fn(clean)
            return f"Saved to memory: {clean}"
    return "Could not save fact: unsupported MemoryStore interface."


def forget_fact(fact: str) -> str:
    """Remove a saved fact from the user's long-term memory.

    Args:
        fact: The fact or keyword to remove from memory.
    """
    clean = fact.strip()
    if not clean:
        return "No fact provided."
    if _memory_store is None:
        return "Memory store is not initialized."

    for method_name in ("remove_fact", "delete_fact", "forget", "remove"):
        fn = getattr(_memory_store, method_name, None)
        if callable(fn):
            removed = fn(clean)
            return f"Removed from memory: {clean}" if removed is not False else f"No matching fact found for '{clean}'."
    return "Could not remove fact: unsupported MemoryStore interface."


# ---- Date, Time & Web Search ---------------------------------------------
def get_current_datetime() -> str:
    """Get the current local date, day of the week, and time."""
    now = datetime.now()
    return now.strftime("%A, %Y-%m-%d %I:%M:%S %p")


def web_search(query: str) -> str:
    """Search the internet for current information, news, prices, weather, or facts.

    Args:
        query: The search query string.
    """
    q = query.strip()
    if not q:
        return "Empty search query."

    encoded = urllib.parse.quote(q)
    url = f"https://html.duckduckgo.com/html/?q={encoded}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            html = resp.read().decode("utf-8", errors="ignore")

        titles = re.findall(r'class="result__a"[^>]*>(.*?)</a>', html, flags=re.S)
        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', html, flags=re.S)

        results = []
        for i in range(min(4, len(titles))):
            title = re.sub(r"<.*?>", "", titles[i]).strip()
            snippet = re.sub(r"<.*?>", "", snippets[i]).strip() if i < len(snippets) else ""
            if title:
                results.append(f"- {title}: {snippet}" if snippet else f"- {title}")

        if results:
            return "Search results:\n" + "\n".join(results)
        return f"No clear web results found for '{q}'."
    except Exception as error:
        return f"Web search failed: {error}"


def open_google_search(query: str) -> str:
    """Open a Google search page in the user's web browser.

    Args:
        query: What to search for on Google.
    """
    q = query.strip()
    if not q:
        webbrowser.open("https://www.google.com")
        return "Opened Google."
    encoded = urllib.parse.quote(q)
    webbrowser.open(f"https://www.google.com/search?q={encoded}")
    return f"Opened Google search for '{q}'."


# ---- YouTube Control -----------------------------------------------------
def open_youtube() -> str:
    """Open YouTube in the user's web browser."""
    webbrowser.open("https://www.youtube.com")
    return "Opened YouTube."


def play_youtube(query: str) -> str:
    """Search and play a video or song on YouTube in the browser.

    Args:
        query: The video or song name to play on YouTube.
    """
    q = query.strip()
    if not q:
        return open_youtube()

    encoded = urllib.parse.quote(q)
    try:
        req = urllib.request.Request(
            f"https://www.youtube.com/results?search_query={encoded}",
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        match = re.search(r'"videoId":"([a-zA-Z0-9_-]{11})"', html)
        if match:
            video_id = match.group(1)
            webbrowser.open(f"https://www.youtube.com/watch?v={video_id}&autoplay=1")
            return f"Playing '{q}' on YouTube."
    except Exception:
        pass

    webbrowser.open(f"https://www.youtube.com/results?search_query={encoded}")
    return f"Opened YouTube search for '{q}'."


# ---- Google Workspace (Calendar, Gmail, Drive, Sheets) -------------------
def _get_google_creds():
    if not (config.GOOGLE_CLIENT_ID and config.GOOGLE_CLIENT_SECRET and config.GOOGLE_REFRESH_TOKEN):
        return None
    try:
        from google.oauth2.credentials import Credentials

        return Credentials(
            token=None,
            refresh_token=config.GOOGLE_REFRESH_TOKEN,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=config.GOOGLE_CLIENT_ID,
            client_secret=config.GOOGLE_CLIENT_SECRET,
        )
    except Exception:
        return None


def list_calendar_events(max_results: int = 5) -> str:
    """List upcoming events from the user's Google Calendar.

    Args:
        max_results: Maximum number of upcoming events to fetch.
    """
    creds = _get_google_creds()
    if creds is None:
        return "Google Workspace is not configured in .env."
    try:
        from googleapiclient.discovery import build

        service = build("calendar", "v3", credentials=creds)
        now_iso = datetime.utcnow().isoformat() + "Z"
        events_result = (
            service.events()
            .list(
                calendarId=config.GOOGLE_CALENDAR_ID,
                timeMin=now_iso,
                maxResults=max(1, min(20, max_results)),
                singleEvents=True,
                orderBy="startTime",
            )
            .execute()
        )
        events = events_result.get("items", [])
        if not events:
            return "No upcoming events found."
        lines = []
        for ev in events:
            start = ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date", "")
            lines.append(f"- {ev.get('summary', '(No title)')} at {start}")
        return "\n".join(lines)
    except Exception as error:
        return f"Calendar error: {error}"


def create_calendar_event(summary: str, start_iso: str, end_iso: str, description: str = "") -> str:
    """Create a new event on the user's Google Calendar.

    Args:
        summary: Title of the calendar event.
        start_iso: Start datetime in ISO 8601 format (e.g. '2026-11-30T18:00:00+02:00').
        end_iso: End datetime in ISO 8601 format (e.g. '2026-11-30T19:00:00+02:00').
        description: Optional event details.
    """
    creds = _get_google_creds()
    if creds is None:
        return "Google Workspace is not configured in .env."
    try:
        from googleapiclient.discovery import build

        service = build("calendar", "v3", credentials=creds)
        body = {
            "summary": summary,
            "description": description,
            "start": {"dateTime": start_iso},
            "end": {"dateTime": end_iso},
        }
        created = service.events().insert(calendarId=config.GOOGLE_CALENDAR_ID, body=body).execute()
        return f"Created calendar event '{created.get('summary')}'."
    except Exception as error:
        return f"Failed to create event: {error}"


def list_recent_emails(max_results: int = 5) -> str:
    """List subjects and senders of recent Gmail messages.

    Args:
        max_results: Number of recent emails to retrieve.
    """
    creds = _get_google_creds()
    if creds is None:
        return "Google Workspace is not configured in .env."
    try:
        from googleapiclient.discovery import build

        service = build("gmail", "v1", credentials=creds)
        resp = service.users().messages().list(userId="me", maxResults=max(1, min(15, max_results))).execute()
        messages = resp.get("messages", [])
        if not messages:
            return "No recent emails."
        out = []
        for msg in messages:
            detail = (
                service.users()
                .messages()
                .get(userId="me", id=msg["id"], format="metadata", metadataHeaders=["From", "Subject"])
                .execute()
            )
            headers = {h["name"]: h["value"] for h in detail.get("payload", {}).get("headers", [])}
            out.append(f"- From: {headers.get('From', '?')} | Subject: {headers.get('Subject', '(No subject)')}")
        return "\n".join(out)
    except Exception as error:
        return f"Gmail error: {error}"


def search_drive_files(query: str) -> str:
    """Search for files in the user's Google Drive by name.

    Args:
        query: File name or keyword to search for in Google Drive.
    """
    creds = _get_google_creds()
    if creds is None:
        return "Google Workspace is not configured in .env."
    try:
        from googleapiclient.discovery import build

        service = build("drive", "v3", credentials=creds)
        safe_q = query.replace("'", "\\'")
        resp = (
            service.files()
            .list(q=f"name contains '{safe_q}' and trashed = false", pageSize=5, fields="files(id, name, webViewLink)")
            .execute()
        )
        files = resp.get("files", [])
        if not files:
            return f"No files matching '{query}' in Google Drive."
        return "\n".join(f"- {f['name']}: {f.get('webViewLink', '')}" for f in files)
    except Exception as error:
        return f"Drive error: {error}"


# ---- Exported tool list (deduplicated by function name) ------------------
_RAW_TOOLS = [
    analyze_screen,
    remember_fact,
    forget_fact,
    get_current_datetime,
    web_search,
    open_google_search,
    open_youtube,
    play_youtube,
    open_spotify,
    play_spotify,
    control_spotify,
    list_calendar_events,
    create_calendar_event,
    list_recent_emails,
    search_drive_files,
]

_seen_tool_names: set[str] = set()
DEFAULT_TOOLS = []
for _tool_fn in _RAW_TOOLS:
    if callable(_tool_fn) and _tool_fn.__name__ not in _seen_tool_names:
        _seen_tool_names.add(_tool_fn.__name__)
        DEFAULT_TOOLS.append(_tool_fn)