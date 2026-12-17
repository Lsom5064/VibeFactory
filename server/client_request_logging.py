"""Durable receipt of host-side network failure logs; never replay operations."""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI

try:
    from .api_models import ClientRequestFailuresRequest
except ImportError:
    from api_models import ClientRequestFailuresRequest


SECRET_FIELDS = {
    "apikey", "password", "keystorepassword", "keypassword", "storepassword",
    "authorization", "cookie", "setcookie", "xadmintoken", "admintoken",
    "accesstoken", "refreshtoken", "clientsecret", "secretkey", "privatekey",
    "credentialvalue", "authtoken", "idtoken",
}


def is_secret_field(key: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]", "", key.lower())
    return normalized in SECRET_FIELDS or normalized.endswith(("apikey", "password", "clientsecret"))


def redact_credentials(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: "[REDACTED]" if is_secret_field(key) else redact_credentials(item)
                for key, item in value.items()}
    if isinstance(value, list):
        return [redact_credentials(item) for item in value]
    return value


def initialize_client_request_logging(connection: sqlite3.Connection) -> None:
    connection.execute("""
        CREATE TABLE IF NOT EXISTS client_request_failures (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            task_id TEXT,
            request_json TEXT NOT NULL,
            received_at TEXT NOT NULL,
            UNIQUE(device_id, request_id)
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_client_request_failures_task
        ON client_request_failures(task_id, sequence)
    """)
    for operation in ("UPDATE", "DELETE"):
        connection.execute(f"""
            CREATE TRIGGER IF NOT EXISTS client_request_failures_no_{operation.lower()}
            BEFORE {operation} ON client_request_failures
            BEGIN SELECT RAISE(ABORT, 'client request failures are append-only'); END
        """)


def register_client_request_logging_routes(app: FastAPI) -> None:
    @app.post("/client/request-failures")
    def receive_request_failures(request: ClientRequestFailuresRequest) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        accepted: list[str] = []
        with app.state.db.connect() as connection:
            for failure in request.failures:
                payload = failure.model_dump(mode="json")
                payload["query"] = [
                    [key, "[REDACTED]" if is_secret_field(key) else value]
                    for key, value in failure.query
                ]
                if failure.request_body is not None:
                    try:
                        body = json.loads(failure.request_body)
                    except (ValueError, TypeError):
                        # Host API bodies are JSON. Do not persist an uninspectable credential body.
                        payload["request_body"] = "[NON_JSON_BODY_OMITTED]"
                    else:
                        payload["request_body"] = json.dumps(redact_credentials(body), ensure_ascii=False)
                connection.execute("""
                    INSERT INTO client_request_failures (
                        device_id, request_id, task_id, request_json, received_at
                    ) VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(device_id, request_id) DO NOTHING
                """, (request.device_id, str(failure.request_id), failure.task_id,
                      json.dumps(payload, ensure_ascii=False), now))
                accepted.append(str(failure.request_id))
            connection.commit()
        return {"accepted_request_ids": accepted}
