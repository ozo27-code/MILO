"""Screen capture and Gemini Vision analyzer for MILO."""

import io
from ..core import config


def _capture_screen_jpeg(max_width: int = 1920, quality: int = 85) -> bytes:
    """Capture the current screen and return compressed JPEG bytes."""
    try:
        from PIL import Image, ImageGrab
    except ImportError as error:
        raise RuntimeError("Missing Pillow package. Run: pip install pillow") from error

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


def analyze_screen(question: str = "") -> str:
    """Take a screenshot of the user's laptop screen and analyze what is shown on it.

    Use this tool whenever the user asks about what is on their screen, wants help with an error
    message or code shown on screen, or asks about an open website, article, or app.

    Args:
        question: Specific question or context about what the user wants to know from the screen.
    """
    if not config.GEMINI_API_KEY:
        return "GEMINI_API_KEY is missing in .env."

    try:
        img_bytes = _capture_screen_jpeg()
    except Exception as error:
        return f"Could not capture screen: {error}"

    user_focus = question.strip() or "Describe what is currently open on the screen and highlight anything important."
    vision_prompt = (
        "You are analyzing a live screenshot of the user's computer screen for their voice assistant MILO.\n"
        f"User request: {user_focus}\n\n"
        "Instructions:\n"
        "- If there is an error message, stack trace, or bug in code/terminal: identify the exact cause and give the direct fix clearly.\n"
        "- If there is a website, article, video, or document open: summarize the key info or answer the user's specific question directly.\n"
        "- Be concise, accurate, and practical (2 to 4 short sentences max) so it can be spoken aloud naturally. "
        "Do not use markdown (*, #, -) or LaTeX."
    )

    # Primary SDK: google-genai
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=config.GEMINI_API_KEY)
        response = client.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=[
                types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                vision_prompt,
            ],
        )
        text = (response.text or "").strip()
        return text if text else "I saw the screen, but couldn't extract clear details."
    except ImportError:
        pass
    except Exception as error:
        return f"Screen analysis failed: {error}"

    # Fallback SDK: legacy google-generativeai
    try:
        import google.generativeai as legacy_genai

        legacy_genai.configure(api_key=config.GEMINI_API_KEY)
        model = legacy_genai.GenerativeModel(config.GEMINI_MODEL)
        response = model.generate_content(
            [{"mime_type": "image/jpeg", "data": img_bytes}, vision_prompt]
        )
        text = (getattr(response, "text", "") or "").strip()
        return text if text else "I saw the screen, but couldn't extract clear details."
    except Exception as error:
        return f"Screen analysis failed: {error}"