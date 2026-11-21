"""Small persistent cache (SQLite) for external API responses and computed results.

Reduces load on public services (IMGW, GUGiK, Sentinel-2 COGs, NASA POWER, Open-Meteo) and keeps
the application responsive when many users analyse nearby parcels.
"""
from __future__ import annotations

import hashlib
import json
import pickle
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from .config import settings

_lock = threading.Lock()


class Cache:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._con.execute("PRAGMA journal_mode=WAL")
        self._con.execute(
            "CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v BLOB, exp REAL, created REAL)"
        )

    @staticmethod
    def key(*parts: Any) -> str:
        raw = json.dumps(parts, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()

    def get(self, k: str) -> Any | None:
        with _lock:
            row = self._con.execute("SELECT v, exp FROM kv WHERE k=?", (k,)).fetchone()
        if not row:
            return None
        v, exp = row
        if exp and exp < time.time():
            return None
        return pickle.loads(v)

    def get_with_age(self, k: str) -> tuple[Any, float] | None:
        with _lock:
            row = self._con.execute("SELECT v, created FROM kv WHERE k=?", (k,)).fetchone()
        if not row:
            return None
        return pickle.loads(row[0]), time.time() - row[1]

    def set(self, k: str, v: Any, ttl: float | None) -> None:
        exp = time.time() + ttl if ttl else None
        blob = pickle.dumps(v, protocol=pickle.HIGHEST_PROTOCOL)
        with _lock:
            self._con.execute(
                "INSERT OR REPLACE INTO kv (k, v, exp, created) VALUES (?,?,?,?)", (k, blob, exp, time.time())
            )


cache = Cache(settings.data_dir / "cache" / "cache.sqlite")
