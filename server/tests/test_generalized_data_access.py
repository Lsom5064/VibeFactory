import unittest
from unittest.mock import patch

from server.prebuild_requirements import (
    INTEGRATION_CATALOG, PUBLIC_DATA_ACCESS_POLICY, client_build_environment_for_requirements,
    missing_blocking_requirements, resolve_prebuild_requirements,
)
from server.server import (
    build_initial_prompt_review_decision, build_intent_decision, decide_intent,
    load_settings, render_prompt_md, render_task_agents_md,
)


def web_requirement(**changes):
    return {
        "id": "public_catalog", "provider_id": "", "title": "공개 자료 조회", "type": "data_source",
        "resolution": "implementation", "capability": "public_web", "access_method": "public_web",
        "execution_location": "android_app", "source_urls": ["https://example.org/catalog"],
        "implementation_plan": "공개 HTML의 실제 응답을 확인하고 표를 추출해 보여준다. 실패 시 자료를 불러오지 못했음을 표시한다.",
        **changes,
    }


class GeneralizedDataAccessTests(unittest.TestCase):
    def test_keywords_without_semantic_requirements_never_choose_a_provider(self):
        for prompt in ("날씨 앱", "실시간 날씨", "Stripe 결제", "주변 카페", "OpenAI 연결 없이 메모 저장"):
            self.assertEqual([], resolve_prebuild_requirements(prompt, environment={}))

    def test_different_provider_is_never_replaced_by_category_default(self):
        for category, provider in (("weather", "weatherapi"), ("payments", "stripe"),
                                   ("email_delivery", "aws_ses"), ("sms_delivery", "solapi")):
            with self.subTest(provider=provider):
                resolved = resolve_prebuild_requirements("지정한 서비스 사용", [{
                    "id": category, "provider_id": provider, "title": provider,
                    "type": "api_key", "resolution": "external_setup",
                }], environment={"OPENWEATHER_API_KEY": "test-value", "TOSS_PAYMENTS_SECRET_KEY": "test-value"})
                self.assertEqual(provider, resolved[0]["provider_id"])
                self.assertEqual(provider, resolved[0]["id"])
                self.assertEqual([], resolved[0]["environment_names"])
                self.assertFalse(resolved[0]["configured"])

    def test_bare_category_id_does_not_select_an_adapter(self):
        for category in ("weather", "payments", "email_delivery", "sms_delivery"):
            requirements = resolve_prebuild_requirements("요청", [{"id": category}], environment={})
            self.assertEqual([], requirements[0]["environment_names"])
            self.assertFalse(requirements[0]["participant_can_register"])

    def test_explicit_installed_provider_and_old_resolved_snapshot_keep_registration(self):
        environment = {"OPENWEATHER_API_KEY": "test-value"}
        current = resolve_prebuild_requirements("제공자 지정", [{"id": "weather", "provider_id": "openweather"}], environment=environment)
        self.assertEqual([], missing_blocking_requirements(current))
        self.assertEqual(environment, client_build_environment_for_requirements(current, environment=environment))
        legacy = dict(current[0])
        legacy.pop("provider_id")
        legacy.pop("client_config_transport")
        restored = resolve_prebuild_requirements("기존 앱", [legacy], environment=environment)
        self.assertEqual("openweather", restored[0]["provider_id"])
        self.assertEqual(environment, client_build_environment_for_requirements(restored, environment=environment))

    def test_each_available_adapter_still_checks_real_server_configuration(self):
        for definition in INTEGRATION_CATALOG:
            provider = definition.provider_id or definition.integration_id
            requirements = resolve_prebuild_requirements("연결", [{
                "id": "feature", "provider_id": provider, "configured": True,
                "supported": True, "resolution": "implementation", "blocking": False,
            }], environment={})
            self.assertTrue(missing_blocking_requirements(requirements))

    def test_public_html_reaches_prompt_review_without_keys_or_backend_approval(self):
        request = "API 키 없이 공개 웹페이지의 표를 읽는 앱"
        original = build_intent_decision(mode="build", task_id="web-flow", existing_task=False,
                                        user_prompt=request, prebuild_requirements=[web_requirement()])
        reviewed = build_initial_prompt_review_decision(original, environment={})
        self.assertEqual("submit_initial_prompt", reviewed.confirmation_action)
        self.assertIn("공개 HTML", reviewed.prepared_prompt)
        self.assertIn("https://example.org/catalog", reviewed.prepared_prompt)
        self.assertIn("public_web", reviewed.prepared_prompt)
        self.assertNotIn("API 키 입력 필요", reviewed.prepared_prompt)
        self.assertEqual({}, client_build_environment_for_requirements(reviewed.prebuild_requirements, environment={}))

    def test_public_web_plan_is_allowed_even_when_feature_id_is_weather(self):
        resolved = resolve_prebuild_requirements("공개 정보", [web_requirement(id="weather")], environment={})
        self.assertEqual([], missing_blocking_requirements(resolved))
        self.assertEqual([], resolved[0]["environment_names"])

    def test_public_web_metadata_tolerates_missing_or_malformed_source_lists(self):
        for value in (None, "https://example.org/catalog", 42, [None, "", 42]):
            with self.subTest(value=value):
                resolved = resolve_prebuild_requirements("공개 정보", [web_requirement(source_urls=value)], environment={})
                self.assertEqual([], resolved[0]["source_urls"])
                self.assertEqual([], missing_blocking_requirements(resolved))

    def test_public_web_snapshot_with_empty_location_remains_app_side_on_recheck(self):
        first = resolve_prebuild_requirements("공개 정보", [web_requirement(execution_location="")], environment={})
        self.assertEqual("android_app", first[0]["execution_location"])
        rechecked = resolve_prebuild_requirements("연결 재확인", first, environment={})
        self.assertEqual([], missing_blocking_requirements(rechecked))

    def test_public_web_does_not_claim_credentials_or_arbitrary_server_jobs(self):
        for change in ({"type": "api_key"}, {"access_method": "authenticated_api"},
                       {"execution_location": "always_on_server"}, {"type": "backend"},
                       {"implementation_plan": ""}):
            with self.subTest(change=change):
                resolved = resolve_prebuild_requirements("수집", [web_requirement(**change)], environment={})
                self.assertTrue(missing_blocking_requirements(resolved))

    def test_missing_spec_fields_do_not_infer_api_or_server_storage_from_keywords(self):
        request = "로그인 없이 로컬 메모를 조회하고 분석하는 앱. 외부 API는 사용하지 않는다."
        decision = build_intent_decision(mode="build", task_id="local-only", existing_task=False,
                                        user_prompt=request, prebuild_requirements=[])
        self.assertEqual("unspecified", decision.storage_mode)
        self.assertEqual([], decision.target_users)
        self.assertFalse(any("실제 서버/API 호출" in text for text in decision.acceptance_criteria))
        self.assertEqual(request, decision.effective_user_prompt)

    def test_llm_decision_is_not_replaced_by_brand_or_negated_restricted_terms(self):
        for request in ("빅스비 연동 없이 메모 앱을 만들어줘", "비공개 API 없이 공개 SDK로 앱을 만들어줘"):
            payload = dict(mode="build", app_name="메모", effective_user_prompt=request,
                           request_scope="new_app", prebuild_requirements=[], secondary_scope_confirmed=False,
                           storage_mode="local", acceptance_criteria=["메모 저장과 조회"], questions=[])
            with patch("server.server.run_spec_clarification_agent", return_value=payload):
                decision = decide_intent(request, "semantic-request", existing_task=False,
                                         settings=load_settings())
            self.assertEqual("build", decision.mode)
            self.assertEqual(request, decision.effective_user_prompt)

    def test_generation_prompt_and_task_agents_share_data_access_contract(self):
        agents = render_task_agents_md("contract-test")
        prompt = render_prompt_md({"task_id": "contract-test", "user_id": "test-user", "device_id": "test-device", "prompt": "공개 HTML의 자료 조회"}, load_settings())
        for text in (agents, prompt):
            self.assertIn(PUBLIC_DATA_ACCESS_POLICY, text)
            self.assertIn("VibeHttpClient.getText", text)
            self.assertNotIn("방 정리 조언 앱", text)
        self.assertIn('"app_llm_enabled": false', agents)
        self.assertIn("기능의 이름만으로 AI/API 사용을 결정하지 않는다", prompt)


if __name__ == "__main__":
    unittest.main()
