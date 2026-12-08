"""Durable outbox: retries preserve the same remote document ID."""

import csv
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone


class Store:
    def __init__(self, path):
        self.path = path
        with self.connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS submissions (
                    id TEXT PRIMARY KEY, payload TEXT NOT NULL,
                    created TEXT NOT NULL, synced INTEGER NOT NULL DEFAULT 0
                )
            """)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=10)
        try:
            with conn:
                yield conn
        finally:
            # sqlite3.Connection.__exit__ commits/rolls back; it does NOT close.
            # Closing explicitly is essential to release database files on Windows.
            conn.close()

    def enqueue(self, payload):
        submission_id = uuid.uuid4().hex
        payload = dict(payload, submission_id=submission_id, schema_version=2)
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO submissions (id, payload, created) VALUES (?, ?, ?)",
                (submission_id, json.dumps(payload, ensure_ascii=False),
                 datetime.now(timezone.utc).isoformat()),
            )
        return submission_id

    def pending(self):
        with self.connect() as conn:
            return [(key, json.loads(payload)) for key, payload in conn.execute(
                "SELECT id, payload FROM submissions WHERE synced=0 ORDER BY created"
            )]

    def mark_synced(self, submission_id):
        with self.connect() as conn:
            conn.execute("UPDATE submissions SET synced=1 WHERE id=?", (submission_id,))

    def rows(self):
        with self.connect() as conn:
            return [dict(json.loads(payload), sync_status="enviado" if synced else "pendiente")
                    for payload, synced in conn.execute(
                        "SELECT payload, synced FROM submissions ORDER BY created"
                    )]

    def export_csv(self, path):
        rows = self.rows()
        fields = sorted({key for row in rows for key in row})
        with open(path, "w", encoding="utf-8-sig", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=fields)
            writer.writeheader()
            writer.writerows({k: cell(v) for k, v in row.items()} for row in rows)


def cell(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    # Keep user-entered text from being interpreted as spreadsheet formulas.
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value
