import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from server.server import (
    build_intent_decision,
    build_initial_prompt_review_decision,
    build_prebuild_requirements_review_decision,
    build_prepared_generation_prompt,
    contains_conversation_placeholder,
    create_app,
    extract_explicit_app_name,
    materialize_conversation_spec_payload,
    nonblank_text_or_fallback,
    render_prompt_md,
    sanitize_codex_followup_user_text,
)


class DynamicPromptPreparationTests(unittest.TestCase):
    def test_generate_endpoint_rechecks_requirements_before_prompt_review(self) -> None:
        decision = build_intent_decision(
            mode="build",
            task_id="placeholder",
            existing_task=False,
            user_prompt="Google Maps와 Places API로 주변 카페를 보여주는 앱",
            effective_user_prompt="Google Maps와 Places API로 현재 위치 주변 카페를 지도에 표시한다.",
            suggested_app_name="카페맵",
            primary_user_flow="현재 위치 주변 카페를 지도에서 확인한다.",
            core_features=["현재 위치 지도", "주변 카페 검색"],
            prebuild_requirements=[{"id": "google_maps_platform", "provider_id": "google_maps_platform"}],
            secondary_scope_confirmed=True,
            storage_mode="none",
        )
        repository_root = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as temp_dir:
            environment = {
                "BASE_PROJECT_PATH": str(repository_root / "BaseProject"),
                "WORKSPACES_ROOT": str(Path(temp_dir) / "workspaces"),
                "BUILD_CACHE_ROOT": str(Path(temp_dir) / "cache"),
                "DB_PATH": str(Path(temp_dir) / "tasks.db"),
                "APP_DATA_DB_PATH": str(Path(temp_dir) / "app_data.db"),
                "MOCK_CODEX": "1",
                "INTENT_AGENT_ENABLED": "0",
            }
            with patch.dict(os.environ, environment, clear=False), patch(
                "server.server.decide_intent",
                return_value=decision,
            ):
                app = create_app()
                with TestClient(app) as client:
                    initial = client.post(
                        "/generate",
                        json={
                            "device_id": "maps-device",
                            "prompt": "Google Maps와 Places API로 주변 카페를 보여주는 앱",
                        },
                    )
                    self.assertEqual(200, initial.status_code, initial.text)
                    task_id = initial.json()["task_id"]
                    self.assertEqual(
                        "recheck_prebuild_requirements",
                        initial.json()["confirmation_action"],
                    )
                    self.assertEqual("", initial.json()["prepared_prompt"])

                    still_missing = client.post(
                        "/generate",
                        json={
                            "task_id": task_id,
                            "device_id": "maps-device",
                            "prompt": "필수 준비사항의 등록 상태를 다시 확인해 주세요.",
                            "request_action": "recheck_prebuild_requirements",
                        },
                    )
                    self.assertEqual(200, still_missing.status_code, still_missing.text)
                    self.assertEqual(
                        "recheck_prebuild_requirements",
                        still_missing.json()["confirmation_action"],
                    )

                    with patch.dict(
                        os.environ,
                        {
                            "GOOGLE_MAPS_API_KEY": "secret",
                            "GOOGLE_MAPS_ALLOWED_PACKAGES": decision.package_name,
                        },
                        clear=False,
                    ):
                        ready = client.post(
                            "/generate",
                            json={
                                "task_id": task_id,
                                "device_id": "maps-device",
                                "prompt": "필수 준비사항의 등록 상태를 다시 확인해 주세요.",
                                "request_action": "recheck_prebuild_requirements",
                            },
                        )
                    self.assertEqual(200, ready.status_code, ready.text)
                    self.assertEqual("submit_initial_prompt", ready.json()["confirmation_action"])
                    self.assertIn("## 외부 연동 및 필수 조건", ready.json()["prepared_prompt"])
                    self.assertNotIn("secret", ready.json()["prepared_prompt"])

    def test_initial_prompt_only_waits_for_missing_prebuild_requirements(self) -> None:
        decision = build_intent_decision(
            mode="build",
            task_id="maps-task",
            prebuild_requirements=[{"id": "google_maps_platform", "provider_id": "google_maps_platform"}],
            existing_task=False,
            user_prompt="Google Maps와 Places API로 주변 카페를 보여주는 앱을 만들어줘",
            suggested_app_name="카페맵",
            primary_user_flow="현재 위치 주변 카페를 지도에서 확인한다.",
            core_features=["현재 위치 지도", "주변 카페 검색"],
            secondary_scope_confirmed=True,
            storage_mode="none",
        )

        with patch.dict(os.environ, {}, clear=True):
            missing = build_initial_prompt_review_decision(decision)
        self.assertEqual("recheck_prebuild_requirements", missing.confirmation_action)
        self.assertIn("담당 연구원에게 문의", missing.questions[0])
        self.assertNotIn("배포 서명", missing.questions[0])

        with patch.dict(
            os.environ,
            {
                "GOOGLE_MAPS_API_KEY": "secret",
                "GOOGLE_MAPS_ALLOWED_PACKAGES": decision.package_name,
            },
            clear=True,
        ):
            confirmation = build_initial_prompt_review_decision(decision)
            reviewed = build_initial_prompt_review_decision(
                decision,
                prerequisite_reviewed=True,
            )
        self.assertEqual("submit_initial_prompt", confirmation.confirmation_action)
        self.assertEqual("submit_initial_prompt", reviewed.confirmation_action)
        self.assertIn("## 외부 연동 및 필수 조건", reviewed.prepared_prompt)
        self.assertNotIn("secret", reviewed.prepared_prompt)

    def test_prebuild_check_does_not_replace_spec_clarification(self) -> None:
        decision = build_intent_decision(
            mode="ask_confirmation",
            task_id="maps-question-task",
            existing_task=False,
            user_prompt="주변 장소를 구글 지도에서 보여주는 앱",
            questions=["장소를 목록과 지도 중 어디에 먼저 보여드릴까요?"],
            suggested_app_name="주변장소",
            secondary_scope_confirmed=False,
            prebuild_requirements=[
                {
                    "id": "google_maps_platform",
                    "title": "Google Maps Platform",
                    "type": "android_api_key",
                    "reason": "실제 지도 표시가 필요합니다.",
                    "blocking": True,
                }
            ],
        )

        reviewed = build_initial_prompt_review_decision(decision)

        self.assertEqual("ask_confirmation", reviewed.mode)
        self.assertEqual(decision.questions, reviewed.questions)
        self.assertEqual("", reviewed.confirmation_action)

    def test_existing_app_checks_only_new_or_missing_requirements(self) -> None:
        decision = build_intent_decision(
            mode="build",
            task_id="existing-maps-task",
            existing_task=True,
            existing_workspace_ready=True,
            user_prompt="기존 앱에 Google Maps 지도를 추가해줘",
            request_scope="existing_app_modification",
            suggested_app_name="기존앱",
        )
        environment = {
            "GOOGLE_MAPS_API_KEY": "secret",
            "GOOGLE_MAPS_ALLOWED_PACKAGES": decision.package_name,
        }

        with patch.dict(os.environ, environment, clear=True):
            first_review = build_prebuild_requirements_review_decision(decision)
            already_reviewed = build_prebuild_requirements_review_decision(
                decision,
                known_requirement_ids={"google_maps_platform"},
            )
            accepted = build_prebuild_requirements_review_decision(
                decision,
                prerequisite_reviewed=True,
            )

        self.assertEqual("build", first_review.mode)
        self.assertEqual("", first_review.confirmation_action)
        self.assertEqual("build", already_reviewed.mode)
        self.assertEqual("build", accepted.mode)

    def test_followup_answer_preserves_requested_literal_marker(self) -> None:
        self.assertEqual(
            "SCROLL_OK",
            sanitize_codex_followup_user_text(
                "SCROLL_OK",
                user_prompt="Reply with exactly SCROLL_OK.",
            ),
        )
        self.assertEqual(
            "결과는 SCROLL_OK입니다.",
            sanitize_codex_followup_user_text(
                "결과는 SCROLL_OK입니다.",
                user_prompt="SCROLL_OK라고 답해줘",
            ),
        )

    def test_followup_answer_still_hides_unrequested_internal_identifier(self) -> None:
        self.assertEqual(
            "앱 내부 구현을 확인했어요.",
            sanitize_codex_followup_user_text("MainActivity를 확인했어요."),
        )

    def test_nonblank_answer_does_not_require_korean_text(self) -> None:
        self.assertEqual("Ready", nonblank_text_or_fallback("Ready", "답변 없음"))
        self.assertEqual("답변 없음", nonblank_text_or_fallback("  ", "답변 없음"))

    def test_explicit_app_name_allows_conversation_domain_names(self) -> None:
        self.assertEqual(extract_explicit_app_name("## 앱 이름\n대화 일정"), "대화 일정")
        self.assertEqual(extract_explicit_app_name('\"감성대화\" 앱을 만들어줘'), "감성대화")

    def test_prompt_omits_generic_audience_and_irrelevant_storage_sections(self) -> None:
        decision = build_intent_decision(
            mode="build",
            task_id="calculator-task",
            existing_task=False,
            user_prompt="두 숫자를 입력하면 합계를 계산하는 앱을 만들어줘",
            effective_user_prompt="두 숫자를 입력하면 합계를 계산하고 결과를 바로 보여준다.",
            suggested_app_name="간편 계산기",
            primary_user_flow="두 숫자를 입력하고 합계 결과를 확인한다.",
            core_features=["숫자 두 개 입력", "합계 계산", "결과 초기화"],
            key_screens=["계산 화면"],
            target_users=["일반 Android 스마트폰 사용자"],
            storage_mode="none",
            acceptance_criteria=["입력한 두 숫자의 합계가 정확하게 표시돼야 함"],
        )

        prompt = build_prepared_generation_prompt(decision)

        self.assertIn("## 주요 화면\n- 계산 화면", prompt)
        self.assertIn("## 핵심 기능\n- 숫자 두 개 입력", prompt)
        self.assertNotIn("## 주요 사용자", prompt)
        self.assertNotIn("일반 Android 스마트폰 사용자", prompt)
        self.assertNotIn("저장 방식", prompt)
        self.assertNotIn("## 첨부 자료 반영", prompt)

    def test_prompt_describes_local_records_dynamically(self) -> None:
        decision = build_intent_decision(
            mode="build",
            task_id="journal-task",
            existing_task=False,
            user_prompt="하루 감정과 메모를 기록하고 다시 볼 수 있는 앱",
            suggested_app_name="감정 기록장",
            primary_user_flow="오늘의 감정과 메모를 작성하고 지난 기록을 확인한다.",
            core_features=["감정 선택", "메모 작성", "날짜별 기록 조회"],
            key_screens=["오늘 기록 화면", "지난 기록 목록"],
            storage_mode="local",
            stored_data=["날짜별 감정", "사용자가 작성한 메모"],
            acceptance_criteria=["앱을 다시 열어도 작성한 기록이 유지돼야 함"],
        )

        prompt = build_prepared_generation_prompt(decision)

        self.assertIn("## 저장할 정보와 방식", prompt)
        self.assertIn("날짜별 감정", prompt)
        self.assertIn("사용자가 작성한 메모", prompt)
        self.assertIn("기기에 저장한다", prompt)
        self.assertNotIn("서버 데이터 API", prompt)

    def test_prompt_describes_shared_roles_and_server_data(self) -> None:
        decision = build_intent_decision(
            mode="build",
            task_id="academy-task",
            existing_task=False,
            user_prompt="원장, 수강생, 학부모가 피아노 진도와 출석을 공유하는 앱",
            suggested_app_name="피아노 진도장",
            primary_user_flow="원장이 진도와 출석을 등록하면 수강생과 학부모가 확인한다.",
            core_features=["수강생별 진도 등록", "출석 체크", "학부모 공유"],
            target_users=["원장", "수강생", "학부모"],
            key_screens=["전체 수강생 관리", "개인 진도 화면", "공지사항"],
            storage_mode="server",
            stored_data=["수강생별 진도", "출석 기록", "공지사항"],
            acceptance_criteria=["역할별로 같은 최신 정보를 확인할 수 있어야 함"],
        )

        prompt = build_prepared_generation_prompt(decision)

        self.assertIn("## 주요 사용자\n- 원장\n- 수강생\n- 학부모", prompt)
        self.assertIn("## 공유 데이터와 저장 방식", prompt)
        self.assertIn("수강생별 진도", prompt)
        self.assertIn("서버 데이터 API", prompt)

    def test_context_placeholder_is_materialized_from_conversation(self) -> None:
        history = [
            {
                "role": "user",
                "content": "공유하기로 받은 메시지에서 날짜를 찾아 달력에 일정 후보를 보여주는 앱을 만들고 싶어.",
                "attachment_names": [],
                "created_at": "2026-08-07T00:00:00+00:00",
            },
            {
                "role": "assistant",
                "content": "다른 앱의 대화 전체를 읽는 대신 공유하기로 받은 텍스트만 분석하는 방식은 가능해요.",
                "attachment_names": [],
                "created_at": "2026-08-07T00:01:00+00:00",
            },
            {
                "role": "user",
                "content": "그렇게 만들어줘",
                "attachment_names": [],
                "created_at": "2026-08-07T00:02:00+00:00",
            },
        ]
        payload = {
            "mode": "build",
            "request_scope": "new_app",
            "app_name": "새앱",
            "effective_user_prompt": "이전 대화 맥락의 앱 요청을 사용해 그대로 진행",
            "primary_user_flow": "이전 대화에서 정한 기능 사용",
            "target_users": [],
            "key_screens": ["이전 대화에서 정한 화면"],
            "core_features": ["이전 대화에서 정한 기능"],
            "secondary_requirements": [],
            "secondary_scope_confirmed": True,
            "storage_mode": "unspecified",
            "stored_data": [],
            "acceptance_criteria": ["이전 대화의 기능이 동작해야 함"],
        }

        materialized = materialize_conversation_spec_payload(payload, history, "그렇게 만들어줘")

        self.assertIn("공유하기로 받은 메시지", materialized["effective_user_prompt"])
        self.assertIn("달력에 일정 후보", materialized["effective_user_prompt"])
        self.assertFalse(contains_conversation_placeholder(materialized["primary_user_flow"]))
        self.assertTrue(materialized["core_features"])
        self.assertFalse(any(contains_conversation_placeholder(item) for item in materialized["core_features"]))

    def test_followup_after_prebuild_conversation_returns_prompt_review_on_same_task(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            environment = {
                "BASE_PROJECT_PATH": str(root / "base"),
                "WORKSPACES_ROOT": str(root / "workspaces"),
                "DB_PATH": str(root / "tasks.db"),
                "APP_DATA_DB_PATH": str(root / "app_data.db"),
                "MOCK_CODEX": "1",
                "INTENT_AGENT_ENABLED": "1",
                "OPENAI_API_KEY": "test-key",
            }
            agent_calls: list[dict] = []

            def fake_agent(*_args, **kwargs):
                agent_calls.append(kwargs)
                if len(agent_calls) == 1:
                    return {
                        "mode": "answer_question",
                        "request_scope": "new_app",
                        "app_name": "",
                        "effective_user_prompt": "",
                        "primary_user_flow": "",
                        "target_users": [],
                        "key_screens": [],
                        "core_features": [],
                        "secondary_requirements": [],
                        "secondary_scope_confirmed": False,
                        "storage_mode": "unspecified",
                        "stored_data": [],
                        "acceptance_criteria": [],
                        "use_previous_pending_request": False,
                        "requires_existing_task_context": False,
                        "reason": "가능한 구현 범위를 먼저 설명합니다.",
                        "questions": [],
                        "assistant_reply": "공유하기로 받은 메시지에서 일정 후보를 찾는 방식으로 구현할 수 있어요.",
                        "__agent_meta": {
                            "model": "test-intent-model",
                            "raw_output_text": "full agent output",
                            "raw_response": {"id": "response-1"},
                            "usage": {
                                "input_tokens": 10,
                                "cached_input_tokens": 0,
                                "output_tokens": 20,
                                "cached_output_tokens": 0,
                                "reasoning_output_tokens": 0,
                                "total_tokens": 30,
                            },
                        },
                    }
                return {
                    "mode": "build",
                    "request_scope": "new_app",
                    "app_name": "일정 모아보기",
                    "effective_user_prompt": "공유하기로 전달받은 메시지에서 날짜와 약속 내용을 찾아 달력에 일정 후보로 표시한다.",
                    "primary_user_flow": "메시지를 공유받아 일정 후보를 확인하고 달력에 저장한다.",
                    "target_users": [],
                    "key_screens": ["일정 후보 확인", "달력"],
                    "core_features": ["공유 텍스트 받기", "날짜와 약속 내용 추출", "달력 저장"],
                    "secondary_requirements": [],
                    "secondary_scope_confirmed": True,
                    "storage_mode": "local",
                    "stored_data": ["확정한 일정"],
                    "acceptance_criteria": ["공유받은 텍스트에서 일정 후보가 표시돼야 함"],
                    "use_previous_pending_request": True,
                    "requires_existing_task_context": False,
                    "reason": "대화에서 구현 가능한 범위가 확정됐습니다.",
                    "prebuild_requirements": [],
                    "questions": [],
                    "assistant_reply": "",
                }

            def fake_workspace(_settings, _task):
                workspace = root / "workspaces" / "conversation-task"
                project = workspace / "revisions" / "rev_0001" / "project"
                project.mkdir(parents=True, exist_ok=True)
                (workspace / "prompt.md").write_text(
                    render_prompt_md(_task, _settings),
                    encoding="utf-8",
                )
                return workspace, project

            with patch.dict(os.environ, environment, clear=False), patch(
                "server.server.run_spec_clarification_agent",
                side_effect=fake_agent,
            ), patch(
                "server.server.build_task_workspace",
                side_effect=fake_workspace,
            ):
                app = create_app()
                with TestClient(app) as client:
                    first = client.post(
                        "/generate",
                        json={
                            "device_id": "conversation-device",
                            "prompt": "다른 앱의 메시지에서 일정을 모으는 앱을 만들 수 있을까?",
                        },
                    )
                    self.assertEqual(first.status_code, 200, first.text)
                    task_id = first.json()["task_id"]
                    self.assertEqual(first.json()["request_scope"], "new_app")
                    usage_records = app.state.db.list_task_usage_records(task_id)
                    self.assertEqual(1, len(usage_records))
                    self.assertEqual("spec_clarification_agent", usage_records[0]["source"])

                    second = client.post(
                        "/generate",
                        json={
                            "task_id": task_id,
                            "device_id": "conversation-device",
                            "prompt": "그 방식으로 만들어줘",
                        },
                    )

                    self.assertEqual(second.status_code, 200, second.text)
                    result = second.json()
                    self.assertEqual(result["task_id"], task_id)
                    self.assertEqual(result["interaction_type"], "needs_initial_prompt_review")
                    self.assertIn("공유하기로 전달받은 메시지", result["prepared_prompt"])
                    self.assertNotIn("이전 대화 맥락", result["prepared_prompt"])
                    self.assertIn(
                        "## 앱 이름\n일정 모아보기",
                        result["prepared_prompt"],
                        result["prepared_prompt"],
                    )
                    history = agent_calls[1]["conversation_history"]
                    self.assertEqual([entry["role"] for entry in history], ["user", "assistant", "user"])
                    self.assertIn("구현할 수 있어요", history[1]["content"])

                    edited_prompt = result["prepared_prompt"].replace(
                        "## 앱 이름\n일정 모아보기",
                        "## 앱 이름\n대화 일정",
                    ).replace(
                        "## 앱 목적\n메시지를 공유받아 일정 후보를 확인하고 달력에 저장한다.",
                        "## 앱 목적\n공유 메시지에서 날짜와 장소를 확인한 뒤 사용자가 승인한 일정만 저장한다.",
                    ).replace(
                        "- 일정 후보 확인",
                        "- 일정 검토 및 승인",
                    ).replace(
                        "- 날짜와 약속 내용 추출",
                        "- 날짜와 장소 추출",
                    ).replace(
                        "- 확정한 일정",
                        "- 사용자가 승인한 일정",
                    ).replace(
                        "- 공유받은 텍스트에서 일정 후보가 표시돼야 함",
                        "- 사용자가 승인하기 전에는 일정이 저장되지 않아야 함",
                    )
                    submitted = client.post(
                        "/generate",
                        json={
                            "task_id": task_id,
                            "device_id": "conversation-device",
                            "prompt": edited_prompt,
                            "display_prompt": "만들어진 프롬프트대로 생성요청 문구를 보냈어요",
                            "request_action": "submit_initial_prompt",
                        },
                    )

                    self.assertEqual(submitted.status_code, 200, submitted.text)
                    submitted_result = submitted.json()
                    self.assertEqual(submitted_result["task_id"], task_id)
                    self.assertEqual(submitted_result["interaction_type"], "build_started")
                    self.assertEqual(submitted_result["tool"], "codex")
                    self.assertEqual(submitted_result["app_name"], "대화 일정")
                    self.assertEqual(submitted_result["prepared_prompt"], edited_prompt)
                    self.assertEqual(
                        submitted_result["primary_user_flow"],
                        "공유 메시지에서 날짜와 장소를 확인한 뒤 사용자가 승인한 일정만 저장한다.",
                    )
                    self.assertIn("일정 검토 및 승인", submitted_result["key_screens"])
                    self.assertIn("사용자가 승인한 일정", submitted_result["stored_data"])
                    self.assertIn(
                        "사용자가 승인하기 전에는 일정이 저장되지 않아야 함",
                        submitted_result["acceptance_criteria"],
                    )
                    saved_task = app.state.db.get_task(task_id)
                    self.assertEqual(saved_task["app_name"], "대화 일정")
                    self.assertEqual(saved_task["build_request_prompt"], edited_prompt)
                    self.assertIn("날짜와 장소 추출", saved_task["normalized_prompt"])
                    codex_prompt = (Path(saved_task["workspace_path"]) / "prompt.md").read_text(encoding="utf-8")
                    self.assertIn("## 최종 사용자 확정 요청 (최우선)", codex_prompt)
                    self.assertIn(edited_prompt, codex_prompt)
                    self.assertNotIn("## 최초 사용자 입력 (참고)", codex_prompt)
                    saved_state = json.loads(saved_task["codex_result_json"])
                    self.assertEqual(saved_state["prepared_prompt"], edited_prompt)
                    self.assertEqual(
                        saved_state["conversation_state"]["final_generation_prompt"],
                        edited_prompt,
                    )
                    self.assertNotEqual(submitted_result.get("confirmation_action"), "submit_initial_prompt")

    def test_participant_api_key_is_logged_registered_and_excluded_from_agent_context(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            environment = {
                "BASE_PROJECT_PATH": str(root / "base"),
                "WORKSPACES_ROOT": str(root / "workspaces"),
                "DB_PATH": str(root / "tasks.db"),
                "APP_DATA_DB_PATH": str(root / "app_data.db"),
                "MOCK_CODEX": "1",
                "INTENT_AGENT_ENABLED": "1",
                "OPENAI_API_KEY": "agent-test-key",
                "APP_RUNTIME_OPENAI_API_KEY": "",
                "OPENWEATHER_API_KEY": "",
            }
            agent_result = {
                "mode": "build",
                "request_scope": "new_app",
                "app_name": "기상 안내",
                "effective_user_prompt": "OpenWeather API로 실시간 기상 정보를 조회한다.",
                "primary_user_flow": "질문을 입력하고 AI 답변을 확인한다.",
                "target_users": [],
                "key_screens": ["상담 화면"],
                "core_features": ["AI 상담"],
                "secondary_requirements": [],
                "secondary_scope_confirmed": True,
                "storage_mode": "none",
                "stored_data": [],
                "acceptance_criteria": ["실제 AI 답변이 표시되어야 한다."],
                "prebuild_requirements": [
                    {
                        "id": "weather",
                        "provider_id": "openweather",
                        "title": "OpenWeather API",
                        "type": "server_api_key",
                        "reason": "실제 AI 답변을 생성해야 합니다.",
                        "blocking": True,
                    }
                ],
                "use_previous_pending_request": False,
                "requires_existing_task_context": False,
                "reason": "앱 명세가 충분합니다.",
                "questions": [],
                "assistant_reply": "",
            }
            secret = "a" * 32

            def fake_workspace(_settings, task):
                workspace = root / "workspaces" / str(task["task_id"])
                project = workspace / "revisions" / "rev_0001" / "project"
                project.mkdir(parents=True, exist_ok=True)
                (workspace / "prompt.md").write_text(
                    render_prompt_md(task, _settings),
                    encoding="utf-8",
                )
                return workspace, project

            with patch.dict(os.environ, environment, clear=False), patch(
                "server.server.run_spec_clarification_agent",
                return_value=agent_result,
            ), patch(
                "server.server.build_task_workspace",
                side_effect=fake_workspace,
            ):
                app = create_app()
                with TestClient(app) as client:
                    first = client.post(
                        "/generate",
                        json={
                            "device_id": "credential-device",
                            "prompt": "OpenWeather API로 기상 안내 앱을 만들어줘",
                        },
                    )
                    self.assertEqual(first.status_code, 200, first.text)
                    self.assertEqual("recheck_prebuild_requirements", first.json()["confirmation_action"])
                    self.assertIn("이 채팅에 입력", first.json()["message"])
                    task_id = first.json()["task_id"]

                    invalid = client.post(
                        "/generate",
                        json={
                            "task_id": task_id,
                            "device_id": "credential-device",
                            "prompt": "short-key",
                        },
                    )
                    self.assertEqual(invalid.status_code, 200, invalid.text)
                    self.assertEqual("recheck_prebuild_requirements", invalid.json()["confirmation_action"])
                    self.assertIn("API 키 형식과 맞지 않아요", invalid.json()["summary"])
                    self.assertIn("API 키 형식과 맞지 않아요", invalid.json()["questions"][0])

                    registered = client.post(
                        "/generate",
                        json={
                            "task_id": task_id,
                            "device_id": "credential-device",
                            "prompt": secret,
                        },
                    )

                    self.assertEqual(registered.status_code, 200, registered.text)
                    self.assertEqual("submit_initial_prompt", registered.json()["confirmation_action"])
                    self.assertNotIn(secret, registered.text)
                    credentials = app.state.db.list_task_integration_credentials(task_id)
                    self.assertEqual(1, len(credentials))
                    self.assertEqual(secret, credentials[0]["credential_value"])
                    user_events = [
                        event
                        for event in app.state.db.list_events(task_id)
                        if event["actor"] == "user" and event["event_type"] == "user_message"
                    ]
                    self.assertEqual(secret, user_events[-1]["message_text"])
                    saved_task = app.state.db.get_task(task_id)
                    self.assertNotIn(secret, saved_task["codex_result_json"])
                    submitted = client.post(
                        "/generate",
                        json={
                            "task_id": task_id,
                            "device_id": "credential-device",
                            "prompt": registered.json()["prepared_prompt"],
                            "request_action": "submit_initial_prompt",
                        },
                    )
                    self.assertEqual(submitted.status_code, 200, submitted.text)
                    submitted_task = app.state.db.get_task(task_id)
                    codex_prompt = (Path(submitted_task["workspace_path"]) / "prompt.md").read_text(
                        encoding="utf-8"
                    )
                    self.assertNotIn(secret, codex_prompt)
                    self.assertIn("runtime_available: yes", codex_prompt)


if __name__ == "__main__":
    unittest.main()
