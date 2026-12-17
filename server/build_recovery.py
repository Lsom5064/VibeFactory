"""Diagnosis and bounded repair policy shared by all final Android build stages."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

try:
    from .lint_recovery import INFRASTRUCTURE_ERROR, diagnose_lint_failure, render_lint_repair_prompt
except ImportError:
    from lint_recovery import INFRASTRUCTURE_ERROR, diagnose_lint_failure, render_lint_repair_prompt


STAGE_NAMES = {
    "identity": "앱의 기본 설정", "ui_catalog": "화면 안내 구성",
    "lint": "앱 코드 검사", "build": "설치 파일 생성", "artifact": "설치 파일 최종 검사",
    "codex": "앱 기능 구현", "startup": "앱 시작·화면 복원 검사",
}
TRANSIENT_ERROR = re.compile(
    r"connection (?:reset|timed out)|read timed out|temporary failure in name resolution|"
    r"http.*\b(?:429|502|503|504)\b|gradle build daemon disappeared", re.I,
)


@dataclass(frozen=True)
class BuildDiagnostic:
    stage: str
    category: str
    action: str
    fingerprint: str
    detail: str


def diagnose_build_failure(stage: str, detail: str, *, timed_out: bool = False) -> BuildDiagnostic:
    clean = re.sub(r"\x1b\[[0-9;]*m", "", detail).strip()
    normalized = re.sub(r":\d+(?::\d+)?", ":#", clean)
    normalized = re.sub(r"\(\d+,\s*\d+\)", "(#)", normalized)
    fingerprint = hashlib.sha256((stage + "|" + " ".join(normalized.split())).encode()).hexdigest()
    source = diagnose_lint_failure(clean)
    category, action = "unknown", "diagnose"
    if timed_out:
        category, action = "time_limit", "stop"
    elif re.search(r"signing|keystore|signature verification|apksigner|서명", clean, re.I):
        category, action = "signing", "stop"
    elif "Startup verification requires the server's JDK 17 runtime" in clean:
        category, action = "environment", "stop"
    elif stage == "startup" and "VibeFactory startup verification is offline" in clean:
        category, action = "source", "repair"
    elif TRANSIENT_ERROR.search(clean) and not re.search(r"outofmemory|heap space|no space|permission denied", clean, re.I):
        category, action = "transient", "retry"
    elif INFRASTRUCTURE_ERROR.search(clean) or "BaseProject:" in clean:
        category, action = "environment", "stop"
    elif source.category == "source":
        category, action, fingerprint = "source", "repair", stage + ":" + source.fingerprint
    elif stage in {"identity", "ui_catalog", "codex", "startup"}:
        category, action = "configuration", "repair"
    elif stage == "artifact":
        category, action = "artifact", "retry"
    elif not clean:
        action = "stop"
    return BuildDiagnostic(stage, category, action, fingerprint, clean)


def render_build_repair_prompt(original_prompt: str, diagnostic: BuildDiagnostic, attempt: int,
                               report_path: str) -> str:
    rules = render_lint_repair_prompt(original_prompt, (diagnostic.detail,), attempt)
    rules = rules.replace("서버 최종 Android lint에서 발견한 소스 오류를 수정하세요.",
                          f"서버 최종 빌드의 {STAGE_NAMES.get(diagnostic.stage, diagnostic.stage)} 단계 실패 원인을 조사하고 복구하세요.")
    return rules + f"""

파일과 진단을 대조해 근본 원인을 확인한 뒤 해당 범위 안에서 복구하세요.
XML 구문, Manifest의 앱별 선언, 화면 안내 카탈로그, Kotlin/Java/리소스 오류도 조사 대상입니다.
시작 검사 실패에서는 Application/Activity 초기화, 실제 XML inflate와 부모 LayoutParams,
UI 구성요소 초기화 순서, 화면 복원, 네트워크 불가 상태를 확인하세요.
검사를 비활성화하거나 서버 소유 테스트를 수정·삭제해 통과시키면 안 됩니다.
서버 소유 설정과 런타임은 서버가 복원합니다. 기능·검증 기준을 줄이거나 환경 제약을 우회하지 마세요.
원인이 인증, SDK, 서명, 외부 서비스 또는 빌드 설정이라 허용된 소스로 고칠 수 없다면 명시하세요.
마지막에 다음 JSON을 {report_path} 에 기록하세요. 이 보고서만으로 성공 처리되지는 않습니다.
{{"outcome":"repaired 또는 needs_environment 또는 not_repairable", "cause":"확인한 원인", "changes":"수정 내용 또는 해결하지 못한 이유"}}
"""


def recovery_stop_message(reason: str, attempts: int) -> str:
    reasons = {
        "environment": "서버 도구·접근 권한 또는 외부 연결 설정을 확인해야 해서 자동 복구를 멈췄어요.",
        "signing": "앱 서명 설정을 확인해야 해서 자동 복구를 멈췄어요.",
        "unchanged_errors": "수정 후에도 같은 오류가 반복되어 자동 복구를 멈췄어요.",
        "attempt_limit": "자동 수정 횟수 안에 검증을 통과하지 못했어요.",
        "time_limit": "자동 복구에 사용할 수 있는 시간이 지나 작업을 멈췄어요.",
        "repair_engine_failed": "오류를 수정하는 작업 엔진을 완료하지 못해 자동 복구를 멈췄어요.",
        "validation_guard": "복구 과정에서 보호해야 할 설정이 바뀌어 자동 복구를 멈췄어요.",
        "unknown": "실패 원인과 안전한 수정 방법을 확정하지 못해 자동 복구를 멈췄어요.",
        "not_repairable": "현재 자동 수정 범위에서 해결할 수 없는 원인을 확인했어요.",
        "disabled": "현재 서버에서 자동 복구가 비활성화되어 있어요.",
    }
    return f"자동 수정 {attempts}회 진행. " + reasons.get(reason, reasons["unknown"]) + " 요청 내용과 생성한 코드는 보존되어 있어요."
