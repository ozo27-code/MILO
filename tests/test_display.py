"""Tests for the Arabic display fix. Run from the project root:  python -m pytest"""

from types import SimpleNamespace

import pytest

from backend.core import config, display

pytest.importorskip("arabic_reshaper")
pytest.importorskip("bidi")


def test_english_is_unchanged():
    assert display.prepare_for_terminal("Hello there") == "Hello there"


def test_arabic_is_reordered_for_display():
    original = "مرحبا بك"
    shown = display.prepare_for_terminal(original)
    assert shown != original
    assert display.has_arabic(shown)


def test_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(config, "ARABIC_DISPLAY_FIX", False)
    assert display.prepare_for_terminal("مرحبا بك") == "مرحبا بك"


def test_long_text_is_wrapped_with_indent(monkeypatch):
    monkeypatch.setattr(display.shutil, "get_terminal_size", lambda fallback=None: SimpleNamespace(columns=30, lines=20))
    shown = display.prepare_for_terminal("مرحبا بك في عالم الروبوتات الجميل جدا يا صديقي", indent=7)
    lines = shown.split("\n")
    assert len(lines) > 1
    assert all(line.startswith(" " * 7) for line in lines[1:])
