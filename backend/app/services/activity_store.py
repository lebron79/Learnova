from __future__ import annotations

import json
import threading
from pathlib import Path


_LOCK = threading.Lock()
_STORE_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "cache" / "activity" / "flashcard_reads.json"
)


def _load_store() -> dict[str, list[str]]:
    if not _STORE_PATH.exists():
        return {}
    try:
        return json.loads(_STORE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_store(store: dict[str, list[str]]) -> None:
    _STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _STORE_PATH.write_text(json.dumps(store, ensure_ascii=True, indent=2), encoding="utf-8")


def mark_flashcards_read(user_id: str, flashcard_ids: list[str]) -> tuple[int, int]:
    if not flashcard_ids:
        return 0, get_flashcards_read_count(user_id)

    sanitized = [fid for fid in flashcard_ids if isinstance(fid, str) and fid.strip()]
    if not sanitized:
        return 0, get_flashcards_read_count(user_id)

    with _LOCK:
        store = _load_store()
        existing = set(store.get(user_id, []))
        before = len(existing)
        existing.update(sanitized)
        after = len(existing)
        store[user_id] = sorted(existing)
        _save_store(store)
    return after - before, after


def get_flashcards_read_count(user_id: str) -> int:
    with _LOCK:
        store = _load_store()
        return len(set(store.get(user_id, [])))
