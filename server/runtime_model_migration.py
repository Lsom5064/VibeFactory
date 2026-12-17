"""Explicit, transactional model-only migration; never runs during server startup."""

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def migrate_runtime_models(
    db_path: Path, *, source_model: str, target_model: str, apply: bool = False,
) -> dict[str, object]:
    if not source_model.strip() or not target_model.strip() or source_model == target_model:
        raise ValueError("Distinct, nonempty source and target models are required.")
    uri = db_path.resolve().as_uri() + ("?mode=rw" if apply else "?mode=ro")
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        if apply:
            connection.execute("BEGIN IMMEDIATE")
        rows = connection.execute(
            "SELECT task_id FROM app_llm_configs WHERE provider=? AND model=?",
            ("openai", source_model),
        ).fetchall()
        stored = connection.execute(
            "SELECT setting_json FROM server_settings WHERE setting_name='app_llm_defaults'",
        ).fetchone()
        defaults = json.loads(stored[0]) if stored else {}
        change_defaults = (
            defaults.get("provider", "openai") == "openai"
            and defaults.get("model", source_model) == source_model
        )
        report = {"source_model": source_model, "target_model": target_model,
                  "matching_tasks": len(rows), "change_defaults": change_defaults, "applied": apply}
        if not apply:
            return report
        try:
            from .server import insert_with_generated_primary_key
        except ImportError:
            from server import insert_with_generated_primary_key  # type: ignore[no-redef]
        now = datetime.now(timezone.utc).isoformat()
        for row in rows:
            connection.execute(
                "UPDATE app_llm_configs SET model=?,updated_at=? WHERE task_id=? AND model=?",
                (target_model, now, row["task_id"], source_model),
            )
            # The event and config change commit together; credentials and app
            # prompts are neither modified nor copied into migration events.
            insert_with_generated_primary_key(
                table_name="task_events", column_name="event_id",
                insert=lambda event_id: connection.execute(
                    "INSERT INTO task_events(event_id,task_id,actor,event_type,message_text,payload_json,created_at) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (event_id, row["task_id"], "system", "app_llm_config_model_migrated",
                     f"App runtime model: {source_model} -> {target_model}",
                     json.dumps({"previous_model": source_model, "model": target_model,
                                 "source": "explicit_model_migration"}), now),
                ),
            )
        if change_defaults:
            defaults["model"] = target_model
            connection.execute(
                "INSERT INTO server_settings(setting_name,setting_json,updated_at) VALUES (?,?,?) "
                "ON CONFLICT(setting_name) DO UPDATE SET setting_json=excluded.setting_json,updated_at=excluded.updated_at",
                ("app_llm_defaults", json.dumps(defaults, ensure_ascii=False), now),
            )
        connection.commit()
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--from-model", required=True)
    parser.add_argument("--to-model", required=True)
    parser.add_argument("--apply", action="store_true", help="Default is a read-only preview.")
    args = parser.parse_args()
    if args.from_model == args.to_model:
        parser.error("Source and target must differ.")
    print(json.dumps(migrate_runtime_models(
        args.db, source_model=args.from_model, target_model=args.to_model, apply=args.apply,
    ), ensure_ascii=False))
