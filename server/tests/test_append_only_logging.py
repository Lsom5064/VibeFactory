import json
import sqlite3
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from server.server import AppDataDatabase, Database, create_app


class AppDataHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.db = AppDataDatabase(Path(self.temporary.name) / "data.db")
        self.db.init_db()
        self.scope = dict(task_id="task", package_name="test.package", collection="notes")

    def create(self, data=None):
        return self.db.create_record(**self.scope, owner_id="device-one", data=data or {"text": "이전 내용"})

    def history(self):
        with self.db.connect() as connection:
            return [dict(row) for row in connection.execute("SELECT * FROM app_data_record_history ORDER BY sequence")]

    def test_create_merge_replace_delete_preserve_every_snapshot(self):
        original = self.create({"text": "긴 내용" * 10000, "unchanged": 1})
        first = self.db.update_record(**self.scope, record_id=original["record_id"], owner_id="",
                                      data={"text": "수정"}, replace=False)
        second = self.db.update_record(**self.scope, record_id=original["record_id"], owner_id="device-two",
                                       data={"new": 2}, replace=True)
        self.assertTrue(self.db.delete_record(**self.scope, record_id=original["record_id"]))
        deleted = self.db.get_record(**self.scope, record_id=original["record_id"], include_deleted=True)
        history = self.history()
        self.assertEqual(["create", "update", "update", "delete"], [row["operation"] for row in history])
        self.assertIsNone(history[0]["before_json"])
        for index, snapshot in enumerate((original, first, second, deleted)):
            self.assertEqual(snapshot, json.loads(history[index]["after_json"]))
            if index:
                self.assertEqual(history[index - 1]["after_json"], history[index]["before_json"])
        self.assertEqual(1, first["data"]["unchanged"])
        self.assertEqual("device-one", first["owner_id"])
        self.assertEqual("device-two", second["owner_id"])
        self.assertIsNone(self.db.get_record(**self.scope, record_id=original["record_id"]))

    def test_missing_and_already_deleted_do_not_add_history(self):
        record = self.create()
        wrong_scope = {**self.scope, "task_id": "another-task"}
        self.assertIsNone(self.db.update_record(**wrong_scope, record_id=record["record_id"], owner_id="",
                                               data={}, replace=False))
        self.assertFalse(self.db.delete_record(**wrong_scope, record_id=record["record_id"]))
        self.assertFalse(self.db.delete_record(**self.scope, record_id="missing"))
        self.assertTrue(self.db.delete_record(**self.scope, record_id=record["record_id"]))
        self.assertFalse(self.db.delete_record(**self.scope, record_id=record["record_id"]))
        self.assertEqual(2, len(self.history()))

    def test_history_failure_rolls_back_create_update_and_delete(self):
        record = self.create()
        with patch("server.server.append_app_data_history", side_effect=sqlite3.OperationalError("disk full")):
            for mutation in (
                lambda: self.create({"other": 1}),
                lambda: self.db.update_record(**self.scope, record_id=record["record_id"], owner_id="",
                                             data={"text": "should roll back"}, replace=False),
                lambda: self.db.delete_record(**self.scope, record_id=record["record_id"]),
            ):
                with self.assertRaises(sqlite3.OperationalError):
                    mutation()
        self.assertEqual(record, self.db.get_record(**self.scope, record_id=record["record_id"]))
        with self.db.connect() as connection:
            self.assertEqual(1, connection.execute("SELECT count(*) FROM app_data_records").fetchone()[0])
        self.assertEqual(1, len(self.history()))

    def test_concurrent_partial_updates_form_one_complete_chain(self):
        record = self.create()
        def update(index):
            return self.db.update_record(**self.scope, record_id=record["record_id"], owner_id="",
                                         data={f"field{index}": index}, replace=False)
        with ThreadPoolExecutor(max_workers=8) as executor:
            list(executor.map(update, range(16)))
        final = self.db.get_record(**self.scope, record_id=record["record_id"])
        for index in range(16):
            self.assertEqual(index, final["data"][f"field{index}"])
        history = self.history()
        self.assertEqual(17, len(history))
        for previous, current in zip(history, history[1:]):
            self.assertEqual(previous["after_json"], current["before_json"])

    def test_reinitialization_keeps_history_and_guards_against_overwrite(self):
        record = self.create()
        self.db.init_db()
        self.assertEqual(record, self.db.get_record(**self.scope, record_id=record["record_id"]))
        self.assertEqual(1, len(self.history()))
        for sql in ("UPDATE app_data_record_history SET operation='delete'", "DELETE FROM app_data_record_history"):
            with self.assertRaises(sqlite3.IntegrityError), self.db.connect() as connection:
                connection.execute(sql)
        self.assertEqual(1, len(self.history()))

    def test_old_record_first_change_captures_existing_value(self):
        with self.db.connect() as connection:
            connection.execute("""INSERT INTO app_data_records VALUES
                               ('old', 'task', 'test.package', 'notes', NULL, '{"text":"legacy"}',
                                '2020-01-01', '2020-01-01', NULL)""")
        self.db.init_db()
        self.db.update_record(**self.scope, record_id="old", owner_id="", data={"text": "new"}, replace=False)
        self.assertEqual("legacy", json.loads(self.history()[0]["before_json"])["data"]["text"])


class ClientRequestFailureTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.db = Database(Path(self.temporary.name) / "tasks.db")
        self.db.init_db()
        app = create_app()
        app.state.db = self.db
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.failure = dict(
            request_id=str(uuid.uuid4()), started_at="2026-10-05T01:00:00Z", failed_at="2026-10-05T01:00:01Z",
            method="POST", server_base_url="http://localhost:8000", path="/generate", query=[],
            request_body=json.dumps({"prompt": "사용자 전체 명세" * 20000, "attachments": [{"base64": "YWJj" * 10000}]}),
            error_class="java.net.ConnectException", failure_phase="request", delivery_state="unknown",
        )

    def post(self, failures=None):
        return self.client.post("/client/request-failures", json={"device_id": "synthetic-device",
                                                                 "failures": failures or [self.failure]})

    def rows(self):
        with self.db.connect() as connection:
            return [dict(row) for row in connection.execute("SELECT * FROM client_request_failures ORDER BY sequence")]

    def test_failed_initial_request_is_saved_without_creating_task(self):
        response = self.post()
        self.assertEqual(200, response.status_code)
        self.assertEqual([self.failure["request_id"]], response.json()["accepted_request_ids"])
        payload = json.loads(self.rows()[0]["request_json"])
        self.assertEqual(json.loads(self.failure["request_body"]), json.loads(payload["request_body"]))
        with self.db.connect() as connection:
            self.assertEqual(0, connection.execute("SELECT count(*) FROM tasks").fetchone()[0])

    def test_duplicate_upload_acknowledges_but_never_updates_history(self):
        self.assertEqual(200, self.post().status_code)
        original = self.rows()[0]
        self.failure["request_body"] = '{"prompt":"different"}'
        self.assertEqual(200, self.post().status_code)
        self.assertEqual([original], self.rows())
        self.db.init_db()
        self.assertEqual([original], self.rows())

    def test_credentials_are_redacted_without_changing_chat_or_images(self):
        self.failure["query"] = [["api_key", "synthetic-secret"], ["layout", "activity_main"]]
        self.failure["request_body"] = json.dumps({"api_key": "synthetic-secret", "nested": {"clientSecret": "secret"},
            "prompt": "participant key chat preserved", "annotation_xml": "<annotation/>", "total_tokens": 34})
        self.assertEqual(200, self.post().status_code)
        payload = json.loads(self.rows()[0]["request_json"])
        body = json.loads(payload["request_body"])
        self.assertEqual("[REDACTED]", body["api_key"])
        self.assertEqual("[REDACTED]", body["nested"]["clientSecret"])
        self.assertEqual("participant key chat preserved", body["prompt"])
        self.assertEqual(34, body["total_tokens"])
        self.assertEqual(["api_key", "[REDACTED]"], payload["query"][0])

    def test_invalid_batch_is_rejected_before_any_row_is_written(self):
        invalid = {**self.failure, "request_id": "not-a-uuid"}
        self.assertEqual(422, self.post([self.failure, invalid]).status_code)
        self.assertEqual([], self.rows())
        self.assertEqual(422, self.post([self.failure] * 21).status_code)

    def test_mid_batch_database_failure_rolls_back_all_rows(self):
        with self.db.connect() as connection:
            connection.execute("""CREATE TRIGGER synthetic_failure BEFORE INSERT ON client_request_failures
                               WHEN NEW.task_id='reject' BEGIN SELECT RAISE(ABORT, 'reject'); END""")
        other = {**self.failure, "request_id": str(uuid.uuid4()), "task_id": "reject"}
        with self.assertRaises(sqlite3.IntegrityError):
            self.post([self.failure, other])
        self.assertEqual([], self.rows())

    def test_failure_logs_cannot_be_updated_or_deleted(self):
        self.post()
        for sql in ("UPDATE client_request_failures SET task_id='changed'", "DELETE FROM client_request_failures"):
            with self.assertRaises(sqlite3.IntegrityError), self.db.connect() as connection:
                connection.execute(sql)
        self.assertEqual(1, len(self.rows()))
