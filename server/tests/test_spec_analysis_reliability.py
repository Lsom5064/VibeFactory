import asyncio
import base64
import io
import json
import os
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from PIL import Image

from server.server import create_app, run_openai_structured_agent, run_spec_clarification_agent, task_workspace_root_for
from server.server_settings import load_settings


SCHEMA = {"type": "object", "required": ["mode"], "properties": {"mode": {"type": "string"}}}


def response(status=200, body=None, headers=None):
    return httpx.Response(status, request=httpx.Request("POST", "https://example.invalid/responses"),
                          json=body, headers=headers)


def completed(result=None):
    return response(body={"status": "completed", "output": [{"type": "message", "content": [
        {"type": "output_text", "text": json.dumps(result or {"mode": "build"}, ensure_ascii=False)},
    ]}], "usage": {"input_tokens": 12, "output_tokens": 7, "total_tokens": 19}})


def specification(**changes):
    return {
        "mode": "build", "request_scope": "new_app", "app_name": "일정 기록",
        "effective_user_prompt": "일정을 입력하고 날짜별로 확인하는 앱을 만든다.",
        "primary_user_flow": "일정을 입력하고 날짜별로 확인한다.", "target_users": ["일정 기록 사용자"],
        "key_screens": ["일정 목록", "일정 입력"], "core_features": ["일정 저장", "날짜별 일정 보기"],
        "secondary_requirements": [], "secondary_scope_confirmed": True, "storage_mode": "local",
        "stored_data": ["일정", "날짜"], "acceptance_criteria": ["저장한 일정이 다시 실행해도 남는다."],
        "prebuild_requirements": [], "use_previous_pending_request": False,
        "requires_existing_task_context": False, "reason": "생성할 수 있는 명세입니다.",
        "questions": [], "assistant_reply": "", **changes,
    }


class StructuredAgentRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"OPENAI_API_KEY": "synthetic-secret", "OPENAI_RESPONSES_URL": "https://example.invalid/responses"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.settings = replace(load_settings(), intent_agent_timeout_seconds=90,
                                intent_agent_total_timeout_seconds=180, intent_agent_max_retries=1)
        self.failures = []

    def run_agent(self, **kwargs):
        return run_openai_structured_agent(self.settings, schema=SCHEMA, schema_name="test_spec",
                                          instructions="명세를 정리한다.", on_failure=self.failures.append, **kwargs)

    def test_timeout_then_success_and_maximum_attempt_count(self):
        with patch("httpx.AsyncClient.post", side_effect=[httpx.ReadTimeout("slow"), completed()]) as post, \
             patch("server.structured_agent_recovery.asyncio.sleep") as sleep:
            result = self.run_agent()
        self.assertEqual("build", result["mode"])
        self.assertEqual(2, post.await_count)
        self.assertEqual("timeout", self.failures[0]["error_kind"])
        self.assertTrue(self.failures[0]["will_retry"])
        self.assertEqual(1, sleep.await_count)
        self.assertEqual(19, result["__agent_meta"]["usage"]["total_tokens"])

    def test_exhausted_timeout_returns_failure_without_unbounded_retry(self):
        with patch("httpx.AsyncClient.post", side_effect=httpx.ReadTimeout("slow")) as post, \
             patch("server.structured_agent_recovery.asyncio.sleep"):
            self.assertIsNone(self.run_agent())
        self.assertEqual(2, post.await_count)
        self.assertFalse(self.failures[-1]["will_retry"])

    def test_transient_statuses_retry_and_configuration_errors_do_not(self):
        for status, code, expected_attempts in [(408, "", 2), (429, "rate_limit_exceeded", 2),
                                               (503, "", 2), (400, "invalid_request_error", 1),
                                               (401, "invalid_api_key", 1), (403, "", 1),
                                               (429, "insufficient_quota", 1)]:
            with self.subTest(status=status, code=code):
                self.failures.clear()
                with patch("httpx.AsyncClient.post", side_effect=[response(status, {"error": {"code": code}}), completed()]) as post, \
                     patch("server.structured_agent_recovery.asyncio.sleep"):
                    result = self.run_agent()
                self.assertEqual(expected_attempts, post.await_count)
                self.assertEqual(expected_attempts == 2, result is not None)
                self.assertEqual(status, self.failures[0]["http_status"])

    def test_retry_after_is_honored_or_deferred_if_it_exceeds_the_budget(self):
        with patch("httpx.AsyncClient.post", side_effect=[response(429, {}, {"retry-after": "4"}), completed()]) as post, \
             patch("server.structured_agent_recovery.asyncio.sleep") as sleep:
            self.assertIsNotNone(self.run_agent())
        self.assertEqual(2, post.await_count)
        sleep.assert_awaited_once_with(4.0)
        self.failures.clear()
        with patch("httpx.AsyncClient.post", return_value=response(429, {}, {"retry-after": "200"})) as post, \
             patch("server.structured_agent_recovery.asyncio.sleep") as sleep:
            self.assertIsNone(self.run_agent())
        self.assertEqual(1, post.await_count)
        sleep.assert_not_awaited()
        self.assertFalse(self.failures[0]["will_retry"])

    def test_shared_deadline_cancels_the_inflight_request(self):
        cancelled = []

        async def slow_post(*args, **kwargs):
            try:
                await asyncio.sleep(1)
                return completed()
            except asyncio.CancelledError:
                cancelled.append(True)
                raise

        started = time.monotonic()
        with patch("httpx.AsyncClient.post", side_effect=slow_post) as post:
            self.assertIsNone(self.run_agent(deadline=started + 0.15))
        self.assertLess(time.monotonic() - started, 0.6)
        self.assertEqual([True], cancelled)
        self.assertEqual(1, post.await_count)
        self.assertFalse(self.failures[-1]["will_retry"])

    def test_invalid_json_and_missing_required_fields_can_recover(self):
        for first in [response(body={"status": "completed", "output": []}), completed({"wrong": "shape"}),
                      response(body={"output_text": "not json"})]:
            with self.subTest(first=first.json()):
                with patch("httpx.AsyncClient.post", side_effect=[first, completed()]), \
                     patch("server.structured_agent_recovery.asyncio.sleep"):
                    self.assertEqual("build", self.run_agent()["mode"])

    def test_error_logging_removes_secrets_but_preserves_long_error_text(self):
        detail = "오류 상세\n" * 5000
        body = {"error": {"message": "synthetic-secret Bearer hidden-value " + detail,
                          "api_key": "other-secret", "code": "invalid_api_key"}}
        with patch("httpx.AsyncClient.post", return_value=response(401, body, {"x-request-id": "req-test"})):
            self.assertIsNone(self.run_agent())
        encoded = json.dumps(self.failures[0], ensure_ascii=False)
        for secret in ["synthetic-secret", "hidden-value", "other-secret"]:
            self.assertNotIn(secret, encoded)
        self.assertIn(detail, self.failures[0]["raw_response"]["error"]["message"])
        self.assertEqual("req-test", self.failures[0]["request_id"])

    def test_missing_key_does_not_send_an_http_request(self):
        self.settings = replace(self.settings, app_runtime_api_key="")
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}), patch("httpx.AsyncClient.post") as post:
            self.assertIsNone(self.run_agent())
        post.assert_not_called()
        self.assertEqual("missing_api_key", self.failures[0]["error_kind"])

    def test_standalone_rewrite_shares_original_deadline(self):
        initial = specification(effective_user_prompt="이전 대화대로 만든다.")
        with patch("server.server.run_openai_structured_agent", side_effect=[initial, specification()]) as agent:
            run_spec_clarification_agent(self.settings, prompt="그렇게 해줘", task_id="synthetic", existing_task=True,
                                         conversation_history=[{"role": "user", "content": "일정 기록 앱을 만든다."}])
        self.assertEqual(2, agent.call_count)
        self.assertEqual(agent.call_args_list[0].kwargs["deadline"], agent.call_args_list[1].kwargs["deadline"])

    def test_defaults_fit_the_host_timeout_and_environment_overrides_are_bounded(self):
        with patch.dict(os.environ, {}, clear=True):
            settings = load_settings()
        self.assertEqual(60, settings.intent_agent_timeout_seconds)
        self.assertEqual(1, settings.intent_agent_max_retries)
        self.assertEqual(110, settings.intent_agent_total_timeout_seconds)
        with patch.dict(os.environ, {"INTENT_AGENT_TIMEOUT_SECONDS": "999", "INTENT_AGENT_MAX_RETRIES": "999",
                                     "INTENT_AGENT_TOTAL_TIMEOUT_SECONDS": "999"}):
            settings = load_settings()
        self.assertEqual(180, settings.intent_agent_timeout_seconds)
        self.assertEqual(2, settings.intent_agent_max_retries)
        self.assertEqual(180, settings.intent_agent_total_timeout_seconds)


class SpecAnalysisApiReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {
            "WORKSPACES_ROOT": str(root / "workspaces"), "BUILD_CACHE_ROOT": str(root / "cache"),
            "DB_PATH": str(root / "tasks.db"), "APP_DATA_DB_PATH": str(root / "data.db"),
            "MOCK_CODEX": "0", "INTENT_AGENT_ENABLED": "1", "OPENAI_API_KEY": "synthetic-secret",
            "OPENAI_RESPONSES_URL": "https://example.invalid/responses",
            "APP_RUNTIME_OPENAI_API_KEY": "", "ADMIN_API_TOKEN": "",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.app = create_app()
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        stream = io.BytesIO()
        Image.new("RGB", (20, 20), "white").save(stream, format="PNG")
        self.request = {"device_id": "synthetic-device", "prompt": "일정을 입력하고 날짜별로 보고 싶어요.",
                        "reference_image_name": "layout.png", "reference_image_base64": base64.b64encode(stream.getvalue()).decode()}

    def test_failure_is_retryable_preserves_input_and_attachment_and_logs_cause(self):
        with patch("httpx.AsyncClient.post", return_value=response(401, {"error": {"code": "invalid_api_key", "message": "synthetic-secret"}})), \
             patch("server.server.build_task_workspace") as workspace, patch.object(self.app.state.runner, "enqueue") as enqueue:
            result = self.client.post("/generate", json=self.request)
        self.assertEqual(200, result.status_code, result.text)
        payload = result.json()
        self.assertEqual("Failed", payload["status"])
        self.assertEqual([], payload["questions"])
        self.assertFalse(payload["requires_user_input"])
        self.assertFalse(payload["requires_confirmation"])
        self.assertNotIn("명세가 조금 더 필요", payload["message"])
        task_id = payload["task_id"]
        task = self.app.state.db.get_task(task_id)
        self.assertEqual(self.request["prompt"], task["prompt"])
        state = json.loads(task["codex_result_json"])["conversation_state"]
        self.assertTrue(state["analysis_failed"])
        self.assertEqual("new_app", state["request_scope"])
        image_path = task_workspace_root_for(self.app.state.settings, task) / state["reference_attachments"][0]["workspace_path"]
        self.assertTrue(image_path.is_file())
        self.assertFalse(task["project_path"])
        workspace.assert_not_called()
        enqueue.assert_not_called()
        status = self.client.get(f"/status/{task_id}?device_id=synthetic-device").json()
        self.assertTrue(status["retry_allowed"])
        usage = self.app.state.db.list_task_usage_records(task_id)
        self.assertEqual("failed", usage[0]["status"])
        self.assertIn("invalid_api_key", usage[0]["payload_json"])
        self.assertNotIn("synthetic-secret", usage[0]["payload_json"])

        with patch("httpx.AsyncClient.post", return_value=completed(specification(request_scope="existing_app_modification"))) as post, \
             patch("server.server.build_task_workspace") as workspace, patch.object(self.app.state.runner, "enqueue") as enqueue:
            retried = self.client.post("/generate", json={"task_id": task_id, "device_id": "synthetic-device", "prompt": "오류를 해결하고 다시 시도해줘"})
        self.assertEqual(200, retried.status_code, retried.text)
        self.assertEqual(task_id, retried.json()["task_id"])
        self.assertEqual("new_app", retried.json()["request_scope"])
        self.assertEqual("submit_initial_prompt", retried.json()["confirmation_action"])
        self.assertFalse(retried.json()["requires_existing_task_context"])
        context = "\n".join(part.get("text", "") for part in post.call_args.kwargs["json"]["input"][0]["content"])
        self.assertIn(self.request["prompt"], context)
        self.assertIn("layout.png", context)
        images = [part for part in post.call_args.kwargs["json"]["input"][0]["content"] if part["type"] == "input_image"]
        self.assertEqual(1, len(images))
        self.assertEqual(image_path.read_bytes(), base64.b64decode(images[0]["image_url"].partition(",")[2]))
        workspace.assert_not_called()
        enqueue.assert_not_called()

    def test_timeout_recovers_to_prompt_review_in_one_user_request(self):
        with patch("httpx.AsyncClient.post", side_effect=[httpx.ReadTimeout("slow"), completed(specification())]) as post, \
             patch("server.structured_agent_recovery.asyncio.sleep"), patch.object(self.app.state.runner, "enqueue") as enqueue:
            result = self.client.post("/generate", json=self.request)
        self.assertEqual(200, result.status_code, result.text)
        self.assertEqual("submit_initial_prompt", result.json()["confirmation_action"])
        self.assertEqual(2, post.await_count)
        self.assertIn("## 핵심 기능", result.json()["prepared_prompt"])
        usage = self.app.state.db.list_task_usage_records(result.json()["task_id"])
        self.assertEqual(["failed", "recorded"], [item["status"] for item in usage])
        enqueue.assert_not_called()


if __name__ == "__main__":
    unittest.main()
