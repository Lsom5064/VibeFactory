import concurrent.futures
import threading
import unittest
import uuid
from unittest.mock import patch

from server.apk_preparation import ApkPreparationProgress
from server.tests import test_host_api_contract as fixtures


class DownloadFeedbackApiTests(unittest.TestCase):
    def setUp(self):
        fixtures.HostApiContractTests.setUp(self)
        original = self.apk.read_bytes()
        self.apk = self.project / "app/build/outputs/apk/release/app-release.apk"
        self.apk.parent.mkdir(parents=True)
        self.apk.write_bytes(original)
        (self.project / "settings.gradle.kts").write_text("// isolated fixture project")
        (self.project / "app/build.gradle.kts").write_text("// isolated fixture app")
        self.db.update_task(self.task_id, apk_path=str(self.apk))
    tearDown = fixtures.HostApiContractTests.tearDown
    query = fixtures.HostApiContractTests.query

    def test_feedback_is_available_while_download_headers_are_blocked(self):
        request_id = str(uuid.uuid4())
        entered, release = threading.Event(), threading.Event()

        def preparing(task, workspace, project, on_progress=None):
            on_progress("startup")
            entered.set()
            if not release.wait(10):
                raise RuntimeError("Test download was not released")
            return self.apk

        with patch.object(self.runner, "prepare_saved_revision_apk", side_effect=preparing):
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(self.client.get,
                    f"/download/{self.task_id}?{self.query()}&download_request_id={request_id}")
                try:
                    self.assertTrue(entered.wait(5))
                    response = self.client.get(
                        f"/tasks/{self.task_id}/apk-download-status?{self.query()}&request_id={request_id}")
                    self.assertEqual(200, response.status_code)
                    self.assertEqual("preparing", response.json()["state"])
                    self.assertEqual("startup", response.json()["stage"])
                    self.assertIn("정상적으로", response.json()["message"])
                    self.assertFalse(future.done())
                    events = self.db.list_events(self.task_id)
                    self.assertTrue(any(e["event_type"] == "apk_download_received" for e in events))
                    self.assertFalse(any(e["event_type"] == "apk_download_requested" for e in events))
                finally:
                    release.set()
                self.assertEqual(self.apk.read_bytes(), future.result(5).content)
        ready = self.client.get(
            f"/tasks/{self.task_id}/apk-download-status?{self.query()}&request_id={request_id}")
        self.assertEqual("ready", ready.json()["state"])
        self.assertEqual("Success", self.db.get_task(self.task_id)["status"])

    def test_status_preserves_task_ownership_and_is_read_only(self):
        request_id = str(uuid.uuid4())
        before = self.db.list_events(self.task_id)
        url = f"/tasks/{self.task_id}/apk-download-status?request_id={request_id}"
        self.assertEqual(404, self.client.get(url).status_code)
        self.assertEqual(404, self.client.get(url+"&device_id=another-device").status_code)
        response = self.client.get(url+"&"+self.query())
        self.assertEqual("unknown", response.json()["state"])
        self.assertEqual(before, self.db.list_events(self.task_id))

    def test_failure_is_reported_without_losing_successful_apk(self):
        request_id = str(uuid.uuid4())
        with patch.object(self.runner, "prepare_saved_revision_apk", side_effect=RuntimeError("test failure")):
            response = self.client.get(f"/download/{self.task_id}?{self.query()}&download_request_id={request_id}")
        self.assertEqual(409, response.status_code)
        status = self.client.get(
            f"/tasks/{self.task_id}/apk-download-status?{self.query()}&request_id={request_id}").json()
        self.assertEqual("failed", status["state"])
        self.assertNotIn("test failure", status["message"])
        self.assertTrue(self.apk.is_file())
        self.assertEqual("Success", self.db.get_task(self.task_id)["status"])


class DownloadProgressIsolationTests(unittest.TestCase):
    def test_requests_and_tasks_do_not_share_progress(self):
        tracker = ApkPreparationProgress()
        first = tracker.begin("task-a", "request-1")
        tracker.advance(first, "startup")
        tracker.begin("task-a", "request-2")
        self.assertEqual("received", tracker.snapshot("task-a", "request-2")["stage"])
        self.assertEqual("unknown", tracker.snapshot("task-b", "request-1")["state"])

    def test_late_completion_cannot_overwrite_retried_request(self):
        tracker = ApkPreparationProgress()
        first = tracker.begin("task", "same-request")
        newer = tracker.begin("task", "same-request")
        tracker.advance(newer, "startup")
        self.assertFalse(tracker.advance(first, "failed"))
        self.assertEqual("startup", tracker.snapshot("task", "same-request")["stage"])

    def test_completed_progress_expires_without_persisting_task_state(self):
        now = [0.0]
        tracker = ApkPreparationProgress(clock=lambda: now[0], retention_seconds=10)
        lease = tracker.begin("task", "request")
        tracker.advance(lease, "ready")
        now[0] = 11
        self.assertEqual("unknown", tracker.snapshot("task", "request")["state"])
