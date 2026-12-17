import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from server.server import (
    app_llm_config_with_environment_key, build_initial_prompt_review_decision,
    build_intent_decision, build_prebuild_requirements_review_decision,
    create_app, merged_task_integration_environment,
)
from server.server_settings import load_settings

QUESTION = "AI 분석에 사용할 OpenAI API 키를 발급해 이 채팅에 등록할 수 있나요?"

def waiting_for_key(extra_questions=()):
    return build_intent_decision(
        mode="ask_confirmation", task_id="ai-task", existing_task=False,
        user_prompt="AI로 입력을 분석하는 앱", effective_user_prompt="입력 분석과 힌트를 제공하는 앱",
        request_scope="new_app", suggested_app_name="분석 도우미", secondary_scope_confirmed=True,
        questions=[QUESTION, *extra_questions],
        prebuild_requirements=[{
            "id": "openai_api_key", "provider_id": "openai", "type": "server_api_key",
            "resolution": "external_setup", "question": QUESTION,
        }],
    )

class ServerManagedOpenAITests(unittest.TestCase):
    def test_already_configured_key_question_does_not_interrupt_prompt_review(self):
        result = build_initial_prompt_review_decision(waiting_for_key(), environment={"OPENAI_API_KEY": "server-secret"})
        self.assertEqual("submit_initial_prompt", result.confirmation_action)
        self.assertEqual([], result.questions)
        self.assertNotIn(QUESTION, result.prepared_prompt)
        self.assertNotIn("server-secret", result.prepared_prompt)
        self.assertTrue(result.prebuild_requirements[0]["configured"])

    def test_removing_key_question_preserves_actual_user_choices(self):
        question = "힌트를 한 번에 보여줄까요, 단계별로 보여줄까요?"
        result = build_initial_prompt_review_decision(waiting_for_key([question]), environment={"APP_RUNTIME_OPENAI_API_KEY": "server-secret"})
        self.assertEqual("ask_confirmation", result.mode)
        self.assertEqual([question], result.questions)
        self.assertNotIn(QUESTION, result.message)

    def test_missing_server_key_reports_server_failure_without_participant_registration(self):
        result = build_initial_prompt_review_decision(waiting_for_key(), environment={})
        self.assertEqual("Failed", result.status)
        self.assertEqual([], result.questions)
        self.assertEqual("", result.confirmation_action)
        self.assertIn("서버 설정 확인", result.message)

    def test_code_aware_followup_uses_the_same_authoritative_key_state(self):
        result = build_prebuild_requirements_review_decision(
            replace(waiting_for_key(), request_scope="existing_app_modification"),
            environment={"APP_RUNTIME_OPENAI_API_KEY": "server-secret"},
        )
        self.assertEqual("build", result.mode)
        self.assertEqual([], result.questions)

    def test_task_key_never_overrides_or_supplies_server_openai_key(self):
        db = Mock()
        db.task_integration_environment.return_value = {"APP_RUNTIME_OPENAI_API_KEY": "old-task-secret", "OPENWEATHER_API_KEY": "weather-secret"}
        for base in ({}, {"OPENAI_API_KEY": "server-secret"}):
            result = merged_task_integration_environment(db, "task", base_environment=base)
            self.assertEqual(base.get("OPENAI_API_KEY"), result.get("APP_RUNTIME_OPENAI_API_KEY"))
            self.assertEqual("weather-secret", result["OPENWEATHER_API_KEY"])

    def test_runtime_ignores_both_legacy_configuration_and_task_keys(self):
        settings = replace(load_settings(), app_runtime_api_key="server-secret")
        result = app_llm_config_with_environment_key({"provider": "openai", "api_key": "old-config-secret"}, settings, task_api_key="old-task-secret")
        self.assertEqual("server-secret", result["api_key"])
        missing = app_llm_config_with_environment_key({"provider": "openai", "api_key": "old-config-secret"}, replace(settings, app_runtime_api_key=""), task_api_key="old-task-secret")
        self.assertEqual("", missing["api_key"])
        self.assertFalse(missing["enabled"])

    def test_generate_api_reconciles_an_agent_key_question_and_preserves_input(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            environment = {
                "BASE_PROJECT_PATH": str(root / "base"), "WORKSPACES_ROOT": str(root / "workspaces"),
                "DB_PATH": str(root / "tasks.db"), "APP_DATA_DB_PATH": str(root / "data.db"),
                "MOCK_CODEX": "1", "INTENT_AGENT_ENABLED": "1", "OPENAI_API_KEY": "server-test-secret",
            }
            with patch.dict(os.environ, environment, clear=True):
                app = create_app()
                with TestClient(app) as client, patch("server.server.decide_intent", return_value=waiting_for_key()):
                    response = client.post("/generate", json={"device_id": "server-key-test", "prompt": "내 입력을 AI로 분석해줘"})
                self.assertEqual(200, response.status_code, response.text)
                self.assertEqual("submit_initial_prompt", response.json()["confirmation_action"])
                self.assertEqual([], response.json()["questions"])
                self.assertNotIn(QUESTION, response.text)
                self.assertNotIn("server-test-secret", response.text)
                row = app.state.db.get_task(response.json()["task_id"])
                self.assertEqual("내 입력을 AI로 분석해줘", row["prompt"])
                self.assertFalse(row.get("workspace_path"))

if __name__ == "__main__":
    unittest.main()
