"""Farmer's soil-moisture measurements (SQLite), isolated per anonymous device key.

The app works without accounts and keeps no database of reports: a report is computed on request and can be
saved by the farmer as a PDF or JSON file. Only the optional sensor measurements are stored here.
"""
from __future__ import annotations

import sqlite3
import threading
import time

from .config import settings

_lock = threading.Lock()
_path = settings.data_dir / "reports.sqlite"
_path.parent.mkdir(parents=True, exist_ok=True)
_con = sqlite3.connect(str(_path), check_same_thread=False, isolation_level=None)
_con.execute("PRAGMA journal_mode=WAL")
_con.execute("DROP TABLE IF EXISTS reports")  # reports are no longer stored on the server
_con.execute("CREATE TABLE IF NOT EXISTS observations (id INTEGER PRIMARY KEY AUTOINCREMENT, parcel_id TEXT, "
             "date TEXT, type TEXT, value REAL, unit TEXT, created REAL, owner TEXT)")
try:  # migrate older databases
    _con.execute("ALTER TABLE observations ADD COLUMN owner TEXT")
except sqlite3.OperationalError:
    pass


# Observations are isolated per anonymous device key (random token generated in the browser) – no accounts,
# no personal data, but one user cannot read or delete another user's measurements.
def add_observations(owner: str, parcel_id: str, obs: list[dict]) -> int:
    now = time.time()
    with _lock:
        for o in obs:
            _con.execute("INSERT INTO observations (parcel_id, date, type, value, unit, created, owner) "
                         "VALUES (?,?,?,?,?,?,?)", (parcel_id, o["date"], o["type"], o["value"], o.get("unit"), now, owner))
    return len(obs)


def get_observations(owner: str, parcel_id: str) -> list[dict]:
    with _lock:
        rows = _con.execute("SELECT date, type, value, unit FROM observations WHERE owner=? AND parcel_id=? "
                            "ORDER BY date, id", (owner, parcel_id)).fetchall()
    return [{"date": r[0], "type": r[1], "value": r[2], "unit": r[3]} for r in rows]


def delete_observations(owner: str, parcel_id: str) -> None:
    with _lock:
        _con.execute("DELETE FROM observations WHERE owner=? AND parcel_id=?", (owner, parcel_id))
