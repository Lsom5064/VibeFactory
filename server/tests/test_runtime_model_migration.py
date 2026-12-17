import json
import tempfile
import unittest
from pathlib import Path

from server.runtime_model_migration import migrate_runtime_models
from server.server import Database, utc_now_iso


class RuntimeModelMigrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "tasks.db"
        self.db = Database(self.path)
        self.db.init_db()
        for task_id, model, enabled in [
            ("enabled", "gpt-5.4-mini", True), ("disabled", "gpt-5.4-mini", False),
            ("custom", "gpt-6-astra", True),
        ]:
            now = utc_now_iso()
            self.db.create_task({"task_id": task_id, "user_id": "u", "device_id": "d", "prompt": "test",
                                 "status": "Success", "message": "ready", "created_at": now, "updated_at": now})
            self.db.upsert_app_llm_config(task_id, {
                "model": model, "provider": "openai", "enabled": enabled, "api_key": "synthetic-private-key",
                "system_prompt": "앱별 프롬프트", "daily_request_limit": 7, "daily_token_limit": 1234,
                "base_url": "https://api.openai.com/v1/responses", "temperature": 0.7,
            })

    def migrate(self, apply=False):
        return migrate_runtime_models(self.path, source_model="gpt-5.4-mini", target_model="gpt-6-luna", apply=apply)

    def test_preview_does_not_write(self):
        before = self.db.get_app_llm_config("enabled")
        self.assertEqual(2, self.migrate()["matching_tasks"])
        self.assertEqual(before, self.db.get_app_llm_config("enabled"))
        self.assertIsNone(self.db.get_server_setting("app_llm_defaults"))

    def test_only_model_changes_and_repeat_is_idempotent(self):
        before = {key: self.db.get_app_llm_config(key) for key in ["enabled", "disabled", "custom"]}
        self.db.set_server_setting("app_llm_defaults", {"model": "gpt-5.4-mini", "system_prompt": "기본 프롬프트",
                                                       "daily_request_limit": 11})
        self.assertEqual(2, self.migrate(apply=True)["matching_tasks"])
        for task_id in ["enabled", "disabled"]:
            current = self.db.get_app_llm_config(task_id)
            expected = dict(before[task_id], model="gpt-6-luna", updated_at=current["updated_at"])
            self.assertEqual(expected, current)
            events = self.db.list_events(task_id)
            self.assertEqual(1, len(events))
            self.assertNotIn("synthetic-private-key", json.dumps(events))
        self.assertEqual(before["custom"], self.db.get_app_llm_config("custom"))
        self.assertEqual({"model": "gpt-6-luna", "system_prompt": "기본 프롬프트", "daily_request_limit": 11},
                         self.db.get_server_setting("app_llm_defaults"))
        self.assertEqual(0, self.migrate(apply=True)["matching_tasks"])
        self.assertEqual(1, len(self.db.list_events("enabled")))

    def test_event_failure_rolls_back_model_changes(self):
        before = self.db.get_app_llm_config("enabled")
        with self.db.connect() as connection:
            connection.execute("CREATE TRIGGER reject_migration BEFORE INSERT ON task_events "
                               "BEGIN SELECT RAISE(ABORT,'synthetic audit failure'); END")
            connection.commit()
        with self.assertRaises(Exception):
            self.migrate(apply=True)
        self.assertEqual(before, self.db.get_app_llm_config("enabled"))
        self.assertIsNone(self.db.get_server_setting("app_llm_defaults"))


if __name__ == "__main__":
    unittest.main()
