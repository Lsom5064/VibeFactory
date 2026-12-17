import base64
import binascii
import hashlib
import importlib
import json
import logging
import os
import queue
import re
import shlex
import shutil
import signal
import sqlite3
import subprocess
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Optional, cast

import httpx
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, Response

try:
    from .structured_agent_recovery import StructuredAgentFailure, run_request_with_recovery
except ImportError:
    from structured_agent_recovery import StructuredAgentFailure, run_request_with_recovery

try:
    from .apk_preparation import ApkPreparationProgress, MESSAGES as APK_PREPARATION_MESSAGES
except ImportError:
    from apk_preparation import ApkPreparationProgress, MESSAGES as APK_PREPARATION_MESSAGES

try:
    from .app_data_history import initialize_app_data_history, append_app_data_history
    from .client_request_logging import initialize_client_request_logging, register_client_request_logging_routes
except ImportError:
    from app_data_history import initialize_app_data_history, append_app_data_history
    from client_request_logging import initialize_client_request_logging, register_client_request_logging_routes

try:
    from .json_response_compression import JsonResponseCompressionMiddleware
except ImportError:
    from json_response_compression import JsonResponseCompressionMiddleware

try:
    from .ui_preview_policy import XML_UI_PREVIEW_POLICY
except ImportError:
    from ui_preview_policy import XML_UI_PREVIEW_POLICY

try:
    from .lint_recovery import LintValidationGuard
except ImportError:
    from lint_recovery import LintValidationGuard

try:
    from .api_models import (
        ApkDownloadStatusResponse,
        AppDataCreateRequest,
        AppDataUpdateRequest,
        AppLlmConfigRequest,
        AppLlmRuntimeRequest,
        DeviceInfoPayload,
        GenerateAttachmentPayload,
        GenerateRequest,
        GlobalAppLlmDefaultsRequest,
        RuntimeErrorReportRequest,
        TaskUpdateRequest,
        UiEditorDraftRequest,
        UiEditorImageRequest,
        UiEditorSubmitRequest,
        UiEditorBatchConfirmRequest,
    )
except ImportError:
    from api_models import (  # type: ignore[no-redef]
        ApkDownloadStatusResponse,
        AppDataCreateRequest,
        AppDataUpdateRequest,
        AppLlmConfigRequest,
        AppLlmRuntimeRequest,
        DeviceInfoPayload,
        GenerateAttachmentPayload,
        GenerateRequest,
        GlobalAppLlmDefaultsRequest,
        RuntimeErrorReportRequest,
        TaskUpdateRequest,
        UiEditorDraftRequest,
        UiEditorImageRequest,
        UiEditorSubmitRequest,
        UiEditorBatchConfirmRequest,
    )

try:
    from .codex_failure_diagnostics import (
        codex_failure_text,
        looks_like_codex_auth_error,
        looks_like_codex_quota_error,
        looks_like_codex_sandbox_error,
    )
except ImportError:
    from codex_failure_diagnostics import (  # type: ignore[no-redef]
        codex_failure_text,
        looks_like_codex_auth_error,
        looks_like_codex_quota_error,
        looks_like_codex_sandbox_error,
    )

try:
    from .codex_rate_limits import (
        CodexRateLimitSnapshot,
        CodexRateLimitWindow,
        fetch_codex_rate_limits,
        fetch_codex_rate_limits_via_app_server,
        fetch_codex_rate_limits_via_backend,
        parse_backend_rate_limit_window,
        parse_backend_rate_limits_payload,
        read_codex_auth_access_token,
    )
except ImportError:
    from codex_rate_limits import (  # type: ignore[no-redef]
        CodexRateLimitSnapshot,
        CodexRateLimitWindow,
        fetch_codex_rate_limits,
        fetch_codex_rate_limits_via_app_server,
        fetch_codex_rate_limits_via_backend,
        parse_backend_rate_limit_window,
        parse_backend_rate_limits_payload,
        read_codex_auth_access_token,
    )

try:
    from .build_recovery import STAGE_NAMES, diagnose_build_failure, render_build_repair_prompt, recovery_stop_message
except ImportError:
    from build_recovery import STAGE_NAMES, diagnose_build_failure, render_build_repair_prompt, recovery_stop_message

try:
    from .project_builder import (
        GENERATED_APK_SIDELOAD_VERSION_CODE,
        native_android_project_builder,
    )
except ImportError:
    from project_builder import (  # type: ignore[no-redef]
        GENERATED_APK_SIDELOAD_VERSION_CODE,
        native_android_project_builder,
    )

try:
    from .prebuild_requirements import (
        PREBUILD_REQUIREMENTS_POLICY,
        PUBLIC_DATA_ACCESS_POLICY,
        integration_catalog_prompt,
        client_build_environment_for_requirements,
        extract_participant_credential,
        format_prebuild_requirements,
        missing_blocking_requirements,
        pending_participant_credential_requirement,
        resolve_prebuild_requirements,
        requirement_snapshot,
        satisfied_setup_questions,
        server_openai_api_key,
    )
except ImportError:
    from prebuild_requirements import (  # type: ignore[no-redef]
        PREBUILD_REQUIREMENTS_POLICY,
        PUBLIC_DATA_ACCESS_POLICY,
        integration_catalog_prompt,
        client_build_environment_for_requirements,
        extract_participant_credential,
        format_prebuild_requirements,
        missing_blocking_requirements,
        pending_participant_credential_requirement,
        resolve_prebuild_requirements,
        requirement_snapshot,
        satisfied_setup_questions,
        server_openai_api_key,
    )

try:
    from .reference_attachments import (
        REFERENCE_IMAGE_MAX_DIMENSION,
        REFERENCE_IMAGE_MAX_SOURCE_BYTES,
        REFERENCE_IMAGE_MAX_STORED_BYTES,
        REFERENCE_PDF_MAX_BYTES,
        build_reference_image_summary,
        ensure_within_root,
        first_reference_image_attachment,
        infer_reference_image_suffix,
        normalize_reference_attachments,
        normalize_reference_image_base64,
        normalize_reference_image_name,
        optimize_reference_image_bytes,
        pydantic_model_to_dict,
        reference_attachment_event_payload,
        reference_attachments_summary,
        request_reference_attachments,
        resolve_task_artifact_path,
        resolve_workspace_path,
        save_reference_attachments,
        save_reference_file_attachment_result,
        save_reference_image_attachment_result,
    )
except ImportError:
    from reference_attachments import (  # type: ignore[no-redef]
        REFERENCE_IMAGE_MAX_DIMENSION,
        REFERENCE_IMAGE_MAX_SOURCE_BYTES,
        REFERENCE_IMAGE_MAX_STORED_BYTES,
        REFERENCE_PDF_MAX_BYTES,
        build_reference_image_summary,
        ensure_within_root,
        first_reference_image_attachment,
        infer_reference_image_suffix,
        normalize_reference_attachments,
        normalize_reference_image_base64,
        normalize_reference_image_name,
        optimize_reference_image_bytes,
        pydantic_model_to_dict,
        reference_attachment_event_payload,
        reference_attachments_summary,
        request_reference_attachments,
        resolve_task_artifact_path,
        resolve_workspace_path,
        save_reference_attachments,
        save_reference_file_attachment_result,
        save_reference_image_attachment_result,
    )

try:
    from .openai_model_policy import DEFAULT_APP_RUNTIME_MODEL, responses_model_parameters
except ImportError:
    from openai_model_policy import DEFAULT_APP_RUNTIME_MODEL, responses_model_parameters  # type: ignore[no-redef]

try:
    from .followup_process import run_followup_process
except ImportError:
    from followup_process import run_followup_process  # type: ignore[no-redef]

try:
    from .startup_validation import validate_startup_test_report, startup_test_failure_detail, startup_source_fingerprint, write_startup_stamp, has_valid_startup_stamp
except ImportError:
    from startup_validation import validate_startup_test_report, startup_test_failure_detail, startup_source_fingerprint, write_startup_stamp, has_valid_startup_stamp

try:
    from .server_settings import (
        GENERATED_APP_SIGNING_ENV_KEYS,
        Settings,
        build_subprocess_environment,
        install_uvicorn_access_log_query_filter,
        load_settings,
        sanitize_component,
        with_codex_reasoning_effort,
    )
except ImportError:
    from server_settings import (  # type: ignore[no-redef]
        GENERATED_APP_SIGNING_ENV_KEYS,
        Settings,
        build_subprocess_environment,
        install_uvicorn_access_log_query_filter,
        load_settings,
        sanitize_component,
        with_codex_reasoning_effort,
    )

try:
    from .ui_editor_server import (
        UiEditorFileTooLargeError,
        UiEditorInputError,
        UiEditorSecurityError,
        UiEditorXmlError,
        build_ui_editor_chat_context,
        build_ui_editor_codex_prompt,
        linked_ui_annotation_images,
        collect_ui_editor_source_context,
        list_layout_documents,
        load_layout_document,
        load_resource_bytes,
        resolve_revision_source,
        safe_layout_path,
        sha256_bytes,
        structural_xml_diff,
        validate_ui_annotation_xml,
        validate_ui_draft_xml,
    )
except ImportError:
    from ui_editor_server import (  # type: ignore[no-redef]
        UiEditorFileTooLargeError,
        UiEditorInputError,
        UiEditorSecurityError,
        UiEditorXmlError,
        build_ui_editor_chat_context,
        build_ui_editor_codex_prompt,
        linked_ui_annotation_images,
        collect_ui_editor_source_context,
        list_layout_documents,
        load_layout_document,
        load_resource_bytes,
        resolve_revision_source,
        safe_layout_path,
        sha256_bytes,
        structural_xml_diff,
        validate_ui_annotation_xml,
        validate_ui_draft_xml,
    )

try:
    from .ui_catalog import catalog_prompt_contract, ensure_valid_ui_catalog
except ImportError:
    from ui_catalog import catalog_prompt_contract, ensure_valid_ui_catalog  # type: ignore[no-redef]


PRIMARY_KEY_INSERT_MAX_ATTEMPTS = 4


def new_database_id() -> str:
    return uuid.uuid4().hex


def is_sqlite_primary_key_collision(
    error: sqlite3.IntegrityError,
    *,
    table_name: str,
    column_name: str,
) -> bool:
    message = " ".join(str(error).split()).lower()
    prefix = "unique constraint failed:"
    if not message.startswith(prefix):
        return False
    constrained_columns = {
        column.strip()
        for column in message[len(prefix):].split(",")
        if column.strip()
    }
    return f"{table_name}.{column_name}".lower() in constrained_columns


def insert_with_generated_primary_key(
    *,
    table_name: str,
    column_name: str,
    insert: Callable[[str], Any],
) -> str:
    for attempt in range(PRIMARY_KEY_INSERT_MAX_ATTEMPTS):
        candidate = new_database_id()
        try:
            insert(candidate)
            return candidate
        except sqlite3.IntegrityError as exc:
            if (
                not is_sqlite_primary_key_collision(
                    exc,
                    table_name=table_name,
                    column_name=column_name,
                )
                or attempt + 1 >= PRIMARY_KEY_INSERT_MAX_ATTEMPTS
            ):
                raise
    raise RuntimeError(f"failed to allocate primary key for {table_name}")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def utc_now_compact() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


CODEX_ENGINE_CONTACT_MESSAGE = (
    "앱 생성 서버의 작업 엔진이 요청을 완료하지 못했어요. "
    "같은 문제가 반복되면 담당자 이정민(000-0000-0000)에게 알려주세요."
)
CODEX_ENGINE_AUTH_MESSAGE = (
    "앱 생성 서버의 작업 엔진 인증을 확인하지 못해 요청을 진행하지 못했어요. "
    "담당자 이정민(000-0000-0000)에게 알려주세요."
)
CODEX_ENGINE_QUOTA_MESSAGE = (
    "현재 앱 생성 작업 엔진의 사용 한도가 초과되어 요청을 진행하지 못했어요. "
    "잠시 후 다시 시도하거나 담당자 이정민(000-0000-0000)에게 알려주세요."
)


def codex_engine_issue_from_logs(
    log_text: str,
    exit_code: Optional[int],
) -> Optional[tuple[str, str, str, str]]:
    if looks_like_codex_sandbox_error(log_text):
        return (
            "Error",
            "앱 생성 서버의 격리 실행 환경에서 파일 작업을 진행하지 못했어요. 서버 실행 설정을 확인해 주세요.",
            "codex_sandbox_error",
            "앱 생성 실행 환경",
        )
    if looks_like_codex_quota_error(log_text):
        return (
            "RateLimited",
            CODEX_ENGINE_QUOTA_MESSAGE,
            "codex_quota_exceeded",
            "앱 생성 한도",
        )
    if looks_like_codex_auth_error(log_text):
        return (
            "Error",
            CODEX_ENGINE_AUTH_MESSAGE,
            "codex_auth_error",
            "앱 생성 작업 엔진",
        )
    if exit_code not in (0, None):
        return (
            "Error",
            CODEX_ENGINE_CONTACT_MESSAGE,
            "codex_engine_error",
            "앱 생성 작업 엔진",
        )
    return None


def codex_engine_diagnostics(workspace_path: Path) -> str:
    return codex_failure_text(
        read_text_if_exists(workspace_path / "logs" / "codex_stdout.log", limit=None),
        read_text_if_exists(workspace_path / "logs" / "codex_stderr.log", limit=None),
    )


def should_attempt_server_side_build(
    *,
    result_exists: bool,
    identity_changed: bool,
    timed_out: bool,
    engine_issue: Optional[tuple[str, str, str, str]],
) -> bool:
    if result_exists:
        return identity_changed
    return not timed_out and engine_issue is None


def read_text_if_exists(path: Path, limit: Optional[int] = 20000) -> str:
    if not path.exists() or not path.is_file():
        return ""
    text = path.read_text(encoding="utf-8", errors="replace")
    if limit is None or limit <= 0:
        return text
    return text[-limit:]


def extract_codex_agent_message_jsonl(path: Path, max_messages: Optional[int] = 120) -> str:
    if not path.exists() or not path.is_file():
        return ""
    messages: list[str] = []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line.startswith("{") or not line.endswith("}"):
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if payload.get("type") != "item.completed":
                continue
            item = payload.get("item")
            if not isinstance(item, dict) or item.get("type") != "agent_message":
                continue
            messages.append(line)
            if max_messages is not None and max_messages > 0 and len(messages) > max_messages:
                messages = messages[-max_messages:]
    return "\n".join(messages)


def tail_lines(text: str, limit: int) -> list[str]:
    if not text:
        return []
    lines = [line for line in text.splitlines() if line.strip()]
    return lines[-limit:]


def sanitize_user_visible_text(text: str) -> str:
    if not text:
        return ""
    sanitized = text.replace("\r\n", "\n").replace("\r", "\n")
    sanitized = re.sub(r"(?i)codex", "작업 엔진", sanitized)
    sanitized = re.sub(r"logs/작업 엔진_stdout\.log", "작업 표준 출력 로그", sanitized)
    sanitized = re.sub(r"logs/작업 엔진_stderr\.log", "작업 오류 출력 로그", sanitized)
    return sanitized


@dataclass(frozen=True)
class IntentDecision:
    mode: str
    status: str
    tool: str
    message: str
    summary: str
    questions: list[str]
    reason: str
    request_scope: str
    requires_existing_task_context: bool
    app_name: str
    package_name: str
    normalized_prompt: str
    feature_points: list[str]
    primary_user_flow: str
    secondary_requirements: list[str]
    secondary_scope_confirmed: bool
    acceptance_criteria: list[str]
    effective_user_prompt: str
    used_previous_pending_prompt: bool
    confirmation_action: str = ""
    confirmation_payload: str = ""
    image_reference_summary: str = ""
    image_conflict_note: str = ""
    prepared_prompt: str = ""
    target_users: list[str] = field(default_factory=list)
    key_screens: list[str] = field(default_factory=list)
    storage_mode: str = "unspecified"
    stored_data: list[str] = field(default_factory=list)
    prebuild_requirements: list[dict[str, Any]] = field(default_factory=list)
    prebuild_requirements_analyzed: bool = False


@dataclass(frozen=True)
class CodexUsage:
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    reasoning_output_tokens: int
    total_tokens: int


@dataclass(frozen=True)
class TaskUsageRecord:
    source: str
    model: str
    input_tokens: Optional[int]
    cached_input_tokens: Optional[int]
    output_tokens: Optional[int]
    cached_output_tokens: Optional[int]
    reasoning_output_tokens: Optional[int]
    total_tokens: Optional[int]
    status: str
    raw_output_text: str = ""
    payload: Optional[dict[str, Any]] = None


def normalize_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def normalize_task_app_name(value: str) -> str:
    return normalize_whitespace(value)[:80].strip()


def contains_korean_text(value: str) -> bool:
    return bool(re.search(r"[가-힣]", value))


def korean_text_or_fallback(value: str, fallback: str) -> str:
    normalized = normalize_whitespace(value)
    return normalized if contains_korean_text(normalized) else fallback


def nonblank_text_or_fallback(value: str, fallback: str) -> str:
    normalized = normalize_whitespace(value)
    return normalized if normalized else fallback


def serialize_device_info(device_info: Optional[DeviceInfoPayload | dict[str, Any]]) -> dict[str, Any]:
    if isinstance(device_info, DeviceInfoPayload):
        payload = pydantic_model_to_dict(device_info)
    elif isinstance(device_info, dict):
        payload = dict(device_info)
    else:
        return {}

    sensors = payload.get("sensors")
    payload["sensors"] = [str(item).strip() for item in sensors] if isinstance(sensors, list) else []
    for key in ("model",):
        payload[key] = str(payload.get(key) or "").strip()
    for key in ("sdk", "width", "height"):
        try:
            payload[key] = int(payload.get(key) or 0)
        except (TypeError, ValueError):
            payload[key] = 0
    if not payload.get("model"):
        return {}
    return payload


def render_device_info_summary(device_info: Optional[dict[str, Any]]) -> str:
    info = serialize_device_info(device_info)
    if not info:
        return "(없음)"
    sensor_count = len(info.get("sensors") or [])
    return f"{info.get('model')} / Android SDK {info.get('sdk')} / {info.get('width')}x{info.get('height')} / sensors {sensor_count}개"


def extract_response_output_text(payload: dict[str, Any]) -> str:
    output_text = payload.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text.strip()

    output_items = payload.get("output")
    if not isinstance(output_items, list):
        return ""

    for item in output_items:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        content_items = item.get("content")
        if not isinstance(content_items, list):
            continue
        for content_item in content_items:
            if not isinstance(content_item, dict):
                continue
            if content_item.get("type") == "output_text":
                text = content_item.get("text")
                if isinstance(text, str) and text.strip():
                    return text.strip()
    return ""


def parse_response_usage_payload(payload: dict[str, Any]) -> dict[str, Optional[int]]:
    raw_usage_payload = payload.get("usage")
    usage_payload: dict[str, Any] = raw_usage_payload if isinstance(raw_usage_payload, dict) else {}
    raw_input_details = usage_payload.get("input_tokens_details")
    input_details: dict[str, Any] = raw_input_details if isinstance(raw_input_details, dict) else {}
    raw_output_details = usage_payload.get("output_tokens_details")
    output_details: dict[str, Any] = raw_output_details if isinstance(raw_output_details, dict) else {}

    def as_optional_int(value: Any) -> Optional[int]:
        if value in (None, ""):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    input_tokens = as_optional_int(usage_payload.get("input_tokens"))
    cached_input_tokens = as_optional_int(
        input_details.get(
            "cached_tokens",
            input_details.get("cached_input_tokens", usage_payload.get("cached_input_tokens")),
        )
    )
    output_tokens = as_optional_int(usage_payload.get("output_tokens"))
    cached_output_tokens = as_optional_int(
        output_details.get("cached_tokens", output_details.get("cached_output_tokens", usage_payload.get("cached_output_tokens")))
    )
    reasoning_output_tokens = as_optional_int(
        output_details.get(
            "reasoning_tokens",
            output_details.get("reasoning_output_tokens", usage_payload.get("reasoning_output_tokens")),
        )
    )
    total_tokens = as_optional_int(usage_payload.get("total_tokens"))
    if total_tokens is None and (input_tokens is not None or output_tokens is not None):
        total_tokens = int(input_tokens or 0) + int(output_tokens or 0)
    return {
        "input_tokens": input_tokens,
        "cached_input_tokens": cached_input_tokens,
        "output_tokens": output_tokens,
        "cached_output_tokens": cached_output_tokens,
        "reasoning_output_tokens": reasoning_output_tokens,
        "total_tokens": total_tokens,
    }


def slugify_package_segment(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", ".", value.lower())
    cleaned = cleaned.strip(".")
    segments = [segment for segment in cleaned.split(".") if segment]
    if not segments:
        return "customapp"
    if segments[0][0].isdigit():
        segments[0] = f"app{segments[0]}"
    return ".".join(segments[:4])


def extract_explicit_app_name(prompt: str) -> str:
    patterns = (
        (r'[\"“”\'"]([^"\n]{2,40}?)[\"“”\'"]\s*(?:앱|어플|application)', True),
        (r'(?:앱 이름|애플리케이션 이름|서비스 이름)[은는:\s]+([A-Za-z0-9가-힣 _-]{2,40})', True),
        (r'([A-Za-z0-9가-힣 _-]{2,30})\s*(?:앱|어플)(?:을|를|으로|로)?', False),
    )
    for pattern, is_explicit_label in patterns:
        match = re.search(pattern, prompt, re.IGNORECASE)
        if not match:
            continue
        candidate = normalize_whitespace(match.group(1)).strip(" -")
        if not is_explicit_label and any(
            token in candidate
            for token in ("만들", "정리", "수 있는", "기능", "화면", "추가", "변경", "해당 정보")
        ):
            continue
        if candidate and len(candidate) <= 24:
            return candidate
    return ""


def normalize_app_topic_candidate(value: str) -> str:
    candidate = normalize_whitespace(value)
    if not candidate:
        return ""
    candidate = re.sub(r"\b(json|yaml|schema|output|agent|prompt)\b", "", candidate, flags=re.IGNORECASE)
    candidate = re.sub(r"(다른\s*agent.*$|다른\s*에이전트.*$|json.*$|yaml.*$|스키마.*$|포맷.*$)", "", candidate, flags=re.IGNORECASE)
    candidate = re.sub(r"(앱|어플|application|서비스|프로그램)(을|를|으로|로)?", "", candidate, flags=re.IGNORECASE)
    candidate = re.sub(r"(만들어줘|생성해줘|개발해줘|구현해줘|빌드해줘|정리해줘|추천해줘|도와줘)$", "", candidate)
    candidate = re.sub(r"^(사용자가|유저가|사진을|사진으로|이미지로)\s+", "", candidate)
    candidate = candidate.strip(" .,!?:;-")
    return normalize_whitespace(candidate)


def infer_descriptive_app_name(prompt: str) -> str:
    raw_parts = re.split(r"[\n\r]+|[.?!]| 그리고 |, 그리고 |, 또한 | 및 |,", prompt)
    for raw_part in raw_parts:
        candidate = normalize_app_topic_candidate(raw_part)
        if not candidate:
            continue
        if len(candidate) < 2:
            continue
        if any(token in candidate for token in ("요청", "명세", "형식", "출력", "전달")):
            continue
        if len(candidate) <= 14:
            return candidate
        shortened = candidate[:14].strip()
        if shortened:
            return shortened
    return ""


def infer_app_name(prompt: str) -> str:
    explicit = extract_explicit_app_name(prompt)
    if explicit:
        return explicit
    descriptive = infer_descriptive_app_name(prompt)
    if descriptive:
        return descriptive
    return "요청 앱"


def infer_package_name(app_name: str, task_id: str) -> str:
    slug = slugify_package_segment(app_name)
    task_suffix = re.sub(r"[^a-z0-9]+", "", task_id[:8].lower()) or "task"
    segments = [segment for segment in slug.split(".") if segment]
    if not segments:
        segments = ["customapp"]
    segments[-1] = f"{segments[-1]}{task_suffix}"
    return f"kr.ac.kangwon.hai.generated.{'.'.join(segments[:4])}"


def extract_feature_points(prompt: str) -> list[str]:
    raw_parts = re.split(r"[\n\r]+|[.?!]| 그리고 |, 그리고 |, 또한 | 및 ", prompt)
    features: list[str] = []
    seen: set[str] = set()
    for raw_part in raw_parts:
        part = normalize_whitespace(raw_part)
        if len(part) < 4:
            continue
        if part in seen:
            continue
        seen.add(part)
        features.append(part)
    if not features:
        return [normalize_whitespace(prompt)]
    return features[:6]


def looks_like_question(prompt: str) -> bool:
    lowered = prompt.lower()
    return (
        "?" in prompt
        or prompt.strip().endswith("요")
        and any(token in lowered for token in ("가능", "어떻게", "왜", "무엇", "설명", "차이", "추천", "알려"))
        or any(token in lowered for token in ("가능해", "될까", "어떻게", "왜", "무엇", "설명해", "알려줘", "추천해"))
    )


def looks_like_build_request(prompt: str, existing_task: bool) -> bool:
    lowered = prompt.lower()
    build_tokens = (
        "앱", "어플", "application", "apk", "flutter", "안드로이드", "android",
        "만들", "생성", "구현", "개발", "빌드", "수정", "추가", "변경", "화면", "기능", "디자인", "ui"
    )
    if any(token in lowered for token in build_tokens):
        return True
    if existing_task and any(token in lowered for token in ("바꿔", "고쳐", "수정", "추가", "다시", "반영", "변경")):
        return True
    return False


def looks_like_existing_app_reference(prompt: str) -> bool:
    lowered = prompt.lower()
    explicit_tokens = (
        "기존 앱", "기존 어플", "이전 앱", "저번 앱", "아까 만든 앱", "전에 만든 앱",
        "이미 만든 앱", "만들어둔 앱", "기존 작업", "이 앱 수정", "그 앱 수정", "업데이트해줘",
    )
    if any(token in lowered for token in explicit_tokens):
        return True
    return (
        "수정" in lowered or "변경" in lowered or "추가" in lowered or "업데이트" in lowered
    ) and any(token in lowered for token in ("기존", "이전", "저번", "아까", "이미 만든", "만들어둔", "그 앱", "이 앱"))


def looks_like_generic_confirmation(prompt: str) -> bool:
    normalized = normalize_whitespace(prompt).lower()
    generic_confirmations = {
        "네",
        "예",
        "응",
        "어",
        "어.",
        "좋아",
        "좋습니다",
        "진행",
        "계속",
        "시작",
        "시작해줘",
        "진행해줘",
        "계속해줘",
        "네 진행해줘",
        "네 시작해줘",
        "네, 진행해줘",
        "네, 시작해줘",
        "네 이 내용으로 앱 생성을 시작해줘",
        "네, 이 내용으로 앱 생성을 시작해줘",
    }
    return normalized in generic_confirmations


def looks_like_runtime_repair_request(prompt: str) -> bool:
    normalized = normalize_whitespace(prompt)
    lowered = normalized.lower()
    return (
        "런타임 오류" in normalized
        and "stack_trace:" in lowered
        and "package_name:" in lowered
        and "error_summary:" in lowered
    )


def looks_like_structured_agent_spec_prompt(prompt: str) -> bool:
    normalized = normalize_whitespace(prompt)
    lowered = normalized.lower()
    if looks_like_question(prompt):
        return False
    structure_markers = (
        "json", "yaml", "output", "출력", "포맷", "형식", "schema", "스키마",
        "agent", "에이전트", "전달", "프롬프트", "system prompt", "instruction",
    )
    if not any(marker in lowered for marker in structure_markers):
        return False
    app_spec_markers = (
        "앱", "어플", "application", "apk", "flutter", "안드로이드", "android",
        "기능", "화면", "로그인", "저장", "통계", "기록", "gps", "사진", "메모",
        "체크리스트", "카메라", "지도", "타이머", "가계부", "일정", "운동",
    )
    has_feature_shape = any(token in normalized for token in ("\n", "-", "•", ","))
    return (
        looks_like_build_request(prompt, existing_task=False)
        or has_feature_shape
        or any(marker in lowered for marker in app_spec_markers)
    )


def decision_ui_flags(decision: "IntentDecision") -> dict[str, Any]:
    confirmation_pending = bool(decision.confirmation_action)
    if decision.mode == "ask_confirmation" and decision.confirmation_action == "submit_initial_prompt":
        return {
            "interaction_type": "needs_initial_prompt_review",
            "render_mode": "prompt_review_bubble",
            "requires_user_input": False,
            "requires_confirmation": True,
            "pending_decision_reason": "initial_prompt_review",
            "suppress_assistant_bubble": False,
        }
    if decision.mode == "build":
        return {
            "interaction_type": "build_started",
            "render_mode": "status_only",
            "requires_user_input": False,
            "requires_confirmation": False,
            "pending_decision_reason": "",
            "suppress_assistant_bubble": True,
        }
    if decision.mode == "ask_confirmation" and confirmation_pending:
        return {
            "interaction_type": "needs_prebuild_confirmation",
            "render_mode": "confirmation_bubble",
            "requires_user_input": False,
            "requires_confirmation": True,
            "pending_decision_reason": "prebuild_confirmation",
            "suppress_assistant_bubble": True,
        }
    if decision.mode == "ask_confirmation":
        return {
            "interaction_type": "needs_clarification",
            "render_mode": "assistant_message",
            "requires_user_input": True,
            "requires_confirmation": False,
            "pending_decision_reason": "clarification",
            "suppress_assistant_bubble": False,
        }
    return {
        "interaction_type": "answer_only",
        "render_mode": "assistant_message",
        "requires_user_input": False,
        "requires_confirmation": False,
        "pending_decision_reason": "",
        "suppress_assistant_bubble": False,
    }


def questions_accept_generic_confirmation(questions: list[str]) -> bool:
    confirmation_markers = (
        "진행할까요",
        "진행할까",
        "계속할까요",
        "계속할까",
        "시작할까요",
        "시작할까",
        "빼고 진행할까요",
        "제외하고 진행할까요",
        "괜찮을까요",
    )
    return any(any(marker in question for marker in confirmation_markers) for question in questions)


def make_answer_message(prompt: str) -> str:
    normalized = normalize_whitespace(prompt)
    if "무엇을 할 수" in normalized or "뭐가 가능" in normalized:
        return "이 서버는 네이티브 Android 앱 생성을 위한 작업을 처리해요. 원하는 화면, 기능, 앱 분위기를 말해주면 실제 APK 빌드까지 이어갈 수 있어요."
    return "이 메시지는 바로 앱 빌드로 보내기보다 먼저 대화로 정리하는 편이 좋아 보여요. 원하는 앱의 목적, 핵심 화면, 꼭 필요한 기능을 조금 더 구체적으로 알려주세요."


def build_clarification_questions(prompt: str) -> list[str]:
    return ["이 앱에서 사용자가 수행할 핵심 동작과 원하는 결과를 조금 더 알려주세요."]


def build_existing_task_reference_questions() -> list[str]:
    return [
        "수정할 기존 앱 대화에서 다시 요청해 주세요.",
        "새 앱으로 진행하려면 새로 만들 앱 요구사항이라고 명확히 적어 주세요.",
    ]


def normalize_acceptance_criteria(items: Optional[list[Any]]) -> list[str]:
    criteria: list[str] = []
    seen: set[str] = set()
    for item in items or []:
        text = normalize_whitespace(str(item or ""))
        if not text:
            continue
        text = re.sub(r"^[-*•]\s*", "", text).strip()
        text = text.strip(" .,!?:;-")
        if not text or text in seen:
            continue
        seen.add(text)
        criteria.append(text)
        if len(criteria) >= 8:
            break
    return criteria


def infer_acceptance_criteria(prompt: str, feature_points: list[str]) -> list[str]:
    criteria = [
        f"{normalize_whitespace(feature)} 기능이 요청한 조건대로 실제로 동작해야 함"
        for feature in feature_points[:6] if normalize_whitespace(feature)
    ]
    criteria.append("사용자가 지정한 동작과 데이터 출처를 보존하고 결과를 더미 데이터로 대체하지 않아야 함")
    return criteria


def normalize_secondary_requirements(items: Optional[list[Any]]) -> list[str]:
    requirements: list[str] = []
    seen: set[str] = set()
    for item in items or []:
        text = normalize_whitespace(str(item or ""))
        if not text:
            continue
        text = re.sub(r"^[-*•]\s*", "", text).strip()
        text = text.strip(" .,!?:;-")
        if not text or text in {"없음", "없어요", "없습니다"}:
            continue
        if text in seen:
            continue
        seen.add(text)
        requirements.append(text)
        if len(requirements) >= 5:
            break
    return requirements


def normalize_prompt_items(items: Optional[list[Any]], *, max_items: int) -> list[str]:
    values: list[str] = []
    seen: set[str] = set()
    for item in items or []:
        text = normalize_whitespace(str(item or ""))
        text = re.sub(r"^[-*•]\s*", "", text).strip(" .,!?:;-")
        if not text or text in seen:
            continue
        seen.add(text)
        values.append(text)
        if len(values) >= max_items:
            break
    return values


def normalize_target_users(items: Optional[list[Any]]) -> list[str]:
    generic_audiences = {
        "일반 사용자",
        "모든 사용자",
        "일반 android 사용자",
        "일반 android 스마트폰 사용자",
        "android 스마트폰 사용자",
        "스마트폰 사용자",
    }
    return [
        item
        for item in normalize_prompt_items(items, max_items=5)
        if item.lower() not in generic_audiences
    ]


def normalize_storage_mode(value: Any) -> str:
    normalized = normalize_whitespace(str(value or "")).lower()
    aliases = {
        "none": "none",
        "없음": "none",
        "local": "local",
        "로컬": "local",
        "기기": "local",
        "server": "server",
        "서버": "server",
        "cloud": "server",
        "클라우드": "server",
        "unspecified": "unspecified",
        "미정": "unspecified",
    }
    return aliases.get(normalized, "unspecified")


def infer_key_screens(prompt: str, feature_points: list[str]) -> list[str]:
    normalized = normalize_whitespace(prompt)
    screen_names: list[str] = []
    explicit_patterns = (
        r"([가-힣A-Za-z0-9 ]{2,20}(?:화면|페이지|탭|대시보드|달력|목록))",
    )
    for pattern in explicit_patterns:
        for match in re.finditer(pattern, normalized):
            candidate = normalize_whitespace(match.group(1)).strip(" .,!?:;-")
            if candidate and candidate not in screen_names:
                screen_names.append(candidate)
            if len(screen_names) >= 6:
                return screen_names
    return normalize_prompt_items(feature_points[:4], max_items=4)


def infer_primary_user_flow(prompt: str, feature_points: list[str], app_name: str) -> str:
    clauses = build_summary_clauses(feature_points, app_name)
    if clauses:
        return normalize_whitespace(", ".join(clauses[:2]))
    first_line = (
        prompt.replace("\r\n", "\n")
        .replace("\r", "\n")
        .split("\n")[0]
        .strip()
    )
    return normalize_whitespace(first_line)


def build_normalized_prompt(
    app_name: str,
    package_name: str,
    prompt: str,
    feature_points: list[str],
    primary_user_flow: str = "",
    secondary_requirements: Optional[list[str]] = None,
    acceptance_criteria: Optional[list[str]] = None,
) -> str:
    lines = [
        f"- 목표 앱 이름: {app_name}",
        f"- Android package name: {package_name}",
        "- 구현 대상: Kotlin과 XML 기반 네이티브 Android 앱",
        f"- 1차 핵심 흐름: {normalize_whitespace(primary_user_flow) or '(미정)'}",
        "- 2차 고도화 요구:",
    ]
    normalized_secondary = normalize_secondary_requirements(secondary_requirements)
    if normalized_secondary:
        lines.extend(f"  - {item}" for item in normalized_secondary)
    else:
        lines.append("  - 없음 또는 미정")
    lines.extend(
        [
        "- 핵심 요구사항:",
        ]
    )
    lines.extend(f"  - {feature}" for feature in feature_points)
    normalized_criteria = normalize_acceptance_criteria(acceptance_criteria)
    if normalized_criteria:
        lines.extend(
            [
                "",
                "## 빌드 성공 조건",
            ]
        )
        lines.extend(f"- {criterion}" for criterion in normalized_criteria)
    lines.extend(
        [
            "",
            "## 원본 사용자 요청",
            prompt.strip(),
        ]
    )
    return "\n".join(lines).strip()


def merge_clarification_into_prompt(pending_prompt: str, answer_prompt: str) -> str:
    pending = normalize_whitespace(pending_prompt)
    answer = normalize_whitespace(answer_prompt)
    if not pending:
        return answer
    if not answer or answer in pending:
        return pending
    return f"{pending}\n- 추가 명세: {answer}"


def looks_like_substantive_clarification_answer(prompt: str) -> bool:
    normalized = normalize_whitespace(prompt)
    if len(normalized) < 6:
        return False
    if looks_like_generic_confirmation(normalized):
        return False
    if looks_like_question(normalized):
        return False
    return True


def should_preserve_unbuilt_new_app_scope(
    *,
    existing_workspace_ready: bool,
    previous_conversation_state: Optional[dict[str, Any]],
    prompt: str,
    used_previous_pending_prompt: bool,
) -> bool:
    if existing_workspace_ready:
        return False
    previous_state = previous_conversation_state or {}
    previous_request_scope = normalize_whitespace(str(previous_state.get("request_scope") or ""))
    if previous_request_scope not in {"new_app", "non_app_request"}:
        return False
    pending_prompt = normalize_whitespace(str(previous_state.get("pending_user_prompt") or ""))
    latest_effective_user_prompt = normalize_whitespace(str(previous_state.get("latest_effective_user_prompt") or ""))
    initial_user_prompt = normalize_whitespace(str(previous_state.get("initial_user_prompt") or ""))
    has_unbuilt_request_context = bool(pending_prompt or latest_effective_user_prompt or initial_user_prompt)
    if not has_unbuilt_request_context:
        return False
    if looks_like_existing_app_reference(prompt):
        return False
    return used_previous_pending_prompt or bool(previous_state.get("awaiting_confirmation")) or bool(previous_state.get("analysis_failed"))


def effective_followup_request_scope(
    previous_request_scope: str,
    *,
    existing_workspace_ready: bool,
) -> str:
    if previous_request_scope:
        return previous_request_scope
    return "existing_app_modification" if existing_workspace_ready else "new_app"


def build_summary_clauses(feature_points: list[str], app_name: str) -> list[str]:
    clauses: list[str] = []
    seen: set[str] = set()
    skip_patterns = (
        "앱 만들어줘",
        "앱 생성해줘",
        "앱 빌드해줘",
        "앱 개발해줘",
        "앱 구현해줘",
        "앱 수정해줘",
        "앱 추가해줘",
        "어플 만들어줘",
    )
    for feature in feature_points:
        clause = normalize_whitespace(feature)
        if not clause or any(token in clause for token in skip_patterns):
            continue
        clause = re.sub(r"^[-*•]\s*", "", clause).strip()
        clause = re.sub(r"(해줘|해주세요|해 줘|해 주세요)$", "", clause).strip()
        clause = re.sub(r"(으로 해|로 해|으로 구성해|로 구성해)$", "", clause).strip()
        clause = clause.strip(" .,!?:;-")
        if not clause or clause == app_name:
            continue

        normalized_clause = clause
        normalized_clause = normalized_clause.strip(" .,!?:;-")
        if not normalized_clause or normalized_clause in seen:
            continue
        seen.add(normalized_clause)
        clauses.append(normalized_clause)
        if len(clauses) >= 3:
            break
    return clauses


def append_object_particle_korean(value: str) -> str:
    normalized = normalize_whitespace(value)
    if not normalized:
        return value
    last_char = normalized[-1]
    code = ord(last_char)
    if 0xAC00 <= code <= 0xD7A3:
        has_final_consonant = (code - 0xAC00) % 28 != 0
        return f"{normalized}{'을' if has_final_consonant else '를'}"
    return f"{normalized}을"


def summarize_user_flow_clause(text: str) -> str:
    clause = normalize_whitespace(text)
    if not clause:
        return ""
    replacements = (
        ("사용자는 ", ""),
        ("선택한 범위는 ", ""),
        ("1차 핵심 흐름은 ", ""),
        ("2차 고도화 요구는 ", ""),
        ("우선 구현한다", "먼저 구현"),
        ("우선 구현해요", "먼저 구현"),
    )
    for source, target in replacements:
        clause = clause.replace(source, target)
    meta_patterns = (
        r"^A안으로[,. ]*",
        r"^B안으로[,. ]*",
        r"^A안[,: ]*",
        r"^B안[,: ]*",
        r"^사용자는 .* 원한다[,. ]*",
    )
    for pattern in meta_patterns:
        clause = re.sub(pattern, "", clause).strip()
    clause = re.sub(r"(을|를)?\s*원한다$", "", clause).strip()
    clause = re.sub(r"(을|를)?\s*원해요$", "", clause).strip()
    clause = re.sub(r"(합니다|해요|한다)$", "", clause).strip()
    clause = clause.strip(" .,!?:;-")
    return clause


def build_build_summary(
    app_name: str,
    feature_points: list[str],
    *,
    existing_task: bool,
    primary_user_flow: str = "",
    secondary_requirements: Optional[list[str]] = None,
) -> str:
    app_label = app_name if app_name and app_name != "맞춤 앱" else "요청하신 앱"
    if len(app_label) <= 1 or app_label in {"이", "그", "저"}:
        app_label = "앱"
    app_object = append_object_particle_korean(app_label)
    intro = f"기존 {app_object} 수정할게요." if existing_task else f"{app_object} 만들게요."
    clauses: list[str] = []
    seen: set[str] = set()

    primary_clause = summarize_user_flow_clause(primary_user_flow)
    if primary_clause and primary_clause not in seen:
        seen.add(primary_clause)
        clauses.append(primary_clause)

    for item in normalize_secondary_requirements(secondary_requirements):
        clause = summarize_user_flow_clause(item)
        if not clause or clause in seen:
            continue
        seen.add(clause)
        clauses.append(clause)
        if len(clauses) >= 3:
            break

    if not clauses:
        clauses = build_summary_clauses(feature_points, app_name)
    if not clauses:
        return intro
    if existing_task:
        return f"{intro} 이번 수정은 {', '.join(clauses)}를 반영해요."
    return f"{intro} 주요 기능은 {', '.join(clauses)}예요."


def build_codex_followup_build_summary(
    app_name: str,
    change_summary: str,
    user_prompt: str,
) -> str:
    app_label = app_name if app_name and app_name != "맞춤 앱" else "요청하신 앱"
    if len(app_label) <= 1 or app_label in {"이", "그", "저"}:
        app_label = "앱"
    intro = f"기존 {append_object_particle_korean(app_label)} 수정할게요."
    fallback = f"{intro} 요청한 변경 내용을 현재 앱의 구성에 맞게 반영해요."
    sanitized = normalize_whitespace(sanitize_codex_followup_user_text(change_summary))
    if not sanitized:
        return fallback
    normalized_summary = re.sub(r"[\s\"'`.,!?]+", "", sanitized).lower()
    normalized_prompt = re.sub(
        r"[\s\"'`.,!?]+",
        "",
        normalize_whitespace(user_prompt),
    ).lower()
    if normalized_prompt and normalized_prompt in normalized_summary:
        return fallback
    if sanitized.startswith(("기존 ", "현재 앱", "요청하신 앱")):
        return sanitized
    return f"{intro} {sanitized}"


def build_intent_decision(
    *,
    mode: str,
    task_id: str,
    existing_task: bool,
    existing_workspace_ready: bool = False,
    user_prompt: str,
    effective_user_prompt: Optional[str] = None,
    questions: Optional[list[str]] = None,
    reason: str = "",
    used_previous_pending_prompt: bool = False,
    request_scope: Optional[str] = None,
    requires_existing_task_context: bool = False,
    assistant_message: str = "",
    suggested_app_name: str = "",
    primary_user_flow: str = "",
    secondary_requirements: Optional[list[str]] = None,
    secondary_scope_confirmed: bool = False,
    acceptance_criteria: Optional[list[str]] = None,
    image_reference_summary: str = "",
    image_conflict_note: str = "",
    user_visible_summary: str = "",
    core_features: Optional[list[str]] = None,
    target_users: Optional[list[str]] = None,
    key_screens: Optional[list[str]] = None,
    storage_mode: str = "unspecified",
    stored_data: Optional[list[str]] = None,
    prebuild_requirements: Optional[list[dict[str, Any]]] = None,
) -> IntentDecision:
    raw_effective_prompt = effective_user_prompt or user_prompt
    effective_prompt = normalize_whitespace(raw_effective_prompt)
    normalized_user_prompt = normalize_whitespace(user_prompt)
    feature_points = normalize_prompt_items(core_features, max_items=8) or extract_feature_points(raw_effective_prompt)
    app_name = normalize_whitespace(suggested_app_name)
    if app_name in {"맞춤 앱", "요청 앱", "새 앱", "앱"}:
        app_name = ""
    if not app_name:
        app_name = infer_app_name(effective_prompt)
    package_name = infer_package_name(app_name, task_id)
    resolved_primary_user_flow = normalize_whitespace(primary_user_flow) or infer_primary_user_flow(raw_effective_prompt, feature_points, app_name)
    resolved_secondary_requirements = normalize_secondary_requirements(secondary_requirements)
    resolved_acceptance_criteria = normalize_acceptance_criteria(acceptance_criteria)
    resolved_target_users = normalize_target_users(target_users)
    resolved_key_screens = normalize_prompt_items(key_screens, max_items=6) or infer_key_screens(
        raw_effective_prompt,
        feature_points,
    )
    resolved_storage_mode = normalize_storage_mode(storage_mode)
    resolved_stored_data = normalize_prompt_items(stored_data, max_items=6)
    resolved_prebuild_requirements = [
        dict(item)
        for item in (prebuild_requirements or [])
        if isinstance(item, dict)
    ][:8]
    if mode in {"build", "ask_confirmation"} and not resolved_acceptance_criteria:
        resolved_acceptance_criteria = infer_acceptance_criteria(raw_effective_prompt, feature_points)
    resolved_request_scope = request_scope or ("existing_app_modification" if existing_task else "new_app")
    if mode == "answer_question":
        answer_message = assistant_message or make_answer_message(user_prompt)
        answer_request_scope = resolved_request_scope
        if answer_request_scope not in {"new_app", "existing_app_modification"}:
            answer_request_scope = "non_app_request"
        return IntentDecision(
            mode="answer_question",
            status="Pending Decision",
            tool="answer_question",
            message=answer_message,
            summary="",
            questions=[],
            reason=reason or "질문 또는 상담으로 해석됐어요.",
            request_scope=answer_request_scope,
            requires_existing_task_context=False,
            app_name="",
            package_name="",
            normalized_prompt=normalized_user_prompt,
            feature_points=extract_feature_points(user_prompt),
            primary_user_flow="",
            secondary_requirements=[],
            secondary_scope_confirmed=False,
            acceptance_criteria=[],
            effective_user_prompt=effective_prompt,
            used_previous_pending_prompt=used_previous_pending_prompt,
            confirmation_action="",
            confirmation_payload="",
            image_reference_summary=image_reference_summary,
            image_conflict_note=image_conflict_note,
            target_users=[],
            key_screens=[],
            storage_mode="unspecified",
            stored_data=[],
            prebuild_requirements=[],
        )
    if mode == "build":
        continue_existing_app = resolved_request_scope == "existing_app_modification"
        explicit_summary = normalize_whitespace(user_visible_summary)
        if continue_existing_app:
            summary = explicit_summary or build_build_summary(
                app_name,
                feature_points,
                existing_task=True,
                primary_user_flow=resolved_primary_user_flow,
                secondary_requirements=resolved_secondary_requirements,
            )
            message = ""
        else:
            summary = explicit_summary or build_build_summary(
                app_name,
                feature_points,
                existing_task=False,
                primary_user_flow=resolved_primary_user_flow,
                secondary_requirements=resolved_secondary_requirements,
            )
            message = ""
        return IntentDecision(
            mode="build",
            status="Queued",
            tool="codex",
            message=message,
            summary=summary,
            questions=[],
            reason=reason,
            request_scope=resolved_request_scope,
            requires_existing_task_context=requires_existing_task_context,
            app_name=app_name,
            package_name=package_name,
            normalized_prompt=build_normalized_prompt(
                app_name,
                package_name,
                effective_prompt,
                feature_points,
                resolved_primary_user_flow,
                resolved_secondary_requirements,
                resolved_acceptance_criteria,
            ),
            feature_points=feature_points,
            primary_user_flow=resolved_primary_user_flow,
            secondary_requirements=resolved_secondary_requirements,
            secondary_scope_confirmed=secondary_scope_confirmed,
            acceptance_criteria=resolved_acceptance_criteria,
            effective_user_prompt=effective_prompt,
            used_previous_pending_prompt=used_previous_pending_prompt,
            confirmation_action="",
            confirmation_payload="",
            image_reference_summary=image_reference_summary,
            image_conflict_note=image_conflict_note,
            target_users=resolved_target_users,
            key_screens=resolved_key_screens,
            storage_mode=resolved_storage_mode,
            stored_data=resolved_stored_data,
            prebuild_requirements=resolved_prebuild_requirements,
            prebuild_requirements_analyzed=prebuild_requirements is not None,
        )
    clarification_questions = questions or build_clarification_questions(effective_prompt)
    clarification_message = "수정을 시작하기 전에 몇 가지만 확인할게요." if resolved_request_scope == "existing_app_modification" else "앱 생성을 시작하기 전에 몇 가지만 확인할게요."
    clarification_summary = "수정 방향은 파악됐지만, 바로 반영하기엔 명세가 조금 더 필요해요." if resolved_request_scope == "existing_app_modification" else "앱 목적은 파악됐지만, 바로 빌드하기엔 명세가 조금 더 필요해요."
    return IntentDecision(
        mode="ask_confirmation",
        status="Pending Decision",
        tool="ask_confirmation",
        message=clarification_message,
        summary=clarification_summary,
        questions=clarification_questions,
        reason=reason or "핵심 화면이나 필수 기능처럼 빌드 결과를 크게 바꾸는 명세가 조금 더 필요해요.",
        request_scope=resolved_request_scope,
        requires_existing_task_context=requires_existing_task_context,
        app_name=app_name,
        package_name=package_name,
        normalized_prompt=build_normalized_prompt(
            app_name,
            package_name,
            effective_prompt,
            feature_points,
            resolved_primary_user_flow,
            resolved_secondary_requirements,
            resolved_acceptance_criteria,
        ),
        feature_points=feature_points,
        primary_user_flow=resolved_primary_user_flow,
        secondary_requirements=resolved_secondary_requirements,
        secondary_scope_confirmed=secondary_scope_confirmed,
        acceptance_criteria=resolved_acceptance_criteria,
        effective_user_prompt=effective_prompt,
        used_previous_pending_prompt=used_previous_pending_prompt,
        confirmation_action="",
        confirmation_payload="",
        image_reference_summary=image_reference_summary,
        image_conflict_note=image_conflict_note,
        target_users=resolved_target_users,
        key_screens=resolved_key_screens,
        storage_mode=resolved_storage_mode,
        stored_data=resolved_stored_data,
        prebuild_requirements=resolved_prebuild_requirements,
        prebuild_requirements_analyzed=prebuild_requirements is not None,
    )


def build_prepared_generation_prompt(decision: IntentDecision) -> str:
    app_name = normalize_whitespace(decision.app_name) or infer_app_name(decision.effective_user_prompt)
    purpose = normalize_whitespace(decision.primary_user_flow) or "사용자가 요청한 목적을 중심으로 네이티브 Android 앱을 만든다."
    feature_points = normalize_prompt_items(decision.feature_points, max_items=8) or extract_feature_points(
        decision.effective_user_prompt
    )
    secondary_requirements = normalize_secondary_requirements(decision.secondary_requirements)
    acceptance_criteria = normalize_acceptance_criteria(decision.acceptance_criteria)
    target_users = normalize_target_users(decision.target_users)
    key_screens = normalize_prompt_items(decision.key_screens, max_items=6) or infer_key_screens(
        decision.effective_user_prompt,
        feature_points,
    )
    storage_mode = normalize_storage_mode(decision.storage_mode)
    stored_data = normalize_prompt_items(decision.stored_data, max_items=6)
    image_reference_summary = normalize_whitespace(decision.image_reference_summary)
    image_conflict_note = normalize_whitespace(decision.image_conflict_note)
    original_request = normalize_whitespace(decision.effective_user_prompt)

    sections: list[str] = ["# 앱 생성 프롬프트"]

    def add_text_section(title: str, value: str) -> None:
        normalized = normalize_whitespace(value)
        if normalized:
            sections.extend(["", f"## {title}", normalized])

    def add_list_section(title: str, values: list[str]) -> None:
        normalized_values = normalize_prompt_items(values, max_items=8)
        if normalized_values:
            sections.extend(["", f"## {title}", *(f"- {item}" for item in normalized_values)])

    add_text_section("앱 이름", app_name)
    add_text_section("앱 목적", purpose)
    add_list_section("주요 사용자", target_users)
    add_list_section("주요 화면", key_screens)
    add_list_section("핵심 기능", feature_points)
    add_list_section("추가 기능", secondary_requirements)

    if storage_mode == "local":
        storage_lines = stored_data or ["앱에서 사용자가 작성하거나 변경한 정보"]
        storage_lines = [*storage_lines, "해당 정보는 앱을 다시 열어도 유지되도록 기기에 저장한다."]
        add_list_section("저장할 정보와 방식", storage_lines)
    elif storage_mode == "server":
        storage_lines = stored_data or ["여러 사용자 또는 여러 기기가 함께 사용하는 정보"]
        storage_lines = [*storage_lines, "공유 정보는 서버 데이터 API를 통해 저장하고 불러온다."]
        add_list_section("공유 데이터와 저장 방식", storage_lines)

    attachment_lines = []
    if image_reference_summary:
        attachment_lines.append(image_reference_summary)
    if image_conflict_note:
        attachment_lines.append(f"주의: {image_conflict_note}")
    add_list_section("첨부 자료 반영", attachment_lines)
    integration_lines: list[str] = []
    implementation_lines: list[str] = []
    advisory_lines: list[str] = []
    for requirement in decision.prebuild_requirements:
        title = normalize_whitespace(str(requirement.get("title") or "추가 준비사항"))
        reason = normalize_whitespace(str(requirement.get("reason") or ""))
        execution_location = normalize_whitespace(str(requirement.get("execution_location") or ""))
        client_env_names = normalize_prompt_items(
            requirement.get("client_build_environment"),
            max_items=4,
        )
        contract_parts = [title]
        if reason:
            contract_parts.append(reason)
        implementation_plan = normalize_whitespace(str(requirement.get("implementation_plan") or ""))
        if implementation_plan:
            contract_parts.append(f"구현 방법: {implementation_plan}")
        source_urls = normalize_prompt_items(requirement.get("source_urls"), max_items=4)
        if source_urls:
            contract_parts.append("데이터 출처: " + ", ".join(source_urls))
        if requirement.get("access_method"):
            contract_parts.append("데이터 접근 방식: " + str(requirement["access_method"]))
        if execution_location:
            contract_parts.append(f"실행 위치: {execution_location}")
        if client_env_names:
            contract_parts.append(
                "서버 최종 빌드에서 주입되는 설정 이름: " + ", ".join(client_env_names)
            )
            contract_parts.append(
                "작업 엔진에서 실제 값이 보이지 않아도 빈 값으로 대체하거나 실패 처리하지 말고, 해당 설정을 읽는 코드만 구현한다."
            )
            if requirement.get("client_config_transport") == "build_config":
                contract_parts.append(
                    "앱 코드에서는 같은 이름의 BuildConfig 필드를 사용한다."
                )
        resolution = requirement.get("resolution")
        if resolution == "implementation":
            implementation_lines.append(" / ".join(contract_parts))
        elif resolution == "advisory":
            steps = normalize_prompt_items(requirement.get("setup_steps"), max_items=5)
            note = normalize_whitespace(str(requirement.get("security_note") or ""))
            advisory_lines.append(" / ".join([
                *contract_parts, *steps, *([f"이용 안내: {note}"] if note else []),
            ]))
        else:
            integration_lines.append(" / ".join(contract_parts))
    add_list_section("자동 구현 사항", implementation_lines)
    add_list_section("앱 사용 시 안내", advisory_lines)
    add_list_section("외부 연동 및 필수 조건", integration_lines)
    add_list_section("완성 조건", acceptance_criteria)
    add_text_section("구체화된 앱 생성 요청", original_request)
    return "\n".join(sections).strip()


def build_prebuild_requirements_review_decision(
    decision: IntentDecision,
    *,
    prerequisite_reviewed: bool = False,
    known_requirement_ids: Optional[set[str]] = None,
    environment: Optional[Mapping[str, str]] = None,
) -> IntentDecision:
    if decision.mode not in {"build", "ask_confirmation"}:
        return decision
    raw_requirements = decision.prebuild_requirements
    requirements = resolve_prebuild_requirements(
        decision.effective_user_prompt,
        decision.prebuild_requirements if (
            decision.prebuild_requirements_analyzed or decision.prebuild_requirements
        ) else None,
        environment=environment,
        package_name=decision.package_name,
    )
    decision = replace(decision, prebuild_requirements=requirements)
    if decision.mode == "ask_confirmation":
        satisfied = satisfied_setup_questions(raw_requirements, requirements)
        remaining = [q for q in decision.questions if normalize_whitespace(q) not in satisfied]
        if len(remaining) == len(decision.questions):
            return decision
        decision = replace(decision, questions=remaining,
                           message="앱의 동작에 대해 몇 가지만 확인할게요.", summary="")
        if remaining:
            return decision
        decision = replace(
            decision, mode="build", status="Queued", tool="create_app",
            message="서버에 등록된 연결 설정을 사용해 요청을 진행할게요.",
            summary="", confirmation_action="", confirmation_payload="",
        )
    missing_requirements = missing_blocking_requirements(requirements)
    if any(item.get("provider_id") == "openai" for item in missing_requirements):
        return replace(
            decision, mode="answer_question", status="Failed", tool="answer_question", questions=[],
            message="서버의 AI 연결 설정을 사용할 수 없어 앱 생성을 시작하지 못했어요. 담당자의 서버 설정 확인이 필요해요. 입력한 요청과 첨부파일은 저장되어 있어요.",
            summary="", confirmation_action="", confirmation_payload="", prepared_prompt="",
        )
    # Keep legacy acknowledgement arguments compatible with existing callers,
    # but only an unresolved dependency can interrupt generation now.
    if missing_requirements:
        guidance = format_prebuild_requirements(missing_requirements)
        needs_answer = any(not item.get("recheckable") for item in missing_requirements)
        action = "" if needs_answer else "recheck_prebuild_requirements"
        return replace(
            decision,
            mode="ask_confirmation",
            status="Pending Decision",
            tool="ask_confirmation",
            message=guidance,
            summary=(
                "요청한 기능을 구현할 데이터 출처나 연결 방법을 확인해야 해요."
                if needs_answer
                else "필수 외부 연동이 아직 준비되지 않아 앱 생성 프롬프트를 만들기 전에 확인이 필요해요."
            ),
            questions=[guidance],
            reason="필수 계정, 자격증명, 권한 또는 서비스 이용 조건을 앱 생성 전에 확인합니다.",
            confirmation_action=action,
            confirmation_payload=(
                "" if needs_answer else "필수 준비사항의 등록 상태를 다시 확인해 주세요."
            ),
            prepared_prompt="",
        )
    return decision


def build_initial_prompt_review_decision(
    decision: IntentDecision,
    *,
    prerequisite_reviewed: bool = False,
    environment: Optional[Mapping[str, str]] = None,
) -> IntentDecision:
    if decision.request_scope != "new_app" or decision.mode not in {"build", "ask_confirmation"}:
        return decision
    decision = build_prebuild_requirements_review_decision(
        decision,
        prerequisite_reviewed=prerequisite_reviewed,
        environment=environment,
    )
    if decision.mode != "build":
        return decision
    prepared_prompt = build_prepared_generation_prompt(decision)
    return replace(
        decision,
        mode="ask_confirmation",
        status="Pending Decision",
        tool="ask_confirmation",
        message="앱 생성 프롬프트를 준비했어요. 확인하거나 수정한 뒤 전송해 주세요.",
        summary="채팅으로 내용을 더 구체화하거나 프롬프트를 직접 고칠 수 있어요. 프롬프트 확인 화면에서 전송하기를 누르면 앱을 만듭니다.",
        questions=[],
        reason="사용자가 최종 앱 생성 프롬프트를 확인한 뒤 빌드를 시작합니다.",
        effective_user_prompt=prepared_prompt,
        normalized_prompt=build_normalized_prompt(
            decision.app_name,
            decision.package_name,
            prepared_prompt,
            extract_feature_points(prepared_prompt),
            decision.primary_user_flow,
            decision.secondary_requirements,
            decision.acceptance_criteria,
        ),
        confirmation_action="submit_initial_prompt",
        confirmation_payload=prepared_prompt,
        prepared_prompt=prepared_prompt,
    )


def parse_reviewed_generation_prompt(prompt: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current_title = ""
    for raw_line in prompt.splitlines():
        line = raw_line.strip()
        if line.startswith("## "):
            current_title = normalize_whitespace(line[3:])
            if current_title:
                sections.setdefault(current_title, [])
            continue
        if line.startswith("# "):
            continue
        if current_title and line:
            sections[current_title].append(line)
    return sections


def reviewed_prompt_section_text(sections: dict[str, list[str]], title: str) -> str:
    return normalize_whitespace(
        "\n".join(line.removeprefix("- ").strip() for line in sections.get(title, []))
    )


def reviewed_prompt_section_items(sections: dict[str, list[str]], title: str) -> list[str]:
    return normalize_prompt_items(
        [line.removeprefix("- ").strip() for line in sections.get(title, [])],
        max_items=8,
    )


def build_initial_prompt_submission_decision(
    *,
    task_id: str,
    final_prompt: str,
    previous_conversation_state: dict[str, Any],
) -> IntentDecision:
    submitted_prompt = final_prompt.strip()
    reviewed_sections = parse_reviewed_generation_prompt(submitted_prompt)
    app_name = reviewed_prompt_section_text(reviewed_sections, "앱 이름") or extract_explicit_app_name(
        submitted_prompt
    ) or normalize_whitespace(
        str(
            previous_conversation_state.get("pending_app_name")
            or previous_conversation_state.get("app_name")
            or previous_conversation_state.get("generated_app_name")
            or ""
        )
    )
    package_name = normalize_whitespace(
        str(previous_conversation_state.get("pending_package_name") or previous_conversation_state.get("package_name") or "")
    )
    local_storage_lines = reviewed_prompt_section_items(reviewed_sections, "저장할 정보와 방식")
    shared_storage_lines = reviewed_prompt_section_items(reviewed_sections, "공유 데이터와 저장 방식")
    storage_mode = "server" if shared_storage_lines else ("local" if local_storage_lines else "unspecified")
    stored_data = [
        item
        for item in (shared_storage_lines or local_storage_lines)
        if item not in {
            "해당 정보는 앱을 다시 열어도 유지되도록 기기에 저장한다.",
            "공유 정보는 서버 데이터 API를 통해 저장하고 불러온다.",
        }
    ]
    prebuild_requirements = requirement_snapshot(previous_conversation_state)
    decision = build_intent_decision(
        mode="build",
        task_id=task_id,
        existing_task=False,
        existing_workspace_ready=False,
        user_prompt=submitted_prompt,
        effective_user_prompt=submitted_prompt,
        reason="사용자가 확인한 최종 앱 생성 프롬프트를 그대로 사용해 빌드를 시작합니다.",
        request_scope="new_app",
        suggested_app_name=app_name,
        primary_user_flow=reviewed_prompt_section_text(reviewed_sections, "앱 목적"),
        core_features=reviewed_prompt_section_items(reviewed_sections, "핵심 기능"),
        secondary_requirements=reviewed_prompt_section_items(reviewed_sections, "추가 기능"),
        secondary_scope_confirmed="추가 기능" in reviewed_sections,
        acceptance_criteria=reviewed_prompt_section_items(reviewed_sections, "완성 조건"),
        target_users=reviewed_prompt_section_items(reviewed_sections, "주요 사용자"),
        key_screens=reviewed_prompt_section_items(reviewed_sections, "주요 화면"),
        storage_mode=storage_mode,
        stored_data=stored_data,
        prebuild_requirements=prebuild_requirements,
        image_reference_summary=normalize_whitespace(str(previous_conversation_state.get("image_reference_summary") or "")),
        image_conflict_note=normalize_whitespace(str(previous_conversation_state.get("image_conflict_note") or "")),
    )
    if package_name:
        decision = replace(decision, package_name=package_name)
    return replace(
        decision,
        effective_user_prompt=submitted_prompt,
        prepared_prompt=submitted_prompt,
    )


def build_prebuild_recheck_decision(
    *,
    task_id: str,
    previous_conversation_state: dict[str, Any],
    existing_workspace_ready: bool,
) -> IntentDecision:
    effective_prompt = normalize_whitespace(
        str(
            previous_conversation_state.get("pending_user_prompt")
            or previous_conversation_state.get("latest_effective_user_prompt")
            or previous_conversation_state.get("initial_user_prompt")
            or ""
        )
    )
    requirements = requirement_snapshot(previous_conversation_state)
    decision = build_intent_decision(
        mode="build",
        task_id=task_id,
        existing_task=True,
        existing_workspace_ready=existing_workspace_ready,
        user_prompt=effective_prompt,
        effective_user_prompt=effective_prompt,
        reason="앱 생성 전 필수 준비사항의 등록 상태를 다시 확인합니다.",
        used_previous_pending_prompt=True,
        request_scope=(
            "existing_app_modification"
            if existing_workspace_ready
            else "new_app"
        ),
        suggested_app_name=normalize_whitespace(
            str(
                previous_conversation_state.get("pending_app_name")
                or previous_conversation_state.get("app_name")
                or ""
            )
        ),
        primary_user_flow=normalize_whitespace(
            str(previous_conversation_state.get("pending_primary_user_flow") or "")
        ),
        secondary_requirements=normalize_secondary_requirements(
            previous_conversation_state.get("pending_secondary_requirements")
        ),
        secondary_scope_confirmed=bool(
            previous_conversation_state.get("pending_secondary_scope_confirmed")
        ),
        acceptance_criteria=normalize_acceptance_criteria(
            previous_conversation_state.get("pending_acceptance_criteria")
        ),
        target_users=normalize_target_users(
            previous_conversation_state.get("pending_target_users")
        ),
        key_screens=normalize_prompt_items(
            previous_conversation_state.get("pending_key_screens"),
            max_items=6,
        ),
        storage_mode=normalize_storage_mode(
            previous_conversation_state.get("pending_storage_mode")
        ),
        stored_data=normalize_prompt_items(
            previous_conversation_state.get("pending_stored_data"),
            max_items=6,
        ),
        prebuild_requirements=requirements,
        image_reference_summary=normalize_whitespace(
            str(previous_conversation_state.get("image_reference_summary") or "")
        ),
        image_conflict_note=normalize_whitespace(
            str(previous_conversation_state.get("image_conflict_note") or "")
        ),
    )
    package_name = normalize_whitespace(
        str(
            previous_conversation_state.get("pending_package_name")
            or previous_conversation_state.get("package_name")
            or ""
        )
    )
    return replace(decision, package_name=package_name) if package_name else decision


def fallback_decide_intent(
    prompt: str,
    task_id: str,
    *,
    existing_task: bool,
    existing_workspace_ready: bool = False,
    previous_conversation_state: Optional[dict[str, Any]] = None,
    reference_image_name: Optional[str] = None,
) -> IntentDecision:
    lowered = prompt.lower()
    explicit_build_request = any(token in lowered for token in ("만들어줘", "생성해줘", "빌드해줘", "개발해줘", "수정해줘", "추가해줘", "구현해줘"))
    previous_state = previous_conversation_state or {}
    pending_prompt = normalize_whitespace(str(previous_state.get("pending_user_prompt") or ""))
    awaiting_confirmation = bool(previous_state.get("awaiting_confirmation"))
    previous_request_scope = normalize_whitespace(str(previous_state.get("request_scope") or ""))
    requires_existing_task_context = bool(previous_state.get("requires_existing_task_context"))
    pending_questions = [
        normalize_whitespace(str(item))
        for item in previous_state.get("latest_assistant_questions", [])
        if normalize_whitespace(str(item))
    ]
    if existing_task and awaiting_confirmation and pending_prompt and looks_like_generic_confirmation(prompt):
        followup_scope = effective_followup_request_scope(
            previous_request_scope,
            existing_workspace_ready=existing_workspace_ready,
        )
        if pending_questions and not questions_accept_generic_confirmation(pending_questions):
            return build_intent_decision(
                mode="ask_confirmation",
                task_id=task_id,
                existing_task=existing_task,
                existing_workspace_ready=existing_workspace_ready,
                user_prompt=prompt,
                effective_user_prompt=pending_prompt,
                questions=pending_questions,
                reason="질문에 대한 구체적인 답변이 있어야 빌드를 시작할 수 있어요.",
                used_previous_pending_prompt=True,
                request_scope=followup_scope,
                requires_existing_task_context=requires_existing_task_context,
            )
        return build_intent_decision(
            mode="build",
            task_id=task_id,
            existing_task=existing_task,
            existing_workspace_ready=existing_workspace_ready,
            user_prompt=prompt,
            effective_user_prompt=pending_prompt,
            reason="저장된 명세 정정안을 기준으로 빌드를 이어갑니다.",
            used_previous_pending_prompt=True,
            request_scope=followup_scope,
            requires_existing_task_context=requires_existing_task_context,
        )



    if (
        existing_task
        and awaiting_confirmation
        and pending_prompt
        and pending_questions
        and not requires_existing_task_context
        and looks_like_substantive_clarification_answer(prompt)
    ):
        return build_intent_decision(
            mode="build",
            task_id=task_id,
            existing_task=existing_task,
            existing_workspace_ready=existing_workspace_ready,
            user_prompt=prompt,
            effective_user_prompt=merge_clarification_into_prompt(pending_prompt, prompt),
            reason="핵심 명세가 확보되어 남은 세부사항은 기본 가정으로 진행합니다.",
            used_previous_pending_prompt=True,
            request_scope=effective_followup_request_scope(
                previous_request_scope,
                existing_workspace_ready=existing_workspace_ready,
            ),
            requires_existing_task_context=requires_existing_task_context,
        )

    if previous_request_scope == "existing_app_modification" and requires_existing_task_context and not existing_workspace_ready:
        if "새 앱" in lowered and any(token in lowered for token in ("만들", "생성", "진행")):
            return build_intent_decision(
                mode="build",
                task_id=task_id,
                existing_task=existing_task,
                existing_workspace_ready=existing_workspace_ready,
                user_prompt=prompt,
                request_scope="new_app",
            )
        return build_intent_decision(
            mode="ask_confirmation",
            task_id=task_id,
            existing_task=existing_task,
            existing_workspace_ready=existing_workspace_ready,
            user_prompt=prompt,
            questions=build_existing_task_reference_questions(),
            reason="기존 앱 수정은 원래 앱 작업 대화에서 이어서 진행해야 해요.",
            request_scope="existing_app_modification",
            requires_existing_task_context=True,
        )

    if not existing_workspace_ready and looks_like_existing_app_reference(prompt):
        return build_intent_decision(
            mode="ask_confirmation",
            task_id=task_id,
            existing_task=existing_task,
            existing_workspace_ready=existing_workspace_ready,
            user_prompt=prompt,
            questions=build_existing_task_reference_questions(),
            reason="이 요청은 기존 앱 수정으로 보여요. 원래 앱 workspace를 알아야 안전하게 이어서 수정할 수 있어요.",
            request_scope="existing_app_modification",
            requires_existing_task_context=True,
        )

    if looks_like_question(prompt) and not explicit_build_request:
        followup_scope = effective_followup_request_scope(
            previous_request_scope,
            existing_workspace_ready=existing_workspace_ready,
        ) if existing_task else "non_app_request"
        return build_intent_decision(
            mode="answer_question",
            task_id=task_id,
            existing_task=existing_task,
            existing_workspace_ready=existing_workspace_ready,
            user_prompt=prompt,
            request_scope=followup_scope,
            assistant_message=build_contextual_app_answer_message(prompt, previous_state),
        )

    if looks_like_build_request(prompt, existing_task):
        return build_intent_decision(
            mode="build",
            task_id=task_id,
            existing_task=existing_task,
            existing_workspace_ready=existing_workspace_ready,
            user_prompt=prompt,
            image_reference_summary=build_reference_image_summary(normalize_reference_image_name(reference_image_name)),
        )

    return build_intent_decision(
        mode="ask_confirmation",
        task_id=task_id,
        existing_task=existing_task,
        existing_workspace_ready=existing_workspace_ready,
        user_prompt=prompt,
        image_reference_summary=build_reference_image_summary(normalize_reference_image_name(reference_image_name)),
    )


def run_openai_structured_agent(
    settings: Settings,
    *,
    schema: dict[str, Any],
    schema_name: str,
    instructions: str,
    user_content: Optional[list[dict[str, Any]]] = None,
    deadline: Optional[float] = None,
    on_failure: Optional[Callable[[dict[str, Any]], None]] = None,
) -> Optional[dict[str, Any]]:
    def report_failure(diagnostic: dict[str, Any]) -> None:
        diagnostic = {"schema_name": schema_name, "model": settings.intent_agent_model, **diagnostic}
        logging.getLogger(__name__).warning(
            "Structured analysis failed: schema=%s kind=%s attempt=%s status=%s retry=%s",
            schema_name, diagnostic.get("error_kind"), diagnostic.get("attempt"),
            diagnostic.get("http_status"), diagnostic.get("will_retry"),
        )
        if on_failure:
            on_failure(diagnostic)

    api_key = os.getenv("OPENAI_API_KEY", "").strip() or settings.app_runtime_api_key
    if not api_key:
        report_failure({"error_kind": "missing_api_key", "attempt": 0, "retryable": False, "will_retry": False})
        return None
    request_started_at = time.monotonic()

    base_url = os.getenv("OPENAI_RESPONSES_URL", "https://api.openai.com/v1/responses").strip() or "https://api.openai.com/v1/responses"
    payload = {
        "model": settings.intent_agent_model,
        **responses_model_parameters(
            settings.intent_agent_model,
            reasoning_effort=settings.intent_agent_reasoning_effort,
        ),
        "instructions": instructions,
        "input": [
            {
                "role": "user",
                "content": user_content or [{"type": "input_text", "text": "JSON 스키마에 맞는 결과만 반환하세요."}],
            }
        ],
        "text": {
            "verbosity": "low",
            "format": {
                "type": "json_schema",
                "name": schema_name,
                "strict": True,
                "schema": schema,
            },
        },
    }

    def parse_response(response: httpx.Response) -> tuple[dict[str, Any], dict[str, Any], str]:
        try:
            response_payload = response.json()
        except ValueError as exc:
            raise StructuredAgentFailure("invalid_response_json", retryable=True, details={"raw_response": response.text}) from exc
        if not isinstance(response_payload, dict):
            raise StructuredAgentFailure("invalid_response_json", retryable=True, details={"raw_response": response_payload})
        output_text = extract_response_output_text(response_payload)
        details = {"raw_response": response_payload, "request_id": response.headers.get("x-request-id", "")}
        if response_payload.get("status") in {"failed", "cancelled", "incomplete", "queued", "in_progress"}:
            raise StructuredAgentFailure("incomplete_response", retryable=response_payload.get("status") == "incomplete", details=details)
        if not output_text:
            raise StructuredAgentFailure("empty_output", retryable=response_payload.get("status") != "failed", details=details)
        try:
            result = json.loads(output_text)
        except ValueError as exc:
            raise StructuredAgentFailure("invalid_output_json", retryable=True, details=details) from exc
        if not isinstance(result, dict):
            raise StructuredAgentFailure("invalid_output_json", retryable=True, details=details)
        if any(name not in result for name in schema.get("required", [])):
            raise StructuredAgentFailure("invalid_structured_output", retryable=True, details=details)
        return result, response_payload, output_text

    parsed = run_request_with_recovery(
        url=base_url, api_key=api_key, payload=payload,
        timeout_seconds=float(settings.intent_agent_timeout_seconds),
        deadline=deadline if deadline is not None else request_started_at + settings.intent_agent_total_timeout_seconds,
        max_retries=settings.intent_agent_max_retries,
        parse_response=parse_response, on_failure=report_failure,
    )
    if parsed is None:
        return None
    result, response_payload, output_text = parsed
    enriched_result = dict(result)
    enriched_result["__agent_meta"] = {
        "model": settings.intent_agent_model,
        "raw_output_text": output_text,
        "raw_response": {
            **response_payload,
            "server_elapsed_seconds": round(time.monotonic() - request_started_at, 3),
        },
        "usage": parse_response_usage_payload(response_payload),
    }
    return enriched_result


def build_agent_conversation_history(db: Optional["Database"], task_id: str) -> list[dict[str, Any]]:
    if db is None or not normalize_whitespace(task_id):
        return []
    history: list[dict[str, Any]] = []
    for event in db.list_events(task_id):
        actor = normalize_whitespace(str(event.get("actor") or ""))
        event_type = normalize_whitespace(str(event.get("event_type") or ""))
        if actor == "user" and event_type != "user_message":
            continue
        if actor == "assistant" and event_type != "assistant_message":
            continue
        if actor not in {"user", "assistant"}:
            continue
        message = str(event.get("message_text") or "").strip()
        attachment_names: list[str] = []
        raw_payload = event.get("payload_json")
        payload: dict[str, Any] = {}
        if raw_payload:
            try:
                parsed_payload = json.loads(str(raw_payload))
            except (TypeError, json.JSONDecodeError):
                parsed_payload = {}
            if isinstance(parsed_payload, dict):
                payload = parsed_payload
                attachments = payload.get("attachments")
                if isinstance(attachments, list):
                    attachment_names = normalize_prompt_items(
                        [
                            item.get("name") or item.get("original_name")
                            for item in attachments
                            if isinstance(item, dict)
                        ],
                        max_items=20,
                    )
        if actor == "user" and bool(payload.get("external_credential_submission")):
            requirement_title = normalize_whitespace(
                str(payload.get("credential_requirement_title") or "외부 서비스")
            )
            credential_label = (
                f"{requirement_title} 키"
                if requirement_title.lower().endswith("api")
                else f"{requirement_title} API 키"
            )
            message = f"[{credential_label} 등록 완료]"
        if not message and not attachment_names:
            continue
        entry = {
            "role": actor,
            "content": message,
            "attachment_names": attachment_names,
            "created_at": str(event.get("created_at") or ""),
        }
        if history and all(
            history[-1].get(key) == entry.get(key)
            for key in ("role", "content", "attachment_names")
        ):
            continue
        history.append(entry)
    return history


def contains_conversation_placeholder(value: Any) -> bool:
    normalized = normalize_whitespace(str(value or ""))
    if not normalized:
        return False
    patterns = (
        r"이전\s*대화(?:\s*맥락)?",
        r"앞(?:선|서)\s*(?:대화|내용|요청)",
        r"위\s*(?:내용|요청|대화)(?:과|을|를|대로)?",
        r"기존\s*(?:요청|대화)\s*(?:을|를)?\s*그대로",
        r"(?:그|이)\s*내용대로",
        r"앞에서\s*정한",
    )
    return any(re.search(pattern, normalized) for pattern in patterns)


def spec_payload_needs_standalone_rewrite(
    payload: Optional[dict[str, Any]],
    conversation_history: list[dict[str, Any]],
) -> bool:
    if not payload or str(payload.get("mode") or "") not in {"build", "ask_confirmation"}:
        return False
    values: list[Any] = [
        payload.get("effective_user_prompt"),
        payload.get("primary_user_flow"),
        *(payload.get("key_screens") or []),
        *(payload.get("core_features") or []),
        *(payload.get("acceptance_criteria") or []),
    ]
    if any(contains_conversation_placeholder(value) for value in values):
        return True
    effective_prompt = normalize_whitespace(str(payload.get("effective_user_prompt") or ""))
    substantive_prior_messages = [
        entry
        for entry in conversation_history[:-1]
        if len(normalize_whitespace(str(entry.get("content") or ""))) >= 20
    ]
    return bool(substantive_prior_messages and len(effective_prompt) < 40)


def materialize_conversation_spec_payload(
    payload: dict[str, Any],
    conversation_history: list[dict[str, Any]],
    latest_prompt: str,
) -> dict[str, Any]:
    concrete_entries = [
        entry
        for entry in conversation_history
        if normalize_whitespace(str(entry.get("content") or ""))
    ]
    if not concrete_entries:
        return payload
    transcript_lines = ["생성 전 대화에서 확인된 앱 요구사항은 다음과 같다."]
    for entry in concrete_entries:
        role = "참가자" if entry.get("role") == "user" else "생성 전 안내"
        content = normalize_whitespace(str(entry.get("content") or ""))
        attachment_names = normalize_prompt_items(entry.get("attachment_names"), max_items=20)
        attachment_suffix = f" (첨부: {', '.join(attachment_names)})" if attachment_names else ""
        transcript_lines.append(f"- {role}: {content}{attachment_suffix}")
    standalone_prompt = "\n".join(transcript_lines)
    participant_text = "\n".join(
        normalize_whitespace(str(entry.get("content") or ""))
        for entry in concrete_entries
        if entry.get("role") == "user" and not looks_like_generic_confirmation(str(entry.get("content") or ""))
    ).strip() or normalize_whitespace(latest_prompt)
    feature_points = extract_feature_points(participant_text)
    app_name = normalize_whitespace(str(payload.get("app_name") or ""))
    if not app_name or app_name in {"새앱", "새 앱", "요청 앱", "맞춤 앱", "앱"}:
        app_name = infer_app_name(participant_text)
    primary_user_flow = normalize_whitespace(str(payload.get("primary_user_flow") or ""))
    if contains_conversation_placeholder(primary_user_flow):
        primary_user_flow = infer_primary_user_flow(participant_text, feature_points, app_name)
    materialized = {
        **payload,
        "app_name": app_name,
        "effective_user_prompt": standalone_prompt,
        "primary_user_flow": primary_user_flow,
        "target_users": normalize_target_users(payload.get("target_users")),
        "key_screens": normalize_prompt_items(payload.get("key_screens"), max_items=6),
        "core_features": normalize_prompt_items(payload.get("core_features"), max_items=8),
        "storage_mode": normalize_storage_mode(payload.get("storage_mode")),
        "stored_data": normalize_prompt_items(payload.get("stored_data"), max_items=6),
    }
    if not materialized["key_screens"] or any(
        contains_conversation_placeholder(item) for item in materialized["key_screens"]
    ):
        materialized["key_screens"] = infer_key_screens(participant_text, feature_points)
    if not materialized["core_features"] or any(
        contains_conversation_placeholder(item) for item in materialized["core_features"]
    ):
        materialized["core_features"] = feature_points[:8]
    criteria = normalize_acceptance_criteria(payload.get("acceptance_criteria"))
    if not criteria or any(contains_conversation_placeholder(item) for item in criteria):
        materialized["acceptance_criteria"] = infer_acceptance_criteria(participant_text, feature_points)
    return materialized


def run_spec_clarification_agent(
    settings: Settings,
    *,
    prompt: str,
    task_id: str,
    existing_task: bool,
    existing_workspace_ready: bool = False,
    previous_conversation_state: Optional[dict[str, Any]] = None,
    device_info: Optional[dict[str, Any]] = None,
    reference_image_name: Optional[str] = None,
    reference_image_base64: Optional[str] = None,
    reference_attachments: Optional[list[dict[str, str]]] = None,
    conversation_history: Optional[list[dict[str, Any]]] = None,
    prebuild_review_only: bool = False,
    on_failure: Optional[Callable[[dict[str, Any]], None]] = None,
) -> Optional[dict[str, Any]]:
    # Initial analysis and standalone rewriting share the host request's budget.
    deadline = time.monotonic() + settings.intent_agent_total_timeout_seconds
    normalized_reference_image_name = normalize_reference_image_name(reference_image_name)
    normalized_reference_image_base64 = normalize_reference_image_base64(reference_image_base64)
    attachment_metadata = [
        {
            "type": attachment.get("type") or "attachment",
            "mime_type": attachment.get("mime_type") or "",
            "name": attachment.get("name") or "reference_attachment",
            "workspace_path": attachment.get("workspace_path") or "",
        }
        for attachment in normalize_reference_attachments(reference_attachments or [])
    ]
    context_payload = {
        "task_id": task_id,
        "existing_task": existing_task,
        "existing_workspace_ready": existing_workspace_ready,
        "latest_user_prompt": prompt,
        "device_info": device_info or {},
        "previous_conversation_state": previous_conversation_state or {},
        "conversation_history": conversation_history or [],
        "current_app_context": build_current_app_context(previous_conversation_state),
        "reference_image_attached": bool(normalized_reference_image_base64),
        "reference_image_name": normalized_reference_image_name,
        "reference_attachments": attachment_metadata,
        "server_capabilities": {
            "llm": {
                "provider_id": "openai",
                "available": bool(settings.app_runtime_api_key),
                "credential_owner": "server",
                "participant_key_registration": False,
                "implementation": "VibeLlmClient via the existing VibeFactory server proxy",
            },
        },
    }
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "mode",
            "request_scope",
            "app_name",
            "effective_user_prompt",
            "primary_user_flow",
            "target_users",
            "key_screens",
            "core_features",
            "secondary_requirements",
            "secondary_scope_confirmed",
            "storage_mode",
            "stored_data",
            "acceptance_criteria",
            "prebuild_requirements",
            "use_previous_pending_request",
            "requires_existing_task_context",
            "reason",
            "questions",
            "assistant_reply",
        ],
        "properties": {
            "mode": {
                "type": "string",
                "enum": ["build", "ask_confirmation", "answer_question"],
            },
            "request_scope": {
                "type": "string",
                "enum": ["new_app", "existing_app_modification", "non_app_request"],
            },
            "app_name": {"type": "string"},
            "effective_user_prompt": {"type": "string"},
            "primary_user_flow": {"type": "string"},
            "target_users": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": 5,
            },
            "key_screens": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": 6,
            },
            "core_features": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": 8,
            },
            "secondary_requirements": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": 5,
            },
            "secondary_scope_confirmed": {"type": "boolean"},
            "storage_mode": {
                "type": "string",
                "enum": ["none", "local", "server", "unspecified"],
            },
            "stored_data": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": 6,
            },
            "acceptance_criteria": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": 8,
            },
            "prebuild_requirements": {
                "type": "array",
                "maxItems": 8,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": [
                        "id",
                        "provider_id",
                        "access_method",
                        "source_urls",
                        "title",
                        "type",
                        "reason",
                        "blocking",
                        "execution_location",
                        "setup_steps",
                        "setup_url",
                        "security_note",
                        "resolution",
                        "capability",
                        "implementation_plan",
                        "question",
                    ],
                    "properties": {
                        "id": {"type": "string"},
                        "provider_id": {"type": "string"},
                        "access_method": {"type": "string", "enum": ["undecided", "local", "public_http", "public_web", "authenticated_api", "existing_runtime"]},
                        "source_urls": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
                        "title": {"type": "string"},
                        "type": {
                            "type": "string",
                            "enum": [
                                "api_key",
                                "server_api_key",
                                "android_api_key",
                                "oauth",
                                "external_account",
                                "provider_account",
                                "payment_account",
                                "server_credential",
                                "cloud_project",
                                "backend",
                                "data_source",
                                "special_permission",
                                "hardware",
                                "background_execution",
                                "policy",
                            ],
                        },
                        "reason": {"type": "string"},
                        "blocking": {"type": "boolean"},
                        "execution_location": {"type": "string"},
                        "setup_steps": {
                            "type": "array",
                            "items": {"type": "string"},
                            "maxItems": 5,
                        },
                        "setup_url": {"type": "string"},
                        "security_note": {"type": "string"},
                        "resolution": {"type": "string", "enum": ["implementation", "clarification", "external_setup", "advisory"]},
                        "capability": {"type": "string", "enum": ["none", "local_app", "shared_records", "public_http", "public_web"]},
                        "implementation_plan": {"type": "string"},
                        "question": {"type": "string"},
                    },
                },
            },
            "use_previous_pending_request": {"type": "boolean"},
            "requires_existing_task_context": {"type": "boolean"},
            "reason": {"type": "string"},
            "assistant_reply": {"type": "string"},
            "questions": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": 5,
            },
        },
    }
    agent_prompt = f"""You are the dedicated pre-build spec clarification agent for a native Android APK build server using Kotlin and XML Views.
You are not a general chat assistant and you are not a downstream formatting assistant.
Your only job is to turn the latest user message into one of these outcomes:
- ordinary non-build question -> answer_question
- app request that is not ready yet -> ask_confirmation
- app request that is ready enough -> build

Treat any mention of JSON, YAML, schema, output format, agent handoff, prompt format, or downstream instructions as metadata about how the build request may later be organized.
Do not answer that metadata instruction directly.
Do not promise compliance with a format.
Do not say things like "JSON 스키마 형식으로만 반환하겠습니다", "요청하신 형식대로 답하겠습니다", or similar meta-compliance replies.
If the end goal is still app creation or app modification, stay in the app-spec workflow and classify it as build or ask_confirmation instead of answer_question.

Rules:
- mode=answer_question when the user is asking a question, chatting, asking for explanation, or discussing possibilities and the server should not build yet.
- For mode=answer_question, keep questions empty, and write a natural Korean assistant_reply in 1-3 short sentences.
- If existing_task=true and the user asks about the current app, its usage, what was built, limitations, APK, or previous conversation, answer from current_app_context and previous_conversation_state. Do not say there is no completed app information when current_app_context has app_name, implemented_requirements, latest_effective_user_prompt, or build_success=true.
- For answer_question about the current app, set request_scope=existing_app_modification so the app thread keeps its context. For unrelated general chat, set request_scope=non_app_request.
- For answer_question about whether a proposed new app is feasible or how it could be implemented, set request_scope=new_app so later messages continue in the same pre-build conversation.
- Never use mode=answer_question merely because the user included schema, formatting, or downstream-agent instructions inside an app request.
- Distinguish carefully between:
  - a question/discussion about what is possible,
  - an app build request,
  - a follow-up answer that clarifies an earlier app request.
- If the requested app depends on Android-restricted capabilities, OEM-private integrations, inaccessible third-party platform hooks, non-public APIs, or other conditions that a normal Android app cannot reliably ship with, do not ask for more spec details and do not build.
- In that case use mode=answer_question and explain clearly in Korean that the request is not feasible as a normal Android app, and briefly explain why. Suggest a nearby feasible alternative when helpful.
- If a single unsupported feature can simply be removed or replaced while preserving the rest of the same new app request, prefer mode=ask_confirmation instead of mode=answer_question.
- In that case, set effective_user_prompt to the revised buildable request, ask one short Korean confirmation question such as whether to proceed without that unsupported feature, and keep the rest of the app context intact.
- Evaluate the exact requested behavior, public interfaces and device capabilities. A brand name, a comparison, or an explicitly excluded capability alone is not evidence that the app is infeasible. Preserve the user's constraints rather than rewriting named features by keyword.
- For every build or ask_confirmation result, inspect the requested features for material pre-build requirements and fill prebuild_requirements.
- Include real external dependencies or unresolved user-visible choices before showing the final generation prompt. Apply the pre-build requirement policy below to distinguish implementation work from external setup.
- Do not ask a participant to register an Android package name, signing certificate, OAuth redirect, service account, payment account, or provider application. Those are researcher-managed setup items.
- OpenAI credentials are server-managed. Never ask the participant to issue or register an OpenAI API key, account or billing setup. Use the existing VibeLlmClient proxy and consult server_capabilities for its availability. Other explicitly participant-managed catalog providers may register a standalone research key in chat; never copy a key into your output.
- Do not add ordinary Android runtime permissions such as camera or location by themselves unless the request also requires a special Settings screen grant, background access, policy-sensitive access, or unavailable hardware.
- Give each requirement a stable id. Select provider_id only when that provider's actual service is needed. These are installed adapters, not defaults for app categories:
{integration_catalog_prompt()}
- For an unknown provider or requirement, use a short lowercase id and provide concrete Korean setup_steps. Never invent an API key or claim an account is already configured.
- Set blocking=true only for an unresolved external dependency or a material user-visible choice. Ordinary implementation, available built-in hardware, runtime permission flows and usage advisories have blocking=false; their implementation belongs to the coding agent.
- API keys, passwords, tokens, and OAuth secrets must never appear in any returned field. Use the registration policy for the selected provider; never request unsupported secrets in chat.
- request_scope=new_app when the user is asking to create a brand-new app.
- request_scope=existing_app_modification when the user is trying to change an app that already exists.
- Always propose app_name for build or ask_confirmation.
- app_name must be a short Korean app name that a non-technical user can recognize in the task list.
- Prefer 2-12 visible characters and reflect the app's purpose or core content.
- Do not use generic names such as "맞춤 앱", "요청 앱", "새 앱", "앱", or vague placeholders.
- If the user explicitly named the app, preserve that name unless it is clearly unusable.
- For answer_question, app_name may be an empty string.
- For build or ask_confirmation, always fill primary_user_flow with the single most important first-release user flow in short Korean.
- primary_user_flow should describe what the user can do first in the app, not a technical implementation detail.
- For build or ask_confirmation, effective_user_prompt must be a standalone, concrete app specification that can be understood without conversation_history or previous_conversation_state.
- When the latest message says "그렇게 해줘", "그대로 진행해줘", or otherwise refers back to the conversation, reconstruct the actual agreed app behavior from conversation_history and write those details out explicitly.
- Never write placeholders such as "이전 대화 맥락의 요청", "위 내용대로", "기존 요청을 그대로 사용", or "앞서 정한 기능" in effective_user_prompt, primary_user_flow, key_screens, core_features, or acceptance_criteria.
- Preserve every concrete requirement the participant provided. If an earlier assistant explained a technical limitation and proposed a feasible alternative, include only the alternative the participant clearly accepted. Ask one concrete choice question if multiple alternatives remain ambiguous.
- `reference_attachments` lists images, PDFs, or text files supplied with the latest request. Preserve their names and intended use in the standalone specification. Do not invent file contents that are not present in the text context; tell the downstream builder to inspect the actual saved files.
- Fill target_users with specific user roles only when they were stated or are strongly implied by the requested workflow, such as 원장, 수강생, 학부모, 의사, or 환자.
- Do not put generic audiences such as "일반 Android 스마트폰 사용자", "일반 사용자", or "모든 사용자" in target_users. Leave target_users empty when no meaningful audience is known.
- Fill key_screens with 1-6 concrete user-facing screens or tabs needed by this app. Do not copy whole request sentences into this field.
- Fill core_features with 1-8 concrete behaviors that must work in the first version. Each item must describe one observable feature.
- For build or ask_confirmation, always fill secondary_requirements with 0-5 enhancement items that are nice-to-have, second-phase, or optional polish beyond the first-release core flow.
- For a new app request, choose mode=build as soon as the core user-visible workflow is concrete and actual external dependencies are known. Let the coding agent decide routine implementation and polish.
- Do not require a separate first-release/second-phase scope interview. Preserve explicitly requested enhancements; otherwise choose a minimal useful first version, leave optional secondary_requirements empty, and set secondary_scope_confirmed=true. The user can edit the final generation prompt.
- Ask a short question only when different answers would materially change the requested product or an external dependency remains unresolved. Do not ask users to organize 1차 핵심 흐름 and 2차 고도화 요구.
- This build system provides `VibeDataClient` for simple shared records through the VibeFactory server. It does not provide production-grade login, identity verification, per-role authorization, tenant isolation, file cloud storage, or end-to-end encrypted sync by default.
- Do not add a blocking backend requirement when the request only needs ordinary shared records and `VibeDataClient` is sufficient.
- When the request needs remote identity, role-based access, private shared records, cloud files or provider-specific synchronization beyond the runtime, identify the actual missing service or ask about the intended behavior. Do not infer an external backend solely from local private records or sensitive subject matter; handle local data protection in app implementation and explain relevant limitations.
- Do not ask whether login, account creation, server storage, cloud sync, or multi-device sync is needed unless the user explicitly requested login, accounts, sharing across users, teams, cloud sync, or multi-device use.
- If persistent storage is implied or requested, assume local on-device persistence by default.
- Do not ask where data should be stored. Only ask what user-visible data or actions must be saved when that materially changes the app.
- Set storage_mode=none when the app has no information that must survive an app restart.
- Set storage_mode=local when one device should retain records, settings, favorites, history, or user-created content.
- Set storage_mode=server only when the request explicitly needs sharing between users/devices, accounts, collaboration, or synchronization.
- Set storage_mode=unspecified only for answer_question. For build or ask_confirmation, choose none, local, or server.
- Fill stored_data with the actual records that must persist, such as 일정, 출석 기록, 메모, 즐겨찾기, or 사용자별 진도. Leave it empty when storage_mode=none.
- When a question is necessary, give concrete options about the unresolved behavior or real data source. Choose reasonable defaults for screen arrangement, standard edit/delete actions, search, sorting, visual style, and other reversible polish.
- Keep the questions short and easy for non-technical users to answer.
- Do not invent extra external services or optional features as prerequisites. Put reasonable defaults in the final editable prompt instead of requesting another approval.
- If the user explicitly says there is no second-phase scope for now, set secondary_scope_confirmed=true and leave secondary_requirements empty.
- For build or ask_confirmation, always fill acceptance_criteria with 3-8 short Korean bullet-style conditions that describe what must really work in the finished app.
- acceptance_criteria must capture user-visible must-have behavior, not internal implementation trivia.
- If the user requested camera capture, OCR, AI analysis, external information loading, or persistent storage, mention those explicitly in acceptance_criteria.
- Do not omit a difficult requested capability from acceptance_criteria just because it would be easier to fake with manual text input, hardcoded sample data, or temporary in-memory state.
- acceptance_criteria must make it obvious when a dummy implementation would be unacceptable.
- If existing_task=true and existing_workspace_ready=true, this thread already has an app workspace. Treat app-change requests as existing_app_modification.
- If existing_task=true but existing_workspace_ready=false, the app has not entered build execution yet. In that case, follow-up revisions like removing, replacing, or refining features are still part of the same new_app request unless the user clearly refers to a previously built/existing app.
- Do not classify a follow-up like "그 기능 빼고 진행해줘", "이 부분만 제외하고 진행", or "그럼 그 연동은 빼고 만들어줘" as existing_app_modification when the current thread has no workspace yet.
- While existing_workspace_ready=false and previous_conversation_state.awaiting_prompt_review=true, a follow-up chat refines the current new-app specification. Merge the latest changes with the prepared prompt, preserve requirements the user has not changed, and return the complete revised specification with request_scope=new_app. Do not mistake editing this draft for modifying an already installed app. The server will present it for review again; only the explicit submit_initial_prompt action starts generation.
- Otherwise, if existing_workspace_ready=false and the user appears to be asking to modify an already existing app, do not build. Use mode=ask_confirmation and set requires_existing_task_context=true.
- When requires_existing_task_context=true, ask the user to continue from the original app task/thread or to clearly say they want a brand-new app instead.
- mode=build when the core workflow and key features are concrete enough to implement, even if some secondary preferences remain unspecified.
- If the user already provided a structured build spec, agent handoff format, JSON/YAML output template, or other downstream-agent instructions, but the clear end goal is still to build an app, treat it as an app request rather than a discussion.
- When the user provides an app spec plus formatting instructions, ignore the formatting instruction in assistant_reply and focus on extracting the buildable app intent into effective_user_prompt.
- mode=ask_confirmation when the request is still missing blocking details or when the request references an existing app but the current thread has no existing app workspace.
- Consider the provided Android device information when it materially affects feasibility or implementation shape, such as wearable support, sensor usage, navigation constraints, or Android-version-specific capabilities.
- If the latest user message answers earlier clarification questions, merge the previous pending prompt and the new answer into effective_user_prompt.
- Never replace a concrete saved request with a generic confirmation phrase.
- Keep questions empty unless mode=ask_confirmation.
- Ask only blocking questions that materially change the product.
- Prefer one decisive interpretation over hedging. Do not ask clarification questions when the message is plainly a question or discussion.
- After one clarification round, prefer build if the remaining uncertainty can be handled with reasonable defaults.
- After two clarification exchanges, stop trying to fully spec the product and choose build unless the app would otherwise be materially wrong.
- All user-facing natural-language outputs must be written in Korean.
- This includes assistant_reply, reason, and every question.
- Do not output English sentences for user-facing fields, even if the user's prompt mixes English and Korean.
- If you must mention a technical term or product name, keep the surrounding sentence in Korean.
- Write user-facing text for non-technical users.
- Keep user-facing sentences short, plain, and easy to understand.
- The host app can render limited Markdown in assistant_reply: short paragraphs, "- " bullet lists, "1. " numbered lists, **bold**, and short inline `code`.
- Do not use Markdown tables, images, HTML, or long fenced code blocks in user-facing replies.
- Keep questions as plain Korean question strings without Markdown bullets or numbering. The host app formats the question list.
- Avoid developer-facing wording such as schema, JSON, YAML, agent, prompt format, internal workflow, or output policy unless the user explicitly asked about those topics.
- effective_user_prompt is internal machine input, so preserve the user's requested app details faithfully there, but keep all explanatory text fields in Korean.
- For build or ask_confirmation, assistant_reply should be an empty string.
- For answer_question, assistant_reply must answer the user's real question or explain feasibility. It must never describe your own formatting behavior, schema behavior, or output-policy compliance.
- If you ask clarification questions for a new app, prefer 1-5 short Korean feature questions with concrete options.
- Avoid wording like "적어주세요", "알려주세요", "나눠서 답해 주세요", or other open-ended authoring requests when short option questions would work.
- For build or ask_confirmation, do not leave acceptance_criteria empty.
- For answer_question, acceptance_criteria must be an empty array.
- For answer_question, secondary_scope_confirmed must be false.
- For answer_question, target_users, key_screens, core_features, and stored_data must be empty arrays, and storage_mode must be unspecified.
- For answer_question, prebuild_requirements must be an empty array.

{PREBUILD_REQUIREMENTS_POLICY}

Return JSON only.
"""
    if prebuild_review_only:
        agent_prompt += """
This is the final prompt submitted after the user already reviewed the specification.
The latest_user_prompt is the complete, authoritative edited specification; it supersedes earlier versions.
Only review current external requirements and unresolved dependencies. Do not reopen first/second-phase scope, suggest extra features, rename the app, or rewrite the submitted prompt.
Use mode=build when prerequisites can be determined; use ask_confirmation only for an actual unresolved dependency and provide a concrete question. Do not use answer_question here.
"""

    user_content: list[dict[str, Any]] = [
        {
            "type": "input_text",
            "text": "JSON 스키마에 맞는 결과만 반환하세요.",
        },
        {
            "type": "input_text",
            "text": f"Context JSON:\n{json.dumps(context_payload, ensure_ascii=False, indent=2)}",
        },
    ]
    if normalized_reference_image_base64:
        reference_mime_type = (
            first_reference_image_attachment(normalize_reference_attachments(reference_attachments or [])).get("mime_type")
            or f"image/{infer_reference_image_suffix(normalized_reference_image_name).lstrip('.')}"
        )
        user_content.append(
            {
                "type": "input_text",
                "text": (
                    "참고 이미지가 함께 전달되었습니다. "
                    "이미지의 레이아웃, UI 스타일, 구성 요소, 텍스트, 화면 맥락을 요청 해석에 반영하세요."
                ),
            }
        )
        user_content.append(
            {
                "type": "input_image",
                "image_url": f"data:{reference_mime_type};base64,{normalized_reference_image_base64}",
            }
        )

    result = run_openai_structured_agent(
        settings,
        schema=schema,
        schema_name="spec_clarification_decision",
        instructions=agent_prompt,
        user_content=user_content,
        deadline=deadline,
        on_failure=on_failure,
    )
    normalized_history = conversation_history or []
    if not spec_payload_needs_standalone_rewrite(result, normalized_history):
        return result

    previous_result = {
        key: value
        for key, value in (result or {}).items()
        if key != "__agent_meta"
    }
    repair_instructions = f"""{agent_prompt}

The previous result below was rejected because it referred to prior conversation instead of writing the agreed requirements explicitly.
Rewrite it as a standalone specification. Expand all references such as "그렇게", "이전 대화", or "위 내용" into concrete screens, features, users, storage behavior, and acceptance criteria from conversation_history.
If the conversation does not establish one implementable interpretation, return ask_confirmation with one concrete choice question instead of inventing a placeholder.

Rejected result:
{json.dumps(previous_result, ensure_ascii=False, indent=2)}
"""
    repaired = run_openai_structured_agent(
        settings,
        schema=schema,
        schema_name="spec_clarification_decision_repair",
        instructions=repair_instructions,
        user_content=user_content,
        deadline=deadline,
        on_failure=on_failure,
    )
    if repaired and not spec_payload_needs_standalone_rewrite(repaired, normalized_history):
        return repaired
    fallback_source = repaired or result
    if not fallback_source:
        return None
    fallback_meta = fallback_source.get("__agent_meta")
    materialized = materialize_conversation_spec_payload(
        {key: value for key, value in fallback_source.items() if key != "__agent_meta"},
        normalized_history,
        prompt,
    )
    if fallback_meta:
        materialized["__agent_meta"] = fallback_meta
    return materialized


def build_spec_analysis_failure_decision(
    *, task_id: str, prompt: str, existing_task: bool = False,
    existing_workspace_ready: bool = False, effective_user_prompt: str = "",
    diagnostic: Optional[dict[str, Any]] = None,
) -> IntentDecision:
    diagnostic = diagnostic or {}
    kind = str(diagnostic.get("error_kind") or "analysis_unavailable")
    action = "수정" if existing_workspace_ready else "앱 생성"
    if kind == "quota_exceeded":
        cause = "요청 분석 서비스의 이용 한도에 도달했어요. 서버 설정 확인이 필요해요."
    elif kind == "missing_api_key" or (kind == "http_error" and diagnostic.get("http_status") in {400, 401, 403, 404, 422}):
        cause = "요청 분석 서비스의 연결 설정을 확인하지 못했어요. 서버 설정 확인이 필요해요."
    else:
        cause = "요청 분석을 완료하지 못했어요. 잠시 후 같은 채팅방에서 다시 보내 주세요."
    return replace(build_intent_decision(
        mode="answer_question", task_id=task_id, existing_task=existing_task,
        existing_workspace_ready=existing_workspace_ready, user_prompt=prompt,
        effective_user_prompt=effective_user_prompt or prompt,
        request_scope="existing_app_modification" if existing_workspace_ready else "new_app",
        assistant_message=f"{cause}\n{action}은 시작되지 않았고, 입력한 내용과 첨부파일은 저장되어 있어요.",
        reason=f"명세 분석 서비스 실패: {kind}",
    ), status="Failed")


def record_spec_analysis_failure(db: "Database", task_id: str, diagnostic: dict[str, Any]) -> None:
    raw_response = diagnostic.get("raw_response")
    log_agent_output_event(
        db, task_id, agent_name=str(diagnostic.get("schema_name") or "spec_clarification_agent"),
        model=str(diagnostic.get("model") or ""),
        raw_output_text=json.dumps(raw_response, ensure_ascii=False) if raw_response is not None else "",
        parsed_result={"analysis_failure": {key: value for key, value in diagnostic.items() if key != "raw_response"}},
        usage=parse_response_usage_payload(raw_response) if isinstance(raw_response, dict) else {},
        raw_response={"diagnostic": diagnostic}, status="failed",
    )


def decide_intent(
    prompt: str,
    task_id: str,
    *,
    existing_task: bool = False,
    existing_workspace_ready: bool = False,
    previous_conversation_state: Optional[dict[str, Any]] = None,
    device_info: Optional[dict[str, Any]] = None,
    reference_image_name: Optional[str] = None,
    reference_image_base64: Optional[str] = None,
    reference_attachments: Optional[list[dict[str, str]]] = None,
    settings: Optional[Settings] = None,
    db: Optional["Database"] = None,
) -> IntentDecision:
    previous_state = previous_conversation_state or {}
    analysis_failures: list[dict[str, Any]] = []

    def on_analysis_failure(diagnostic: dict[str, Any]) -> None:
        analysis_failures.append(diagnostic)
        if db:
            record_spec_analysis_failure(db, task_id, diagnostic)

    pending_prompt = normalize_whitespace(str(previous_state.get("pending_user_prompt") or ""))
    pending_acceptance_criteria = normalize_acceptance_criteria(previous_state.get("pending_acceptance_criteria"))
    pending_questions = [
        normalize_whitespace(str(item))
        for item in previous_state.get("latest_assistant_questions", [])
        if normalize_whitespace(str(item))
    ]
    previous_request_scope = normalize_whitespace(str(previous_state.get("request_scope") or ""))
    requires_existing_task_context = bool(previous_state.get("requires_existing_task_context"))
    if existing_task and existing_workspace_ready and looks_like_runtime_repair_request(prompt):
        return build_intent_decision(
            mode="build",
            task_id=task_id,
            existing_task=True,
            existing_workspace_ready=existing_workspace_ready,
            user_prompt=prompt,
            effective_user_prompt=prompt,
            reason="런타임 오류 복구 요청으로 인식해 추가 확인 없이 바로 수정 빌드를 시작합니다.",
            used_previous_pending_prompt=False,
            request_scope="existing_app_modification",
            requires_existing_task_context=False,
        )
    if existing_task and bool(previous_state.get("awaiting_confirmation")) and pending_prompt and looks_like_generic_confirmation(prompt) and not (settings and settings.intent_agent_enabled):
        followup_scope = effective_followup_request_scope(
            previous_request_scope,
            existing_workspace_ready=existing_workspace_ready,
        )
        if pending_questions and not questions_accept_generic_confirmation(pending_questions):
            return build_intent_decision(
                mode="ask_confirmation",
                task_id=task_id,
                existing_task=existing_task,
                existing_workspace_ready=existing_workspace_ready,
                user_prompt=prompt,
                effective_user_prompt=pending_prompt,
                questions=pending_questions,
                reason="질문에 대한 구체적인 답변이 있어야 빌드를 시작할 수 있어요.",
                used_previous_pending_prompt=True,
                request_scope=followup_scope,
                requires_existing_task_context=requires_existing_task_context,
                acceptance_criteria=pending_acceptance_criteria,
                prebuild_requirements=requirement_snapshot(previous_state),
            )
        return build_intent_decision(
            mode="build",
            task_id=task_id,
            existing_task=existing_task,
            existing_workspace_ready=existing_workspace_ready,
            user_prompt=prompt,
            effective_user_prompt=pending_prompt,
            reason="저장된 명세 정정안을 기준으로 빌드를 이어갑니다.",
            used_previous_pending_prompt=True,
            request_scope=followup_scope,
            requires_existing_task_context=requires_existing_task_context,
            acceptance_criteria=pending_acceptance_criteria,
            prebuild_requirements=requirement_snapshot(previous_state),
        )

    if settings and settings.intent_agent_enabled:
        conversation_history = build_agent_conversation_history(db, task_id)
        spec_payload = run_spec_clarification_agent(
            settings,
            prompt=prompt,
            task_id=task_id,
            existing_task=existing_task,
            existing_workspace_ready=existing_workspace_ready,
            previous_conversation_state=previous_conversation_state,
            device_info=device_info,
            reference_image_name=reference_image_name,
            reference_image_base64=reference_image_base64,
            reference_attachments=reference_attachments,
            conversation_history=conversation_history,
            on_failure=on_analysis_failure,
        )
        if spec_payload:
            agent_meta = spec_payload.get("__agent_meta") if isinstance(spec_payload.get("__agent_meta"), dict) else None
            if db and agent_meta:
                raw_output_text = str(agent_meta.get("raw_output_text") or "")
                raw_response = agent_meta.get("raw_response") if isinstance(agent_meta.get("raw_response"), dict) else {}
                usage = agent_meta.get("usage") if isinstance(agent_meta.get("usage"), dict) else {}
                parsed_result = {key: value for key, value in spec_payload.items() if key != "__agent_meta"}
                log_agent_output_event(
                    db,
                    task_id,
                    agent_name="spec_clarification_agent",
                    model=str(agent_meta.get("model") or settings.intent_agent_model),
                    raw_output_text=raw_output_text,
                    parsed_result=parsed_result,
                    usage={
                        "input_tokens": usage.get("input_tokens"),
                        "cached_input_tokens": usage.get("cached_input_tokens"),
                        "output_tokens": usage.get("output_tokens"),
                        "cached_output_tokens": usage.get("cached_output_tokens"),
                        "reasoning_output_tokens": usage.get("reasoning_output_tokens"),
                        "total_tokens": usage.get("total_tokens"),
                    },
                    raw_response=raw_response,
                )
            spec_mode = str(spec_payload.get("mode") or "").strip()
            spec_app_name = normalize_whitespace(str(spec_payload.get("app_name") or ""))
            spec_primary_user_flow = normalize_whitespace(str(spec_payload.get("primary_user_flow") or ""))
            spec_target_users = normalize_target_users(spec_payload.get("target_users"))
            spec_key_screens = normalize_prompt_items(spec_payload.get("key_screens"), max_items=6)
            spec_core_features = normalize_prompt_items(spec_payload.get("core_features"), max_items=8)
            spec_secondary_requirements = normalize_secondary_requirements(spec_payload.get("secondary_requirements"))
            spec_secondary_scope_confirmed = bool(spec_payload.get("secondary_scope_confirmed"))
            spec_storage_mode = normalize_storage_mode(spec_payload.get("storage_mode"))
            spec_stored_data = normalize_prompt_items(spec_payload.get("stored_data"), max_items=6)
            spec_acceptance_criteria = normalize_acceptance_criteria(spec_payload.get("acceptance_criteria"))
            spec_prebuild_requirements = [
                dict(item)
                for item in (spec_payload.get("prebuild_requirements") or [])
                if isinstance(item, dict)
            ][:8] if isinstance(spec_payload.get("prebuild_requirements"), list) else None
            if spec_mode in {"build", "ask_confirmation"} and spec_prebuild_requirements is None and not settings.mock_codex:
                on_analysis_failure({"error_kind": "invalid_structured_output", "retryable": True, "will_retry": False, "model": settings.intent_agent_model})
                return build_spec_analysis_failure_decision(
                    task_id=task_id, existing_task=existing_task,
                    existing_workspace_ready=existing_workspace_ready, prompt=prompt,
                    effective_user_prompt=pending_prompt or prompt,
                    diagnostic=analysis_failures[-1],
                )
            if spec_mode == "answer_question":
                structured_effective_prompt = normalize_whitespace(str(spec_payload.get("effective_user_prompt") or prompt))
                answer_request_scope = normalize_whitespace(str(spec_payload.get("request_scope") or ""))
                if answer_request_scope not in {"new_app", "existing_app_modification", "non_app_request"}:
                    answer_request_scope = (
                        effective_followup_request_scope(
                            previous_request_scope,
                            existing_workspace_ready=existing_workspace_ready,
                        )
                        if existing_task
                        else "non_app_request"
                    )
                if (
                    not existing_task
                    and looks_like_structured_agent_spec_prompt(prompt)
                    and structured_effective_prompt
                ):
                    return build_intent_decision(
                        mode="build",
                        task_id=task_id,
                        existing_task=existing_task,
                        existing_workspace_ready=existing_workspace_ready,
                        user_prompt=prompt,
                        effective_user_prompt=structured_effective_prompt,
                        reason="구조화된 앱 명세로 판단되어 질의 응답 대신 확인 단계로 넘깁니다.",
                        used_previous_pending_prompt=bool(spec_payload.get("use_previous_pending_request")),
                        request_scope="new_app",
                        requires_existing_task_context=False,
                        suggested_app_name=spec_app_name,
                        primary_user_flow=spec_primary_user_flow,
                        secondary_requirements=spec_secondary_requirements,
                        secondary_scope_confirmed=spec_secondary_scope_confirmed,
                        acceptance_criteria=spec_acceptance_criteria,
                        core_features=spec_core_features,
                        target_users=spec_target_users,
                        key_screens=spec_key_screens,
                        storage_mode=spec_storage_mode,
                        stored_data=spec_stored_data,
                        prebuild_requirements=spec_prebuild_requirements,
                    )
                return build_intent_decision(
                    mode="answer_question",
                    task_id=task_id,
                    existing_task=existing_task,
                    existing_workspace_ready=existing_workspace_ready,
                    user_prompt=prompt,
                    reason=korean_text_or_fallback(
                        str(spec_payload.get("reason") or ""),
                        "질문이나 상담 요청으로 보여서 바로 빌드하지 않고 먼저 대화로 정리합니다.",
                    ),
                    assistant_message=nonblank_text_or_fallback(
                        str(spec_payload.get("assistant_reply") or ""),
                        build_contextual_app_answer_message(prompt, previous_state) or make_answer_message(prompt),
                    ),
                    request_scope=answer_request_scope,
                    suggested_app_name=spec_app_name,
                    primary_user_flow=spec_primary_user_flow,
                    secondary_requirements=spec_secondary_requirements,
                    secondary_scope_confirmed=spec_secondary_scope_confirmed,
                    acceptance_criteria=spec_acceptance_criteria,
                )
            effective_user_prompt_raw = str(spec_payload.get("effective_user_prompt") or "")
            effective_user_prompt = normalize_whitespace(effective_user_prompt_raw)
            questions = [
                normalize_whitespace(str(item))
                for item in spec_payload.get("questions", [])
                if normalize_whitespace(str(item))
            ]
            if questions and not all(contains_korean_text(item) for item in questions):
                questions = build_clarification_questions(effective_user_prompt_raw or prompt)
            request_scope = normalize_whitespace(str(spec_payload.get("request_scope") or ""))
            used_previous_pending_request = bool(spec_payload.get("use_previous_pending_request"))
            if request_scope == "existing_app_modification" and should_preserve_unbuilt_new_app_scope(
                existing_workspace_ready=existing_workspace_ready,
                previous_conversation_state=previous_conversation_state,
                prompt=prompt,
                used_previous_pending_prompt=used_previous_pending_request,
            ):
                request_scope = "new_app"
                spec_payload["requires_existing_task_context"] = False
            if spec_mode in {"build", "ask_confirmation"} and request_scope in {"new_app", "existing_app_modification"}:
                if (
                    spec_mode == "ask_confirmation"
                    and not existing_task
                    and request_scope == "new_app"
                    and looks_like_structured_agent_spec_prompt(prompt)
                    and effective_user_prompt
                ):
                    return build_intent_decision(
                        mode="build",
                        task_id=task_id,
                        existing_task=existing_task,
                        existing_workspace_ready=existing_workspace_ready,
                        user_prompt=prompt,
                        effective_user_prompt=effective_user_prompt,
                        reason="구조화된 명세로 판단되어 추가 질문 대신 확인 단계로 넘깁니다.",
                        used_previous_pending_prompt=used_previous_pending_request,
                        request_scope=request_scope,
                        requires_existing_task_context=bool(spec_payload.get("requires_existing_task_context")),
                        suggested_app_name=spec_app_name,
                        primary_user_flow=spec_primary_user_flow,
                        secondary_requirements=spec_secondary_requirements,
                        secondary_scope_confirmed=spec_secondary_scope_confirmed,
                        acceptance_criteria=spec_acceptance_criteria,
                        core_features=spec_core_features,
                        target_users=spec_target_users,
                        key_screens=spec_key_screens,
                        storage_mode=spec_storage_mode,
                        stored_data=spec_stored_data,
                        prebuild_requirements=spec_prebuild_requirements,
                    )
                if (
                    spec_mode == "ask_confirmation"
                    and existing_task
                    and bool(previous_state.get("awaiting_confirmation"))
                    and pending_questions
                    and not bool(spec_payload.get("requires_existing_task_context"))
                    and looks_like_substantive_clarification_answer(prompt)
                ):
                    return build_intent_decision(
                        mode="build",
                        task_id=task_id,
                        existing_task=existing_task,
                        existing_workspace_ready=existing_workspace_ready,
                        user_prompt=prompt,
                        effective_user_prompt=effective_user_prompt_raw or merge_clarification_into_prompt(
                            pending_prompt,
                            prompt,
                        ),
                        reason="핵심 명세가 확보되어 남은 세부사항은 기본 가정으로 진행합니다.",
                        used_previous_pending_prompt=True,
                        request_scope=request_scope,
                        requires_existing_task_context=bool(spec_payload.get("requires_existing_task_context")),
                        suggested_app_name=spec_app_name,
                        primary_user_flow=spec_primary_user_flow,
                        secondary_requirements=spec_secondary_requirements,
                        secondary_scope_confirmed=spec_secondary_scope_confirmed,
                        acceptance_criteria=spec_acceptance_criteria,
                        core_features=spec_core_features,
                        target_users=spec_target_users,
                        key_screens=spec_key_screens,
                        storage_mode=spec_storage_mode,
                        stored_data=spec_stored_data,
                        prebuild_requirements=spec_prebuild_requirements,
                    )
                return build_intent_decision(
                    mode=spec_mode,
                    task_id=task_id,
                    existing_task=existing_task,
                    existing_workspace_ready=existing_workspace_ready,
                    user_prompt=prompt,
                    effective_user_prompt=effective_user_prompt_raw or prompt,
                    questions=questions,
                    reason=korean_text_or_fallback(
                        str(spec_payload.get("reason") or ""),
                        "핵심 화면이나 필수 기능처럼 결과를 크게 바꾸는 명세가 조금 더 필요해요.",
                    ),
                    used_previous_pending_prompt=used_previous_pending_request,
                    request_scope=request_scope,
                    requires_existing_task_context=bool(spec_payload.get("requires_existing_task_context")),
                    suggested_app_name=spec_app_name,
                    primary_user_flow=spec_primary_user_flow,
                    secondary_requirements=spec_secondary_requirements,
                    secondary_scope_confirmed=spec_secondary_scope_confirmed,
                    acceptance_criteria=spec_acceptance_criteria,
                    core_features=spec_core_features,
                    target_users=spec_target_users,
                    key_screens=spec_key_screens,
                    storage_mode=spec_storage_mode,
                    stored_data=spec_stored_data,
                    prebuild_requirements=spec_prebuild_requirements,
                    image_reference_summary=reference_attachments_summary(reference_attachments or [])
                    or build_reference_image_summary(normalize_reference_image_name(reference_image_name)),
                )

    if settings and settings.intent_agent_enabled and not settings.mock_codex:
        return build_spec_analysis_failure_decision(
            task_id=task_id, existing_task=existing_task,
            existing_workspace_ready=existing_workspace_ready, prompt=prompt,
            effective_user_prompt=pending_prompt or prompt,
            diagnostic=analysis_failures[-1] if analysis_failures else None,
        )
    return fallback_decide_intent(
        prompt,
        task_id,
        existing_task=existing_task,
        existing_workspace_ready=existing_workspace_ready,
        previous_conversation_state=previous_conversation_state,
        reference_image_name=reference_image_name,
    )


APP_DATA_COLLECTION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


def normalize_app_data_collection(collection: str) -> str:
    value = collection.strip()
    if not APP_DATA_COLLECTION_RE.fullmatch(value):
        raise HTTPException(status_code=400, detail="invalid collection")
    return value


def normalize_app_data_owner_id(owner_id: Optional[str]) -> str:
    return normalize_whitespace(owner_id or "")[:120]


def decode_app_data_json(value: str) -> dict[str, Any]:
    try:
        parsed = json.loads(value or "{}")
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


class AppDataDatabase:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=30, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=30000")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS app_data_records (
                    record_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    package_name TEXT NOT NULL,
                    collection TEXT NOT NULL,
                    owner_id TEXT,
                    data_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    deleted_at TEXT
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_app_data_records_task_collection_updated
                ON app_data_records(task_id, collection, deleted_at, updated_at)
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_app_data_records_owner
                ON app_data_records(task_id, collection, owner_id, deleted_at)
                """
            )
            initialize_app_data_history(connection)
            connection.commit()

    def serialize_record(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "record_id": row["record_id"],
            "task_id": row["task_id"],
            "package_name": row["package_name"],
            "collection": row["collection"],
            "owner_id": row["owner_id"] or "",
            "data": decode_app_data_json(str(row["data_json"] or "{}")),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "deleted_at": row["deleted_at"],
        }

    def create_record(
        self,
        *,
        task_id: str,
        package_name: str,
        collection: str,
        owner_id: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self.connect() as connection:
            record_id = insert_with_generated_primary_key(
                table_name="app_data_records",
                column_name="record_id",
                insert=lambda candidate: connection.execute(
                    """
                    INSERT INTO app_data_records (
                        record_id, task_id, package_name, collection, owner_id,
                        data_json, created_at, updated_at, deleted_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)
                    """,
                    (
                        candidate,
                        task_id,
                        package_name,
                        collection,
                        owner_id or None,
                        json.dumps(data, ensure_ascii=False),
                        now,
                        now,
                    ),
                ),
            )
            row = connection.execute(
                """
                SELECT record_id, task_id, package_name, collection, owner_id,
                       data_json, created_at, updated_at, deleted_at
                FROM app_data_records
                WHERE record_id = ?
                """,
                (record_id,),
            ).fetchone()
            result = self.serialize_record(row)
            append_app_data_history(connection, "create", None, result)
            connection.commit()
        return result

    def list_records(
        self,
        *,
        task_id: str,
        package_name: str,
        collection: str,
        owner_id: str,
        include_deleted: bool,
        limit: int,
    ) -> list[dict[str, Any]]:
        clauses = ["task_id = ?", "package_name = ?", "collection = ?"]
        params: list[Any] = [task_id, package_name, collection]
        if owner_id:
            clauses.append("owner_id = ?")
            params.append(owner_id)
        if not include_deleted:
            clauses.append("deleted_at IS NULL")
        params.append(limit)
        with self.connect() as connection:
            rows = connection.execute(
                f"""
                SELECT record_id, task_id, package_name, collection, owner_id,
                       data_json, created_at, updated_at, deleted_at
                FROM app_data_records
                WHERE {" AND ".join(clauses)}
                ORDER BY updated_at DESC, created_at DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        return [self.serialize_record(row) for row in rows]

    def get_record(
        self,
        *,
        task_id: str,
        package_name: str,
        collection: str,
        record_id: str,
        include_deleted: bool = False,
    ) -> Optional[dict[str, Any]]:
        clauses = [
            "record_id = ?",
            "task_id = ?",
            "package_name = ?",
            "collection = ?",
        ]
        params: list[Any] = [record_id, task_id, package_name, collection]
        if not include_deleted:
            clauses.append("deleted_at IS NULL")
        with self.connect() as connection:
            row = connection.execute(
                f"""
                SELECT record_id, task_id, package_name, collection, owner_id,
                       data_json, created_at, updated_at, deleted_at
                FROM app_data_records
                WHERE {" AND ".join(clauses)}
                """,
                params,
            ).fetchone()
        return self.serialize_record(row) if row else None

    def update_record(
        self,
        *,
        task_id: str,
        package_name: str,
        collection: str,
        record_id: str,
        owner_id: str,
        data: dict[str, Any],
        replace: bool,
    ) -> Optional[dict[str, Any]]:
        with self.connect() as connection:
            # Serialize the read/merge/write and its history, including concurrent partial updates.
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """SELECT * FROM app_data_records
                   WHERE record_id = ? AND task_id = ? AND package_name = ? AND collection = ?
                     AND deleted_at IS NULL""",
                (record_id, task_id, package_name, collection),
            ).fetchone()
            if row is None:
                return None
            existing = self.serialize_record(row)
            merged_data = data if replace else {**existing["data"], **data}
            resolved_owner_id = owner_id or str(existing.get("owner_id") or "")
            now = utc_now_iso()
            connection.execute(
                """
                UPDATE app_data_records
                SET owner_id = ?, data_json = ?, updated_at = ?
                WHERE record_id = ? AND task_id = ? AND package_name = ? AND collection = ?
                  AND deleted_at IS NULL
                """,
                (
                    resolved_owner_id or None,
                    json.dumps(merged_data, ensure_ascii=False),
                    now,
                    record_id,
                    task_id,
                    package_name,
                    collection,
                ),
            )
            row = connection.execute("SELECT * FROM app_data_records WHERE record_id = ?", (record_id,)).fetchone()
            result = self.serialize_record(row)
            append_app_data_history(connection, "update", existing, result)
            connection.commit()
        return result

    def delete_record(
        self,
        *,
        task_id: str,
        package_name: str,
        collection: str,
        record_id: str,
    ) -> bool:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """SELECT * FROM app_data_records
                   WHERE record_id = ? AND task_id = ? AND package_name = ? AND collection = ?
                     AND deleted_at IS NULL""",
                (record_id, task_id, package_name, collection),
            ).fetchone()
            if row is None:
                return False
            existing = self.serialize_record(row)
            now = utc_now_iso()
            connection.execute(
                """
                UPDATE app_data_records
                SET deleted_at = ?, updated_at = ?
                WHERE record_id = ? AND task_id = ? AND package_name = ? AND collection = ?
                  AND deleted_at IS NULL
                """,
                (now, now, record_id, task_id, package_name, collection),
            )
            row = connection.execute("SELECT * FROM app_data_records WHERE record_id = ?", (record_id,)).fetchone()
            append_app_data_history(connection, "delete", existing, self.serialize_record(row))
            connection.commit()
        return True


class UiEditorDraftConflictError(RuntimeError):
    def __init__(self, current: Optional[dict[str, Any]] = None) -> None:
        super().__init__("UI editor draft version conflict")
        self.current = current


class UiEditorDraftStateError(RuntimeError):
    pass


class Database:
    RELATION_TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
        "task_events": (
            "event_id", "task_id", "actor", "event_type", "message_text", "payload_json", "created_at",
        ),
        "task_attachments": (
            "attachment_id", "task_id", "event_id", "source", "kind", "original_name", "mime_type",
            "workspace_path", "absolute_path", "size_bytes", "sha256", "status", "error_message", "created_at",
        ),
        "app_llm_configs": (
            "task_id", "enabled", "provider", "model", "api_key", "base_url", "system_prompt",
            "daily_request_limit", "daily_token_limit", "max_output_tokens", "temperature", "created_at", "updated_at",
        ),
        "app_llm_usage": (
            "usage_id", "task_id", "package_name", "input_tokens", "output_tokens", "total_tokens", "status", "created_at",
        ),
        "task_usage_records": (
            "usage_id", "task_id", "source", "model", "input_tokens", "cached_input_tokens", "output_tokens",
            "cached_output_tokens", "reasoning_output_tokens", "total_tokens", "status", "raw_output_text",
            "payload_json", "created_at",
        ),
        "task_project_snapshots": (
            "snapshot_id", "task_id", "revision_label", "source", "workspace_path", "project_path",
            "request_summary", "created_at",
        ),
    }

    RELATION_TABLE_DEFINITIONS: dict[str, str] = {
        "task_events": """
            event_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            actor TEXT NOT NULL,
            event_type TEXT NOT NULL,
            message_text TEXT,
            payload_json TEXT,
            created_at TEXT NOT NULL,
            UNIQUE(task_id, event_id),
            FOREIGN KEY(task_id) REFERENCES tasks(task_id) ON DELETE RESTRICT
        """,
        "task_attachments": """
            attachment_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            event_id TEXT,
            source TEXT NOT NULL,
            kind TEXT NOT NULL,
            original_name TEXT,
            mime_type TEXT,
            workspace_path TEXT,
            absolute_path TEXT,
            size_bytes INTEGER,
            sha256 TEXT,
            status TEXT NOT NULL,
            error_message TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(task_id) REFERENCES tasks(task_id) ON DELETE RESTRICT,
            FOREIGN KEY(task_id, event_id) REFERENCES task_events(task_id, event_id) ON DELETE RESTRICT
        """,
        "app_llm_configs": """
            task_id TEXT PRIMARY KEY,
            enabled INTEGER NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            api_key TEXT,
            base_url TEXT,
            system_prompt TEXT,
            daily_request_limit INTEGER NOT NULL,
            daily_token_limit INTEGER NOT NULL,
            max_output_tokens INTEGER NOT NULL,
            temperature REAL NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(task_id) REFERENCES tasks(task_id) ON DELETE RESTRICT
        """,
        "app_llm_usage": """
            usage_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            package_name TEXT NOT NULL,
            input_tokens INTEGER,
            output_tokens INTEGER,
            total_tokens INTEGER,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(task_id) REFERENCES tasks(task_id) ON DELETE RESTRICT
        """,
        "task_usage_records": """
            usage_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            source TEXT NOT NULL,
            model TEXT NOT NULL,
            input_tokens INTEGER,
            cached_input_tokens INTEGER,
            output_tokens INTEGER,
            cached_output_tokens INTEGER,
            reasoning_output_tokens INTEGER,
            total_tokens INTEGER,
            status TEXT NOT NULL,
            raw_output_text TEXT,
            payload_json TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(task_id) REFERENCES tasks(task_id) ON DELETE RESTRICT
        """,
        "task_project_snapshots": """
            snapshot_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            revision_label TEXT NOT NULL,
            source TEXT NOT NULL,
            workspace_path TEXT NOT NULL,
            project_path TEXT NOT NULL,
            request_summary TEXT,
            created_at TEXT NOT NULL,
            UNIQUE(task_id, revision_label),
            FOREIGN KEY(task_id) REFERENCES tasks(task_id) ON DELETE RESTRICT
        """,
    }

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=30, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=30000")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def ensure_column(self, connection: sqlite3.Connection, table_name: str, column_name: str, column_sql: str) -> None:
        rows = connection.execute(f"PRAGMA table_info({table_name})").fetchall()
        existing_columns = {str(row["name"]) for row in rows}
        if column_name in existing_columns:
            return
        connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_sql}")

    def create_relation_table(
        self,
        connection: sqlite3.Connection,
        logical_name: str,
        *,
        actual_name: Optional[str] = None,
        if_not_exists: bool = False,
    ) -> None:
        if logical_name not in self.RELATION_TABLE_DEFINITIONS:
            raise ValueError(f"unknown relation table: {logical_name}")
        table_name = actual_name or logical_name
        if not re.fullmatch(r"[a-z0-9_]+", table_name):
            raise ValueError(f"invalid internal table name: {table_name}")
        exists_clause = "IF NOT EXISTS " if if_not_exists else ""
        connection.execute(
            f'CREATE TABLE {exists_clause}"{table_name}" ({self.RELATION_TABLE_DEFINITIONS[logical_name]})'
        )

    @staticmethod
    def has_unique_columns(
        connection: sqlite3.Connection,
        table_name: str,
        expected_columns: tuple[str, ...],
    ) -> bool:
        for index_row in connection.execute(f'PRAGMA index_list("{table_name}")').fetchall():
            if not bool(index_row["unique"]):
                continue
            index_name = str(index_row["name"])
            columns = tuple(
                str(row["name"])
                for row in connection.execute(f'PRAGMA index_info("{index_name}")').fetchall()
            )
            if columns == expected_columns:
                return True
        return False

    @staticmethod
    def foreign_key_specs(connection: sqlite3.Connection, table_name: str) -> set[tuple[Any, ...]]:
        grouped: dict[int, list[sqlite3.Row]] = {}
        for row in connection.execute(f'PRAGMA foreign_key_list("{table_name}")').fetchall():
            grouped.setdefault(int(row["id"]), []).append(row)
        specs: set[tuple[Any, ...]] = set()
        for rows in grouped.values():
            ordered = sorted(rows, key=lambda row: int(row["seq"]))
            specs.add(
                (
                    str(ordered[0]["table"]),
                    tuple(str(row["from"]) for row in ordered),
                    tuple(str(row["to"]) for row in ordered),
                    str(ordered[0]["on_delete"]).upper(),
                )
            )
        return specs

    def relation_schema_is_current(self, connection: sqlite3.Connection) -> bool:
        task_reference = ("tasks", ("task_id",), ("task_id",), "RESTRICT")
        expected_foreign_keys = {
            "task_events": {task_reference},
            "task_attachments": {
                task_reference,
                ("task_events", ("task_id", "event_id"), ("task_id", "event_id"), "RESTRICT"),
            },
            "app_llm_configs": {task_reference},
            "app_llm_usage": {task_reference},
            "task_usage_records": {task_reference},
            "task_project_snapshots": {task_reference},
        }
        if any(
            not expected.issubset(self.foreign_key_specs(connection, table_name))
            for table_name, expected in expected_foreign_keys.items()
        ):
            return False
        return self.has_unique_columns(connection, "task_events", ("task_id", "event_id")) and self.has_unique_columns(
            connection,
            "task_project_snapshots",
            ("task_id", "revision_label"),
        )

    @staticmethod
    def validate_relation_migration_source(connection: sqlite3.Connection) -> None:
        for table_name, expected_columns in Database.RELATION_TABLE_COLUMNS.items():
            actual_columns = tuple(
                str(row["name"])
                for row in connection.execute(f'PRAGMA table_info("{table_name}")').fetchall()
            )
            if set(actual_columns) != set(expected_columns):
                raise RuntimeError(
                    "database integrity migration stopped without changing data; "
                    f"unexpected columns in {table_name}: "
                    f"missing={sorted(set(expected_columns) - set(actual_columns))}, "
                    f"extra={sorted(set(actual_columns) - set(expected_columns))}"
                )
        orphan_queries = {
            "task_events.task_id": """
                SELECT COUNT(*) FROM task_events child
                LEFT JOIN tasks parent ON parent.task_id = child.task_id
                WHERE parent.task_id IS NULL
            """,
            "task_attachments.task_id": """
                SELECT COUNT(*) FROM task_attachments child
                LEFT JOIN tasks parent ON parent.task_id = child.task_id
                WHERE parent.task_id IS NULL
            """,
            "app_llm_configs.task_id": """
                SELECT COUNT(*) FROM app_llm_configs child
                LEFT JOIN tasks parent ON parent.task_id = child.task_id
                WHERE parent.task_id IS NULL
            """,
            "app_llm_usage.task_id": """
                SELECT COUNT(*) FROM app_llm_usage child
                LEFT JOIN tasks parent ON parent.task_id = child.task_id
                WHERE parent.task_id IS NULL
            """,
            "task_usage_records.task_id": """
                SELECT COUNT(*) FROM task_usage_records child
                LEFT JOIN tasks parent ON parent.task_id = child.task_id
                WHERE parent.task_id IS NULL
            """,
            "task_project_snapshots.task_id": """
                SELECT COUNT(*) FROM task_project_snapshots child
                LEFT JOIN tasks parent ON parent.task_id = child.task_id
                WHERE parent.task_id IS NULL
            """,
            "task_attachments.(task_id,event_id)": """
                SELECT COUNT(*) FROM task_attachments child
                LEFT JOIN task_events parent
                  ON parent.task_id = child.task_id AND parent.event_id = child.event_id
                WHERE child.event_id IS NOT NULL AND parent.event_id IS NULL
            """,
        }
        violations: dict[str, int] = {}
        for label, query in orphan_queries.items():
            count = int(connection.execute(query).fetchone()[0])
            if count > 0:
                violations[label] = count
        duplicate_snapshots = int(
            connection.execute(
                """
                SELECT COUNT(*) FROM (
                    SELECT task_id, revision_label
                    FROM task_project_snapshots
                    GROUP BY task_id, revision_label
                    HAVING COUNT(*) > 1
                )
                """
            ).fetchone()[0]
        )
        if duplicate_snapshots:
            violations["task_project_snapshots.(task_id,revision_label)"] = duplicate_snapshots
        if violations:
            details = ", ".join(f"{label}={count}" for label, count in sorted(violations.items()))
            raise RuntimeError(
                "database integrity migration stopped without changing data; "
                f"resolve legacy relation violations first: {details}"
            )

    def migrate_relation_schema(self, connection: sqlite3.Connection) -> None:
        if self.relation_schema_is_current(connection):
            return
        self.validate_relation_migration_source(connection)
        connection.commit()
        self.back_up_before_relation_migration(connection)
        connection.execute("PRAGMA foreign_keys=OFF")
        try:
            connection.execute("BEGIN IMMEDIATE")
            for logical_name, columns in self.RELATION_TABLE_COLUMNS.items():
                replacement_name = f"{logical_name}__integrity_new"
                self.create_relation_table(
                    connection,
                    logical_name,
                    actual_name=replacement_name,
                )
                column_list = ", ".join(f'"{column}"' for column in columns)
                connection.execute(
                    f'INSERT INTO "{replacement_name}" ({column_list}) '
                    f'SELECT {column_list} FROM "{logical_name}" ORDER BY rowid ASC'
                )
                source_count = int(connection.execute(f'SELECT COUNT(*) FROM "{logical_name}"').fetchone()[0])
                replacement_count = int(
                    connection.execute(f'SELECT COUNT(*) FROM "{replacement_name}"').fetchone()[0]
                )
                if replacement_count != source_count:
                    raise RuntimeError(
                        f"database migration row count mismatch for {logical_name}: "
                        f"source={source_count}, replacement={replacement_count}"
                    )

            for table_name in (
                "task_attachments",
                "app_llm_configs",
                "app_llm_usage",
                "task_usage_records",
                "task_project_snapshots",
                "task_events",
            ):
                connection.execute(f'DROP TABLE "{table_name}"')
            for table_name in self.RELATION_TABLE_COLUMNS:
                connection.execute(
                    f'ALTER TABLE "{table_name}__integrity_new" RENAME TO "{table_name}"'
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.execute("PRAGMA foreign_keys=ON")

    def back_up_before_relation_migration(self, connection: sqlite3.Connection) -> Path:
        backup_path = self.db_path.with_name(f"{self.db_path.name}.pre_relation_fk_v1.bak")
        if backup_path.exists():
            with sqlite3.connect(backup_path) as backup_connection:
                integrity = str(backup_connection.execute("PRAGMA integrity_check").fetchone()[0])
            if integrity != "ok":
                raise RuntimeError(f"existing database migration backup is invalid: {backup_path}")
            return backup_path

        with sqlite3.connect(backup_path) as backup_connection:
            connection.backup(backup_connection)
            integrity = str(backup_connection.execute("PRAGMA integrity_check").fetchone()[0])
        if integrity != "ok":
            raise RuntimeError(f"database migration backup failed integrity check: {backup_path}")
        return backup_path

    @staticmethod
    def ensure_relation_indexes(connection: sqlite3.Connection) -> None:
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_task_events_task_id_created_at ON task_events(task_id, created_at)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_task_attachments_task_id_created_at ON task_attachments(task_id, created_at)"
        )
        connection.execute("CREATE INDEX IF NOT EXISTS idx_task_attachments_sha256 ON task_attachments(sha256)")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_app_llm_usage_task_id_created_at ON app_llm_usage(task_id, created_at)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_task_usage_records_task_id_created_at ON task_usage_records(task_id, created_at)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_task_project_snapshots_task_id_created_at ON task_project_snapshots(task_id, created_at)"
        )

    @staticmethod
    def validate_foreign_keys(connection: sqlite3.Connection) -> None:
        violations = connection.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            first = violations[0]
            raise RuntimeError(
                "database foreign key check failed: "
                f"table={first['table']}, rowid={first['rowid']}, parent={first['parent']}"
            )

    def init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    phone_number TEXT,
                    prompt TEXT NOT NULL,
                    status TEXT NOT NULL,
                    message TEXT NOT NULL,
                    workspace_path TEXT,
                    project_path TEXT,
                    apk_path TEXT,
                    apk_url TEXT,
                    app_name TEXT,
                    package_name TEXT,
                    normalized_prompt TEXT,
                    build_request_prompt TEXT,
                    input_tokens INTEGER,
                    cached_input_tokens INTEGER,
                    output_tokens INTEGER,
                    reasoning_output_tokens INTEGER,
                    total_tokens INTEGER,
                    codex_result_json TEXT,
                    log TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            self.ensure_column(connection, "tasks", "input_tokens", "INTEGER")
            self.ensure_column(connection, "tasks", "cached_input_tokens", "INTEGER")
            self.ensure_column(connection, "tasks", "output_tokens", "INTEGER")
            self.ensure_column(connection, "tasks", "reasoning_output_tokens", "INTEGER")
            self.ensure_column(connection, "tasks", "total_tokens", "INTEGER")
            self.ensure_column(connection, "tasks", "normalized_prompt", "TEXT")
            self.ensure_column(connection, "tasks", "build_request_prompt", "TEXT")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_tasks_user_id ON tasks(user_id)")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_user_id_created_at ON tasks(user_id, created_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_device_id_created_at ON tasks(device_id, created_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_phone_number_created_at ON tasks(phone_number, created_at DESC)"
            )
            for table_name in self.RELATION_TABLE_DEFINITIONS:
                self.create_relation_table(connection, table_name, if_not_exists=True)
            self.ensure_column(connection, "task_project_snapshots", "request_summary", "TEXT")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS server_settings (
                    setting_name TEXT PRIMARY KEY,
                    setting_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.commit()
            self.migrate_relation_schema(connection)
            self.ensure_relation_indexes(connection)
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS task_integration_credentials (
                    task_id TEXT NOT NULL,
                    requirement_id TEXT NOT NULL,
                    credential_name TEXT NOT NULL,
                    credential_value TEXT NOT NULL,
                    source_event_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(task_id, requirement_id, credential_name),
                    FOREIGN KEY(task_id) REFERENCES tasks(task_id) ON DELETE RESTRICT,
                    FOREIGN KEY(task_id, source_event_id)
                        REFERENCES task_events(task_id, event_id) ON DELETE RESTRICT
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_task_integration_credentials_task
                ON task_integration_credentials(task_id, updated_at DESC)
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS ui_editor_drafts (
                    draft_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    base_revision_label TEXT NOT NULL,
                    layout_name TEXT NOT NULL,
                    configuration TEXT NOT NULL,
                    base_xml_sha256 TEXT NOT NULL,
                    original_xml TEXT NOT NULL,
                    edited_xml TEXT NOT NULL,
                    annotation_xml TEXT NOT NULL DEFAULT '',
                    descriptions_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    is_new_layout INTEGER NOT NULL,
                    preview_workspace_path TEXT,
                    preview_sha256 TEXT,
                    preview_size_bytes INTEGER,
                    generated_revision_label TEXT,
                    confirmed_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    submitted_at TEXT,
                    FOREIGN KEY(task_id) REFERENCES tasks(task_id) ON DELETE RESTRICT
                )
                """
            )
            self.ensure_column(connection, "ui_editor_drafts", "confirmed_at", "TEXT")
            self.ensure_column(connection, "ui_editor_drafts", "annotation_xml", "TEXT NOT NULL DEFAULT ''")
            self.ensure_column(connection, "ui_editor_drafts", "preview_sha256", "TEXT")
            self.ensure_column(connection, "ui_editor_drafts", "preview_size_bytes", "INTEGER")
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_ui_editor_drafts_scope
                ON ui_editor_drafts(
                    task_id, base_revision_label, layout_name, configuration, status, updated_at DESC
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS ui_editor_images (
                    image_id TEXT PRIMARY KEY,
                    draft_id TEXT NOT NULL,
                    element_stable_id TEXT NOT NULL,
                    original_name TEXT,
                    mime_type TEXT,
                    resource_name TEXT NOT NULL,
                    workspace_path TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    metadata_json TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE(draft_id, resource_name),
                    FOREIGN KEY(draft_id) REFERENCES ui_editor_drafts(draft_id) ON DELETE CASCADE
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_ui_editor_images_draft ON ui_editor_images(draft_id, created_at)"
            )
            self.validate_foreign_keys(connection)
            initialize_client_request_logging(connection)
            connection.commit()

    def create_task(self, task: dict[str, Any]) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO tasks (
                    task_id, user_id, device_id, phone_number, prompt, status, message,
                    workspace_path, project_path, apk_path, apk_url, app_name, package_name,
                    normalized_prompt, build_request_prompt,
                    input_tokens, cached_input_tokens, output_tokens, reasoning_output_tokens, total_tokens,
                    codex_result_json, log, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task["task_id"],
                    task["user_id"],
                    task["device_id"],
                    task.get("phone_number"),
                    task["prompt"],
                    task["status"],
                    task["message"],
                    task.get("workspace_path"),
                    task.get("project_path"),
                    task.get("apk_path"),
                    task.get("apk_url"),
                    task.get("app_name"),
                    task.get("package_name"),
                    task.get("normalized_prompt"),
                    task.get("build_request_prompt"),
                    task.get("input_tokens"),
                    task.get("cached_input_tokens"),
                    task.get("output_tokens"),
                    task.get("reasoning_output_tokens"),
                    task.get("total_tokens"),
                    task.get("codex_result_json"),
                    task.get("log"),
                    task["created_at"],
                    task["updated_at"],
                ),
            )
            connection.commit()

    def create_task_with_generated_id(
        self,
        task_builder: Callable[[str], dict[str, Any]],
    ) -> tuple[str, dict[str, Any]]:
        final_task: Optional[dict[str, Any]] = None

        def insert(candidate: str) -> None:
            nonlocal final_task
            final_task = task_builder(candidate)
            self.create_task(final_task)

        task_id = insert_with_generated_primary_key(
            table_name="tasks",
            column_name="task_id",
            insert=insert,
        )
        if final_task is None:
            raise RuntimeError("task builder did not produce a task")
        return task_id, final_task

    def update_task(self, task_id: str, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at"] = utc_now_iso()
        assignments = ", ".join(f"{key} = ?" for key in fields)
        values = list(fields.values()) + [task_id]
        with self.connect() as connection:
            connection.execute(f"UPDATE tasks SET {assignments} WHERE task_id = ?", values)
            connection.commit()

    def update_task_if_status(
        self, task_id: str, allowed_statuses: set[str], *,
        expected_followup_request_id: Optional[str] = None, **fields: Any,
    ) -> bool:
        if not fields or not allowed_statuses:
            return False
        fields["updated_at"] = utc_now_iso()
        assignments = ", ".join(f"{key} = ?" for key in fields)
        status_values = [status.strip().lower() for status in allowed_statuses if status.strip()]
        placeholders = ", ".join("?" for _ in status_values)
        values = list(fields.values()) + [task_id] + status_values
        ownership_condition = ""
        if expected_followup_request_id is not None:
            ownership_condition = " AND CASE WHEN json_valid(codex_result_json) THEN json_extract(codex_result_json, '$.followup_request_id') END = ?"
            values.append(expected_followup_request_id)
        with self.connect() as connection:
            cursor = connection.execute(
                f"UPDATE tasks SET {assignments} WHERE task_id = ? AND lower(status) IN ({placeholders}){ownership_condition}",
                values,
            )
            connection.commit()
            return cursor.rowcount > 0

    def log_event(
        self,
        task_id: str,
        *,
        actor: str,
        event_type: str,
        message_text: str = "",
        payload: Optional[dict[str, Any]] = None,
    ) -> str:
        created_at = utc_now_iso()
        payload_json = json.dumps(payload, ensure_ascii=False) if payload is not None else None
        with self.connect() as connection:
            event_id = insert_with_generated_primary_key(
                table_name="task_events",
                column_name="event_id",
                insert=lambda candidate: connection.execute(
                    """
                    INSERT INTO task_events (
                        event_id, task_id, actor, event_type, message_text, payload_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        candidate,
                        task_id,
                        actor,
                        event_type,
                        message_text,
                        payload_json,
                        created_at,
                    ),
                ),
            )
            connection.commit()
        return event_id

    def upsert_task_integration_credential(
        self,
        *,
        task_id: str,
        requirement_id: str,
        credential_name: str,
        credential_value: str,
        source_event_id: Optional[str],
    ) -> None:
        now = utc_now_iso()
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO task_integration_credentials (
                    task_id, requirement_id, credential_name, credential_value,
                    source_event_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id, requirement_id, credential_name) DO UPDATE SET
                    credential_value = excluded.credential_value,
                    source_event_id = excluded.source_event_id,
                    updated_at = excluded.updated_at
                """,
                (
                    task_id,
                    requirement_id,
                    credential_name,
                    credential_value,
                    source_event_id,
                    now,
                    now,
                ),
            )
            connection.commit()

    def task_integration_environment(self, task_id: str) -> dict[str, str]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT credential_name, credential_value
                FROM task_integration_credentials
                WHERE task_id = ?
                ORDER BY updated_at ASC
                """,
                (task_id,),
            ).fetchall()
        return {
            str(row["credential_name"]): str(row["credential_value"])
            for row in rows
            if str(row["credential_name"] or "").strip()
        }

    def list_task_integration_credentials(self, task_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT task_id, requirement_id, credential_name, credential_value,
                       source_event_id, created_at, updated_at
                FROM task_integration_credentials
                WHERE task_id = ?
                ORDER BY created_at ASC
                """,
                (task_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def record_task_attachment(
        self,
        *,
        task_id: str,
        event_id: Optional[str],
        source: str,
        kind: str,
        original_name: str,
        mime_type: str,
        workspace_path: str,
        absolute_path: str,
        size_bytes: Optional[int],
        sha256: str,
        status: str,
        error_message: str = "",
    ) -> str:
        with self.connect() as connection:
            attachment_id = insert_with_generated_primary_key(
                table_name="task_attachments",
                column_name="attachment_id",
                insert=lambda candidate: connection.execute(
                    """
                    INSERT INTO task_attachments (
                        attachment_id, task_id, event_id, source, kind, original_name, mime_type,
                        workspace_path, absolute_path, size_bytes, sha256, status, error_message, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        candidate,
                        task_id,
                        event_id,
                        source,
                        kind,
                        original_name,
                        mime_type,
                        workspace_path,
                        absolute_path,
                        size_bytes,
                        sha256,
                        status,
                        error_message,
                        utc_now_iso(),
                    ),
                ),
            )
            connection.commit()
        return attachment_id

    def list_task_attachments(self, task_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT attachment_id, task_id, event_id, source, kind, original_name, mime_type,
                       workspace_path, absolute_path, size_bytes, sha256, status, error_message, created_at
                FROM task_attachments
                WHERE task_id = ?
                ORDER BY rowid ASC
                """,
                (task_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_task_attachment(self, task_id: str, attachment_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT attachment_id, task_id, event_id, source, kind, original_name, mime_type,
                       workspace_path, absolute_path, size_bytes, sha256, status, error_message, created_at
                FROM task_attachments
                WHERE task_id = ? AND attachment_id = ?
                LIMIT 1
                """,
                (task_id, attachment_id),
            ).fetchone()
            return dict(row) if row else None

    def list_events(
        self,
        task_id: str,
        *,
        limit: Optional[int] = None,
        after_event_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        with self.connect() as connection:
            normalized_after_event_id = normalize_whitespace(after_event_id or "")
            after_rowid: Optional[int] = None
            if normalized_after_event_id:
                cursor_row = connection.execute(
                    """
                    SELECT rowid
                    FROM task_events
                    WHERE task_id = ? AND event_id = ?
                    LIMIT 1
                    """,
                    (task_id, normalized_after_event_id),
                ).fetchone()
                if cursor_row is not None:
                    after_rowid = int(cursor_row["rowid"])

            if after_rowid is not None:
                limit_clause = "LIMIT ?" if limit is not None and limit > 0 else ""
                values: list[Any] = [task_id, after_rowid]
                if limit_clause:
                    values.append(limit)
                rows = connection.execute(
                    f"""
                    SELECT rowid AS event_sequence, event_id, task_id, actor, event_type, message_text, payload_json, created_at
                    FROM task_events
                    WHERE task_id = ? AND rowid > ?
                    ORDER BY rowid ASC
                    {limit_clause}
                    """,
                    values,
                ).fetchall()
            elif limit is not None and limit > 0:
                rows = connection.execute(
                    """
                    SELECT event_rowid AS event_sequence, event_id, task_id, actor, event_type, message_text, payload_json, created_at
                    FROM (
                        SELECT rowid AS event_rowid, event_id, task_id, actor, event_type,
                               message_text, payload_json, created_at
                        FROM task_events
                        WHERE task_id = ?
                        ORDER BY rowid DESC
                        LIMIT ?
                    )
                    ORDER BY event_rowid ASC
                    """,
                    (task_id, limit),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT rowid AS event_sequence, event_id, task_id, actor, event_type, message_text, payload_json, created_at
                    FROM task_events
                    WHERE task_id = ?
                    ORDER BY rowid ASC
                    """,
                    (task_id,),
                ).fetchall()
            return [dict(row) for row in rows]

    def latest_event_id(self, task_id: str) -> str:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT event_id
                FROM task_events
                WHERE task_id = ?
                ORDER BY rowid DESC
                LIMIT 1
                """,
                (task_id,),
            ).fetchone()
            return str(row["event_id"] or "") if row else ""

    def upsert_app_llm_config(self, task_id: str, config: dict[str, Any]) -> None:
        now = utc_now_iso()
        with self.connect() as connection:
            existing = connection.execute(
                "SELECT task_id, created_at FROM app_llm_configs WHERE task_id = ?",
                (task_id,),
            ).fetchone()
            created_at = str(existing["created_at"]) if existing else now
            connection.execute(
                """
                INSERT INTO app_llm_configs (
                    task_id, enabled, provider, model, api_key, base_url, system_prompt,
                    daily_request_limit, daily_token_limit, max_output_tokens, temperature,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    enabled = excluded.enabled,
                    provider = excluded.provider,
                    model = excluded.model,
                    api_key = excluded.api_key,
                    base_url = excluded.base_url,
                    system_prompt = excluded.system_prompt,
                    daily_request_limit = excluded.daily_request_limit,
                    daily_token_limit = excluded.daily_token_limit,
                    max_output_tokens = excluded.max_output_tokens,
                    temperature = excluded.temperature,
                    updated_at = excluded.updated_at
                """,
                (
                    task_id,
                    1 if bool(config.get("enabled")) else 0,
                    str(config.get("provider") or "openai"),
                    str(config.get("model") or DEFAULT_APP_RUNTIME_MODEL),
                    config.get("api_key"),
                    config.get("base_url"),
                    config.get("system_prompt"),
                    int(config.get("daily_request_limit") or 100),
                    int(50000 if config.get("daily_token_limit") is None else config["daily_token_limit"]),
                    int(config.get("max_output_tokens") or 0),
                    float(config.get("temperature") or 0.4),
                    created_at,
                    now,
                ),
            )
            connection.commit()

    def get_app_llm_config(self, task_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM app_llm_configs WHERE task_id = ?", (task_id,)).fetchone()
            if not row:
                return None
            config = dict(row)
            config["max_output_tokens"] = 0
            return config

    def list_all_task_ids(self) -> list[str]:
        with self.connect() as connection:
            rows = connection.execute("SELECT task_id FROM tasks ORDER BY created_at ASC").fetchall()
            return [str(row["task_id"]) for row in rows]

    def set_server_setting(self, setting_name: str, payload: dict[str, Any]) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO server_settings (setting_name, setting_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(setting_name) DO UPDATE SET
                    setting_json = excluded.setting_json,
                    updated_at = excluded.updated_at
                """,
                (
                    setting_name,
                    json.dumps(payload, ensure_ascii=False),
                    utc_now_iso(),
                ),
            )
            connection.commit()

    def get_server_setting(self, setting_name: str) -> Optional[dict[str, Any]]:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT setting_json FROM server_settings WHERE setting_name = ?",
                (setting_name,),
            ).fetchone()
            if not row:
                return None
            try:
                payload = json.loads(str(row["setting_json"]))
            except json.JSONDecodeError:
                return None
            return payload if isinstance(payload, dict) else None

    def record_app_llm_usage(
        self,
        *,
        task_id: str,
        package_name: str,
        input_tokens: Optional[int],
        output_tokens: Optional[int],
        total_tokens: Optional[int],
        status: str,
    ) -> None:
        with self.connect() as connection:
            insert_with_generated_primary_key(
                table_name="app_llm_usage",
                column_name="usage_id",
                insert=lambda candidate: connection.execute(
                    """
                    INSERT INTO app_llm_usage (
                        usage_id, task_id, package_name, input_tokens, output_tokens, total_tokens, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        candidate,
                        task_id,
                        package_name,
                        input_tokens,
                        output_tokens,
                        total_tokens,
                        status,
                        utc_now_iso(),
                    ),
                ),
            )
            connection.commit()

    def get_app_llm_daily_usage(self, task_id: str, *, day_prefix: str) -> dict[str, int]:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*) AS request_count, COALESCE(SUM(total_tokens), 0) AS total_tokens
                FROM app_llm_usage
                WHERE task_id = ? AND created_at >= ?
                """,
                (task_id, day_prefix),
            ).fetchone()
            return {
                "request_count": int(row["request_count"] or 0) if row else 0,
                "total_tokens": int(row["total_tokens"] or 0) if row else 0,
            }

    def record_task_usage(self, task_id: str, usage: TaskUsageRecord) -> None:
        payload_json = json.dumps(usage.payload, ensure_ascii=False) if usage.payload is not None else None
        with self.connect() as connection:
            insert_with_generated_primary_key(
                table_name="task_usage_records",
                column_name="usage_id",
                insert=lambda candidate: connection.execute(
                    """
                    INSERT INTO task_usage_records (
                        usage_id, task_id, source, model,
                        input_tokens, cached_input_tokens, output_tokens, cached_output_tokens,
                        reasoning_output_tokens, total_tokens, status, raw_output_text, payload_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        candidate,
                        task_id,
                        usage.source,
                        usage.model,
                        usage.input_tokens,
                        usage.cached_input_tokens,
                        usage.output_tokens,
                        usage.cached_output_tokens,
                        usage.reasoning_output_tokens,
                        usage.total_tokens,
                        usage.status,
                        usage.raw_output_text,
                        payload_json,
                        utc_now_iso(),
                    ),
                ),
            )
            connection.commit()

    def list_task_usage_records(self, task_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT usage_id, task_id, source, model,
                       input_tokens, cached_input_tokens, output_tokens, cached_output_tokens,
                       reasoning_output_tokens, total_tokens, status, raw_output_text, payload_json, created_at
                FROM task_usage_records
                WHERE task_id = ?
                ORDER BY rowid ASC
                """,
                (task_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def record_project_snapshot(
        self,
        *,
        task_id: str,
        revision_label: str,
        source: str,
        workspace_path: str,
        project_path: str,
        request_summary: str = "",
    ) -> None:
        with self.connect() as connection:
            insert_with_generated_primary_key(
                table_name="task_project_snapshots",
                column_name="snapshot_id",
                insert=lambda candidate: connection.execute(
                    """
                    INSERT INTO task_project_snapshots (
                        snapshot_id, task_id, revision_label, source, workspace_path, project_path,
                        request_summary, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(task_id, revision_label) DO UPDATE SET
                        source = excluded.source,
                        workspace_path = excluded.workspace_path,
                        project_path = excluded.project_path,
                        request_summary = excluded.request_summary,
                        created_at = excluded.created_at
                    """,
                    (
                        candidate,
                        task_id,
                        revision_label,
                        source,
                        workspace_path,
                        project_path,
                        compact_revision_request_summary(request_summary) if request_summary else "",
                        utc_now_iso(),
                    ),
                ),
            )
            connection.commit()

    def list_project_snapshots(self, task_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT snapshot_id, task_id, revision_label, source, workspace_path, project_path,
                       request_summary, created_at
                FROM task_project_snapshots
                WHERE task_id = ?
                ORDER BY rowid ASC
                """,
                (task_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_project_snapshot(self, task_id: str, revision_label: str) -> Optional[dict[str, Any]]:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT snapshot_id, task_id, revision_label, source, workspace_path, project_path,
                       request_summary, created_at
                FROM task_project_snapshots
                WHERE task_id = ? AND revision_label = ?
                ORDER BY rowid DESC
                LIMIT 1
                """,
                (task_id, revision_label),
            ).fetchone()
            return dict(row) if row else None

    def get_task(self, task_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            return dict(row) if row else None

    def get_task_access_identity(self, task_id: str) -> Optional[dict[str, Any]]:
        # Preparation polling does not need the potentially large prompt/log/result columns.
        with self.connect() as connection:
            row = connection.execute(
                "SELECT task_id, device_id, phone_number FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
            return dict(row) if row else None

    @staticmethod
    def serialize_ui_editor_draft(row: sqlite3.Row) -> dict[str, Any]:
        payload = dict(row)
        try:
            descriptions = json.loads(str(payload.pop("descriptions_json") or "{}"))
        except json.JSONDecodeError:
            descriptions = {}
        payload["descriptions"] = descriptions if isinstance(descriptions, dict) else {}
        payload["is_new_layout"] = bool(payload.get("is_new_layout"))
        return payload

    def get_ui_editor_draft(self, draft_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM ui_editor_drafts WHERE draft_id = ?",
                (draft_id,),
            ).fetchone()
            return self.serialize_ui_editor_draft(row) if row else None

    def get_active_ui_editor_draft(
        self,
        *,
        task_id: str,
        base_revision_label: str,
        layout_name: str,
        configuration: str,
    ) -> Optional[dict[str, Any]]:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM ui_editor_drafts
                WHERE task_id = ? AND base_revision_label = ? AND layout_name = ?
                  AND configuration = ? AND status = 'draft' AND annotation_xml <> ''
                ORDER BY rowid DESC
                LIMIT 1
                """,
                (task_id, base_revision_label, layout_name, configuration),
            ).fetchone()
            return self.serialize_ui_editor_draft(row) if row else None

    def save_ui_editor_draft(
        self,
        *,
        task_id: str,
        base_revision_label: str,
        layout_name: str,
        configuration: str,
        base_xml_sha256: str,
        original_xml: str,
        edited_xml: str,
        annotation_xml: str,
        descriptions: dict[str, str],
        is_new_layout: bool,
        draft_id: Optional[str],
        expected_version: Optional[int],
    ) -> tuple[dict[str, Any], bool]:
        now = utc_now_iso()
        descriptions_json = json.dumps(descriptions, ensure_ascii=False, sort_keys=True)
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = None
            if draft_id:
                row = connection.execute(
                    "SELECT * FROM ui_editor_drafts WHERE draft_id = ?",
                    (draft_id,),
                ).fetchone()
            if row is None:
                if expected_version is not None:
                    connection.rollback()
                    raise UiEditorDraftConflictError(None)
                # The HTTP caller has validated this hash against the source.
                # Preserve obsolete drafts and their images as history, then
                # create a new draft instead of trapping the client in a 409
                # loop. Never supersede a competing draft on the same XML.
                connection.execute(
                    """
                    UPDATE ui_editor_drafts
                    SET status = 'superseded', updated_at = ?
                    WHERE task_id = ? AND base_revision_label = ? AND layout_name = ?
                      AND configuration = ? AND status = 'draft'
                      AND (TRIM(annotation_xml) = '' OR LOWER(base_xml_sha256) <> LOWER(?))
                    """,
                    (now, task_id, base_revision_label, layout_name, configuration, base_xml_sha256),
                )
                active = connection.execute(
                    """
                    SELECT * FROM ui_editor_drafts
                    WHERE task_id = ? AND base_revision_label = ? AND layout_name = ?
                      AND configuration = ? AND status = 'draft'
                    ORDER BY rowid DESC
                    LIMIT 1
                    """,
                    (task_id, base_revision_label, layout_name, configuration),
                ).fetchone()
                if active is not None:
                    connection.rollback()
                    raise UiEditorDraftConflictError(self.serialize_ui_editor_draft(active))
                allocated_id = draft_id or new_database_id()
                try:
                    connection.execute(
                        """
                        INSERT INTO ui_editor_drafts (
                            draft_id, task_id, base_revision_label, layout_name, configuration,
                            base_xml_sha256, original_xml, edited_xml, annotation_xml, descriptions_json,
                            status, version, is_new_layout, preview_workspace_path,
                            generated_revision_label, confirmed_at, created_at, updated_at, submitted_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', 1, ?, NULL, NULL, NULL, ?, ?, NULL)
                        """,
                        (
                            allocated_id,
                            task_id,
                            base_revision_label,
                            layout_name,
                            configuration,
                            base_xml_sha256,
                            original_xml,
                            edited_xml,
                            annotation_xml,
                            descriptions_json,
                            int(is_new_layout),
                            now,
                            now,
                        ),
                    )
                except sqlite3.IntegrityError as exc:
                    connection.rollback()
                    if is_sqlite_primary_key_collision(
                        exc,
                        table_name="ui_editor_drafts",
                        column_name="draft_id",
                    ):
                        raise UiEditorDraftConflictError(None) from exc
                    raise
                connection.commit()
                created = self.get_ui_editor_draft(allocated_id)
                if created is None:
                    raise RuntimeError("created UI editor draft was not found")
                return created, True

            current = self.serialize_ui_editor_draft(row)
            expected_scope = (
                task_id,
                base_revision_label,
                layout_name,
                configuration,
                base_xml_sha256,
                bool(is_new_layout),
            )
            current_scope = (
                str(current["task_id"]),
                str(current["base_revision_label"]),
                str(current["layout_name"]),
                str(current["configuration"]),
                str(current["base_xml_sha256"]),
                bool(current["is_new_layout"]),
            )
            if current_scope != expected_scope:
                connection.rollback()
                raise UiEditorDraftConflictError(current)
            if current["status"] != "draft":
                connection.rollback()
                raise UiEditorDraftStateError("submitted draft cannot be changed")
            if expected_version is None or int(current["version"]) != expected_version:
                connection.rollback()
                raise UiEditorDraftConflictError(current)
            material_changed = (
                str(current.get("edited_xml") or "") != edited_xml
                or str(current.get("annotation_xml") or "") != annotation_xml
                or current.get("descriptions") != descriptions
            )
            confirmed_at = None if material_changed else current.get("confirmed_at")
            cursor = connection.execute(
                """
                UPDATE ui_editor_drafts
                SET edited_xml = ?, annotation_xml = ?, descriptions_json = ?, confirmed_at = ?,
                    version = version + 1, updated_at = ?
                WHERE draft_id = ? AND version = ? AND status = 'draft'
                """,
                (edited_xml, annotation_xml, descriptions_json, confirmed_at, now, draft_id, expected_version),
            )
            if cursor.rowcount != 1:
                latest = connection.execute(
                    "SELECT * FROM ui_editor_drafts WHERE draft_id = ?",
                    (draft_id,),
                ).fetchone()
                connection.rollback()
                raise UiEditorDraftConflictError(
                    self.serialize_ui_editor_draft(latest) if latest else None
                )
            connection.commit()
        updated = self.get_ui_editor_draft(str(draft_id))
        if updated is None:
            raise RuntimeError("updated UI editor draft was not found")
        return updated, False

    def list_confirmed_ui_editor_drafts(
        self,
        *,
        task_id: str,
        base_revision_label: str,
    ) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM ui_editor_drafts
                WHERE task_id = ? AND base_revision_label = ?
                  AND status = 'draft' AND confirmed_at IS NOT NULL
                  AND annotation_xml <> ''
                ORDER BY updated_at ASC, rowid ASC
                """,
                (task_id, base_revision_label),
            ).fetchall()
        return [self.serialize_ui_editor_draft(row) for row in rows]

    def confirm_ui_editor_drafts(
        self, *, task_id: str, base_revision_label: str, drafts: list[dict[str, Any]],
    ) -> bool:
        """Confirm the exact validated versions together; never leave a partially saved batch."""
        if not drafts or len({item["draft_id"] for item in drafts}) != len(drafts):
            raise ValueError("draft confirmation batch must be nonempty and unique")
        now = utc_now_iso()
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            for item in drafts:
                cursor = connection.execute(
                    """UPDATE ui_editor_drafts SET confirmed_at = ?, preview_workspace_path = ?,
                       preview_sha256 = ?, preview_size_bytes = ?, updated_at = ?
                       WHERE draft_id = ? AND task_id = ? AND base_revision_label = ?
                         AND version = ? AND status = 'draft'""",
                    (now, item["workspace_path"], item["sha256"], item["size_bytes"], now,
                     item["draft_id"], task_id, base_revision_label, item["expected_version"]),
                )
                if cursor.rowcount != 1:
                    connection.rollback()
                    return False
            connection.commit()
        return True

    def confirm_ui_editor_draft(
        self,
        draft_id: str,
        *,
        expected_version: int,
        preview_workspace_path: str,
        preview_sha256: str,
        preview_size_bytes: int,
    ) -> bool:
        now = utc_now_iso()
        with self.connect() as connection:
            cursor = connection.execute(
                """
                UPDATE ui_editor_drafts
                SET confirmed_at = ?, preview_workspace_path = ?, preview_sha256 = ?,
                    preview_size_bytes = ?, updated_at = ?
                WHERE draft_id = ? AND version = ? AND status = 'draft'
                """,
                (
                    now,
                    preview_workspace_path,
                    preview_sha256,
                    preview_size_bytes,
                    now,
                    draft_id,
                    expected_version,
                ),
            )
            connection.commit()
            return cursor.rowcount == 1

    def list_ui_editor_images(self, draft_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT image_id, draft_id, element_stable_id, original_name, mime_type,
                       resource_name, workspace_path, size_bytes, sha256, metadata_json, created_at
                FROM ui_editor_images
                WHERE draft_id = ?
                ORDER BY rowid ASC
                """,
                (draft_id,),
            ).fetchall()
        images: list[dict[str, Any]] = []
        for row in rows:
            payload = dict(row)
            try:
                metadata = json.loads(str(payload.pop("metadata_json") or "{}"))
            except json.JSONDecodeError:
                metadata = {}
            payload["metadata"] = metadata if isinstance(metadata, dict) else {}
            images.append(payload)
        return images

    def record_ui_editor_image(
        self,
        *,
        image_id: str,
        draft_id: str,
        element_stable_id: str,
        original_name: str,
        mime_type: str,
        resource_name: str,
        workspace_path: str,
        size_bytes: int,
        sha256: str,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        metadata_json = json.dumps(metadata, ensure_ascii=False, sort_keys=True)
        created_at = utc_now_iso()
        with self.connect() as connection:
            existing = connection.execute(
                "SELECT * FROM ui_editor_images WHERE image_id = ?",
                (image_id,),
            ).fetchone()
            if existing is not None:
                existing_payload = dict(existing)
                if (
                    str(existing_payload["draft_id"]) != draft_id
                    or str(existing_payload["sha256"]) != sha256
                    or str(existing_payload["element_stable_id"]) != element_stable_id
                ):
                    raise UiEditorDraftConflictError(None)
                return next(
                    item
                    for item in self.list_ui_editor_images(draft_id)
                    if item["image_id"] == image_id
                )
            connection.execute(
                """
                INSERT INTO ui_editor_images (
                    image_id, draft_id, element_stable_id, original_name, mime_type,
                    resource_name, workspace_path, size_bytes, sha256, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    image_id,
                    draft_id,
                    element_stable_id,
                    original_name,
                    mime_type,
                    resource_name,
                    workspace_path,
                    size_bytes,
                    sha256,
                    metadata_json,
                    created_at,
                ),
            )
            connection.commit()
        return next(item for item in self.list_ui_editor_images(draft_id) if item["image_id"] == image_id)

    def transition_ui_editor_draft(
        self,
        draft_id: str,
        *,
        expected_status: str,
        status: str,
        expected_version: Optional[int] = None,
        preview_workspace_path: Optional[str] = None,
        preview_sha256: Optional[str] = None,
        preview_size_bytes: Optional[int] = None,
        generated_revision_label: Optional[str] = None,
        submitted_at: Optional[str] = None,
    ) -> bool:
        assignments = ["status = ?", "updated_at = ?"]
        values: list[Any] = [status, utc_now_iso()]
        for column, value in (
            ("preview_workspace_path", preview_workspace_path),
            ("preview_sha256", preview_sha256),
            ("preview_size_bytes", preview_size_bytes),
            ("generated_revision_label", generated_revision_label),
            ("submitted_at", submitted_at),
        ):
            if value is not None:
                assignments.append(f"{column} = ?")
                values.append(value)
        where = "draft_id = ? AND status = ?"
        values.extend([draft_id, expected_status])
        if expected_version is not None:
            where += " AND version = ?"
            values.append(expected_version)
        with self.connect() as connection:
            cursor = connection.execute(
                f"UPDATE ui_editor_drafts SET {', '.join(assignments)} WHERE {where}",
                values,
            )
            connection.commit()
            return cursor.rowcount == 1

    def mark_ui_editor_drafts_submitting(
        self,
        drafts: list[dict[str, Any]],
        *,
        generated_revision_label: str,
    ) -> bool:
        if not drafts:
            return True
        now = utc_now_iso()
        with self.connect() as connection:
            for draft in drafts:
                cursor = connection.execute(
                    """
                    UPDATE ui_editor_drafts
                    SET status = 'submitting', generated_revision_label = ?,
                        submitted_at = ?, updated_at = ?
                    WHERE draft_id = ? AND version = ? AND status = 'draft'
                      AND confirmed_at IS NOT NULL
                    """,
                    (
                        generated_revision_label,
                        now,
                        now,
                        str(draft.get("draft_id") or ""),
                        int(draft.get("version") or 0),
                    ),
                )
                if cursor.rowcount != 1:
                    connection.rollback()
                    return False
            connection.commit()
        return True

    def list_tasks(self, user_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT task_id, status, prompt, app_name, apk_url,
                       input_tokens, cached_input_tokens, output_tokens, reasoning_output_tokens, total_tokens,
                       created_at, updated_at
                FROM tasks
                WHERE user_id = ?
                ORDER BY created_at DESC
                """,
                (user_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def query_tasks(
        self,
        *,
        user_id: Optional[str] = None,
        device_id: Optional[str] = None,
        phone_number: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        filters: list[str]
        values: list[Any]

        if phone_number:
            filters = ["phone_number = ?"]
            values = [phone_number]
        elif device_id:
            filters = ["device_id = ?"]
            values = [device_id]
        elif user_id:
            filters = ["user_id = ?"]
            values = [user_id]
        else:
            return []

        where_clause = " AND ".join(filters)
        with self.connect() as connection:
            rows = connection.execute(
                f"""
                SELECT task_id, status, message, prompt, app_name, package_name, apk_url,
                       input_tokens, cached_input_tokens, output_tokens, reasoning_output_tokens, total_tokens,
                       codex_result_json, created_at, updated_at,
                       (
                           SELECT MAX(event.created_at)
                           FROM task_events AS event
                           WHERE event.task_id = tasks.task_id
                             AND event.event_type IN (
                                 'user_message',
                                 'assistant_message',
                                 'task_branched',
                                 'task_status',
                                 'task_succeeded',
                                 'task_failed',
                                 'task_error',
                                 'task_timeout',
                                 'task_cancelled',
                                 'user_interaction'
                             )
                       ) AS last_bubble_at
                FROM tasks
                WHERE {where_clause}
                ORDER BY created_at DESC
                """,
                values,
            ).fetchall()
            return [dict(row) for row in rows]


def task_workspace_root_for(settings: Settings, task: dict[str, Any]) -> Path:
    safe_user_id = sanitize_component(str(task["user_id"]))
    safe_task_id = sanitize_component(str(task["task_id"]))
    return settings.workspaces_root / f"user_{safe_user_id}" / f"task_{safe_task_id}"


def persist_reference_attachments_for_task(
    db: Database,
    settings: Settings,
    task: dict[str, Any],
    attachments: list[dict[str, str]],
    *,
    source: str,
    event_id: Optional[str] = None,
    fail_on_error: bool = True,
) -> list[dict[str, str]]:
    normalized = normalize_reference_attachments(attachments)
    if not normalized:
        return []

    task_root = task_workspace_root_for(settings, task)
    saved_attachments = save_reference_attachments(task_root, normalized)
    first_attachment = first_reference_image_attachment(saved_attachments)
    first_workspace_path = normalize_whitespace(str(first_attachment.get("workspace_path") or ""))
    if saved_attachments:
        task["reference_attachments"] = saved_attachments
    if first_workspace_path:
        task["reference_image_workspace_path"] = first_workspace_path

    failed_messages: list[str] = []
    for attachment in saved_attachments:
        payload = reference_attachment_event_payload(attachment)
        status = str(payload.get("status") or "unknown")
        error_message = str(payload.get("error_message") or "")
        attachment_kind = str(payload.get("type") or "attachment")
        attachment_name = str(payload.get("name") or "reference_attachment")
        attachment_id = db.record_task_attachment(
            task_id=str(task["task_id"]),
            event_id=event_id,
            source=source,
            kind=attachment_kind,
            original_name=attachment_name,
            mime_type=str(payload.get("mime_type") or ""),
            workspace_path=str(payload.get("workspace_path") or ""),
            absolute_path=str(payload.get("absolute_path") or ""),
            size_bytes=int(payload.get("size_bytes") or 0) or None,
            sha256=str(payload.get("sha256") or ""),
            status=status,
            error_message=error_message,
        )
        payload = {
            **payload,
            "attachment_id": attachment_id,
            "source": source,
            "linked_event_id": event_id or "",
        }
        if status in {"saved", "existing"}:
            db.log_event(
                str(task["task_id"]),
                actor="system",
                event_type="attachment_saved",
                message_text=f"첨부 파일 저장됨: {attachment_name}",
                payload=payload,
            )
        elif status == "pending":
            db.log_event(
                str(task["task_id"]),
                actor="system",
                event_type="attachment_received",
                message_text=f"첨부 파일 정보 수신됨: {attachment_name}",
                payload=payload,
            )
        else:
            failed_messages.append(error_message or f"failed to save {attachment_name}")
            db.log_event(
                str(task["task_id"]),
                actor="system",
                event_type="attachment_save_failed",
                message_text=f"첨부 파일 저장 실패: {attachment_name}",
                payload=payload,
            )

    if fail_on_error and failed_messages:
        raise ValueError("; ".join(failed_messages))
    return saved_attachments


def render_task_agents_md(task_id: str) -> str:
    ui_catalog_rules = catalog_prompt_contract()
    return f"""# Task Workspace Instructions

- Android 전용 네이티브 앱만 만든다. Flutter, Dart, iOS, Xcode, Jetpack Compose는 사용하지 않는다.
- Kotlin과 Android Views/XML을 사용해 `project` 폴더의 앱을 수정한다.
- workspace의 `project`는 서버가 현재 revision을 가리키도록 관리하는 작업 경로다. `revisions`를 `project` 안으로 복사하거나 `project`를 이동·교체하지 않는다.
- 파일을 확인할 때는 `rg --files project`처럼 `project`를 명시하고, 모든 변경과 Gradle 명령은 `project` 경로에서 직접 수행한다.
- `app/src/main/kotlin/kr/ac/kangwon/hai/generated/MainActivity.kt`와 `app/src/main/res/layout/activity_main.xml`을 유지한다.
- 서버가 관리하는 `gradle.properties`의 Task ID, application ID, version code와 `app/build.gradle.kts`의 namespace·BuildConfig·release signing 설정을 변경하지 않는다.
- `GeneratedApplication.kt`, `UiGuideController.kt`, `UiGuideHelpTab.kt`, `VibeCrashReporter.kt`, `VibeHttpClient.kt`, `VibeLlmClient.kt`, `VibeDataClient.kt`의 런타임 계약을 제거하거나 바꾸지 않는다.
- 앱 시작 시 한 번 실행해야 하는 알림 채널 생성, SDK 초기화 같은 앱별 코드는 `GeneratedApplication.kt`가 아니라 `GeneratedAppInitializer.initialize(application)`에 구현한다. 이 파일은 앱별 확장 지점이므로 수정할 수 있다.
- 앱 이름을 바꿔야 하면 서버가 관리하는 metadata를 임의 변경하지 말고 구현 결과의 `app_name`에 제안값을 기록한다.
- 런타임 package name은 하드코딩하지 말고 `applicationContext.packageName`을 사용한다.
- 런타임 Task ID는 `BuildConfig.VIBE_TASK_ID`를 사용한다.
- 런타임 서버 주소는 하드코딩하지 말고 `BuildConfig.VIBE_SERVER_BASE_URL`을 사용한다.
- 서버 런타임 AI는 `VibeLlmClient`, 공유 데이터는 `VibeDataClient`, 오류 보고는 `VibeCrashReporter`를 우선 재사용한다.
- `prompt.md`의 `외부 연동 및 필수 조건`에 서버 최종 빌드에서 주입되는 설정 이름이 있으면 실제 값은 읽거나 출력하려 하지 말고 Gradle 환경변수 또는 manifest placeholder로만 연결한다.
- 사전조건에 명시된 설정 전달 계약을 따른다. BuildConfig 필드가 제공되는 연결은 해당 필드를 사용하고, 외부 데이터가 필요하다는 이유만으로 특정 API나 제공자를 선택하지 않는다.
- 외부 API 키, OAuth 비밀 값, 비밀번호, 토큰을 소스 코드, 리소스, 로그, `task_result.json`에 하드코딩하지 않는다.
- 작업 엔진 환경에 외부 자격증명이 보이지 않는 것은 정상이다. 사전 검사에서 연결됨으로 확인된 항목은 키가 없다고 실패 처리하지 말고 서버 최종 빌드 주입 계약을 따른다.
- `VibeLlmClient` 호출 실패는 `VibeLlmRequestException.userMessage` 또는 예외의 사용자용 message를 화면에 표시한다. HTTP 응답 본문, endpoint, API 키, 내부 경로는 사용자에게 노출하지 않는다.
- 명령은 workspace 루트에서 실행하고 파일 경로는 항상 `project/...`로 지정한다.
- 이 workspace는 Git 저장소가 아니므로 `git status`, `git diff`, `git log` 등 Git 명령을 실행하지 않는다.
- 수정 후 정적 검증은 `./project/gradlew -p project :app:lintDebug --console=plain`을 한 번 실행한다. 환경 또는 socket 오류가 난 경우나 실제 소스 오류를 고친 경우에만 재시도한다.
- 전체 lint 보고서를 출력하거나 복사하지 말고 터미널에 표시된 관련 오류만 확인한다.
- 별도 `compileDebugKotlin`, `assembleDebug`, `test`, `assembleRelease`를 연달아 실행하지 않는다. 새 동작에 꼭 필요한 단위 테스트를 추가한 경우만 해당 테스트를 실행한다.
- 최종 signed release APK 빌드는 서버가 수행하므로 `assembleRelease`를 직접 실행하지 않는다.
- 서버가 앱 시작·화면 복원을 실제 Android 리소스로 검사한다. Application/Activity 초기화,
  XML inflate와 부모의 LayoutParams 생성, 첫 layout과 화면 복원에서 예외가 나지 않게 한다.
  뷰를 부모로 사용하기 전에 그 부모의 필수 구성(예: 목록의 LayoutManager)을 먼저 설정한다.
  네트워크 불가·권한 미허용·기존 데이터가 있는 상태에서도 앱 시작이 중단되지 않게 한다.
  `app/src/test/java/kr/ac/kangwon/hai/generated/verification/`와 STARTUP VERIFICATION Gradle 블록은 서버 소유다. 수정·삭제하거나 검사를 건너뛰지 않는다.
- `task_result.json`의 `apk_path`는 `project/app/build/outputs/apk/release/app-release.apk`로 기록한다.
- 사용자가 요청한 핵심 기능을 더 쉬운 대체 구현으로 바꾸지 않는다.
- Android API, 사용 가능한 내장 센서 선택, 필터링·중립 보정·민감도, 게임 로직, 저장 구조, 레이아웃과 일반적인 권한 요청 흐름은 명세에 맞춰 직접 결정하고 구현한다. 이런 구현 선택을 사용자 준비사항이나 추가 승인으로 돌리지 않는다.
- 기기·SDK 정보를 확인하고 합리적인 기본값으로 완성한다. 단순 사용 안내나 설치 후 권한은 앱 안의 적절한 시점에 제공한다. 실제로 없는 외부 계정·자격증명·장비가 필수이거나 사용자가 정한 핵심 동작을 바꿔야 할 때만 구체적인 미해결 조건을 보고한다.
- `prompt.md`에 적힌 `1차 핵심 흐름`을 이번 빌드의 최우선 범위로 본다.
- `2차 고도화 요구`는 1차가 안정적으로 성립한 뒤에 반영한다. 시간이 부족하거나 충돌하면 1차를 우선하고, 못 넣은 2차 요구는 `known_limitations`에 남긴다.
- 예를 들어 카메라 요구를 수동 텍스트 입력으로, OCR 요구를 붙여넣기 전용 흐름으로, AI/외부정보 조회를 하드코딩 샘플 데이터로, 저장 기능을 메모리 리스트만으로 대체하면 안 된다.
- 핵심 기능이 실제로 동작하지 않으면 성공으로 보고하지 않는다.
- VibeFactory 런타임을 호출할 때는 `prompt.md`의 서버 endpoint를 사용하고 localhost나 `127.0.0.1` 같은 단말 내부 주소로 대체하지 않는다. 공개 웹 자료는 검증한 실제 출처 URL로 접근한다.
- 런타임 AI 호출이 필요한 앱은 `runtime_package_name`과 실제 요청 package name이 일치해야 한다.
- 실제 AI 기능이 필요한 앱에서만 런타임 AI를 사용하고 `app_llm_enabled=true`로 보고한다. 단순 데이터 조회나 사용 가능한 런타임이 있다는 이유로 AI 기능을 추가하지 않는다.
- 사용자가 저장을 원했다면 앱 재실행 후에도 유지되는 저장 방식을 사용한다.
- 여러 사용자나 여러 기기가 같은 데이터를 봐야 하는 공유형 앱은 `prompt.md`의 서버 데이터 API를 사용한다.
- 단일 사용자 로컬 저장만 필요한 앱은 서버 데이터 API를 쓰지 말고 기기 내부 저장을 우선한다.
- 더미 데이터나 예시 문구는 UI 스켈레톤 확인용 보조로만 허용된다. 핵심 사용자 흐름을 더미 데이터만으로 완성 처리하면 안 된다.
- 모든 화면 크기와 키보드·system inset·화면 회전 상태에서 UI가 잘리거나 겹치지 않게 만든다.
- 긴 화면은 `NestedScrollView` 또는 `RecyclerView`를 사용하고, 큰 목록을 `ScrollView` 안에 중첩하지 않는다.
- 사용자 데이터에 따라 계속 늘어나는 목록은 `LinearLayout`에 항목을 누적하지 말고 `RecyclerView`와 adapter로 구현한다.
- `ConstraintLayout`의 양쪽 constraint와 `0dp` match constraint를 사용해 긴 제목과 버튼이 화면 밖으로 넘치지 않게 한다.
- 빌드 전에 작은 화면 기준으로 레이아웃을 점검하고, overflow 가능성이 있으면 성공으로 보고하지 않는다.
{XML_UI_PREVIEW_POLICY}

- 생성하거나 수정한 모든 XML UI는 아래 UI catalog 계약을 함께 갱신한다.
{ui_catalog_rules}
- 구현이 어려워 일부 요구사항을 못 지켰다면 숨기지 말고 실패 처리하거나 `known_limitations`에 명시한다.
- 빌드 성공 시 반드시 `.codex_result/task_result.json`을 valid JSON으로 작성한다.
- 빌드 실패 시에도 반드시 `.codex_result/task_result.json`을 valid JSON으로 작성한다.
- stdout 텍스트를 최종 결과로 쓰지 말고, `task_result.json`을 최종 계약으로 사용한다.
- workspace 밖의 파일을 수정하지 않는다.

{PUBLIC_DATA_ACCESS_POLICY}
- 공개 HTML/텍스트 응답은 `VibeHttpClient.getText`로 읽고 적합한 파서로 처리할 수 있다. 기존 `request`는 JSON 객체 응답용이다.
- 네트워크와 HTML 파싱은 메인 스레드에서 실행하지 않는다.

`task_result.json` 성공 계약:
```json
{{
  "status": "success",
  "task_id": "{task_id}",
  "app_name": "...",
  "package_name": "...",
  "apk_path": "project/app/build/outputs/apk/release/app-release.apk",
  "implemented_requirements": ["실제로 동작하는 핵심 요구사항 1", "실제로 동작하는 핵심 요구사항 2"],
  "verification_notes": ["직접 확인한 동작이나 점검 내용"],
  "known_limitations": [],
  "app_llm_enabled": false,
  "app_llm_model": "",
  "app_llm_system_prompt": "",
  "message": "APK build completed",
  "build_log_path": "logs/build.log"
}}
```

`task_result.json` 실패 계약:
```json
{{
  "status": "failed",
  "task_id": "{task_id}",
  "error_stage": "analyze|build|unknown",
  "message": "짧은 한국어 오류 요약",
  "build_log_path": "logs/build.log"
}}
```
"""


def build_app_runtime_metadata(task: dict[str, Any], settings: Settings) -> dict[str, str]:
    package_name = str(task.get("package_name") or "").strip() or "(미정)"
    runtime_endpoint = f"{settings.server_base_url}/apps/{task['task_id']}/llm/respond"
    task_openai_configured = any(
        str(requirement.get("id") or "") == "openai"
        and bool(requirement.get("configured"))
        and bool(requirement.get("supported"))
        for requirement in current_task_prebuild_requirements(task)
    )
    return {
        "runtime_available": "yes"
        if task_openai_configured
        or (settings.app_runtime_enabled_by_default and bool(settings.app_runtime_api_key))
        else "no",
        "runtime_endpoint": runtime_endpoint,
        "package_name": package_name,
        "model": settings.app_runtime_model,
    }


def build_app_data_runtime_metadata(task: dict[str, Any], settings: Settings) -> dict[str, str]:
    package_name = str(task.get("package_name") or "").strip() or "(미정)"
    return {
        "data_available": "yes",
        "data_endpoint_base": f"{settings.server_base_url}/apps/{task['task_id']}/data",
        "package_name": package_name,
    }


def render_prompt_md(task: dict[str, Any], settings: Settings) -> str:
    phone_line = task.get("phone_number") or "(없음)"
    normalized_prompt = task.get("normalized_prompt") or task["prompt"]
    build_request_prompt = task.get("build_request_prompt") or task["prompt"]
    runtime_meta = build_app_runtime_metadata(task, settings)
    data_meta = build_app_data_runtime_metadata(task, settings)
    ui_catalog_rules = catalog_prompt_contract(guide_version="rev_0001")
    state_payload = load_task_state_payload(task)
    raw_conversation_state = state_payload.get("conversation_state")
    conversation_state: dict[str, Any] = (
        raw_conversation_state if isinstance(raw_conversation_state, dict) else {}
    )
    primary_user_flow = normalize_whitespace(
        str(
            state_payload.get("primary_user_flow")
            or conversation_state.get("pending_primary_user_flow")
            or conversation_state.get("latest_primary_user_flow")
            or ""
        )
    )
    secondary_requirements = normalize_secondary_requirements(
        state_payload.get("secondary_requirements")
        or conversation_state.get("pending_secondary_requirements")
        or conversation_state.get("latest_secondary_requirements")
    )
    acceptance_criteria = normalize_acceptance_criteria(
        state_payload.get("acceptance_criteria")
        or conversation_state.get("pending_acceptance_criteria")
        or conversation_state.get("latest_acceptance_criteria")
    )
    device_info = serialize_device_info(task.get("device_info"))
    device_info_summary = render_device_info_summary(device_info)
    sensor_preview = ", ".join((device_info.get("sensors") or [])[:12]) if device_info else ""
    reference_image_name = normalize_reference_image_name(
        conversation_state.get("reference_image_name") or task.get("reference_image_name")
    )
    reference_image_workspace_path = normalize_whitespace(
        str(conversation_state.get("reference_image_workspace_path") or task.get("reference_image_workspace_path") or "")
    )
    reference_attachments = normalize_reference_attachments(
        conversation_state.get("reference_attachments") or task.get("reference_attachments") or []
    )
    if not reference_attachments and reference_image_name:
        reference_attachments = [
            {
                "type": "image",
                "mime_type": f"image/{infer_reference_image_suffix(reference_image_name).lstrip('.')}",
                "name": reference_image_name,
                "base64": normalize_reference_image_base64(
                    conversation_state.get("reference_image_base64") or task.get("reference_image_base64")
                ),
                "workspace_path": reference_image_workspace_path,
            }
        ]
    secondary_section = "\n".join(f"- {item}" for item in secondary_requirements) if secondary_requirements else "- 없음 또는 미정"
    acceptance_section = "\n".join(f"- {criterion}" for criterion in acceptance_criteria) if acceptance_criteria else "- (없음)"
    if reference_attachments:
        reference_lines = []
        for index, attachment in enumerate(reference_attachments, start=1):
            attachment_type = attachment.get("type") or "attachment"
            type_label = {"image": "이미지", "pdf": "PDF", "text": "텍스트 파일"}.get(
                attachment_type,
                "첨부 파일",
            )
            reference_lines.append(
                f"- {type_label} {index}: {attachment.get('name') or 'reference_attachment'} "
                f"(workspace 경로: {attachment.get('workspace_path') or '(미저장)'})"
            )
        reference_image_section = "\n".join(reference_lines) + (
            "\n- 이미지의 UI·레이아웃·장면과 PDF/텍스트 파일의 실제 내용을 모두 열어 사용자 요청의 맥락으로 사용한다.\n"
            "- 사용자의 텍스트 설명과 첨부 내용이 함께 있으면 둘을 함께 반영하되, 충돌 시에는 사용자 텍스트 요청을 우선하고 차이를 명시한다."
        )
    else:
        reference_image_section = "- 첨부된 참고 자료 없음"
    return f"""# Task Request

- task_id: {task['task_id']}
- user_id: {task['user_id']}
- device_id: {task['device_id']}
- phone_number: {phone_line}

## 현재 사용자 기기 정보

- device_info_summary: {device_info_summary}
- model: {device_info.get('model') or '(없음)'}
- android_sdk: {device_info.get('sdk') or 0}
- screen_width: {device_info.get('width') or 0}
- screen_height: {device_info.get('height') or 0}
- sensors: {sensor_preview or '(없음)'}

## 서버가 정리한 앱 메타데이터

- inferred_app_name: {task.get('app_name') or '(미정)'}
- inferred_package_name: {task.get('package_name') or '(미정)'}

## 첨부 참고 자료

{reference_image_section}

## 최종 사용자 확정 요청 (최우선)

{build_request_prompt}

## 정리된 작업 명세

{normalized_prompt}

## 1차 핵심 흐름

{primary_user_flow or "(미정)"}

## 2차 고도화 요구

{secondary_section}

## 빌드 성공 조건

{acceptance_section}

## 서버 제공 앱 런타임 AI 정보

- runtime_available: {runtime_meta['runtime_available']}
- runtime_endpoint: {runtime_meta['runtime_endpoint']}
- runtime_package_name: {runtime_meta['package_name']}
- runtime_model: {runtime_meta['model']}

## 서버 제공 생성앱 데이터 API

- data_available: {data_meta['data_available']}
- data_endpoint_base: {data_meta['data_endpoint_base']}
- data_package_name: {data_meta['package_name']}
- 여러 사용자나 기기가 같은 레코드를 공유하는 기능은 이 서버 데이터 API를 사용한다. 외부 공개 자료를 각 기기가 읽는 것만으로 공유 DB가 필요한 것은 아니다.
- 단일 사용자 로컬 저장만 필요한 앱이면 서버 데이터 API를 쓰지 말고 기기 내부 영구 저장을 우선한다.
- 서버 데이터 API에는 인증/권한 기능이 없으므로 민감정보, 의료정보, 결제정보, 주민번호 같은 고위험 개인정보는 저장하지 않는다.
- 컬렉션별 endpoint는 `data_endpoint_base + "/{{collection}}"` 형식이다.
- 생성앱에서 요청할 때 반드시 `package_name`에 data_package_name 값을 넣는다.
- `POST /apps/{{task_id}}/data/{{collection}}`: body `{{"package_name": "...", "owner_id": "...", "data": {{...}}}}`
- `GET /apps/{{task_id}}/data/{{collection}}?package_name=...&owner_id=...`: 컬렉션 목록 조회
- `PATCH /apps/{{task_id}}/data/{{collection}}/{{record_id}}`: body `{{"package_name": "...", "owner_id": "...", "data": {{...}}, "replace": false}}`
- `DELETE /apps/{{task_id}}/data/{{collection}}/{{record_id}}?package_name=...`: 레코드 삭제
- BaseProject의 `VibeDataClient.kt`를 우선 사용한다.
- `VibeDataClient`와 `VibeLlmClient`는 `BuildConfig.VIBE_SERVER_BASE_URL`을 기본 서버 주소로 사용하므로 URL 문자열을 소스에 다시 하드코딩하지 않는다.

{XML_UI_PREVIEW_POLICY}

## 작업 규칙

{PUBLIC_DATA_ACCESS_POLICY}
- 공개 HTML/텍스트는 `VibeHttpClient.getText`로 가져올 수 있다. 출처의 응답·인코딩에 맞는 HTTP 클라이언트와 파서를 선택한다. JSON 객체용 `request`에 HTML을 전달하지 않는다.

- `AGENTS.md` 지침을 반드시 따른다.
- `project` 폴더 안의 Kotlin/XML 네이티브 Android 앱만 수정한다.
- 결과는 반드시 `.codex_result/task_result.json`에 기록한다.
- 성공 시 Android APK 경로를 넣고, 실패 시 짧은 한국어 오류 요약을 넣는다.
- `1차 핵심 흐름`은 이번 빌드에서 반드시 완성되어야 하는 첫 출시 범위다.
- `최종 사용자 확정 요청`은 사용자가 직접 검토하고 전송한 최종 명세다. 다른 참고 정보와 충돌하면 반드시 이 요청을 우선한다.
- `2차 고도화 요구`는 이번 빌드에 포함되면 좋지만, `1차 핵심 흐름`보다 우선순위가 낮다. 둘이 충돌하면 1차를 우선한다.
- 위의 `빌드 성공 조건`은 실제로 동작하는 사용자 기능 기준이다. 핵심 조건을 빠뜨린 채 UI만 그럴듯하게 만들면 성공이 아니다.
- 카메라, OCR, 외부 정보 조회, AI 분석, 영구 저장처럼 사용자가 명시한 기능은 실제 흐름으로 구현한다.
- 카메라 요구를 수동 텍스트 입력으로, OCR 요구를 붙여넣기 전용 입력으로, 외부 정보 조회를 하드코딩 목록으로, 저장 기능을 메모리 상태만으로 대체하지 않는다.
- 요청한 동작에 실제 AI 추론이 필요할 때 서버 런타임 AI를 연결한다. 기능의 이름만으로 AI/API 사용을 결정하지 않는다. 사용자가 요청한 AI 동작을 예시 문구나 고정 규칙으로 대체하지 않는다.
- 런타임 AI 호출 시 `package_name`은 runtime_package_name 값을 사용한다.
- helper client를 사용하지 않고 런타임 endpoint를 직접 조립해야 할 때만 `runtime_endpoint`를 기준으로 하며, `127.0.0.1`, `localhost`, 에뮬레이터 내부 루프백 주소를 하드코딩하지 않는다.
- 서버 런타임 AI를 쓰는 기능은 네트워크 실패/한도 초과 시 사용자에게 자연스러운 오류 메시지를 보여준다.
- `VibeLlmClient`가 던지는 `VibeLlmRequestException`은 API 키 미설정, 사용량 한도, 네트워크 오류를 이미 사용자 문구로 정리하므로 `userMessage`를 그대로 표시하고 상태 코드나 원시 응답을 덧붙이지 않는다.
- 런타임 AI를 쓰는 앱이라면 `task_result.json` 성공 결과에 `app_llm_enabled`, `app_llm_model`, `app_llm_system_prompt`를 함께 넣는다.
- `app_llm_system_prompt`는 이 앱 목적에 맞는 앱 전용 프롬프트여야 하며, 모든 앱에 공통으로 쓰는 고정 문구를 그대로 복사하지 않는다.
- 앱 전용 AI 지침에는 사용자가 요청한 입력, 판단 목적, 결과 형식과 실제 제약을 반영한다.
- 화면 레이아웃은 작은 Android 화면, 화면 회전, 키보드 표시 상태에서도 잘리거나 겹치지 않게 구현한다. 긴 콘텐츠는 `NestedScrollView` 또는 `RecyclerView`를 사용하고, 긴 자식은 양쪽 constraint와 `0dp` match constraint를 사용한다.
- 현재 사용자 기기 정보가 제공되면, UI 크기·Android 버전·센서/웨어러블 가능성 같은 구현 판단에 실제로 반영한다.

## UI 이름과 사용 설명 계약

{ui_catalog_rules}
- 사용 설명은 실제 layout에 안내용 TextView로 삽입하지 않는다. `UiGuideController`가 catalog를 읽어 앱 위에 최초 한 번 표시한다.
- 최초 생성뿐 아니라 모든 수정, 오류 복구, 이미지 기반 수정에서도 현재 코드와 일치하도록 catalog를 갱신한다.
"""


def append_followup_prompt(
    workspace_path: Path,
    prompt: str,
    *,
    effective_user_prompt: Optional[str] = None,
    normalized_prompt: Optional[str] = None,
    reference_image_name: Optional[str] = None,
    reference_image_workspace_path: Optional[str] = None,
    reference_attachments: Optional[list[dict[str, str]]] = None,
    revision_label: Optional[str] = None,
) -> None:
    prompt_path = workspace_path / "prompt.md"
    timestamp = utc_now_iso()
    effective_prompt = normalize_whitespace(effective_user_prompt or prompt)
    with prompt_path.open("a", encoding="utf-8") as handle:
        handle.write(
            f"\n\n## 후속 요청 ({timestamp})\n\n{prompt.strip()}\n"
        )
        if normalize_whitespace(prompt) != effective_prompt:
            handle.write(f"\n### 실제 반영할 요청\n\n{effective_prompt}\n")
        if normalized_prompt:
            handle.write(f"\n### 서버 정리 명세\n\n{normalized_prompt.strip()}\n")
        normalized_revision = normalize_whitespace(str(revision_label or ""))
        if normalized_revision:
            handle.write(
                "\n### 현재 UI 사용 설명 revision\n\n"
                f"- `vf_ui_catalog.xml`의 `guideVersion`을 반드시 `{normalized_revision}`으로 기록한다.\n"
            )
        normalized_attachments = normalize_reference_attachments(reference_attachments or [])
        normalized_image_name = normalize_reference_image_name(reference_image_name)
        normalized_image_path = normalize_whitespace(str(reference_image_workspace_path or ""))
        if not normalized_attachments and normalized_image_name:
            normalized_attachments = [
                {
                    "type": "image",
                    "mime_type": f"image/{infer_reference_image_suffix(normalized_image_name).lstrip('.')}",
                    "name": normalized_image_name,
                    "base64": "",
                    "workspace_path": normalized_image_path,
                }
            ]
        if normalized_attachments:
            handle.write(
                "\n### 함께 전달된 참고 자료\n\n"
            )
            for attachment in normalized_attachments:
                handle.write(
                    f"- 종류: {attachment.get('type') or 'attachment'}, "
                    f"이름: {attachment.get('name') or 'reference_attachment'}, "
                    f"workspace 경로: {attachment.get('workspace_path') or '(미저장)'}\n"
                )
            handle.write("- 각 이미지 또는 파일의 실제 내용을 열어 사용자 요청과 함께 반영한다.\n")


def default_app_llm_config(settings: Settings) -> dict[str, Any]:
    return {
        "enabled": settings.app_runtime_enabled_by_default and bool(settings.app_runtime_api_key),
        "provider": settings.app_runtime_provider,
        "model": settings.app_runtime_model,
        # Environment secrets are resolved only while handling a request. They
        # must not be copied into SQLite task/default configuration records.
        "api_key": "",
        "base_url": settings.app_runtime_base_url,
        "system_prompt": settings.app_runtime_system_prompt,
        "daily_request_limit": settings.app_runtime_daily_request_limit,
        "daily_token_limit": settings.app_runtime_daily_token_limit,
        "max_output_tokens": settings.app_runtime_max_output_tokens,
        "temperature": settings.app_runtime_temperature,
    }


def app_llm_config_with_environment_key(
    config: dict[str, Any],
    settings: Settings,
    *,
    task_api_key: str = "",
) -> dict[str, Any]:
    effective = dict(config)
    effective.setdefault("reasoning_effort", settings.app_runtime_reasoning_effort)
    if str(effective.get("provider") or "openai").lower() == "openai":
        # Historical Task keys remain in their records but are never selected.
        effective["api_key"] = settings.app_runtime_api_key
        effective.setdefault("enabled", False)
    elif not str(effective.get("api_key") or "").strip():
        effective["api_key"] = task_api_key.strip() or settings.app_runtime_api_key
    if str(effective.get("api_key") or "").strip():
        effective["enabled"] = True
    return effective


def resolve_default_app_llm_config(db: Database, settings: Settings) -> dict[str, Any]:
    stored = db.get_server_setting("app_llm_defaults")
    if stored:
        merged = default_app_llm_config(settings)
        merged.update(stored)
        return merged
    return default_app_llm_config(settings)


def ensure_default_app_llm_config(db: Database, settings: Settings, task_id: str) -> None:
    if db.get_app_llm_config(task_id):
        return
    config = resolve_default_app_llm_config(db, settings)
    db.upsert_app_llm_config(task_id, config)
    db.log_event(
        task_id,
        actor="system",
        event_type="app_llm_config_initialized",
        message_text=app_llm_config_event_message(config),
        payload=app_llm_config_event_payload(config, source="default"),
    )


def require_admin_token(settings: Settings, provided_token: Optional[str]) -> None:
    expected = settings.admin_api_token.strip()
    if not expected:
        return
    if (provided_token or "").strip() != expected:
        raise HTTPException(status_code=401, detail="invalid admin token")


def app_llm_config_response_payload(config: dict[str, Any]) -> dict[str, Any]:
    return {
        "enabled": bool(config.get("enabled")),
        "provider": str(config.get("provider") or "openai"),
        "model": str(config.get("model") or ""),
        "base_url": str(config.get("base_url") or ""),
        "system_prompt": str(config.get("system_prompt") or ""),
        "daily_request_limit": int(config.get("daily_request_limit") or 0),
        "daily_token_limit": int(config.get("daily_token_limit") or 0),
        "max_output_tokens": 0,
        "temperature": float(config.get("temperature") or 0.0),
        "api_key_configured": bool(str(config.get("api_key") or "").strip()),
    }


def app_llm_config_changed_fields(previous: dict[str, Any], current: dict[str, Any]) -> list[str]:
    previous_payload = app_llm_config_response_payload(previous)
    current_payload = app_llm_config_response_payload(current)
    keys = (
        "enabled",
        "provider",
        "model",
        "base_url",
        "system_prompt",
        "daily_request_limit",
        "daily_token_limit",
        "max_output_tokens",
        "temperature",
        "api_key_configured",
    )
    changed = [key for key in keys if previous_payload.get(key) != current_payload.get(key)]
    if str(previous.get("api_key") or "") != str(current.get("api_key") or "") and "api_key" not in changed:
        changed.append("api_key")
    return changed


def app_llm_config_event_payload(
    config: dict[str, Any],
    *,
    previous_config: Optional[dict[str, Any]] = None,
    source: str = "",
) -> dict[str, Any]:
    payload = app_llm_config_response_payload(config)
    if source:
        payload["source"] = source
    if previous_config is not None:
        previous_system_prompt = str(previous_config.get("system_prompt") or "")
        current_system_prompt = str(config.get("system_prompt") or "")
        payload["previous_system_prompt"] = previous_system_prompt
        payload["system_prompt_changed"] = previous_system_prompt != current_system_prompt
        payload["previous_model"] = str(previous_config.get("model") or "")
        payload["previous_enabled"] = bool(previous_config.get("enabled"))
        payload["changed_fields"] = app_llm_config_changed_fields(previous_config, config)
    return payload


def app_llm_config_event_message(config: dict[str, Any]) -> str:
    return (
        f"enabled={bool(config.get('enabled'))} "
        f"provider={str(config.get('provider') or 'openai')} "
        f"model={str(config.get('model') or '')}\n"
        "system_prompt:\n"
        f"{str(config.get('system_prompt') or '')}"
    )


def merge_app_llm_config_values(
    existing: Optional[dict[str, Any]],
    *,
    enabled: bool,
    provider: str,
    model: str,
    api_key: Optional[str],
    base_url: Optional[str],
    system_prompt: Optional[str],
    daily_request_limit: int,
    daily_token_limit: int,
    max_output_tokens: int,
    temperature: float,
    settings: Settings,
) -> dict[str, Any]:
    existing_config = existing or {}
    return {
        "enabled": enabled,
        "provider": provider.strip(),
        "model": model.strip(),
        "api_key": (api_key if api_key is not None else existing_config.get("api_key")) or "",
        "base_url": (base_url if base_url is not None else existing_config.get("base_url")) or settings.app_runtime_base_url,
        "system_prompt": (system_prompt if system_prompt is not None else existing_config.get("system_prompt")) or "",
        "daily_request_limit": daily_request_limit,
        "daily_token_limit": daily_token_limit,
        "max_output_tokens": 0,
        "temperature": temperature,
    }


def apply_codex_generated_app_llm_settings(
    db: Database,
    settings: Settings,
    *,
    task_id: str,
    result_payload: dict[str, Any],
) -> None:
    generated_prompt = str(result_payload.get("app_llm_system_prompt") or "").strip()
    generated_model = normalize_whitespace(str(result_payload.get("app_llm_model") or ""))
    runtime_needed = result_payload.get("app_llm_enabled")

    if not generated_prompt and runtime_needed is None and not generated_model:
        return

    existing = db.get_app_llm_config(task_id) or resolve_default_app_llm_config(db, settings)
    merged = dict(existing)
    if generated_prompt:
        merged["system_prompt"] = generated_prompt
    if generated_model:
        merged["model"] = generated_model
    if isinstance(runtime_needed, bool):
        merged["enabled"] = runtime_needed

    db.upsert_app_llm_config(task_id, merged)
    db.log_event(
        task_id,
        actor="system",
        event_type="app_llm_config_generated",
        message_text=app_llm_config_event_message(merged),
        payload=app_llm_config_event_payload(merged, previous_config=existing, source="codex_result"),
    )


def infer_model_name_from_codex_command(command_text: str) -> str:
    match = re.search(r"--model\s+([^\s]+)", command_text)
    if match:
        return match.group(1).strip("\"'")
    return "codex-cli-default"


def log_agent_output_event(
    db: Database,
    task_id: str,
    *,
    agent_name: str,
    model: str,
    raw_output_text: str,
    parsed_result: dict[str, Any],
    usage: dict[str, Optional[int]],
    raw_response: Optional[dict[str, Any]] = None,
    status: str = "recorded",
) -> None:
    db.log_event(
        task_id,
        actor="assistant",
        event_type="agent_raw_output",
        message_text=raw_output_text,
        payload={
            "agent_name": agent_name,
            "model": model,
            "raw_output_text": raw_output_text,
            "parsed_result": parsed_result,
            "usage": usage,
            "raw_response": raw_response or {},
        },
    )
    db.record_task_usage(
        task_id,
        TaskUsageRecord(
            source=agent_name,
            model=model,
            input_tokens=usage.get("input_tokens"),
            cached_input_tokens=usage.get("cached_input_tokens"),
            output_tokens=usage.get("output_tokens"),
            cached_output_tokens=usage.get("cached_output_tokens"),
            reasoning_output_tokens=usage.get("reasoning_output_tokens"),
            total_tokens=usage.get("total_tokens"),
            status=status,
            raw_output_text=raw_output_text,
            payload={
                "parsed_result": parsed_result,
                "raw_response": raw_response or {},
            },
        ),
    )


def codex_usage_payload(usage: Optional[CodexUsage]) -> dict[str, Optional[int]]:
    return {
        "input_tokens": usage.input_tokens if usage else None,
        "cached_input_tokens": usage.cached_input_tokens if usage else None,
        "output_tokens": usage.output_tokens if usage else None,
        "cached_output_tokens": None,
        "reasoning_output_tokens": usage.reasoning_output_tokens if usage else None,
        "total_tokens": usage.total_tokens if usage else None,
    }


def looks_like_technical_reference(value: str) -> bool:
    normalized = value.strip()
    if not normalized:
        return False
    if "/" in normalized or "\\" in normalized:
        return True
    if re.search(r"\.(dart|kt|java|xml|gradle|json|ya?ml|py|md|txt)$", normalized, re.IGNORECASE):
        return True
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*(?:\(\))?", normalized):
        return True
    return bool(re.search(r"[a-z][A-Z]|_", normalized) and re.search(r"[A-Za-z]", normalized))


def sanitize_codex_followup_user_text(text: str, user_prompt: str = "") -> str:
    if not text:
        return ""

    sanitized = text.replace("\r\n", "\n").replace("\r", "\n")
    if re.fullmatch(r"[A-Z][A-Z0-9_:-]{1,79}", sanitized.strip()):
        return sanitized.strip()

    protected_literals: dict[str, str] = {}
    for token in re.findall(r"\b[A-Za-z][A-Za-z0-9_]{1,79}\b", user_prompt):
        if token not in sanitized:
            continue
        if "_" not in token and not re.search(r"[a-z][A-Z]", token):
            continue
        placeholder = f"VFLITERALPROTECTED{len(protected_literals)}TOKEN"
        protected_literals[placeholder] = token
        sanitized = sanitized.replace(token, placeholder)

    def replace_inline_code(match: re.Match[str]) -> str:
        content = match.group(1)
        return "앱 내부 구현" if looks_like_technical_reference(content) else content

    sanitized = re.sub(r"`([^`\n]{1,160})`", replace_inline_code, sanitized)
    sanitized = re.sub(
        r"(?<![\w가-힣])(?:/[\w./~@:+-]+|(?:project|lib|android|ios|web|test|build|src|app|res|values|logs|revisions|workspace|workspaces)[\w./-]+)",
        "앱 내부 구현",
        sanitized,
        flags=re.IGNORECASE,
    )
    sanitized = re.sub(
        r"(?<![\w가-힣])[\w.-]+(?:/[\w.-]+)+\.(?:dart|kt|java|xml|gradle|json|ya?ml|py|md|txt)(?![\w가-힣])",
        "앱 내부 구현",
        sanitized,
        flags=re.IGNORECASE,
    )
    sanitized = re.sub(
        r"(?<![\w가-힣])[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\b(?:\(\))?",
        "앱 내부 구현",
        sanitized,
    )
    sanitized = re.sub(
        r"(?<![\w가-힣])[A-Za-z_][A-Za-z0-9_]*\(\)",
        "앱 내부 동작",
        sanitized,
    )
    def replace_code_identifier(match: re.Match[str]) -> str:
        return f"앱 내부 구현{match.group('particle') or ''}"

    sanitized = re.sub(
        r"(?<![\w가-힣])(?:[a-z]+[A-Z][A-Za-z0-9]*|[A-Z][a-z]+(?:[A-Z][A-Za-z0-9]*)+|[a-z]+_[a-z0-9_]+)(?P<particle>은|는|이|가|을|를|에서|에|으로|로|와|과)?(?![\w가-힣])",
        replace_code_identifier,
        sanitized,
    )
    sanitized = re.sub(
        r"((?:변수|상수|클래스|함수|메서드|필드|프로퍼티)\s*(?:이름|명)?\s*(?:은|는|이|가|을|를|에|로)?\s*)[A-Za-z_][A-Za-z0-9_]*",
        r"\1앱 내부 구현",
        sanitized,
        flags=re.IGNORECASE,
    )
    sanitized = re.sub(r"\bline\s*\d+\b", "해당 부분", sanitized, flags=re.IGNORECASE)
    sanitized = re.sub(r"\d+\s*번째\s*줄|\d+\s*번\s*줄|\d+\s*줄", "해당 부분", sanitized)
    sanitized = sanitized.replace("앱 내부 구현의 앱 내부 구현", "앱 내부 구현")
    sanitized = sanitized.replace("앱 내부 구현의 앱 내부 동작", "앱 내부 구현")
    sanitized = sanitized.replace("앱 내부 구현가", "앱 내부 구현이")
    sanitized = sanitized.replace("앱 내부 구현는", "앱 내부 구현은")
    sanitized = sanitized.replace("앱 내부 구현를", "앱 내부 구현을")
    for placeholder, token in protected_literals.items():
        sanitized = sanitized.replace(placeholder, token)
    return sanitized


def run_codex_existing_task_followup_decision(
    settings: Settings,
    db: Database,
    task: dict[str, Any],
    *,
    prompt: str,
    previous_conversation_state: dict[str, Any],
    device_info: Optional[dict[str, Any]] = None,
    reference_image_name: Optional[str] = None,
    reference_attachments: Optional[list[dict[str, str]]] = None,
    runner: Optional["CodexTaskRunner"] = None,
) -> Optional[dict[str, Any]]:
    workspace_value = normalize_whitespace(str(task.get("workspace_path") or ""))
    project_value = normalize_whitespace(str(task.get("project_path") or ""))
    if not workspace_value or not project_value:
        return None

    workspace_path = Path(workspace_value).resolve()
    project_path = Path(project_value).resolve()
    if not workspace_path.exists() or not workspace_path.is_dir():
        return None
    if not project_path.exists() or not project_path.is_dir():
        return None
    if not ensure_within_root(project_path, workspace_path):
        return None

    request_id = uuid.uuid4().hex[:12]
    result_relative_path = f".codex_result/followup_decision_{request_id}.json"
    result_path = workspace_path / result_relative_path
    stdout_path = workspace_path / "logs" / f"followup_decision_{request_id}_stdout.log"
    stderr_path = workspace_path / "logs" / f"followup_decision_{request_id}_stderr.log"
    result_path.parent.mkdir(parents=True, exist_ok=True)
    stdout_path.parent.mkdir(parents=True, exist_ok=True)

    current_app_context = build_current_app_context(previous_conversation_state)
    safe_previous_conversation_state = dict(previous_conversation_state)
    if safe_previous_conversation_state.get("reference_image_base64"):
        safe_previous_conversation_state["reference_image_base64"] = "[omitted]"
    safe_reference_attachments = [
        {
            "type": attachment.get("type") or "attachment",
            "mime_type": attachment.get("mime_type") or "",
            "name": attachment.get("name") or "reference_attachment",
            "workspace_path": attachment.get("workspace_path") or "",
        }
        for attachment in normalize_reference_attachments(reference_attachments or [])
    ]
    context_payload = {
        "task_id": task.get("task_id") or "",
        "app_name": current_task_app_name(task, previous_conversation_state),
        "package_name": current_task_package_name(task, previous_conversation_state),
        "latest_user_prompt": prompt,
        "current_app_context": current_app_context,
        "previous_conversation_state": safe_previous_conversation_state,
        "device_info": device_info or {},
        "reference_image_name": normalize_reference_image_name(reference_image_name),
        "reference_attachments": safe_reference_attachments,
        "project_path": str(project_path),
    }
    context_json = json.dumps(context_payload, ensure_ascii=False, indent=2)
    codex_prompt = f"""You are the VibeFactory Codex follow-up decision agent for an existing native Android app built with Kotlin and XML Views.

The existing app source code is already available in the `project` directory inside this workspace.
Read the actual code and project files as needed before deciding.
Focus source inspection on the requested changes and their dependencies. Prefer targeted searches and relevant file sections over repeatedly reading every common runtime file. Implementation and build verification happen after this decision.
When `reference_attachments` contains workspace paths, inspect every referenced image, PDF, or text file as part of the latest request.
If `latest_user_prompt` is empty and reference attachments exist, treat the attachments themselves as the complete latest user message.
Free-form visual marks can describe location, appearance, interaction or sequence. Do not automatically interpret every arrow as moving a UI element. Use the latest text to resolve the intended meaning. If the image alone is materially ambiguous, ask one short behavior question rather than committing to an unsupported interpretation. Explicit XML tool actions retain their declared meaning.

User-facing language must be Korean.
The user is a non-technical end user. User-visible text must explain behavior in plain words.

Hard rules:
- Do not modify source files.
- Do not build the app.
- Do not run destructive commands.
- Only write the final machine-readable result JSON to `{result_relative_path}`.
- Do not wrap the JSON in Markdown.

Decide the latest user message into exactly one mode:
- `answer_question`: the user is asking about the existing app, its implementation, files, behavior, cause of an issue, or what happened. Answer from the actual code/workspace.
- `build`: the user is asking to change, fix, add, remove, redesign, rebuild, or otherwise modify the existing app. Do not perform the change in this preflight step.
- `ask_confirmation`: the request cannot be safely answered or built without one or more blocking details.

For `answer_question`, include a concise but concrete Korean `assistant_reply` for a normal app user.
Do not include file paths, folder names, line numbers, package names, class names, function names, variable names, stack trace symbols, or code identifiers in `assistant_reply` or `questions`.
If implementation details matter, translate them into user-facing concepts such as "화면 전환 처리", "저장 처리", "AI 응답 처리", or "대화 기록 처리".
Put developer-facing references only in `referenced_files`, never in `assistant_reply`.
For `build`, leave `assistant_reply` empty and put the code-aware build instruction in `effective_user_prompt`.
Also include `change_summary` as one or two short Korean sentences explaining what will visibly change.
`change_summary` must be a code-aware paraphrase, not a repetition or quotation of the user's message.
Do not use a template such as "이번 수정은 {{사용자 원문}}을 반영해요."
Do not include paths, code identifiers, commands, or developer terminology in `change_summary`.
For `build` or `ask_confirmation`, inspect the resulting app's external requirements from its code and the agreed change. Return the complete current snapshot, retaining still-used integrations and removing only dependencies of removed features.
{PREBUILD_REQUIREMENTS_POLICY}
Give each requirement a stable id and identify the actual selected provider in provider_id. Installed adapters (not app-category defaults):
{integration_catalog_prompt()}
Never include an actual API key, password, token, or OAuth secret in your output. The server may separately recognize a participant key message and replace it with a registration marker before this context reaches you.
If `previous_conversation_state.awaiting_confirmation` is true and the latest user message answers that pending question, merge the pending request and latest answer into `effective_user_prompt`.
For `ask_confirmation`, include 1-5 short Korean `questions`.

Result JSON schema:
{{
  "mode": "answer_question | build | ask_confirmation",
  "effective_user_prompt": "string",
  "assistant_reply": "string",
  "change_summary": "string",
  "questions": ["string"],
  "prebuild_requirements": [
    {{
      "id": "string",
      "provider_id": "exact provider id, or empty for local/public acquisition or existing runtime implementation",
      "access_method": "undecided | local | public_http | public_web | authenticated_api | existing_runtime",
      "source_urls": ["string"],
      "title": "string",
      "type": "api_key | server_api_key | android_api_key | oauth | external_account | provider_account | payment_account | server_credential | cloud_project | backend | data_source | special_permission | hardware | background_execution | policy",
      "reason": "string",
      "blocking": true,
      "resolution": "implementation | clarification | external_setup | advisory",
      "capability": "none | local_app | shared_records | public_http | public_web",
      "implementation_plan": "string",
      "question": "string",
      "execution_location": "string",
      "setup_steps": ["string"],
      "setup_url": "string",
      "security_note": "string"
    }}
  ],
  "reason": "string",
  "referenced_files": ["string"]
}}

Context:
```json
{context_json}
```
"""

    placeholder = "__CODEX_PROMPT_PLACEHOLDER_6F4A1F45__"
    try:
        command_text = settings.codex_command.format(
            prompt=placeholder,
            task_id=str(task.get("task_id") or ""),
            workspace=str(workspace_path),
            project=str(project_path),
            build_cache=str(settings.build_cache_root),
        )
    except KeyError:
        return None

    args = shlex.split(command_text)
    args = [part.replace(placeholder, codex_prompt) for part in args]
    args = with_codex_reasoning_effort(args, settings.codex_followup_reasoning_effort)
    env = build_subprocess_environment()
    env["CI"] = "1"

    exit_code: Optional[int] = None
    timed_out = False
    cancelled = False
    decision_started_at = time.monotonic()
    followup_request_id = load_task_state_payload(task).get("followup_request_id")

    def analysis_cancelled() -> bool:
        current = db.get_task(str(task["task_id"])) or {}
        return is_cancelled_task_status(str(current.get("status") or "")) or bool(
            followup_request_id and load_task_state_payload(current).get("followup_request_id") != followup_request_id
        )

    def notify_slow_analysis() -> None:
        message = "기존 화면과 첨부 자료를 확인하는 데 시간이 조금 더 걸리고 있어요. 검토를 계속하고 있어요."
        if db.update_task_if_status(str(task["task_id"]), {"reviewing"},
                                   expected_followup_request_id=followup_request_id, message=message):
            db.log_event(str(task["task_id"]), actor="assistant", event_type="assistant_message",
                         message_text=message, payload={"status": "Reviewing", "interaction_type": "status_only"})

    try:
        completed = run_followup_process(
            args, cwd=workspace_path, env=env, stdout_path=stdout_path, stderr_path=stderr_path,
            timeout_seconds=settings.codex_followup_decision_timeout_seconds,
            is_cancelled=analysis_cancelled,
            register=(lambda process: runner.register_process(process, task_id=str(task["task_id"]))) if runner else (lambda process: None),
            unregister=runner.unregister_process if runner else (lambda process: None),
            on_slow=notify_slow_analysis,
        )
        exit_code, timed_out, cancelled = completed.exit_code, completed.timed_out, completed.cancelled
    except OSError as exc:
        db.log_event(str(task["task_id"]), actor="system", event_type="codex_followup_decision_failed",
                     message_text="기존 앱 검토 프로세스를 시작하지 못했습니다.",
                     payload={"error_class": type(exc).__name__, "elapsed_seconds": round(time.monotonic() - decision_started_at, 3)})
        return None

    if cancelled or timed_out or exit_code != 0 or not result_path.exists():
        stdout_text = read_text_if_exists(stdout_path, limit=None)
        stderr_text = read_text_if_exists(stderr_path, limit=None)
        db.log_event(
            str(task.get("task_id") or ""),
            actor="system",
            event_type="codex_followup_decision_failed",
            message_text=("기존 앱 검토가 취소되었습니다." if cancelled else
                          "기존 앱 검토 시간이 초과되었습니다." if timed_out else
                          "기존 앱 검토가 정상적으로 완료되지 않았습니다."),
            payload={
                "exit_code": exit_code,
                "timed_out": timed_out,
                "cancelled": cancelled,
                "result_file_exists": result_path.exists(),
                "elapsed_seconds": round(time.monotonic() - decision_started_at, 3),
                "stdout": stdout_text,
                "stderr": stderr_text,
            },
        )
        return None

    try:
        raw_output_text = result_path.read_text(encoding="utf-8")
    except OSError as exc:
        db.log_event(
            str(task.get("task_id") or ""),
            actor="system",
            event_type="codex_followup_decision_read_failed",
            message_text=str(exc),
            payload={
                "error": str(exc),
                "stdout": read_text_if_exists(stdout_path, limit=None),
                "stderr": read_text_if_exists(stderr_path, limit=None),
            },
        )
        return None
    usage = parse_codex_usage_from_jsonl(stdout_path)
    process_response = {
        "exit_code": exit_code,
        "timed_out": timed_out,
        "elapsed_seconds": round(time.monotonic() - decision_started_at, 3),
        "result_path": result_relative_path,
        "stdout": read_text_if_exists(stdout_path, limit=None),
        "stderr": read_text_if_exists(stderr_path, limit=None),
    }
    try:
        parsed = json.loads(raw_output_text)
    except json.JSONDecodeError as exc:
        log_agent_output_event(
            db,
            str(task.get("task_id") or ""),
            agent_name="codex_existing_task_followup",
            model=infer_model_name_from_codex_command(settings.codex_command),
            raw_output_text=raw_output_text,
            parsed_result={},
            usage=codex_usage_payload(usage),
            raw_response={
                **process_response,
                "parse_error": str(exc),
            },
        )
        return None
    if not isinstance(parsed, dict):
        log_agent_output_event(
            db,
            str(task.get("task_id") or ""),
            agent_name="codex_existing_task_followup",
            model=infer_model_name_from_codex_command(settings.codex_command),
            raw_output_text=raw_output_text,
            parsed_result={},
            usage=codex_usage_payload(usage),
            raw_response={
                **process_response,
                "validation_error": "result is not a JSON object",
            },
        )
        return None

    mode = normalize_whitespace(str(parsed.get("mode") or ""))
    if mode not in {"answer_question", "build", "ask_confirmation"}:
        log_agent_output_event(
            db,
            str(task.get("task_id") or ""),
            agent_name="codex_existing_task_followup",
            model=infer_model_name_from_codex_command(settings.codex_command),
            raw_output_text=raw_output_text,
            parsed_result=parsed,
            usage=codex_usage_payload(usage),
            raw_response={
                **process_response,
                "validation_error": f"unsupported mode: {mode}",
            },
        )
        return None
    if mode == "answer_question":
        parsed["assistant_reply"] = sanitize_codex_followup_user_text(
            str(parsed.get("assistant_reply") or ""),
            user_prompt=prompt,
        )
    if mode == "build":
        parsed["change_summary"] = sanitize_codex_followup_user_text(str(parsed.get("change_summary") or ""))
    if mode == "ask_confirmation":
        parsed["questions"] = [
            sanitize_codex_followup_user_text(str(item))
            for item in parsed.get("questions", [])
            if normalize_whitespace(str(item))
        ]
    parsed["prebuild_requirements"] = [
        dict(item)
        for item in (parsed.get("prebuild_requirements") or [])
        if isinstance(item, dict)
    ][:8] if isinstance(parsed.get("prebuild_requirements"), list) else None

    log_agent_output_event(
        db,
        str(task.get("task_id") or ""),
        agent_name="codex_existing_task_followup",
        model=infer_model_name_from_codex_command(settings.codex_command),
        raw_output_text=raw_output_text,
        parsed_result=parsed,
        usage=codex_usage_payload(usage),
        raw_response=process_response,
    )
    return parsed


def apply_project_defaults(project_root: Path, task_id: str, app_name: str, package_name: str) -> bool:
    return native_android_project_builder.apply_identity(
        project_root,
        task_id=task_id,
        app_name=app_name,
        application_id=package_name,
    )


def restore_project_runtime_contracts(project_root: Path, base_project_path: Path) -> tuple[str, ...]:
    return native_android_project_builder.restore_runtime_contracts(base_project_path, project_root)


def project_android_identity_issues(
    project_root: Path,
    package_name: str,
    task_id: str,
) -> list[str]:
    return native_android_project_builder.identity_issues(
        project_root,
        task_id=task_id,
        application_id=package_name,
    )


def ensure_workspace_project_link(workspace_path: Path, project_root: Path) -> Path:
    link_path = workspace_path / "project"
    if link_path.is_symlink() or link_path.exists():
        if link_path.is_dir() and not link_path.is_symlink():
            shutil.rmtree(link_path)
        else:
            link_path.unlink()
    try:
        link_path.symlink_to(project_root, target_is_directory=True)
    except OSError:
        shutil.copytree(project_root, link_path)
    return link_path


def current_revision_label(project_root: Path) -> str:
    parent_name = project_root.parent.name
    return parent_name if parent_name.startswith("rev_") else "rev_0000"


def revision_number_from_label(revision_label: str) -> int:
    match = re.fullmatch(r"rev_0*(\d+)", revision_label.strip())
    if not match:
        return 1
    return max(1, int(match.group(1)))


def ensure_project_revision_version(project_root: Path, revision_label: Optional[str] = None) -> bool:
    _ = revision_label
    return native_android_project_builder.ensure_version(project_root)


def ensure_project_ui_catalog(project_root: Path) -> dict[str, Any]:
    revision_label = current_revision_label(project_root)
    report = ensure_valid_ui_catalog(project_root, guide_version=revision_label)
    if not report.get("valid"):
        issues = [normalize_whitespace(str(item)) for item in report.get("issues") or []]
        raise RuntimeError(
            "UI 사용 설명 구성을 확인하지 못했습니다. "
            + ("; ".join(item for item in issues if item) or "catalog validation failed")
        )
    return report


def validate_built_apk_install_contract(
    project_root: Path,
    apk_path: Path,
    expected_package_name: str,
    *,
    env: Optional[dict[str, str]] = None,
) -> None:
    native_android_project_builder.validate_apk(
        project_root,
        apk_path,
        expected_application_id=expected_package_name,
        env=env,
    )


def create_initial_project_revision(
    task_root: Path,
    base_project_path: Path,
) -> tuple[Path, str]:
    revision_label = "rev_0001"
    revision_root = task_root / "revisions" / revision_label
    project_root = revision_root / "project"
    native_android_project_builder.copy_project(base_project_path, project_root)
    restore_project_runtime_contracts(project_root, base_project_path)
    ensure_project_revision_version(project_root, revision_label)
    ensure_workspace_project_link(task_root, project_root)
    return project_root, revision_label


def create_followup_project_revision(
    workspace_path: Path,
    source_project_path: Path,
    base_project_path: Path,
) -> tuple[Path, str]:
    revisions_root = workspace_path / "revisions"
    revisions_root.mkdir(parents=True, exist_ok=True)
    highest_index = 0
    for candidate in revisions_root.iterdir():
        if not candidate.is_dir():
            continue
        match = re.fullmatch(r"rev_(\d{4})", candidate.name)
        if match:
            highest_index = max(highest_index, int(match.group(1)))
    revision_label = f"rev_{highest_index + 1:04d}"
    revision_root = revisions_root / revision_label
    project_root = revision_root / "project"
    native_android_project_builder.copy_project(source_project_path, project_root)
    restore_project_runtime_contracts(project_root, base_project_path)
    ensure_project_revision_version(project_root, revision_label)
    ensure_workspace_project_link(workspace_path, project_root)
    return project_root, revision_label


BRANCH_TASK_ID_TEXT_SUFFIXES = {
    ".dart",
    ".gradle",
    ".java",
    ".json",
    ".kts",
    ".kt",
    ".md",
    ".properties",
    ".swift",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}


def replace_project_task_id(project_root: Path, source_task_id: str, branched_task_id: str) -> int:
    if not source_task_id or source_task_id == branched_task_id:
        return 0
    changed_files = 0
    for candidate in project_root.rglob("*"):
        if not candidate.is_file() or candidate.is_symlink():
            continue
        if candidate.suffix.lower() not in BRANCH_TASK_ID_TEXT_SUFFIXES:
            continue
        try:
            if candidate.stat().st_size > 10 * 1024 * 1024:
                continue
            original = candidate.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        updated = original.replace(source_task_id, branched_task_id)
        if updated == original:
            continue
        candidate.write_text(updated, encoding="utf-8")
        changed_files += 1
    return changed_files


def create_branched_task_workspace(
    settings: Settings,
    task: dict[str, Any],
    source_project_path: Path,
    *,
    source_task_id: str,
) -> tuple[Path, Path, int]:
    task_root = task_workspace_root_for(settings, task)
    project_root = task_root / "revisions" / "rev_0001" / "project"
    if task_root.exists() and ((task_root / "project").exists() or (task_root / "revisions").exists()):
        raise RuntimeError(f"task workspace already exists: {task_root}")
    if not source_project_path.exists() or not source_project_path.is_dir():
        raise RuntimeError("source revision project does not exist")

    settings.workspaces_root.mkdir(parents=True, exist_ok=True)
    task_root.parent.mkdir(parents=True, exist_ok=True)
    (task_root / "logs").mkdir(parents=True, exist_ok=True)
    (task_root / ".codex_result").mkdir(parents=True, exist_ok=True)

    native_android_project_builder.copy_project(source_project_path, project_root)
    restore_project_runtime_contracts(project_root, settings.base_project_path)
    replaced_file_count = replace_project_task_id(project_root, source_task_id, str(task["task_id"]))
    ensure_project_revision_version(project_root, "rev_0001")
    if task.get("app_name") and task.get("package_name"):
        apply_project_defaults(project_root, str(task["task_id"]), str(task["app_name"]), str(task["package_name"]))
    ensure_workspace_project_link(task_root, project_root)
    (task_root / "AGENTS.md").write_text(render_task_agents_md(str(task["task_id"])), encoding="utf-8")
    (task_root / "prompt.md").write_text(render_prompt_md(task, settings), encoding="utf-8")
    return task_root, project_root, replaced_file_count


def clear_previous_run_artifacts(workspace_path: Path) -> None:
    artifact_paths = (
        workspace_path / ".codex_result" / "task_result.json",
        workspace_path / "logs" / "codex_stdout.log",
        workspace_path / "logs" / "codex_stderr.log",
        workspace_path / "logs" / "build.log",
    )
    for artifact_path in artifact_paths:
        try:
            if artifact_path.exists():
                artifact_path.unlink()
        except FileNotFoundError:
            continue
    project_link = workspace_path / "project"
    if project_link.is_dir():
        project_root = project_link.resolve()
        if ensure_within_root(project_root, workspace_path):
            native_android_project_builder.clear_artifacts(project_root)


def effective_owner_id(device_id: str, phone_number: Optional[str]) -> str:
    normalized_phone = (phone_number or "").strip()
    if normalized_phone:
        return f"phone_{sanitize_component(normalized_phone)}"
    return f"device_{sanitize_component(device_id)}"


def is_task_access_allowed(
    task: dict[str, Any],
    *,
    device_id: Optional[str] = None,
    phone_number: Optional[str] = None,
) -> bool:
    normalized_phone = (phone_number or "").strip()
    normalized_device = (device_id or "").strip()

    if not normalized_phone and not normalized_device:
        return True
    if normalized_phone and task.get("phone_number") == normalized_phone:
        return True
    if normalized_device and task.get("device_id") == normalized_device:
        return True
    return False


def status_display_text(status: str, message: Optional[str] = None) -> str:
    normalized = status.strip().lower()
    if normalized == "queued":
        return "요청을 대기열에 넣었어요."
    if normalized == "running":
        return "앱을 생성하고 있어요."
    if normalized in {"cancelled", "canceled"}:
        return (message or "앱 생성을 중단했어요.").strip()
    if normalized == "success":
        return "앱 생성이 완료되었어요."
    if normalized == "failed":
        return (message or "앱 생성에 실패했어요.").strip()
    if normalized == "error":
        return (message or "서버 오류가 발생했어요.").strip()
    if normalized == "ratelimited":
        return (message or "앱 생성 한도를 모두 사용했어요.").strip()
    return (message or status).strip() or "상태를 확인하고 있어요."


def is_cancellable_task_status(status: str) -> bool:
    return status.strip().lower() in {"pending decision", "reviewing", "queued", "running"}


def is_generate_blocked_task_status(status: str) -> bool:
    return status.strip().lower() in {"reviewing", "queued", "running"}


def is_cancelled_task_status(status: str) -> bool:
    return status.strip().lower() in {"cancelled", "canceled"}


def build_attempts_for_task(task: dict[str, Any]) -> int:
    if task["status"] in {"Queued", "Running"}:
        return 0
    for key in ("apk_path", "project_path"):
        match = re.search(r"(?:^|[/\\])rev_0*(\d+)(?:[/\\]|$)", str(task.get(key) or ""))
        if match:
            return max(1, int(match.group(1)))
    return 1


def collect_raw_log_sections(
    workspace_root: Path,
    build_log_hint: Optional[str] = None,
    *,
    full: bool = False,
) -> list[dict[str, str]]:
    sections: list[dict[str, str]] = []
    if build_log_hint:
        try:
            build_log_path = resolve_workspace_path(workspace_root, build_log_hint)
            if build_log_path.exists():
                sections.append(
                    {
                        "title": "빌드 로그",
                        "content": sanitize_user_visible_text(
                            read_text_if_exists(build_log_path, limit=None if full else 20000)
                        ),
                    }
                )
        except ValueError:
            sections.append({"title": "빌드 로그", "content": "잘못된 로그 경로가 감지되었습니다."})

    for relative_path, title in (
        ("logs/codex_stdout.log", "작업 표준 출력"),
        ("logs/codex_stderr.log", "작업 오류 출력"),
    ):
        path = workspace_root / relative_path
        if path.exists():
            if relative_path == "logs/codex_stdout.log":
                agent_jsonl = extract_codex_agent_message_jsonl(path, max_messages=None if full else 120)
                if agent_jsonl:
                    sections.append(
                        {
                            "title": "작업 엔진 메시지",
                            "content": sanitize_user_visible_text(agent_jsonl),
                        }
                    )
            sections.append(
                {
                    "title": title,
                    "content": sanitize_user_visible_text(
                        read_text_if_exists(path, limit=None if full else 120000)
                    ),
                }
            )
    return [section for section in sections if section.get("content")]


def collect_task_logs(workspace_root: Path, build_log_hint: Optional[str] = None, *, full: bool = False) -> str:
    sections = collect_raw_log_sections(workspace_root, build_log_hint, full=full)
    return "\n\n".join(
        f"[{section['title']}]\n{section['content']}".strip()
        for section in sections
        if section.get("content")
    ).strip()


def collect_live_task_logs(task: dict[str, Any], log_line_limit: int) -> tuple[str, list[str]]:
    db_log_text = task.get("log") or ""
    workspace_value = (task.get("workspace_path") or "").strip()
    if not workspace_value:
        return db_log_text, tail_lines(db_log_text, log_line_limit)

    workspace_root = Path(workspace_value)
    if not workspace_root.exists() or not workspace_root.is_dir():
        return db_log_text, tail_lines(db_log_text, log_line_limit)

    live_log_text = collect_task_logs(workspace_root, "logs/build.log")
    if not live_log_text:
        live_log_text = db_log_text
    return live_log_text, tail_lines(live_log_text, log_line_limit)


def load_task_state_payload(task: dict[str, Any]) -> dict[str, Any]:
    raw_value = task.get("codex_result_json")
    if not raw_value:
        return {}
    try:
        payload = json.loads(raw_value)
    except (TypeError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def ui_editor_draft_ids_from_task_state(task_state: dict[str, Any]) -> list[str]:
    values = task_state.get("ui_editor_draft_ids")
    candidates = values if isinstance(values, list) else []
    singular = normalize_whitespace(str(task_state.get("ui_editor_draft_id") or ""))
    if singular:
        candidates = [singular, *candidates]
    result: list[str] = []
    for value in candidates:
        draft_id = normalize_whitespace(str(value or ""))
        if draft_id and draft_id not in result:
            result.append(draft_id)
    return result


def update_task_state_app_name(task: dict[str, Any], app_name: str) -> Optional[str]:
    state_payload = load_task_state_payload(task)
    if not state_payload:
        return None
    state_payload["app_name"] = app_name
    state_payload["generated_app_name"] = app_name
    conversation_state = state_payload.get("conversation_state")
    if not isinstance(conversation_state, dict):
        conversation_state = {}
    conversation_state["app_name"] = app_name
    conversation_state["generated_app_name"] = app_name
    if normalize_whitespace(str(conversation_state.get("pending_app_name") or "")):
        conversation_state["pending_app_name"] = app_name
    state_payload["conversation_state"] = conversation_state
    return json.dumps(state_payload, ensure_ascii=False)


def current_task_app_name(task: dict[str, Any], conversation_state: Optional[dict[str, Any]] = None) -> str:
    state_payload = load_task_state_payload(task)
    state = conversation_state if isinstance(conversation_state, dict) else state_payload.get("conversation_state")
    if not isinstance(state, dict):
        state = {}
    for value in (
        task.get("app_name"),
        state.get("app_name"),
        state_payload.get("app_name"),
        state.get("generated_app_name"),
        state_payload.get("generated_app_name"),
        state.get("pending_app_name"),
    ):
        app_name = normalize_task_app_name(str(value or ""))
        if app_name and app_name != "맞춤 앱":
            return app_name
    return ""


def current_task_package_name(task: dict[str, Any], conversation_state: Optional[dict[str, Any]] = None) -> str:
    state_payload = load_task_state_payload(task)
    state = conversation_state if isinstance(conversation_state, dict) else state_payload.get("conversation_state")
    if not isinstance(state, dict):
        state = {}
    for value in (
        task.get("package_name"),
        state.get("package_name"),
        state_payload.get("package_name"),
        state.get("pending_package_name"),
    ):
        package_name = normalize_whitespace(str(value or ""))
        if package_name:
            return package_name
    return ""


def current_task_prebuild_requirements(task: dict[str, Any]) -> list[dict[str, Any]]:
    state_payload = load_task_state_payload(task)
    conversation_state = state_payload.get("conversation_state")
    if not isinstance(conversation_state, dict):
        conversation_state = {}
    for value in (
        requirement_snapshot(conversation_state),
        state_payload.get("prebuild_requirements"),
    ):
        if not isinstance(value, list):
            continue
        requirements = [dict(item) for item in value if isinstance(item, dict)][:8]
        return requirements
    return []


def merged_task_integration_environment(
    db: Database,
    task_id: str,
    *,
    base_environment: Optional[Mapping[str, str]] = None,
) -> dict[str, str]:
    base = os.environ if base_environment is None else base_environment
    environment = dict(base)
    environment.update(db.task_integration_environment(task_id))
    # Task-specific keys for other providers still apply. OpenAI is exclusively
    # owned by the server and must not be shadowed by a historical Task key.
    environment.pop("APP_RUNTIME_OPENAI_API_KEY", None)
    if server_openai_api_key(base):
        environment["APP_RUNTIME_OPENAI_API_KEY"] = server_openai_api_key(base)
    return environment


def preserve_followup_task_identity(
    decision: IntentDecision,
    task: dict[str, Any],
    conversation_state: Optional[dict[str, Any]] = None,
) -> IntentDecision:
    app_name = current_task_app_name(task, conversation_state)
    package_name = current_task_package_name(task, conversation_state)
    replacements: dict[str, Any] = {}
    if app_name and decision.app_name != app_name:
        replacements["app_name"] = app_name
    if package_name and decision.package_name != package_name:
        replacements["package_name"] = package_name
    return replace(decision, **replacements) if replacements else decision


def normalize_context_list(value: Any, max_items: int = 8) -> list[str]:
    if not isinstance(value, list):
        return []
    items: list[str] = []
    seen: set[str] = set()
    for item in value:
        text = normalize_whitespace(str(item or ""))
        if not text or text in seen:
            continue
        seen.add(text)
        items.append(text)
        if len(items) >= max_items:
            break
    return items


def task_has_app_context(task: dict[str, Any], state_payload: Optional[dict[str, Any]] = None) -> bool:
    payload = state_payload if isinstance(state_payload, dict) else load_task_state_payload(task)
    return any(
        normalize_whitespace(str(value or ""))
        for value in (
            task.get("workspace_path"),
            task.get("project_path"),
            task.get("apk_url"),
            task.get("app_name"),
            payload.get("app_name"),
            payload.get("package_name"),
        )
    )


def build_task_conversation_state(
    task: dict[str, Any], *, state_payload: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    if state_payload is None:
        state_payload = load_task_state_payload(task)
    raw_existing_state = state_payload.get("conversation_state")
    existing_state: dict[str, Any] = raw_existing_state if isinstance(raw_existing_state, dict) else {}
    conversation_state: dict[str, Any] = dict(existing_state)
    conversation_state_override = task.get("conversation_state_override")
    if isinstance(conversation_state_override, dict):
        conversation_state.update(conversation_state_override)

    initial_prompt = normalize_whitespace(
        str(conversation_state.get("initial_user_prompt") or task.get("prompt") or "")
    )
    if initial_prompt:
        conversation_state["initial_user_prompt"] = initial_prompt

    build_request_prompt = normalize_whitespace(
        str(task.get("build_request_prompt") or conversation_state.get("latest_effective_user_prompt") or task.get("prompt") or "")
    )
    if build_request_prompt:
        conversation_state.setdefault("latest_effective_user_prompt", build_request_prompt)

    normalized_prompt = normalize_whitespace(str(task.get("normalized_prompt") or state_payload.get("normalized_prompt") or ""))
    if normalized_prompt:
        conversation_state.setdefault("latest_normalized_prompt", normalized_prompt)

    app_name = normalize_whitespace(str(task.get("app_name") or state_payload.get("app_name") or conversation_state.get("app_name") or ""))
    package_name = normalize_whitespace(str(task.get("package_name") or state_payload.get("package_name") or conversation_state.get("package_name") or ""))
    if app_name:
        conversation_state["app_name"] = app_name
        conversation_state["generated_app_name"] = app_name
    if package_name:
        conversation_state["package_name"] = package_name

    task_status = normalize_whitespace(str(task.get("status") or ""))
    result_status = normalize_whitespace(str(state_payload.get("status") or ""))
    build_success = task_status == "Success" or result_status.lower() == "success"
    conversation_state["build_success"] = build_success
    if task_status:
        conversation_state["task_status"] = task_status
        conversation_state["status_display_text"] = status_display_text(task_status, task.get("message"))
    if task.get("apk_url"):
        conversation_state["apk_url"] = task.get("apk_url")

    for source_key, target_key in (
        ("implemented_requirements", "implemented_requirements"),
        ("verification_notes", "verification_notes"),
        ("known_limitations", "known_limitations"),
    ):
        items = normalize_context_list(state_payload.get(source_key))
        if items:
            conversation_state[target_key] = items

    for key in ("app_llm_enabled", "app_llm_model", "app_llm_system_prompt"):
        if key in state_payload and state_payload.get(key) not in (None, ""):
            conversation_state[key] = state_payload.get(key)

    request_scope = normalize_whitespace(str(conversation_state.get("request_scope") or ""))
    if request_scope not in {"new_app", "existing_app_modification", "non_app_request"}:
        request_scope = "existing_app_modification" if task_has_app_context(task, state_payload) else "new_app"
    if task_has_app_context(task, state_payload) and request_scope == "non_app_request":
        request_scope = "existing_app_modification"
    conversation_state["request_scope"] = request_scope
    return conversation_state


def build_current_app_context(conversation_state: Optional[dict[str, Any]]) -> dict[str, Any]:
    state = conversation_state or {}
    return {
        "app_name": state.get("generated_app_name") or state.get("app_name") or "",
        "package_name": state.get("package_name") or "",
        "build_success": bool(state.get("build_success")),
        "task_status": state.get("task_status") or "",
        "initial_user_prompt": state.get("initial_user_prompt") or "",
        "latest_effective_user_prompt": state.get("latest_effective_user_prompt") or "",
        "primary_user_flow": state.get("latest_primary_user_flow") or state.get("pending_primary_user_flow") or "",
        "secondary_requirements": normalize_context_list(
            state.get("latest_secondary_requirements") or state.get("pending_secondary_requirements")
        ),
        "acceptance_criteria": normalize_context_list(
            state.get("latest_acceptance_criteria") or state.get("pending_acceptance_criteria")
        ),
        "target_users": normalize_context_list(
            state.get("latest_target_users") or state.get("pending_target_users")
        ),
        "key_screens": normalize_context_list(
            state.get("latest_key_screens") or state.get("pending_key_screens")
        ),
        "storage_mode": state.get("latest_storage_mode") or state.get("pending_storage_mode") or "unspecified",
        "stored_data": normalize_context_list(
            state.get("latest_stored_data") or state.get("pending_stored_data")
        ),
        "implemented_requirements": normalize_context_list(state.get("implemented_requirements")),
        "verification_notes": normalize_context_list(state.get("verification_notes")),
        "known_limitations": normalize_context_list(state.get("known_limitations")),
    }


def build_contextual_app_answer_message(prompt: str, conversation_state: Optional[dict[str, Any]]) -> str:
    context = build_current_app_context(conversation_state)
    app_name = normalize_whitespace(str(context.get("app_name") or ""))
    feature_items = (
        normalize_context_list(context.get("implemented_requirements"))
        or normalize_context_list(context.get("acceptance_criteria"))
        or normalize_context_list(context.get("secondary_requirements"))
    )
    primary_flow = normalize_whitespace(str(context.get("primary_user_flow") or ""))
    latest_effective_prompt = normalize_whitespace(str(context.get("latest_effective_user_prompt") or ""))
    has_context = bool(app_name or feature_items or primary_flow or latest_effective_prompt)
    if not has_context:
        return ""

    lowered = prompt.lower()
    asks_usage = any(token in lowered for token in ("사용법", "쓰는 법", "사용 방법", "어떻게 써", "어떻게 사용", "어떻게 하면"))
    asks_built = any(token in lowered for token in ("뭐 만들", "무슨 앱", "어떤 앱", "기능", "설명", "알려"))
    if not (asks_usage or asks_built):
        return ""

    title = app_name or "이 앱"
    feature_summary = ", ".join(feature_items[:3])
    if not feature_summary:
        feature_summary = primary_flow or latest_effective_prompt
    limitation_items = normalize_context_list(context.get("known_limitations"), max_items=2)
    limitation_sentence = f" 현재 제한사항은 {', '.join(limitation_items)}입니다." if limitation_items else ""

    if asks_usage:
        return f"{title}은 {feature_summary}을 중심으로 쓰는 앱이에요. 앱을 열고 첫 화면의 주요 입력이나 목록에서 필요한 항목을 추가한 뒤, 저장된 기록이나 결과 화면을 확인하면 됩니다.{limitation_sentence}"
    return f"{title}은 {feature_summary}을 위해 만들어진 앱이에요.{limitation_sentence}"


def make_decision_state(task: dict[str, Any], decision: IntentDecision, user_prompt: Optional[str] = None) -> dict[str, Any]:
    latest_user_prompt = user_prompt or task.get("prompt") or ""
    previous_conversation_state = build_task_conversation_state(task)
    pending_prompt = decision.effective_user_prompt if decision.mode == "ask_confirmation" else ""
    pending_normalized_prompt = decision.normalized_prompt if decision.mode == "ask_confirmation" else ""
    preserved_app_name = current_task_app_name(task, previous_conversation_state)
    preserved_package_name = current_task_package_name(task, previous_conversation_state)
    resolved_app_name = preserved_app_name or decision.app_name
    resolved_package_name = preserved_package_name or decision.package_name
    pending_app_name = resolved_app_name if decision.mode == "ask_confirmation" else preserved_app_name
    pending_package_name = resolved_package_name if decision.mode == "ask_confirmation" else preserved_package_name
    pending_acceptance_criteria = decision.acceptance_criteria if decision.mode == "ask_confirmation" else []
    device_info = serialize_device_info(task.get("device_info"))
    reference_image_name = normalize_reference_image_name(task.get("reference_image_name"))
    reference_image_base64 = normalize_reference_image_base64(task.get("reference_image_base64"))
    reference_image_workspace_path = normalize_whitespace(str(task.get("reference_image_workspace_path") or ""))
    reference_attachments = normalize_reference_attachments(task.get("reference_attachments") or [])
    if not reference_attachments and reference_image_name:
        reference_attachments = [
            {
                "type": "image",
                "mime_type": f"image/{infer_reference_image_suffix(reference_image_name).lstrip('.')}",
                "name": reference_image_name,
                "base64": reference_image_base64,
                "workspace_path": reference_image_workspace_path,
            }
        ]
    if reference_attachments and any(item.get("workspace_path") for item in reference_attachments):
        reference_image_base64 = ""
    ui_flags = decision_ui_flags(decision)
    awaiting_prompt_review = decision.confirmation_action == "submit_initial_prompt"
    prepared_prompt = decision.prepared_prompt or (
        decision.effective_user_prompt if awaiting_prompt_review else ""
    )
    recent_assistant_content = prepared_prompt if awaiting_prompt_review else decision.message
    recent_assistant_type = "prompt_review" if awaiting_prompt_review else ("confirmation" if decision.confirmation_action else ("status" if ui_flags["suppress_assistant_bubble"] else decision.tool))
    recent_assistant_role = "confirmation" if decision.confirmation_action else ("status" if ui_flags["suppress_assistant_bubble"] else "assistant")
    state_request_scope = decision.request_scope
    previous_request_scope = normalize_whitespace(str(previous_conversation_state.get("request_scope") or ""))
    if decision.mode == "answer_question" and previous_request_scope in {"new_app", "existing_app_modification"}:
        state_request_scope = previous_request_scope
    latest_primary_user_flow = decision.primary_user_flow or str(previous_conversation_state.get("latest_primary_user_flow") or "")
    latest_secondary_requirements = decision.secondary_requirements or normalize_context_list(
        previous_conversation_state.get("latest_secondary_requirements")
    )
    latest_acceptance_criteria = decision.acceptance_criteria or normalize_context_list(
        previous_conversation_state.get("latest_acceptance_criteria")
    )
    latest_target_users = decision.target_users or normalize_context_list(
        previous_conversation_state.get("latest_target_users")
    )
    latest_key_screens = decision.key_screens or normalize_context_list(
        previous_conversation_state.get("latest_key_screens")
    )
    latest_storage_mode = normalize_storage_mode(decision.storage_mode)
    if latest_storage_mode == "unspecified":
        latest_storage_mode = normalize_storage_mode(previous_conversation_state.get("latest_storage_mode"))
    latest_stored_data = decision.stored_data or normalize_context_list(
        previous_conversation_state.get("latest_stored_data")
    )
    latest_prebuild_requirements = (
        decision.prebuild_requirements
        if decision.prebuild_requirements_analyzed
        else list({
            str(item.get("id") or ""): dict(item)
            for item in (requirement_snapshot(previous_conversation_state) or []) + decision.prebuild_requirements
        }.values())[:8]
    )
    latest_summary = decision.summary or str(previous_conversation_state.get("latest_summary") or "")
    return {
        "status": decision.status,
        "tool": decision.tool,
        "message": decision.message,
        "summary": decision.summary,
        "prepared_prompt": prepared_prompt,
        "questions": decision.questions,
        "reason": decision.reason,
        "request_scope": decision.request_scope,
        "requires_existing_task_context": decision.requires_existing_task_context,
        "app_name": resolved_app_name,
        "package_name": resolved_package_name,
        "primary_user_flow": decision.primary_user_flow,
        "secondary_requirements": decision.secondary_requirements,
        "secondary_scope_confirmed": decision.secondary_scope_confirmed,
        "acceptance_criteria": decision.acceptance_criteria,
        "target_users": decision.target_users,
        "key_screens": decision.key_screens,
        "storage_mode": decision.storage_mode,
        "stored_data": decision.stored_data,
        "prebuild_requirements": latest_prebuild_requirements,
        "confirmation_action": decision.confirmation_action,
        "confirmation_payload": decision.confirmation_payload,
        "image_reference_summary": decision.image_reference_summary,
        "image_conflict_note": decision.image_conflict_note,
        **ui_flags,
        "conversation_state": {
            **previous_conversation_state,
            "initial_user_prompt": previous_conversation_state.get("initial_user_prompt") or task.get("prompt") or "",
            "app_name": resolved_app_name,
            "generated_app_name": resolved_app_name,
            "package_name": resolved_package_name,
            "latest_user_prompt": latest_user_prompt,
            "latest_effective_user_prompt": decision.effective_user_prompt,
            "latest_summary": latest_summary,
            "prepared_prompt": prepared_prompt,
            "final_generation_prompt": previous_conversation_state.get("final_generation_prompt") or "",
            "latest_assistant_questions": decision.questions,
            "analysis_failed": decision.status.lower() in {"failed", "error"},
            "latest_primary_user_flow": latest_primary_user_flow,
            "latest_secondary_requirements": latest_secondary_requirements,
            "latest_secondary_scope_confirmed": decision.secondary_scope_confirmed or bool(previous_conversation_state.get("latest_secondary_scope_confirmed")),
            "latest_acceptance_criteria": latest_acceptance_criteria,
            "latest_target_users": latest_target_users,
            "latest_key_screens": latest_key_screens,
            "latest_storage_mode": latest_storage_mode,
            "latest_stored_data": latest_stored_data,
            "latest_prebuild_requirements": latest_prebuild_requirements,
            "final_prompt_requirements_pending": bool(previous_conversation_state.get("final_prompt_requirements_pending")) and not decision.prebuild_requirements_analyzed,
            "awaiting_confirmation": decision.mode == "ask_confirmation",
            "awaiting_prompt_review": awaiting_prompt_review,
            "confirmation_action": decision.confirmation_action,
            "confirmation_payload": decision.confirmation_payload,
            **ui_flags,
            "pending_user_prompt": pending_prompt,
            "pending_normalized_prompt": pending_normalized_prompt,
            "pending_app_name": pending_app_name,
            "pending_package_name": pending_package_name,
            "pending_primary_user_flow": decision.primary_user_flow if decision.mode == "ask_confirmation" else "",
            "pending_secondary_requirements": decision.secondary_requirements if decision.mode == "ask_confirmation" else [],
            "pending_secondary_scope_confirmed": decision.secondary_scope_confirmed if decision.mode == "ask_confirmation" else False,
            "pending_acceptance_criteria": pending_acceptance_criteria,
            "pending_target_users": decision.target_users if decision.mode == "ask_confirmation" else [],
            "pending_key_screens": decision.key_screens if decision.mode == "ask_confirmation" else [],
            "pending_storage_mode": decision.storage_mode if decision.mode == "ask_confirmation" else "unspecified",
            "pending_stored_data": decision.stored_data if decision.mode == "ask_confirmation" else [],
            "pending_prebuild_requirements": latest_prebuild_requirements if decision.mode == "ask_confirmation" else [],
            "used_previous_pending_prompt": decision.used_previous_pending_prompt,
            "request_scope": state_request_scope,
            "requires_existing_task_context": decision.requires_existing_task_context,
            "device_info": device_info,
            "reference_image_name": reference_image_name,
            "reference_image_base64": reference_image_base64,
            "reference_image_workspace_path": reference_image_workspace_path,
            "reference_attachments": reference_attachments,
            "image_reference_summary": decision.image_reference_summary,
            "image_conflict_note": decision.image_conflict_note,
        },
        "recent_messages": [
            {
                "role": "user",
                "message_type": "prompt",
                "content": latest_user_prompt,
                "reference_image_name": reference_image_name,
                "created_at": utc_now_iso(),
            },
            {
                "role": recent_assistant_role,
                "message_type": recent_assistant_type,
                "content": recent_assistant_content,
                "created_at": utc_now_iso(),
            }
        ],
    }


def preserve_existing_task_status_for_answer(
    task: dict[str, Any],
    decision: IntentDecision,
    *,
    existing_workspace_ready: bool,
) -> tuple[IntentDecision, str]:
    if decision.mode != "answer_question" or not existing_workspace_ready:
        return decision, decision.message
    if decision.status.lower() in {"failed", "error"}:
        return decision, decision.message

    previous_status = normalize_whitespace(str(task.get("status") or ""))
    if task.get("apk_path"):
        previous_status = "Success"
    if not previous_status or previous_status.lower() in {"queued", "running"}:
        return decision, decision.message

    previous_message = normalize_whitespace(str(task.get("message") or "")) or decision.message
    return replace(decision, status=previous_status), previous_message


def build_assistant_response_payload(decision: IntentDecision) -> dict[str, Any]:
    ui_flags = decision_ui_flags(decision)
    return {
        "status": decision.status,
        "tool": decision.tool,
        "message": decision.message,
        "summary": decision.summary,
        "questions": decision.questions,
        "reason": decision.reason,
        "request_scope": decision.request_scope,
        "requires_existing_task_context": decision.requires_existing_task_context,
        "app_name": decision.app_name,
        "package_name": decision.package_name,
        "primary_user_flow": decision.primary_user_flow,
        "secondary_requirements": decision.secondary_requirements,
        "secondary_scope_confirmed": decision.secondary_scope_confirmed,
        "acceptance_criteria": decision.acceptance_criteria,
        "target_users": decision.target_users,
        "key_screens": decision.key_screens,
        "storage_mode": decision.storage_mode,
        "stored_data": decision.stored_data,
        "prebuild_requirements": decision.prebuild_requirements,
        "confirmation_action": decision.confirmation_action,
        "confirmation_payload": decision.confirmation_payload,
        "image_reference_summary": decision.image_reference_summary,
        "image_conflict_note": decision.image_conflict_note,
        "prepared_prompt": decision.prepared_prompt,
        **ui_flags,
        "effective_user_prompt": decision.effective_user_prompt,
        "used_previous_pending_prompt": decision.used_previous_pending_prompt,
    }


def build_decision_response(task_id: str, decision: IntentDecision) -> dict[str, Any]:
    payload = build_assistant_response_payload(decision)
    payload["task_id"] = task_id
    return payload


def build_task_status_payload(task: dict[str, Any]) -> dict[str, Any]:
    apk_path_value = str(task.get("apk_path") or "")
    apk_size_bytes = None
    if apk_path_value:
        apk_path = Path(apk_path_value)
        if apk_path.exists() and apk_path.is_file():
            apk_size_bytes = apk_path.stat().st_size
    cancel_allowed = is_cancellable_task_status(str(task.get("status") or ""))
    state_payload = load_task_state_payload(task)
    return {
        "status": task.get("status") or "",
        "message": task.get("message") or "",
        "prepared_prompt": str(state_payload.get("prepared_prompt") or ""),
        "app_name": task.get("app_name") or "",
        "package_name": task.get("package_name") or "",
        "apk_url": task.get("apk_url") or "",
        "apk_path": task.get("apk_path") or "",
        "apk_size_bytes": apk_size_bytes,
        "input_tokens": task.get("input_tokens"),
        "cached_input_tokens": task.get("cached_input_tokens"),
        "output_tokens": task.get("output_tokens"),
        "reasoning_output_tokens": task.get("reasoning_output_tokens"),
        "total_tokens": task.get("total_tokens"),
        "cancel_allowed": cancel_allowed,
        "allowed_next_actions": ["cancel"] if cancel_allowed else [],
    }


def log_task_status_event(db: Database, task: dict[str, Any], *, event_type: str = "task_status") -> None:
    db.log_event(
        str(task["task_id"]),
        actor="system",
        event_type=event_type,
        message_text=str(task.get("message") or task.get("status") or ""),
        payload=build_task_status_payload(task),
    )


def log_package_name_event(
    db: Database,
    task_id: str,
    *,
    package_name: str,
    app_name: str = "",
    event_type: str = "package_name_recorded",
) -> None:
    if not package_name:
        return
    db.log_event(
        task_id,
        actor="system",
        event_type=event_type,
        message_text=package_name,
        payload={
            "package_name": package_name,
            "app_name": app_name,
        },
    )


def log_token_usage_event(db: Database, task_id: str, usage: CodexUsage, *, model: str) -> None:
    db.log_event(
        task_id,
        actor="system",
        event_type="token_usage_recorded",
        message_text=f"total_tokens={usage.total_tokens}",
            payload={
                "source": "codex",
                "model": model,
                "input_tokens": usage.input_tokens,
                "cached_input_tokens": usage.cached_input_tokens,
            "output_tokens": usage.output_tokens,
            "reasoning_output_tokens": usage.reasoning_output_tokens,
            "total_tokens": usage.total_tokens,
        },
    )
    db.record_task_usage(
        task_id,
        TaskUsageRecord(
            source="codex",
            model=model,
            input_tokens=usage.input_tokens,
            cached_input_tokens=usage.cached_input_tokens,
            output_tokens=usage.output_tokens,
            cached_output_tokens=None,
            reasoning_output_tokens=usage.reasoning_output_tokens,
            total_tokens=usage.total_tokens,
            status="recorded",
            payload={
                "source": "codex",
            },
        ),
    )


def log_build_stage_event(
    db: Database,
    task_id: str,
    *,
    stage: str,
    phase: str,
    body: str,
    detail: str = "",
) -> None:
    db.log_event(
        task_id,
        actor="system",
        event_type=f"build_stage_{phase}",
        message_text=body,
        payload={
            "stage": stage,
            "phase": phase,
            "detail": detail,
        },
    )


def parse_event_payload(row: dict[str, Any]) -> dict[str, Any]:
    raw_payload = row.get("payload_json")
    if not raw_payload:
        return {}
    try:
        parsed = json.loads(str(raw_payload))
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def task_event_to_timeline_event(row: dict[str, Any]) -> Optional[dict[str, Any]]:
    event_type = str(row.get("event_type") or "")
    if (
        event_type in {"ui_editor_draft_created", "ui_editor_draft_saved", "agent_raw_output"}
        or event_type.startswith("app_llm_")
    ):
        return None
    actor = str(row.get("actor") or "")
    message_text = sanitize_user_visible_text(str(row.get("message_text") or ""))
    payload = parse_event_payload(row)
    created_at = str(row.get("created_at") or "")
    event_id = str(row.get("event_id") or "")

    kind = "log"
    title = "로그"
    body = message_text
    detail = ""

    if event_type == "user_message":
        kind = "user"
        title = "나"
        if "display_prompt" in payload:
            body = sanitize_user_visible_text(str(payload.get("display_prompt") or ""))
        else:
            body = message_text or sanitize_user_visible_text(str(payload.get("raw_prompt") or ""))
    elif event_type == "assistant_message":
        render_mode = str(payload.get("render_mode") or "")
        confirmation_action = str(payload.get("confirmation_action") or "")
        prepared_prompt = sanitize_user_visible_text(str(payload.get("prepared_prompt") or ""))
        kind = (
            "confirmation"
            if confirmation_action and render_mode in {"prompt_review_bubble", "confirmation_bubble"}
            else "assistant"
        )
        title = "AI"
        body = prepared_prompt if confirmation_action == "submit_initial_prompt" and prepared_prompt else message_text
    elif event_type == "task_branched":
        kind = "assistant"
        title = "AI"
        body = message_text or "선택한 버전에서 새 Task를 만들었어요. 앱을 준비하고 있어요."
    elif event_type in {"task_status", "task_succeeded", "task_failed", "task_error", "task_timeout", "task_cancelled"}:
        kind = "status"
        title = "상태"
        body = sanitize_user_visible_text(
            str(payload.get("message") or payload.get("status") or message_text or "상태가 바뀌었습니다.")
        )
        detail = sanitize_user_visible_text(str(payload.get("status") or ""))
    elif event_type.startswith("build_stage_"):
        kind = "log"
        title = "빌드"
        stage = sanitize_user_visible_text(str(payload.get("stage") or ""))
        phase = sanitize_user_visible_text(str(payload.get("phase") or ""))
        detail = sanitize_user_visible_text(str(payload.get("detail") or ""))
        body = message_text or "빌드 단계가 진행 중입니다."
        if stage and phase:
            detail = "\n".join(part for part in [f"단계: {stage}", f"상태: {phase}", detail] if part).strip()
    elif event_type == "user_interaction":
        kind = "status"
        title = "상호작용"
        body = message_text or "사용자 확인이 반영되었습니다."
        detail = sanitize_user_visible_text(str(payload.get("interaction") or ""))
    elif event_type == "runtime_error_detected":
        kind = "log"
        title = "오류"
        body = message_text or "런타임 오류가 감지되었습니다."
        detail = sanitize_user_visible_text(str(payload.get("stack_trace") or payload.get("summary") or ""))
    elif event_type in {"package_name_selected", "package_name_confirmed", "package_name_recorded"}:
        kind = "log"
        title = "메타데이터"
        app_name = sanitize_user_visible_text(str(payload.get("app_name") or ""))
        package_name = sanitize_user_visible_text(str(payload.get("package_name") or message_text))
        body = app_name or "앱 메타데이터가 확정되었습니다."
        detail = package_name
    elif event_type == "token_usage_recorded":
        kind = "log"
        title = "토큰"
        total_tokens = payload.get("total_tokens")
        body = f"토큰 사용량이 기록되었습니다. 총 {total_tokens}토큰" if total_tokens is not None else "토큰 사용량이 기록되었습니다."
        detail = sanitize_user_visible_text(
            "\n".join(
                filter(
                    None,
                    [
                        f"입력: {payload.get('input_tokens')}" if payload.get("input_tokens") is not None else "",
                        f"캐시 입력: {payload.get('cached_input_tokens')}" if payload.get("cached_input_tokens") is not None else "",
                        f"출력: {payload.get('output_tokens')}" if payload.get("output_tokens") is not None else "",
                        f"사고 출력: {payload.get('reasoning_output_tokens')}" if payload.get("reasoning_output_tokens") is not None else "",
                    ],
                )
            )
        )
    else:
        kind = "log" if actor == "system" else "assistant"
        title = "로그" if kind == "log" else "AI"
        body = message_text or sanitize_user_visible_text(str(payload.get("message") or ""))

    body = sanitize_user_visible_text(body).strip()
    detail = sanitize_user_visible_text(detail).strip()
    try:
        attachment_count = int(payload.get("attachment_count") or 0)
    except (TypeError, ValueError):
        attachment_count = 0
    has_user_attachments = event_type == "user_message" and (
        attachment_count > 0 or bool(payload.get("attachments"))
    )
    if not body and not has_user_attachments:
        return None
    event = {
        "event_id": event_id,
        "event_sequence": row.get("event_sequence"),
        "created_at": created_at,
        "kind": kind,
        "title": title,
        "body": body,
        "detail": detail,
        "event_type": event_type,
    }
    for key in ("apk_url", "apk_path", "app_name", "package_name"):
        value = sanitize_user_visible_text(str(payload.get(key) or ""))
        if value:
            event[key] = value
    for key in ("confirmation_action", "confirmation_payload", "prepared_prompt", "render_mode"):
        value = sanitize_user_visible_text(str(payload.get(key) or ""))
        if value:
            event[key] = value
    if event_type == "user_message" and payload.get("request_action") == "submit_initial_prompt":
        submitted_prompt = sanitize_user_visible_text(str(payload.get("final_generation_prompt") or ""))
        if submitted_prompt:
            event["submitted_prompt"] = submitted_prompt
    if payload.get("apk_size_bytes") is not None:
        event["apk_size_bytes"] = str(payload.get("apk_size_bytes"))
    return event


def build_task_timeline_page(
    db: Database,
    task_id: str,
    *,
    limit: int = 120,
    after_event_id: Optional[str] = None,
) -> tuple[list[dict[str, Any]], str]:
    source_limit = limit * 3 if limit > 0 else None
    rows = db.list_events(task_id, limit=source_limit, after_event_id=after_event_id)
    if not rows:
        return [], after_event_id or ""
    attachments_by_event_id: dict[str, list[dict[str, Any]]] = {}
    for attachment in db.list_task_attachments(task_id):
        event_id = str(attachment.get("event_id") or "").strip()
        if not event_id or str(attachment.get("status") or "") != "saved":
            continue
        attachments_by_event_id.setdefault(event_id, []).append(
            {
                "attachment_id": str(attachment.get("attachment_id") or ""),
                "kind": str(attachment.get("kind") or ""),
                "name": str(attachment.get("original_name") or ""),
                "mime_type": str(attachment.get("mime_type") or ""),
                "size_bytes": int(attachment.get("size_bytes") or 0),
            }
        )

    timeline: list[dict[str, Any]] = []
    cursor = after_event_id or ""
    for row in rows:
        cursor = str(row.get("event_id") or cursor)
        event = task_event_to_timeline_event(row)
        if event:
            event_id = str(row.get("event_id") or "").strip()
            event_attachments = attachments_by_event_id.get(event_id, [])
            if event_attachments:
                event["attachments"] = event_attachments
            timeline.append(event)
            if after_event_id and limit > 0 and len(timeline) >= limit:
                break
    # Initial requests show the recent window. Delta requests consume its first
    # page, and never acknowledge records that were not read into this response.
    return (timeline[-limit:] if limit > 0 else timeline), cursor


def build_task_timeline_events(
    db: Database,
    task_id: str,
    *,
    limit: int = 120,
    after_event_id: Optional[str] = None,
) -> list[dict[str, Any]]:
    return build_task_timeline_page(db, task_id, limit=limit, after_event_id=after_event_id)[0]


def derive_current_build_stage(task: dict[str, Any], timeline_events: list[dict[str, Any]]) -> tuple[str, str]:
    status = str(task.get("status") or "")
    message = sanitize_user_visible_text(str(task.get("message") or ""))
    if status == "Running":
        return message or "빌드 진행 중", ""
    if status == "Queued":
        return "작업 대기 중", message or status_display_text(status, message)
    if status == "Pending Decision":
        return "명세 확인 중", message or status_display_text(status, message)
    return "", ""


def write_result_json(result_path: Path, payload: dict[str, Any]) -> None:
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def infer_project_app_name(project_root: Path) -> str:
    return native_android_project_builder.infer_app_name(project_root) or "Generated App"


def infer_project_package_name(project_root: Path) -> str:
    return (
        native_android_project_builder.infer_application_id(project_root)
        or "com.example.generatedapp"
    )


def project_looks_like_placeholder_app(project_root: Path) -> bool:
    return native_android_project_builder.looks_like_placeholder(project_root)


def make_error_result(task_id: str, message: str, build_log_path: str = "logs/build.log") -> dict[str, Any]:
    return {
        "status": "failed",
        "task_id": task_id,
        "error_stage": "unknown",
        "message": message,
        "build_log_path": build_log_path,
    }


def parse_codex_usage_from_jsonl(path: Path) -> Optional[CodexUsage]:
    if not path.exists() or not path.is_file():
        return None

    latest_usage: Optional[CodexUsage] = None
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, dict):
            continue

        usage_container: Optional[dict[str, Any]] = None
        if payload.get("type") == "event_msg":
            event_payload = payload.get("payload")
            if isinstance(event_payload, dict) and event_payload.get("type") == "token_count":
                info = event_payload.get("info")
                if isinstance(info, dict):
                    usage_container = info.get("total_token_usage") or info.get("last_token_usage")
        elif payload.get("type") == "token_count":
            info = payload.get("info")
            if isinstance(info, dict):
                usage_container = info.get("total_token_usage") or info.get("last_token_usage")
        elif isinstance(payload.get("usage"), dict):
            usage_container = payload.get("usage")
        elif isinstance(payload.get("response"), dict) and isinstance(payload.get("response", {}).get("usage"), dict):
            usage_container = payload.get("response", {}).get("usage")
        elif isinstance(payload.get("payload"), dict) and isinstance(payload.get("payload", {}).get("usage"), dict):
            usage_container = payload.get("payload", {}).get("usage")
        elif isinstance(payload.get("item"), dict) and isinstance(payload.get("item", {}).get("usage"), dict):
            usage_container = payload.get("item", {}).get("usage")

        if not isinstance(usage_container, dict):
            continue

        normalized_usage = parse_response_usage_payload({"usage": usage_container})
        if all(normalized_usage.get(field) is None for field in (
            "input_tokens",
            "cached_input_tokens",
            "output_tokens",
            "reasoning_output_tokens",
            "total_tokens",
        )):
            continue

        latest_usage = CodexUsage(
            input_tokens=int(normalized_usage.get("input_tokens") or 0),
            cached_input_tokens=int(normalized_usage.get("cached_input_tokens") or 0),
            output_tokens=int(normalized_usage.get("output_tokens") or 0),
            reasoning_output_tokens=int(normalized_usage.get("reasoning_output_tokens") or 0),
            total_tokens=int(normalized_usage.get("total_tokens") or 0),
        )
    return latest_usage


def utc_day_start_iso(now_value: Optional[datetime] = None) -> str:
    current = now_value or datetime.now(timezone.utc)
    return current.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()


def build_app_runtime_instructions(config: dict[str, Any], request: AppLlmRuntimeRequest) -> str:
    base_prompt = str(config.get("system_prompt") or "").strip()
    package_name = request.package_name.strip()
    package_clause = f"이 응답은 Android 앱 패키지 `{package_name}`용 기능입니다."
    if base_prompt:
        return f"{base_prompt}\n\n{package_clause}"
    return (
        "사용자가 보낸 텍스트와 이미지를 바탕으로 실용적이고 구체적인 조언을 한국어로 제공하세요. "
        "추측은 줄이고, 관찰 가능한 내용과 실행 가능한 제안을 우선하세요.\n\n"
        f"{package_clause}"
    )


def invoke_app_runtime_model(config: dict[str, Any], request: AppLlmRuntimeRequest) -> dict[str, Any]:
    provider = str(config.get("provider") or "openai").strip().lower()
    if provider != "openai":
        raise ValueError("unsupported provider")

    api_key = str(config.get("api_key") or "").strip()
    if not api_key:
        raise ValueError("missing api key")

    base_url = str(config.get("base_url") or "https://api.openai.com/v1/responses").strip() or "https://api.openai.com/v1/responses"
    content_items: list[dict[str, Any]] = []
    user_parts = [request.user_message.strip()]
    if request.context and request.context.strip():
        user_parts.append(f"추가 맥락: {request.context.strip()}")
    content_items.append(
        {
            "type": "input_text",
            "text": "\n\n".join(part for part in user_parts if part),
        }
    )
    if request.image_base64 and request.image_base64.strip():
        mime_type = (request.image_mime_type or "image/jpeg").strip() or "image/jpeg"
        image_data = request.image_base64.strip()
        if not image_data.startswith("data:"):
            image_data = f"data:{mime_type};base64,{image_data}"
        content_items.append({"type": "input_image", "image_url": image_data})

    payload = {
        "model": str(config.get("model") or DEFAULT_APP_RUNTIME_MODEL),
        **responses_model_parameters(
            str(config.get("model") or DEFAULT_APP_RUNTIME_MODEL),
            reasoning_effort=str(config.get("reasoning_effort") or "low"),
            temperature=float(config["temperature"]) if config.get("temperature") is not None else 0.4,
        ),
        "instructions": build_app_runtime_instructions(config, request),
        "input": [
            {
                "role": "user",
                "content": content_items,
            }
        ],
    }
    # Keep per-call output uncapped. The daily token quota remains enforced after
    # the response, but adding max_output_tokens can truncate structured JSON.

    with httpx.Client(timeout=httpx.Timeout(timeout=60.0, connect=10.0)) as client:
        response = client.post(
            base_url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()
        response_payload = response.json()

    output_text = extract_response_output_text(response_payload)
    usage_payload = response_payload.get("usage") if isinstance(response_payload.get("usage"), dict) else {}
    return {
        "message": output_text,
        "usage": {
            "input_tokens": int(usage_payload.get("input_tokens") or 0),
            "output_tokens": int(usage_payload.get("output_tokens") or 0),
            "total_tokens": int(usage_payload.get("total_tokens") or 0),
        },
        "raw_response": response_payload,
    }


class CodexTaskRunner:
    def __init__(self, settings: Settings, db: Database) -> None:
        self.settings = settings
        self.db = db
        self.queue: queue.Queue[Optional[str]] = queue.Queue()
        self.stop_event = threading.Event()
        self.threads: list[threading.Thread] = []
        self.active_processes: dict[int, subprocess.Popen] = {}
        self.active_task_processes: dict[str, subprocess.Popen] = {}
        self.process_lock = threading.Lock()
        self.generation_request_locks: dict[str, threading.Lock] = {}
        self.sideload_build_lock = threading.Lock()
        self.verified_build_artifacts: dict[str, tuple[str, int, int]] = {}

    def start(self) -> None:
        if self.threads:
            return
        for index in range(self.settings.max_concurrent_codex_runs):
            thread = threading.Thread(
                target=self.worker_loop,
                name=f"codex-task-runner-{index}",
                daemon=True,
            )
            thread.start()
            self.threads.append(thread)

    def stop(self) -> None:
        self.stop_event.set()
        self.terminate_active_processes()
        for _ in self.threads:
            self.queue.put(None)
        for thread in self.threads:
            thread.join(timeout=5)
        self.threads.clear()

    def register_process(self, process: subprocess.Popen, task_id: Optional[str] = None) -> None:
        with self.process_lock:
            self.active_processes[id(process)] = process
            if task_id:
                self.active_task_processes[task_id] = process

    def generation_request_lock(self, task_id: str) -> threading.Lock:
        with self.process_lock:
            return self.generation_request_locks.setdefault(task_id, threading.Lock())

    def unregister_process(self, process: subprocess.Popen) -> None:
        with self.process_lock:
            self.active_processes.pop(id(process), None)
            for task_id, active_process in list(self.active_task_processes.items()):
                if active_process is process:
                    self.active_task_processes.pop(task_id, None)

    def terminate_process(self, process: subprocess.Popen) -> None:
        if process.poll() is not None:
            self.unregister_process(process)
            return
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGTERM)
        except ProcessLookupError:
            self.unregister_process(process)
            return
        except Exception:
            try:
                process.terminate()
            except ProcessLookupError:
                self.unregister_process(process)
                return
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(process.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
            except Exception:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            process.wait()
        finally:
            self.unregister_process(process)

    def terminate_active_processes(self) -> None:
        with self.process_lock:
            processes = list(self.active_processes.values())
        for process in processes:
            self.terminate_process(process)

    def terminate_task_process(self, task_id: str) -> None:
        with self.process_lock:
            process = self.active_task_processes.get(task_id)
        if process is not None:
            self.terminate_process(process)

    def is_task_cancelled(self, task_id: str) -> bool:
        task = self.db.get_task(task_id)
        return str(task.get("status") or "").strip().lower() in {"cancelled", "canceled"} if task else False

    def cancel_task(self, task_id: str) -> dict[str, Any]:
        task = self.db.get_task(task_id)
        if not task:
            raise KeyError("task not found")
        status = str(task.get("status") or "")
        if not is_cancellable_task_status(status):
            return task
        task_state = load_task_state_payload(task)
        did_cancel = self.db.update_task_if_status(
            task_id,
            {"pending decision", "reviewing", "queued", "running"},
            status="Cancelled",
            message="앱 생성을 중단했어요.",
        )
        if not did_cancel:
            return self.db.get_task(task_id) or task
        for draft_id in ui_editor_draft_ids_from_task_state(task_state):
            self.db.transition_ui_editor_draft(
                draft_id,
                expected_status="submitting",
                status="cancelled",
            )
        updated_task = self.db.get_task(task_id) or task
        log_task_status_event(self.db, updated_task, event_type="task_cancelled")
        log_build_stage_event(
            self.db,
            task_id,
            stage="앱 생성 작업",
            phase="cancelled",
            body="사용자가 앱 생성을 중단했어요.",
        )
        self.terminate_task_process(task_id)
        return updated_task

    def enqueue(self, task_id: str) -> None:
        self.queue.put(task_id)

    def prepare_branched_task_workspace(
        self,
        task: dict[str, Any],
        task_state: dict[str, Any],
    ) -> dict[str, Any]:
        task_id = str(task["task_id"])
        branch_origin = task_state.get("branch_origin")
        if not isinstance(branch_origin, dict):
            raise RuntimeError("분기 원본 정보가 없습니다.")

        source_task_id = normalize_whitespace(str(branch_origin.get("source_task_id") or ""))
        source_revision_label = normalize_whitespace(str(branch_origin.get("source_revision_label") or ""))
        if not source_task_id or not re.fullmatch(r"rev_\d{4}", source_revision_label):
            raise RuntimeError("분기 원본 버전 정보가 올바르지 않습니다.")

        source_task = self.db.get_task(source_task_id)
        if not source_task:
            raise RuntimeError("분기 원본 Task를 찾을 수 없습니다.")
        snapshot = self.db.get_project_snapshot(source_task_id, source_revision_label)
        if snapshot is None:
            current_project_value = normalize_whitespace(str(source_task.get("project_path") or ""))
            if current_project_value and current_revision_label(Path(current_project_value)) == source_revision_label:
                snapshot = {
                    "task_id": source_task_id,
                    "revision_label": source_revision_label,
                    "workspace_path": source_task.get("workspace_path"),
                    "project_path": current_project_value,
                }
            else:
                raise RuntimeError("분기 원본 버전을 찾을 수 없습니다.")

        source_workspace_path = Path(str(snapshot.get("workspace_path") or "")).resolve()
        source_project_path = Path(str(snapshot.get("project_path") or "")).resolve()
        if (
            not source_workspace_path.exists()
            or not source_workspace_path.is_dir()
            or not source_project_path.exists()
            or not source_project_path.is_dir()
            or not ensure_within_root(source_project_path, source_workspace_path)
        ):
            raise RuntimeError("분기 원본 버전의 파일을 사용할 수 없습니다.")

        log_build_stage_event(
            self.db,
            task_id,
            stage="분기 workspace 복사",
            phase="started",
            body="선택한 버전을 새 Task로 복사하고 있어요.",
        )
        workspace_path, project_path, replaced_file_count = create_branched_task_workspace(
            self.settings,
            task,
            source_project_path,
            source_task_id=source_task_id,
        )
        branch_origin["replaced_task_id_file_count"] = replaced_file_count
        task_state["branch_origin"] = branch_origin
        workspace_update = {
            "workspace_path": str(workspace_path),
            "project_path": str(project_path),
            "codex_result_json": json.dumps(task_state, ensure_ascii=False),
        }
        if not self.is_task_cancelled(task_id):
            workspace_update["message"] = "선택한 버전을 복사했어요. APK를 준비하고 있어요."
        self.db.update_task(task_id, **workspace_update)
        self.db.record_project_snapshot(
            task_id=task_id,
            revision_label="rev_0001",
            source="branched_revision",
            workspace_path=str(workspace_path),
            project_path=str(project_path),
            request_summary="선택한 버전에서 새 Task로 분기",
        )
        self.db.log_event(
            task_id,
            actor="system",
            event_type="branch_workspace_ready",
            message_text="분기된 workspace 복사가 완료되었어요.",
            payload={
                **branch_origin,
                "workspace_path": str(workspace_path),
                "project_path": str(project_path),
            },
        )
        if self.is_task_cancelled(task_id):
            return self.db.get_task(task_id) or {
                **task,
                "workspace_path": str(workspace_path),
                "project_path": str(project_path),
                "codex_result_json": json.dumps(task_state, ensure_ascii=False),
            }
        log_build_stage_event(
            self.db,
            task_id,
            stage="분기 workspace 복사",
            phase="succeeded",
            body="선택한 버전을 새 Task로 복사했어요.",
        )
        return self.db.get_task(task_id) or {
            **task,
            "workspace_path": str(workspace_path),
            "project_path": str(project_path),
            "codex_result_json": json.dumps(task_state, ensure_ascii=False),
        }

    def enforce_task_project_identity(self, task_id: str) -> bool:
        task = self.db.get_task(task_id)
        if not task:
            return False
        project_path_value = normalize_whitespace(str(task.get("project_path") or ""))
        app_name = current_task_app_name(task)
        package_name = current_task_package_name(task)
        if not project_path_value or not app_name or not package_name:
            return False
        project_path = Path(project_path_value).resolve()
        if not project_path.exists() or not project_path.is_dir():
            return False

        changed = apply_project_defaults(project_path, task_id, app_name, package_name)
        if ensure_project_revision_version(project_path):
            changed = True
        if changed:
            self.db.log_event(
                task_id,
                actor="system",
                event_type="project_identity_enforced",
                message_text="앱 식별 정보를 Task 기준으로 복원했어요.",
                payload={
                    "app_name": app_name,
                    "package_name": package_name,
                    "project_path": str(project_path),
                },
            )
        return changed

    def worker_loop(self) -> None:
        while not self.stop_event.is_set():
            task_id = self.queue.get()
            if task_id is None:
                self.queue.task_done()
                break
            try:
                self.process_task(task_id)
            except Exception as exc:
                if self.is_task_cancelled(task_id):
                    continue
                self.db.update_task(
                    task_id,
                    status="Error",
                    message=f"서버 내부 오류: {exc}",
                )
                task = self.db.get_task(task_id)
                if task:
                    log_task_status_event(self.db, task, event_type="task_error")
            finally:
                self.queue.task_done()

    def process_task(self, task_id: str) -> None:
        task = self.db.get_task(task_id)
        if not task:
            return
        if self.is_task_cancelled(task_id):
            return

        task_state = load_task_state_payload(task)
        is_branch_rebuild = task_state.get("task_operation") == "branch_rebuild"
        is_ui_editor_revision = task_state.get("task_operation") == "ui_editor_revision"
        did_start = self.db.update_task_if_status(
            task_id,
            {"queued"},
            status="Running",
            message=(
                "선택한 버전을 복사하고 APK를 준비하고 있어요."
                if is_branch_rebuild
                else "UI 편집 내용을 새 버전에 반영하고 있어요."
                if is_ui_editor_revision
                else "앱 생성 작업을 진행하고 있습니다."
            ),
        )
        if not did_start:
            return
        updated_task = self.db.get_task(task_id)
        if updated_task:
            log_task_status_event(self.db, updated_task)

        if is_branch_rebuild and (not task.get("workspace_path") or not task.get("project_path")):
            task = self.prepare_branched_task_workspace(task, task_state)
            if self.is_task_cancelled(task_id):
                return

        workspace_path_value = normalize_whitespace(str(task.get("workspace_path") or ""))
        if not workspace_path_value:
            raise RuntimeError("작업 workspace가 준비되지 않았습니다.")
        workspace_path = Path(workspace_path_value).resolve()
        result_path = workspace_path / ".codex_result" / "task_result.json"
        stdout_path = workspace_path / "logs" / "codex_stdout.log"
        stderr_path = workspace_path / "logs" / "codex_stderr.log"
        (workspace_path / "AGENTS.md").write_text(
            render_task_agents_md(task_id),
            encoding="utf-8",
        )
        clear_previous_run_artifacts(workspace_path)

        if is_branch_rebuild:
            log_build_stage_event(
                self.db,
                task_id,
                stage="분기 앱 준비",
                phase="started",
                body="선택한 버전의 독립 복제본을 검증하고 있어요.",
            )
            if self.settings.mock_codex:
                self.run_mock(task, workspace_path, stdout_path, stderr_path, result_path)
                if not self.is_task_cancelled(task_id):
                    self.enforce_task_project_identity(task_id)
                    self.attempt_server_side_build(task_id, workspace_path, result_path, None)
            else:
                self.attempt_server_side_build(task_id, workspace_path, result_path, None)
            self.finalize_task(task_id, workspace_path, result_path, None, False)
            return

        log_build_stage_event(
            self.db,
            task_id,
            stage="앱 설계와 코드 생성",
            phase="started",
            body="앱 설계와 코드 생성을 시작했어요.",
        )

        exit_code: Optional[int] = None
        timed_out = False
        codex_started_at = time.monotonic()

        if self.settings.mock_codex:
            exit_code, timed_out = self.run_mock(task, workspace_path, stdout_path, stderr_path, result_path)
        else:
            exit_code, timed_out = self.run_codex(task, workspace_path, stdout_path, stderr_path)
        if not self.is_task_cancelled(task_id):
            self.complete_generation_stage_and_build(
                task_id=task_id,
                workspace_path=workspace_path,
                result_path=result_path,
                exit_code=exit_code,
                timed_out=timed_out,
                started_at=codex_started_at,
            )

        self.finalize_task(task_id, workspace_path, result_path, exit_code, timed_out)

    def complete_generation_stage_and_build(
        self,
        *,
        task_id: str,
        workspace_path: Path,
        result_path: Path,
        exit_code: Optional[int],
        timed_out: bool,
        started_at: float,
    ) -> None:
        elapsed_seconds = time.monotonic() - started_at
        result_exists = result_path.exists()
        engine_issue = (
            None
            if result_exists
            else codex_engine_issue_from_logs(codex_engine_diagnostics(workspace_path), exit_code)
        )
        phase = (
            "failed"
            if timed_out or engine_issue is not None
            else "succeeded"
        )
        body = (
            "앱 설계와 코드 생성 시간이 제한을 초과했어요."
            if timed_out
            else "앱 설계와 코드 생성 단계가 완료되었어요."
            if phase == "succeeded"
            else "앱 설계와 코드 생성 단계에 실패했어요."
        )
        log_build_stage_event(
            self.db,
            task_id,
            stage="앱 설계와 코드 생성",
            phase=phase,
            body=body,
            detail=(
                f"종료 코드: {exit_code if exit_code is not None else '-'}, "
                f"소요 시간: {elapsed_seconds:.1f}초"
            ),
        )
        # All normalization belongs inside the recovery boundary, including
        # malformed/missing manifests and source files.
        identity_changed = False
        result_status = ""
        result_stage = ""
        if result_exists:
            try:
                generated_result = json.loads(result_path.read_text(encoding="utf-8"))
                result_status = normalize_whitespace(str(generated_result.get("status") or "")).lower()
                result_stage = normalize_whitespace(str(generated_result.get("error_stage") or "")).lower()
            except (json.JSONDecodeError, OSError, AttributeError):
                result_status = ""
        should_build = result_status == "success" or (
            result_status == "failed" and not timed_out and engine_issue is None
            and result_stage in {"identity", "ui_catalog", "lint", "build", "artifact"}
        ) or (
            result_exists and not result_status and not timed_out and engine_issue is None
        ) or (
            not result_exists
            and should_attempt_server_side_build(
                result_exists=False,
                identity_changed=identity_changed,
                timed_out=timed_out,
                engine_issue=engine_issue,
            )
        )
        if should_build:
            self.attempt_server_side_build(task_id, workspace_path, result_path, exit_code)

    def run_codex(
        self,
        task: dict[str, Any],
        workspace_path: Path,
        stdout_path: Path,
        stderr_path: Path,
        *,
        prompt_override: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> tuple[Optional[int], bool]:
        task_id = str(task["task_id"])
        if self.is_task_cancelled(task_id):
            return None, False
        prompt = prompt_override if prompt_override is not None else (workspace_path / "prompt.md").read_text(encoding="utf-8")
        project_path = Path(str(task.get("project_path") or workspace_path / "project"))
        prompt_placeholder = "__CODEX_PROMPT_PLACEHOLDER_6F4A1F45__"
        try:
            command_text = self.settings.codex_command.format(
                prompt=prompt_placeholder,
                task_id=task["task_id"],
                workspace=str(workspace_path),
                project=str(project_path),
                build_cache=str(self.settings.build_cache_root),
            )
        except KeyError as exc:
            raise RuntimeError(f"CODEX_COMMAND placeholder error: {exc}") from exc

        args = shlex.split(command_text)
        args = [part.replace(prompt_placeholder, prompt) for part in args]
        env = self.build_task_env(workspace_path)
        with stdout_path.open("wb") as stdout_file, stderr_path.open("wb") as stderr_file:
            process = subprocess.Popen(
                args,
                cwd=workspace_path,
                env=env,
                stdout=stdout_file,
                stderr=stderr_file,
                start_new_session=True,
            )
            self.register_process(process, task_id=task_id)
            if self.is_task_cancelled(task_id):
                self.terminate_task_process(task_id)
                return process.returncode, False
            try:
                return self.wait_for_process(process, timeout_seconds), False
            except subprocess.TimeoutExpired:
                self.terminate_process(process)
                return process.returncode, True
            finally:
                self.unregister_process(process)

    def wait_for_process(self, process: subprocess.Popen[Any], timeout_seconds: Optional[float] = None) -> int:
        if timeout_seconds is None:
            timeout_seconds = self.settings.codex_timeout_seconds
        if timeout_seconds is None:
            return process.wait()
        return process.wait(timeout=timeout_seconds)

    def build_task_env(
        self,
        workspace_path: Path,
        *,
        include_signing: bool = False,
        include_client_integrations: bool = False,
        task_id: str = "",
    ) -> dict[str, str]:
        tool_cache_root = self.settings.build_cache_root if self.settings.shared_build_cache_enabled else workspace_path / ".tooling"
        gradle_home_path = tool_cache_root / "gradle"
        temp_path = workspace_path / ".tooling" / "tmp"
        gradle_home_path.mkdir(parents=True, exist_ok=True)
        temp_path.mkdir(parents=True, exist_ok=True)
        env = build_subprocess_environment()
        env["GRADLE_USER_HOME"] = str(gradle_home_path)
        env["TMPDIR"] = str(temp_path)
        env["CI"] = "1"
        signing_values = {
            "GENERATED_APP_KEYSTORE_PATH": self.settings.generated_app_keystore_path,
            "GENERATED_APP_KEYSTORE_PASSWORD": self.settings.generated_app_keystore_password,
            "GENERATED_APP_KEY_ALIAS": self.settings.generated_app_key_alias,
            "GENERATED_APP_KEY_PASSWORD": self.settings.generated_app_key_password,
        }
        if include_signing:
            for key, value in signing_values.items():
                if value:
                    env[key] = value
        if include_client_integrations and task_id:
            task = self.db.get_task(task_id) or {}
            env.update(
                client_build_environment_for_requirements(
                    current_task_prebuild_requirements(task),
                    environment=merged_task_integration_environment(self.db, task_id),
                )
            )
        return env

    def require_release_signing(self) -> None:
        signing_values = {
            "GENERATED_APP_KEYSTORE_PATH": self.settings.generated_app_keystore_path,
            "GENERATED_APP_KEYSTORE_PASSWORD": self.settings.generated_app_keystore_password,
            "GENERATED_APP_KEY_ALIAS": self.settings.generated_app_key_alias,
            "GENERATED_APP_KEY_PASSWORD": self.settings.generated_app_key_password,
        }
        missing = [key for key, value in signing_values.items() if not value]
        if missing:
            raise RuntimeError(
                "생성 앱 release 서명 설정이 없습니다: " + ", ".join(missing)
            )
        keystore_path = Path(self.settings.generated_app_keystore_path).expanduser()
        if not keystore_path.is_file():
            raise RuntimeError(f"생성 앱 release keystore를 찾을 수 없습니다: {keystore_path}")

    def run_logged_command(
        self,
        args: list[str],
        *,
        cwd: Path,
        env: dict[str, str],
        log_path: Path,
        task_id: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> tuple[int, bool, float]:
        if task_id and self.is_task_cancelled(task_id):
            return 1, False, 0.0
        log_path.parent.mkdir(parents=True, exist_ok=True)
        command_text = " ".join(shlex.quote(part) for part in args)
        started_at = time.monotonic()
        with log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(f"\n\n$ {command_text}\n")
            log_file.flush()
            process = subprocess.Popen(
                args,
                cwd=cwd,
                env=env,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
            )
            self.register_process(process, task_id=task_id)
            if task_id and self.is_task_cancelled(task_id):
                self.terminate_task_process(task_id)
                elapsed = time.monotonic() - started_at
                log_file.write(f"\n[server] command cancelled after {elapsed:.1f}s\n")
                log_file.flush()
                return process.returncode or 1, False, elapsed
            try:
                exit_code = self.wait_for_process(process, timeout_seconds)
                elapsed = time.monotonic() - started_at
                log_file.write(f"\n[server] command finished exit_code={exit_code} duration={elapsed:.1f}s\n")
                log_file.flush()
                return exit_code, False, elapsed
            except subprocess.TimeoutExpired:
                self.terminate_process(process)
                elapsed = time.monotonic() - started_at
                log_file.write(f"\n[server] command timed out after {elapsed:.1f}s\n")
                log_file.flush()
                return process.returncode or 1, True, elapsed
            finally:
                self.unregister_process(process)

    def optimized_download_apk_candidates(self, project_path: Path, current_apk_path: Path) -> list[Path]:
        candidates = [
            current_apk_path,
            project_path / native_android_project_builder.expected_apk_relative,
        ]

        seen: set[Path] = set()
        ordered: list[Path] = []
        for candidate in candidates:
            resolved = candidate.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            ordered.append(resolved)
        return ordered

    def find_existing_optimized_download_apk(
        self,
        workspace_path: Path,
        project_path: Path,
        current_apk_path: Path,
    ) -> Optional[Path]:
        for candidate in self.optimized_download_apk_candidates(project_path, current_apk_path):
            if "release" not in candidate.name.lower():
                continue
            if ensure_within_root(candidate, workspace_path) and candidate.exists() and candidate.stat().st_size > 0:
                return candidate
        return None

    def ensure_download_apk(
        self,
        task_id: str,
        workspace_path: Path,
        project_path: Path,
        current_apk_path: Path,
    ) -> Path:
        runtime_changed = bool(
            restore_project_runtime_contracts(project_path, self.settings.base_project_path)
        )
        catalog_report = ensure_project_ui_catalog(project_path)
        version_changed = ensure_project_revision_version(project_path)
        project_changed = runtime_changed or bool(catalog_report.get("repaired")) or version_changed
        verified = self.verified_build_artifacts.pop(task_id, None)
        if not project_changed and verified is not None and current_apk_path.is_file() and has_valid_startup_stamp(project_path, current_apk_path):
            stat = current_apk_path.stat()
            if verified == (str(current_apk_path.resolve()), stat.st_mtime_ns, stat.st_size):
                return current_apk_path
        task = self.db.get_task(task_id) or {}
        integration_env = client_build_environment_for_requirements(
            current_task_prebuild_requirements(task),
            environment=merged_task_integration_environment(self.db, task_id),
        )
        env = self.build_task_env(
            workspace_path,
            include_signing=True,
            include_client_integrations=True,
            task_id=task_id,
        )
        existing_optimized_apk = (
            None
            if integration_env
            else self.find_existing_optimized_download_apk(
                workspace_path,
                project_path,
                current_apk_path,
            )
        )
        if existing_optimized_apk is not None and not project_changed and has_valid_startup_stamp(project_path, existing_optimized_apk):
            try:
                validate_built_apk_install_contract(
                    project_path,
                    existing_optimized_apk,
                    current_task_package_name(task),
                    env=env,
                )
                return existing_optimized_apk
            except RuntimeError:
                pass

        build_log_path = workspace_path / "logs" / "build.log"
        self.require_release_signing()
        status_message = "서명된 다운로드용 APK를 준비하고 있어요."
        did_update = self.db.update_task_if_status(
            task_id,
            {"running"},
            status="Running",
            message=status_message,
        )
        if not did_update:
            raise RuntimeError("앱 생성이 중단되었습니다.")
        running_task = self.db.get_task(task_id)
        if running_task:
            log_task_status_event(self.db, running_task, event_type="build_stage_release_prepare")
        log_build_stage_event(
            self.db,
            task_id,
            stage="다운로드용 APK 빌드",
            phase="started",
            body=status_message,
            detail="Android release APK를 생성하고 서명합니다.",
        )
        elapsed_seconds = 0.0
        startup_hash = ""
        for step in native_android_project_builder.build_steps(project_path):
            if step.key == "startup":
                startup_hash = startup_source_fingerprint(project_path)
                startup_started_ns = time.time_ns()
            exit_code, timed_out, duration = self.run_logged_command(
                list(step.command), cwd=project_path, env=env,
                log_path=build_log_path, task_id=task_id,
                timeout_seconds=600 if step.key == "startup" else None,
            )
            elapsed_seconds += duration
            if timed_out or exit_code != 0 or self.is_task_cancelled(task_id):
                break
            if step.key == "startup":
                validate_startup_test_report(project_path, not_before_ns=startup_started_ns)
        if self.is_task_cancelled(task_id):
            raise RuntimeError("앱 생성이 중단되었습니다.")

        optimized_apk = native_android_project_builder.resolve_apk(project_path)
        if not timed_out and exit_code == 0 and optimized_apk is not None:
            task = self.db.get_task(task_id) or {}
            validate_built_apk_install_contract(
                project_path,
                optimized_apk,
                current_task_package_name(task),
                env=env,
            )
            write_startup_stamp(project_path, optimized_apk, expected_source_hash=startup_hash)
            size_mb = optimized_apk.stat().st_size / (1024 * 1024)
            log_build_stage_event(
                self.db,
                task_id,
                stage="다운로드용 APK 빌드",
                phase="succeeded",
                body="서명된 다운로드용 APK를 준비했어요.",
                detail=f"{optimized_apk.name}, {size_mb:.1f}MB, 소요 시간: {elapsed_seconds:.1f}초",
            )
            return optimized_apk

        reason = "시간 제한 초과" if timed_out else f"종료 코드: {exit_code}"
        log_build_stage_event(
            self.db,
            task_id,
            stage="다운로드용 APK 빌드",
            phase="failed",
            body="서명된 다운로드용 APK를 준비하지 못했어요.",
            detail=f"{reason}, 소요 시간: {elapsed_seconds:.1f}초",
        )
        raise RuntimeError(f"다운로드용 APK 빌드에 실패했습니다. {reason}")

    def prepare_saved_revision_apk(
        self,
        task: dict[str, Any],
        workspace_path: Path,
        project_path: Path,
        on_progress: Optional[Callable[[str], None]] = None,
    ) -> Path:
        report_progress = on_progress or (lambda stage: None)
        expected_package_name = current_task_package_name(task)
        app_name = current_task_app_name(task)
        if not expected_package_name or not app_name:
            raise RuntimeError("Task 앱 식별 정보가 없습니다.")

        report_progress("queued")
        with self.sideload_build_lock:
            report_progress("checking")
            runtime_changed = bool(
                restore_project_runtime_contracts(project_path, self.settings.base_project_path)
            )
            identity_changed = apply_project_defaults(
                project_path,
                str(task["task_id"]),
                app_name,
                expected_package_name,
            )
            identity_issues = project_android_identity_issues(
                project_path,
                expected_package_name,
                str(task["task_id"]),
            )
            if identity_issues:
                raise RuntimeError("Android 앱 식별 정보를 복원하지 못했습니다.")
            catalog_report = ensure_project_ui_catalog(project_path)
            version_changed = ensure_project_revision_version(project_path)
            project_changed = (
                runtime_changed
                or identity_changed
                or bool(catalog_report.get("repaired"))
                or version_changed
            )
            revision_integration_env = client_build_environment_for_requirements(
                current_task_prebuild_requirements(task),
                environment=merged_task_integration_environment(
                    self.db,
                    str(task["task_id"]),
                ),
            )
            existing_apk = find_revision_apk(workspace_path, project_path, task)
            if (
                existing_apk is not None
                and not project_changed
                and not revision_integration_env
                and has_valid_startup_stamp(project_path, existing_apk)
            ):
                try:
                    validate_built_apk_install_contract(
                        project_path,
                        existing_apk,
                        expected_package_name,
                        env=self.build_task_env(
                            workspace_path,
                            include_signing=True,
                            include_client_integrations=True,
                            task_id=str(task["task_id"]),
                        ),
                    )
                    return existing_apk
                except RuntimeError:
                    pass

            build_log_path = workspace_path / "logs" / "revision_download_build.log"
            self.require_release_signing()
            env = self.build_task_env(
                workspace_path,
                include_signing=True,
                include_client_integrations=True,
                task_id=str(task["task_id"]),
            )
            startup_hash = ""
            for build_step in native_android_project_builder.build_steps(project_path):
                report_progress(build_step.key)
                if build_step.key == "startup":
                    startup_hash = startup_source_fingerprint(project_path)
                    startup_started_ns = time.time_ns()
                exit_code, timed_out, _ = self.run_logged_command(
                    list(build_step.command),
                    cwd=project_path,
                    env=env,
                    log_path=build_log_path,
                    timeout_seconds=600 if build_step.key == "startup" else None,
                )
                if timed_out:
                    raise RuntimeError("과거 버전 설치용 APK 준비 시간이 초과되었습니다.")
                if exit_code != 0:
                    raise RuntimeError(
                        f"과거 버전 설치용 APK 빌드에 실패했습니다. exit code: {exit_code}"
                    )
                if build_step.key == "startup":
                    validate_startup_test_report(project_path, not_before_ns=startup_started_ns)

            prepared_apk = find_revision_apk(workspace_path, project_path, task)
            if prepared_apk is None:
                raise RuntimeError("과거 버전 설치용 APK 산출물을 찾을 수 없습니다.")
            validate_built_apk_install_contract(
                project_path,
                prepared_apk,
                expected_package_name,
                env=env,
            )
            write_startup_stamp(project_path, prepared_apk, expected_source_hash=startup_hash)
            return prepared_apk

    def recovery_followup(self, task_id: str, phase: str, message: str, **metadata: Any) -> None:
        if self.is_task_cancelled(task_id) or self.stop_event.is_set():
            return
        if not self.db.update_task_if_status(task_id, {"running"}, message=message):
            return
        # An assistant event is visible in the chat, not only in the log dialog.
        self.db.log_event(task_id, actor="assistant", event_type="build_recovery_followup",
                          message_text=message, payload={"phase": phase, **metadata})
        log_build_stage_event(self.db, task_id, stage="자동 복구",
                              phase="succeeded" if phase == "recovered" else "failed" if phase == "stopped" else "started",
                              body=message)

    def attempt_server_side_build(
        self, task_id: str, workspace_path: Path, result_path: Path,
        codex_exit_code: Optional[int],
    ) -> None:
        started = time.monotonic()
        task = self.db.get_task(task_id) or {}
        project_path = Path(str(task.get("project_path") or workspace_path / "project"))
        build_log_path = workspace_path / "logs/build.log"
        build_log_path.parent.mkdir(parents=True, exist_ok=True)
        original_result = result_path.read_bytes() if result_path.is_file() else None
        original_prompt = read_text_if_exists(workspace_path / "prompt.md", limit=None)
        controls = {path: path.read_bytes() for path in (workspace_path / "prompt.md", workspace_path / "AGENTS.md") if path.is_file()}
        recovery: dict[str, Any] = {"attempts": [], "diagnoses": [], "restored_files": [], "stop_reason": "not_needed"}
        max_attempts = self.settings.build_recovery_max_attempts
        deadline: Optional[float] = None
        seen_errors: set[str] = set()
        result: dict[str, Any] = {}
        while True:
            if self.is_task_cancelled(task_id) or self.stop_event.is_set():
                recovery["stop_reason"] = "cancelled"
                break
            if deadline is not None and time.monotonic() >= deadline:
                recovery["stop_reason"] = "time_limit"
                break
            offset = build_log_path.stat().st_size if build_log_path.exists() else 0
            context: dict[str, Any] = {"stage": "identity", "recovery": recovery}
            if original_result is not None:
                result_path.write_bytes(original_result)
            try:
                self._attempt_server_side_build_once(task_id, workspace_path, result_path, codex_exit_code,
                                                     context=context, deadline=deadline)
                result = json.loads(result_path.read_text(encoding="utf-8"))
            except (OSError, RuntimeError, ValueError, ET.ParseError) as exc:
                result = {"status": "failed", "task_id": task_id, "error_stage": context["stage"],
                          "message": f"{STAGE_NAMES.get(context['stage'], '앱 검증')} 단계를 완료하지 못했어요.",
                          "diagnostics": str(exc), "build_log_path": "logs/build.log"}
            if self.is_task_cancelled(task_id) or self.stop_event.is_set():
                recovery["stop_reason"] = "cancelled"
                break
            if result.get("status") == "success":
                for key in ("error_stage", "diagnostics", "timed_out"):
                    result.pop(key, None)
                verified_apk = context.get("verified_apk")
                if verified_apk:
                    path = Path(verified_apk)
                    stat = path.stat()
                    self.verified_build_artifacts[task_id] = (str(path.resolve()), stat.st_mtime_ns, stat.st_size)
                recovery["stop_reason"] = "recovered" if recovery["attempts"] or recovery["restored_files"] else "not_needed"
                break
            stage = str(result.get("error_stage") or context["stage"])
            with build_log_path.open("a+b") as log:
                log.seek(offset)
                output = log.read().decode("utf-8", errors="replace")
            detail = str(result["diagnostics"] if "diagnostics" in result else output)
            env = self.build_task_env(workspace_path, include_signing=True, include_client_integrations=True, task_id=task_id)
            for key, value in env.items():
                if value and re.search(r"PASSWORD|SECRET|TOKEN|API_KEY|SERVICE_KEY", key):
                    detail = detail.replace(value, "[REDACTED]")
            result["diagnostics"] = detail
            diagnostic = diagnose_build_failure(stage, detail, timed_out=bool(result.get("timed_out")))
            recovery["diagnoses"].append({"stage": stage, "category": diagnostic.category,
                                          "action": diagnostic.action, "detail": diagnostic.detail})
            self.recovery_followup(task_id, "diagnosing", f"{STAGE_NAMES.get(stage, '앱 생성')} 중 문제가 발견되어 원인을 확인하고 있어요.", stage=stage)
            if diagnostic.action == "stop":
                recovery["stop_reason"] = diagnostic.category
                break
            if self.settings.mock_codex or not max_attempts:
                recovery["stop_reason"] = "disabled"
                break
            if diagnostic.fingerprint in seen_errors:
                recovery["stop_reason"] = "unchanged_errors"
                break
            if len(recovery["attempts"]) >= max_attempts:
                recovery["stop_reason"] = "attempt_limit"
                break
            seen_errors.add(diagnostic.fingerprint)
            if deadline is None:
                deadline = time.monotonic() + self.settings.build_recovery_timeout_seconds
            attempt = len(recovery["attempts"]) + 1
            record: dict[str, Any] = {"attempt": attempt, "stage": stage, "action": diagnostic.action}
            recovery["attempts"].append(record)
            if diagnostic.action == "retry":
                self.recovery_followup(task_id, "repairing", f"일시적인 실행 오류나 설치 파일 문제를 확인했어요. 검증과 빌드를 다시 진행할게요. ({attempt}/{max_attempts})", attempt=attempt, stage=stage)
            else:
                self.recovery_followup(task_id, "repairing", f"{STAGE_NAMES.get(stage, '앱 생성')} 오류의 원인을 조사하고 자동으로 수정하고 있어요. ({attempt}/{max_attempts})", attempt=attempt, stage=stage)
                guard = LintValidationGuard.capture(project_path)
                repair_dir = workspace_path / "logs/build_recovery" / uuid.uuid4().hex
                repair_dir.mkdir(parents=True)
                stdout_path, stderr_path = repair_dir / "stdout.jsonl", repair_dir / "stderr.log"
                report_path = repair_dir / "diagnosis.json"
                prompt = render_build_repair_prompt(original_prompt, diagnostic, attempt, str(report_path.relative_to(workspace_path)))
                (repair_dir / "prompt.md").write_text(prompt, encoding="utf-8")
                record.update(stdout_path=str(stdout_path.relative_to(workspace_path)), stderr_path=str(stderr_path.relative_to(workspace_path)))
                controls_changed = False
                try:
                    repair_exit, repair_timeout = self.run_codex(self.db.get_task(task_id), workspace_path, stdout_path, stderr_path,
                        prompt_override=prompt, timeout_seconds=max(0.001, deadline - time.monotonic()))
                    record.update(exit_code=repair_exit, timed_out=repair_timeout)
                except (OSError, RuntimeError) as exc:
                    record["error"] = type(exc).__name__
                    repair_exit, repair_timeout = None, False
                finally:
                    for path, content in controls.items():
                        if not path.is_file() or path.read_bytes() != content:
                            controls_changed = True
                            path.write_bytes(content)
                    # Keep complete input/output and token usage for this attempt.
                    self.db.log_event(task_id, actor="system", event_type="build_repair_output",
                        message_text=f"자동 복구 {attempt}회 진단·수정 결과를 기록했어요.",
                        payload={**record, "prompt": prompt, "stdout": read_text_if_exists(stdout_path, limit=None),
                                 "stderr": read_text_if_exists(stderr_path, limit=None)})
                if self.is_task_cancelled(task_id) or self.stop_event.is_set():
                    recovery["stop_reason"] = "cancelled"
                    break
                if repair_timeout or time.monotonic() >= deadline:
                    recovery["stop_reason"] = "time_limit"
                    break
                if repair_exit != 0:
                    recovery["stop_reason"] = "repair_engine_failed"
                    break
                try:
                    guard.validate(project_path)
                    if controls_changed:
                        raise ValueError("자동 복구 중 원래 요청 또는 작업 지침이 변경되었어요.")
                except (OSError, ValueError) as exc:
                    recovery["stop_reason"] = "validation_guard"
                    record["guard_error"] = str(exc)
                    break
                report: dict[str, Any] = {}
                if report_path.is_file():
                    try:
                        report = json.loads(report_path.read_text(encoding="utf-8"))
                        if not isinstance(report, dict):
                            report = {}
                    except (OSError, ValueError):
                        pass
                record["diagnosis"] = report
                if report.get("outcome") in {"needs_environment", "not_repairable"}:
                    recovery["stop_reason"] = "environment" if report["outcome"] == "needs_environment" else "not_repairable"
                    break
                if diagnostic.action == "diagnose" and report.get("outcome") != "repaired":
                    recovery["stop_reason"] = "unknown"
                    break
            self.recovery_followup(task_id, "verifying", f"복구한 앱의 기본 설정부터 코드 검사, 설치 파일 생성까지 다시 확인하고 있어요. ({attempt}/{max_attempts})", attempt=attempt)
        recovery["elapsed_seconds"] = round(time.monotonic() - started, 3)
        result["build_recovery"] = recovery
        # Keep the existing field readable for older research exports/consumers.
        result["lint_recovery"] = recovery
        if recovery["stop_reason"] == "recovered":
            self.recovery_followup(task_id, "recovered", "오류를 자동으로 복구했고, 앱 코드와 설치 파일 검증을 모두 통과했어요.")
        elif result.get("status") != "success" and recovery["stop_reason"] != "cancelled":
            message = recovery_stop_message(recovery["stop_reason"], len(recovery["attempts"]))
            self.recovery_followup(task_id, "stopped", message, reason=recovery["stop_reason"])
            result["message"] = str(result.get("message") or "앱 검증을 완료하지 못했어요.") + " " + message
        self.db.log_event(task_id, actor="system", event_type="build_recovery_finished",
                          message_text="자동 복구와 재검증 결과를 기록했어요.", payload=recovery)
        write_result_json(result_path, result)

    def _attempt_server_side_build_once(
        self,
        task_id: str,
        workspace_path: Path,
        result_path: Path,
        codex_exit_code: Optional[int],
        *, context: dict[str, Any], deadline: Optional[float] = None,
    ) -> None:
        prior_result: dict[str, Any] = {}
        if result_path.is_file():
            try:
                parsed_result = json.loads(result_path.read_text(encoding="utf-8"))
                if isinstance(parsed_result, dict):
                    prior_result = parsed_result
            except (json.JSONDecodeError, OSError):
                pass
        task = self.db.get_task(task_id) or {}
        project_path = Path(str(task.get("project_path") or workspace_path / "project"))
        restored_runtime_contracts = restore_project_runtime_contracts(
            project_path,
            self.settings.base_project_path,
        )
        if restored_runtime_contracts:
            context["recovery"]["restored_files"].extend(restored_runtime_contracts)
            self.recovery_followup(task_id, "restored", "앱의 공통 설정에서 누락되거나 변경된 부분을 자동으로 복원했어요. 이어서 검증을 진행할게요.")
            self.db.log_event(
                task_id,
                actor="system",
                event_type="native_runtime_contracts_restored",
                message_text="생성 앱의 서버 연동 구성요소를 최신 버전으로 확인했습니다.",
                payload={"restored_files": list(restored_runtime_contracts)},
            )
        expected_app_name = current_task_app_name(task)
        expected_package_name = current_task_package_name(task)
        if expected_app_name and expected_package_name:
            apply_project_defaults(
                project_path,
                task_id,
                expected_app_name,
                expected_package_name,
            )
            identity_issues = project_android_identity_issues(
                project_path,
                expected_package_name,
                task_id,
            )
            if identity_issues:
                build_log_path = workspace_path / "logs" / "build.log"
                build_log_path.parent.mkdir(parents=True, exist_ok=True)
                with build_log_path.open("a", encoding="utf-8") as log:
                    log.write(
                        "[server] Android project identity validation failed.\n"
                        + "\n".join(identity_issues)
                        + "\n"
                    )
                message = (
                    "앱 내부 구성 정보가 일치하지 않아 빌드를 시작하지 못했어요. "
                    "요청 내용은 보존되어 있으니 다시 시도해 주세요."
                )
                log_build_stage_event(
                    self.db,
                    task_id,
                    stage="앱 식별 정보 확인",
                    phase="failed",
                    body=message,
                    detail=f"불일치 항목: {len(identity_issues)}개",
                )
                write_result_json(
                    result_path,
                    {
                        "status": "failed",
                        "task_id": task_id,
                        "error_stage": "identity",
                        "diagnostics": "\n".join(identity_issues),
                        "message": message,
                        "build_log_path": "logs/build.log",
                    },
                )
                return
        ensure_project_revision_version(project_path)
        context["stage"] = "ui_catalog"
        try:
            catalog_report = ensure_project_ui_catalog(project_path)
        except (OSError, RuntimeError, ValueError) as exc:
            message = (
                "화면 이름과 사용 설명 구성을 완성하지 못해 빌드를 시작하지 못했어요. "
                "요청 내용은 보존되어 있으니 다시 시도해 주세요."
            )
            self.db.log_event(
                task_id,
                actor="system",
                event_type="ui_catalog_validation_failed",
                message_text=message,
                payload={"error": str(exc)},
            )
            write_result_json(
                result_path,
                {
                    "status": "failed",
                    "task_id": task_id,
                    "error_stage": "ui_catalog",
                    "diagnostics": str(exc),
                    "message": message,
                    "build_log_path": "logs/build.log",
                },
            )
            return
        catalog = catalog_report.get("catalog") or {}
        self.db.log_event(
            task_id,
            actor="system",
            event_type="ui_catalog_validated",
            message_text="화면 이름과 사용 설명 구성을 확인했어요.",
            payload={
                "guide_version": catalog.get("guide_version") or "",
                "layout_count": len(catalog.get("layouts") or []),
                "repaired": bool(catalog_report.get("repaired")),
                "repaired_layouts": list(catalog_report.get("repaired_layouts") or []),
            },
        )
        build_log_path = workspace_path / "logs" / "build.log"
        context["stage"] = "build"
        env = self.build_task_env(
            workspace_path,
            include_signing=True,
            include_client_integrations=True,
            task_id=task_id,
        )
        try:
            self.require_release_signing()
        except RuntimeError as exc:
            write_result_json(
                result_path,
                {
                    "status": "failed",
                    "task_id": task_id,
                    "error_stage": "build",
                    "message": "앱 서명 설정을 확인해야 해요.",
                    "diagnostics": "signing: " + str(exc),
                    "build_log_path": "logs/build.log",
                },
            )
            return
        build_steps = native_android_project_builder.build_steps(project_path)

        with build_log_path.open("a", encoding="utf-8") as log:
            log.write(f"[server] 서버 최종 Android 검증을 시작합니다. worker_exit_code={codex_exit_code}\n")
        log_build_stage_event(
            self.db,
            task_id,
            stage="서버 검증 빌드",
            phase="started",
            body="서버가 직접 Android 검증 빌드를 이어가고 있어요.",
        )

        for build_step in build_steps:
            stage_key = build_step.key
            stage_label = build_step.label
            status_message = f"{stage_label} 단계를 진행하고 있어요."
            if self.is_task_cancelled(task_id):
                return
            did_update = self.db.update_task_if_status(
                task_id,
                {"running"},
                status="Running",
                message=status_message,
            )
            if not did_update:
                return
            running_task = self.db.get_task(task_id)
            if running_task:
                log_task_status_event(self.db, running_task, event_type=f"build_stage_{stage_key}")
            log_build_stage_event(
                self.db,
                task_id,
                stage=stage_label,
                phase="started",
                body=status_message,
                detail="명령을 실행하고 있어요.",
            )
            context["stage"] = stage_key
            remaining = None if deadline is None else deadline - time.monotonic()
            command = list(build_step.command)
            if deadline is not None and "--rerun-tasks" not in command:
                command.append("--rerun-tasks")
            offset = build_log_path.stat().st_size
            if stage_key == "startup":
                context["startup_source_hash"] = startup_source_fingerprint(project_path)
                startup_started_ns = time.time_ns()
            if remaining is not None and remaining <= 0:
                exit_code, timed_out, elapsed_seconds = 1, True, 0.0
            else:
                step_timeout = min(600, remaining) if stage_key == "startup" and remaining is not None else (
                    600 if stage_key == "startup" else remaining
                )
                exit_code, timed_out, elapsed_seconds = self.run_logged_command(
                    command, cwd=project_path, env=env, log_path=build_log_path,
                    task_id=task_id, timeout_seconds=step_timeout,
                )
            with build_log_path.open("rb") as log:
                log.seek(offset)
                diagnostic_text = log.read().decode("utf-8", errors="replace")
            if self.is_task_cancelled(task_id):
                return
            if timed_out:
                log_build_stage_event(
                    self.db,
                    task_id,
                    stage=stage_label,
                    phase="failed",
                    body=f"{stage_label} 단계가 시간 제한을 초과했어요.",
                    detail=f"소요 시간: {elapsed_seconds:.1f}초",
                )
                write_result_json(
                    result_path,
                    {
                        "status": "failed",
                        "task_id": task_id,
                        "error_stage": stage_key,
                        "diagnostics": diagnostic_text,
                        "timed_out": timed_out,
                        "message": f"{stage_label} 단계가 시간 제한을 초과했어요.",
                        "build_log_path": "logs/build.log",
                    },
                )
                return
            if exit_code != 0:
                if stage_key == "startup":
                    startup_errors = startup_test_failure_detail(project_path)
                    if startup_errors:
                        diagnostic_text += "\n" + startup_errors
                        with build_log_path.open("a", encoding="utf-8") as log:
                            log.write("\n[server] Startup test diagnostics:\n" + startup_errors + "\n")
                failure_message = f"{stage_label} 단계에 실패했어요."
                log_build_stage_event(
                    self.db,
                    task_id,
                    stage=stage_label,
                    phase="failed",
                    body=failure_message,
                    detail=f"종료 코드: {exit_code}, 소요 시간: {elapsed_seconds:.1f}초",
                )
                write_result_json(
                    result_path,
                    {
                        "status": "failed",
                        "task_id": task_id,
                        "error_stage": stage_key,
                        "diagnostics": diagnostic_text,
                        "timed_out": timed_out,
                        "message": failure_message,
                        "build_log_path": "logs/build.log",
                    },
                )
                return
            if stage_key == "startup":
                try:
                    context["startup_verification"] = validate_startup_test_report(project_path, not_before_ns=startup_started_ns)
                except (OSError, RuntimeError, ET.ParseError) as exc:
                    write_result_json(result_path, {
                        "status": "failed", "task_id": task_id, "error_stage": "startup",
                        "diagnostics": str(exc), "message": "앱 시작·화면 복원 검사를 통과하지 못했어요.",
                        "build_log_path": "logs/build.log",
                    })
                    return
            log_build_stage_event(
                self.db,
                task_id,
                stage=stage_label,
                phase="succeeded",
                body=f"{stage_label} 단계가 완료되었어요.",
                detail=f"소요 시간: {elapsed_seconds:.1f}초",
            )

        context["stage"] = "artifact"
        if project_looks_like_placeholder_app(project_path):
            write_result_json(
                result_path,
                {
                    "status": "failed",
                    "task_id": task_id,
                    "error_stage": "codex",
                    "diagnostics": "Requested app implementation is missing; only template UI remains.",
                    "message": "Codex가 앱 내용을 만들지 못해 기본 템플릿 화면만 남았습니다.",
                    "build_log_path": "logs/build.log",
                },
            )
            return

        built_apk = native_android_project_builder.resolve_apk(project_path)
        if built_apk is None or not expected_package_name:
            write_result_json(
                result_path,
                {
                    "status": "failed",
                    "task_id": task_id,
                    "error_stage": "artifact",
                    "diagnostics": "Android APK artifact is missing or empty",
                    "message": "Android APK 산출물을 확인할 수 없습니다.",
                    "build_log_path": "logs/build.log",
                },
            )
            return
        try:
            validate_built_apk_install_contract(
                project_path,
                built_apk,
                expected_package_name,
                env=env,
            )
        except RuntimeError as exc:
            write_result_json(
                result_path,
                {
                    "status": "failed",
                    "task_id": task_id,
                    "error_stage": "artifact",
                    "diagnostics": str(exc),
                    "message": "설치 파일의 식별 정보 또는 서명을 확인하지 못했어요.",
                    "build_log_path": "logs/build.log",
                },
            )
            return

        context["startup_verification"] = write_startup_stamp(project_path, built_apk, expected_source_hash=context["startup_source_hash"])
        context["verified_apk"] = str(built_apk)
        apk_relative = Path("project") / native_android_project_builder.expected_apk_relative
        write_result_json(
            result_path,
            {
                **prior_result,
                "status": "success",
                "task_id": task_id,
                "app_name": infer_project_app_name(project_path),
                "package_name": infer_project_package_name(project_path),
                "apk_path": apk_relative.as_posix(),
                "message": "APK build completed",
                "build_log_path": "logs/build.log",
                "startup_verification": context.get("startup_verification"),
            },
        )

    def run_mock(
        self,
        task: dict[str, Any],
        workspace_path: Path,
        stdout_path: Path,
        stderr_path: Path,
        result_path: Path,
    ) -> tuple[int, bool]:
        mock_usage = {
            "input_tokens": 1200,
            "cached_input_tokens": 300,
            "output_tokens": 80,
            "reasoning_output_tokens": 20,
            "total_tokens": 1280,
        }
        stdout_path.write_text(
            json.dumps({"type": "thread.started", "thread_id": "mock-thread"}, ensure_ascii=False) + "\n"
            + json.dumps(
                {
                    "type": "event_msg",
                    "payload": {
                        "type": "token_count",
                        "info": {
                            "total_token_usage": mock_usage,
                            "last_token_usage": mock_usage,
                        },
                    },
                },
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        stderr_path.write_text("", encoding="utf-8")

        build_log_path = workspace_path / "logs" / "build.log"
        build_log_path.write_text("Mock build log\n", encoding="utf-8")

        should_fail = "mock_fail" in task["prompt"].lower()
        if should_fail:
            result = {
                "status": "failed",
                "task_id": task["task_id"],
                "error_stage": "build",
                "message": "모의 빌드 실패",
                "build_log_path": "logs/build.log",
            }
        else:
            project_path = Path(str(task.get("project_path") or workspace_path / "project"))
            task_state = load_task_state_payload(task)
            if task_state.get("task_operation") == "ui_editor_revision":
                draft_id = normalize_whitespace(str(task_state.get("ui_editor_draft_id") or ""))
                draft = self.db.get_ui_editor_draft(draft_id) if draft_id else None
                if draft is None:
                    raise RuntimeError("mock UI editor draft is missing")
                target_layout = (
                    project_path
                    / "app"
                    / "src"
                    / "main"
                    / "res"
                    / str(draft["configuration"])
                    / f"{draft['layout_name']}.xml"
                )
                target_layout.parent.mkdir(parents=True, exist_ok=True)
                target_layout.write_text(str(draft["edited_xml"]), encoding="utf-8")
                drawable_root = project_path / "app" / "src" / "main" / "res" / "drawable"
                drawable_root.mkdir(parents=True, exist_ok=True)
                for image in self.db.list_ui_editor_images(draft_id):
                    source = workspace_path / str(image["workspace_path"])
                    if source.is_file():
                        shutil.copy2(source, drawable_root / f"{image['resource_name']}.jpg")
            layout_path = project_path / "app" / "src" / "main" / "res" / "layout" / "activity_main.xml"
            if layout_path.is_file():
                layout_text = layout_path.read_text(encoding="utf-8")
                layout_path.write_text(
                    layout_text.replace("@string/template_title", "@string/app_name"),
                    encoding="utf-8",
                )
            apk_relative = Path("project") / native_android_project_builder.expected_apk_relative
            result = {
                "status": "success",
                "task_id": task["task_id"],
                "app_name": current_task_app_name(task) or "Mock App",
                "package_name": current_task_package_name(task) or "com.example.mockapp",
                "apk_path": apk_relative.as_posix(),
                "app_llm_enabled": True,
                "app_llm_system_prompt": "사용자가 보낸 상황과 사진을 바탕으로 한국어로 실용적인 조언을 제공하세요. 우선순위와 실행 순서를 분명하게 제안하세요.",
                "message": "APK build completed",
                "build_log_path": "logs/build.log",
            }

        result_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return 0, False

    def finalize_failure(
        self,
        task_id: str,
        *,
        message: str,
        log_text: str,
        usage_update_fields: dict[str, Optional[int]],
        usage: Optional[CodexUsage],
        codex_model: str,
        stage: str,
        event_type: str = "task_failed",
        status: str = "Failed",
        stage_body: Optional[str] = None,
        stage_detail: Optional[str] = None,
        codex_result_json: Optional[str] = None,
    ) -> None:
        self.finalize_ui_editor_draft(task_id, "failed")
        update_fields: dict[str, Any] = {
            "status": status,
            "message": message,
            "log": log_text,
            **usage_update_fields,
        }
        if codex_result_json is not None:
            update_fields["codex_result_json"] = codex_result_json
        self.db.update_task(task_id, **update_fields)

        updated_task = self.db.get_task(task_id)
        if updated_task:
            log_task_status_event(self.db, updated_task, event_type=event_type)
            if usage:
                log_token_usage_event(self.db, task_id, usage, model=codex_model)
        log_build_stage_event(
            self.db,
            task_id,
            stage=stage,
            phase="failed",
            body=stage_body or message,
            detail=stage_detail,
        )

    def finalize_ui_editor_draft(self, task_id: str, status: str) -> None:
        task = self.db.get_task(task_id) or {}
        task_state = load_task_state_payload(task)
        draft_ids = ui_editor_draft_ids_from_task_state(task_state)
        if not draft_ids:
            return
        changed_ids = [
            draft_id
            for draft_id in draft_ids
            if self.db.transition_ui_editor_draft(
                draft_id,
                expected_status="submitting",
                status=status,
            )
        ]
        if changed_ids:
            self.db.log_event(
                task_id,
                actor="system",
                event_type=f"ui_editor_revision_{status}",
                message_text=(
                    "UI 편집 Revision 생성이 완료되었습니다."
                    if status == "succeeded"
                    else "UI 편집 Revision 생성에 실패했습니다."
                ),
                payload={"draft_ids": changed_ids, "status": status},
            )

    def log_ui_editor_codex_completion(
        self,
        *,
        task_id: str,
        workspace_path: Path,
        result_path: Path,
        exit_code: Optional[int],
        timed_out: bool,
        usage: Optional[CodexUsage],
    ) -> None:
        task = self.db.get_task(task_id) or {}
        task_state = load_task_state_payload(task)
        draft_ids = ui_editor_draft_ids_from_task_state(task_state)
        if not draft_ids:
            return

        def read_full(path: Path) -> str:
            try:
                return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
            except OSError as exc:
                return f"[read error] {exc}"

        self.db.log_event(
            task_id,
            actor="system",
            event_type="ui_editor_codex_output",
            message_text="UI 편집 Codex 실행 결과를 기록했습니다.",
            payload={
                "draft_ids": draft_ids,
                "base_revision_label": task_state.get("ui_editor_base_revision"),
                "generated_revision_label": task_state.get("ui_editor_generated_revision"),
                "exit_code": exit_code,
                "timed_out": timed_out,
                "stdout": read_full(workspace_path / "logs" / "codex_stdout.log"),
                "stderr": read_full(workspace_path / "logs" / "codex_stderr.log"),
                "task_result": read_full(result_path),
                "usage": codex_usage_payload(usage),
            },
        )

    def finalize_task(
        self,
        task_id: str,
        workspace_path: Path,
        result_path: Path,
        exit_code: Optional[int],
        timed_out: bool,
    ) -> None:
        task = self.db.get_task(task_id) or {}
        if self.is_task_cancelled(task_id):
            return
        task_state = load_task_state_payload(task)
        usage = parse_codex_usage_from_jsonl(workspace_path / "logs" / "codex_stdout.log")
        if result_path.is_file():
            try:
                payload = json.loads(result_path.read_text(encoding="utf-8"))
                recovery = payload.get("build_recovery") or payload.get("lint_recovery") or {}
                for record in recovery.get("attempts", []):
                    repair_log = (workspace_path / str(record.get("stdout_path") or "")).resolve()
                    if not any(ensure_within_root(repair_log, workspace_path / "logs" / name) for name in ("build_recovery", "lint_recovery")):
                        continue
                    repair_usage = parse_codex_usage_from_jsonl(repair_log)
                    if repair_usage:
                        usage = CodexUsage(**{
                            key: int(getattr(usage, key, 0)) + getattr(repair_usage, key)
                            for key in CodexUsage.__dataclass_fields__
                        })
            except (OSError, ValueError, TypeError, AttributeError):
                pass  # The normal finalizer below reports an invalid result contract.
        self.log_ui_editor_codex_completion(
            task_id=task_id,
            workspace_path=workspace_path,
            result_path=result_path,
            exit_code=exit_code,
            timed_out=timed_out,
            usage=usage,
        )
        codex_model = infer_model_name_from_codex_command(self.settings.codex_command)
        usage_update_fields = {
            "input_tokens": usage.input_tokens if usage else None,
            "cached_input_tokens": usage.cached_input_tokens if usage else None,
            "output_tokens": usage.output_tokens if usage else None,
            "reasoning_output_tokens": usage.reasoning_output_tokens if usage else None,
            "total_tokens": usage.total_tokens if usage else None,
        }

        if timed_out:
            log_text = collect_task_logs(workspace_path, "logs/build.log", full=True)
            message = "앱 생성 작업 시간이 제한을 초과했습니다."
            self.finalize_failure(
                task_id,
                message=message,
                log_text=log_text,
                usage_update_fields=usage_update_fields,
                usage=usage,
                codex_model=codex_model,
                stage="앱 생성 작업",
                event_type="task_timeout",
                codex_result_json=json.dumps(
                    make_error_result(task_id, message),
                    ensure_ascii=False,
                ),
            )
            return

        if not result_path.exists():
            log_text = collect_task_logs(workspace_path, "logs/build.log", full=True)
            engine_issue = codex_engine_issue_from_logs(codex_engine_diagnostics(workspace_path), exit_code)
            if engine_issue is not None:
                status, message, event_type, stage = engine_issue
                self.finalize_failure(
                    task_id,
                    status=status,
                    message=message,
                    log_text=log_text,
                    usage_update_fields=usage_update_fields,
                    usage=usage,
                    codex_model=codex_model,
                    stage=stage,
                    event_type=event_type,
                    codex_result_json=json.dumps(
                        make_error_result(task_id, message),
                        ensure_ascii=False,
                    ),
                )
                return
            message = "결과 파일이 생성되지 않았습니다."
            if exit_code not in (0, None):
                message = f"{message} worker exit code: {exit_code}"
            self.finalize_failure(
                task_id,
                message=message,
                log_text=log_text,
                usage_update_fields=usage_update_fields,
                usage=usage,
                codex_model=codex_model,
                stage="결과 확인",
            )
            return

        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            log_text = collect_task_logs(workspace_path, "logs/build.log", full=True)
            message = f"task_result.json 파싱 실패: {exc.msg}"
            self.finalize_failure(
                task_id,
                message=message,
                log_text=log_text,
                usage_update_fields=usage_update_fields,
                usage=usage,
                codex_model=codex_model,
                stage="결과 확인",
                stage_body=f"결과 파일 파싱에 실패했어요: {exc.msg}",
                codex_result_json=result_path.read_text(encoding="utf-8", errors="replace"),
            )
            return

        branch_origin = task_state.get("branch_origin") if isinstance(task_state.get("branch_origin"), dict) else None
        if task_state.get("task_operation") == "branch_rebuild":
            branch_conversation_state = (
                task_state.get("conversation_state")
                if isinstance(task_state.get("conversation_state"), dict)
                else {}
            )
            result["task_operation"] = "branch_ready"
            result["conversation_state"] = branch_conversation_state
            if branch_origin:
                result["branch_origin"] = branch_origin
            if result.get("status") == "success":
                result["message"] = "선택한 버전에서 새 Task를 만들었어요."

        persisted_app_name = current_task_app_name(task) or normalize_task_app_name(str(result.get("app_name") or ""))
        persisted_package_name = current_task_package_name(task) or normalize_whitespace(str(result.get("package_name") or ""))
        if persisted_app_name:
            result["app_name"] = persisted_app_name
        if persisted_package_name:
            result["package_name"] = persisted_package_name
        codex_result_json = json.dumps(result, ensure_ascii=False)
        build_log_hint = result.get("build_log_path")
        log_text = collect_task_logs(workspace_path, build_log_hint, full=True)

        if result.get("status") == "success":
            apk_value = result.get("apk_path")
            if not apk_value:
                self.finalize_failure(
                    task_id,
                    message="성공 결과에 apk_path가 없습니다.",
                    log_text=log_text,
                    usage_update_fields=usage_update_fields,
                    usage=usage,
                    codex_model=codex_model,
                    stage="APK 결과 확인",
                    codex_result_json=codex_result_json,
                )
                return

            current_project_path = Path(str(task.get("project_path") or "")).resolve() if task.get("project_path") else None
            try:
                apk_path = resolve_task_artifact_path(workspace_path, str(apk_value), current_project_path)
            except ValueError:
                self.finalize_failure(
                    task_id,
                    message="apk_path가 workspace 밖을 가리킵니다.",
                    log_text=log_text,
                    usage_update_fields=usage_update_fields,
                    usage=usage,
                    codex_model=codex_model,
                    stage="APK 결과 확인",
                    codex_result_json=codex_result_json,
                )
                return

            if current_project_path is not None:
                try:
                    apk_path = self.ensure_download_apk(task_id, workspace_path, current_project_path, apk_path)
                    if persisted_package_name:
                        validate_built_apk_install_contract(
                            current_project_path,
                            apk_path,
                            persisted_package_name,
                        )
                except Exception as exc:
                    if self.is_task_cancelled(task_id):
                        return
                    message = f"설치 가능한 APK 준비 실패: {exc}"
                    self.finalize_failure(
                        task_id,
                        message=message,
                        log_text=log_text,
                        usage_update_fields=usage_update_fields,
                        usage=usage,
                        codex_model=codex_model,
                        stage="APK 준비",
                        stage_body=f"설치 가능한 APK를 준비하지 못했어요: {exc}",
                        codex_result_json=codex_result_json,
                    )
                    return
                result["apk_path"] = str(apk_path.relative_to(workspace_path).as_posix())
                codex_result_json = json.dumps(result, ensure_ascii=False)
                log_text = collect_task_logs(workspace_path, build_log_hint, full=True)
                if self.is_task_cancelled(task_id):
                    return

                if project_looks_like_placeholder_app(current_project_path):
                    message = "생성 결과가 기본 템플릿 화면에서 벗어나지 않았어요."
                    self.finalize_failure(
                        task_id,
                        message=message,
                        log_text=log_text,
                        usage_update_fields=usage_update_fields,
                        usage=usage,
                        codex_model=codex_model,
                        stage="결과 확인",
                        codex_result_json=codex_result_json,
                    )
                    return

            if apk_path.suffix.lower() != ".apk":
                self.finalize_failure(
                    task_id,
                    message="apk_path 확장자가 .apk가 아닙니다.",
                    log_text=log_text,
                    usage_update_fields=usage_update_fields,
                    usage=usage,
                    codex_model=codex_model,
                    stage="APK 결과 확인",
                    codex_result_json=codex_result_json,
                )
                return

            if not apk_path.exists() or apk_path.stat().st_size <= 0:
                self.finalize_failure(
                    task_id,
                    message="APK 파일이 없거나 비어 있습니다.",
                    log_text=log_text,
                    usage_update_fields=usage_update_fields,
                    usage=usage,
                    codex_model=codex_model,
                    stage="APK 결과 확인",
                    codex_result_json=codex_result_json,
                )
                return

            apk_url = f"{self.settings.server_base_url}/download/{task_id}"
            success_message = (
                "선택한 버전에서 새 Task를 만들었어요."
                if task_state.get("task_operation") == "branch_rebuild"
                else "UI 편집을 반영한 새 버전이 준비되었어요."
                if ui_editor_draft_ids_from_task_state(task_state)
                else "APK 빌드가 완료되었어요."
            )
            self.finalize_ui_editor_draft(task_id, "succeeded")
            self.db.update_task(
                task_id,
                status="Success",
                message=success_message,
                apk_path=str(apk_path),
                apk_url=apk_url,
                app_name=result.get("app_name"),
                package_name=result.get("package_name"),
                codex_result_json=codex_result_json,
                log=log_text,
                **usage_update_fields,
            )
            apply_codex_generated_app_llm_settings(
                self.db,
                self.settings,
                task_id=task_id,
                result_payload=result,
            )
            updated_task = self.db.get_task(task_id)
            if updated_task:
                log_task_status_event(self.db, updated_task, event_type="task_succeeded")
                if usage:
                    log_token_usage_event(self.db, task_id, usage, model=codex_model)
                log_package_name_event(
                    self.db,
                    task_id,
                    package_name=str(updated_task.get("package_name") or result.get("package_name") or ""),
                    app_name=str(updated_task.get("app_name") or result.get("app_name") or ""),
                    event_type="package_name_confirmed",
                )
            log_build_stage_event(
                self.db,
                task_id,
                stage="APK 생성",
                phase="succeeded",
                body="APK 생성이 완료되었어요.",
                detail=str(apk_path),
            )
            if current_project_path is not None:
                native_android_project_builder.prune_caches_preserving_release(
                    current_project_path
                )
            return

        if result.get("status") == "failed":
            message = str(result.get("message", "앱 생성에 실패했습니다."))
            self.finalize_failure(
                task_id,
                message=message,
                codex_result_json=codex_result_json,
                log_text=log_text,
                usage_update_fields=usage_update_fields,
                usage=usage,
                codex_model=codex_model,
                stage="앱 생성 결과",
            )
            return

        message = "task_result.json status 값이 올바르지 않습니다."
        self.finalize_failure(
            task_id,
            message=message,
            codex_result_json=codex_result_json,
            log_text=log_text,
            usage_update_fields=usage_update_fields,
            usage=usage,
            codex_model=codex_model,
            stage="앱 생성 결과",
            stage_body="결과 상태 값이 올바르지 않습니다.",
        )


def build_task_workspace(settings: Settings, task: dict[str, Any]) -> tuple[Path, Path]:
    safe_user_id = sanitize_component(task["user_id"])
    safe_task_id = sanitize_component(task["task_id"])

    user_root = settings.workspaces_root / f"user_{safe_user_id}"
    task_root = user_root / f"task_{safe_task_id}"
    logs_root = task_root / "logs"
    result_root = task_root / ".codex_result"

    if task_root.exists() and ((task_root / "project").exists() or (task_root / "revisions").exists()):
        raise RuntimeError(f"task workspace already exists: {task_root}")

    settings.workspaces_root.mkdir(parents=True, exist_ok=True)
    user_root.mkdir(parents=True, exist_ok=True)
    logs_root.mkdir(parents=True, exist_ok=True)
    result_root.mkdir(parents=True, exist_ok=True)

    if not settings.base_project_path.exists() or not settings.base_project_path.is_dir():
        raise RuntimeError(
            f"BASE_PROJECT_PATH does not exist or is not a directory: {settings.base_project_path}"
        )

    project_root, _ = create_initial_project_revision(
        task_root,
        settings.base_project_path,
    )
    reference_attachments = normalize_reference_attachments(task.get("reference_attachments") or [])
    if not reference_attachments:
        reference_attachments = [
            {
                "type": "image",
                "mime_type": "",
                "name": normalize_reference_image_name(task.get("reference_image_name")),
                "base64": normalize_reference_image_base64(task.get("reference_image_base64")),
                "workspace_path": "",
            }
        ]
    saved_reference_attachments = save_reference_attachments(task_root, reference_attachments)
    first_attachment = first_reference_image_attachment(saved_reference_attachments)
    reference_image_workspace_path = first_attachment.get("workspace_path") or ""
    if saved_reference_attachments:
        task["reference_attachments"] = saved_reference_attachments
    if reference_image_workspace_path:
        task["reference_image_workspace_path"] = reference_image_workspace_path
    if task.get("app_name") and task.get("package_name"):
        apply_project_defaults(project_root, task["task_id"], task["app_name"], task["package_name"])
    (task_root / "AGENTS.md").write_text(render_task_agents_md(task["task_id"]), encoding="utf-8")
    (task_root / "prompt.md").write_text(render_prompt_md(task, settings), encoding="utf-8")

    return task_root, project_root


def serialize_task_for_status(
    db: Database,
    task: dict[str, Any],
    log_line_limit: int,
    *,
    include_logs: bool = False,
    include_timeline: bool = True,
    timeline_after_event_id: Optional[str] = None,
) -> dict[str, Any]:
    if include_logs:
        log_text, log_lines = collect_live_task_logs(task, log_line_limit)
    else:
        log_text = ""
        log_lines = tail_lines(str(task.get("log") or ""), 1)
    success = task["status"] == "Success"
    status_text = status_display_text(task["status"], task.get("message"))
    timeline_events, timeline_cursor = (
        build_task_timeline_page(
            db,
            str(task["task_id"]),
            after_event_id=timeline_after_event_id,
        )
        if include_timeline
        else ([], timeline_after_event_id or "")
    )
    current_build_stage, current_build_stage_detail = derive_current_build_stage(task, timeline_events)
    raw_log_sections: list[dict[str, str]] = []
    workspace_value = (task.get("workspace_path") or "").strip()
    if include_logs and workspace_value:
        workspace_root = Path(workspace_value)
        if workspace_root.exists() and workspace_root.is_dir():
            raw_log_sections = collect_raw_log_sections(workspace_root, "logs/build.log")
    state_payload = load_task_state_payload(task)
    conversation_state = build_task_conversation_state(task, state_payload=state_payload)
    task_message = sanitize_user_visible_text(str(task.get("message") or ""))
    latest_assistant_message = sanitize_user_visible_text(str(state_payload.get("message") or task_message))
    latest_assistant_message_type = str(state_payload.get("tool") or "status")
    latest_failure_message = (
        task_message if task["status"] in {"Failed", "Error"} else sanitize_user_visible_text(str(state_payload.get("latest_failure_message") or ""))
    )
    retry_allowed = task["status"] in {"Failed", "Error"}
    cancel_allowed = is_cancellable_task_status(str(task.get("status") or ""))
    allowed_next_actions = []
    if retry_allowed:
        allowed_next_actions.append("retry")
    if cancel_allowed:
        allowed_next_actions.append("cancel")
    sanitized_log_text = sanitize_user_visible_text(log_text)
    sanitized_log_lines = [sanitize_user_visible_text(line) for line in log_lines]
    apk_path_value = str(task.get("apk_path") or "")
    apk_size_bytes = None
    if apk_path_value:
        apk_path = Path(apk_path_value)
        if apk_path.exists() and apk_path.is_file():
            apk_size_bytes = apk_path.stat().st_size
    return {
        "task_id": task["task_id"],
        "status": task["status"],
        "status_display_text": status_text,
        "message": sanitize_user_visible_text(str(task["message"] or "")),
        "status_message": sanitize_user_visible_text(str(task["message"] or "")),
        "prepared_prompt": str(
            state_payload.get("prepared_prompt")
            or conversation_state.get("prepared_prompt")
            or ""
        ),
        "apk_url": task.get("apk_url") or "",
        "apk_path": apk_path_value,
        "apk_size_bytes": apk_size_bytes,
        "app_name": task.get("app_name") or "",
        "generated_app_name": task.get("app_name") or "",
        "package_name": task.get("package_name") or "",
        "build_success": success,
        "build_attempts": build_attempts_for_task(task),
        "input_tokens": task.get("input_tokens"),
        "cached_input_tokens": task.get("cached_input_tokens"),
        "output_tokens": task.get("output_tokens"),
        "reasoning_output_tokens": task.get("reasoning_output_tokens"),
        "total_tokens": task.get("total_tokens"),
        "log": sanitized_log_text,
        "full_log": sanitized_log_text,
        "log_lines": sanitized_log_lines,
        "latest_log": sanitized_log_lines[-1] if sanitized_log_lines else "",
        "progress_mode": "",
        "current_build_stage": current_build_stage,
        "current_build_stage_detail": current_build_stage_detail,
        "latest_assistant_message": latest_assistant_message,
        "latest_assistant_message_type": latest_assistant_message_type,
        "latest_failure_message": latest_failure_message,
        "recent_messages": state_payload.get("recent_messages", []),
        "timeline_events": timeline_events,
        "timeline_cursor": timeline_cursor,
        "raw_log_sections": raw_log_sections,
        "interaction_type": str(state_payload.get("interaction_type") or ""),
        "render_mode": str(state_payload.get("render_mode") or ""),
        "requires_user_input": bool(state_payload.get("requires_user_input")),
        "requires_confirmation": bool(state_payload.get("requires_confirmation")),
        "pending_decision_reason": str(state_payload.get("pending_decision_reason") or ""),
        "suppress_assistant_bubble": bool(state_payload.get("suppress_assistant_bubble")),
        "retry_allowed": retry_allowed,
        "cancel_allowed": cancel_allowed,
        "allowed_next_actions": allowed_next_actions,
        "conversation_state": conversation_state,
        "created_at": task["created_at"],
        "updated_at": task["updated_at"],
    }


def revision_version_name(revision_label: str) -> str:
    revision_number = revision_number_from_label(revision_label)
    return f"v{revision_number}" if revision_number > 0 else revision_label


def revision_request_summary(
    task: dict[str, Any],
    snapshot: dict[str, Any],
    events: list[dict[str, Any]],
) -> str:
    source = normalize_whitespace(str(snapshot.get("source") or "")).lower()
    if source == "new_app":
        return "최초 앱 생성"
    if source == "runtime_repair":
        return "감지된 실행 오류 자동 복구"
    if source == "branched_revision":
        return "선택한 버전에서 새 Task로 분기"
    stored_summary = normalize_whitespace(str(snapshot.get("request_summary") or ""))
    if stored_summary:
        return compact_revision_request_summary(stored_summary)

    snapshot_time = parse_iso_datetime(str(snapshot.get("created_at") or ""))
    eligible_events: list[dict[str, Any]] = []
    for event in events:
        event_time = parse_iso_datetime(str(event.get("created_at") or ""))
        if snapshot_time is not None and event_time is not None and event_time > snapshot_time:
            continue
        eligible_events.append(event)

    for event in reversed(eligible_events):
        if str(event.get("event_type") or "").strip().lower() != "agent_raw_output":
            continue
        raw_text = str(event.get("message_text") or "").strip()
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError:
            continue
        if not isinstance(parsed, dict):
            continue
        summary = normalize_whitespace(str(parsed.get("effective_user_prompt") or ""))
        if summary:
            return compact_revision_request_summary(summary)

    ignored_user_messages = {
        "만들어진 프롬프트대로 생성요청 문구를 보냈어요",
        "만들어진 프롬프트대로 생성 요청 문구를 보냈어요",
    }
    for event in reversed(eligible_events):
        if str(event.get("actor") or "").strip().lower() != "user":
            continue
        if str(event.get("event_type") or "").strip().lower() != "user_message":
            continue
        summary = normalize_whitespace(str(event.get("message_text") or ""))
        if not summary or summary in ignored_user_messages:
            continue
        return compact_revision_request_summary(summary)

    if source in {"existing_app_modification", "existing_app", "modification"}:
        return "사용자 수정 요청 반영"
    prompt = normalize_whitespace(str(task.get("build_request_prompt") or task.get("prompt") or ""))
    return compact_revision_request_summary(prompt) if prompt else "앱 버전 생성"


def parse_iso_datetime(value: str) -> Optional[datetime]:
    normalized = value.strip()
    if not normalized:
        return None
    try:
        parsed = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def compact_revision_request_summary(value: str, *, limit: int = 320) -> str:
    sanitized = normalize_whitespace(sanitize_codex_followup_user_text(value))
    if len(sanitized) <= limit:
        return sanitized
    return sanitized[: limit - 1].rstrip() + "…"


def find_revision_apk(workspace_path: Path, project_path: Path, task: dict[str, Any]) -> Optional[Path]:
    candidates: list[Path] = []
    task_apk_path = normalize_whitespace(str(task.get("apk_path") or ""))
    task_project_path = normalize_whitespace(str(task.get("project_path") or ""))
    if task_apk_path and task_project_path and Path(task_project_path).resolve() == project_path.resolve():
        candidates.append(Path(task_apk_path))
    candidates.extend(
        [
            project_path / native_android_project_builder.expected_apk_relative,
            project_path / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk",
        ]
    )
    for candidate in candidates:
        apk_path = candidate if candidate.is_absolute() else workspace_path / candidate
        apk_path = apk_path.resolve()
        if ensure_within_root(apk_path, workspace_path) and apk_path.exists() and apk_path.is_file() and apk_path.suffix.lower() == ".apk":
            return apk_path
    return None


def project_path_for_apk_artifact(
    task: dict[str, Any],
    snapshots: list[dict[str, Any]],
    apk_path: Path,
) -> Optional[Path]:
    workspace_value = normalize_whitespace(str(task.get("workspace_path") or ""))
    if not workspace_value:
        return None
    workspace_path = Path(workspace_value).resolve()
    project_values = [
        str(task.get("project_path") or ""),
        *(str(snapshot.get("project_path") or "") for snapshot in snapshots),
    ]
    seen: set[Path] = set()
    for project_value in project_values:
        if not normalize_whitespace(project_value):
            continue
        project_path = Path(project_value).resolve()
        if project_path in seen:
            continue
        seen.add(project_path)
        if (
            ensure_within_root(project_path, workspace_path)
            and ensure_within_root(apk_path, project_path)
            and (project_path / "settings.gradle.kts").is_file()
            and (project_path / "app" / "build.gradle.kts").is_file()
        ):
            return project_path
    return None


def serialize_project_revision(
    task: dict[str, Any],
    snapshot: dict[str, Any],
    *,
    request_summary: str = "",
) -> dict[str, Any]:
    workspace_path = Path(str(snapshot.get("workspace_path") or task.get("workspace_path") or "")).resolve()
    project_path = Path(str(snapshot.get("project_path") or "")).resolve()
    revision_label = str(snapshot.get("revision_label") or current_revision_label(project_path))
    apk_path = find_revision_apk(workspace_path, project_path, task) if workspace_path.exists() and project_path.exists() else None
    artifact_path = ""
    if apk_path is not None:
        try:
            artifact_path = str(apk_path.relative_to(workspace_path).as_posix())
        except ValueError:
            artifact_path = str(apk_path)
    task_project_path = normalize_whitespace(str(task.get("project_path") or ""))
    is_current = bool(task_project_path) and Path(task_project_path).resolve() == project_path
    return {
        "snapshot_id": str(snapshot.get("snapshot_id") or ""),
        "task_id": str(task.get("task_id") or snapshot.get("task_id") or ""),
        "revision_label": revision_label,
        "version_name": revision_version_name(revision_label),
        "source": str(snapshot.get("source") or ""),
        "created_at": str(snapshot.get("created_at") or ""),
        "request_summary": request_summary,
        "apk_path": artifact_path,
        "apk_url": f"/download/{task.get('task_id')}" if artifact_path else "",
        "apk_size_bytes": apk_path.stat().st_size if apk_path is not None else None,
        "has_apk": apk_path is not None,
        "can_branch": (
            workspace_path.exists()
            and workspace_path.is_dir()
            and project_path.exists()
            and project_path.is_dir()
            and ensure_within_root(project_path, workspace_path)
        ),
        "is_current": is_current,
    }


def serialize_task_summary(task: dict[str, Any]) -> dict[str, Any]:
    success = task["status"] == "Success"
    state_payload = load_task_state_payload(task)
    raw_stored_conversation_state = state_payload.get("conversation_state")
    stored_conversation_state: dict[str, Any] = (
        raw_stored_conversation_state
        if isinstance(raw_stored_conversation_state, dict)
        else {}
    )
    request_scope = normalize_whitespace(
        str(stored_conversation_state.get("request_scope") or state_payload.get("request_scope") or "")
    )
    if request_scope not in {"new_app", "existing_app_modification", "non_app_request"}:
        request_scope = "existing_app_modification" if task_has_app_context(task, state_payload) else "new_app"
    if task_has_app_context(task, state_payload) and request_scope == "non_app_request":
        request_scope = "existing_app_modification"
    latest_summary = sanitize_user_visible_text(
        str(stored_conversation_state.get("latest_summary") or state_payload.get("latest_summary") or "")
    ).strip()[:500]
    initial_user_prompt = sanitize_user_visible_text(str(task.get("prompt") or "")).strip()[:500]
    return {
        "task_id": task["task_id"],
        "status": task["status"],
        "status_display_text": status_display_text(task["status"], task.get("message")),
        "prompt": initial_user_prompt,
        "initial_user_prompt": initial_user_prompt,
        "app_name": task.get("app_name") or "",
        "generated_app_name": task.get("app_name") or "",
        "package_name": task.get("package_name") or "",
        "apk_url": task.get("apk_url") or "",
        "build_success": success,
        "input_tokens": task.get("input_tokens"),
        "cached_input_tokens": task.get("cached_input_tokens"),
        "output_tokens": task.get("output_tokens"),
        "reasoning_output_tokens": task.get("reasoning_output_tokens"),
        "total_tokens": task.get("total_tokens"),
        "created_at": task["created_at"],
        "updated_at": task["updated_at"],
        "last_bubble_at": task.get("last_bubble_at") or task["updated_at"],
        "conversation_state": {
            "request_scope": request_scope,
            "latest_summary": latest_summary,
        },
        "interaction_type": str(state_payload.get("interaction_type") or ""),
        "render_mode": str(state_payload.get("render_mode") or ""),
    }


TOKEN_USAGE_FIELDS = (
    "input_tokens",
    "cached_input_tokens",
    "output_tokens",
    "cached_output_tokens",
    "reasoning_output_tokens",
    "total_tokens",
)


def optional_int_value(value: Any) -> Optional[int]:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def aggregate_usage_rows(rows: list[dict[str, Any]]) -> dict[str, Optional[int]]:
    totals: dict[str, int] = {field: 0 for field in TOKEN_USAGE_FIELDS}
    seen: set[str] = set()
    for row in rows:
        for field in TOKEN_USAGE_FIELDS:
            value = optional_int_value(row.get(field))
            if value is None:
                continue
            totals[field] += value
            seen.add(field)
    return {field: totals[field] if field in seen else None for field in TOKEN_USAGE_FIELDS}


def aggregate_task_token_usage(db: Database, task: dict[str, Any]) -> dict[str, Optional[int]]:
    records = db.list_task_usage_records(str(task["task_id"]))
    if records:
        return aggregate_usage_rows(records)
    return {
        "input_tokens": optional_int_value(task.get("input_tokens")),
        "cached_input_tokens": optional_int_value(task.get("cached_input_tokens")),
        "output_tokens": optional_int_value(task.get("output_tokens")),
        "cached_output_tokens": None,
        "reasoning_output_tokens": optional_int_value(task.get("reasoning_output_tokens")),
        "total_tokens": optional_int_value(task.get("total_tokens")),
    }


def aggregate_tasks_token_usage(db: Database, tasks: list[dict[str, Any]]) -> dict[str, Optional[int]]:
    return aggregate_usage_rows([aggregate_task_token_usage(db, task) for task in tasks])


def query_usage_tasks(
    db: Database,
    *,
    user_id: Optional[str],
    device_id: Optional[str],
    phone_number: Optional[str],
) -> list[dict[str, Any]]:
    if any((user_id, device_id, phone_number)):
        return db.query_tasks(user_id=user_id, device_id=device_id, phone_number=phone_number)
    return [
        task
        for task_id in db.list_all_task_ids()
        for task in [db.get_task(task_id)]
        if task is not None
    ]


def usage_window_payload(label: str, window: Optional[CodexRateLimitWindow]) -> Optional[dict[str, Any]]:
    if window is None:
        return None
    used_percent = max(0, min(100, int(window.used_percent)))
    return {
        "window_label": label,
        "used_percent": used_percent,
        "remaining_percent": max(0, 100 - used_percent),
        "resets_at": window.resets_at,
        "window_duration_mins": window.window_duration_mins,
    }


def classify_rate_limit_windows(
    limits: Optional[CodexRateLimitSnapshot],
) -> tuple[Optional[CodexRateLimitWindow], Optional[CodexRateLimitWindow]]:
    if limits is None:
        return None, None

    windows = [window for window in (limits.primary, limits.secondary) if window is not None]
    if not windows:
        return None, None
    if len(windows) == 1:
        window = windows[0]
        duration = window.window_duration_mins
        if duration is not None and duration > 24 * 60:
            return None, window
        return window, None

    first, second = windows
    first_duration = first.window_duration_mins
    second_duration = second.window_duration_mins
    if first_duration is not None and second_duration is not None:
        return (first, second) if first_duration <= second_duration else (second, first)
    return limits.primary, limits.secondary


def mock_rate_limit_snapshot() -> CodexRateLimitSnapshot:
    now = int(time.time())
    return CodexRateLimitSnapshot(
        limit_name="codex",
        primary=CodexRateLimitWindow(used_percent=28, window_duration_mins=300, resets_at=now + 2 * 60 * 60),
        secondary=CodexRateLimitWindow(used_percent=46, window_duration_mins=7 * 24 * 60, resets_at=now + 3 * 24 * 60 * 60),
    )


def load_usage_rate_limits(settings: Settings) -> tuple[Optional[CodexRateLimitSnapshot], Optional[str]]:
    if settings.mock_codex:
        return mock_rate_limit_snapshot(), None
    try:
        return fetch_codex_rate_limits(settings.codex_command, timeout_seconds=8.0), None
    except Exception as exc:
        return None, str(exc)


def build_token_usage_response(
    *,
    settings: Settings,
    usage: dict[str, Optional[int]],
    task_id: str = "",
) -> dict[str, Any]:
    limits, limit_error = load_usage_rate_limits(settings)
    short_window, weekly_window = classify_rate_limit_windows(limits)
    return {
        "task_id": task_id,
        "limit_name": limits.limit_name if limits and limits.limit_name else "codex",
        "primary_window": usage_window_payload("5시간 한도", short_window),
        "secondary_window": usage_window_payload("주간 한도", weekly_window),
        "usage": usage,
        "status": "ready" if limit_error is None else "partial",
        "status_message": (
            "최신 토큰 사용량을 보여주고 있어요."
            if limit_error is None
            else f"DB 토큰 사용량은 표시했지만 Codex 한도 조회는 실패했어요. {limit_error}"
        ),
    }


def require_app_data_package(db: Database, task_id: str, package_name: str) -> tuple[dict[str, Any], str]:
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="task not found")
    normalized_package_name = package_name.strip()
    if not normalized_package_name:
        raise HTTPException(status_code=400, detail="package_name is required")
    expected_package_name = str(task.get("package_name") or "").strip()
    if expected_package_name and normalized_package_name != expected_package_name:
        raise HTTPException(status_code=403, detail="package name mismatch")
    return task, normalized_package_name


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = load_settings()
    db = Database(settings.db_path)
    db.init_db()
    app_data_db = AppDataDatabase(settings.app_data_db_path)
    app_data_db.init_db()
    runner = CodexTaskRunner(settings, db)
    runner.start()

    app.state.settings = settings
    app.state.db = db
    app.state.app_data_db = app_data_db
    app.state.runner = runner
    try:
        yield
    finally:
        runner.stop()


def create_app() -> FastAPI:
    install_uvicorn_access_log_query_filter()
    app = FastAPI(title="Native Android APK Builder Server", lifespan=lifespan)
    app.state.apk_preparation = ApkPreparationProgress()
    app.add_middleware(JsonResponseCompressionMiddleware)
    register_client_request_logging_routes(app)
    dashboard_module_name = (
        f"{__package__}.admin_dashboard"
        if __package__
        else "admin_dashboard"
    )
    dashboard_module = importlib.import_module(dashboard_module_name)
    dashboard_module.register_admin_dashboard_routes(app, require_admin_token)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/admin/app-llm-defaults")
    def get_global_app_llm_defaults(
        x_admin_token: Optional[str] = Header(default=None),
    ) -> dict[str, Any]:
        settings: Settings = app.state.settings
        db: Database = app.state.db
        require_admin_token(settings, x_admin_token)
        config = resolve_default_app_llm_config(db, settings)
        effective_config = app_llm_config_with_environment_key(config, settings)
        return {
            "source": "server_settings" if db.get_server_setting("app_llm_defaults") else "environment",
            **app_llm_config_response_payload(effective_config),
        }

    @app.post("/admin/app-llm-defaults")
    def upsert_global_app_llm_defaults(
        request: GlobalAppLlmDefaultsRequest,
        x_admin_token: Optional[str] = Header(default=None),
    ) -> dict[str, Any]:
        settings: Settings = app.state.settings
        db: Database = app.state.db
        require_admin_token(settings, x_admin_token)
        existing_defaults = db.get_server_setting("app_llm_defaults")
        config = merge_app_llm_config_values(
            existing_defaults,
            enabled=request.enabled,
            provider=request.provider,
            model=request.model,
            api_key=request.api_key,
            base_url=request.base_url,
            system_prompt=request.system_prompt,
            daily_request_limit=request.daily_request_limit,
            daily_token_limit=request.daily_token_limit,
            max_output_tokens=request.max_output_tokens,
            temperature=request.temperature,
            settings=settings,
        )
        db.set_server_setting("app_llm_defaults", config)
        updated_task_count = 0
        if request.apply_to_existing_tasks:
            task_ids = db.list_all_task_ids()
            for task_id in task_ids:
                existing_task_config = db.get_app_llm_config(task_id)
                merged_task_config = merge_app_llm_config_values(
                    existing_task_config,
                    enabled=request.enabled,
                    provider=request.provider,
                    model=request.model,
                    api_key=request.api_key,
                    base_url=request.base_url,
                    system_prompt=request.system_prompt,
                    daily_request_limit=request.daily_request_limit,
                    daily_token_limit=request.daily_token_limit,
                    max_output_tokens=request.max_output_tokens,
                    temperature=request.temperature,
                    settings=settings,
                )
                db.upsert_app_llm_config(task_id, merged_task_config)
                db.log_event(
                    task_id,
                    actor="system",
                    event_type="app_llm_config_bulk_updated",
                    message_text=app_llm_config_event_message(merged_task_config),
                    payload=app_llm_config_event_payload(
                        merged_task_config,
                        previous_config=existing_task_config,
                        source="global_defaults",
                    ),
                )
            updated_task_count = len(task_ids)
        return {
            "source": "server_settings",
            "apply_to_existing_tasks": request.apply_to_existing_tasks,
            "updated_task_count": updated_task_count,
            **app_llm_config_response_payload(
                app_llm_config_with_environment_key(config, settings)
            ),
        }

    @app.post("/generate")
    def generate(request: GenerateRequest) -> dict[str, Any]:
        task_id = (request.task_id or "").strip()
        if not task_id:
            return generate_request(request)
        lock = app.state.runner.generation_request_lock(task_id)
        if not lock.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="task already in progress")
        review_started = False
        review_request_id = uuid.uuid4().hex

        def mark_review_started() -> None:
            nonlocal review_started
            review_started = True

        try:
            return generate_request(request, review_request_id=review_request_id, on_review_started=mark_review_started)
        finally:
            try:
                # An unexpected exception must not leave a conversation polling
                # forever. Completed/cancelled requests retain their final state.
                db: Database = app.state.db
                task = db.get_task(task_id)
                if review_started and task and str(task.get("status") or "").lower() == "reviewing":
                    failure = replace(build_intent_decision(
                        mode="answer_question", task_id=task_id, existing_task=True,
                        existing_workspace_ready=bool(task.get("project_path")),
                        user_prompt=request.prompt, effective_user_prompt=request.prompt,
                        assistant_message="요청 검토 중 문제가 생겨 수정을 시작하지 못했어요. 입력한 요청은 저장되어 있어요. 다시 보내 주세요.",
                        reason="요청 검토가 정상적으로 완료되지 않았습니다.",
                    ), status="Failed")
                    if db.update_task_if_status(
                        task_id, {"reviewing"}, expected_followup_request_id=review_request_id,
                        status="Failed", message=failure.message,
                        codex_result_json=json.dumps(make_decision_state(task, failure, request.prompt), ensure_ascii=False),
                    ):
                        log_task_status_event(db, db.get_task(task_id) or task)
            finally:
                lock.release()

    def generate_request(
        request: GenerateRequest, *, review_request_id: str = "",
        on_review_started: Callable[[], None] = lambda: None,
    ) -> dict[str, Any]:
        settings: Settings = app.state.settings
        db: Database = app.state.db
        runner: CodexTaskRunner = app.state.runner
        request_device_info = serialize_device_info(request.device_info)
        requested_reference_attachments = request_reference_attachments(request)
        requested_first_reference = first_reference_image_attachment(requested_reference_attachments)
        requested_reference_image_name = normalize_reference_image_name(
            requested_first_reference.get("name") or request.reference_image_name
        )
        requested_reference_image_base64 = normalize_reference_image_base64(
            requested_first_reference.get("base64") or request.reference_image_base64
        )
        if not request.prompt.strip() and not requested_reference_attachments:
            raise HTTPException(status_code=422, detail="prompt or image attachment is required")
        followup_task_id = (request.task_id or "").strip()
        request_action = normalize_whitespace(str(request.request_action or ""))

        if followup_task_id:
            task = db.get_task(followup_task_id)
            if not task:
                raise HTTPException(status_code=404, detail="task not found")
            if not is_task_access_allowed(task, device_id=request.device_id, phone_number=request.phone_number):
                raise HTTPException(status_code=404, detail="task not found")
            if is_generate_blocked_task_status(str(task.get("status") or "")):
                raise HTTPException(status_code=409, detail="task already in progress")
            previous_task_for_context = dict(task)
            previous_conversation_state = build_task_conversation_state(previous_task_for_context)
            existing_workspace_ready = bool(previous_task_for_context.get("workspace_path") and previous_task_for_context.get("project_path"))
            is_initial_prompt_submission = request_action == "submit_initial_prompt"
            is_prebuild_requirements_review = request_action in {
                "confirm_prebuild_requirements",
                "recheck_prebuild_requirements",
            }
            task_integration_environment = merged_task_integration_environment(db, followup_task_id)
            stored_prebuild_requirements = requirement_snapshot(previous_conversation_state)
            resolved_stored_requirements = resolve_prebuild_requirements(
                str(
                    previous_conversation_state.get("pending_user_prompt")
                    or previous_conversation_state.get("latest_effective_user_prompt")
                    or previous_conversation_state.get("initial_user_prompt")
                    or ""
                ),
                stored_prebuild_requirements,
                environment=task_integration_environment,
                package_name=current_task_package_name(task, previous_conversation_state),
            )
            participant_credential_requirement = (
                pending_participant_credential_requirement(resolved_stored_requirements)
                if not request_action
                and previous_conversation_state.get("awaiting_confirmation")
                and not requested_reference_attachments
                else None
            )
            participant_credential_value = (
                extract_participant_credential(request.prompt, participant_credential_requirement)
                if participant_credential_requirement
                else ""
            )
            is_participant_credential_submission = bool(participant_credential_value)
            is_participant_credential_attempt = bool(
                participant_credential_requirement
                and (
                    is_participant_credential_submission
                    or (
                        previous_conversation_state.get("confirmation_action") == "recheck_prebuild_requirements"
                        and re.fullmatch(r"\S{8,4096}", request.prompt.strip())
                    )
                )
            )
            selected_ui_editor_drafts: list[dict[str, Any]] = []
            selected_ui_base_revision_label = ""
            if is_initial_prompt_submission and (
                existing_workspace_ready
                or not bool(previous_conversation_state.get("awaiting_prompt_review"))
                or previous_conversation_state.get("confirmation_action") != "submit_initial_prompt"
            ):
                raise HTTPException(status_code=409, detail="task is not waiting for initial prompt review")
            if is_prebuild_requirements_review and (
                previous_conversation_state.get("confirmation_action")
                not in {"confirm_prebuild_requirements", "recheck_prebuild_requirements"}
            ):
                raise HTTPException(status_code=409, detail="task is not waiting for prebuild requirements review")
            if request.use_ui_editor_draft:
                current_project_value = normalize_whitespace(str(task.get("project_path") or ""))
                if not current_project_value or not Path(current_project_value).is_dir():
                    raise HTTPException(status_code=409, detail="UI editing is unavailable for this task")
                selected_ui_base_revision_label = current_revision_label(Path(current_project_value))
                _, selected_ui_snapshot = require_ui_revision(
                    followup_task_id,
                    selected_ui_base_revision_label,
                    device_id=request.device_id,
                    phone_number=request.phone_number,
                )
                selected_ui_editor_drafts = validated_ui_editor_drafts_for_chat(
                    task=task,
                    snapshot=selected_ui_snapshot,
                    revision_label=selected_ui_base_revision_label,
                )
                if not selected_ui_editor_drafts:
                    raise HTTPException(status_code=409, detail="saved UI was not found for the current revision")
            visible_user_prompt = (
                request.prompt
                if request.display_prompt is None
                else request.display_prompt
            )
            user_event_id = db.log_event(
                followup_task_id,
                actor="user",
                event_type="user_message",
                message_text=(
                    "만들어진 프롬프트대로 생성요청 문구를 보냈어요"
                    if is_initial_prompt_submission
                    else visible_user_prompt
                ),
                payload={
                    "task_id": followup_task_id,
                    "device_id": request.device_id,
                    "phone_number": request.phone_number,
                    "raw_prompt": request.prompt,
                    "display_prompt": (
                        "만들어진 프롬프트대로 생성요청 문구를 보냈어요"
                        if is_initial_prompt_submission
                        else visible_user_prompt
                    ),
                    "request_action": request_action,
                    "final_generation_prompt": request.prompt if is_initial_prompt_submission else "",
                    "use_ui_editor_draft": bool(selected_ui_editor_drafts),
                    "ui_editor_base_revision": selected_ui_base_revision_label,
                    "ui_editor_draft_ids": [
                        str(draft.get("draft_id") or "") for draft in selected_ui_editor_drafts
                    ],
                    "attachment_count": len(requested_reference_attachments),
                    "external_credential_submission": is_participant_credential_attempt,
                    "credential_registration_succeeded": is_participant_credential_submission,
                    "credential_requirement_id": (
                        str(participant_credential_requirement.get("id") or "")
                        if participant_credential_requirement
                        else ""
                    ),
                    "credential_requirement_title": (
                        str(participant_credential_requirement.get("title") or "")
                        if participant_credential_requirement
                        else ""
                    ),
                    "attachments": [
                        reference_attachment_event_payload(attachment)
                        for attachment in requested_reference_attachments
                    ],
                },
            )
            if is_participant_credential_submission and participant_credential_requirement:
                credential_name = normalize_whitespace(
                    str(participant_credential_requirement.get("participant_credential_environment") or "")
                )
                requirement_id = normalize_whitespace(
                    str(participant_credential_requirement.get("id") or "")
                )
                db.upsert_task_integration_credential(
                    task_id=followup_task_id,
                    requirement_id=requirement_id,
                    credential_name=credential_name,
                    credential_value=participant_credential_value,
                    source_event_id=user_event_id,
                )
                task_integration_environment = merged_task_integration_environment(db, followup_task_id)
                db.log_event(
                    followup_task_id,
                    actor="system",
                    event_type="external_credential_registered",
                    message_text=(
                        f"{participant_credential_requirement.get('title') or '외부 서비스'} 키가 등록되었습니다."
                        if str(participant_credential_requirement.get("title") or "").lower().endswith("api")
                        else f"{participant_credential_requirement.get('title') or '외부 서비스'} API 키가 등록되었습니다."
                    ),
                    payload={
                        "requirement_id": requirement_id,
                        "credential_name": credential_name,
                        "source_event_id": user_event_id,
                        "credential_length": len(participant_credential_value),
                    },
                )
            credential_history_placeholder = (
                (
                    (
                        f"[{participant_credential_requirement.get('title') or '외부 서비스'} 키 등록 완료]"
                        if str(participant_credential_requirement.get("title") or "").lower().endswith("api")
                        else f"[{participant_credential_requirement.get('title') or '외부 서비스'} API 키 등록 완료]"
                    )
                    if is_participant_credential_submission
                    else "[API 키 형식 확인 필요]"
                )
                if is_participant_credential_attempt and participant_credential_requirement
                else request.prompt
            )
            if requested_reference_attachments:
                try:
                    saved_requested_attachments = persist_reference_attachments_for_task(
                        db,
                        settings,
                        task,
                        requested_reference_attachments,
                        source="followup_request",
                        event_id=user_event_id,
                        fail_on_error=True,
                    )
                except ValueError as exc:
                    raise HTTPException(status_code=400, detail=f"attachment save failed: {exc}") from exc
                if saved_requested_attachments:
                    requested_reference_attachments = saved_requested_attachments
            reviewing_state = load_task_state_payload(task)
            reviewing_state["followup_request_id"] = review_request_id
            reviewing_flags = {
                "status": "Reviewing", "interaction_type": "status_only", "render_mode": "status_only",
                "requires_user_input": False, "requires_confirmation": False,
                "pending_decision_reason": "", "awaiting_confirmation": False,
                "awaiting_prompt_review": False,
            }
            reviewing_state.update(reviewing_flags)
            reviewing_state["conversation_state"] = {**previous_conversation_state, **reviewing_flags}
            if not db.update_task_if_status(
                followup_task_id,
                {str(task.get("status") or "").lower()},
                status="Reviewing",
                message="요청을 검토하고 있어요.",
                device_id=request.device_id,
                phone_number=request.phone_number,
                codex_result_json=json.dumps(reviewing_state, ensure_ascii=False),
            ):
                return serialize_task_for_status(db, db.get_task(followup_task_id) or task, settings.status_log_line_limit)
            on_review_started()
            pending_decision_task = db.get_task(followup_task_id)
            if pending_decision_task:
                task = pending_decision_task
                if not is_initial_prompt_submission:
                    log_task_status_event(db, pending_decision_task)
            previous_reference_attachments = normalize_reference_attachments(
                previous_conversation_state.get("reference_attachments") or []
            )
            effective_reference_attachments = requested_reference_attachments or previous_reference_attachments
            effective_first_reference = first_reference_image_attachment(effective_reference_attachments)
            effective_reference_image_name = requested_reference_image_name or normalize_reference_image_name(
                effective_first_reference.get("name") or previous_conversation_state.get("reference_image_name")
            )
            effective_reference_image_base64 = requested_reference_image_base64 or normalize_reference_image_base64(
                effective_first_reference.get("base64") or previous_conversation_state.get("reference_image_base64")
            )
            existing_workspace_ready = bool(task.get("workspace_path") and task.get("project_path"))
            if not existing_workspace_ready and not effective_reference_image_base64 and effective_first_reference.get("workspace_path"):
                # Before the first build, a retry must send the saved image itself
                # to the analysis service, which cannot read our workspace path.
                try:
                    image_path = resolve_workspace_path(
                        task_workspace_root_for(settings, task), str(effective_first_reference["workspace_path"]),
                    )
                    effective_reference_image_base64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
                except (OSError, ValueError):
                    logging.getLogger(__name__).warning("Saved specification image unavailable for task %s", followup_task_id)
            codex_followup_enabled = (
                settings.codex_existing_task_followup_enabled
                and not settings.mock_codex
                and existing_workspace_ready
                and not is_initial_prompt_submission
            )
            if is_initial_prompt_submission:
                decision = build_initial_prompt_submission_decision(
                    task_id=followup_task_id,
                    final_prompt=request.prompt,
                    previous_conversation_state=previous_conversation_state,
                )
                reviewed_prompt = str(previous_conversation_state.get("prepared_prompt") or "").strip()
                if (request.prompt.strip() != reviewed_prompt or previous_conversation_state.get("final_prompt_requirements_pending")) and settings.intent_agent_enabled:
                    # Review only dependencies; the user's exact edited text
                    # remains the build request, including when retried.
                    reviewed = run_spec_clarification_agent(
                        settings,
                        prompt=request.prompt,
                        task_id=followup_task_id,
                        existing_task=True,
                        previous_conversation_state=previous_conversation_state,
                        device_info=request_device_info,
                        reference_image_name=effective_reference_image_name,
                        reference_image_base64=effective_reference_image_base64,
                        reference_attachments=effective_reference_attachments,
                        prebuild_review_only=True,
                        on_failure=lambda diagnostic: record_spec_analysis_failure(db, followup_task_id, diagnostic),
                    )
                    if reviewed:
                        meta = reviewed.get("__agent_meta") or {}
                        log_agent_output_event(
                            db, followup_task_id,
                            agent_name="submitted_prompt_prebuild_review",
                            model=str(meta.get("model") or settings.intent_agent_model),
                            raw_output_text=str(meta.get("raw_output_text") or ""),
                            parsed_result={key: value for key, value in reviewed.items() if key != "__agent_meta"},
                            usage=meta.get("usage") or {},
                            raw_response=meta.get("raw_response") or {},
                        )
                    if not reviewed or reviewed.get("mode") not in {"build", "ask_confirmation"} or not isinstance(reviewed.get("prebuild_requirements"), list):
                        previous_conversation_state = {**previous_conversation_state, "final_prompt_requirements_pending": True}
                        decision = replace(
                            decision, mode="ask_confirmation", status="Failed", tool="ask_confirmation",
                            message="수정한 요청의 연동 조건을 확인하지 못했어요. 잠시 후 프롬프트를 다시 전송해 주세요.",
                            summary="입력한 프롬프트와 첨부파일은 저장되어 있고, 앱 생성은 시작되지 않았어요.",
                            questions=[],
                            confirmation_action="submit_initial_prompt", confirmation_payload=request.prompt,
                            prebuild_requirements_analyzed=False,
                        )
                    else:
                        previous_conversation_state = {**previous_conversation_state, "final_prompt_requirements_pending": False}
                        decision = replace(
                            decision,
                            prebuild_requirements=[dict(item) for item in reviewed["prebuild_requirements"] if isinstance(item, dict)][:8],
                            prebuild_requirements_analyzed=True,
                        )
                        if reviewed.get("mode") == "ask_confirmation":
                            questions = normalize_prompt_items(reviewed.get("questions"), max_items=5)
                            if questions:
                                decision = replace(
                                    decision, mode="ask_confirmation", status="Pending Decision", tool="ask_confirmation",
                                    questions=questions, message="\n".join(questions),
                                    confirmation_action="", confirmation_payload="",
                                )
                decision = build_prebuild_requirements_review_decision(
                    decision, prerequisite_reviewed=True, environment=task_integration_environment,
                )
                previous_conversation_state = {
                    **previous_conversation_state,
                    "awaiting_prompt_review": False,
                    "awaiting_confirmation": False,
                    "final_generation_prompt": request.prompt,
                    "prepared_prompt": request.prompt,
                    "latest_effective_user_prompt": request.prompt,
                    "app_name": decision.app_name,
                    "generated_app_name": decision.app_name,
                    "pending_app_name": decision.app_name,
                    "pending_user_prompt": "",
                    "pending_normalized_prompt": "",
                    "confirmation_action": "",
                    "confirmation_payload": "",
                }
            elif is_prebuild_requirements_review or is_participant_credential_attempt:
                decision = build_prebuild_recheck_decision(
                    task_id=followup_task_id,
                    previous_conversation_state=previous_conversation_state,
                    existing_workspace_ready=existing_workspace_ready,
                )
            elif selected_ui_editor_drafts:
                current_app_name = current_task_app_name(task, previous_conversation_state)
                decision = build_intent_decision(
                    mode="build",
                    task_id=followup_task_id,
                    existing_task=True,
                    existing_workspace_ready=True,
                    user_prompt=request.prompt,
                    effective_user_prompt=request.prompt,
                    reason="사용자가 저장한 UI 편집 내용과 최신 채팅 요청을 함께 반영합니다.",
                    request_scope="existing_app_modification",
                    suggested_app_name=current_app_name,
                    primary_user_flow=normalize_whitespace(
                        str(previous_conversation_state.get("latest_primary_user_flow") or request.prompt)
                    ),
                    secondary_requirements=normalize_secondary_requirements(
                        previous_conversation_state.get("latest_secondary_requirements")
                    ),
                    secondary_scope_confirmed=True,
                    acceptance_criteria=normalize_prompt_items(
                        previous_conversation_state.get("latest_acceptance_criteria") or [
                            "저장한 UI 배치와 요소 설명이 앱 화면에 반영되어야 합니다.",
                            "최신 채팅 요청의 기능과 동작이 함께 반영되어야 합니다.",
                            "기존 앱의 주요 기능과 데이터가 유지되어야 합니다.",
                        ],
                        max_items=8,
                    ),
                )
            elif codex_followup_enabled:
                codex_followup_payload = run_codex_existing_task_followup_decision(
                    settings,
                    db,
                    task,
                    prompt=request.prompt,
                    previous_conversation_state=previous_conversation_state,
                    device_info=request_device_info or previous_conversation_state.get("device_info"),
                    reference_image_name=effective_reference_image_name,
                    reference_attachments=effective_reference_attachments,
                    runner=runner,
                )

                codex_followup_mode = normalize_whitespace(str((codex_followup_payload or {}).get("mode") or ""))
                if not codex_followup_payload:
                    decision = replace(build_intent_decision(
                        mode="answer_question",
                        task_id=followup_task_id,
                        existing_task=True,
                        existing_workspace_ready=True,
                        user_prompt=request.prompt,
                        effective_user_prompt=request.prompt,
                        reason="기존 앱 workspace를 확인하는 Codex follow-up 단계가 완료되지 않았습니다.",
                        assistant_message="기존 화면과 첨부 자료 검토를 완료하지 못해 수정을 시작하지 못했어요. 입력한 설명과 이미지는 저장되어 있어요. 같은 요청을 다시 보내 주세요.",
                        request_scope="existing_app_modification",
                    ), status="Failed")
                elif codex_followup_mode == "answer_question":
                    assistant_reply = nonblank_text_or_fallback(
                        str((codex_followup_payload or {}).get("assistant_reply") or ""),
                        "기존 앱 코드를 확인했지만 답변을 정리하지 못했어요. 조금 더 구체적으로 물어봐 주세요.",
                    )
                    decision = build_intent_decision(
                        mode="answer_question",
                        task_id=followup_task_id,
                        existing_task=True,
                        existing_workspace_ready=True,
                        user_prompt=request.prompt,
                        effective_user_prompt=request.prompt,
                        reason=korean_text_or_fallback(
                            str((codex_followup_payload or {}).get("reason") or ""),
                            "기존 앱 workspace를 Codex가 직접 확인해 답변합니다.",
                        ),
                        assistant_message=assistant_reply,
                        request_scope="existing_app_modification",
                    )
                elif codex_followup_mode == "ask_confirmation":
                    codex_questions = [
                        normalize_whitespace(str(item))
                        for item in (codex_followup_payload or {}).get("questions", [])
                        if normalize_whitespace(str(item))
                    ]
                    decision = build_intent_decision(
                        mode="ask_confirmation",
                        task_id=followup_task_id,
                        existing_task=True,
                        existing_workspace_ready=True,
                        user_prompt=request.prompt,
                        effective_user_prompt=normalize_whitespace(
                            str((codex_followup_payload or {}).get("effective_user_prompt") or request.prompt)
                        ),
                        questions=codex_questions or build_clarification_questions(request.prompt),
                        prebuild_requirements=(codex_followup_payload or {}).get("prebuild_requirements"),
                        reason=korean_text_or_fallback(
                            str((codex_followup_payload or {}).get("reason") or ""),
                            "기존 앱 코드를 확인했지만 수정 전에 막히는 세부사항이 있어요.",
                        ),
                        request_scope="existing_app_modification",
                        suggested_app_name=current_task_app_name(task, previous_conversation_state),
                    )
                else:
                    current_app_name = current_task_app_name(task, previous_conversation_state)
                    codex_change_summary = build_codex_followup_build_summary(
                        current_app_name,
                        str((codex_followup_payload or {}).get("change_summary") or ""),
                        request.prompt,
                    )
                    decision = build_intent_decision(
                        mode="build",
                        task_id=followup_task_id,
                        existing_task=True,
                        existing_workspace_ready=True,
                        user_prompt=request.prompt,
                        effective_user_prompt=normalize_whitespace(
                            str((codex_followup_payload or {}).get("effective_user_prompt") or request.prompt)
                        ),
                        reason=korean_text_or_fallback(
                            str((codex_followup_payload or {}).get("reason") or ""),
                            "기존 앱 workspace가 있으므로 명세 구체화 Agent를 거치지 않고 Codex가 직접 수정합니다.",
                        ),
                        request_scope="existing_app_modification",
                        suggested_app_name=current_app_name,
                        primary_user_flow=normalize_whitespace(
                            str(previous_conversation_state.get("latest_primary_user_flow") or request.prompt)
                        ),
                        secondary_requirements=normalize_secondary_requirements(
                            previous_conversation_state.get("latest_secondary_requirements")
                        ),
                        secondary_scope_confirmed=True,
                        acceptance_criteria=normalize_acceptance_criteria(
                            previous_conversation_state.get("latest_acceptance_criteria")
                        ),
                        prebuild_requirements=(codex_followup_payload or {}).get("prebuild_requirements"),
                        user_visible_summary=codex_change_summary,
                    )
            else:
                decision = decide_intent(
                    request.prompt,
                    followup_task_id,
                    existing_task=True,
                    existing_workspace_ready=existing_workspace_ready,
                    previous_conversation_state=previous_conversation_state,
                    device_info=request_device_info or previous_conversation_state.get("device_info"),
                    reference_image_name=effective_reference_image_name,
                    reference_image_base64=effective_reference_image_base64,
                    reference_attachments=effective_reference_attachments,
                    settings=settings,
                    db=db,
                )
            cancelled_task = db.get_task(followup_task_id)
            if cancelled_task and is_cancelled_task_status(str(cancelled_task.get("status") or "")):
                return serialize_task_for_status(db, cancelled_task, settings.status_log_line_limit)
            if effective_reference_attachments and not decision.image_reference_summary:
                decision = replace(
                    decision,
                    image_reference_summary=reference_attachments_summary(effective_reference_attachments)
                    or build_reference_image_summary(effective_reference_image_name),
                )
            decision = preserve_followup_task_identity(decision, task, previous_conversation_state)
            if existing_workspace_ready and decision.mode == "build" and not decision.prebuild_requirements_analyzed:
                # UI-only and legacy follow-ups have no complete semantic
                # snapshot. Retain existing build injection/runtime contracts.
                decision = replace(decision, prebuild_requirements=[
                    dict(item) for item in (stored_prebuild_requirements or [])
                ][:8])
            prebuild_prerequisite_reviewed = (
                is_prebuild_requirements_review or is_participant_credential_submission
            )
            if not existing_workspace_ready and not is_initial_prompt_submission:
                decision = build_initial_prompt_review_decision(
                    decision,
                    prerequisite_reviewed=prebuild_prerequisite_reviewed,
                    environment=task_integration_environment,
                )
            elif existing_workspace_ready and not is_initial_prompt_submission:
                known_requirement_ids = {
                    normalize_whitespace(str(item.get("id") or ""))
                    for item in previous_conversation_state.get("latest_prebuild_requirements", [])
                    if isinstance(item, dict) and normalize_whitespace(str(item.get("id") or ""))
                }
                decision = build_prebuild_requirements_review_decision(
                    decision,
                    prerequisite_reviewed=prebuild_prerequisite_reviewed,
                    known_requirement_ids=known_requirement_ids,
                    environment=task_integration_environment,
                )
            if is_participant_credential_submission:
                if decision.confirmation_action == "submit_initial_prompt":
                    decision = replace(
                        decision,
                        message="API 키를 등록했어요. 앱 생성 프롬프트를 확인하거나 수정한 뒤 전송해 주세요.",
                        summary="API 키 등록이 완료되어 생성 프롬프트를 준비했어요.",
                    )
                elif decision.mode == "build":
                    decision = replace(
                        decision,
                        message=f"API 키를 등록했어요. {decision.message}",
                    )
                else:
                    decision = replace(decision, message=f"API 키를 등록했어요.\n\n{decision.message}")
            elif is_participant_credential_attempt:
                credential_format_error = (
                    "입력한 값이 안내된 API 키 형식과 맞지 않아요. "
                    "발급 페이지에서 키 전체를 다시 확인해 주세요."
                )
                decision = replace(
                    decision,
                    message=f"{credential_format_error}\n\n{decision.message}",
                    summary=credential_format_error,
                    questions=[
                        f"{credential_format_error}\n\n{question}"
                        for question in decision.questions
                    ] or [credential_format_error],
                )
            current_review = db.get_task(followup_task_id) or task
            if (is_cancelled_task_status(str(current_review.get("status") or ""))
                    or load_task_state_payload(current_review).get("followup_request_id") != review_request_id):
                return serialize_task_for_status(db, current_review, settings.status_log_line_limit)
            if decision.used_previous_pending_prompt:
                db.log_event(
                    followup_task_id,
                    actor="user",
                    event_type="user_interaction",
                    message_text="확인 버튼 클릭 또는 일반 확인 응답",
                    payload={
                        "interaction": "confirm_pending_request",
                        "raw_prompt": request.prompt,
                        "effective_user_prompt": decision.effective_user_prompt,
                    },
                )
            if decision.mode != "build":
                cancelled_task = db.get_task(followup_task_id)
                if cancelled_task and is_cancelled_task_status(str(cancelled_task.get("status") or "")):
                    return serialize_task_for_status(db, cancelled_task, settings.status_log_line_limit)
                persisted_decision, persisted_message = preserve_existing_task_status_for_answer(
                    previous_task_for_context,
                    decision,
                    existing_workspace_ready=existing_workspace_ready,
                )
                updated = db.update_task_if_status(
                    followup_task_id,
                    {"reviewing", "pending decision"},
                    expected_followup_request_id=review_request_id,
                    status=persisted_decision.status,
                    message=persisted_message,
                    device_id=request.device_id,
                    phone_number=request.phone_number,
                    codex_result_json=json.dumps(
                        make_decision_state(
                            {
                                **task,
                                "device_info": request_device_info or previous_conversation_state.get("device_info") or {},
                                "reference_image_name": effective_reference_image_name,
                                "reference_image_base64": effective_reference_image_base64,
                                "reference_image_workspace_path": previous_conversation_state.get("reference_image_workspace_path") or "",
                                "reference_attachments": effective_reference_attachments,
                                "conversation_state_override": previous_conversation_state,
                            },
                            persisted_decision,
                            credential_history_placeholder,
                        ),
                        ensure_ascii=False,
                    ),
                )
                if not updated:
                    return serialize_task_for_status(db, db.get_task(followup_task_id) or task, settings.status_log_line_limit)
                task_after_update = db.get_task(followup_task_id)
                if task_after_update:
                    log_task_status_event(db, task_after_update)
                db.log_event(
                    followup_task_id,
                    actor="assistant",
                    event_type="assistant_message",
                    message_text=decision.message,
                    payload=build_assistant_response_payload(decision),
                )
                return build_decision_response(followup_task_id, persisted_decision)

            resolved_app_name = (
                decision.app_name
                if is_initial_prompt_submission and decision.app_name
                else current_task_app_name(task, previous_conversation_state) or decision.app_name
            )
            resolved_package_name = current_task_package_name(task, previous_conversation_state) or decision.package_name
            if not resolved_package_name and resolved_app_name:
                resolved_package_name = infer_package_name(resolved_app_name, followup_task_id)

            workspace_path_value = task.get("workspace_path")
            project_path_value = task.get("project_path")
            reference_image_workspace_path = normalize_whitespace(
                str(previous_conversation_state.get("reference_image_workspace_path") or "")
            )
            saved_reference_attachments: list[dict[str, str]] = []
            if not workspace_path_value or not project_path_value:
                build_task = {
                    **task,
                    "app_name": resolved_app_name,
                    "package_name": resolved_package_name,
                    "normalized_prompt": decision.normalized_prompt,
                    "build_request_prompt": decision.effective_user_prompt,
                    "device_info": request_device_info or previous_conversation_state.get("device_info") or {},
                    "reference_image_name": effective_reference_image_name,
                    "reference_image_base64": effective_reference_image_base64,
                    "reference_image_workspace_path": previous_conversation_state.get("reference_image_workspace_path") or "",
                    "reference_attachments": effective_reference_attachments,
                }
                try:
                    workspace_path, project_path = build_task_workspace(settings, build_task)
                except Exception as exc:
                    db.update_task(
                        followup_task_id,
                        status="Error",
                        message=f"workspace 준비 실패: {exc}",
                    )
                    failed_task = db.get_task(followup_task_id)
                    if failed_task:
                        log_task_status_event(db, failed_task, event_type="task_error")
                    raise HTTPException(status_code=500, detail="workspace preparation failed") from exc
                workspace_path_value = str(workspace_path)
                project_path_value = str(project_path)
                reference_image_workspace_path = normalize_whitespace(
                    str(build_task.get("reference_image_workspace_path") or reference_image_workspace_path)
                )
                saved_reference_attachments = normalize_reference_attachments(
                    build_task.get("reference_attachments") or []
                )
                db.update_task(
                    followup_task_id,
                    workspace_path=workspace_path_value,
                    project_path=project_path_value,
                )
                db.record_project_snapshot(
                    task_id=followup_task_id,
                    revision_label=current_revision_label(Path(project_path_value)),
                    source=decision.request_scope,
                    workspace_path=workspace_path_value,
                    project_path=project_path_value,
                    request_summary=decision.effective_user_prompt,
                )
            else:
                workspace_path_obj = Path(workspace_path_value)
                project_path_obj, revision_label = create_followup_project_revision(
                    workspace_path_obj,
                    Path(project_path_value),
                    settings.base_project_path,
                )
                project_path_value = str(project_path_obj)
                saved_reference_attachments = save_reference_attachments(
                    workspace_path_obj,
                    effective_reference_attachments,
                )
                saved_first_reference = first_reference_image_attachment(saved_reference_attachments)
                reference_image_workspace_path = saved_first_reference.get("workspace_path") or ""
                apply_project_defaults(project_path_obj, followup_task_id, resolved_app_name, resolved_package_name)
                append_followup_prompt(
                    workspace_path_obj,
                    (
                        decision.effective_user_prompt
                        if is_participant_credential_submission
                        else request.prompt
                    ),
                    effective_user_prompt=decision.effective_user_prompt,
                    normalized_prompt=decision.normalized_prompt,
                    reference_image_name=effective_reference_image_name,
                    reference_image_workspace_path=reference_image_workspace_path or previous_conversation_state.get("reference_image_workspace_path"),
                    reference_attachments=saved_reference_attachments or effective_reference_attachments,
                    revision_label=revision_label,
                )
                if selected_ui_editor_drafts:
                    ui_context_prompt, ui_context_payload = build_ui_editor_chat_context(
                        task_id=followup_task_id,
                        base_revision_label=selected_ui_base_revision_label,
                        generated_revision_label=revision_label,
                        user_prompt=request.prompt,
                        drafts=selected_ui_editor_drafts,
                    )
                    with (workspace_path_obj / "prompt.md").open("a", encoding="utf-8") as prompt_file:
                        prompt_file.write("\n\n" + ui_context_prompt)
                    db.log_event(
                        followup_task_id,
                        actor="system",
                        event_type="ui_editor_chat_context_attached",
                        message_text="저장한 UI 편집 내용을 현재 수정 요청에 연결했습니다.",
                        payload=ui_context_payload,
                    )
                db.record_project_snapshot(
                    task_id=followup_task_id,
                    revision_label=revision_label,
                    source="runtime_repair" if looks_like_runtime_repair_request(request.prompt) else decision.request_scope,
                    workspace_path=workspace_path_value,
                    project_path=project_path_value,
                    request_summary=decision.effective_user_prompt,
                )

            cancelled_task = db.get_task(followup_task_id)
            if cancelled_task and is_cancelled_task_status(str(cancelled_task.get("status") or "")):
                return serialize_task_for_status(db, cancelled_task, settings.status_log_line_limit)
            queued_state = make_decision_state(
                {
                    **task,
                    "device_info": request_device_info or previous_conversation_state.get("device_info") or {},
                    "reference_image_name": effective_reference_image_name,
                    "reference_image_base64": effective_reference_image_base64,
                    "reference_image_workspace_path": reference_image_workspace_path
                    or previous_conversation_state.get("reference_image_workspace_path")
                    or "",
                    "reference_attachments": saved_reference_attachments or effective_reference_attachments,
                    "conversation_state_override": previous_conversation_state,
                },
                decision,
                credential_history_placeholder,
            )
            if selected_ui_editor_drafts:
                selected_draft_ids = [
                    str(draft.get("draft_id") or "")
                    for draft in selected_ui_editor_drafts
                    if str(draft.get("draft_id") or "")
                ]
                if not db.mark_ui_editor_drafts_submitting(
                    selected_ui_editor_drafts,
                    generated_revision_label=revision_label,
                ):
                    raise HTTPException(status_code=409, detail="saved UI changed before submission")
                queued_state.update(
                    {
                        "task_operation": "ui_editor_revision",
                        "ui_editor_draft_id": selected_draft_ids[0] if selected_draft_ids else "",
                        "ui_editor_draft_ids": selected_draft_ids,
                        "ui_editor_base_revision": selected_ui_base_revision_label,
                        "ui_editor_generated_revision": revision_label,
                    }
                )
            updated = db.update_task_if_status(
                followup_task_id,
                {"reviewing", "pending decision"},
                expected_followup_request_id=review_request_id,
                status="Queued",
                message=decision.message,
                device_id=request.device_id,
                phone_number=request.phone_number,
                app_name=resolved_app_name,
                package_name=resolved_package_name,
                project_path=project_path_value,
                apk_path=None,
                apk_url=None,
                normalized_prompt=decision.normalized_prompt,
                build_request_prompt=decision.effective_user_prompt,
                codex_result_json=json.dumps(queued_state, ensure_ascii=False),
                log=None,
                input_tokens=None,
                cached_input_tokens=None,
                output_tokens=None,
                reasoning_output_tokens=None,
                total_tokens=None,
            )
            if not updated:
                for draft in selected_ui_editor_drafts:
                    db.transition_ui_editor_draft(
                        str(draft.get("draft_id") or ""), expected_status="submitting", status="cancelled",
                    )
                return serialize_task_for_status(db, db.get_task(followup_task_id) or task, settings.status_log_line_limit)
            queued_task = db.get_task(followup_task_id)
            if queued_task:
                log_task_status_event(db, queued_task)
            log_package_name_event(
                db,
                followup_task_id,
                package_name=resolved_package_name or "",
                app_name=resolved_app_name or "",
                event_type="package_name_selected",
            )
            db.log_event(
                followup_task_id,
                actor="assistant",
                event_type="assistant_message",
                message_text=decision.message,
                payload=build_assistant_response_payload(decision),
            )
            runner.enqueue(followup_task_id)
            return build_decision_response(followup_task_id, decision)

        resolved_user_id = effective_owner_id(request.device_id, request.phone_number)
        initial_created_at = utc_now_iso()

        def build_initial_task_placeholder(candidate_task_id: str) -> dict[str, Any]:
            return {
                "task_id": candidate_task_id,
                "user_id": resolved_user_id,
                "device_id": request.device_id,
                "phone_number": request.phone_number,
                "prompt": request.prompt,
                "status": "Pending Decision",
                "message": "요청을 검토하고 있어요.",
                "created_at": initial_created_at,
                "updated_at": initial_created_at,
            }

        task_id, task_placeholder = db.create_task_with_generated_id(build_initial_task_placeholder)
        try:
            decision = decide_intent(
                request.prompt,
                task_id,
                existing_task=False,
                existing_workspace_ready=False,
                previous_conversation_state=None,
                device_info=request_device_info,
                reference_image_name=requested_reference_image_name,
                reference_image_base64=requested_reference_image_base64,
                reference_attachments=requested_reference_attachments,
                settings=settings,
                db=db,
            )
            if requested_reference_attachments and not decision.image_reference_summary:
                decision = replace(
                    decision,
                    image_reference_summary=reference_attachments_summary(requested_reference_attachments)
                    or build_reference_image_summary(requested_reference_image_name),
                )
            decision = build_initial_prompt_review_decision(decision)
        except Exception:
            db.update_task(
                task_id,
                status="Error",
                message="초기 요청을 분석하는 중 서버 오류가 발생했어요.",
            )
            raise

        task = {
            **task_placeholder,
            "device_info": request_device_info,
            "reference_image_name": requested_reference_image_name,
            "reference_image_base64": requested_reference_image_base64,
            "reference_attachments": requested_reference_attachments,
            "reference_image_workspace_path": "",
            "status": decision.status,
            "message": decision.message,
            "workspace_path": None,
            "project_path": None,
            "apk_path": None,
            "apk_url": None,
            "app_name": decision.app_name or None,
            "package_name": decision.package_name or None,
            "input_tokens": None,
            "cached_input_tokens": None,
            "output_tokens": None,
            "reasoning_output_tokens": None,
            "total_tokens": None,
            "codex_result_json": json.dumps(
                make_decision_state(
                    {
                        "prompt": request.prompt,
                        "device_info": request_device_info,
                        "reference_image_name": requested_reference_image_name,
                        "reference_image_base64": requested_reference_image_base64,
                        "reference_attachments": requested_reference_attachments,
                        "reference_image_workspace_path": "",
                    },
                    decision,
                    request.prompt,
                ),
                ensure_ascii=False,
            ),
            "log": None,
            "normalized_prompt": decision.normalized_prompt,
            "build_request_prompt": decision.effective_user_prompt,
        }
        db.update_task(
            task_id,
            status=decision.status,
            message=decision.message,
            app_name=decision.app_name or None,
            package_name=decision.package_name or None,
            normalized_prompt=decision.normalized_prompt,
            build_request_prompt=decision.effective_user_prompt,
            codex_result_json=task["codex_result_json"],
        )
        ensure_default_app_llm_config(db, settings, task_id)
        db.log_event(
            task_id,
            actor="system",
            event_type="task_created",
            message_text="task created",
            payload={
                "task_id": task_id,
                "device_id": request.device_id,
                "phone_number": request.phone_number,
                "raw_prompt": request.prompt,
                "attachment_count": len(requested_reference_attachments),
            },
        )
        visible_user_prompt = (
            request.prompt
            if request.display_prompt is None
            else request.display_prompt
        )
        user_event_id = db.log_event(
            task_id,
            actor="user",
            event_type="user_message",
            message_text=visible_user_prompt,
            payload={
                "task_id": task_id,
                "device_id": request.device_id,
                "phone_number": request.phone_number,
                "raw_prompt": request.prompt,
                "display_prompt": visible_user_prompt,
                "attachment_count": len(requested_reference_attachments),
                "attachments": [
                    reference_attachment_event_payload(attachment)
                    for attachment in requested_reference_attachments
                ],
            },
        )
        if requested_reference_attachments:
            try:
                saved_requested_attachments = persist_reference_attachments_for_task(
                    db,
                    settings,
                    task,
                    requested_reference_attachments,
                    source="initial_request",
                    event_id=user_event_id,
                    fail_on_error=True,
                )
            except ValueError as exc:
                db.update_task(
                    task_id,
                    status="Error",
                    message=f"첨부 파일 저장 실패: {exc}",
                )
                failed_task = db.get_task(task_id)
                if failed_task:
                    log_task_status_event(db, failed_task, event_type="task_error")
                raise HTTPException(status_code=400, detail=f"attachment save failed: {exc}") from exc
            if saved_requested_attachments:
                requested_reference_attachments = saved_requested_attachments
                task["reference_attachments"] = saved_requested_attachments
                first_saved_reference = first_reference_image_attachment(saved_requested_attachments)
                task["reference_image_workspace_path"] = first_saved_reference.get("workspace_path") or ""
                task["reference_image_base64"] = ""
                task["codex_result_json"] = json.dumps(
                    make_decision_state(task, decision, request.prompt),
                    ensure_ascii=False,
                )
                db.update_task(task_id, codex_result_json=task["codex_result_json"])
        log_task_status_event(db, task)
        log_package_name_event(
            db,
            task_id,
            package_name=str(task.get("package_name") or ""),
            app_name=str(task.get("app_name") or ""),
            event_type="package_name_selected",
        )
        db.log_event(
            task_id,
            actor="assistant",
            event_type="assistant_message",
            message_text=decision.message,
            payload=build_assistant_response_payload(decision),
        )
        if decision.mode == "build":
            try:
                workspace_path, project_path = build_task_workspace(settings, task)
            except Exception as exc:
                db.update_task(
                    task_id,
                    status="Error",
                    message=f"workspace 준비 실패: {exc}",
                )
                failed_task = db.get_task(task_id)
                if failed_task:
                    log_task_status_event(db, failed_task, event_type="task_error")
                raise HTTPException(status_code=500, detail="workspace preparation failed") from exc

            db.update_task(
                task_id,
                workspace_path=str(workspace_path),
                project_path=str(project_path),
            )
            db.record_project_snapshot(
                task_id=task_id,
                revision_label=current_revision_label(project_path),
                source=decision.request_scope,
                workspace_path=str(workspace_path),
                project_path=str(project_path),
                request_summary=decision.effective_user_prompt,
            )
            runner.enqueue(task_id)

        return build_decision_response(task_id, decision)

    @app.get("/status/{task_id}")
    def get_status(
        task_id: str,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
        include_logs: bool = Query(default=False),
        include_timeline: bool = Query(default=True),
        timeline_after_event_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        db: Database = app.state.db
        settings: Settings = app.state.settings
        task = db.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail="task not found")
        if not is_task_access_allowed(task, device_id=device_id, phone_number=phone_number):
            raise HTTPException(status_code=404, detail="task not found")
        return serialize_task_for_status(
            db,
            task,
            settings.status_log_line_limit,
            include_logs=include_logs,
            include_timeline=include_timeline,
            timeline_after_event_id=timeline_after_event_id,
        )

    @app.post("/tasks/{task_id}/cancel")
    def cancel_task_endpoint(
        task_id: str,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        _ = user_id
        db: Database = app.state.db
        settings: Settings = app.state.settings
        runner: CodexTaskRunner = app.state.runner
        task = db.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail="task not found")
        if not is_task_access_allowed(task, device_id=device_id, phone_number=phone_number):
            raise HTTPException(status_code=404, detail="task not found")
        if is_cancelled_task_status(str(task.get("status") or "")):
            return serialize_task_for_status(db, task, settings.status_log_line_limit)
        if not is_cancellable_task_status(str(task.get("status") or "")):
            raise HTTPException(status_code=409, detail="task is not cancellable")
        updated_task = runner.cancel_task(task_id)
        return serialize_task_for_status(db, updated_task, settings.status_log_line_limit)

    @app.patch("/tasks/{task_id}")
    def update_task_metadata(
        task_id: str,
        request: TaskUpdateRequest,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        _ = user_id
        db: Database = app.state.db
        task = db.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail="task not found")
        if not is_task_access_allowed(task, device_id=device_id, phone_number=phone_number):
            raise HTTPException(status_code=404, detail="task not found")
        app_name = normalize_task_app_name(request.app_name)
        if not app_name:
            raise HTTPException(status_code=400, detail="app_name is required")
        previous_app_name = normalize_whitespace(str(task.get("app_name") or ""))
        update_fields: dict[str, Any] = {"app_name": app_name}
        updated_state_json = update_task_state_app_name(task, app_name)
        if updated_state_json is not None:
            update_fields["codex_result_json"] = updated_state_json
        db.update_task(task_id, **update_fields)
        db.log_event(
            task_id,
            actor="user",
            event_type="task_renamed",
            message_text=f"앱 이름 변경: {previous_app_name or '(미정)'} -> {app_name}",
            payload={
                "previous_app_name": previous_app_name,
                "app_name": app_name,
                "device_id": device_id or "",
                "phone_number": phone_number or "",
            },
        )
        updated_task = db.get_task(task_id)
        if not updated_task:
            raise HTTPException(status_code=404, detail="task not found")
        return serialize_task_summary(updated_task)

    @app.get("/tasks/{task_id}/usage")
    def get_task_usage(
        task_id: str,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        db: Database = app.state.db
        settings: Settings = app.state.settings
        task = db.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail="task not found")
        if not is_task_access_allowed(task, device_id=device_id, phone_number=phone_number):
            raise HTTPException(status_code=404, detail="task not found")
        return build_token_usage_response(
            settings=settings,
            task_id=task_id,
            usage=aggregate_task_token_usage(db, task),
        )

    @app.get("/usage/codex")
    def get_codex_usage(
        user_id: Optional[str] = Query(default=None),
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        db: Database = app.state.db
        settings: Settings = app.state.settings
        tasks = query_usage_tasks(
            db,
            user_id=user_id,
            device_id=device_id,
            phone_number=phone_number,
        )
        return build_token_usage_response(
            settings=settings,
            usage=aggregate_tasks_token_usage(db, tasks),
        )

    @app.post("/tasks/{task_id}/runtime-error")
    def report_runtime_error(
        task_id: str,
        request: RuntimeErrorReportRequest,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        db: Database = app.state.db
        task = db.get_task(task_id)
        if not task or not is_task_access_allowed(task, device_id=device_id, phone_number=phone_number):
            raise HTTPException(status_code=404, detail="task not found")
        reported_package_name = request.package_name.strip()
        expected_package_name = current_task_package_name(task)
        if expected_package_name and reported_package_name != expected_package_name:
            raise HTTPException(status_code=400, detail="package_name does not match task")
        summary = normalize_whitespace(request.summary)
        stack_trace = request.stack_trace.strip()
        db.log_event(
            task_id,
            actor="system",
            event_type="runtime_error_detected",
            message_text=summary,
            payload={
                "package_name": reported_package_name,
                "summary": summary,
                "stack_trace": stack_trace,
                "error_message": normalize_whitespace(request.error_message) if request.error_message else None,
                "report_kind": normalize_whitespace(request.report_kind) if request.report_kind else None,
                "device_id": device_id,
                "phone_number": phone_number,
            },
        )
        return {
            "task_id": task_id,
            "logged": True,
            "summary": summary,
        }

    @app.get("/apps/{task_id}/llm-config")
    def get_app_llm_config_endpoint(
        task_id: str,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        db: Database = app.state.db
        settings: Settings = app.state.settings
        task = db.get_task(task_id)
        if not task or not is_task_access_allowed(task, device_id=device_id, phone_number=phone_number):
            raise HTTPException(status_code=404, detail="task not found")
        config = db.get_app_llm_config(task_id)
        if not config:
            ensure_default_app_llm_config(db, settings, task_id)
            config = db.get_app_llm_config(task_id)
        if not config:
            raise HTTPException(status_code=404, detail="llm config not found")
        effective_config = app_llm_config_with_environment_key(
            config,
            settings,
            task_api_key=db.task_integration_environment(task_id).get(
                "APP_RUNTIME_OPENAI_API_KEY",
                "",
            ),
        )
        return {
            "task_id": task_id,
            "enabled": bool(effective_config.get("enabled")),
            "provider": config.get("provider") or "openai",
            "model": config.get("model") or "",
            "base_url": config.get("base_url") or "",
            "system_prompt": config.get("system_prompt") or "",
            "daily_request_limit": int(config.get("daily_request_limit") or 0),
            "daily_token_limit": int(config.get("daily_token_limit") or 0),
            "max_output_tokens": int(config.get("max_output_tokens") or 0),
            "temperature": float(config.get("temperature") or 0.0),
            "api_key_configured": bool(str(effective_config.get("api_key") or "").strip()),
        }

    @app.post("/apps/{task_id}/llm-config")
    def upsert_app_llm_config_endpoint(
        task_id: str,
        request: AppLlmConfigRequest,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        db: Database = app.state.db
        settings: Settings = app.state.settings
        task = db.get_task(task_id)
        if not task or not is_task_access_allowed(task, device_id=device_id, phone_number=phone_number):
            raise HTTPException(status_code=404, detail="task not found")
        existing = db.get_app_llm_config(task_id) or {}
        new_config = merge_app_llm_config_values(
            existing,
            enabled=request.enabled,
            provider=request.provider,
            model=request.model,
            api_key=request.api_key,
            base_url=request.base_url,
            system_prompt=request.system_prompt,
            daily_request_limit=request.daily_request_limit,
            daily_token_limit=request.daily_token_limit,
            max_output_tokens=request.max_output_tokens,
            temperature=request.temperature,
            settings=settings,
        )
        db.upsert_app_llm_config(task_id, new_config)
        db.log_event(
            task_id,
            actor="system",
            event_type="app_llm_config_updated",
            message_text=app_llm_config_event_message(new_config),
            payload=app_llm_config_event_payload(
                new_config,
                previous_config=existing,
                source="task_config_endpoint",
            ),
        )
        return get_app_llm_config_endpoint(task_id, device_id=device_id, phone_number=phone_number)

    @app.post("/apps/{task_id}/llm/respond")
    def app_llm_respond(task_id: str, request: AppLlmRuntimeRequest) -> dict[str, Any]:
        db: Database = app.state.db
        settings: Settings = app.state.settings
        task = db.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail="task not found")
        config = db.get_app_llm_config(task_id)
        if not config:
            ensure_default_app_llm_config(db, settings, task_id)
            config = db.get_app_llm_config(task_id)
        if not config:
            raise HTTPException(status_code=403, detail="app llm runtime disabled")
        config = app_llm_config_with_environment_key(
            config,
            settings,
            task_api_key=db.task_integration_environment(task_id).get(
                "APP_RUNTIME_OPENAI_API_KEY",
                "",
            ),
        )
        if not bool(config.get("enabled")):
            raise HTTPException(status_code=403, detail="app llm runtime disabled")

        expected_package_name = str(task.get("package_name") or "").strip()
        if expected_package_name and request.package_name.strip() != expected_package_name:
            db.log_event(
                task_id,
                actor="system",
                event_type="app_llm_request_rejected",
                message_text="package name mismatch",
                payload={
                    "reason": "package_name_mismatch",
                    "expected_package_name": expected_package_name,
                    "received_package_name": request.package_name.strip(),
                },
            )
            raise HTTPException(status_code=403, detail="package name mismatch")

        day_start = utc_day_start_iso()
        usage_snapshot = db.get_app_llm_daily_usage(task_id, day_prefix=day_start)
        daily_request_limit = int(config.get("daily_request_limit") or 0)
        daily_token_limit = int(config.get("daily_token_limit") or 0)
        if daily_request_limit > 0 and usage_snapshot["request_count"] >= daily_request_limit:
            db.log_event(
                task_id,
                actor="system",
                event_type="app_llm_quota_exceeded",
                message_text="daily request limit exceeded",
                payload={"request_count": usage_snapshot["request_count"], "daily_request_limit": daily_request_limit},
            )
            raise HTTPException(status_code=429, detail="daily request limit exceeded")
        if daily_token_limit > 0 and usage_snapshot["total_tokens"] >= daily_token_limit:
            db.log_event(
                task_id,
                actor="system",
                event_type="app_llm_quota_exceeded",
                message_text="daily token limit exceeded",
                payload={"total_tokens": usage_snapshot["total_tokens"], "daily_token_limit": daily_token_limit},
            )
            raise HTTPException(status_code=429, detail="daily token limit exceeded")

        runtime_instructions = build_app_runtime_instructions(config, request)
        request_event_id = db.log_event(
            task_id,
            actor="user",
            event_type="app_llm_request",
            message_text=request.user_message,
            payload={
                "package_name": request.package_name.strip(),
                "model": config.get("model") or "",
                "system_prompt": str(config.get("system_prompt") or ""),
                "runtime_instructions": runtime_instructions,
                "user_message": request.user_message,
                "context": request.context or "",
                "image_attached": bool(request.image_base64 and request.image_base64.strip()),
                "image_mime_type": request.image_mime_type or "",
            },
        )
        if request.image_base64 and request.image_base64.strip():
            runtime_image_mime_type = (request.image_mime_type or "image/jpeg").strip() or "image/jpeg"
            runtime_image_suffix = ".png" if runtime_image_mime_type.lower() == "image/png" else ".jpg"
            try:
                persist_reference_attachments_for_task(
                    db,
                    settings,
                    task,
                    [
                        {
                            "type": "image",
                            "mime_type": runtime_image_mime_type,
                            "name": f"app_llm_{utc_now_compact()}{runtime_image_suffix}",
                            "base64": request.image_base64,
                            "workspace_path": "",
                        }
                    ],
                    source="app_llm_runtime_request",
                    event_id=request_event_id,
                    fail_on_error=True,
                )
            except ValueError as exc:
                db.log_event(
                    task_id,
                    actor="system",
                    event_type="app_llm_request_rejected",
                    message_text=str(exc),
                    payload={
                        "request_event_id": request_event_id,
                        "error_type": "attachment_save_failed",
                        "error": str(exc),
                    },
                )
                raise HTTPException(status_code=400, detail="attached image could not be saved") from exc

        try:
            model_response = invoke_app_runtime_model(config, request)
        except ValueError as exc:
            db.record_app_llm_usage(
                task_id=task_id,
                package_name=request.package_name.strip(),
                input_tokens=None,
                output_tokens=None,
                total_tokens=None,
                status="configuration_error",
            )
            db.log_event(
                task_id,
                actor="system",
                event_type="app_llm_error",
                message_text=str(exc),
                payload={
                    "request_event_id": request_event_id,
                    "error_type": "configuration_error",
                    "error": str(exc),
                },
            )
            raise HTTPException(status_code=503, detail="app llm runtime unavailable") from exc
        except httpx.HTTPStatusError as exc:
            db.record_app_llm_usage(
                task_id=task_id,
                package_name=request.package_name.strip(),
                input_tokens=None,
                output_tokens=None,
                total_tokens=None,
                status=f"http_{exc.response.status_code}",
            )
            upstream_response_text = exc.response.text
            db.log_event(
                task_id,
                actor="system",
                event_type="app_llm_error",
                message_text=upstream_response_text or str(exc),
                payload={
                    "request_event_id": request_event_id,
                    "error_type": "upstream_http_error",
                    "status_code": exc.response.status_code,
                    "response_text": upstream_response_text,
                },
            )
            raise HTTPException(status_code=502, detail="upstream llm request failed") from exc
        except httpx.HTTPError as exc:
            db.record_app_llm_usage(
                task_id=task_id,
                package_name=request.package_name.strip(),
                input_tokens=None,
                output_tokens=None,
                total_tokens=None,
                status="network_error",
            )
            db.log_event(
                task_id,
                actor="system",
                event_type="app_llm_error",
                message_text=str(exc),
                payload={
                    "request_event_id": request_event_id,
                    "error_type": "network_error",
                    "error": str(exc),
                },
            )
            raise HTTPException(status_code=502, detail="upstream llm network error") from exc

        usage = model_response.get("usage") or {}
        total_tokens = int(usage.get("total_tokens") or 0)
        if daily_token_limit > 0 and usage_snapshot["total_tokens"] + total_tokens > daily_token_limit:
            db.record_app_llm_usage(
                task_id=task_id,
                package_name=request.package_name.strip(),
                input_tokens=int(usage.get("input_tokens") or 0),
                output_tokens=int(usage.get("output_tokens") or 0),
                total_tokens=total_tokens,
                status="token_limit_exceeded",
            )
            db.log_event(
                task_id,
                actor="system",
                event_type="app_llm_response_rejected",
                message_text=str(model_response.get("message") or ""),
                payload={
                    "request_event_id": request_event_id,
                    "error_type": "daily_token_limit_exceeded",
                    "usage": usage,
                    "raw_response": model_response.get("raw_response") or {},
                },
            )
            raise HTTPException(status_code=429, detail="daily token limit exceeded")

        db.record_app_llm_usage(
            task_id=task_id,
            package_name=request.package_name.strip(),
            input_tokens=int(usage.get("input_tokens") or 0),
            output_tokens=int(usage.get("output_tokens") or 0),
            total_tokens=total_tokens,
            status="success",
        )
        db.log_event(
            task_id,
            actor="system",
            event_type="app_llm_response",
            message_text=str(model_response.get("message") or ""),
            payload={
                "request_event_id": request_event_id,
                "package_name": request.package_name.strip(),
                "model": config.get("model") or "",
                "system_prompt": str(config.get("system_prompt") or ""),
                "runtime_instructions": runtime_instructions,
                "user_message": request.user_message,
                "context": request.context or "",
                "image_attached": bool(request.image_base64 and request.image_base64.strip()),
                "image_mime_type": request.image_mime_type or "",
                "input_tokens": int(usage.get("input_tokens") or 0),
                "output_tokens": int(usage.get("output_tokens") or 0),
                "total_tokens": total_tokens,
                "raw_response": model_response.get("raw_response") or {},
            },
        )
        return {
            "task_id": task_id,
            "message": str(model_response.get("message") or ""),
            "model": config.get("model") or "",
            "provider": config.get("provider") or "openai",
            "usage": usage,
            "daily_usage": {
                "request_count": usage_snapshot["request_count"] + 1,
                "total_tokens": usage_snapshot["total_tokens"] + total_tokens,
                "daily_request_limit": daily_request_limit,
                "daily_token_limit": daily_token_limit,
            },
        }

    @app.get("/apps/{task_id}/data/{collection}")
    def list_app_data_records(
        task_id: str,
        collection: str,
        package_name: str = Query(..., min_length=1),
        owner_id: Optional[str] = Query(default=None),
        include_deleted: bool = Query(default=False),
        limit: int = Query(default=100, ge=1, le=1000),
    ) -> dict[str, Any]:
        db: Database = app.state.db
        app_data_db: AppDataDatabase = app.state.app_data_db
        _, normalized_package_name = require_app_data_package(db, task_id, package_name)
        normalized_collection = normalize_app_data_collection(collection)
        records = app_data_db.list_records(
            task_id=task_id,
            package_name=normalized_package_name,
            collection=normalized_collection,
            owner_id=normalize_app_data_owner_id(owner_id),
            include_deleted=include_deleted,
            limit=limit,
        )
        return {
            "task_id": task_id,
            "package_name": normalized_package_name,
            "collection": normalized_collection,
            "records": records,
        }

    @app.post("/apps/{task_id}/data/{collection}")
    def create_app_data_record(
        task_id: str,
        collection: str,
        request: AppDataCreateRequest,
    ) -> dict[str, Any]:
        db: Database = app.state.db
        app_data_db: AppDataDatabase = app.state.app_data_db
        _, normalized_package_name = require_app_data_package(db, task_id, request.package_name)
        normalized_collection = normalize_app_data_collection(collection)
        record = app_data_db.create_record(
            task_id=task_id,
            package_name=normalized_package_name,
            collection=normalized_collection,
            owner_id=normalize_app_data_owner_id(request.owner_id),
            data=request.data,
        )
        return {"record": record}

    @app.get("/apps/{task_id}/data/{collection}/{record_id}")
    def get_app_data_record(
        task_id: str,
        collection: str,
        record_id: str,
        package_name: str = Query(..., min_length=1),
        include_deleted: bool = Query(default=False),
    ) -> dict[str, Any]:
        db: Database = app.state.db
        app_data_db: AppDataDatabase = app.state.app_data_db
        _, normalized_package_name = require_app_data_package(db, task_id, package_name)
        normalized_collection = normalize_app_data_collection(collection)
        record = app_data_db.get_record(
            task_id=task_id,
            package_name=normalized_package_name,
            collection=normalized_collection,
            record_id=record_id,
            include_deleted=include_deleted,
        )
        if not record:
            raise HTTPException(status_code=404, detail="record not found")
        return {"record": record}

    @app.patch("/apps/{task_id}/data/{collection}/{record_id}")
    def update_app_data_record(
        task_id: str,
        collection: str,
        record_id: str,
        request: AppDataUpdateRequest,
    ) -> dict[str, Any]:
        db: Database = app.state.db
        app_data_db: AppDataDatabase = app.state.app_data_db
        _, normalized_package_name = require_app_data_package(db, task_id, request.package_name)
        normalized_collection = normalize_app_data_collection(collection)
        record = app_data_db.update_record(
            task_id=task_id,
            package_name=normalized_package_name,
            collection=normalized_collection,
            record_id=record_id,
            owner_id=normalize_app_data_owner_id(request.owner_id),
            data=request.data,
            replace=request.replace,
        )
        if not record:
            raise HTTPException(status_code=404, detail="record not found")
        return {"record": record}

    @app.delete("/apps/{task_id}/data/{collection}/{record_id}")
    def delete_app_data_record(
        task_id: str,
        collection: str,
        record_id: str,
        package_name: str = Query(..., min_length=1),
    ) -> dict[str, Any]:
        db: Database = app.state.db
        app_data_db: AppDataDatabase = app.state.app_data_db
        _, normalized_package_name = require_app_data_package(db, task_id, package_name)
        normalized_collection = normalize_app_data_collection(collection)
        deleted = app_data_db.delete_record(
            task_id=task_id,
            package_name=normalized_package_name,
            collection=normalized_collection,
            record_id=record_id,
        )
        if not deleted:
            raise HTTPException(status_code=404, detail="record not found")
        return {
            "task_id": task_id,
            "package_name": normalized_package_name,
            "collection": normalized_collection,
            "record_id": record_id,
            "deleted": True,
        }

    def require_ui_revision(
        task_id: str,
        revision_label: str,
        *,
        device_id: Optional[str],
        phone_number: Optional[str],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        db: Database = app.state.db
        task = db.get_task(task_id)
        if not task or not is_task_access_allowed(
            task,
            device_id=device_id,
            phone_number=phone_number,
        ):
            raise HTTPException(status_code=404, detail="task not found")
        if not re.fullmatch(r"rev_\d{4}", revision_label):
            raise HTTPException(status_code=400, detail="invalid revision label")

        snapshot = db.get_project_snapshot(task_id, revision_label)
        if snapshot is None:
            current_project_value = normalize_whitespace(str(task.get("project_path") or ""))
            if current_project_value and current_revision_label(Path(current_project_value)) == revision_label:
                snapshot = {
                    "task_id": task_id,
                    "revision_label": revision_label,
                    "source": "current",
                    "workspace_path": task.get("workspace_path"),
                    "project_path": current_project_value,
                    "created_at": task.get("created_at"),
                }
            else:
                raise HTTPException(status_code=404, detail="revision not found")
        return task, snapshot

    def ui_editor_http_exception(exc: Exception) -> HTTPException:
        if isinstance(exc, UiEditorInputError):
            return HTTPException(status_code=400, detail=str(exc))
        if isinstance(exc, UiEditorSecurityError):
            return HTTPException(status_code=400, detail="unsafe XML or resource path")
        if isinstance(exc, UiEditorFileTooLargeError):
            return HTTPException(status_code=413, detail=str(exc))
        if isinstance(exc, UiEditorXmlError):
            return HTTPException(status_code=422, detail=str(exc))
        return HTTPException(status_code=500, detail="UI editor source inspection failed")

    def ui_editor_draft_response(db: Database, draft: dict[str, Any]) -> dict[str, Any]:
        return {
            **draft,
            "images": db.list_ui_editor_images(str(draft["draft_id"])),
        }

    def validated_ui_editor_drafts_for_chat(
        *,
        task: dict[str, Any],
        snapshot: dict[str, Any],
        revision_label: str,
    ) -> list[dict[str, Any]]:
        settings: Settings = app.state.settings
        db: Database = app.state.db
        source = resolve_revision_source(
            workspaces_root=settings.workspaces_root,
            task=task,
            snapshot=snapshot,
            revision_label=revision_label,
        )
        if not source.available or source.project_root is None:
            raise HTTPException(status_code=409, detail=source.reason)
        workspace = Path(str(task.get("workspace_path") or "")).resolve()
        if not workspace.is_dir() or not ensure_within_root(workspace, settings.workspaces_root.resolve()):
            raise HTTPException(status_code=409, detail="task workspace is unavailable")

        validated: list[dict[str, Any]] = []
        for draft in db.list_confirmed_ui_editor_drafts(
            task_id=str(task.get("task_id") or ""),
            base_revision_label=revision_label,
        ):
            if bool(draft["is_new_layout"]):
                raise HTTPException(status_code=409, detail="legacy editable UI draft is not supported")
            try:
                current_layout = load_layout_document(
                    source.project_root,
                    layout_name=str(draft["layout_name"]),
                    configuration=str(draft["configuration"]),
                )
            except FileNotFoundError as exc:
                raise HTTPException(status_code=409, detail="saved UI base layout is unavailable") from exc
            base_sha = str(current_layout["sha256"])
            if base_sha.lower() != str(draft["base_xml_sha256"]).lower():
                raise HTTPException(status_code=409, detail="saved UI is based on an older revision")
            if (
                str(draft.get("original_xml") or "") != str(current_layout["xml"])
                or str(draft.get("edited_xml") or "") != str(current_layout["xml"])
            ):
                raise HTTPException(status_code=409, detail="saved UI attempted to modify source XML")
            try:
                annotations = validate_ui_annotation_xml(
                    str(draft.get("annotation_xml") or ""),
                    task_id=str(task.get("task_id") or ""),
                    revision_label=revision_label,
                    layout_name=str(draft["layout_name"]),
                    configuration=str(draft["configuration"]),
                    base_xml_sha256=base_sha,
                )
            except (UiEditorInputError, UiEditorSecurityError, UiEditorFileTooLargeError, UiEditorXmlError) as exc:
                raise ui_editor_http_exception(exc) from exc

            images = db.list_ui_editor_images(str(draft["draft_id"]))
            for image in images:
                image_path = (workspace / str(image["workspace_path"])).resolve()
                if (
                    not ensure_within_root(image_path, workspace)
                    or not image_path.is_file()
                    or hashlib.sha256(image_path.read_bytes()).hexdigest() != str(image["sha256"])
                ):
                    raise HTTPException(status_code=409, detail="saved UI image is missing or changed")
            try:
                linked_images = linked_ui_annotation_images(annotations, images)
            except UiEditorInputError as exc:
                raise ui_editor_http_exception(exc) from exc
            validated.append({**draft, "annotations": annotations, "images": linked_images})
        return validated

    def save_ui_editor_preview(
        *,
        task: dict[str, Any],
        draft_id: str,
        preview_image_base64: Optional[str],
        immutable: bool = False,
    ) -> dict[str, Any]:
        settings: Settings = app.state.settings
        preview_base64 = normalize_reference_image_base64(preview_image_base64)
        if not preview_base64:
            return {"workspace_path": "", "sha256": "", "size_bytes": 0}
        if len(preview_base64) > (REFERENCE_IMAGE_MAX_SOURCE_BYTES * 4 // 3) + 16:
            raise UiEditorFileTooLargeError("preview image exceeds source size limit")
        try:
            preview_original = base64.b64decode(preview_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise UiEditorInputError("invalid preview image encoding") from exc
        preview_optimized = optimize_reference_image_bytes(preview_original)
        if preview_optimized.get("status") != "optimized":
            raise UiEditorInputError(str(preview_optimized.get("error_message") or "invalid preview"))
        workspace = Path(str(task.get("workspace_path") or "")).resolve()
        if not workspace.is_dir() or not ensure_within_root(workspace, settings.workspaces_root.resolve()):
            raise UiEditorDraftStateError("task workspace is unavailable")
        optimized_bytes = cast(bytes, preview_optimized["data"])
        filename = f"preview_{hashlib.sha256(optimized_bytes).hexdigest()}.jpg" if immutable else "preview.jpg"
        preview_relative = Path(".ui_editor_drafts") / draft_id / filename
        preview_target = (workspace / preview_relative).resolve()
        if not ensure_within_root(preview_target, workspace):
            raise UiEditorSecurityError("unsafe preview path")
        preview_target.parent.mkdir(parents=True, exist_ok=True)
        preview_target.write_bytes(optimized_bytes)
        return {
            "workspace_path": preview_relative.as_posix(),
            "sha256": hashlib.sha256(optimized_bytes).hexdigest(),
            "size_bytes": len(optimized_bytes),
        }

    @app.get("/tasks/{task_id}/ui/editor-context")
    def get_task_ui_editor_context(
        task_id: str,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        _ = user_id
        db: Database = app.state.db
        task = db.get_task(task_id)
        if not task or not is_task_access_allowed(
            task,
            device_id=device_id,
            phone_number=phone_number,
        ):
            raise HTTPException(status_code=404, detail="task not found")
        project_value = normalize_whitespace(str(task.get("project_path") or ""))
        if not project_value or not Path(project_value).is_dir():
            return {
                "task_id": task_id,
                "revision_label": "",
                "source_available": False,
                "has_saved_ui": False,
                "saved_draft_count": 0,
                "saved_at": "",
            }
        revision_label = current_revision_label(Path(project_value))
        source = resolve_revision_source(
            workspaces_root=app.state.settings.workspaces_root,
            task=task,
            snapshot=db.get_project_snapshot(task_id, revision_label) or {},
            revision_label=revision_label,
        )
        if not source.available:
            return {
                "task_id": task_id,
                "revision_label": revision_label,
                "source_available": False,
                "has_saved_ui": False,
                "saved_draft_count": 0,
                "saved_at": "",
            }
        drafts = db.list_confirmed_ui_editor_drafts(
            task_id=task_id,
            base_revision_label=revision_label,
        )
        return {
            "task_id": task_id,
            "revision_label": revision_label,
            "source_available": True,
            "has_saved_ui": bool(drafts),
            "saved_draft_count": len(drafts),
            "saved_at": max((str(draft.get("confirmed_at") or "") for draft in drafts), default=""),
        }

    def validate_ui_editor_draft_request(
        *,
        task: dict[str, Any],
        snapshot: dict[str, Any],
        revision_label: str,
        layout_name: str,
        request: UiEditorDraftRequest,
    ) -> tuple[str, str, list[dict[str, Any]]]:
        settings: Settings = app.state.settings
        source = resolve_revision_source(
            workspaces_root=settings.workspaces_root,
            task=task,
            snapshot=snapshot,
            revision_label=revision_label,
        )
        if not source.available or source.project_root is None:
            raise HTTPException(status_code=409, detail=source.reason)
        if not re.fullmatch(r"[a-fA-F0-9]{64}", request.base_xml_sha256):
            raise HTTPException(status_code=422, detail="invalid base XML SHA-256")
        if len(json.dumps(request.descriptions, ensure_ascii=False).encode("utf-8")) > 2 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="element descriptions are too large")
        if any(
            not isinstance(key, str)
            or not isinstance(value, str)
            or len(key) > 500
            for key, value in request.descriptions.items()
        ):
            raise HTTPException(status_code=422, detail="invalid element descriptions")

        try:
            original_bytes = validate_ui_draft_xml(
                request.original_xml,
                source_name=f"{layout_name}.original.xml",
            )
            validate_ui_draft_xml(
                request.edited_xml,
                source_name=f"{layout_name}.edited.xml",
            )
            layout_path = safe_layout_path(source.project_root, layout_name, request.configuration)
        except (UiEditorInputError, UiEditorSecurityError, UiEditorFileTooLargeError, UiEditorXmlError) as exc:
            raise ui_editor_http_exception(exc) from exc

        if request.is_new_layout:
            raise HTTPException(status_code=422, detail="visual annotations require an existing layout")
        try:
            authoritative = load_layout_document(
                source.project_root,
                layout_name=layout_name,
                configuration=request.configuration,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="layout not found") from exc
        authoritative_original = str(authoritative["xml"])
        authoritative_sha = str(authoritative["sha256"])
        if sha256_bytes(original_bytes) != authoritative_sha:
            raise HTTPException(status_code=409, detail="original XML does not match base revision")

        if request.base_xml_sha256.lower() != authoritative_sha.lower():
            raise HTTPException(status_code=409, detail="base XML changed; reload the revision")
        if request.original_xml != authoritative_original or request.edited_xml != authoritative_original:
            raise HTTPException(status_code=422, detail="visual annotation editor cannot modify source XML")
        try:
            annotations = validate_ui_annotation_xml(
                request.annotation_xml,
                task_id=str(task.get("task_id") or ""),
                revision_label=revision_label,
                layout_name=layout_name,
                configuration=request.configuration,
                base_xml_sha256=authoritative_sha,
            )
        except (UiEditorInputError, UiEditorSecurityError, UiEditorFileTooLargeError, UiEditorXmlError) as exc:
            raise ui_editor_http_exception(exc) from exc
        return authoritative_original, authoritative_sha, annotations

    @app.get("/tasks/{task_id}/revisions/{revision_label}/ui/drafts/{layout_name}")
    def get_ui_editor_draft_endpoint(
        task_id: str,
        revision_label: str,
        layout_name: str,
        configuration: str = Query(default="layout"),
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        _ = user_id
        db: Database = app.state.db
        require_ui_revision(
            task_id,
            revision_label,
            device_id=device_id,
            phone_number=phone_number,
        )
        draft = db.get_active_ui_editor_draft(
            task_id=task_id,
            base_revision_label=revision_label,
            layout_name=layout_name,
            configuration=configuration,
        )
        if draft is None:
            raise HTTPException(status_code=404, detail="UI editor draft not found")
        return ui_editor_draft_response(db, draft)

    @app.put("/tasks/{task_id}/revisions/{revision_label}/ui/drafts/{layout_name}")
    def save_ui_editor_draft_endpoint(
        task_id: str,
        revision_label: str,
        layout_name: str,
        request: UiEditorDraftRequest,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        _ = user_id
        db: Database = app.state.db
        task, snapshot = require_ui_revision(
            task_id,
            revision_label,
            device_id=device_id,
            phone_number=phone_number,
        )
        authoritative_original, authoritative_sha, annotations = validate_ui_editor_draft_request(
            task=task,
            snapshot=snapshot,
            revision_label=revision_label,
            layout_name=layout_name,
            request=request,
        )
        if request.draft_id and not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", request.draft_id):
            raise HTTPException(status_code=422, detail="invalid draft ID")
        try:
            draft, created = db.save_ui_editor_draft(
                task_id=task_id,
                base_revision_label=revision_label,
                layout_name=layout_name,
                configuration=request.configuration,
                base_xml_sha256=authoritative_sha,
                original_xml=authoritative_original,
                edited_xml=authoritative_original,
                annotation_xml=request.annotation_xml,
                descriptions=request.descriptions,
                is_new_layout=request.is_new_layout,
                draft_id=request.draft_id,
                expected_version=request.expected_version,
            )
        except UiEditorDraftConflictError as exc:
            detail: dict[str, Any] = {"message": "draft version conflict"}
            if exc.current is not None:
                detail["current"] = ui_editor_draft_response(db, exc.current)
            raise HTTPException(status_code=409, detail=detail) from exc
        except UiEditorDraftStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        db.log_event(
            task_id,
            actor="user",
            event_type="ui_editor_draft_created" if created else "ui_editor_draft_saved",
            message_text=(
                "UI 변경 표시를 저장했습니다."
                if created
                else "UI 변경 표시를 갱신했습니다."
            ),
            payload={
                "draft": draft,
                "original_xml": authoritative_original,
                "edited_xml": authoritative_original,
                "annotation_xml": request.annotation_xml,
                "annotations": annotations,
                "descriptions": request.descriptions,
            },
        )
        return ui_editor_draft_response(db, draft)

    def validated_draft_for_confirmation(
        *, task: dict[str, Any], snapshot: dict[str, Any], task_id: str,
        revision_label: str, draft_id: str, expected_version: int,
    ) -> dict[str, Any]:
        db: Database = app.state.db
        draft = db.get_ui_editor_draft(draft_id)
        if (
            draft is None
            or str(draft["task_id"]) != task_id
            or str(draft["base_revision_label"]) != revision_label
        ):
            raise HTTPException(status_code=404, detail="UI editor draft not found")
        if draft["status"] != "draft" or int(draft["version"]) != expected_version:
            raise HTTPException(
                status_code=409,
                detail={"message": "draft version conflict", "current": ui_editor_draft_response(db, draft)},
            )
        validated = validated_ui_editor_drafts_for_chat(
            task=task,
            snapshot=snapshot,
            revision_label=revision_label,
        )
        if not any(str(item["draft_id"]) == draft_id for item in validated):
            # The draft has not been confirmed yet, so validate its base and images explicitly.
            source = resolve_revision_source(
                workspaces_root=app.state.settings.workspaces_root,
                task=task,
                snapshot=snapshot,
                revision_label=revision_label,
            )
            if not source.available or source.project_root is None:
                raise HTTPException(status_code=409, detail=source.reason)
            if bool(draft["is_new_layout"]):
                layout_path = safe_layout_path(
                    source.project_root,
                    str(draft["layout_name"]),
                    str(draft["configuration"]),
                )
                if layout_path.exists():
                    raise HTTPException(status_code=409, detail="layout already exists in base revision")
                base_sha = sha256_bytes(str(draft["original_xml"]).encode("utf-8"))
            else:
                try:
                    base_sha = str(
                        load_layout_document(
                            source.project_root,
                            layout_name=str(draft["layout_name"]),
                            configuration=str(draft["configuration"]),
                        )["sha256"]
                    )
                except FileNotFoundError as exc:
                    raise HTTPException(status_code=409, detail="base layout is unavailable") from exc
            if base_sha.lower() != str(draft["base_xml_sha256"]).lower():
                raise HTTPException(status_code=409, detail="base XML changed; reload the revision")
            workspace = Path(str(task.get("workspace_path") or "")).resolve()
            images = db.list_ui_editor_images(draft_id)
            for image in images:
                image_path = (workspace / str(image["workspace_path"])).resolve()
                if (
                    not ensure_within_root(image_path, workspace)
                    or not image_path.is_file()
                    or hashlib.sha256(image_path.read_bytes()).hexdigest() != str(image["sha256"])
                ):
                    raise HTTPException(status_code=409, detail="UI editor image is missing or changed")
            try:
                draft_annotations = validate_ui_annotation_xml(
                    str(draft["annotation_xml"]),
                    task_id=task_id,
                    revision_label=revision_label,
                    layout_name=str(draft["layout_name"]),
                    configuration=str(draft["configuration"]),
                    base_xml_sha256=str(draft["base_xml_sha256"]),
                )
                linked_ui_annotation_images(draft_annotations, images)
            except (UiEditorInputError, UiEditorSecurityError, UiEditorFileTooLargeError, UiEditorXmlError) as exc:
                raise ui_editor_http_exception(exc) from exc
        return draft

    @app.post("/tasks/{task_id}/revisions/{revision_label}/ui/drafts/confirm")
    def confirm_ui_editor_drafts_endpoint(
        task_id: str, revision_label: str, request: UiEditorBatchConfirmRequest,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        _ = user_id
        db: Database = app.state.db
        task, snapshot = require_ui_revision(task_id, revision_label, device_id=device_id, phone_number=phone_number)
        ids = [item.draft_id for item in request.drafts]
        if len(set(ids)) != len(ids):
            raise HTTPException(status_code=422, detail="duplicate draft in confirmation batch")
        validated = [validated_draft_for_confirmation(
            task=task, snapshot=snapshot, task_id=task_id, revision_label=revision_label,
            draft_id=item.draft_id, expected_version=item.expected_version,
        ) for item in request.drafts]
        previews = []
        for item in request.drafts:
            try:
                preview = save_ui_editor_preview(task=task, draft_id=item.draft_id,
                    preview_image_base64=item.preview_image_base64, immutable=True)
            except (UiEditorInputError, UiEditorSecurityError, UiEditorFileTooLargeError) as exc:
                raise ui_editor_http_exception(exc) from exc
            if not preview["workspace_path"]:
                raise HTTPException(status_code=422, detail="every saved screen requires an annotated preview")
            previews.append({**preview, "draft_id": item.draft_id, "expected_version": item.expected_version})
        if not db.confirm_ui_editor_drafts(task_id=task_id, base_revision_label=revision_label, drafts=previews):
            raise HTTPException(status_code=409, detail="draft batch changed; reload before saving")
        confirmed = []
        for draft, preview in zip(validated, previews):
            current = db.get_ui_editor_draft(str(draft["draft_id"])) or draft
            db.log_event(task_id, actor="user", event_type="ui_editor_draft_confirmed",
                message_text="편집한 모든 화면의 UI 변경 표시를 함께 저장했습니다.", payload={
                    "draft": ui_editor_draft_response(db, current), "batch_draft_ids": ids,
                    "original_xml": current["original_xml"], "annotation_xml": current["annotation_xml"],
                    "annotations": validate_ui_annotation_xml(str(current["annotation_xml"]), task_id=task_id,
                        revision_label=revision_label, layout_name=str(current["layout_name"]),
                        configuration=str(current["configuration"]), base_xml_sha256=str(current["base_xml_sha256"])),
                    "descriptions": current["descriptions"], "images": db.list_ui_editor_images(str(current["draft_id"])),
                    "preview_workspace_path": preview["workspace_path"], "preview_sha256": preview["sha256"],
                    "preview_size_bytes": preview["size_bytes"],
                })
            confirmed.append(ui_editor_draft_response(db, current))
        return {"task_id": task_id, "status": "saved", "drafts": confirmed}

    @app.post("/tasks/{task_id}/revisions/{revision_label}/ui/drafts/{draft_id}/confirm")
    def confirm_ui_editor_draft_endpoint(
        task_id: str,
        revision_label: str,
        draft_id: str,
        request: UiEditorSubmitRequest,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        _ = user_id
        db: Database = app.state.db
        task, snapshot = require_ui_revision(
            task_id,
            revision_label,
            device_id=device_id,
            phone_number=phone_number,
        )
        draft = validated_draft_for_confirmation(
            task=task, snapshot=snapshot, task_id=task_id, revision_label=revision_label,
            draft_id=draft_id, expected_version=request.expected_version,
        )
        try:
            preview = save_ui_editor_preview(
                task=task,
                draft_id=draft_id,
                preview_image_base64=request.preview_image_base64,
            )
        except (UiEditorInputError, UiEditorSecurityError, UiEditorFileTooLargeError) as exc:
            raise ui_editor_http_exception(exc) from exc
        if not db.confirm_ui_editor_draft(
            draft_id,
            expected_version=request.expected_version,
            preview_workspace_path=str(preview["workspace_path"]),
            preview_sha256=str(preview["sha256"]),
            preview_size_bytes=int(preview["size_bytes"]),
        ):
            latest = db.get_ui_editor_draft(draft_id)
            raise HTTPException(
                status_code=409,
                detail={"message": "draft version conflict", "current": latest},
            )
        confirmed = db.get_ui_editor_draft(draft_id) or draft
        db.log_event(
            task_id,
            actor="user",
            event_type="ui_editor_draft_confirmed",
            message_text="UI 편집 내용을 저장했습니다.",
            payload={
                "draft": confirmed,
                "original_xml": confirmed["original_xml"],
                "annotation_xml": confirmed["annotation_xml"],
                "annotations": validate_ui_annotation_xml(
                    str(confirmed["annotation_xml"]),
                    task_id=task_id,
                    revision_label=revision_label,
                    layout_name=str(confirmed["layout_name"]),
                    configuration=str(confirmed["configuration"]),
                    base_xml_sha256=str(confirmed["base_xml_sha256"]),
                ),
                "descriptions": confirmed["descriptions"],
                "images": db.list_ui_editor_images(draft_id),
                "preview_workspace_path": preview["workspace_path"],
                "preview_sha256": preview["sha256"],
                "preview_size_bytes": preview["size_bytes"],
            },
        )
        return {
            "task_id": task_id,
            "status": "saved",
            "message": "UI 편집 내용을 저장했어요.",
            "draft": ui_editor_draft_response(db, confirmed),
        }

    @app.post("/tasks/{task_id}/revisions/{revision_label}/ui/drafts/{draft_id}/images")
    def upload_ui_editor_image(
        task_id: str,
        revision_label: str,
        draft_id: str,
        request: UiEditorImageRequest,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        _ = user_id
        settings: Settings = app.state.settings
        db: Database = app.state.db
        task, _ = require_ui_revision(
            task_id,
            revision_label,
            device_id=device_id,
            phone_number=phone_number,
        )
        draft = db.get_ui_editor_draft(draft_id)
        if (
            draft is None
            or str(draft["task_id"]) != task_id
            or str(draft["base_revision_label"]) != revision_label
        ):
            raise HTTPException(status_code=404, detail="UI editor draft not found")
        if draft["status"] != "draft":
            raise HTTPException(status_code=409, detail="submitted draft cannot receive images")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", request.image_id):
            raise HTTPException(status_code=422, detail="invalid image ID")
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,119}", request.resource_name):
            raise HTTPException(status_code=422, detail="invalid drawable resource name")
        normalized_base64 = normalize_reference_image_base64(request.base64)
        if len(normalized_base64) > (REFERENCE_IMAGE_MAX_SOURCE_BYTES * 4 // 3) + 16:
            raise HTTPException(status_code=413, detail="image exceeds source size limit")
        try:
            original_bytes = base64.b64decode(normalized_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(status_code=422, detail="invalid image encoding") from exc
        optimized = optimize_reference_image_bytes(original_bytes)
        if optimized.get("status") != "optimized":
            raise HTTPException(status_code=422, detail=str(optimized.get("error_message") or "invalid image"))
        stored_bytes = cast(bytes, optimized["data"])

        workspace = Path(str(task.get("workspace_path") or "")).resolve()
        root = settings.workspaces_root.resolve()
        if not workspace.is_dir() or not ensure_within_root(workspace, root):
            raise HTTPException(status_code=409, detail="task workspace is unavailable")
        relative_path = Path(".ui_editor_drafts") / draft_id / "images" / f"{request.resource_name}.jpg"
        target = (workspace / relative_path).resolve()
        if not ensure_within_root(target, workspace):
            raise HTTPException(status_code=400, detail="unsafe UI editor image path")
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        temporary.write_bytes(stored_bytes)
        temporary.replace(target)
        metadata = {
            "original_size_bytes": len(original_bytes),
            "stored_size_bytes": len(stored_bytes),
            "original_width": int(optimized.get("original_width") or 0),
            "original_height": int(optimized.get("original_height") or 0),
            "stored_width": int(optimized.get("stored_width") or 0),
            "stored_height": int(optimized.get("stored_height") or 0),
            "original_sha256": hashlib.sha256(original_bytes).hexdigest(),
            "stored_sha256": hashlib.sha256(stored_bytes).hexdigest(),
        }
        try:
            image = db.record_ui_editor_image(
                image_id=request.image_id,
                draft_id=draft_id,
                element_stable_id=request.element_stable_id,
                original_name=normalize_reference_image_name(request.original_name) or "ui_editor_image.jpg",
                mime_type="image/jpeg",
                resource_name=request.resource_name,
                workspace_path=relative_path.as_posix(),
                size_bytes=len(stored_bytes),
                sha256=metadata["stored_sha256"],
                metadata=metadata,
            )
        except UiEditorDraftConflictError as exc:
            raise HTTPException(status_code=409, detail="image ID conflict") from exc
        event_id = db.log_event(
            task_id,
            actor="user",
            event_type="ui_editor_image_saved",
            message_text="UI 편집에 사용할 이미지를 저장했습니다.",
            payload={"draft_id": draft_id, "image": image, "metadata": metadata},
        )
        db.record_task_attachment(
            task_id=task_id,
            event_id=event_id,
            source="ui_editor",
            kind="image",
            original_name=request.original_name,
            mime_type="image/jpeg",
            workspace_path=relative_path.as_posix(),
            absolute_path=str(target),
            size_bytes=len(stored_bytes),
            sha256=metadata["stored_sha256"],
            status="saved",
        )
        return {"image": image}

    @app.get(
        "/tasks/{task_id}/revisions/{revision_label}/ui/drafts/{draft_id}/images/{image_id}"
    )
    def get_ui_editor_image(
        task_id: str,
        revision_label: str,
        draft_id: str,
        image_id: str,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> Response:
        _ = user_id
        settings: Settings = app.state.settings
        db: Database = app.state.db
        task, _ = require_ui_revision(
            task_id,
            revision_label,
            device_id=device_id,
            phone_number=phone_number,
        )
        draft = db.get_ui_editor_draft(draft_id)
        image = next(
            (item for item in db.list_ui_editor_images(draft_id) if item["image_id"] == image_id),
            None,
        )
        if (
            draft is None
            or str(draft["task_id"]) != task_id
            or str(draft["base_revision_label"]) != revision_label
            or image is None
        ):
            raise HTTPException(status_code=404, detail="UI editor image not found")
        workspace = Path(str(task.get("workspace_path") or "")).resolve()
        image_path = (workspace / str(image["workspace_path"])).resolve()
        if (
            not ensure_within_root(workspace, settings.workspaces_root.resolve())
            or not ensure_within_root(image_path, workspace)
            or not image_path.is_file()
        ):
            raise HTTPException(status_code=404, detail="UI editor image not found")
        content = image_path.read_bytes()
        if hashlib.sha256(content).hexdigest() != str(image["sha256"]):
            raise HTTPException(status_code=409, detail="UI editor image changed on disk")
        return Response(content=content, media_type="image/jpeg")

    @app.post(
        "/tasks/{task_id}/revisions/{revision_label}/ui/drafts/{draft_id}/submit",
        status_code=202,
    )
    def submit_ui_editor_draft(
        task_id: str,
        revision_label: str,
        draft_id: str,
        request: UiEditorSubmitRequest,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        _ = user_id
        settings: Settings = app.state.settings
        db: Database = app.state.db
        runner: CodexTaskRunner = app.state.runner
        task, snapshot = require_ui_revision(
            task_id,
            revision_label,
            device_id=device_id,
            phone_number=phone_number,
        )
        if is_generate_blocked_task_status(str(task.get("status") or "")):
            raise HTTPException(status_code=409, detail="task already in progress")
        draft = db.get_ui_editor_draft(draft_id)
        if (
            draft is None
            or str(draft["task_id"]) != task_id
            or str(draft["base_revision_label"]) != revision_label
        ):
            raise HTTPException(status_code=404, detail="UI editor draft not found")
        if draft["status"] != "draft" or int(draft["version"]) != request.expected_version:
            raise HTTPException(
                status_code=409,
                detail={"message": "draft version conflict", "current": ui_editor_draft_response(db, draft)},
            )
        source = resolve_revision_source(
            workspaces_root=settings.workspaces_root,
            task=task,
            snapshot=snapshot,
            revision_label=revision_label,
        )
        if not source.available or source.project_root is None:
            raise HTTPException(status_code=409, detail=source.reason)
        if bool(draft["is_new_layout"]):
            layout_path = safe_layout_path(
                source.project_root,
                str(draft["layout_name"]),
                str(draft["configuration"]),
            )
            if layout_path.exists():
                raise HTTPException(status_code=409, detail="layout already exists in base revision")
            base_sha = sha256_bytes(str(draft["original_xml"]).encode("utf-8"))
        else:
            try:
                current_layout = load_layout_document(
                    source.project_root,
                    layout_name=str(draft["layout_name"]),
                    configuration=str(draft["configuration"]),
                )
            except FileNotFoundError as exc:
                raise HTTPException(status_code=409, detail="base layout is unavailable") from exc
            base_sha = str(current_layout["sha256"])
        if base_sha.lower() != str(draft["base_xml_sha256"]).lower():
            raise HTTPException(status_code=409, detail="base XML changed; reload the revision")
        original_task_fields = {
            "status": str(task.get("status") or ""),
            "message": str(task.get("message") or ""),
            "project_path": task.get("project_path"),
            "apk_path": task.get("apk_path"),
            "apk_url": task.get("apk_url"),
            "build_request_prompt": task.get("build_request_prompt"),
            "codex_result_json": task.get("codex_result_json"),
            "log": task.get("log"),
        }
        reserved = db.update_task_if_status(
            task_id,
            {original_task_fields["status"].lower()},
            status="Queued",
            message="UI 편집 Revision을 준비하고 있어요.",
        )
        if not reserved:
            raise HTTPException(status_code=409, detail="task already in progress")

        def release_task_reservation() -> None:
            db.update_task_if_status(
                task_id,
                {"queued"},
                **original_task_fields,
            )

        if not db.transition_ui_editor_draft(
            draft_id,
            expected_status="draft",
            status="preparing",
            expected_version=request.expected_version,
        ):
            latest = db.get_ui_editor_draft(draft_id)
            release_task_reservation()
            raise HTTPException(
                status_code=409,
                detail={"message": "draft version conflict", "current": latest},
            )

        workspace = Path(str(task.get("workspace_path") or "")).resolve()
        submission_committed = False
        try:
            preview = save_ui_editor_preview(
                task=task,
                draft_id=draft_id,
                preview_image_base64=request.preview_image_base64,
            )
            preview_workspace_path = str(preview["workspace_path"])

            images = db.list_ui_editor_images(draft_id)
            for image in images:
                image_path = (workspace / str(image["workspace_path"])).resolve()
                if (
                    not ensure_within_root(image_path, workspace)
                    or not image_path.is_file()
                    or hashlib.sha256(image_path.read_bytes()).hexdigest() != str(image["sha256"])
                ):
                    raise UiEditorDraftStateError("UI editor image is missing or changed")
            source_context = collect_ui_editor_source_context(source.project_root)
            annotations = validate_ui_annotation_xml(
                str(draft["annotation_xml"]),
                task_id=task_id,
                revision_label=revision_label,
                layout_name=str(draft["layout_name"]),
                configuration=str(draft["configuration"]),
                base_xml_sha256=str(draft["base_xml_sha256"]),
            )
            linked_images = linked_ui_annotation_images(annotations, images)
            project_path, generated_revision_label = create_followup_project_revision(
                workspace,
                source.project_root,
                settings.base_project_path,
            )
            package_name = current_task_package_name(task)
            app_name = current_task_app_name(task)
            apply_project_defaults(project_path, task_id, app_name, package_name)
            codex_prompt, codex_input = build_ui_editor_codex_prompt(
                task_id=task_id,
                base_revision_label=revision_label,
                generated_revision_label=generated_revision_label,
                layout_name=str(draft["layout_name"]),
                configuration=str(draft["configuration"]),
                original_xml=str(draft["original_xml"]),
                annotation_xml=str(draft["annotation_xml"]),
                annotations=annotations,
                preview_workspace_path=preview_workspace_path,
                package_name=package_name,
                app_name=app_name,
                source_context=source_context,
                images=linked_images,
            )
            with (workspace / "prompt.md").open("a", encoding="utf-8") as prompt_file:
                prompt_file.write("\n\n" + codex_prompt)
            task_state = load_task_state_payload(task)
            task_state.update(
                {
                    "task_operation": "ui_editor_revision",
                    "ui_editor_draft_id": draft_id,
                    "ui_editor_base_revision": revision_label,
                    "ui_editor_generated_revision": generated_revision_label,
                }
            )
            db.record_project_snapshot(
                task_id=task_id,
                revision_label=generated_revision_label,
                source="ui_editor",
                workspace_path=str(workspace),
                project_path=str(project_path),
                request_summary=f"{draft['layout_name']} 화면 UI 편집",
            )
            if not db.transition_ui_editor_draft(
                draft_id,
                expected_status="preparing",
                status="submitting",
                preview_workspace_path=preview_workspace_path,
                preview_sha256=str(preview["sha256"]),
                preview_size_bytes=int(preview["size_bytes"]),
                generated_revision_label=generated_revision_label,
                submitted_at=utc_now_iso(),
            ):
                raise UiEditorDraftStateError("draft submission state changed")
            db.log_event(
                task_id,
                actor="user",
                event_type="ui_editor_submitted",
                message_text="UI 편집 내용을 새 버전으로 제출했습니다.",
                payload={
                    "draft_id": draft_id,
                    "version": request.expected_version,
                    "base_revision_label": revision_label,
                    "generated_revision_label": generated_revision_label,
                    "original_xml": draft["original_xml"],
                    "annotation_xml": draft["annotation_xml"],
                    "annotations": annotations,
                    "preview_workspace_path": preview_workspace_path,
                    "preview_sha256": preview["sha256"],
                    "preview_size_bytes": preview["size_bytes"],
                },
            )
            db.log_event(
                task_id,
                actor="system",
                event_type="ui_editor_codex_input",
                message_text="UI 편집 변경 자료를 Codex에 전달했습니다.",
                payload=codex_input,
            )
            db.update_task(
                task_id,
                status="Queued",
                message="UI 편집 내용을 새 버전에 반영할 준비가 되었어요.",
                project_path=str(project_path),
                apk_path=None,
                apk_url=None,
                build_request_prompt=f"{draft['layout_name']} 화면 UI 편집",
                codex_result_json=json.dumps(task_state, ensure_ascii=False),
                log=None,
                input_tokens=None,
                cached_input_tokens=None,
                output_tokens=None,
                reasoning_output_tokens=None,
                total_tokens=None,
            )
            queued_task = db.get_task(task_id)
            if queued_task:
                log_task_status_event(db, queued_task)
            runner.enqueue(task_id)
            submission_committed = True
        except (binascii.Error, ValueError) as exc:
            db.transition_ui_editor_draft(draft_id, expected_status="preparing", status="draft")
            if not submission_committed:
                release_task_reservation()
            raise HTTPException(status_code=422, detail="invalid preview image encoding") from exc
        except (UiEditorInputError, UiEditorSecurityError, UiEditorFileTooLargeError) as exc:
            db.transition_ui_editor_draft(draft_id, expected_status="preparing", status="draft")
            if not submission_committed:
                release_task_reservation()
            raise ui_editor_http_exception(exc) from exc
        except UiEditorDraftStateError as exc:
            restored = db.transition_ui_editor_draft(draft_id, expected_status="preparing", status="draft")
            if not restored:
                db.transition_ui_editor_draft(draft_id, expected_status="submitting", status="failed")
            if not submission_committed:
                release_task_reservation()
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except Exception:
            restored = db.transition_ui_editor_draft(draft_id, expected_status="preparing", status="draft")
            if not restored:
                db.transition_ui_editor_draft(draft_id, expected_status="submitting", status="failed")
            if not submission_committed:
                release_task_reservation()
            raise
        submitted = db.get_ui_editor_draft(draft_id)
        return {
            "task_id": task_id,
            "status": "Queued",
            "message": "UI 편집 내용을 새 버전에 반영하고 있어요.",
            "draft": ui_editor_draft_response(db, submitted or draft),
        }

    @app.get("/tasks/{task_id}/revisions/{revision_label}/ui/layouts")
    def list_revision_ui_layouts(
        task_id: str,
        revision_label: str,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        _ = user_id
        settings: Settings = app.state.settings
        task, snapshot = require_ui_revision(
            task_id,
            revision_label,
            device_id=device_id,
            phone_number=phone_number,
        )
        try:
            source = resolve_revision_source(
                workspaces_root=settings.workspaces_root,
                task=task,
                snapshot=snapshot,
                revision_label=revision_label,
            )
            layouts = list_layout_documents(source.project_root) if source.available and source.project_root else []
        except (UiEditorInputError, UiEditorSecurityError, UiEditorFileTooLargeError, UiEditorXmlError) as exc:
            raise ui_editor_http_exception(exc) from exc
        return {
            "task_id": task_id,
            "revision_label": revision_label,
            "source_available": source.available,
            "unavailable_reason": source.reason,
            "layouts": layouts,
        }

    @app.get("/tasks/{task_id}/revisions/{revision_label}/ui/layouts/{layout_name}")
    def get_revision_ui_layout(
        task_id: str,
        revision_label: str,
        layout_name: str,
        configuration: str = Query(default="layout"),
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        _ = user_id
        settings: Settings = app.state.settings
        task, snapshot = require_ui_revision(
            task_id,
            revision_label,
            device_id=device_id,
            phone_number=phone_number,
        )
        try:
            source = resolve_revision_source(
                workspaces_root=settings.workspaces_root,
                task=task,
                snapshot=snapshot,
                revision_label=revision_label,
            )
            if not source.available or source.project_root is None:
                raise HTTPException(status_code=409, detail=source.reason)
            layout = load_layout_document(
                source.project_root,
                layout_name=layout_name,
                configuration=configuration,
            )
        except HTTPException:
            raise
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="layout not found") from exc
        except (UiEditorInputError, UiEditorSecurityError, UiEditorFileTooLargeError, UiEditorXmlError) as exc:
            raise ui_editor_http_exception(exc) from exc
        return {
            "task_id": task_id,
            "revision_label": revision_label,
            "source_available": True,
            **layout,
        }

    @app.get("/tasks/{task_id}/revisions/{revision_label}/ui/resource")
    def get_revision_ui_resource(
        task_id: str,
        revision_label: str,
        resource_path: str = Query(..., min_length=1),
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> Response:
        _ = user_id
        settings: Settings = app.state.settings
        task, snapshot = require_ui_revision(
            task_id,
            revision_label,
            device_id=device_id,
            phone_number=phone_number,
        )
        try:
            source = resolve_revision_source(
                workspaces_root=settings.workspaces_root,
                task=task,
                snapshot=snapshot,
                revision_label=revision_label,
            )
            if not source.available or source.project_root is None:
                raise HTTPException(status_code=409, detail=source.reason)
            content, media_type = load_resource_bytes(source.project_root, resource_path)
        except HTTPException:
            raise
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="resource not found") from exc
        except (UiEditorInputError, UiEditorSecurityError, UiEditorFileTooLargeError, UiEditorXmlError) as exc:
            raise ui_editor_http_exception(exc) from exc
        return Response(content=content, media_type=media_type)

    @app.get("/tasks/{task_id}/revisions")
    def list_task_revisions(
        task_id: str,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        db: Database = app.state.db
        task = db.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail="task not found")
        if not is_task_access_allowed(task, device_id=device_id, phone_number=phone_number):
            raise HTTPException(status_code=404, detail="task not found")
        snapshots = db.list_project_snapshots(task_id)
        if not snapshots and task.get("workspace_path") and task.get("project_path"):
            snapshots = [
                {
                    "snapshot_id": "",
                    "task_id": task_id,
                    "revision_label": current_revision_label(Path(str(task.get("project_path")))),
                    "source": "current",
                    "workspace_path": task.get("workspace_path"),
                    "project_path": task.get("project_path"),
                    "created_at": task.get("created_at"),
                }
            ]
        events = db.list_events(task_id)
        revisions = [
            serialize_project_revision(
                task,
                snapshot,
                request_summary=revision_request_summary(task, snapshot, events),
            )
            for snapshot in snapshots
        ]
        return {"task_id": task_id, "revisions": revisions}

    @app.post("/tasks/{task_id}/revisions/{revision_label}/branch", status_code=202)
    def branch_task_revision(
        task_id: str,
        revision_label: str,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        _ = user_id
        db: Database = app.state.db
        settings: Settings = app.state.settings
        runner: CodexTaskRunner = app.state.runner
        source_task = db.get_task(task_id)
        if not source_task:
            raise HTTPException(status_code=404, detail="task not found")
        if not is_task_access_allowed(source_task, device_id=device_id, phone_number=phone_number):
            raise HTTPException(status_code=404, detail="task not found")

        normalized_revision_label = normalize_whitespace(revision_label)
        if not re.fullmatch(r"rev_\d{4}", normalized_revision_label):
            raise HTTPException(status_code=400, detail="invalid revision label")
        snapshot = db.get_project_snapshot(task_id, normalized_revision_label)
        if snapshot is None:
            current_project_value = normalize_whitespace(str(source_task.get("project_path") or ""))
            if current_project_value and current_revision_label(Path(current_project_value)) == normalized_revision_label:
                snapshot = {
                    "task_id": task_id,
                    "revision_label": normalized_revision_label,
                    "source": "current",
                    "workspace_path": source_task.get("workspace_path"),
                    "project_path": current_project_value,
                    "created_at": source_task.get("created_at"),
                }
            else:
                raise HTTPException(status_code=404, detail="revision not found")

        source_workspace_path = Path(str(snapshot.get("workspace_path") or "")).resolve()
        source_project_path = Path(str(snapshot.get("project_path") or "")).resolve()
        if (
            not source_workspace_path.exists()
            or not source_workspace_path.is_dir()
            or not source_project_path.exists()
            or not source_project_path.is_dir()
            or not ensure_within_root(source_project_path, source_workspace_path)
        ):
            raise HTTPException(status_code=409, detail="revision source is unavailable")

        current_project_value = normalize_whitespace(str(source_task.get("project_path") or ""))
        if current_project_value and Path(current_project_value).resolve() == source_project_path:
            if is_generate_blocked_task_status(str(source_task.get("status") or "")):
                raise HTTPException(status_code=409, detail="current revision is still being updated")

        now = utc_now_iso()
        app_name = current_task_app_name(source_task) or infer_project_app_name(source_project_path)
        package_name = current_task_package_name(source_task) or infer_project_package_name(source_project_path)
        version_name = revision_version_name(normalized_revision_label)
        branch_prompt = f"{app_name or '앱'} {version_name} 버전에서 독립적으로 분기된 작업"
        branch_origin = {
            "source_task_id": task_id,
            "source_revision_label": normalized_revision_label,
            "source_snapshot_id": str(snapshot.get("snapshot_id") or ""),
        }
        branch_message = (
            f"{version_name} 버전에서 새 Task를 만들었어요. "
            "선택한 버전을 복사하고 APK를 준비하고 있어요."
        )
        source_conversation_state = build_task_conversation_state(source_task)
        inherited_prebuild_requirements = [
            dict(item)
            for item in source_conversation_state.get("latest_prebuild_requirements", [])
            if isinstance(item, dict)
        ][:8]
        branch_state = {
            "status": "queued",
            "tool": "build",
            "message": branch_message,
            "request_scope": "existing_app_modification",
            "task_operation": "branch_rebuild",
            "branch_origin": branch_origin,
            "conversation_state": {
                "initial_user_prompt": branch_prompt,
                "latest_effective_user_prompt": branch_prompt,
                "app_name": app_name,
                "generated_app_name": app_name,
                "package_name": package_name,
                "build_success": False,
                "request_scope": "existing_app_modification",
                "awaiting_confirmation": False,
                "awaiting_prompt_review": False,
                "suppress_initial_prompt_bubble": True,
                "branch_origin": branch_origin,
                "latest_prebuild_requirements": inherited_prebuild_requirements,
            },
            "prebuild_requirements": inherited_prebuild_requirements,
            "recent_messages": [],
        }

        def build_branched_task(candidate_task_id: str) -> dict[str, Any]:
            return {
                "task_id": candidate_task_id,
                "user_id": str(source_task.get("user_id") or effective_owner_id(device_id or "", phone_number)),
                "device_id": normalize_whitespace(device_id or str(source_task.get("device_id") or "")),
                "phone_number": normalize_whitespace(phone_number or str(source_task.get("phone_number") or "")) or None,
                "prompt": branch_prompt,
                "status": "Queued",
                "message": branch_message,
                "workspace_path": None,
                "project_path": None,
                "apk_path": None,
                "apk_url": None,
                "app_name": app_name,
                "package_name": package_name,
                "normalized_prompt": branch_prompt,
                "build_request_prompt": branch_prompt,
                "input_tokens": None,
                "cached_input_tokens": None,
                "output_tokens": None,
                "reasoning_output_tokens": None,
                "total_tokens": None,
                "codex_result_json": json.dumps(branch_state, ensure_ascii=False),
                "log": None,
                "created_at": now,
                "updated_at": now,
            }

        branched_task_id, branched_task = db.create_task_with_generated_id(build_branched_task)
        source_llm_config = db.get_app_llm_config(task_id)
        if source_llm_config:
            db.upsert_app_llm_config(branched_task_id, source_llm_config)
            db.log_event(
                branched_task_id,
                actor="system",
                event_type="app_llm_config_initialized",
                message_text=app_llm_config_event_message(source_llm_config),
                payload=app_llm_config_event_payload(source_llm_config, source="branched_task"),
            )
        else:
            ensure_default_app_llm_config(db, settings, branched_task_id)
        inherited_credentials = db.list_task_integration_credentials(task_id)
        for credential in inherited_credentials:
            db.upsert_task_integration_credential(
                task_id=branched_task_id,
                requirement_id=str(credential.get("requirement_id") or ""),
                credential_name=str(credential.get("credential_name") or ""),
                credential_value=str(credential.get("credential_value") or ""),
                source_event_id=None,
            )
        db.log_event(
            branched_task_id,
            actor="system",
            event_type="task_branched",
            message_text=branch_message,
            payload={
                **branch_origin,
                "branched_task_id": branched_task_id,
                "copied_conversation_history": False,
                "copied_attachments": False,
                "copied_app_data": False,
                "copied_integration_credentials": len(inherited_credentials),
            },
        )
        db.log_event(
            task_id,
            actor="system",
            event_type="task_branched_out",
            message_text=f"{version_name} 버전에서 새 Task가 생성되었어요.",
            payload={
                "branched_task_id": branched_task_id,
                "source_revision_label": normalized_revision_label,
            },
        )
        queued_task = db.get_task(branched_task_id)
        if queued_task:
            log_task_status_event(db, queued_task)
        runner.enqueue(branched_task_id)
        return serialize_task_for_status(
            db,
            db.get_task(branched_task_id) or branched_task,
            settings.status_log_line_limit,
        )

    @app.get("/tasks")
    def list_tasks_endpoint(
        user_id: Optional[str] = Query(default=None),
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
    ) -> dict[str, list[dict[str, Any]]]:
        db: Database = app.state.db
        if not any((device_id, phone_number, user_id)):
            raise HTTPException(status_code=400, detail="device_id or phone_number is required")
        tasks = db.query_tasks(user_id=user_id, device_id=device_id, phone_number=phone_number)
        return {"tasks": [serialize_task_summary(task) for task in tasks]}

    @app.get("/tasks/{task_id}/attachments/{attachment_id}")
    def download_task_attachment(
        task_id: str,
        attachment_id: str,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> FileResponse:
        _ = user_id
        db: Database = app.state.db
        settings: Settings = app.state.settings
        if not (str(device_id or "").strip() or str(phone_number or "").strip()):
            raise HTTPException(status_code=404, detail="attachment not found")
        task = db.get_task(task_id)
        if not task or not is_task_access_allowed(task, device_id=device_id, phone_number=phone_number):
            raise HTTPException(status_code=404, detail="attachment not found")
        attachment = db.get_task_attachment(task_id, attachment_id)
        if not attachment or str(attachment.get("status") or "") != "saved":
            raise HTTPException(status_code=404, detail="attachment not found")

        workspace_root = Path(
            str(task.get("workspace_path") or task_workspace_root_for(settings, task))
        ).resolve()
        path_value = str(
            attachment.get("absolute_path")
            or attachment.get("workspace_path")
            or ""
        ).strip()
        if not path_value:
            raise HTTPException(status_code=404, detail="attachment not found")
        attachment_path = Path(path_value)
        if not attachment_path.is_absolute():
            attachment_path = workspace_root / attachment_path
        attachment_path = attachment_path.resolve()
        if not ensure_within_root(attachment_path, workspace_root):
            raise HTTPException(status_code=403, detail="invalid attachment path")
        if not attachment_path.exists() or not attachment_path.is_file():
            raise HTTPException(status_code=404, detail="attachment not found")

        return FileResponse(
            attachment_path,
            media_type=str(attachment.get("mime_type") or "application/octet-stream"),
            filename=str(attachment.get("original_name") or attachment_path.name),
        )

    @app.get("/tasks/{task_id}/apk-download-status", response_model=ApkDownloadStatusResponse)
    def apk_download_status(
        task_id: str,
        request_id: uuid.UUID = Query(...),
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        task = app.state.db.get_task_access_identity(task_id)
        if (not task or not ((device_id or "").strip() or (phone_number or "").strip())
                or not is_task_access_allowed(task, device_id=device_id, phone_number=phone_number)):
            raise HTTPException(status_code=404, detail="task not found")
        return app.state.apk_preparation.snapshot(task_id, str(request_id))

    @app.get("/download/{task_id}")
    def download_apk(
        task_id: str,
        device_id: Optional[str] = Query(default=None),
        phone_number: Optional[str] = Query(default=None),
        user_id: Optional[str] = Query(default=None),
        artifact_path: Optional[str] = Query(default=None),
        download_request_id: Optional[uuid.UUID] = Query(default=None),
    ) -> FileResponse:
        db: Database = app.state.db
        runner: CodexTaskRunner = app.state.runner
        task = db.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail="task not found")
        if not is_task_access_allowed(task, device_id=device_id, phone_number=phone_number):
            raise HTTPException(status_code=404, detail="task not found")
        request_id = str(download_request_id or uuid.uuid4())
        tracker: ApkPreparationProgress = app.state.apk_preparation
        lease = tracker.begin(task_id, request_id)
        logger = logging.getLogger("uvicorn.error")
        logger.info("APK download received task_id=%s request_id=%s", task_id, request_id)
        db.log_event(task_id, actor="system", event_type="apk_download_received",
                     message_text=APK_PREPARATION_MESSAGES["received"], payload={"request_id": request_id})

        def feedback(stage: str) -> None:
            if tracker.advance(lease, stage):
                logger.info("APK preparation task_id=%s request_id=%s stage=%s", task_id, request_id, stage)
                db.log_event(task_id, actor="system", event_type="apk_preparation_progress",
                             message_text=APK_PREPARATION_MESSAGES[stage],
                             payload={"request_id": request_id, "stage": stage})

        try:
            feedback("checking")
            if not task.get("workspace_path"):
                raise HTTPException(status_code=404, detail="apk not available")
            workspace_path = Path(task["workspace_path"])
            apk_path_value = normalize_whitespace(str(artifact_path or task.get("apk_path") or ""))
            if not apk_path_value:
                raise HTTPException(status_code=404, detail="apk not available")
            apk_path = Path(apk_path_value)
            if not apk_path.is_absolute():
                apk_path = workspace_path / apk_path
            apk_path = apk_path.resolve()
            if not ensure_within_root(apk_path, workspace_path):
                raise HTTPException(status_code=403, detail="invalid apk path")
            if not apk_path.exists() or apk_path.suffix.lower() != ".apk":
                raise HTTPException(status_code=404, detail="apk not found")
            project_path = project_path_for_apk_artifact(task, db.list_project_snapshots(task_id), apk_path)
            if project_path is not None:
                try:
                    apk_path = runner.prepare_saved_revision_apk(
                        task, workspace_path.resolve(), project_path, on_progress=feedback)
                except Exception as exc:
                    db.log_event(task_id, actor="system", event_type="apk_install_contract_failed",
                                 message_text="설치 가능한 APK 준비에 실패했습니다.",
                                 payload={"artifact_path": artifact_path or "", "project_path": str(project_path),
                                          "error": str(exc)})
                    raise HTTPException(status_code=409, detail="installable apk preparation failed") from exc
            feedback("ready")
        except Exception:
            feedback("failed")
            raise

        db.log_event(
            task_id,
            actor="system",
            event_type="apk_download_requested",
            message_text=f"APK 다운로드 요청: {apk_path.name}",
            payload={
                "apk_path": str(apk_path),
                "artifact_path": artifact_path or "",
                "size_bytes": apk_path.stat().st_size,
                "device_id": device_id or "",
                "phone_number": phone_number or "",
            },
        )
        return FileResponse(
            apk_path,
            media_type="application/vnd.android.package-archive",
            filename=apk_path.name,
        )

    return app


app = create_app()


# Warning: exposing this server beyond localhost/private networks requires proper authentication,
# TLS, and download authorization checks. The sample implementation intentionally keeps auth out
# of scope for a minimal local/private deployment.
