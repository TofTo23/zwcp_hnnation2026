"""Persistent storage of generated reports (SQLite) – 'zapis raportu w systemie'.
No personal data are stored: only the parcel identifier, crop, analysis date and the computed report.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time

from .config import settings

_lock = threading.Lock()
_path = settings.data_dir / "reports.sqlite"
_path.parent.mkdir(parents=True, exist_ok=True)
_con = sqlite3.connect(str(_path), check_same_thread=False, isolation_level=None)
_con.execute("PRAGMA journal_mode=WAL")
_con.execute("CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, created REAL, parcel_id TEXT, crop TEXT, "
             "analysis_date TEXT, score INTEGER, body TEXT)")
_con.execute("CREATE TABLE IF NOT EXISTS observations (id INTEGER PRIMARY KEY AUTOINCREMENT, parcel_id TEXT, "
             "date TEXT, type TEXT, value REAL, unit TEXT, created REAL, owner TEXT)")
try:  # migrate older databases
    _con.execute("ALTER TABLE observations ADD COLUMN owner TEXT")
except sqlite3.OperationalError:
    pass


def save(report: dict) -> None:
    sit = report["step1_assessment"]["situation"]
    with _lock:
        _con.execute("INSERT OR REPLACE INTO reports VALUES (?,?,?,?,?,?,?)",
                     (report["id"], time.time(), report["parcel"]["id"], report["crop"]["id"],
                      report["analysis_date"], sit.get("score"), json.dumps(report, ensure_ascii=False)))


def get(report_id: str) -> dict | None:
    with _lock:
        row = _con.execute("SELECT body FROM reports WHERE id=?", (report_id,)).fetchone()
    return json.loads(row[0]) if row else None


def list_for(parcel_id: str | None = None, limit: int = 30) -> list[dict]:
    q = "SELECT id, created, parcel_id, crop, analysis_date, score FROM reports"
    args = ()
    if parcel_id:
        q += " WHERE parcel_id=?"
        args = (parcel_id,)
    q += " ORDER BY created DESC LIMIT ?"
    with _lock:
        rows = _con.execute(q, (*args, limit)).fetchall()
    return [{"id": r[0], "created": r[1], "parcel_id": r[2], "crop": r[3], "analysis_date": r[4], "score": r[5]}
            for r in rows]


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
