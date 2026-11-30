"""Multi-monitor screen capture and Gemini Vision analyzer for MILO."""

import io
import os
from ..core import config


def _capture_all_screens_jpeg(max_width: int = 3072, quality: int = 88) -> bytes:
    """Capture all connected monitors side-by-side and return compressed JPEG bytes."""
    try:
        from PIL import Image, ImageGrab
    except ImportError as error:
        raise RuntimeError("Missing Pillow package. Run: pip install pillow") from error

    try:
        screenshot = ImageGrab.grab(all_screens=True)
    except TypeError:
        screenshot = ImageGrab.grab()

    if screenshot.mode != "RGB":
        screenshot = screenshot.convert("RGB")

    w, h = screenshot.size
    if w > max_width:
        new_h = int(h * (max_width / w))
        screenshot = screenshot.resize((max_width, new_h), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    screenshot.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def _get_api_keys() -> list[str]:
    """Return primary and optional backup Gemini API keys without duplicates."""
    candidates = [
        config.GEMINI_API_KEY,
        os.getenv("GEMINI_BACKUP_API_KEY", "").strip(),
        config.GEMINI_TTS_BACKUP_API_KEY,
    ]
    keys: list[str] = []
    for k in candidates:
        if k and k not in keys:
            keys.append(k)
    return keys


def analyze_screen(question: str = "") -> str:
    """Take a screenshot across ALL connected monitors and analyze what is shown on them.

    Use this tool whenever the user asks about what is on their screen(s), wants help with an error
    message or code shown on either monitor, or asks about an open website, article, or app.

    Args:
        question: Specific question or context about what the user wants to know from the screens.
    """
    api_keys = _get_api_keys()
    if not api_keys:
        return "GEMINI_API_KEY is missing in .env."

    try:
        img_bytes = _capture_all_screens_jpeg()
    except Exception as error:
        return f"Could not capture screens: {error}"

    user_focus = (
        question.strip()
        or "Describe what is currently open across both monitors and highlight anything important."
    )
    vision_prompt = (
        "You are analyzing a live dual-monitor screenshot of the user's computer for their voice assistant MILO.\n"
        "The image captures ALL connected monitors side-by-side (left monitor and right monitor).\n"
        f"User request: {user_focus}\n\n"
        "Instructions:\n"
        "- Inspect BOTH monitors (left screen and right screen), not just one.\n"
        "- If there is an error message, stack trace, or bug in code/terminal on either screen: identify which screen it is on, state the exact cause, and give the direct fix clearly.\n"
        "- If there are websites, apps, or documents open on both screens: briefly mention what is on each screen or directly answer the user's specific question.\n"
        "- Be concise, accurate, and practical (2 to 4 short sentences max) so it can be spoken aloud naturally. "
        "Do not use markdown (*, #, -) or LaTeX."
    )

    last_error = ""

    # Primary SDK: google-genai (with automatic backup key failover)
    try:
        from google import genai
        from google.genai import types

        for key in api_keys:
            try:
                client = genai.Client(api_key=key)
                response = client.models.generate_content(
                    model=config.GEMINI_MODEL,
                    contents=[
                        types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                        vision_prompt,
                    ],
                )
                text = (response.text or "").strip()
                if text:
                    return text
            except Exception as error:
                last_error = str(error)
                continue

        if last_error:
            return f"Screen analysis failed: {last_error}"
        return "I saw both screens, but couldn't extract clear details."
    except ImportError:
        pass

    # Fallback SDK: legacy google-generativeai
    try:
        import google.generativeai as legacy_genai

        for key in api_keys:
            try:
                legacy_genai.configure(api_key=key)
                model = legacy_genai.GenerativeModel(config.GEMINI_MODEL)
                response = model.generate_content(
                    [{"mime_type": "image/jpeg", "data": img_bytes}, vision_prompt]
                )
                text = (getattr(response, "text", "") or "").strip()
                if text:
                    return text
            except Exception as error:
                last_error = str(error)
                continue

        return f"Screen analysis failed: {last_error}" if last_error else "I saw both screens, but couldn't extract clear details."
    except Exception as error:
        return f"Screen analysis failed: {error}"