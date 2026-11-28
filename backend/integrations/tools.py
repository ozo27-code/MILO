"""All action tools that Gemini can call automatically for MILO."""

import base64
import json
import re
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from ..core import config
from ..core.memory import MemoryStore
from .google_auth import get_google_service, is_google_configured

_memory_store = MemoryStore()


def set_memory_store(store: MemoryStore) -> None:
    """Attach the active MemoryStore instance used by memory tools."""
    global _memory_store
    _memory_store = store


# =====================================================================
# 0. LONG-TERM MEMORY & LIVE WEB SEARCH TOOLS
# =====================================================================

def remember_fact(fact: str) -> str:
    """Save an important fact, preference, name, or detail about the user into long-term memory.

    Args:
        fact: A clear, concise sentence describing what to remember about the user.
    """
    return _memory_store.add_fact(fact)


def forget_fact(keyword: str) -> str:
    """Remove saved memories matching a keyword when the user asks to forget something.

    Args:
        keyword: Word or phrase identifying the memory to delete.
    """
    return _memory_store.remove_fact(keyword)


def web_search(query: str) -> str:
    """Search the live internet using Google Search to get up-to-date facts, news, weather, or answers.

    Args:
        query: The search query to look up on the web.
    """
    if config.GEMINI_API_KEY:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=config.GEMINI_API_KEY)
            response = client.models.generate_content(
                model=config.GEMINI_MODEL,
                contents=f"Search Google and provide a concise, factual answer (2-3 sentences max) for: {query}",
                config=types.GenerateContentConfig(
                    tools=[{"google_search": {}}],
                    thinking_config={"thinking_budget": 0},
                ),
            )
            answer = (response.text or "").strip()
            if answer:
                return f"Live Google Search results for '{query}':\n{answer}"
        except Exception:
            pass

    # Fallback: DuckDuckGo lite HTML search
    try:
        encoded = urllib.parse.quote_plus(query)
        req = urllib.request.Request(
            f"https://html.duckduckgo.com/html/?q={encoded}",
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', html, flags=re.DOTALL)
        cleaned = [re.sub(r"<[^>]+>", "", s).strip() for s in snippets[:3]]
        cleaned = [c for c in cleaned if c]
        if cleaned:
            return f"Web search results for '{query}':\n" + "\n".join(f"- {c}" for c in cleaned)
    except Exception as error:
        return f"Web search failed for '{query}': {error}"

    return f"No live search results found for '{query}'."


def open_google_search(query: str) -> str:
    """Open a Google Search results page in the laptop's web browser so the user can browse it.

    Args:
        query: The search terms to open in Google.
    """
    encoded = urllib.parse.quote_plus(query)
    webbrowser.open(f"https://www.google.com/search?q={encoded}")
    return f"Opened Google Search in the browser for '{query}'."


# =====================================================================
# 1. TIME & LAPTOP MEDIA CONTROL (YOUTUBE & SPOTIFY)
# =====================================================================

def get_current_datetime() -> str:
    """Return the current local date, day of the week, and time."""
    return datetime.now().strftime("%A, %Y-%m-%d %I:%M %p")


def open_youtube() -> str:
    """Open the YouTube homepage in the laptop's default web browser."""
    webbrowser.open("https://www.youtube.com")
    return "Opened YouTube on the laptop."


def play_youtube(query: str) -> str:
    """Search YouTube for a specific video or song and open the top result directly so it plays.

    Args:
        query: The video, song, or channel name to play on YouTube.
    """
    encoded = urllib.parse.quote_plus(query)
    search_url = f"https://www.youtube.com/results?search_query={encoded}"
    try:
        req = urllib.request.Request(
            search_url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        match = re.search(r'"videoId":"([a-zA-Z0-9_-]{11})"', html)
        if match:
            webbrowser.open(f"https://www.youtube.com/watch?v={match.group(1)}")
            return f"Opened and started playing '{query}' on YouTube."
    except Exception:
        pass

    webbrowser.open(search_url)
    return f"Opened YouTube search results for '{query}'."


def open_spotify() -> str:
    """Open Spotify on the laptop."""
    webbrowser.open("https://open.spotify.com")
    return "Opened Spotify on the laptop."


def play_spotify(query: str) -> str:
    """Search for a song, artist, or playlist on Spotify and open it on the laptop.

    Args:
        query: Song title, artist name, or mood to play on Spotify.
    """
    if config.SPOTIFY_CLIENT_ID and config.SPOTIFY_CLIENT_SECRET:
        try:
            track_url, track_name = _find_spotify_track(query)
            if track_url:
                webbrowser.open(track_url)
                return f"Opened '{track_name}' on Spotify."
        except Exception:
            pass

    encoded = urllib.parse.quote(query)
    webbrowser.open(f"https://open.spotify.com/search/{encoded}")
    return f"Opened Spotify search for '{query}'."


def _find_spotify_track(query: str) -> tuple[str | None, str | None]:
    auth_str = f"{config.SPOTIFY_CLIENT_ID}:{config.SPOTIFY_CLIENT_SECRET}"
    b64_auth = base64.b64encode(auth_str.encode()).decode()

    token_req = urllib.request.Request(
        "https://accounts.spotify.com/api/token",
        data=b"grant_type=client_credentials",
        headers={
            "Authorization": f"Basic {b64_auth}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    with urllib.request.urlopen(token_req, timeout=5) as resp:
        token = json.loads(resp.read().decode())["access_token"]

    q = urllib.parse.quote_plus(query)
    search_req = urllib.request.Request(
        f"https://api.spotify.com/v1/search?q={q}&type=track&limit=1",
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(search_req, timeout=5) as resp:
        data = json.loads(resp.read().decode())

    items = data.get("tracks", {}).get("items", [])
    if not items:
        return None, None
    track = items[0]
    artist = track["artists"][0]["name"] if track.get("artists") else ""
    url = track.get("external_urls", {}).get("spotify")
    return url, f"{track['name']} by {artist}".strip()


# =====================================================================
# 2. GMAIL TOOLS
# =====================================================================

def get_unread_emails(max_results: int = 5) -> str:
    """Fetch recent unread emails from the user's Gmail inbox.

    Args:
        max_results: Number of unread emails to summarize (default 5).
    """
    if not is_google_configured():
        return "Gmail is not configured yet in .env."
    try:
        service = get_google_service("gmail", "v1")
        res = service.users().messages().list(
            userId="me", q="is:unread in:inbox", maxResults=max_results
        ).execute()
        messages = res.get("messages", [])
        if not messages:
            return "You have no unread emails."

        summaries = []
        for msg in messages:
            detail = service.users().messages().get(
                userId="me",
                id=msg["id"],
                format="metadata",
                metadataHeaders=["From", "Subject"],
            ).execute()
            headers = {
                h["name"]: h["value"]
                for h in detail.get("payload", {}).get("headers", [])
            }
            sender = headers.get("From", "Unknown")
            subject = headers.get("Subject", "(No Subject)")
            snippet = detail.get("snippet", "")[:100]
            summaries.append(f"From {sender} | Subject: {subject} | Preview: {snippet}")
        return "\n".join(summaries)
    except Exception as error:
        return f"Gmail error: {error}"


def send_email(to_email: str, subject: str, body: str) -> str:
    """Send an email via the user's Gmail account.

    Args:
        to_email: Recipient's plain email address (e.g., 'ahmed@gmail.com').
        subject: Email subject line.
        body: Plain-text email message body.
    """
    if not is_google_configured():
        return "Gmail is not configured yet in .env."
    try:
        service = get_google_service("gmail", "v1")
        message = EmailMessage()
        message.set_content(body)
        message["To"] = to_email
        message["Subject"] = subject

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        service.users().messages().send(
            userId="me", body={"raw": raw}
        ).execute()
        return f"Email sent successfully to {to_email} with subject '{subject}'."
    except Exception as error:
        return f"Failed to send email: {error}"


# =====================================================================
# 3. GOOGLE SHEETS & GOOGLE DRIVE TOOLS
# =====================================================================

def search_google_drive(query: str, max_results: int = 5) -> str:
    """Search Google Drive for files, spreadsheets, or docs by name.

    Args:
        query: File name or keyword to search for in Google Drive.
        max_results: Maximum number of matching files to return.
    """
    if not is_google_configured():
        return "Google Drive is not configured yet in .env."
    try:
        service = get_google_service("drive", "v3")
        safe_q = query.replace("'", "\\'")
        res = service.files().list(
            q=f"name contains '{safe_q}' and trashed = false",
            pageSize=max_results,
            fields="files(id, name, mimeType, webViewLink)",
        ).execute()
        files = res.get("files", [])
        if not files:
            return f"No files matching '{query}' found in Google Drive."
        return "\n".join(
            f"- {f['name']} (ID: {f['id']}, Link: {f.get('webViewLink', '')})"
            for f in files
        )
    except Exception as error:
        return f"Google Drive error: {error}"


def create_google_sheet(title: str) -> str:
    """Create a new Google Sheets spreadsheet and open it in the browser.

    Args:
        title: Title of the new spreadsheet.
    """
    if not is_google_configured():
        return "Google Sheets is not configured yet in .env."
    try:
        service = get_google_service("sheets", "v4")
        sheet = service.spreadsheets().create(
            body={"properties": {"title": title}},
            fields="spreadsheetId,spreadsheetUrl",
        ).execute()
        url = sheet.get("spreadsheetUrl", "")
        if url:
            webbrowser.open(url)
        return f"Created Google Sheet '{title}' (ID: {sheet['spreadsheetId']})."
    except Exception as error:
        return f"Google Sheets error: {error}"


def read_google_sheet(spreadsheet_id: str, range_name: str = "A1:F20") -> str:
    """Read rows and cells from a Google Sheet.

    Args:
        spreadsheet_id: The Google Sheet ID (can be found via search_google_drive).
        range_name: Cell range in A1 notation (default 'A1:F20').
    """
    if not is_google_configured():
        return "Google Sheets is not configured yet in .env."
    try:
        service = get_google_service("sheets", "v4")
        res = service.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id, range=range_name
        ).execute()
        rows = res.get("values", [])
        if not rows:
            return "The selected range in the sheet is empty."
        return "\n".join([" | ".join(row) for row in rows])
    except Exception as error:
        return f"Google Sheets error: {error}"


def append_to_google_sheet(
    spreadsheet_id: str,
    row_values: list[str],
    sheet_name: str = "Sheet1",
) -> str:
    """Append a new row of values to the bottom of a Google Sheet.

    Args:
        spreadsheet_id: The Google Sheet ID.
        row_values: List of cell strings for the new row (e.g., ['2026-11-28', 'Coffee', '45']).
        sheet_name: Tab name inside the spreadsheet (default 'Sheet1').
    """
    if not is_google_configured():
        return "Google Sheets is not configured yet in .env."
    try:
        service = get_google_service("sheets", "v4")
        service.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id,
            range=f"{sheet_name}!A1",
            valueInputOption="USER_ENTERED",
            body={"values": [row_values]},
        ).execute()
        return f"Added row {row_values} to the Google Sheet."
    except Exception as error:
        return f"Google Sheets error: {error}"


# =====================================================================
# 4. GOOGLE CALENDAR TOOLS
# =====================================================================

def add_calendar_event(
    title: str,
    start_iso: str,
    duration_minutes: int = 60,
    description: str = "",
) -> str:
    """Add an event or reminder to Google Calendar.

    Args:
        title: Event title.
        start_iso: Start datetime in ISO format 'YYYY-MM-DDTHH:MM:SS' (call get_current_datetime first if relative).
        duration_minutes: Event duration in minutes (default 60).
        description: Optional notes.
    """
    if not is_google_configured():
        return "Google Calendar is not configured yet in .env."
    try:
        start_dt = datetime.fromisoformat(start_iso)
        end_dt = start_dt + timedelta(minutes=duration_minutes)
        service = get_google_service("calendar", "v3")
        service.events().insert(
            calendarId=config.GOOGLE_CALENDAR_ID,
            body={
                "summary": title,
                "description": description,
                "start": {"dateTime": start_dt.isoformat(), "timeZone": "Africa/Cairo"},
                "end": {"dateTime": end_dt.isoformat(), "timeZone": "Africa/Cairo"},
            },
        ).execute()
        return f"Scheduled '{title}' on {start_dt:%Y-%m-%d at %I:%M %p}."
    except Exception as error:
        return f"Google Calendar error: {error}"


def list_calendar_events(limit: int = 5) -> str:
    """List upcoming events from Google Calendar.

    Args:
        limit: Maximum number of events to list.
    """
    if not is_google_configured():
        return "Google Calendar is not configured yet in .env."
    try:
        service = get_google_service("calendar", "v3")
        now_iso = datetime.now(timezone.utc).isoformat()
        res = service.events().list(
            calendarId=config.GOOGLE_CALENDAR_ID,
            timeMin=now_iso,
            maxResults=limit,
            singleEvents=True,
            orderBy="startTime",
        ).execute()
        items = res.get("items", [])
        if not items:
            return "No upcoming events on your calendar."
        return "\n".join(
            f"- {i.get('summary', 'Untitled')} ({i['start'].get('dateTime', i['start'].get('date'))})"
            for i in items
        )
    except Exception as error:
        return f"Google Calendar error: {error}"


DEFAULT_TOOLS = [
    remember_fact,
    forget_fact,
    web_search,
    open_google_search,
    get_current_datetime,
    open_youtube,
    play_youtube,
    open_spotify,
    play_spotify,
    get_unread_emails,
    send_email,
    search_google_drive,
    create_google_sheet,
    read_google_sheet,
    append_to_google_sheet,
    add_calendar_event,
    list_calendar_events,
]