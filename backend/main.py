"""MILO entry point. Keep this file small: the real logic lives in backend/core/."""

import sys
from pathlib import Path

# Make "backend" importable when running:  python backend/main.py
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.app import MILO  # noqa: E402


def main():
    MILO().start()


if __name__ == "__main__":
    main()
