import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from server.prebuild_requirements import (
    INTEGRATION_CATALOG,
    client_build_environment_for_requirements,
    missing_blocking_requirements,
    requirement_snapshot,
    resolve_prebuild_requirements,
)
from server.server import (
    build_initial_prompt_review_decision,
    build_initial_prompt_submission_decision,
    build_intent_decision,
    build_prebuild_recheck_decision,
    build_prebuild_requirements_review_decision,
    create_app,
    current_task_prebuild_requirements,
    decide_intent,
    decision_ui_flags,
    make_decision_state,
    render_prompt_md,
    run_spec_clarification_agent,
)
from server.server_settings import load_settings


def decision(prompt="제품 가격과 배송비를 합산하고 이력을 그래프로 보여줘", requirements=None):
    return build_intent_decision(
        mode="build", task_id="scope-task", existing_task=False,
        user_prompt=prompt, prebuild_requirements=requirements,
        suggested_app_name="비교 기록", secondary_scope_confirmed=True,
    )


def task_with_state(state):
    return {"prompt": "처음 요청", "codex_result_json": json.dumps({"conversation_state": state})}


def runtime_requirement(**changes):
    return {
        "id": "existing_runtime_ai", "title": "기존 연결 유지", "type": "backend",
        "provider_id": "", "source_urls": [], "access_method": "authenticated_api",
        "resolution": "implementation", "blocking": False, "capability": "local_app",
        "execution_location": "android_app_and_existing_server",
        "implementation_plan": "기존 VibeLlmClient와 서버 런타임 계약을 유지한다. 새 외부 제공자는 추가하지 않는다.",
        **changes,
    }


def device_requirement(**changes):
    # Shape returned for the reported initial menu-reminder request: the model
    # allowed building, but called Android's facilities an existing runtime.
    return {
        "id": "local_notifications", "title": "로컬 알림 스케줄링",
        "type": "background_execution", "provider_id": "", "source_urls": [],
        "access_method": "existing_runtime", "execution_location": "android_app",
        "resolution": "advisory", "capability": "local_app", "blocking": False,
        "reason": "사용자가 지정한 시간에 알림을 받아야 한다.",
        "implementation_plan": "", "question": "", "setup_steps": [],
        "security_note": "알림 권한과 기기 설정에 따라 알림이 지연될 수 있어 앱 내 안내가 필요하다.",
        **changes,
    }


class PrebuildScopeTests(unittest.TestCase):
    def test_device_scheduling_advisory_reaches_prompt_review_without_a_technical_question(self):
        raw = device_requirement()
        reviewed = build_initial_prompt_review_decision(decision(requirements=[raw]), environment={})
        self.assertEqual("submit_initial_prompt", reviewed.confirmation_action)
        self.assertEqual([], reviewed.questions)
        self.assertEqual([], missing_blocking_requirements(reviewed.prebuild_requirements))
        requirement = reviewed.prebuild_requirements[0]
        self.assertEqual("local", requirement["access_method"])
        self.assertEqual("advisory", requirement["resolution"])
        self.assertEqual("", requirement["question"])
        self.assertEqual([], requirement["setup_steps"])
        self.assertIn(raw["security_note"].removesuffix("."), reviewed.prepared_prompt)
        self.assertNotIn("필요한 계정", reviewed.prepared_prompt)
        self.assertNotIn("어떤 기기", reviewed.message)

    def test_device_runtime_label_is_normalized_by_capability_and_location_not_app_name(self):
        plan = "요청한 동작을 기기에서 구현하고 설정을 저장한다."
        for requirement_type in ("backend", "data_source", "hardware", "special_permission", "background_execution", "policy"):
            for location in ("android_app", "app", "client"):
                with self.subTest(requirement_type=requirement_type, location=location):
                    raw = device_requirement(
                        id="device_work", title="기기 내부 구현", type=requirement_type,
                        resolution="implementation", implementation_plan=plan,
                        execution_location=location, blocking=True,
                    )
                    requirements = resolve_prebuild_requirements("입력한 기록을 처리해줘", [raw], environment={})
                    self.assertEqual([], missing_blocking_requirements(requirements))
                    self.assertEqual("local", requirements[0]["access_method"])
                    self.assertEqual("android_app", requirements[0]["execution_location"])
                    self.assertEqual(plan, requirements[0]["implementation_plan"])
                    self.assertEqual(requirements, resolve_prebuild_requirements("", requirements, environment={}))

    def test_device_label_does_not_waive_missing_plans_or_external_requirements(self):
        for change in (
            {"resolution": "implementation", "implementation_plan": ""},
            {"provider_id": "unavailable_provider"},
            {"source_urls": ["https://external.example/private"]},
            {"type": "api_key"}, {"type": "oauth"}, {"type": "server_credential"},
            {"capability": "arbitrary_server_deployment"},
            {"execution_location": "always_on_server"},
            {"execution_location": "android_app_and_existing_server"},
            {"execution_location": ""}, {"resolution": "external_setup"},
            {"access_method": "authenticated_api"},
        ):
            with self.subTest(change=change):
                requirements = resolve_prebuild_requirements("외부 연결", [device_requirement(**change)], environment={})
                self.assertTrue(missing_blocking_requirements(requirements))

    def test_device_implementation_keeps_real_user_visible_choices(self):
        question = "알림을 받을 대상은 본인인가요, 다른 사람도 포함하나요?"
        raw = device_requirement(resolution="clarification", question=question)
        reviewed = build_initial_prompt_review_decision(decision(requirements=[raw]), environment={})
        self.assertEqual("", reviewed.confirmation_action)
        self.assertIn(question, reviewed.message)
        self.assertTrue(missing_blocking_requirements(reviewed.prebuild_requirements))

    def test_local_policy_implementation_requires_explicit_device_execution(self):
        for location in ("", "always_on_server", "android_app_and_existing_server"):
            with self.subTest(location=location):
                raw = device_requirement(
                    type="policy", access_method="local", resolution="implementation",
                    execution_location=location, implementation_plan="요청한 정책을 구현한다.",
                )
                requirements = resolve_prebuild_requirements("정책 적용", [raw], environment={})
                self.assertTrue(missing_blocking_requirements(requirements))

    def test_device_advisory_does_not_block_existing_app_modification(self):
        original = build_intent_decision(
            mode="build", task_id="device-task", existing_task=True,
            existing_workspace_ready=True, user_prompt="지정한 시간에 알림을 보내줘.",
            prebuild_requirements=[device_requirement()], request_scope="existing_app_modification",
        )
        reviewed = build_prebuild_requirements_review_decision(original, environment={})
        self.assertEqual("build", reviewed.mode)
        self.assertEqual("local", reviewed.prebuild_requirements[0]["access_method"])

    def test_existing_runtime_followup_builds_and_preserves_plan_on_recheck(self):
        # Regression: the coding agent allowed this UI change, but the server
        # changed authenticated_api to an unsupported external_setup blocker.
        prompt = "상단 버튼을 옮기고 필터와 연월 선택창을 추가한다."
        for method in ("authenticated_api", "existing_runtime"):
            for capability in ("local_app", "shared_records"):
                with self.subTest(method=method, capability=capability):
                    raw = runtime_requirement(access_method=method, capability=capability)
                    original = build_intent_decision(
                        mode="build", task_id="runtime-task", existing_task=True,
                        existing_workspace_ready=True, user_prompt=prompt,
                        prebuild_requirements=[raw], request_scope="existing_app_modification",
                    )
                    reviewed = build_prebuild_requirements_review_decision(original, environment={})
                    self.assertEqual("build", reviewed.mode)
                    self.assertEqual(prompt, reviewed.effective_user_prompt)
                    requirement = reviewed.prebuild_requirements[0]
                    self.assertEqual("existing_runtime", requirement["access_method"])
                    self.assertEqual(raw["implementation_plan"], requirement["implementation_plan"])
                    self.assertEqual([], missing_blocking_requirements(reviewed.prebuild_requirements))
                    rechecked = build_prebuild_requirements_review_decision(reviewed, environment={})
                    self.assertEqual(reviewed.prebuild_requirements, rechecked.prebuild_requirements)

    def test_runtime_reuse_does_not_depend_on_task_category_or_requirement_name(self):
        for requirement_id, title, capability, plan in (
            ("assistant_connection", "기존 분석 기능", "local_app", "기존 서버 런타임의 호출 계약을 유지한다."),
            ("shared_notes", "메모 동기화", "shared_records", "VibeDataClient의 기존 레코드 조회와 저장을 유지한다."),
        ):
            with self.subTest(requirement_id=requirement_id):
                raw = runtime_requirement(id=requirement_id, title=title, capability=capability,
                                          implementation_plan=plan, type="data_source")
                reviewed = build_initial_prompt_review_decision(decision(requirements=[raw]), environment={})
                self.assertEqual("submit_initial_prompt", reviewed.confirmation_action)
                self.assertIn(plan, reviewed.prepared_prompt)
                self.assertEqual([], missing_blocking_requirements(reviewed.prebuild_requirements))

    def test_runtime_implementation_does_not_waive_provider_configuration(self):
        raw = [runtime_requirement(), {"id": "openai", "provider_id": "openai"}]
        missing = resolve_prebuild_requirements("UI 수정", raw, environment={})
        self.assertEqual(["openai"], [item["id"] for item in missing_blocking_requirements(missing)])
        ready = resolve_prebuild_requirements("UI 수정", raw, environment={"APP_RUNTIME_OPENAI_API_KEY": "test-key"})
        self.assertEqual([], missing_blocking_requirements(ready))
        self.assertEqual("implementation", ready[0]["resolution"])
        self.assertEqual("external_setup", ready[1]["resolution"])

    def test_runtime_label_cannot_waive_credentials_or_unsupported_services(self):
        changes = [
            {"provider_id": "unavailable_provider"},
            {"type": "api_key"}, {"type": "oauth"}, {"type": "server_credential"},
            {"type": "cloud_project"}, {"type": "background_execution"},
            {"capability": "arbitrary_server_deployment"}, {"capability": "public_web"},
            {"execution_location": "always_on_server"}, {"execution_location": ""},
            {"implementation_plan": ""}, {"source_urls": ["https://external.example/private"]},
            {"resolution": "external_setup"}, {"resolution": "advisory"},
            {"resolution": "clarification", "question": "어떤 외부 서비스를 사용하나요?"},
        ]
        for method in ("authenticated_api", "existing_runtime"):
            for change in changes:
                with self.subTest(method=method, change=change):
                    raw = runtime_requirement(access_method=method, configured=True, supported=True, **change)
                    resolved = resolve_prebuild_requirements("외부 연동", [raw], environment={})
                    self.assertTrue(missing_blocking_requirements(resolved))

    def test_runtime_label_does_not_override_catalog_even_if_model_claims_ready(self):
        for provider in INTEGRATION_CATALOG:
            raw = runtime_requirement(provider_id=provider.provider_id or provider.integration_id,
                                      access_method="existing_runtime", configured=True, supported=True)
            with self.subTest(provider=provider.integration_id):
                resolved = resolve_prebuild_requirements("연결 유지", [raw], environment={})
                self.assertTrue(missing_blocking_requirements(resolved))

    def test_semantic_empty_snapshot_beats_mentions_and_exclusions_for_every_provider(self):
        for provider in INTEGRATION_CATALOG:
            with self.subTest(provider=provider.integration_id):
                mention = provider.title
                prompt = f"{mention} 연동은 제외하고 기기에 입력한 기록만 보여준다."
                self.assertEqual([], resolve_prebuild_requirements(prompt, [], environment={}))
                reviewed = build_initial_prompt_review_decision(decision(prompt, []), environment={})
                self.assertEqual("submit_initial_prompt", reviewed.confirmation_action)

    def test_scope_is_not_inferred_from_ambiguous_labels(self):
        for prompt in (
            "상품 가격 + 배송비를 합친 실제 결제 금액을 보여줘.",
            "실제 결제는 필요 없음. 금액만 확인할 수 있으면 됨.",
            "Google Calendar 같은 모양으로 기기에 일정을 저장한다. 계정 연동 제외.",
            "OpenAI 연결 없이 사용자가 작성한 상담 기록을 저장한다.",
            "실시간 날씨 API 대신 사용자가 입력한 기온 이력을 그래프로 본다.",
        ):
            with self.subTest(prompt=prompt):
                reviewed = build_initial_prompt_review_decision(decision(prompt, []), environment={})
                self.assertEqual([], reviewed.prebuild_requirements)
                self.assertEqual("submit_initial_prompt", reviewed.confirmation_action)

    def test_catalog_configuration_remains_authoritative_for_all_integrations(self):
        for provider in INTEGRATION_CATALOG:
            with self.subTest(provider=provider.integration_id):
                raw = {"id": provider.integration_id, "provider_id": provider.provider_id or provider.integration_id, "configured": True, "supported": True,
                       "resolution": "implementation", "blocking": False}
                requirements = resolve_prebuild_requirements("실제 연동 요청", [raw], environment={})
                self.assertTrue(missing_blocking_requirements(requirements))
                environment = {key: "unit-test-value" for group in provider.environment_groups for key in group}
                if provider.package_allowlist_environment:
                    environment[provider.package_allowlist_environment] = "kr.test.app"
                ready = resolve_prebuild_requirements("실제 연동 요청", [raw], environment=environment, package_name="kr.test.app")
                self.assertEqual(provider.supported, not bool(missing_blocking_requirements(ready)))

    def test_only_current_selected_integrations_are_resolved(self):
        requirements = resolve_prebuild_requirements(
            "OpenAI 답변을 사용하되 Google Maps와 실제 결제는 제외",
            [{"id": "openai"}], environment={},
        )
        self.assertEqual(["openai"], [item["id"] for item in requirements])

    def test_implementation_capabilities_skip_setup_and_preserve_plan(self):
        for capability, requirement_type, plan in (
            ("local_app", "data_source", "입력한 가격과 날짜를 기기에 저장해 가격 이력 그래프에 표시한다."),
            ("shared_records", "backend", "VibeDataClient로 공유 목록의 등록, 조회, 수정, 삭제를 구현한다."),
            ("public_http", "data_source", "확정된 공개 JSON 주소를 조회하고 실패 시 다시 시도할 수 있게 한다."),
            ("local_app", "hardware", "기기의 가속도계 값을 읽고 중립 보정과 필터링으로 패들을 이동한다."),
            ("local_app", "hardware", "기기에 있는 카메라의 프리뷰와 촬영 생명주기를 구현한다."),
            ("local_app", "special_permission", "알림 접근 기능을 구현하고 실행 시 시스템 설정으로 안내한다."),
            ("local_app", "background_execution", "Android가 허용하는 예약 실행을 구현하고 제한을 앱에서 안내한다."),
        ):
            with self.subTest(capability=capability):
                reviewed = build_initial_prompt_review_decision(decision(requirements=[{
                    "id": "ordinary_work", "title": "데이터 처리", "type": requirement_type,
                    "blocking": True, "resolution": "implementation", "capability": capability,
                    "implementation_plan": plan,
                }]), environment={})
                self.assertEqual("submit_initial_prompt", reviewed.confirmation_action)
                self.assertEqual([], missing_blocking_requirements(reviewed.prebuild_requirements))
                self.assertIn(plan, reviewed.prepared_prompt)
                self.assertEqual("", reviewed.prebuild_requirements[0]["question"])
                self.assertIn("## 자동 구현 사항", reviewed.prepared_prompt)

    def test_advisories_never_require_separate_approval_and_preserve_usage_steps(self):
        for blocking in (False, True):
            with self.subTest(blocking=blocking):
                steps = ["앱 설치 후 알림 접근 설정에서 허용한다."]
                initial = decision(requirements=[{
                    "title": "알림 접근 권한", "type": "special_permission",
                    "resolution": "advisory", "blocking": blocking,
                    "reason": "권한 요청과 사용 안내는 앱에 구현한다.", "setup_steps": steps,
                }])
                reviewed = build_initial_prompt_review_decision(initial, environment={})
                self.assertEqual("submit_initial_prompt", reviewed.confirmation_action)
                self.assertFalse(reviewed.prebuild_requirements[0]["blocking"])
                self.assertIn("## 앱 사용 시 안내", reviewed.prepared_prompt)
                self.assertIn("앱 설치 후 알림 접근 설정에서 허용", reviewed.prepared_prompt)
                modification = build_prebuild_requirements_review_decision(initial, environment={})
                self.assertEqual("build", modification.mode)

    def test_unknown_unsupported_work_has_an_answerable_question_not_implementation_steps(self):
        raw = {
            "title": "전용 측정 장비 연결", "type": "hardware",
            "resolution": "implementation", "capability": "external_device",
            "implementation_plan": "외부 장비의 비공개 연결 방식을 사용한다.",
            "setup_steps": ["장비 프로토콜을 연결한다"],
        }
        reviewed = build_initial_prompt_review_decision(decision(requirements=[raw]), environment={})
        self.assertEqual("", reviewed.confirmation_action)
        requirement = reviewed.prebuild_requirements[0]
        self.assertTrue(requirement["blocking"])
        self.assertIn("?", requirement["question"])
        self.assertIn("채팅", reviewed.message)
        self.assertNotIn("장비 프로토콜을 연결한다", reviewed.message)

    def test_explicit_hardware_choice_is_not_silently_replaced_by_implementation(self):
        question = "외부 심박계를 연결할까요, 직접 입력한 기록만 보여줄까요?"
        reviewed = build_initial_prompt_review_decision(decision(requirements=[{
            "title": "심박 기록 출처", "type": "hardware", "resolution": "clarification",
            "capability": "local_app", "question": question,
        }]), environment={})
        self.assertTrue(reviewed.prebuild_requirements[0]["blocking"])
        self.assertIn(question, reviewed.message)

    def test_advisory_and_connected_integrations_are_not_mixed_into_a_missing_question(self):
        raw = [
            {"id": "weather", "provider_id": "openweather"},
            {"title": "기기 알림", "type": "special_permission", "resolution": "advisory"},
            {"title": "자료 출처", "type": "data_source", "resolution": "clarification",
             "question": "어떤 파일의 자료를 가져올까요?"},
        ]
        reviewed = build_initial_prompt_review_decision(decision(requirements=raw), environment={"OPENWEATHER_API_KEY": "test-key"})
        self.assertEqual(3, len(reviewed.prebuild_requirements))
        self.assertIn("어떤 파일", reviewed.message)
        self.assertNotIn("기기 알림", reviewed.message)
        self.assertNotIn("날씨", reviewed.message)

    def test_unresolved_legacy_work_asks_real_question_without_recheck_loop(self):
        for requirement_type in ("backend", "data_source", "background_execution"):
            with self.subTest(requirement_type=requirement_type):
                question = "가격을 직접 입력할까요, 정해진 판매처에서 자동으로 불러올까요?"
                reviewed = build_initial_prompt_review_decision(decision(requirements=[{
                    "id": "source_choice", "title": "가격 이력 수집", "type": requirement_type,
                    "blocking": True, "setup_steps": [question],
                }]), environment={})
                self.assertEqual("ask_confirmation", reviewed.mode)
                self.assertEqual("", reviewed.confirmation_action)
                self.assertTrue(decision_ui_flags(reviewed)["requires_user_input"])
                self.assertIn(question, reviewed.message)
                self.assertNotIn("담당 연구원", reviewed.message)

    def test_explicit_nonblocking_work_is_not_forced_into_external_setup(self):
        for requirement_type in ("backend", "data_source"):
            with self.subTest(requirement_type=requirement_type):
                requirements = resolve_prebuild_requirements("기기에 저장", [{
                    "title": "기록 보관", "type": requirement_type, "blocking": False,
                }], environment={})
                self.assertEqual([], missing_blocking_requirements(requirements))

    def test_missing_plan_or_unavailable_capability_is_not_claimed_implemented(self):
        for capability, plan in (("shared_records", ""), ("arbitrary_server_deployment", "매분 외부 사이트를 수집")):
            with self.subTest(capability=capability):
                reviewed = build_initial_prompt_review_decision(decision(requirements=[{
                    "title": "서버 수집", "type": "backend", "resolution": "implementation",
                    "capability": capability, "implementation_plan": plan,
                }]), environment={})
                self.assertEqual("ask_confirmation", reviewed.mode)
                self.assertEqual("", reviewed.confirmation_action)

    def test_unknown_credentials_cannot_be_declared_implementation(self):
        requirements = resolve_prebuild_requirements("외부 연동", [{
            "title": "외부 비밀 키", "type": "server_credential", "blocking": False,
            "resolution": "implementation", "capability": "local_app", "implementation_plan": "연결 구현",
        }], environment={})
        self.assertTrue(missing_blocking_requirements(requirements))

    def test_credentials_and_missing_external_hardware_still_block(self):
        for requirement_type in ("api_key", "oauth", "server_credential", "cloud_project", "hardware"):
            with self.subTest(requirement_type=requirement_type):
                requirements = resolve_prebuild_requirements("필수 외부 연결", [{
                    "title": "준비되지 않은 외부 연결", "type": requirement_type,
                    "resolution": "external_setup" if requirement_type == "hardware" else "advisory",
                    "blocking": False, "capability": "local_app",
                }], environment={})
                self.assertTrue(missing_blocking_requirements(requirements))

    def test_unsupported_provider_does_not_offer_futile_registration_recheck(self):
        reviewed = build_initial_prompt_review_decision(decision(requirements=[{"id": "payments", "provider_id": "toss_payments"}]), environment={})
        self.assertEqual("ask_confirmation", reviewed.mode)
        self.assertEqual("", reviewed.confirmation_action)
        self.assertIn("키 등록만으로", reviewed.message)

    def test_explicit_empty_state_clears_dependencies_through_review_submit_and_build(self):
        previous = {"latest_prebuild_requirements": [{"id": "payments", "provider_id": "toss_payments"}], "awaiting_confirmation": True,
                    "pending_prebuild_requirements": [{"id": "payments", "provider_id": "toss_payments"}]}
        reviewed = build_initial_prompt_review_decision(decision("결제 제외, 금액과 그래프만 표시", []), environment={})
        state = make_decision_state(task_with_state(previous), reviewed)
        current = state["conversation_state"]
        self.assertEqual([], current["latest_prebuild_requirements"])
        self.assertEqual([], current["pending_prebuild_requirements"])
        submitted = build_initial_prompt_submission_decision(
            task_id="scope-task", final_prompt=reviewed.prepared_prompt, previous_conversation_state=current,
        )
        self.assertEqual([], submitted.prebuild_requirements)
        self.assertEqual([], current_task_prebuild_requirements({"codex_result_json": json.dumps(state)}))
        self.assertEqual({}, client_build_environment_for_requirements(submitted.prebuild_requirements, environment={}))

    def test_pending_empty_list_beats_stale_latest_and_does_not_rescan_old_prompt(self):
        state = {"awaiting_confirmation": True, "pending_prebuild_requirements": [],
                 "latest_prebuild_requirements": [{"id": "payments", "provider_id": "toss_payments"}], "pending_user_prompt": "실제 결제 금액 표시"}
        self.assertEqual([], requirement_snapshot(state))
        reviewed = build_prebuild_recheck_decision(task_id="task", previous_conversation_state=state, existing_workspace_ready=False)
        ready = build_initial_prompt_review_decision(reviewed, environment={})
        self.assertEqual("submit_initial_prompt", ready.confirmation_action)

    def test_answer_and_unanalyzed_ui_change_preserve_existing_runtime_dependencies(self):
        previous = {"latest_prebuild_requirements": [{"id": "weather", "provider_id": "openweather"}], "awaiting_confirmation": False,
                    "pending_prebuild_requirements": []}
        for current in (
            build_intent_decision(mode="answer_question", task_id="task", existing_task=True, user_prompt="사용법 알려줘"),
            decision("버튼을 오른쪽으로 옮겨줘"),
        ):
            with self.subTest(mode=current.mode):
                state = make_decision_state(task_with_state(previous), current)
                self.assertEqual(["weather"], [item["id"] for item in current_task_prebuild_requirements({"codex_result_json": json.dumps(state)})])

    def test_excluded_provider_can_be_explicitly_added_back(self):
        reviewed = build_initial_prompt_review_decision(decision("날씨 API 연동을 다시 추가", [{"id": "weather", "provider_id": "openweather"}]), environment={})
        self.assertEqual("recheck_prebuild_requirements", reviewed.confirmation_action)

    def test_production_analysis_failure_does_not_invent_keyword_blockers(self):
        with patch.dict(os.environ, {"MOCK_CODEX": "0", "INTENT_AGENT_ENABLED": "1"}), patch(
            "server.server.run_spec_clarification_agent", return_value=None,
        ):
            result = decide_intent("실제 결제 금액 표시 앱 만들어줘", "task", settings=load_settings())
        self.assertEqual("answer_question", result.mode)
        self.assertEqual("Failed", result.status)
        self.assertEqual([], result.prebuild_requirements)
        self.assertEqual([], result.questions)
        self.assertIn("요청 분석을 완료하지 못했어요", result.message)

    def test_spec_schema_and_policy_offer_only_existing_implementation_capabilities(self):
        with patch("server.server.run_openai_structured_agent", return_value=None) as agent:
            run_spec_clarification_agent(load_settings(), prompt="기록 그래프", task_id="task", existing_task=False)
        call = agent.call_args.kwargs
        props = call["schema"]["properties"]["prebuild_requirements"]["items"]["properties"]
        self.assertIn("implementation", props["resolution"]["enum"])
        self.assertIn("public_web", props["capability"]["enum"])
        self.assertIn("public_web", props["access_method"]["enum"])
        self.assertIn("existing_runtime", props["access_method"]["enum"])
        self.assertIn("provider_id", props)
        self.assertIn("source_urls", props)
        self.assertIn("complete current", call["instructions"])
        self.assertIn("VibeDataClient", call["instructions"])
        self.assertIn("access_method=existing_runtime", call["instructions"])
        self.assertIn("NOT include deploying arbitrary", call["instructions"])
        self.assertIn("on-device notification scheduling", call["instructions"])
        self.assertIn("access_method=local, execution_location=android_app", call["instructions"])
        self.assertIn("instead of asking a non-developer", call["instructions"])


class SubmittedPrebuildScopeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {
            "BASE_PROJECT_PATH": str(root / "base"), "WORKSPACES_ROOT": str(root / "workspaces"),
            "BUILD_CACHE_ROOT": str(root / "cache"), "DB_PATH": str(root / "tasks.db"),
            "APP_DATA_DB_PATH": str(root / "data.db"), "MOCK_CODEX": "1", "INTENT_AGENT_ENABLED": "1",
            "APP_RUNTIME_OPENAI_API_KEY": "", "OPENAI_API_KEY": "", "OPENWEATHER_API_KEY": "",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        def fake_workspace(settings, task):
            workspace = root / "workspaces" / task["task_id"]
            project = workspace / "revisions" / "rev_0001" / "project"
            project.mkdir(parents=True)
            (workspace / "prompt.md").write_text(render_prompt_md(task, settings), encoding="utf-8")
            return workspace, project
        workspace_patch = patch("server.server.build_task_workspace", side_effect=fake_workspace)
        self.workspace_builder = workspace_patch.start()
        self.addCleanup(workspace_patch.stop)
        self.app = create_app()
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        with patch("server.server.decide_intent", return_value=decision(requirements=[])):
            initial = self.client.post("/generate", json={"device_id": "scope-device", "prompt": "가격 기록 앱"})
        self.assertEqual(200, initial.status_code, initial.text)
        self.initial = initial.json()

    def submit(self, prompt):
        return self.client.post("/generate", json={
            "task_id": self.initial["task_id"], "device_id": "scope-device", "prompt": prompt,
            "request_action": "submit_initial_prompt",
        })

    def test_initial_public_source_and_device_reminders_only_need_final_prompt_submission(self):
        prompt = "학교의 공개 식단을 불러와 지정한 시간에 알림을 보내고 알레르기와 선호 음식을 표시해줘."
        requirements = [{
            "id": "public_menu", "title": "공개 식단 조회", "type": "data_source",
            "resolution": "implementation", "capability": "public_web", "blocking": False,
            "provider_id": "", "access_method": "public_web", "execution_location": "android_app",
            "source_urls": ["https://www.kangwon.ac.kr/ko/extn/37/wkmenu-mngr/list.do"],
            "implementation_plan": "지정한 공개 페이지에서 실제 식단을 확인해 파싱하고 조회 실패를 안내한다.",
        }, device_requirement()]
        payload = {
            "mode": "build", "app_name": "강대 학식 알리미", "request_scope": "new_app",
            "effective_user_prompt": prompt, "primary_user_flow": "식단을 확인하고 정한 시간에 알림을 받는다.",
            "secondary_scope_confirmed": True, "storage_mode": "local", "stored_data": ["알림 시간", "음식 키워드"],
            "core_features": ["실제 식단 조회", "예약 알림", "알레르기 경고", "선호 음식 필터"],
            "acceptance_criteria": ["실제 식단이 표시된다.", "알림 설정이 유지된다.", "키워드 필터가 적용된다."],
            "prebuild_requirements": requirements, "questions": [],
        }
        with patch("server.server.run_spec_clarification_agent", return_value=payload) as agent, \
             patch.object(self.app.state.runner, "enqueue") as enqueue:
            response = self.client.post("/generate", json={"device_id": "scope-device", "prompt": prompt})
            self.assertEqual(200, response.status_code, response.text)
            agent.assert_called_once()
            reviewed = response.json()
            self.assertEqual("submit_initial_prompt", reviewed["confirmation_action"])
            self.assertEqual([], missing_blocking_requirements(reviewed["prebuild_requirements"]))
            self.assertIn(requirements[0]["implementation_plan"], reviewed["prepared_prompt"])
            self.assertIn(requirements[1]["security_note"].removesuffix("."), reviewed["prepared_prompt"])
            self.assertFalse(self.app.state.db.get_task(reviewed["task_id"])["workspace_path"])
            self.workspace_builder.assert_not_called()
            enqueue.assert_not_called()
            submitted = self.client.post("/generate", json={
                "task_id": reviewed["task_id"], "device_id": "scope-device",
                "prompt": reviewed["prepared_prompt"], "request_action": "submit_initial_prompt",
            })
            self.assertEqual(200, submitted.status_code, submitted.text)
            self.assertEqual("build_started", submitted.json()["interaction_type"])
            enqueue.assert_called_once_with(reviewed["task_id"])
            agent.assert_called_once()

    def test_pending_device_question_can_be_reanalyzed_in_the_same_thread(self):
        task_id = self.initial["task_id"]
        task = self.app.state.db.get_task(task_id)
        saved = json.loads(task["codex_result_json"])
        stale = device_requirement(
            resolution="clarification", blocking=True, configured=False, supported=False,
            question="로컬 알림에 사용할 기기나 서비스가 이미 정해져 있나요?",
        )
        saved["conversation_state"].update({
            "awaiting_prompt_review": False, "awaiting_confirmation": True,
            "confirmation_action": "", "prepared_prompt": "", "request_scope": "new_app",
            "pending_prebuild_requirements": [stale], "latest_prebuild_requirements": [stale],
            "questions": [stale["question"]],
        })
        self.app.state.db.update_task(task_id, status="Pending Decision", codex_result_json=json.dumps(saved))
        payload = {
            "mode": "build", "app_name": "알림 앱", "request_scope": "new_app",
            "effective_user_prompt": "기존 요청의 내용을 유지하고 지정한 시간에 기기에서 알림을 보낸다.",
            "secondary_scope_confirmed": True, "prebuild_requirements": [device_requirement()], "questions": [],
        }
        with patch("server.server.run_spec_clarification_agent", return_value=payload) as agent, \
             patch.object(self.app.state.runner, "enqueue") as enqueue:
            response = self.client.post("/generate", json={
                "task_id": task_id, "device_id": "scope-device",
                "prompt": "기존 요청을 유지하고 기기 내부 알림으로 알아서 진행해줘.",
            })
        self.assertEqual(200, response.status_code, response.text)
        agent.assert_called_once()
        self.assertEqual(task_id, response.json()["task_id"])
        self.assertEqual("submit_initial_prompt", response.json()["confirmation_action"])
        self.assertEqual([], missing_blocking_requirements(response.json()["prebuild_requirements"]))
        self.assertFalse(self.app.state.db.get_task(task_id)["workspace_path"])
        enqueue.assert_not_called()

    def test_chat_refines_prepared_prompt_repeatedly_without_building_until_explicit_submission(self):
        task_id = self.initial["task_id"]
        chats = ["가격 기록은 유지하고 월별 그래프를 추가해줘.", "그래프 색상을 파란색으로 바꿔줘."]
        prepared = self.initial["prepared_prompt"]
        with patch.object(self.app.state.runner, "enqueue") as enqueue:
            for chat in chats:
                revised_spec = "가격을 기기에 기록하고 파란색 월별 그래프를 보여준다. " + chat
                with patch("server.server.decide_intent", return_value=decision(revised_spec, [])) as decide:
                    response = self.client.post("/generate", json={
                        "task_id": task_id, "device_id": "scope-device", "prompt": chat,
                    })
                self.assertEqual(200, response.status_code, response.text)
                self.assertEqual("submit_initial_prompt", response.json()["confirmation_action"])
                self.assertIn(chat, response.json()["prepared_prompt"])
                self.assertEqual(prepared, decide.call_args.kwargs["previous_conversation_state"]["prepared_prompt"])
                prepared = response.json()["prepared_prompt"]
                self.assertFalse(self.app.state.db.get_task(task_id)["workspace_path"])
                self.workspace_builder.assert_not_called()
                enqueue.assert_not_called()
            result = self.submit(prepared)
            self.assertEqual(200, result.status_code, result.text)
            self.assertEqual("build_started", result.json()["interaction_type"])
            enqueue.assert_called_once_with(task_id)
            task = self.app.state.db.get_task(task_id)
            self.assertIn(prepared, task["build_request_prompt"])
            saved = json.loads(task["codex_result_json"])
            self.assertEqual(prepared, saved["conversation_state"]["final_generation_prompt"])

    def test_followup_reanalysis_replaces_wrong_runtime_blocker_and_queues_change(self):
        task_id = self.initial["task_id"]
        workspace = Path(self.temp.name) / "existing"
        project = workspace / "revisions" / "rev_0001" / "project"
        project.mkdir(parents=True)
        (workspace / "prompt.md").write_text("기존 앱 요청", encoding="utf-8")
        task = self.app.state.db.get_task(task_id)
        state = json.loads(task["codex_result_json"])
        stale = runtime_requirement(resolution="external_setup", blocking=True,
                                    implementation_plan="", configured=False, supported=False)
        state["conversation_state"].update({
            "awaiting_prompt_review": False, "awaiting_confirmation": True,
            "request_scope": "existing_app_modification", "confirmation_action": "",
            "latest_prebuild_requirements": [stale], "pending_prebuild_requirements": [stale],
        })
        self.app.state.db.update_task(task_id, status="Pending Decision", workspace_path=str(workspace),
                                      project_path=str(project), codex_result_json=json.dumps(state))
        prompt = "기존 기능은 유지하고 상단 버튼을 옮겨줘."
        reviewed = build_intent_decision(
            mode="build", task_id=task_id, existing_task=True, existing_workspace_ready=True,
            user_prompt=prompt, prebuild_requirements=[runtime_requirement()],
            request_scope="existing_app_modification",
        )
        with patch("server.server.decide_intent", return_value=reviewed), \
             patch("server.server.create_followup_project_revision", return_value=(project, "rev_0002")), \
             patch("server.server.apply_project_defaults"), \
             patch.object(self.app.state.runner, "enqueue") as enqueue:
            response = self.client.post("/generate", json={
                "task_id": task_id, "device_id": "scope-device", "prompt": prompt,
            })
        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual("build_started", response.json()["interaction_type"])
        enqueue.assert_called_once_with(task_id)
        updated = self.app.state.db.get_task(task_id)
        self.assertEqual("Queued", updated["status"])
        self.assertEqual(prompt, updated["build_request_prompt"])
        self.assertEqual([], missing_blocking_requirements(current_task_prebuild_requirements(updated)))
        self.assertEqual("existing_runtime", current_task_prebuild_requirements(updated)[0]["access_method"])

    def test_sensor_implementation_reaches_prompt_then_build_without_extra_setup_approval(self):
        plan = "가속도계 값을 필터링하고 중립 보정을 적용해 패들을 이동한다."
        raw = {"id": "tilt_sensor_game", "title": "가속도계 조작", "type": "hardware",
               "resolution": "implementation", "capability": "local_app", "blocking": True,
               "implementation_plan": plan, "question": ""}
        with patch("server.server.decide_intent", return_value=decision("가속도계로 벽돌 깨기", [raw])):
            response = self.client.post("/generate", json={
                "task_id": self.initial["task_id"], "device_id": "scope-device", "prompt": "가속도계",
            })
        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual("submit_initial_prompt", response.json()["confirmation_action"])
        self.assertIn(plan, response.json()["prepared_prompt"])
        self.assertFalse(self.app.state.db.get_task(self.initial["task_id"])["workspace_path"])
        with patch("server.server.run_spec_clarification_agent") as agent:
            submitted = self.submit(response.json()["prepared_prompt"])
        agent.assert_not_called()
        self.assertEqual(200, submitted.status_code, submitted.text)
        self.assertEqual("build_started", submitted.json()["interaction_type"])
        self.assertFalse(submitted.json()["prebuild_requirements"][0]["blocking"])
        task = self.app.state.db.get_task(self.initial["task_id"])
        self.assertIn(plan, task["build_request_prompt"])
        self.assertTrue(task["workspace_path"])

    def test_edit_adding_provider_is_checked_before_workspace_creation(self):
        edited = self.initial["prepared_prompt"] + "\nOpenAI로 추천 설명을 생성한다."
        with patch("server.server.run_spec_clarification_agent", return_value={
            "mode": "build", "prebuild_requirements": [{"id": "openai"}],
        }) as agent:
            result = self.submit(edited)
        self.assertEqual(200, result.status_code, result.text)
        self.assertEqual("Failed", result.json()["status"])
        self.assertEqual("", result.json()["confirmation_action"])
        self.assertEqual([], result.json()["questions"])
        self.assertTrue(agent.call_args.kwargs["prebuild_review_only"])
        self.assertEqual(edited, agent.call_args.kwargs["prompt"])
        self.assertFalse(self.app.state.db.get_task(self.initial["task_id"])["workspace_path"])

    def test_failed_final_review_is_retried_even_with_same_edited_prompt(self):
        edited = self.initial["prepared_prompt"] + "\n실시간 날씨를 추가한다."
        with patch("server.server.run_spec_clarification_agent", side_effect=[None, {
            "mode": "build", "prebuild_requirements": [{"id": "weather", "provider_id": "openweather"}],
        }]) as agent:
            first = self.submit(edited)
            self.assertEqual("submit_initial_prompt", first.json()["confirmation_action"])
            self.assertEqual("Failed", first.json()["status"])
            self.assertEqual([], first.json()["questions"])
            self.assertEqual(edited, first.json()["prepared_prompt"])
            status = self.client.get(f"/status/{self.initial['task_id']}?device_id=scope-device").json()
            self.assertTrue(status["retry_allowed"])
            second = self.submit(edited)
        self.assertEqual(2, agent.call_count)
        self.assertEqual("recheck_prebuild_requirements", second.json()["confirmation_action"])
        self.assertFalse(self.app.state.db.get_task(self.initial["task_id"])["workspace_path"])

    def test_followup_removes_stale_constraints_and_submission_stays_empty(self):
        task_id = self.initial["task_id"]
        task = self.app.state.db.get_task(task_id)
        state = json.loads(task["codex_result_json"])
        state["conversation_state"].update({
            "latest_prebuild_requirements": [{"id": "payments", "provider_id": "toss_payments"}],
            "pending_prebuild_requirements": [{"id": "payments", "provider_id": "toss_payments"}],
        })
        self.app.state.db.update_task(task_id, codex_result_json=json.dumps(state))
        with patch("server.server.decide_intent", return_value=decision("실제 결제 제외, 가격과 그래프 유지", [])):
            revised = self.client.post("/generate", json={
                "task_id": task_id, "device_id": "scope-device", "prompt": "결제 제외. 그래프는 유지.",
            })
        self.assertEqual("submit_initial_prompt", revised.json()["confirmation_action"])
        saved = json.loads(self.app.state.db.get_task(task_id)["codex_result_json"])
        self.assertEqual([], saved["conversation_state"]["latest_prebuild_requirements"])
        submitted = self.submit(revised.json()["prepared_prompt"])
        self.assertEqual(200, submitted.status_code, submitted.text)
        self.assertEqual("build_started", submitted.json()["interaction_type"])
        self.assertEqual([], submitted.json()["prebuild_requirements"])
        self.assertEqual([], current_task_prebuild_requirements(self.app.state.db.get_task(task_id)))

    def test_mixed_source_choice_and_key_registration_preserve_both_flows(self):
        requirements = [
            {"id": "weather", "provider_id": "openweather"},
            {"id": "source_choice", "title": "데이터 출처", "type": "data_source", "blocking": True,
             "resolution": "clarification", "question": "입력한 기록을 쓸까요, 특정 판매처의 데이터를 쓸까요?"},
        ]
        with patch("server.server.decide_intent", return_value=decision(requirements=requirements)):
            pending = self.client.post("/generate", json={
                "task_id": self.initial["task_id"], "device_id": "scope-device", "prompt": "AI 요약과 외부 데이터를 추가",
            })
        self.assertEqual("needs_clarification", pending.json()["interaction_type"])
        secret = "a" * 32
        with patch("server.server.run_spec_clarification_agent") as agent:
            registered = self.client.post("/generate", json={
                "task_id": self.initial["task_id"], "device_id": "scope-device", "prompt": secret,
            })
        agent.assert_not_called()
        self.assertNotIn(secret, registered.text)
        self.assertEqual("needs_clarification", registered.json()["interaction_type"])
        self.assertIn("API 키를 등록했어요", registered.json()["message"])
        self.assertIn("특정 판매처", registered.text)
        self.assertEqual(1, len(self.app.state.db.list_task_integration_credentials(self.initial["task_id"])))

    def test_unchanged_submission_rechecks_actual_configuration(self):
        task_id = self.initial["task_id"]
        saved = json.loads(self.app.state.db.get_task(task_id)["codex_result_json"])
        for key in ("latest_prebuild_requirements", "pending_prebuild_requirements"):
            saved["conversation_state"][key] = [{"id": "openai", "configured": True, "supported": True}]
        self.app.state.db.update_task(task_id, codex_result_json=json.dumps(saved))
        with patch("server.server.run_spec_clarification_agent") as agent:
            result = self.submit(self.initial["prepared_prompt"])
        agent.assert_not_called()
        self.assertEqual("Failed", result.json()["status"])
        self.assertEqual("", result.json()["confirmation_action"])
        self.assertEqual([], result.json()["questions"])
        self.workspace_builder.assert_not_called()

    def test_edited_prompt_can_clear_an_old_external_requirement(self):
        task_id = self.initial["task_id"]
        saved = json.loads(self.app.state.db.get_task(task_id)["codex_result_json"])
        for key in ("latest_prebuild_requirements", "pending_prebuild_requirements"):
            saved["conversation_state"][key] = [{"id": "payments", "provider_id": "toss_payments"}]
        self.app.state.db.update_task(task_id, codex_result_json=json.dumps(saved))
        edited = self.initial["prepared_prompt"] + "\n실제 결제는 제외하고 총 금액만 표시한다."
        with patch("server.server.run_spec_clarification_agent", return_value={"mode": "build", "prebuild_requirements": []}):
            result = self.submit(edited)
        self.assertEqual(200, result.status_code, result.text)
        self.assertEqual("build_started", result.json()["interaction_type"])
        self.assertEqual([], result.json()["prebuild_requirements"])
        task = self.app.state.db.get_task(task_id)
        self.assertEqual(edited, task["build_request_prompt"])
        self.assertEqual([], current_task_prebuild_requirements(task))


if __name__ == "__main__":
    unittest.main()
