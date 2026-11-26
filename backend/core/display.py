"""Fixes how Arabic text is DRAWN in terminals that cannot do right-to-left.

Only used for printing. The text sent to / received from the AI is never changed.
"""

import re
import shutil
import textwrap

from . import config

_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")


def has_arabic(text: str) -> bool:
    return bool(_ARABIC.search(text))


def prepare_for_terminal(text: str, indent: int = 0) -> str:
    """Return text ready to print. 'indent' = width of the prefix, e.g. 'MILO > ' is 7."""
    if not config.ARABIC_DISPLAY_FIX or not has_arabic(text):
        return text
    try:
        import arabic_reshaper
        from bidi import get_display
    except ImportError:
        return text  # libraries not installed: show the text as it is

    columns = shutil.get_terminal_size((80, 24)).columns
    width = max(20, columns - indent - 2)

    lines = []
    for paragraph in text.split("\n"):
        # wrap first, then fix each line, so long sentences do not break in the wrong order
        for line in textwrap.wrap(paragraph, width=width) or [""]:
            lines.append(get_display(arabic_reshaper.reshape(line)))
    return ("\n" + " " * indent).join(lines)
