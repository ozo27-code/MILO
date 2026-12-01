"""Open web links through the operating system's browser association."""

import os
import webbrowser


def open_url(url: str) -> bool:
    """Open a URL, starting the default browser if it is not already running."""
    if not url:
        return False

    if os.name == "nt":
        try:
            # ShellExecute starts the registered default browser when it is closed.
            os.startfile(url)
            return True
        except OSError:
            pass

    try:
        return bool(webbrowser.open(url, new=2, autoraise=True))
    except Exception:
        return False
