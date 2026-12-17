from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class IntegrationDefinition:
    integration_id: str
    title: str
    requirement_type: str
    execution_location: str
    environment_groups: tuple[tuple[str, ...], ...]
    client_build_environment: tuple[str, ...]
    setup_steps: tuple[str, ...]
    setup_url: str
    security_note: str
    setup_owner: str = "researcher"
    participant_credential_environment: str = ""
    participant_setup_steps: tuple[str, ...] = ()
    credential_pattern: str = ""
    package_allowlist_environment: str = ""
    supported: bool = True
    provider_id: str = ""
    client_config_transport: str = "environment"


EXTERNAL_CREDENTIAL_ENV_KEYS = (
    "APP_RUNTIME_OPENAI_API_KEY",
    "GOOGLE_MAPS_API_KEY",
    "GOOGLE_MAPS_ALLOWED_PACKAGES",
    "GOOGLE_OAUTH_CLIENT_ID",
    "GOOGLE_OAUTH_CLIENT_SECRET",
    "FIREBASE_CONFIG_JSON",
    "OPENWEATHER_API_KEY",
    "DATA_GO_KR_SERVICE_KEY",
    "SENDGRID_API_KEY",
    "AWS_SES_ACCESS_KEY_ID",
    "AWS_SES_SECRET_ACCESS_KEY",
    "TWILIO_ACCOUNT_SID",
    "TWILIO_AUTH_TOKEN",
    "SOLAPI_API_KEY",
    "SOLAPI_API_SECRET",
    "TOSS_PAYMENTS_CLIENT_KEY",
    "TOSS_PAYMENTS_SECRET_KEY",
    "KAKAO_NATIVE_APP_KEY",
    "KAKAO_REST_API_KEY",
    "NAVER_MAP_CLIENT_ID",
    "NAVER_CLIENT_ID",
    "NAVER_CLIENT_SECRET",
    "YOUTUBE_API_KEY",
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
)


INTEGRATION_CATALOG: tuple[IntegrationDefinition, ...] = (
    IntegrationDefinition(
        integration_id="openai",
        title="OpenAI API",
        requirement_type="server_api_key",
        execution_location="server_proxy",
        environment_groups=(("APP_RUNTIME_OPENAI_API_KEY",),),
        client_build_environment=(),
        setup_steps=(
            "OpenAI Platform에서 프로젝트를 만들고 API 키를 발급합니다.",
            "결제 수단과 프로젝트 사용량 한도를 설정합니다.",
            "서버의 APP_RUNTIME_OPENAI_API_KEY에 등록한 뒤 서버를 다시 시작합니다.",
        ),
        setup_url="https://platform.openai.com/api-keys",
        security_note="서버에 등록된 키로 VibeFactory 서버가 대신 호출하며, 참가자에게 키 발급·등록을 요청하거나 생성 앱에 키를 넣지 않습니다.",
        setup_owner="researcher",
        credential_pattern=r"sk-[A-Za-z0-9_-]{10,}",
    ),
    IntegrationDefinition(
        integration_id="google_maps_platform",
        title="Google Maps Platform",
        requirement_type="android_api_key",
        execution_location="client_build",
        environment_groups=(("GOOGLE_MAPS_API_KEY",),),
        client_build_environment=("GOOGLE_MAPS_API_KEY",),
        setup_steps=(
            "Google Cloud 프로젝트를 만들고 결제 계정을 연결합니다.",
            "Maps SDK for Android와 필요한 Places API 또는 Routes API를 활성화합니다.",
            "API 키를 만든 뒤 Android 앱 제한에 패키지명 {package_name}과 VibeFactory 배포 서명 SHA를 등록합니다.",
            "API 제한에는 실제로 사용할 Maps API만 선택합니다.",
            "서버의 GOOGLE_MAPS_API_KEY에 키를 등록하고 GOOGLE_MAPS_ALLOWED_PACKAGES에 패키지명을 추가한 뒤 서버를 다시 시작합니다.",
        ),
        setup_url="https://developers.google.com/maps/documentation/android-sdk/get-api-key",
        security_note="Android 키는 APK에 포함될 수 있으므로 패키지명, 서명 SHA, API 제한이 반드시 필요합니다.",
        setup_owner="researcher",
        package_allowlist_environment="GOOGLE_MAPS_ALLOWED_PACKAGES",
    ),
    IntegrationDefinition(
        integration_id="firebase",
        title="Firebase",
        requirement_type="cloud_project",
        execution_location="provider_sdk",
        environment_groups=(("FIREBASE_CONFIG_JSON",),),
        client_build_environment=(),
        setup_steps=(
            "Firebase Console에서 프로젝트와 Android 앱을 생성합니다.",
            "생성 앱의 패키지명을 등록하고 google-services.json을 발급합니다.",
            "Authentication, Firestore, Storage 또는 FCM 중 필요한 서비스만 활성화합니다.",
            "보안 규칙과 사용량 한도를 검토한 뒤 FIREBASE_CONFIG_JSON 경로로 등록합니다.",
        ),
        setup_url="https://firebase.google.com/docs/android/setup",
        security_note="설정 파일 자체보다 Firestore와 Storage 보안 규칙을 잘못 여는 것이 더 큰 위험입니다.",
        supported=False,
    ),
    IntegrationDefinition(
        integration_id="supabase",
        title="Supabase",
        requirement_type="cloud_project",
        execution_location="provider_sdk",
        environment_groups=(("SUPABASE_URL",), ("SUPABASE_ANON_KEY",)),
        client_build_environment=(),
        setup_steps=(
            "Supabase에서 프로젝트를 만들고 데이터 저장 위치를 확인합니다.",
            "앱에서 사용할 테이블과 Authentication 제공자를 구성합니다.",
            "모든 테이블에 Row Level Security 정책을 만들고 익명 사용자의 허용 범위를 제한합니다.",
            "프로젝트 URL과 anon key만 클라이언트용 설정에 등록하고 service role key는 서버에만 보관합니다.",
        ),
        setup_url="https://supabase.com/docs/guides/getting-started/quickstarts/kotlin",
        security_note="service role key는 APK에 포함하면 안 되며, RLS가 없는 anon key 사용도 허용하면 안 됩니다.",
        supported=False,
    ),
    IntegrationDefinition(
        integration_id="google_oauth",
        title="Google 계정 OAuth",
        requirement_type="oauth",
        execution_location="server_oauth",
        environment_groups=(("GOOGLE_OAUTH_CLIENT_ID",), ("GOOGLE_OAUTH_CLIENT_SECRET",)),
        client_build_environment=(),
        setup_steps=(
            "Google Cloud에서 OAuth 동의 화면을 구성합니다.",
            "필요한 API와 최소 범위만 활성화하고 OAuth 클라이언트를 발급합니다.",
            "테스트 사용자를 등록하고 검증이 필요한 민감 범위인지 확인합니다.",
            "클라이언트 ID와 비밀 값은 서버의 전용 OAuth 설정에 등록합니다.",
        ),
        setup_url="https://developers.google.com/identity/protocols/oauth2",
        security_note="참가자의 비밀번호를 받지 않고 공식 OAuth 동의 화면과 사용자별 토큰을 사용해야 합니다.",
        supported=False,
    ),
    IntegrationDefinition(
        integration_id="weather",
        provider_id="openweather",
        title="OpenWeather",
        requirement_type="server_api_key",
        execution_location="client_build",
        environment_groups=(("OPENWEATHER_API_KEY",),),
        client_build_environment=("OPENWEATHER_API_KEY",),
        client_config_transport="build_config",
        setup_steps=(
            "OpenWeather 개발자 계정을 만듭니다.",
            "호출량과 상업적 이용 조건을 확인한 뒤 API 키를 발급합니다.",
            "키를 서버의 OPENWEATHER_API_KEY에 등록합니다.",
        ),
        setup_url="https://openweathermap.org/api",
        security_note="입력한 연구용 키는 연구 기록과 Task 설정에 저장되며 생성 앱 빌드에 사용됩니다.",
        setup_owner="participant",
        participant_credential_environment="OPENWEATHER_API_KEY",
        participant_setup_steps=(
            "OpenWeather 개발자 계정을 만들고 사용할 API 상품을 선택합니다.",
            "호출량과 비용 조건을 확인한 뒤 연구용 API 키를 발급합니다.",
        ),
        credential_pattern=r"[A-Fa-f0-9]{16,64}",
    ),
    IntegrationDefinition(
        integration_id="public_data_portal",
        title="공공데이터포털 API",
        requirement_type="server_api_key",
        execution_location="client_build",
        environment_groups=(("DATA_GO_KR_SERVICE_KEY",),),
        client_build_environment=("DATA_GO_KR_SERVICE_KEY",),
        client_config_transport="build_config",
        setup_steps=(
            "공공데이터포털 계정을 만들고 사용할 API의 활용 신청을 합니다.",
            "승인 상태, 일일 호출 한도, 응답 형식을 확인합니다.",
            "발급된 일반 인증키를 DATA_GO_KR_SERVICE_KEY에 등록합니다.",
        ),
        setup_url="https://www.data.go.kr/",
        security_note="입력한 연구용 인증키는 연구 기록과 Task 설정에 저장되며 생성 앱 빌드에 사용됩니다.",
        setup_owner="participant",
        participant_credential_environment="DATA_GO_KR_SERVICE_KEY",
        participant_setup_steps=(
            "공공데이터포털에 가입하고 사용할 API의 활용 신청을 합니다.",
            "승인이 완료되면 발급된 일반 인증키를 확인합니다.",
        ),
        credential_pattern=r"[^\s]{10,4096}",
    ),
    IntegrationDefinition(
        integration_id="email_delivery",
        provider_id="sendgrid",
        title="SendGrid",
        requirement_type="server_credential",
        execution_location="server_adapter",
        environment_groups=(("SENDGRID_API_KEY",),),
        client_build_environment=(),
        setup_steps=(
            "SendGrid 계정을 준비합니다.",
            "발신 주소나 도메인을 인증하고 테스트 또는 운영 발송 제한을 확인합니다.",
            "발급 자격증명을 서버에만 등록하고 예약 발송 작업도 서버에서 실행합니다.",
        ),
        setup_url="https://www.twilio.com/docs/sendgrid",
        security_note="SMTP 비밀번호와 발송 API 키는 APK에 포함하면 안 됩니다.",
        supported=False,
    ),
    IntegrationDefinition(
        integration_id="sms_delivery",
        provider_id="twilio",
        title="Twilio",
        requirement_type="server_credential",
        execution_location="server_adapter",
        environment_groups=(("TWILIO_ACCOUNT_SID",), ("TWILIO_AUTH_TOKEN",)),
        client_build_environment=(),
        setup_steps=(
            "Twilio 계정을 준비하고 발신번호 인증을 완료합니다.",
            "API 키와 비밀 값을 발급하고 발송 한도와 비용 알림을 설정합니다.",
            "자격증명은 서버 전용 설정에 등록합니다.",
        ),
        setup_url="https://www.twilio.com/docs/messaging/quickstart",
        security_note="발송 자격증명은 서버에만 두고 사용자별 발송량을 제한해야 합니다.",
        supported=False,
    ),
    IntegrationDefinition(
        integration_id="payments",
        provider_id="toss_payments",
        title="Toss Payments",
        requirement_type="payment_account",
        execution_location="server_adapter",
        environment_groups=(("TOSS_PAYMENTS_CLIENT_KEY",), ("TOSS_PAYMENTS_SECRET_KEY",)),
        client_build_environment=(),
        setup_steps=(
            "결제 제공자에 가맹점 또는 테스트 계정을 만듭니다.",
            "클라이언트 키와 서버 비밀 키를 각각 발급합니다.",
            "결제 승인과 취소는 서버에서 처리하고 웹훅 검증을 설정합니다.",
        ),
        setup_url="https://docs.tosspayments.com/guides/v2/get-started/payment-flow",
        security_note="비밀 키를 APK에 넣으면 안 되며 결제 성공 여부는 서버 승인 결과로 판단해야 합니다.",
        supported=False,
    ),
    IntegrationDefinition(
        integration_id="kakao_platform",
        title="Kakao Developers",
        requirement_type="provider_account",
        execution_location="mixed",
        environment_groups=(("KAKAO_NATIVE_APP_KEY",),),
        client_build_environment=("KAKAO_NATIVE_APP_KEY",),
        setup_steps=(
            "Kakao Developers에서 애플리케이션을 등록합니다.",
            "Android 플랫폼에 생성 앱 패키지명과 키 해시를 등록합니다.",
            "사용할 제품과 동의 항목을 활성화하고 네이티브 앱 키를 등록합니다.",
        ),
        setup_url="https://developers.kakao.com/docs/ko/tutorial/start",
        security_note="REST 비밀 값과 사용자 토큰은 서버에서 관리하고 필요한 제품만 활성화합니다.",
        supported=False,
    ),
    IntegrationDefinition(
        integration_id="naver_platform",
        title="NAVER Developers / Maps",
        requirement_type="provider_account",
        execution_location="mixed",
        environment_groups=(("NAVER_MAP_CLIENT_ID", "NAVER_CLIENT_ID"),),
        client_build_environment=("NAVER_MAP_CLIENT_ID",),
        setup_steps=(
            "NAVER Developers 또는 Naver Cloud Platform에서 애플리케이션을 등록합니다.",
            "사용할 API와 Android 패키지 정보를 등록합니다.",
            "클라이언트 ID와 비밀 값은 용도에 따라 앱 빌드와 서버 설정으로 분리합니다.",
        ),
        setup_url="https://developers.naver.com/docs/common/openapiguide/appregister.md",
        security_note="클라이언트 비밀 값은 APK에 넣지 않습니다.",
        supported=False,
    ),
    IntegrationDefinition(
        integration_id="youtube_data",
        title="YouTube Data API",
        requirement_type="server_api_key",
        execution_location="server_adapter",
        environment_groups=(("YOUTUBE_API_KEY",),),
        client_build_environment=(),
        setup_steps=(
            "Google Cloud 프로젝트에서 YouTube Data API v3를 활성화합니다.",
            "API 키 또는 사용자 데이터가 필요하면 OAuth 클라이언트를 발급합니다.",
            "일일 할당량을 확인하고 서버 설정에 등록합니다.",
        ),
        setup_url="https://developers.google.com/youtube/v3/getting-started",
        security_note="검색 키와 사용자 계정 OAuth 토큰을 구분해서 관리해야 합니다.",
        supported=False,
    ),
)


CATALOG_BY_ID = {item.integration_id: item for item in INTEGRATION_CATALOG}
CATALOG_BY_PROVIDER_ID = {item.provider_id or item.integration_id: item for item in INTEGRATION_CATALOG}


def integration_catalog_prompt() -> str:
    """Describe installed adapters without prescribing one for an app category."""
    return "\n".join(
        f"- provider_id={item.provider_id or item.integration_id}: {item.title}; "
        f"adapter={'available' if item.supported else 'not available'}"
        for item in INTEGRATION_CATALOG
    )


PUBLIC_DATA_ACCESS_POLICY = """
Data acquisition policy:
- Determine what data the requested behavior actually needs before selecting a source, transport or provider. API access is not mandatory. Do not map an app category to a vendor or require credentials merely because the app displays external information.
- Consider local/user-supplied data, public JSON/XML/RSS/CSV/downloads, public HTML page extraction, and authenticated APIs. Preserve the user's chosen source and automatic/manual behavior. When the source is an ordinary implementation choice, let the coding agent choose and verify a suitable source instead of asking the user to choose a vendor, API or parsing library.
- Public page extraction is supported as app-side HTTP retrieval and parsing (capability=public_web, access_method=public_web, execution_location=android_app). No API key or new server deployment is required just to read permitted public HTML. Public non-HTML responses use public_http. Record source_urls when known and a concrete implementation_plan, including how the source will be verified if not yet known.
- The coding agent must check the actual response, requested fields and source suitability before claiming success. A page requiring JavaScript rendering is not evidence that a plain HTTP parser can retrieve the data. Missing or blocked data must produce an honest unavailable/retry state, not fabricated values or silent substitution of manual input.
- Respect the source's access conditions, robots directives and request limits. Cache results and use bounded retrieval/retries appropriate to the feature. Do not bypass authentication, access controls, CAPTCHAs or paywalls; do not collect private data without the required access.
- A continuously running collector, arbitrary per-app backend deployment, authenticated private source or unavailable browser automation is not supplied by public_web. Determine whether a real missing capability is needed; do not claim it exists or remove the requested behavior to hide that gap.
- Ask a source/behavior question only when a material user-visible requirement cannot be determined or preserved. The lack of an API key alone is not a blocker when the requested data can actually be obtained by another permitted method.
""".strip()

# Shared by initial specification and code-aware follow-up analysis. These are
# existing runtime capabilities, not permission to deploy a new shared service.
PREBUILD_REQUIREMENTS_POLICY = f"""
Pre-build requirement policy (applies to the entire agreed app after this change):
- Return a complete current prebuild_requirements snapshot, including still-used integrations. An empty array explicitly means none. Remove requirements for features the user excluded; never revive them from old conversation text.
- Classify actual requested behavior, not keywords, brand comparisons, UI labels, historical mentions, or explicitly excluded features. Local display and computation do not by themselves require remote services or external accounts.
- Ordinary implementation is not an external prerequisite. Local CRUD, calculations, filtering, charts and recording history from user entries or available responses can be implemented in app code. Simple shared records can use the existing VibeDataClient server API. Known public HTTP endpoints without credentials can use VibeHttpClient.
- Reusing an existing VibeFactory runtime is implementation work, not provisioning a new backend. Describe the concrete reuse plan with access_method=existing_runtime, execution_location=android_app_and_existing_server, type=backend or data_source, capability=local_app or shared_records, resolution=implementation, and empty provider_id/source_urls. This describes only the app-to-existing-server contract; it does not assert that external credentials are configured. Keep any actual provider credential requirements as separate catalog entries (the current VibeLlmClient proxy uses provider_id=openai). Do not invent an unsupported custom backend prerequisite merely to preserve an existing runtime call.
- OpenAI-powered app features use VibeLlmClient and the server-managed OpenAI credential. Never ask participants to issue, register, provide or approve an OpenAI API key, account or billing setup. Consult server_capabilities for availability. If unavailable, report the server-owned dependency as provider_id=openai; server configuration is not a participant choice. Do not place its credential question in questions or assistant_reply.
- Delegate ordinary technical decisions to the coding agent: Android APIs, available built-in sensors, sensor fusion/filtering/calibration, game physics, layouts, algorithms, storage implementation, permission request flows, and reasonable tuning defaults. Do not ask users to choose APIs, sensors with equivalent behavior, thresholds, or implementation steps when their intended behavior is already clear.
- Choose a suitable implementation and conservative defaults for reversible technical policies such as on-device notification scheduling, refresh/retry intervals, caching, and permission handling. Put the selected behavior in the editable specification and acceptance criteria instead of asking a non-developer to select a framework or approve an implementation policy. Preserve explicit user constraints; do not silently change the requested behavior.
- Android framework facilities and on-device libraries use access_method=local, execution_location=android_app, and capability=local_app. They are not access_method=existing_runtime, which is reserved for calls to the existing VibeFactory server. On-device scheduling is ordinary implementation, not a new server scheduler or an external service to register.
- Built-in hardware reported in device_info is available, not missing external equipment. Reading an available accelerometer/camera and implementing its lifecycle or permission flow is local_app implementation. Only unavailable required hardware, privileged access, or a genuinely different user-visible control scheme may require a question. Do not replace a requested interaction merely to avoid implementing it.
- For such work, omit a prerequisite or use resolution=implementation with a concrete implementation_plan and capability=local_app, shared_records, public_http, or public_web. Preserve this plan in the app specification and acceptance criteria. Do not require the user to prepare a backend just to program these features.
- These capabilities do NOT include deploying arbitrary per-app server code, always-on collectors/schedulers, private external datasets, production authentication/authorization, cloud file hosting, or provider credentials. Never claim those are available merely because server code could theoretically implement them.
- Ordinary provider and transport choices belong to the coding agent. Use resolution=clarification only for an unresolved material user-visible source/behavior constraint. Distinguish importing a supplied file, manual updates, and automatic external collection. Do not substitute one for another without user agreement or remove requested functionality as a workaround.
- Never use clarification with an empty question or a list of coding instructions. State exactly which user-visible decision is unresolved and how to answer it in chat. Do not ask again about decisions already answered in the conversation.
- For real external credentials, accounts, package registration or unavailable infrastructure use resolution=external_setup and capability=none. Set provider_id to the exact selected provider, not a category such as weather/payments; leave it empty for local/public unauthenticated acquisition. The server, not the model, determines whether configuration and integration support are ready. Never map an unknown provider to another provider's credentials.
- Use resolution=advisory for install-time settings, supported Android scheduling limits or permissions that do not prevent implementation. Privileged/unsupported behavior still requires clarification or external setup; do not disguise it as ordinary implementation.
- For on-device reminders, let the coding agent choose the Android scheduling API appropriate to the requested timing and supported device, implement permission/settings handling and persistence, and explain any real delivery limits in the app. Do not ask the user to choose that API or a battery-management policy. Ask about an alternative only if a requested essential guarantee cannot actually be supported.
- Set blocking=false for implementation and advisory. Preserve advisories in the generated app's implementation/usage instructions; do not require a separate acknowledgement before building. Already configured supported integrations also need no additional prerequisite approval.
- implementation_plan and question must be empty when inapplicable. Never put secret values in any output. Standalone research API keys for supported participant-managed providers may be registered in chat; provider apps, OAuth, signing and service accounts remain researcher-managed.
{PUBLIC_DATA_ACCESS_POLICY}
""".strip()


def requirement_snapshot(state: Mapping[str, Any]) -> list[dict[str, Any]] | None:
    """Presence, including [], takes precedence over older state, not truthiness."""
    keys = ("pending_prebuild_requirements", "latest_prebuild_requirements") if state.get(
        "awaiting_confirmation"
    ) else ("latest_prebuild_requirements", "pending_prebuild_requirements")
    for key in keys:
        value = state.get(key)
        if isinstance(value, list):
            return [dict(item) for item in value if isinstance(item, dict)][:8]
    return None


def _normalized(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _configured_packages(environment: Mapping[str, str], environment_name: str) -> set[str]:
    if not environment_name:
        return set()
    return {
        value
        for value in re.split(r"[\s,;]+", _normalized(environment.get(environment_name)))
        if value
    }


def _credentials_configured(definition: IntegrationDefinition, environment: Mapping[str, str]) -> bool:
    if definition.integration_id == "openai":
        return bool(server_openai_api_key(environment))
    return all(any(_normalized(environment.get(key)) for key in group) for group in definition.environment_groups)


def server_openai_api_key(environment: Mapping[str, str]) -> str:
    """Resolve the server credential only; callers must not mix Task secrets in."""
    return str(environment.get("APP_RUNTIME_OPENAI_API_KEY") or environment.get("OPENAI_API_KEY") or "").strip()


def satisfied_setup_questions(
    raw_requirements: Sequence[Mapping[str, Any]],
    resolved_requirements: Sequence[Mapping[str, Any]],
) -> set[str]:
    """Identify setup questions superseded by authoritative provider state.

    Match the structured requirement's exact question, never app names or
    keyword guesses. Preserve genuine feature/source choices.
    """
    providers = {str(item.get("provider_id") or item.get("id") or ""): item for item in resolved_requirements}
    ignored: set[str] = set()
    for raw in raw_requirements:
        provider = str(raw.get("provider_id") or raw.get("id") or "")
        resolved = providers.get(provider)
        if not resolved or raw.get("resolution") == "clarification":
            continue
        if not (resolved.get("configured") and resolved.get("supported")) and provider != "openai":
            continue
        question = _normalized(raw.get("question"))
        if question:
            ignored.add(question)
    return ignored


def _catalog_requirement(
    definition: IntegrationDefinition,
    *,
    reason: str,
    environment: Mapping[str, str],
    package_name: str,
) -> dict[str, Any]:
    normalized_package_name = _normalized(package_name)
    credentials_configured = _credentials_configured(definition, environment)
    package_registration_required = bool(definition.package_allowlist_environment and normalized_package_name)
    package_registered = (
        not package_registration_required
        or normalized_package_name
        in _configured_packages(environment, definition.package_allowlist_environment)
    )
    configured = credentials_configured and package_registered
    setup_steps = [
        step.replace("{package_name}", normalized_package_name or "생성 앱의 패키지명")
        for step in definition.setup_steps
    ]
    environment_names = [key for group in definition.environment_groups for key in group]
    if definition.package_allowlist_environment:
        environment_names.append(definition.package_allowlist_environment)
    return {
        "id": definition.integration_id,
        "provider_id": definition.provider_id or definition.integration_id,
        "access_method": "authenticated_api",
        "title": definition.title,
        "type": definition.requirement_type,
        "reason": _normalized(reason) or f"요청한 기능에 {definition.title} 연결이 필요합니다.",
        "blocking": True,
        "resolution": "external_setup",
        "recheckable": definition.supported,
        "configured": configured,
        "supported": definition.supported,
        "execution_location": definition.execution_location,
        "setup_steps": setup_steps,
        "participant_setup_steps": list(definition.participant_setup_steps),
        "setup_url": definition.setup_url,
        "security_note": definition.security_note,
        "setup_owner": definition.setup_owner,
        "participant_can_register": bool(definition.participant_credential_environment),
        "participant_credential_environment": definition.participant_credential_environment,
        "credential_pattern": definition.credential_pattern,
        "environment_names": environment_names,
        "client_build_environment": list(definition.client_build_environment),
        "client_config_transport": definition.client_config_transport,
        "credentials_configured": credentials_configured,
        "package_name": normalized_package_name,
        "package_registration_required": package_registration_required,
        "package_registered": package_registered,
    }


def _clarification_question(item: Mapping[str, Any], title: str) -> str:
    question = _normalized(item.get("question"))
    if question:
        return question
    # Older records sometimes stored the actual question among setup steps.
    for step in item.get("setup_steps", []):
        text = _normalized(step)
        if "?" in text or "？" in text:
            return text
    return (
        f"‘{title}’에 사용할 기기나 서비스가 이미 정해져 있나요? "
        "정해졌다면 이름이나 연결 방법을 채팅으로 알려주세요. "
        "아직 없다면 ‘가능한 대안을 제안해 줘’라고 답해 주세요."
    )


def _custom_requirement(item: Mapping[str, Any]) -> dict[str, Any] | None:
    title = _normalized(item.get("title") or item.get("provider_id") or item.get("provider") or item.get("capability"))
    reason = _normalized(item.get("reason"))
    requirement_type = _normalized(item.get("type") or "external_requirement").lower()
    if not title and not reason:
        return None
    credential_types = {
        "api_key",
        "server_api_key",
        "android_api_key",
        "oauth",
        "external_account",
        "provider_account",
        "payment_account",
        "server_credential",
        "cloud_project",
    }
    resolution = _normalized(item.get("resolution")).lower()
    plan = _normalized(item.get("implementation_plan"))
    capability = _normalized(item.get("capability")).lower()
    access_method = _normalized(item.get("access_method")).lower()
    execution_location = _normalized(item.get("execution_location")).lower()
    provider_id = _normalized(item.get("provider_id")).lower()
    implementation_types = {
        "local_app": {"backend", "data_source", "background_execution", "hardware", "special_permission", "policy"},
        "shared_records": {"backend", "data_source"},
        "public_http": {"data_source"},
        "public_web": {"data_source"},
    }
    # Authentication on a reused app/server transport is not itself a request
    # for new credentials. Accept the older authenticated_api representation
    # only with the same explicit, bounded runtime implementation contract.
    # Never infer reuse from the requirement id, title or prose in the plan.
    uses_existing_runtime = (
        access_method in {"existing_runtime", "authenticated_api"}
        and resolution == "implementation"
        and bool(plan)
        and requirement_type in {"backend", "data_source"}
        and capability in {"local_app", "shared_records"}
        and execution_location == "android_app_and_existing_server"
        and not provider_id
        and not item.get("source_urls")
    )
    # Some analyses call Android's own facilities an "existing runtime".
    # Correct that transport label only for explicit, device-only local work;
    # retain real questions, credentials and external/server prerequisites.
    if (
        access_method == "existing_runtime"
        and resolution in {"implementation", "advisory"}
        and capability == "local_app"
        and requirement_type in implementation_types["local_app"]
        and execution_location in {"android_app", "app", "client"}
        and not provider_id
        and not item.get("source_urls")
    ):
        access_method = "local"
        execution_location = "android_app"
    if requirement_type in credential_types or (
        access_method == "authenticated_api" and not uses_existing_runtime
    ) or (access_method == "existing_runtime" and provider_id):
        resolution = "external_setup"
    elif access_method == "existing_runtime" and not uses_existing_runtime:
        resolution = "clarification"
    elif resolution == "implementation":
        if not plan or requirement_type not in implementation_types.get(capability, set()):
            resolution = "clarification"
        elif requirement_type == "policy" and execution_location not in {"android_app", "app", "client"}:
            resolution = "clarification"
        elif capability == "public_web" and execution_location not in {"", "android_app", "app", "client"}:
            resolution = "clarification"
        elif capability == "public_web" and not execution_location:
            execution_location = "android_app"
    elif resolution not in {"clarification", "external_setup", "advisory"}:
        # Legacy custom blockers have no configuration mechanism. Ask what is
        # actually missing instead of presenting an endlessly failing recheck.
        resolution = "clarification" if item.get("blocking") else "advisory"
    # Semantic resolution takes precedence over inconsistent model flags.
    # Credentials were forced to external_setup above; an advisory is not an
    # instruction to stop before implementing a runtime permission flow.
    blocking = resolution in {"external_setup", "clarification"}
    requirement_id = provider_id or _normalized(item.get("id"))
    if not requirement_id:
        digest = hashlib.sha256(f"{title}|{reason}".encode("utf-8")).hexdigest()[:8]
        requirement_id = f"custom_{digest}"
    source_urls = item.get("source_urls")
    if not isinstance(source_urls, list):
        source_urls = []
    return {
        "id": requirement_id,
        "provider_id": provider_id,
        "access_method": "existing_runtime" if uses_existing_runtime else access_method,
        "source_urls": [
            _normalized(url) for url in source_urls if isinstance(url, str) and _normalized(url)
        ][:4],
        "title": title or "추가 준비사항",
        "type": requirement_type,
        "reason": reason or "앱 생성 전에 준비 여부를 확인해야 합니다.",
        "blocking": blocking,
        "resolution": resolution,
        "capability": capability,
        "implementation_plan": plan if resolution == "implementation" else "",
        "question": _clarification_question(item, title or "추가 기능") if resolution == "clarification" else "",
        "recheckable": False,
        "configured": not blocking,
        "supported": not blocking,
        "acknowledgement_only": resolution == "advisory",
        "execution_location": execution_location or "user_setup",
        "setup_steps": [
            _normalized(step)
            for step in item.get("setup_steps", [])
            if _normalized(step)
        ] or ([] if not blocking else ["필요한 계정, 기기 설정 또는 서비스 이용 조건을 확인합니다."]),
        "setup_url": _normalized(item.get("setup_url")),
        "security_note": _normalized(item.get("security_note"))
        or ("담당 연구원이 필요한 연결 방법을 확인합니다." if blocking else ""),
        "participant_setup_steps": [],
        "setup_owner": "researcher" if resolution == "external_setup" else "participant",
        "participant_can_register": False,
        "participant_credential_environment": "",
        "credential_pattern": "",
        "environment_names": [],
        "client_build_environment": [],
    }


def resolve_prebuild_requirements(
    prompt: str,
    agent_requirements: Sequence[Mapping[str, Any]] | None = None,
    *,
    environment: Mapping[str, str] | None = None,
    package_name: str = "",
) -> list[dict[str, Any]]:
    env = os.environ if environment is None else environment
    resolved: list[dict[str, Any]] = []
    seen: set[str] = set()

    def append(item: dict[str, Any] | None) -> None:
        if not item:
            return
        requirement_id = _normalized(item.get("id"))
        if not requirement_id or requirement_id in seen:
            return
        seen.add(requirement_id)
        resolved.append(item)

    for raw_item in agent_requirements or []:
        requirement_id = _normalized(raw_item.get("id")).lower()
        provider_id = _normalized(raw_item.get("provider_id")).lower()
        definition = CATALOG_BY_PROVIDER_ID.get(provider_id or requirement_id)
        if not definition and not provider_id and requirement_id in CATALOG_BY_ID:
            legacy = CATALOG_BY_ID[requirement_id]
            # Prior resolved snapshots identify their installed adapter explicitly.
            # Bare category IDs from a new analysis do not select a provider.
            expected_keys = [key for group in legacy.environment_groups for key in group]
            if raw_item.get("environment_names") == expected_keys and raw_item.get("setup_url") == legacy.setup_url:
                definition = legacy
        if definition is not None:
            append(
                _catalog_requirement(
                    definition,
                    reason=_normalized(raw_item.get("reason")),
                    environment=env,
                    package_name=package_name,
                )
            )
        else:
            item = dict(raw_item)
            if not provider_id and requirement_id in CATALOG_BY_ID and not item.get("resolution"):
                item.update(title=item.get("title") or "데이터 출처와 연결 방법",
                            resolution="clarification", blocking=True)
            append(_custom_requirement(item))

    # No keyword fallback: scope and provider selection require semantic input.

    return resolved[:8]


def missing_blocking_requirements(requirements: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [
        dict(item)
        for item in requirements
        if bool(item.get("blocking")) and (not bool(item.get("configured")) or not bool(item.get("supported")))
    ]


def format_prebuild_requirements(requirements: Sequence[Mapping[str, Any]]) -> str:
    missing = missing_blocking_requirements(requirements)
    has_questions = any(item.get("resolution") == "clarification" for item in missing)
    lines = [
        "**다음 질문에 채팅으로 답해 주세요.**" if has_questions
        else "**앱 생성에 필요한 외부 연결을 준비해 주세요.**" if missing
        else "**앱 구현에 반영할 안내입니다.**"
    ]
    for item in requirements:
        title = _normalized(item.get("title")) or "추가 준비사항"
        configured = bool(item.get("configured"))
        supported = bool(item.get("supported"))
        acknowledgement_only = bool(item.get("acknowledgement_only"))
        participant_can_register = bool(item.get("participant_can_register"))
        setup_owner = _normalized(item.get("setup_owner")) or "researcher"
        resolution = _normalized(item.get("resolution"))
        if resolution == "implementation":
            continue
        if resolution == "clarification":
            lines.extend(["", f"**{title} · 선택 필요**", _normalized(item.get("reason"))])
            lines.append(_clarification_question(item, title))
            continue
        if acknowledgement_only:
            state = "앱 사용 시 안내"
        elif configured and supported:
            state = "연결됨"
        elif not supported:
            state = "연결 방식 확인 필요"
        elif setup_owner == "researcher":
            state = "담당 연구원 설정 필요"
        elif participant_can_register:
            state = "API 키 입력 필요"
        else:
            state = "등록 필요"
        lines.extend(["", f"**{title} · {state}**", _normalized(item.get("reason"))])
        if configured and supported and not acknowledgement_only:
            continue
        if not supported:
            lines.append("현재 서버에는 이 연결을 완료하는 설정 경로가 없습니다. 키 등록만으로 준비가 완료되지는 않습니다.")
            lines.append("담당 연구원과 지원 가능한 연결 방법을 확인해 주세요. 원하는 대안이 있다면 채팅으로 설명해 주세요.")
            continue
        if setup_owner == "researcher":
            lines.append("앱 등록 또는 서버 설정이 필요합니다. 담당 연구원에게 문의해 주세요.")
            continue
        steps = [
            _normalized(step)
            for step in (
                item.get("participant_setup_steps", [])
                if participant_can_register
                else item.get("setup_steps", [])
            )
            if _normalized(step)
        ]
        if acknowledgement_only or participant_can_register:
            lines.extend(f"{index}. {step}" for index, step in enumerate(steps, start=1))
            setup_url = _normalized(item.get("setup_url"))
            if setup_url:
                lines.append(f"발급 안내: {setup_url}")
        if participant_can_register:
            lines.append("발급한 연구용 API 키만 이 채팅에 입력해 주세요.")
        security_note = _normalized(item.get("security_note"))
        if security_note:
            lines.append(f"이용 안내: {security_note}")

    lines.extend(
        [
            "",
            (
                "위 선택이나 연결 방법을 채팅으로 알려주시면 요청을 다시 검토합니다."
                if any(not item.get("recheckable") for item in missing)
                else "필수 준비가 완료되면 등록 상태를 확인한 뒤 다음 단계로 진행합니다."
                if missing
                else "별도의 준비사항 승인은 필요하지 않습니다. 안내 내용은 앱 구현에 반영합니다."
            ),
        ]
    )
    return "\n".join(line for line in lines if line is not None).strip()


def pending_participant_credential_requirement(
    requirements: Sequence[Mapping[str, Any]],
) -> dict[str, Any] | None:
    for item in requirements:
        if not bool(item.get("blocking")) or bool(item.get("configured")):
            continue
        if not bool(item.get("supported")) or not bool(item.get("participant_can_register")):
            continue
        credential_name = _normalized(item.get("participant_credential_environment"))
        if credential_name:
            return dict(item)
    return None


def extract_participant_credential(
    prompt: str,
    requirement: Mapping[str, Any],
) -> str:
    value = str(prompt or "").strip()
    if not value or "\n" in value or "\r" in value:
        return ""
    value = re.sub(r"^(?:api\s*key|api\s*키|인증키|키)\s*[:=]\s*", "", value, flags=re.IGNORECASE).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'`', '"', "'"}:
        value = value[1:-1].strip()
    pattern = _normalized(requirement.get("credential_pattern")) or r"[^\s]{8,4096}"
    try:
        matches = re.fullmatch(pattern, value)
    except re.error:
        matches = re.fullmatch(r"[^\s]{8,4096}", value)
    return value if matches else ""


def client_build_environment_for_requirements(
    requirements: Sequence[Mapping[str, Any]],
    *,
    environment: Mapping[str, str] | None = None,
) -> dict[str, str]:
    env = os.environ if environment is None else environment
    result: dict[str, str] = {}
    for requirement in requirements:
        if not bool(requirement.get("configured")) or not bool(requirement.get("supported")):
            continue
        for key in requirement.get("client_build_environment", []):
            normalized_key = _normalized(key)
            value = _normalized(env.get(normalized_key))
            if normalized_key and value:
                result[normalized_key] = value
    return result
