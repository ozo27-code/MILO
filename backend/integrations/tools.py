"""Built-in tools exposed to Gemini (Screen Vision, Spotify, YouTube, Web Search, Memory, Google Workspace)."""

from datetime import datetime, timezone
from pathlib import Path
import re
import urllib.parse
import urllib.request

from ..core import activity, config
from .browser_launcher import open_url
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
        return "ERROR: No fact provided."
    if _memory_store is None:
        return "ERROR: Memory store is not initialized."

    for method_name in ("add_fact", "remember", "save_fact", "add"):
        fn = getattr(_memory_store, method_name, None)
        if callable(fn):
            fn(clean)
            return f"SUCCESS: Saved to memory: {clean}"
    return "ERROR: Could not save fact (unsupported MemoryStore interface)."


def forget_fact(fact: str) -> str:
    """Remove a saved fact from the user's long-term memory.

    Args:
        fact: The fact or keyword to remove from memory.
    """
    clean = fact.strip()
    if not clean:
        return "ERROR: No fact provided."
    if _memory_store is None:
        return "ERROR: Memory store is not initialized."

    for method_name in ("remove_fact", "delete_fact", "forget", "remove"):
        fn = getattr(_memory_store, method_name, None)
        if callable(fn):
            removed = fn(clean)
            return (
                f"SUCCESS: Removed from memory: {clean}"
                if removed is not False
                else f"ERROR: No matching fact found for '{clean}'."
            )
    return "ERROR: Could not remove fact (unsupported MemoryStore interface)."


# ---- Date, Time & Web Search ---------------------------------------------
def get_current_datetime() -> str:
    """Get the current local date, day of the week, and time."""
    now = datetime.now()
    return now.strftime("%A, %Y-%m-%d %I:%M:%S %p")


def web_search(query: str) -> str:
    """Search the internet via live DuckDuckGo Search (unlimited free, no API quota) for news, sports, prices, weather, or facts.

    Args:
        query: The search query string.
    """
    q = query.strip()
    if not q:
        return "ERROR: Empty search query."

    # 1. Primary: Official ddgs library (free, unlimited, no 429 API quota limits)
    try:
        from ddgs import DDGS

        results = []
        with DDGS() as ddgs:
            for r in ddgs.text(q, region="xa-ar", safesearch="moderate", max_results=5):
                title = (r.get("title") or "").strip()
                body = (r.get("body") or "").strip()
                if title or body:
                    results.append(f"- {title}: {body}" if body else f"- {title}")
        if results:
            return f"SUCCESS: Web search results for '{q}':\n" + "\n".join(results)
    except Exception:
        pass

    # 2. Fallback: DuckDuckGo Instant Answer API (JSON, zero quota)
    try:
        import json as _json
        encoded = urllib.parse.quote(q)
        api_url = f"https://api.duckduckgo.com/?q={encoded}&format=json&no_html=1&skip_disambig=1"
        req = urllib.request.Request(api_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = _json.loads(resp.read().decode("utf-8", errors="ignore"))
        abstract = (data.get("AbstractText") or "").strip()
        if abstract:
            return f"SUCCESS: Web search summary for '{q}':\n- {abstract}"
        related = [
            t.get("Text", "").strip()
            for t in data.get("RelatedTopics", [])
            if isinstance(t, dict) and t.get("Text")
        ][:4]
        if related:
            return f"SUCCESS: Web search results for '{q}':\n" + "\n".join(f"- {x}" for x in related)
    except Exception as err:
        return f"ERROR: Web search failed: {err}"

    return f"No clear web results found for '{q}'."

def open_google_search(query: str) -> str:
    """Open a Google search page in the user's web browser.

    Args:
        query: What to search for on Google.
    """
    q = query.strip()
    if not q:
        if open_url("https://www.google.com"):
            return "SUCCESS: Opened Google."
        return "ERROR: Could not start the web browser."
    encoded = urllib.parse.quote(q)
    if open_url(f"https://www.google.com/search?q={encoded}"):
        return f"SUCCESS: Opened Google search for '{q}'."
    return "ERROR: Could not start the web browser."


# ---- YouTube Control -----------------------------------------------------
def open_youtube() -> str:
    """Open YouTube in the user's web browser."""
    if open_url("https://www.youtube.com"):
        return "SUCCESS: Opened YouTube."
    return "ERROR: Could not start the web browser."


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
            if not open_url(f"https://www.youtube.com/watch?v={video_id}&autoplay=1"):
                return "ERROR: Could not start the web browser."
            set_yt = getattr(activity, "set_youtube", activity.set_music)
            set_yt(True)
            return f"SUCCESS: Playing '{q}' on YouTube."
    except Exception:
        pass

    if open_url(f"https://www.youtube.com/results?search_query={encoded}"):
        return f"SUCCESS: Opened YouTube search for '{q}'."
    return "ERROR: Could not start the web browser."


# ---- Google Workspace (Docs, Sheets, Calendar, Gmail, Drive) -------------
def _get_google_creds():
    """Load and refresh Google OAuth credentials from token.json or .env."""
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        project_root = Path(__file__).resolve().parents[2]
        for candidate in (
            project_root / "token.json",
            project_root / "backend" / "token.json",
            Path("token.json"),
        ):
            if candidate.exists():
                creds = Credentials.from_authorized_user_file(str(candidate))
                if creds and creds.expired and creds.refresh_token:
                    creds.refresh(Request())
                if creds and creds.valid:
                    return creds

        if config.GOOGLE_CLIENT_ID and config.GOOGLE_CLIENT_SECRET and config.GOOGLE_REFRESH_TOKEN:
            creds = Credentials(
                token=None,
                refresh_token=config.GOOGLE_REFRESH_TOKEN,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=config.GOOGLE_CLIENT_ID,
                client_secret=config.GOOGLE_CLIENT_SECRET,
            )
            creds.refresh(Request())
            return creds
    except Exception as error:
        print(f"\n[GOOGLE AUTH ERROR] {error}")
    return None


def create_google_doc(title: str, content: str = "", open_in_browser: bool = True) -> str:
    """Create a new Google Docs document with a title and body text, and open it in the browser.

    Args:
        title: The title of the new Google Doc.
        content: Text content to write inside the Google Doc.
        open_in_browser: Whether to open the newly created Google Doc in the browser.
    """
    creds = _get_google_creds()
    if creds is None:
        return "ERROR: Google Workspace credentials are missing or invalid (check GOOGLE_REFRESH_TOKEN in .env or token.json)."

    doc_title = title.strip() or "Untitled Document"
    body_text = content or ""
    errors: list[str] = []

    # 1. Try Google Docs API directly
    try:
        from googleapiclient.discovery import build

        docs_service = build("docs", "v1", credentials=creds)
        doc = docs_service.documents().create(body={"title": doc_title}).execute()
        doc_id = doc.get("documentId")
        if doc_id:
            if body_text.strip():
                docs_service.documents().batchUpdate(
                    documentId=doc_id,
                    body={
                        "requests": [
                            {
                                "insertText": {
                                    "location": {"index": 1},
                                    "text": body_text,
                                }
                            }
                        ]
                    },
                ).execute()
            url = f"https://docs.google.com/document/d/{doc_id}/edit"
            if open_in_browser:
                if not open_url(url):
                    return f"SUCCESS: Created Google Doc '{doc_title}' at {url}, but could not start the browser."
            return f"SUCCESS: Created Google Doc '{doc_title}' at {url}"
    except Exception as error:
        errors.append(f"Docs API: {error}")

    # 2. Fallback: Create & auto-convert via Google Drive API
    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaInMemoryUpload

        drive_service = build("drive", "v3", credentials=creds)
        file_metadata = {
            "name": doc_title,
            "mimeType": "application/vnd.google-apps.document",
        }
        if body_text.strip():
            media = MediaInMemoryUpload(
                body_text.encode("utf-8"),
                mimetype="text/plain",
                resumable=False,
            )
            created = (
                drive_service.files()
                .create(body=file_metadata, media_body=media, fields="id, webViewLink")
                .execute()
            )
        else:
            created = (
                drive_service.files()
                .create(body=file_metadata, fields="id, webViewLink")
                .execute()
            )

        doc_id = created.get("id")
        url = created.get("webViewLink") or f"https://docs.google.com/document/d/{doc_id}/edit"
        if open_in_browser:
            if not open_url(url):
                return f"SUCCESS: Created Google Doc '{doc_title}' at {url}, but could not start the browser."
        return f"SUCCESS: Created Google Doc '{doc_title}' at {url}"
    except Exception as error:
        errors.append(f"Drive API: {error}")

    return "ERROR: Could not create Google Doc -> " + " | ".join(errors)


def append_to_google_doc(title_or_id: str, text_to_add: str) -> str:
    """Append text to an existing Google Docs document found by its title or document ID.

    Args:
        title_or_id: The title of the Google Doc (or its Google Drive file ID).
        text_to_add: The text to append to the end of the document.
    """
    creds = _get_google_creds()
    if creds is None:
        return "ERROR: Google Workspace credentials are missing or invalid."

    target = title_or_id.strip()
    if not target or not text_to_add.strip():
        return "ERROR: Document title/ID and text are required."

    try:
        from googleapiclient.discovery import build

        doc_id = target
        if " " in target or len(target) < 25:
            drive_service = build("drive", "v3", credentials=creds)
            safe_q = target.replace("'", "\\'")
            resp = (
                drive_service.files()
                .list(
                    q=f"name contains '{safe_q}' and mimeType = 'application/vnd.google-apps.document' and trashed = false",
                    pageSize=1,
                    fields="files(id, name)",
                )
                .execute()
            )
            files = resp.get("files", [])
            if not files:
                return f"ERROR: Could not find a Google Doc matching '{target}'."
            doc_id = files[0]["id"]

        docs_service = build("docs", "v1", credentials=creds)
        doc = docs_service.documents().get(documentId=doc_id).execute()
        content_elems = doc.get("body", {}).get("content", [])
        end_index = 1
        if content_elems:
            end_index = max(1, content_elems[-1].get("endIndex", 2) - 1)

        docs_service.documents().batchUpdate(
            documentId=doc_id,
            body={
                "requests": [
                    {
                        "insertText": {
                            "location": {"index": end_index},
                            "text": "\n" + text_to_add.strip(),
                        }
                    }
                ]
            },
        ).execute()
        url = f"https://docs.google.com/document/d/{doc_id}/edit"
        return f"SUCCESS: Appended text to Google Doc ({url})."
    except Exception as error:
        return f"ERROR: Failed to update Google Doc: {error}"


def create_google_sheet(title: str, open_in_browser: bool = True) -> str:
    """Create a new Google Sheets spreadsheet and open it in the browser.

    Args:
        title: The title of the new Google Sheet.
        open_in_browser: Whether to open the newly created Google Sheet in the browser.
    """
    creds = _get_google_creds()
    if creds is None:
        return "ERROR: Google Workspace credentials are missing or invalid."

    sheet_title = title.strip() or "Untitled Spreadsheet"
    try:
        from googleapiclient.discovery import build

        drive_service = build("drive", "v3", credentials=creds)
        created = (
            drive_service.files()
            .create(
                body={
                    "name": sheet_title,
                    "mimeType": "application/vnd.google-apps.spreadsheet",
                },
                fields="id, webViewLink",
            )
            .execute()
        )
        sheet_id = created.get("id")
        url = created.get("webViewLink") or f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit"
        if open_in_browser:
            if not open_url(url):
                return f"SUCCESS: Created Google Sheet '{sheet_title}' at {url}, but could not start the browser."
        return f"SUCCESS: Created Google Sheet '{sheet_title}' at {url}"
    except Exception as error:
        return f"ERROR: Failed to create Google Sheet: {error}"


def list_calendar_events(max_results: int = 5) -> str:
    """List upcoming events from the user's Google Calendar.

    Args:
        max_results: Maximum number of upcoming events to fetch.
    """
    creds = _get_google_creds()
    if creds is None:
        return "ERROR: Google Workspace is not configured in .env."
    try:
        from googleapiclient.discovery import build

        service = build("calendar", "v3", credentials=creds)
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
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
        return f"ERROR: Calendar error: {error}"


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
        return "ERROR: Google Workspace is not configured in .env."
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
        return f"SUCCESS: Created calendar event '{created.get('summary')}'."
    except Exception as error:
        return f"ERROR: Failed to create event: {error}"


def list_recent_emails(max_results: int = 5) -> str:
    """List subjects and senders of recent Gmail messages.

    Args:
        max_results: Number of recent emails to retrieve.
    """
    creds = _get_google_creds()
    if creds is None:
        return "ERROR: Google Workspace is not configured in .env."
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
        return f"ERROR: Gmail error: {error}"


def search_drive_files(query: str) -> str:
    """Search for files in the user's Google Drive by name.

    Args:
        query: File name or keyword to search for in Google Drive.
    """
    creds = _get_google_creds()
    if creds is None:
        return "ERROR: Google Workspace is not configured in .env."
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
        return f"ERROR: Drive error: {error}"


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
    create_google_doc,
    append_to_google_doc,
    create_google_sheet,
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



