"""SQLite storage for record snapshots and drift events."""

from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable


SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    domain      TEXT NOT NULL,
    rtype       TEXT NOT NULL,
    value       TEXT NOT NULL,
    first_seen  INTEGER NOT NULL,
    last_seen   INTEGER NOT NULL,
    PRIMARY KEY (domain, rtype, value)
);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          INTEGER NOT NULL,
    domain      TEXT NOT NULL,
    rtype       TEXT NOT NULL,
    change      TEXT NOT NULL,           -- 'added' | 'removed'
    value       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
CREATE INDEX IF NOT EXISTS idx_events_domain ON events(domain);

CREATE TABLE IF NOT EXISTS ticks (
    ts          INTEGER PRIMARY KEY,
    domain      TEXT NOT NULL,
    rtype       TEXT NOT NULL,
    nameserver  TEXT,
    ok          INTEGER NOT NULL,
    error       TEXT
);
"""


class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self._init()

    def _init(self) -> None:
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def current_values(self, domain: str, rtype: str) -> set[str]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT value FROM records WHERE domain=? AND rtype=?",
                (domain, rtype),
            ).fetchall()
        return {r[0] for r in rows}

    def apply_snapshot(
        self,
        domain: str,
        rtype: str,
        observed: Iterable[str],
    ) -> tuple[set[str], set[str]]:
        """Diff observed values against stored set; return (added, removed).

        Mutates `records` table to reflect the new authoritative set.
        Each (added/removed) value is logged to `events`.
        """
        observed = {v.strip() for v in observed if v.strip()}
        now = int(time.time())
        stored = self.current_values(domain, rtype)
        added = observed - stored
        removed = stored - observed

        with self._conn() as c:
            # upsert observed
            for v in observed:
                c.execute(
                    """
                    INSERT INTO records(domain, rtype, value, first_seen, last_seen)
                    VALUES(?,?,?,?,?)
                    ON CONFLICT(domain, rtype, value)
                    DO UPDATE SET last_seen=excluded.last_seen
                    """,
                    (domain, rtype, v, now, now),
                )
            # delete removed
            for v in removed:
                c.execute(
                    "DELETE FROM records WHERE domain=? AND rtype=? AND value=?",
                    (domain, rtype, v),
                )
            # log events
            for v in added:
                c.execute(
                    "INSERT INTO events(ts, domain, rtype, change, value) VALUES(?,?,?,?,?)",
                    (now, domain, rtype, "added", v),
                )
            for v in removed:
                c.execute(
                    "INSERT INTO events(ts, domain, rtype, change, value) VALUES(?,?,?,?,?)",
                    (now, domain, rtype, "removed", v),
                )
        return added, removed

    def record_tick(
        self,
        domain: str,
        rtype: str,
        nameserver: str | None,
        ok: bool,
        error: str | None = None,
    ) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO ticks(ts, domain, rtype, nameserver, ok, error) VALUES(?,?,?,?,?,?)",
                (int(time.time() * 1000), domain, rtype, nameserver, 1 if ok else 0, error),
            )

    def recent_events(self, limit: int = 50) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT ts, domain, rtype, change, value FROM events ORDER BY ts DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {"ts": r[0], "domain": r[1], "rtype": r[2], "change": r[3], "value": r[4]}
            for r in rows
        ]
