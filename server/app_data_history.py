"""Append-only snapshots committed with generated-app record mutations."""
from __future__ import annotations

import json
import sqlite3
from typing import Any


def initialize_app_data_history(connection: sqlite3.Connection) -> None:
    connection.execute("""
        CREATE TABLE IF NOT EXISTS app_data_record_history (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id TEXT NOT NULL,
            task_id TEXT NOT NULL,
            package_name TEXT NOT NULL,
            collection TEXT NOT NULL,
            operation TEXT NOT NULL CHECK(operation IN ('create', 'update', 'delete')),
            before_json TEXT,
            after_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_app_data_history_record
        ON app_data_record_history(task_id, collection, record_id, sequence)
    """)
    for operation in ("UPDATE", "DELETE"):
        connection.execute(f"""
            CREATE TRIGGER IF NOT EXISTS app_data_history_no_{operation.lower()}
            BEFORE {operation} ON app_data_record_history
            BEGIN SELECT RAISE(ABORT, 'app data history is append-only'); END
        """)


def append_app_data_history(
    connection: sqlite3.Connection,
    operation: str,
    before: dict[str, Any] | None,
    after: dict[str, Any],
) -> None:
    connection.execute("""
        INSERT INTO app_data_record_history (
            record_id, task_id, package_name, collection, operation,
            before_json, after_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        after["record_id"], after["task_id"], after["package_name"], after["collection"],
        operation, json.dumps(before, ensure_ascii=False) if before is not None else None,
        json.dumps(after, ensure_ascii=False), after["updated_at"],
    ))
