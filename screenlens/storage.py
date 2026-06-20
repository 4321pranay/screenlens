"""Local SQLite storage for screenshot queries and AI responses."""

import sqlite3
import os
import json
from datetime import datetime
from pathlib import Path


def _db_path():
    d = Path.home() / ".local" / "share" / "screenlens"
    d.mkdir(parents=True, exist_ok=True)
    return str(d / "history.db")


def _captures_dir():
    d = Path.home() / ".local" / "share" / "screenlens" / "captures"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _connect():
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS history (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp   TEXT    NOT NULL,
            image_path  TEXT    NOT NULL,
            provider    TEXT    NOT NULL,
            model       TEXT    NOT NULL,
            prompt      TEXT    NOT NULL,
            response    TEXT    NOT NULL,
            duration_ms INTEGER
        )
    """)
    conn.commit()
    return conn


def save_capture(image_bytes: bytes, ext: str = "png") -> str:
    """Save raw screenshot bytes to disk. Returns the file path."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = _captures_dir() / f"{ts}.{ext}"
    path.write_bytes(image_bytes)
    return str(path)


def save_record(image_path, provider, model, prompt, response, duration_ms=None):
    conn = _connect()
    conn.execute(
        "INSERT INTO history (timestamp, image_path, provider, model, prompt, response, duration_ms) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (datetime.now().isoformat(), image_path, provider, model, prompt, response, duration_ms),
    )
    conn.commit()
    conn.close()


def get_history(limit=50, offset=0):
    conn = _connect()
    rows = conn.execute(
        "SELECT * FROM history ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_record(record_id):
    conn = _connect()
    row = conn.execute("SELECT * FROM history WHERE id = ?", (record_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def delete_record(record_id):
    conn = _connect()
    row = conn.execute("SELECT image_path FROM history WHERE id = ?", (record_id,)).fetchone()
    if row:
        try:
            os.remove(row["image_path"])
        except FileNotFoundError:
            pass
    conn.execute("DELETE FROM history WHERE id = ?", (record_id,))
    conn.commit()
    conn.close()
