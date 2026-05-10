from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class LogRow:
    id: int
    client: str
    invoice: str
    recipient: str
    stage: int
    tone: str
    status: str
    timestamp: str
    error_message: str


def ensure_db(db_path: str) -> None:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS logs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client TEXT NOT NULL,
                invoice TEXT NOT NULL,
                recipient TEXT NOT NULL DEFAULT '',
                stage INTEGER NOT NULL,
                tone TEXT NOT NULL,
                status TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                error_message TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.commit()


def insert_log(
    db_path: str,
    *,
    client: str,
    invoice: str,
    recipient: str,
    stage: int,
    tone: str,
    status: str,
    error_message: str = "",
) -> None:
    ensure_db(db_path)
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO logs(client, invoice, recipient, stage, tone, status, timestamp, error_message)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (client, invoice, recipient, int(stage), tone, status, ts, error_message),
        )
        conn.commit()


def fetch_logs(db_path: str, limit: int = 500) -> list[LogRow]:
    if not os.path.exists(db_path):
        return []
    ensure_db(db_path)
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT id, client, invoice, recipient, stage, tone, status, timestamp, error_message FROM logs ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    return [LogRow(*r) for r in rows]

