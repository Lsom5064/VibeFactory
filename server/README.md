# Native Android APK Builder Server

Android 호스트 앱의 생성·수정 요청을 받아 Task별 workspace를 만들고, Codex CLI가 Kotlin과 Android Views/XML 소스를 구현한 뒤 서버가 Gradle lint, signed release APK 빌드, 식별자·서명 검증을 수행하는 FastAPI 서버다.

현재 구조와 작업 지침은 저장소 루트의 [AGENTS.md](../AGENTS.md)를 따른다.
Flutter에서 Native Android로의 전환 계획·복구 정보는
[과거 전환 기록](../docs/history/NATIVE_ANDROID_MIGRATION_PLAN.md)에 보존한다.
해당 문서의 과거 Goal을 현재 서비스에 다시 수행하지 않는다.

서버 소스의 현재 디렉터리는 저장소 루트의 `server/`다. 저장소 루트에서는
`server.server`로 import하고, `server/` 안에서는 `uvicorn server:app`으로 실행한다.
DB와 Task workspace의 경로도 `server/`를 기준으로 사용한다.

## 구조

- `server.py`: HTTP API, Task/로그/사용량/런타임 데이터 orchestration, worker queue
- `project_builder.py`: Native Android 프로젝트 복사, 식별자 적용, 검증, Gradle build 단계, APK 탐색·검증, 캐시 정리
- `tests/`: DB integrity, API contract, 전체 로깅·이미지, Native workspace 테스트
- `startup_validation.py`: 서버 소유 시작·복원 검사, 실행 보고서 확인, 소스·APK에 연결된 검증 기록
- `../BaseProject/`: Kotlin + Android Views/XML 생성 템플릿

생성 프로젝트의 필수 파일은 다음과 같다.

```text
app/src/main/kotlin/kr/ac/kangwon/hai/generated/MainActivity.kt
app/src/main/res/layout/activity_main.xml
```

## 로컬 실행

저장소 루트에서 실행한다.

```bash
./run-local-server.sh
```

기본 수신 주소는 `0.0.0.0:8000`이며, `SERVER_BASE_URL`은 실행할 때 감지한
현재 Mac IP와 포트로 설정된다. 기본 경로의 네트워크 인터페이스를 우선 확인하고
`en0`, `en1` 순서로 대체한다. `SERVER_BASE_URL` 또는 `LOCAL_SERVER_IP`를 직접
지정한 경우에는 그 설정을 유지한다. 이전 터미널에 남은 주소 대신 현재 IP를
사용하려면 `env -u SERVER_BASE_URL -u LOCAL_SERVER_IP ./run-local-server.sh`로 실행한다.

기본값은 기존 Flutter 데이터와 분리된다.

```text
DB_PATH=server/native_tasks.db
APP_DATA_DB_PATH=server/native_app_data.db
WORKSPACES_ROOT=server/native_workspaces
BUILD_CACHE_ROOT=server/.native_tooling
```

기존 `tasks.db`, `app_data.db`, `workspaces/`는 `../flutter/runtime/`에 보존된
마이그레이션 이전 데이터이므로 새 서비스에서 쓰지 않으며 삭제하지 않는다.

## 필수 환경

실제 생성에는 다음 도구가 필요하다.

- Python 3.11 이상
- JDK 17
- Android SDK Platform 36
- Android Build Tools 및 `apksigner`
- Codex CLI 로그인
- release APK 서명키

주요 환경변수:

```text
BASE_PROJECT_PATH
WORKSPACES_ROOT
DB_PATH
APP_DATA_DB_PATH
BUILD_CACHE_ROOT
SERVER_BASE_URL

CODEX_COMMAND
CODEX_MODEL
CODEX_REASONING_EFFORT
CODEX_SERVICE_TIER
CODEX_FAST_MODE
CODEX_SANDBOX_MODE
CODEX_DANGEROUS_BYPASS
CODEX_TIMEOUT_SECONDS
CODEX_FOLLOWUP_DECISION_TIMEOUT_SECONDS
BUILD_RECOVERY_MAX_ATTEMPTS
BUILD_RECOVERY_TIMEOUT_SECONDS
MAX_CONCURRENT_CODEX_RUNS

GENERATED_APP_KEYSTORE_PATH
GENERATED_APP_KEYSTORE_PASSWORD
GENERATED_APP_KEY_ALIAS
GENERATED_APP_KEY_PASSWORD
```

로컬 실행 스크립트는 기본적으로 다음 Git 외부 파일을 읽는다.

```text
~/.vibefactory/signing/generated-app-signing.env
~/.vibefactory/integrations.env
```

서명키와 비밀번호는 Git에 추가하지 않는다. 실제 빌드에서 서명 설정이 없거나 keystore 파일을 찾을 수 없으면 서버는 Task를 명확한 build 실패로 종료한다.
관리자 소유 외부 API 키와 OAuth 비밀 값은 Git, 채팅, Task DB에 넣지 않고 `integrations.env`에만 등록한다. 참가자 발급형으로 분류된 연구용 API 키는 채팅 원문과 Task 연동 설정에 기록하되 Agent·Codex 입력에서는 등록 완료 표기로 치환한다. 지원 제공자, 역할 구분과 발급 절차는 `EXTERNAL_INTEGRATIONS.md`를 따른다.

OpenAI는 서버 관리형 연동이다. 생성 앱의 AI 기능에는 서버의 `APP_RUNTIME_OPENAI_API_KEY`
또는 `OPENAI_API_KEY`를 사용하고, 참가자에게 키 발급·등록을 요청하지 않는다. 과거 Task 키는
호출에 사용하지 않는다. 등록된 서버 조건에 대한 명세 Agent의 중복 질문은 제거하되 실제
화면·기능 선택 질문은 보존한다. 서버 키가 없으면 서버 설정 실패로 안내한다.

Codex 실행 경로는 현재 OS·CPU에 맞는 npm 플랫폼 패키지의 네이티브 실행 파일을 우선한다.
이전 vendor 구조와 JS 실행 경로도 읽는다. 로컬 실행 스크립트는 실제 Codex와 Java의 버전
명령을 확인한 뒤 서버를 시작한다. Mac에서 `Bad CPU type in executable`이 발생하면 해당
실행 파일의 아키텍처와 Rosetta 설치 상태를 확인한다. 실행 중인 서버의 반영은 상태를 확인한
뒤 수행하며 테스트용 서버는 DB 두 개와 workspace를 분리한다.

Codex는 기본적으로 `workspace-write` sandbox에서 Task workspace와 공유 Gradle
cache만 수정한다. 외부 격리 환경이 별도로 검증된 경우가 아니면
`CODEX_DANGEROUS_BYPASS=1`을 사용하지 않는다.

Codex의 기본 모델은 `gpt-6.1-sol`이다. 로컬 실행 시 모델 선택 화면이나
`CODEX_MODEL` 환경변수로 명시적으로 다른 모델을 선택할 수 있다.

명세 구체화·최종 제출 전 사전조건 검토는 `INTENT_AGENT_MODEL=gpt-6.1-sol`,
생성 앱의 `VibeLlmClient` 프록시는 `APP_RUNTIME_MODEL=gpt-6-luna`가 기본값이다.
두 경로 모두 OpenAI Responses API를 사용하며 GPT-6 모델은
`INTENT_AGENT_REASONING_EFFORT=low`, `APP_RUNTIME_REASONING_EFFORT=low`를 명시한다.
GPT-6의 추론 실행에서는 지원되지 않는 `temperature`를 전송하지 않는다.
Codex CLI의 생성·코드 기반 후속 처리는 별도 모델/인증 경로다.

명세 분석의 요청당 대기 시간은 `INTENT_AGENT_TIMEOUT_SECONDS=60`초다.
시간 초과·연결 실패·일시적인 HTTP 오류와 잘못된 JSON 응답은
`INTENT_AGENT_MAX_RETRIES=1`회까지 재시도한다. 인증·설정·잔액 부족 오류는
자동 재시도하지 않는다. 제공자의 `Retry-After`를 지키며, 최초 분석과 명세
재작성 전체는 `INTENT_AGENT_TOTAL_TIMEOUT_SECONDS=110`초를 공유한다.
기존 호스트의 120초 읽기 제한 안에 응답하도록 기본값을 정하며, 설정 가능한
전체 시간의 상한은 180초다. 더 늘릴 때는 설치된 호스트의 통신 제한을 확인한다.
실패 원인·요청 ID·재시도 여부·응답은 키를 제거하고 Task 이벤트와 사용량
기록에 남긴다. 분석 실패는 명세 부족 질문 대신 재요청 가능한 `Failed`로
표시하고 사용자 입력·첨부를 보존한다.

기존 Task의 앱 내 AI 모델은 `app_llm_configs`에 저장되어 기본값 변경만으로 바뀌지 않는다.
서버 기본 모델과 Task별 모델, 앱별 system prompt·키·쿼터·활성화 상태를 구분한다.
AWS 환경 예시는 갱신되지만 운영 서버 반영에는 해당 서버의 환경 설정과 재시작이 필요하다.

기존 앱의 질문·이미지 수정 요청은 코드를 확인하는 별도 검토 단계를 거친다.
`CODEX_FOLLOWUP_DECISION_TIMEOUT_SECONDS`의 기본값과 상한은 180초다. 검토는
`Reviewing` 상태로 표시하며, 45초 이상 걸리면 검토를 계속하고 있다는 안내를 기록한다.
시간 초과·취소 시 실행 그룹의 하위 프로세스까지 종료하고, 실패한 실행의 결과 파일은
사용하지 않는다. 검토 실패는 재시도 가능한 `Failed`로 종료하며 사용자 입력·첨부와
이전 APK를 보존한다. 요청 식별자와 조건부 상태 변경으로 이전 응답의 덮어쓰기를 막는다.
호스트의 `/generate` 전용 통신 제한은 읽기 240초·전체 300초다. 상태 조회·취소·다운로드의
통신 제한은 별도로 유지한다. 운영 서버 반영에는 코드 갱신과 재시작이 필요하다.

기존 앱 내 AI 모델을 명시적으로 바꿀 때는 다음 명령으로 먼저 읽기 전용 미리보기를 확인한다.
실제 반영은 같은 명령에 `--apply`를 추가한다. 일치하는 OpenAI 모델과 기본 모델만 갱신하며
Task별 system prompt, 키, 활성화 상태, 사용량 제한은 보존한다. 설정 변경과 이벤트는 함께 커밋한다.
서버에 새 모델 요청 형식을 반영한 후 실행하며 서버 시작 시 자동 실행하지 않는다.

```bash
server/.venv/bin/python -m server.runtime_model_migration \
  --db server/native_tasks.db --from-model gpt-5.4-mini --to-model gpt-6-luna
```

## Mock 실행

실제 APK의 최종 검사는 lint → 시작·화면 복원 검사 → release 빌드 → 식별자·서명 검증 순서다.
시작 검사는 JDK 17에서 Robolectric 4.16.1/API 34로 Application/launcher Activity,
실제 XML inflate·첫 layout·화면 재생성을 실행한다. 테스트 JVM의 네트워크를 차단하므로
참가자 API·DB에 요청을 보내지 않으며 기기 데이터도 초기화하지 않는다.
하드웨어·모든 Android 버전의 실행을 보장하는 검사는 아니므로 해당 기능에는 실기기 검증이 필요하다.

검사 실패는 공통 자동 복구로 연결한다. JUnit 전체 원인·스택을 로그와 복구 입력에 보존한다.
서버 소유 테스트와 Gradle 검사 설정은 복원·보호하며, 검사 누락·건너뛰기·이전 보고서 재사용은
성공으로 처리하지 않는다. 소스와 APK SHA-256이 일치하는 `vf-startup-verification.json`이 있는
산출물만 재사용하고, 일치하지 않는 현재·이전 리비전 APK는 전체 검사 후 다시 준비한다.

최초 실행에는 Maven 의존성과 Robolectric Android SDK 런타임을 다운로드할 수 있어 외부 저장소
접근과 추가 시간이 필요하다. 이후 캐시를 재사용한다. 기존 환경의 JDK 17을 사용하며
테스트 전용 네트워크 차단은 배포 APK에 포함되지 않는다.

참고: [Robolectric Gradle 설정](https://robolectric.org/getting-started/),
[Robolectric 호환 환경](https://robolectric.org/compatibility_table/).

```bash
MOCK_CODEX=1 INTENT_AGENT_ENABLED=0 ./run-local-server.sh
```

Mock 모드는 Codex, Android SDK, 서명키 없이 API와 Task 상태 흐름을 검증한다. Native workspace와 release APK 경로 계약은 그대로 사용하지만 APK bytes는 설치 가능한 실제 산출물이 아니다.

## 빌드 계약

Codex는 Kotlin/XML 구현과 정적 확인만 담당한다. 서버는 성공 결과를 받은 뒤 항상 다음 단계를 직접 수행한다.

```bash
./gradlew :app:lintDebug
./gradlew :app:assembleRelease
```

자동 복구는 기본 설정·식별자 검사, 화면 안내 구성, lint, release 빌드, APK 최종 검증에
공통으로 적용한다. 누락된 서버 소유 파일과 Manifest의 필수 권한·Application·Activity·queries는
템플릿 계약에서 복원하며 앱별 권한, 화면, 메타데이터와 기존 의존성은 보존한다.
XML은 문자열 모양이 아닌 namespace와 요소를 파싱해 검증한다.

소스·XML 오류는 같은 Task·리비전에서 Codex가 원인과 기존 파일을 대조해 수정한다.
분류하지 못한 빌드 오류도 진단을 요청하지만 수정했다는 보고와 서버 재검증 없이 성공시키지 않는다.
일시적인 통신·빌드 프로세스 오류와 APK 식별 정보 불일치는 전체 검증·빌드를 다시 실행한다.
서명·인증·SDK·디스크·메모리·접근 권한 등 외부 조치가 필요한 오류는 이유를 안내하고 중단한다.

자동 수정/재시도는 모든 단계를 합쳐 기본 최대 2회(`BUILD_RECOVERY_MAX_ATTEMPTS`, 0~2)이며,
복구와 이후 재검증의 추가 실행 예산은 최대 600초(`BUILD_RECOVERY_TIMEOUT_SECONDS`, 1~600)다.
새 변수가 없으면 기존 `LINT_RECOVERY_MAX_ATTEMPTS`, `LINT_RECOVERY_TIMEOUT_SECONDS`를 읽는다.
공통 설정의 결정적인 복원은 자동 수정 횟수와 무관하게 적용한다. 최초 생성과 최초 빌드 명령은
기존 `CODEX_TIMEOUT_SECONDS`를 따른다. 같은 오류 반복, 시간 초과, 취소, 복구 엔진 실패 시 중단한다.
Codex 수정 범위는 `app/src/`이며 빌드 설정·lint baseline 변경과 새 오류 무시 지시를 검사한다.
재시도는 기본 설정부터 lint, release 빌드와 APK 식별자·서명 검증까지 다시 수행한다.

원인 확인 → 자동 복원/수정 → 재검증 → 완료/중단 이유는 `build_recovery_followup` 이벤트로
저장해 호스트 채팅의 AI 메시지와 진행 상태에 표시한다. 로그 보기 창에서만 보이는 안내가 아니다.
별도의 사용자 승인이나 새로운 생성 프롬프트는 만들지 않는다.
전체 복구 입력·출력·진단 보고서는 `logs/build_recovery/<실행 ID>/`, `build_repair_output` 이벤트에
보존한다. 결과 `build_recovery`와 `build_recovery_finished` 이벤트에 횟수·원인·종료 이유·시간을
기록하며, 복구 Codex 토큰도 해당 요청 사용량에 한 번 합산한다. 이전 소비자를 위한
`lint_recovery` 결과 필드와 이전 로그의 사용량 읽기는 유지한다.

APK 경로:

```text
project/app/build/outputs/apk/release/app-release.apk
```

서버는 다음을 검증한다.

- `applicationId`가 Task의 `package_name`과 일치
- version code가 sideload 고정값 `2100000000`과 일치
- APK 파일이 비어 있지 않음
- `apksigner verify` 통과
- Kotlin/XML 필수 파일과 서버 관리 Gradle 계약 유지
- Flutter/Dart와 Jetpack Compose가 생성되지 않음
- 기본 템플릿 화면이 실제 구현으로 변경됨

성공 후 프로젝트 build cache는 release APK와 `output-metadata.json`만 남기고 정리한다. 공유 Gradle cache는 warm build를 위해 `BUILD_CACHE_ROOT`에 유지한다. 리비전과 분기는 build, `.gradle`, `.tooling`, `.kotlin`, `__pycache__`와 프로젝트 루트의 중복 `logs`, `.codex_result`를 복사하지 않는다.

## 생성 앱 런타임

Native 템플릿은 다음 Kotlin client를 제공한다.

외부 데이터 조회는 API 사용을 전제로 하지 않는다. 명세 분석이 데이터 출처와 접근 방식을
판단하며 공개 HTML 수집은 `public_web` 구현으로 처리한다. 일반적인 제공자·파서 선택은
Codex가 수행하고 실제 접근 가능 여부를 확인한다. 공급자 연결은 `provider_id`로 명시하며,
기능 이름이나 사용자 문구의 단어만으로 특정 키를 요구하지 않는다.
공개 HTML·텍스트 조회에는 `VibeHttpClient.getText`, JSON 객체에는 기존 `request`를 사용한다.
지원 범위와 제약은 [외부 연동 정책](EXTERNAL_INTEGRATIONS.md)을 따른다.

알림 예약, 캐시·재시도, 저장과 권한 처리 등 일반적인 기술 선택은 Codex가 정하고 최종 명세에
반영한다. Android 내부 기능은 `access_method=local`, `execution_location=android_app`으로
분류하며, `existing_runtime`은 기존 VibeFactory 서버 호출을 뜻한다. 설치 후 권한·기기 설정
안내는 생성 전 선택 질문으로 만들지 않고 앱 사용 안내에 보존한다. 실제 외부 계정·자격증명,
지원할 수 없는 필수 기능과 사용자에게 영향을 주는 미결정 사항은 계속 확인한다.

- `VibeLlmClient`: `/apps/{task_id}/llm/respond`, 텍스트·이미지 요청
- `VibeDataClient`: `/apps/{task_id}/data/{collection}` CRUD
- `VibeCrashReporter`: `kr.ac.kangwon.hai.action.CRASH_REPORT` explicit broadcast
- `VibeHttpClient`: coroutine cancellation과 연결된 비동기 OkHttp 요청

package name은 `applicationContext.packageName`, Task ID는 `BuildConfig.VIBE_TASK_ID`, 빌드 대상 서버 주소는 `BuildConfig.VIBE_SERVER_BASE_URL`을 사용한다. 서버는 LLM 입력, system prompt, context, 이미지 메타데이터, raw response, parsed response, 오류 응답을 축약하지 않고 기록한다.

Codex와 사용량 조회 subprocess에는 keystore 비밀번호, 런타임 API 키, 외부 API 자격증명, 관리자 토큰을 전달하지 않는다. release Gradle subprocess에는 서명 환경변수와 해당 Task에서 확인된 Android 클라이언트 키만 제한적으로 전달한다.
Uvicorn access log는 endpoint와 상태 코드는 유지하되 전화번호·device ID가 들어 있는
query string을 출력하지 않는다.

## API 계약

호스트 앱과 유지하는 핵심 endpoint:

```text
GET    /tasks
POST   /generate
GET    /status/{task_id}
POST   /tasks/{task_id}/cancel
PATCH  /tasks/{task_id}
GET    /tasks/{task_id}/usage
GET    /tasks/{task_id}/revisions
POST   /tasks/{task_id}/revisions/{revision_label}/branch
POST   /tasks/{task_id}/runtime-error
GET    /download/{task_id}
POST   /apps/{task_id}/llm/respond
GET|POST|PATCH|DELETE /apps/{task_id}/data/{collection}...
```

`/download`는 APK media type, `Content-Length`, `Content-Disposition`, byte Range 응답을 유지한다.

## 테스트

```bash
server/.venv/bin/python -m unittest discover \
  -s server/tests -p 'test_*.py' -v

cd BaseProject
source ~/.vibefactory/signing/generated-app-signing.env
./gradlew :app:lintDebug :app:compileDebugKotlin :app:assembleRelease
```

호스트 앱 검증:

```bash
cd vibefactory
./gradlew testDebugUnitTest :app:compileDebugKotlin
```

실기기 설치 전에는 `apksigner verify --verbose --print-certs`와 `aapt dump badging`으로 signer, package, version, launcher를 확인한다.

## 운영 주의

- 새 Native 서비스는 기존 Flutter 서비스와 다른 배포 경로, DB, workspace, systemd unit, canary port를 사용한다.
- 기존 DB/workspace를 새 DB로 복사하거나 덮어쓰지 않는다.
- 공개 네트워크 배포 시 TLS, 인증, 다운로드 권한 검증이 필요하다.
- 호스트와 생성 앱은 Android cloud backup 및 device transfer에서 로컬 파일, DB,
  SharedPreferences를 제외한다. 서버 DB와 workspace 백업은 별도 운영 절차로 관리한다.
- keystore를 잃으면 동일 package 앱을 업데이트할 수 없으므로 암호화 백업을 유지한다.
