import json
import os
import shlex
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from server.followup_process import run_followup_process
from server.server import (
    AppDataDatabase, CodexTaskRunner, Database, build_task_conversation_state,
    create_app, load_settings, run_codex_existing_task_followup_decision, utc_now_iso,
)


class FollowupProcessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.registered = []
        self.removed = []

    def tearDown(self):
        self.temp.cleanup()

    def run_process(self, code, **options):
        return run_followup_process(
            [sys.executable, "-c", code], cwd=self.root, env=dict(os.environ),
            stdout_path=self.root / "out.log", stderr_path=self.root / "err.log",
            timeout_seconds=options.pop("timeout_seconds", 3),
            register=self.registered.append, unregister=self.removed.append, **options,
        )

    def launcher(self, *, exit_early=False):
        # The child is ready before the launcher exits or starts its long wait.
        child = "from pathlib import Path; import time; Path('ready').touch(); time.sleep(0.8); Path('late').touch()"
        return (
            "import subprocess, sys, time\nfrom pathlib import Path\n"
            f"subprocess.Popen([sys.executable, '-c', {child!r}])\n"
            "while not Path('ready').exists(): time.sleep(0.01)\n"
            + ("sys.exit(0)\n" if exit_early else "time.sleep(10)\n")
        )

    def assert_no_late_result(self):
        self.assertTrue((self.root / "ready").exists())
        time.sleep(0.9)
        self.assertFalse((self.root / "late").exists())
        self.assertEqual(self.registered, self.removed)
        self.assertIsNotNone(self.registered[0].poll())

    def test_timeout_stops_launcher_and_its_child(self):
        result = self.run_process(self.launcher(), timeout_seconds=0.4)
        self.assertTrue(result.timed_out)
        self.assert_no_late_result()

    def test_cancel_stops_child_before_it_can_write_a_result(self):
        result = self.run_process(self.launcher(), is_cancelled=lambda: (self.root / "ready").exists())
        self.assertTrue(result.cancelled)
        self.assert_no_late_result()

    def test_cleanup_includes_children_of_an_already_exited_launcher(self):
        result = self.run_process(self.launcher(exit_early=True))
        self.assertEqual(0, result.exit_code)
        self.assert_no_late_result()

    def test_slow_notice_is_sent_once_and_success_logs_are_preserved(self):
        notices = []
        result = self.run_process("import time; time.sleep(0.55); print('complete')",
                                  slow_notice_seconds=0.05, on_slow=lambda: notices.append(True))
        self.assertEqual(0, result.exit_code)
        self.assertEqual([True], notices)
        self.assertEqual("complete\n", (self.root / "out.log").read_text())
        self.assertEqual(self.registered, self.removed)


class FollowupApiReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspaces" / "test-task"
        self.project = self.workspace / "revisions" / "rev_0001" / "project"
        self.project.mkdir(parents=True)
        self.apk = self.project / "artifact.apk"
        self.apk.write_bytes(b"previous-success")
        self.db = Database(self.root / "tasks.db")
        self.db.init_db()
        app_data = AppDataDatabase(self.root / "app_data.db")
        app_data.init_db()
        self.task_id = "test-task"
        now = utc_now_iso()
        self.db.create_task({
            "task_id": self.task_id, "user_id": "device_test", "device_id": "test",
            "prompt": "일정 앱을 만들어줘", "status": "Success", "message": "앱이 완성됐어요.",
            "workspace_path": str(self.workspace), "project_path": str(self.project),
            "apk_path": str(self.apk), "apk_url": "http://testserver/download/test-task",
            "app_name": "일정", "package_name": "kr.example.test",
            "created_at": now, "updated_at": now,
        })
        self.settings = replace(load_settings(), db_path=self.root / "tasks.db",
                                app_data_db_path=self.root / "app_data.db",
                                workspaces_root=self.root / "workspaces", build_cache_root=self.root / "tooling",
                                server_base_url="http://testserver", mock_codex=False,
                                intent_agent_enabled=False, codex_existing_task_followup_enabled=True)
        self.runner = CodexTaskRunner(self.settings, self.db)
        self.app = create_app()
        self.app.state.settings = self.settings
        self.app.state.db = self.db
        self.app.state.app_data_db = app_data
        self.app.state.runner = self.runner
        self.client = TestClient(self.app, raise_server_exceptions=False)
        self.request = {"task_id": self.task_id, "device_id": "test", "prompt": "위로 스와이프하면 새로고침하도록 바꿔줘"}

    def tearDown(self):
        self.runner.terminate_active_processes()
        self.client.close()
        self.temp.cleanup()

    def use_command(self, code, timeout=3):
        script = self.root / "analysis.py"
        script.write_text(
            "import json, re, sys, time\nfrom pathlib import Path\n"
            "result = Path(re.search(r'\.codex_result/followup_decision_[a-f0-9]+\.json', sys.argv[-1]).group())\n"
            + code,
        )
        self.settings = replace(self.settings, codex_command=shlex.join([sys.executable, str(script), "{prompt}"]),
                                codex_followup_decision_timeout_seconds=timeout)
        self.app.state.settings = self.settings
        self.runner.settings = self.settings

    def assert_previous_artifact_preserved(self):
        task = self.db.get_task(self.task_id)
        self.assertEqual(str(self.project), task["project_path"])
        self.assertEqual(str(self.apk), task["apk_path"])
        self.assertEqual(b"previous-success", self.apk.read_bytes())
        self.assertTrue(self.runner.queue.empty())

    def test_analysis_timeout_is_terminal_retryable_and_preserves_request_and_apk(self):
        self.use_command("time.sleep(10)\n", timeout=0.2)
        response = self.client.post("/generate", json=self.request)
        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual("Failed", response.json()["status"])
        status = self.client.get(f"/status/{self.task_id}?device_id=test").json()
        self.assertTrue(status["retry_allowed"])
        self.assertFalse(status["cancel_allowed"])
        self.assertFalse(status["requires_user_input"])
        self.assertEqual(["retry"], status["allowed_next_actions"])
        users = [e for e in self.db.list_events(self.task_id) if e["event_type"] == "user_message"]
        self.assertEqual(self.request["prompt"], users[-1]["message_text"])
        self.assert_previous_artifact_preserved()
        self.assertEqual({}, self.runner.active_task_processes)

    def test_timeout_rejects_even_a_valid_partial_result_file(self):
        self.use_command("result.write_text(json.dumps({'mode': 'build', 'effective_user_prompt': '수정'})); time.sleep(10)\n", timeout=0.3)
        task = self.db.get_task(self.task_id)
        result = run_codex_existing_task_followup_decision(
            self.settings, self.db, task, prompt=self.request["prompt"],
            previous_conversation_state=build_task_conversation_state(task), runner=self.runner,
        )
        self.assertIsNone(result)
        failure = [e for e in self.db.list_events(self.task_id) if e["event_type"] == "codex_followup_decision_failed"][-1]
        payload = json.loads(failure["payload_json"])
        self.assertTrue(payload["timed_out"])
        self.assertTrue(payload["result_file_exists"])

    def test_nonzero_exit_and_malformed_result_cannot_start_a_build(self):
        for code in (
            "result.write_text(json.dumps({'mode': 'build'})); sys.exit(1)\n",
            "result.write_text('{broken json')\n",
        ):
            with self.subTest(code=code):
                self.use_command(code)
                response = self.client.post("/generate", json=self.request)
                self.assertEqual("Failed", response.json()["status"])
                self.assert_previous_artifact_preserved()

    def test_cancel_terminates_analysis_and_subsequent_request_can_succeed(self):
        self.use_command("Path('ready').touch(); time.sleep(1); result.write_text(json.dumps({'mode':'build'}))\n")
        with ThreadPoolExecutor() as executor:
            pending = executor.submit(self.client.post, "/generate", json=self.request)
            deadline = time.monotonic() + 3
            while not (self.workspace / "ready").exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue((self.workspace / "ready").exists())
            before = self.client.get(f"/status/{self.task_id}?device_id=test").json()
            self.assertEqual("Reviewing", before["status"])
            self.assertTrue(before["cancel_allowed"])
            cancelled = self.client.post(f"/tasks/{self.task_id}/cancel?device_id=test")
            self.assertEqual("Cancelled", cancelled.json()["status"])
            self.assertEqual("Cancelled", pending.result(timeout=3).json()["status"])
        time.sleep(1.1)
        self.assertEqual([], list((self.workspace / ".codex_result").glob("followup_decision_*.json")))
        self.assertEqual({}, self.runner.active_task_processes)
        self.assert_previous_artifact_preserved()
        self.use_command("result.write_text(json.dumps({'mode':'answer_question','assistant_reply':'일정을 저장하는 앱이에요.'}))\n")
        next_response = self.client.post("/generate", json={**self.request, "prompt": "어떤 앱이야?"})
        self.assertEqual("Success", next_response.json()["status"])
        self.assert_previous_artifact_preserved()

    def test_duplicate_request_is_rejected_without_overwriting_cancelled_state(self):
        started, finish = threading.Event(), threading.Event()

        def late_decision(*args, **kwargs):
            started.set()
            self.assertTrue(finish.wait(3))
            return {"mode": "build", "effective_user_prompt": "수정", "questions": [], "prebuild_requirements": []}

        # Existing clarification flags must not suppress polling during analysis.
        self.db.update_task(self.task_id, codex_result_json=json.dumps({
            "requires_user_input": True, "pending_decision_reason": "clarification",
            "conversation_state": {"awaiting_confirmation": True, "requires_user_input": True},
        }))
        with patch("server.server.run_codex_existing_task_followup_decision", side_effect=late_decision), ThreadPoolExecutor() as executor:
            pending = executor.submit(self.client.post, "/generate", json=self.request)
            try:
                self.assertTrue(started.wait(3))
                active = self.client.get(f"/status/{self.task_id}?device_id=test").json()
                self.assertEqual("Reviewing", active["status"])
                self.assertFalse(active["requires_user_input"])
                self.assertFalse(active["requires_confirmation"])
                duplicate = self.client.post("/generate", json=self.request)
                self.assertEqual(409, duplicate.status_code)
                self.client.post(f"/tasks/{self.task_id}/cancel?device_id=test")
            finally:
                finish.set()
            self.assertEqual("Cancelled", pending.result(timeout=3).json()["status"])
        self.assertEqual("Cancelled", self.db.get_task(self.task_id)["status"])
        self.assert_previous_artifact_preserved()

    def test_unexpected_exception_does_not_leave_reviewing_state(self):
        with patch("server.server.run_codex_existing_task_followup_decision", side_effect=RuntimeError("test")):
            response = self.client.post("/generate", json=self.request)
        self.assertEqual(500, response.status_code)
        status = self.client.get(f"/status/{self.task_id}?device_id=test").json()
        self.assertEqual("Failed", status["status"])
        self.assertTrue(status["retry_allowed"])
        self.assertFalse(status["requires_user_input"])
        self.assert_previous_artifact_preserved()

    def test_rejected_request_cannot_fail_an_analysis_owned_by_another_request(self):
        self.db.update_task(self.task_id, status="Reviewing", message="검토 중")
        response = self.client.post("/generate", json=self.request)
        self.assertEqual(409, response.status_code)
        self.assertEqual("Reviewing", self.db.get_task(self.task_id)["status"])

    def test_old_response_cannot_overwrite_another_review_with_same_status(self):
        def superseded_decision(*args, **kwargs):
            self.db.update_task(self.task_id, status="Reviewing", message="새 요청 검토 중",
                                codex_result_json=json.dumps({"followup_request_id": "new-request"}))
            return {"mode": "build", "effective_user_prompt": "이전 수정", "prebuild_requirements": []}

        with patch("server.server.run_codex_existing_task_followup_decision", side_effect=superseded_decision):
            response = self.client.post("/generate", json=self.request)
        self.assertEqual("Reviewing", response.json()["status"])
        task = self.db.get_task(self.task_id)
        self.assertEqual("새 요청 검토 중", task["message"])
        self.assertEqual("new-request", json.loads(task["codex_result_json"])["followup_request_id"])
        self.assert_previous_artifact_preserved()

    def test_followup_timeout_is_bounded_to_fit_generation_http_budget(self):
        for value, expected in (("", 180), ("15", 15), ("9999", 180)):
            with self.subTest(value=value), patch.dict(os.environ, {"CODEX_FOLLOWUP_DECISION_TIMEOUT_SECONDS": value or "180"}):
                self.assertEqual(expected, load_settings().codex_followup_decision_timeout_seconds)


if __name__ == "__main__":
    unittest.main()
