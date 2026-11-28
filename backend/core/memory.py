"""Persistent long-term user memory and recent conversation history for MILO."""

import json
from pathlib import Path
import threading

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"


class MemoryStore:
    def __init__(self, data_dir: Path = DATA_DIR, max_history_turns: int = 12):
        self.data_dir = Path(data_dir)
        self.facts_file = self.data_dir / "memory.json"
        self.history_file = self.data_dir / "chat_history.json"
        self.max_history_turns = max_history_turns
        self._lock = threading.Lock()

    def _ensure_dir(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)

    # ---- Long-term user facts -------------------------------------------
    def get_facts(self) -> list[str]:
        with self._lock:
            if not self.facts_file.exists():
                return []
            try:
                data = json.loads(self.facts_file.read_text(encoding="utf-8"))
                return [str(x).strip() for x in data if str(x).strip()] if isinstance(data, list) else []
            except Exception:
                return []

    def add_fact(self, fact: str) -> str:
        clean = fact.strip()
        if not clean:
            return "Nothing to remember."
        with self._lock:
            self._ensure_dir()
            facts = self._read_facts_unlocked()
            lowered = clean.lower()
            if any(f.lower() == lowered for f in facts):
                return f"Already remembered: {clean}"
            facts.append(clean)
            self.facts_file.write_text(
                json.dumps(facts, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        return f"Remembered: {clean}"

    def remove_fact(self, keyword: str) -> str:
        key = keyword.strip().lower()
        if not key:
            return "Provide a keyword to forget."
        with self._lock:
            facts = self._read_facts_unlocked()
            kept = [f for f in facts if key not in f.lower()]
            removed_count = len(facts) - len(kept)
            if removed_count == 0:
                return f"No saved memory matched '{keyword}'."
            self._ensure_dir()
            self.facts_file.write_text(
                json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        return f"Forgot {removed_count} item(s) matching '{keyword}'."

    def _read_facts_unlocked(self) -> list[str]:
        if not self.facts_file.exists():
            return []
        try:
            data = json.loads(self.facts_file.read_text(encoding="utf-8"))
            return [str(x).strip() for x in data if str(x).strip()] if isinstance(data, list) else []
        except Exception:
            return []

    # ---- Recent conversation turns across restarts ----------------------
    def get_recent_turns(self) -> list[dict[str, str]]:
        with self._lock:
            if not self.history_file.exists():
                return []
            try:
                data = json.loads(self.history_file.read_text(encoding="utf-8"))
                return data if isinstance(data, list) else []
            except Exception:
                return []

    def append_turn(self, user_text: str, assistant_text: str) -> None:
        if not user_text.strip() or not assistant_text.strip():
            return
        with self._lock:
            self._ensure_dir()
            turns = []
            if self.history_file.exists():
                try:
                    loaded = json.loads(self.history_file.read_text(encoding="utf-8"))
                    if isinstance(loaded, list):
                        turns = loaded
                except Exception:
                    turns = []
            turns.append({"user": user_text.strip(), "milo": assistant_text.strip()})
            turns = turns[-self.max_history_turns:]
            self.history_file.write_text(
                json.dumps(turns, ensure_ascii=False, indent=2), encoding="utf-8"
            )

    def clear_history(self) -> None:
        """Clear recent chat history while keeping permanent facts about the user."""
        with self._lock:
            if self.history_file.exists():
                try:
                    self.history_file.unlink()
                except OSError:
                    pass

    def build_context_block(self) -> str:
        """Format saved user facts and recent conversation context for Gemini's system prompt."""
        sections: list[str] = []
        facts = self.get_facts()
        if facts:
            bullets = "\n".join(f"- {fact}" for fact in facts)
            sections.append(
                "PERMANENT MEMORY ABOUT THE USER (use this naturally to understand and personalize replies):\n"
                + bullets
            )

        turns = self.get_recent_turns()
        if turns:
            lines = []
            for turn in turns[-6:]:
                lines.append(f"User: {turn.get('user', '')}\nMILO: {turn.get('milo', '')}")
            sections.append(
                "RECENT CONVERSATION FROM PREVIOUS SESSION:\n" + "\n".join(lines)
            )

        return "\n\n".join(sections)