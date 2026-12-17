import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from server.api_models import AppLlmConfigRequest, AppLlmRuntimeRequest
from server.server import (
    app_llm_config_with_environment_key, create_app, invoke_app_runtime_model,
    run_openai_structured_agent, utc_now_iso,
)
from server.server_settings import default_codex_command, load_settings


def completed_response(text):
    return httpx.Response(
        200, request=httpx.Request("POST", "https://api.openai.com/v1/responses"),
        json={"status": "completed", "output": [{"type": "message", "content": [
            {"type": "output_text", "text": text},
        ]}], "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}},
    )


class OpenAiModelPolicyTests(unittest.TestCase):
    def test_defaults_and_explicit_model_overrides(self):
        with patch.dict(os.environ, {}, clear=True):
            settings = load_settings()
            self.assertEqual("gpt-6.1-sol", settings.intent_agent_model)
            self.assertEqual("gpt-6-luna", settings.app_runtime_model)
            self.assertIn("--model gpt-6.1-sol", default_codex_command(Path(".")))
            self.assertEqual("gpt-6-luna", AppLlmConfigRequest().model)
        with patch.dict(os.environ, {
            "INTENT_AGENT_MODEL": "gpt-5.4", "APP_RUNTIME_MODEL": "gpt-5.4-mini",
            "CODEX_MODEL": "gpt-6-astra", "INTENT_AGENT_REASONING_EFFORT": "high",
        }, clear=True):
            settings = load_settings()
            self.assertEqual("gpt-5.4", settings.intent_agent_model)
            self.assertEqual("gpt-5.4-mini", settings.app_runtime_model)
            self.assertEqual("high", settings.intent_agent_reasoning_effort)
            self.assertIn("--model gpt-6-astra", settings.codex_command)

    def test_spec_agent_keeps_strict_json_schema_and_image_with_gpt6(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "synthetic-key"}):
            settings = replace(load_settings(), intent_agent_model="gpt-6.1-sol")
            content = [{"type": "input_text", "text": "명세"},
                       {"type": "input_image", "image_url": "data:image/png;base64,synthetic"}]
            schema = {"type": "object", "additionalProperties": False,
                      "properties": {"mode": {"type": "string"}}, "required": ["mode"]}
            with patch("httpx.AsyncClient.post", return_value=completed_response('{"mode":"build"}')) as post:
                result = run_openai_structured_agent(
                    settings, schema=schema, schema_name="test_spec",
                    instructions="명세를 정리하세요", user_content=content,
                )
            payload = post.call_args.kwargs["json"]
            self.assertEqual({"effort": "low"}, payload["reasoning"])
            self.assertNotIn("temperature", payload)
            self.assertEqual(schema, payload["text"]["format"]["schema"])
            self.assertTrue(payload["text"]["format"]["strict"])
            self.assertEqual(content, payload["input"][0]["content"])
            self.assertEqual("build", result["mode"])

    def test_runtime_reasoning_models_preserve_json_context_images_and_usage(self):
        for model in ["gpt-6-luna", "gpt-6.1-sol", "gpt-6-astra", "gpt-6-luna-2026-01-01"]:
            with self.subTest(model=model):
                config = {"provider": "openai", "model": model, "api_key": "synthetic-key",
                          "temperature": 0.4, "reasoning_effort": "high", "system_prompt": "JSON만 반환"}
                request = AppLlmRuntimeRequest(package_name="kr.ac.synthetic", user_message="분석",
                                              context="기존 맥락", image_base64="synthetic",
                                              image_mime_type="image/png")
                with patch("httpx.Client.post", return_value=completed_response('{"answer":"완료"}')) as post:
                    result = invoke_app_runtime_model(config, request)
                payload = post.call_args.kwargs["json"]
                self.assertEqual({"effort": "high"}, payload["reasoning"])
                self.assertNotIn("temperature", payload)
                self.assertNotIn("max_output_tokens", payload)
                self.assertIn("기존 맥락", payload["input"][0]["content"][0]["text"])
                self.assertEqual("input_image", payload["input"][0]["content"][1]["type"])
                self.assertIn("JSON만 반환", payload["instructions"])
                self.assertEqual({"answer": "완료"}, json.loads(result["message"]))
                self.assertEqual(15, result["usage"]["total_tokens"])

    def test_previously_configured_older_models_keep_sampling_behavior(self):
        for model in ["gpt-5.4-mini", "gpt-4.1"]:
            with self.subTest(model=model), patch("httpx.Client.post", return_value=completed_response("완료")) as post:
                invoke_app_runtime_model(
                    {"provider": "openai", "model": model, "api_key": "synthetic-key", "temperature": 0.0},
                    AppLlmRuntimeRequest(package_name="kr.ac.synthetic", user_message="분석"),
                )
                payload = post.call_args.kwargs["json"]
                self.assertEqual(0.0, payload["temperature"])
                self.assertNotIn("reasoning", payload)

    def test_runtime_effort_is_resolved_without_persisting_environment_key(self):
        settings = replace(load_settings(), app_runtime_reasoning_effort="high", app_runtime_api_key="synthetic-key")
        original = {"model": "gpt-6-luna", "api_key": ""}
        effective = app_llm_config_with_environment_key(original, settings)
        self.assertEqual("high", effective["reasoning_effort"])
        self.assertEqual("synthetic-key", effective["api_key"])
        self.assertEqual({"model": "gpt-6-luna", "api_key": ""}, original)

    def test_global_defaults_update_leaves_existing_task_config_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.dict(os.environ, {
                "DB_PATH": str(root / "tasks.db"), "APP_DATA_DB_PATH": str(root / "data.db"),
                "WORKSPACES_ROOT": str(root / "workspaces"), "BUILD_CACHE_ROOT": str(root / "cache"),
                "MOCK_CODEX": "1", "INTENT_AGENT_ENABLED": "0", "ADMIN_API_TOKEN": "",
            }):
                app = create_app()
                with TestClient(app) as client:
                    db = app.state.db
                    now = utc_now_iso()
                    db.create_task({"task_id": "synthetic", "user_id": "u", "device_id": "d",
                                    "prompt": "test", "status": "Success", "message": "ready",
                                    "created_at": now, "updated_at": now})
                    old = {"provider": "openai", "model": "gpt-6-astra", "enabled": False,
                           "api_key": "participant-synthetic-key", "system_prompt": "앱 전용 프롬프트",
                           "daily_request_limit": 7, "daily_token_limit": 1000}
                    db.upsert_app_llm_config("synthetic", old)
                    before = db.get_app_llm_config("synthetic")
                    response = client.post("/admin/app-llm-defaults", json={
                        "model": "gpt-6-luna", "apply_to_existing_tasks": False,
                    })
                    self.assertEqual(200, response.status_code)
                    self.assertEqual(0, response.json()["updated_task_count"])
                    self.assertEqual(before, db.get_app_llm_config("synthetic"))


if __name__ == "__main__":
    unittest.main()
