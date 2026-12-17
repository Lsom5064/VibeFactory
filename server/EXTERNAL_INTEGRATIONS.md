# External Integrations

## 동작 원칙

- 새 앱의 최종 생성 프롬프트를 보여주기 전에 외부 API, 계정, 결제, OAuth, 백엔드, 특수 권한, 하드웨어, 백그라운드 실행 제한을 검사한다.
- 요청한 기능에 실제로 필요한 외부 연동이 미설정 상태이면 참가자 발급형과 연구원 설정형을 구분해 먼저 안내한다.
- 계정 가입과 단일 연구용 키 발급만 필요한 지원 API는 참가자가 채팅에 키를 입력할 수 있다. 원문은 `task_events`, 실제 Task 설정은 `task_integration_credentials`에 저장한다.
- 참가자가 입력한 키는 명세 Agent와 Codex 대화 이력에서 등록 완료 표기로 치환하며 생성 프롬프트, Codex 환경, 소스 코드, 결과 JSON에는 넣지 않는다.
- OpenAI 기반 AI 분석·힌트·요약 등은 서버에 등록된 키와 `VibeLlmClient` 프록시를 사용한다. 참가자에게 OpenAI 키 발급·등록·결제 준비를 질문하지 않는다. 과거 Task의 OpenAI 키 기록은 보존하지만 실제 호출에는 선택하지 않는다.
- 서버 키는 `APP_RUNTIME_OPENAI_API_KEY`를 우선하고 미설정이면 `OPENAI_API_KEY`를 사용한다. 두 값 모두 없으면 사용자 키 입력 단계로 보내지 않고 서버 설정 오류로 종료한다. 일반 기능 선택 질문은 유지한다.
- 패키지명, 배포 서명, OAuth 리디렉션, 서비스 계정, 결제 계정 또는 제공자 앱 등록이 필요하면 참가자에게 기술 값을 요구하지 않고 담당 연구원 문의를 안내한다.
- 로컬 서버는 `~/.vibefactory/integrations.env`를 읽는다. AWS 서버는 root 전용 `EnvironmentFile` 또는 AWS Secrets Manager에서 같은 이름의 환경변수를 서버 프로세스에 주입한다.
- Android 앱에 들어갈 수밖에 없는 클라이언트 키도 패키지명, 배포 서명 SHA, 허용 API로 제한한다.
- 서버 비밀 키를 요구하는 API는 서버 어댑터가 준비되기 전까지 등록 여부와 관계없이 생성을 차단한다.

## 사전조건 판단과 대화 상태

명세 분석과 기존 앱의 코드 기반 후속 분석은 **수정 후 앱 전체에 필요한 현재 조건 목록**을 반환한다.
`prebuild_requirements=[]`는 조건이 없다는 명시적인 결과이며 이전 목록으로 대체하거나 단어 검색으로 연동을 추가하지 않는다.
제외한 기능의 조건은 제거하고 여전히 사용하는 연동은 유지한다. 일반 질문이나 UI 배치 수정처럼 전체 조건을 분석하지 않은 요청은 기존 연결 설정을 보존한다.

| `resolution` | 의미 | 서버 처리 |
| --- | --- | --- |
| `implementation` | 현재 앱 코드·공통 런타임으로 구현 가능한 작업 | 추가 설정 승인 없이 진행하고 구체적인 구현 방법을 생성 프롬프트에 보존 |
| `clarification` | 데이터 출처나 동작 방식에 관한 사용자 선택 필요 | 선택 질문과 설명을 채팅에 표시. 등록 재확인 버튼을 만들지 않음 |
| `external_setup` | 실제 외부 계정·키·제공자 등록 또는 미지원 연동 필요 | 카탈로그와 현재 서버 설정으로 검증. 준비 여부를 확인할 경로가 있는 연동만 재확인 버튼 제공 |
| `advisory` | 설치 후 설정, 실행 제한 등 사용자 안내 | 생성 전 승인 없이 진행하고 앱 사용 시 안내에 반영 |

`implementation`은 `capability`와 비어 있지 않은 `implementation_plan`이 있어야 한다.
`local_app`은 기기 저장, 입력 기록, 계산·정렬·그래프, 사용 가능한 내장 센서·카메라 및 권한 요청 흐름 등 앱 내부 처리,
`shared_records`는 기존 `VibeDataClient`의 공유 레코드 CRUD,
`public_http`는 무인증 공개 JSON/XML/CSV/RSS 등의 조회이며, `public_web`는 앱에서 공개 HTML을 가져와 자료를 추출하는 작업이다.
임의의 Task별 서버 코드 배포, 상시 수집·예약 실행, 외부 비공개 데이터, 운영용 인증·권한 분리나 클라우드 파일 저장을 제공한다는 뜻은 아니다.
API 키·OAuth·서비스 계정 등 실제 자격증명은 모델이 구현 작업으로 표시해도 준비 완료로 처리하지 않는다.

기존 VibeFactory 공통 런타임을 호출하는 구현은 `access_method=existing_runtime`,
`execution_location=android_app_and_existing_server`, `type=backend` 또는 `data_source`,
`capability=local_app` 또는 `shared_records`로 구분한다. `resolution=implementation`과 구체적인
재사용 계획이 필요하며 `provider_id`와 외부 `source_urls`는 비워 둔다.
이 계약을 충족하는 이전 분석의 `authenticated_api` 표기도 같은 방식으로 정규화한다.
Task 이름이나 안내 제목으로 예외를 만들지 않는다. 새 백엔드·외부 제공자·자격증명 요구는 이 분류로 통과시키지 않는다.
이는 앱과 기존 서버 사이의 구현 계약이며 외부 키가 준비되었다는 뜻은 아니다.
실제 제공자 자격증명은 별도 카탈로그 항목으로 유지하고 현재 설정으로 검증한다.
예를 들어 현재 `VibeLlmClient` 프록시의 제공자 설정은 `provider_id=openai`로 확인한다.

일반적인 데이터 출처·API/웹 수집 방식 선택, 센서 필터링·보정·민감도, 게임 로직, 레이아웃과 저장 구현은 Codex가 결정한다.
주요 동작이 명확하면 1차/2차 범위를 나누는 추가 면담 없이 최소 기능과 합리적인 기본값을 최종 편집 가능한 프롬프트에 담는다.
`implementation`과 `advisory`의 비차단 의미를 서로 모순되는 `blocking` 값보다 우선한다.
이미 준비된 연동과 사용 안내만으로 별도의 준비사항 승인 단계를 만들지 않는다.
미해결 사용자 선택에는 실제 질문과 채팅 답변 방법을 표시한다. 질문 없는 구현 절차를 사용자에게 선택하라고 보여주지 않는다.
최종 생성 프롬프트의 사용자 편집·전송 단계와 실제 미등록 자격증명 검증은 유지한다.

예를 들어 가격+배송비의 합계 표시는 결제 연동이 아니며, 입력한 가격 이력을 그래프로 그리는 일은 외부 수집 서버가 필요하지 않다.
자동으로 판매처 가격을 가져오려면 실제 출처와 접근 방법을 확인한다. 통상적인 출처 선택은 Codex가 결정하며, 사용자에게 중요한 출처 조건이 불명확할 때만 질문한다. 그래프를 임의로 제거하거나 수동 입력으로 바꾸지 않는다.
같은 원칙을 지도·달력·AI·날씨 등에도 적용하며 브랜드 비교, 화면 문구, 과거 언급이나 명시적 제외를 연동 요청으로 해석하지 않는다.

최종 생성 프롬프트를 사용자가 편집하면 명세 분석이 활성화된 서버에서 현재 조건을 다시 검토한다.
원문은 그대로 빌드 요청에 사용하며 검토 실패 시 동일한 문구를 재전송해도 검토를 건너뛰지 않는다.
변경 없는 제출도 현재 키·앱 등록 상태를 확인한다. 운영 명세 분석 실패는 일시적 오류로 안내하고 단어 검색으로 외부 설정을 확정하지 않는다.
모의 실행이나 명세 분석을 끈 경로에서도 단어만 보고 제공자를 추가하지 않는다.
분석하지 않은 후속 UI 수정은 이미 확인한 연결 설정만 보존한다.

## 제공자 선택과 공개 웹 수집

- 명세 분석은 기능 종류인 `id`와 실제 제공자인 `provider_id`를 구분한다.
  `weather`가 자동으로 OpenWeather를, `payments`가 자동으로 Toss를 선택하지 않는다.
  명시적으로 선택한 `openweather`, `toss_payments`, `sendgrid`, `twilio` 등 설치된 어댑터만 해당 연결 설정에 대응한다.
- `access_method`는 `undecided`, `local`, `public_http`, `public_web`, `authenticated_api`, `existing_runtime` 중 하나다.
  로컬 또는 인증 없는 공개 자료는 `provider_id`를 비워 둔다. 출처가 있으면 `source_urls`에 보존한다.
- 공개 HTML 수집은 `resolution=implementation`, `capability=public_web`, `execution_location=android_app`와
  구체적인 `implementation_plan`으로 전달한다. API 키나 별도 수집 서버 준비를 요구하지 않는다.
  데이터 출처가 통상적인 구현 선택이면 Codex가 적합한 출처를 선택·확인한다.
- 생성 앱의 `VibeHttpClient.getText(url)`는 HTML/XML/CSV 등의 원문을 비동기로 가져온다.
  기본 응답 제한은 2 MiB이며 요청별로 최대 8 MiB까지 지정할 수 있다. JSON 객체는 기존 `request`를 사용한다.
  구조화된 정보 추출은 앱 요구에 맞는 파서를 사용하고 메인 스레드에서 수행하지 않는다.
- Codex는 실제 응답과 필요한 필드를 확인하고 출처 접근 조건·robots 지시·요청 제한을 반영한다.
  로그인·CAPTCHA·유료벽·접근 차단을 우회하지 않는다. JavaScript 렌더링이 필요한 화면을
  일반 HTTP만으로 수집할 수 있다고 가정하지 않는다. 실패 시 자료 없음/재시도 상태를 보여준다.
- 상시 서버 크롤러, 임의 서버 배포, 비공개 데이터 접근이나 브라우저 자동화 서비스까지 제공하는 것은 아니다.
  그런 기능이 꼭 필요하면 실제 준비 상태를 확인한다. 단순히 키가 없다는 이유로 API를 강요하지 않는다.
- 기존 Task의 카탈로그 연결 ID와 저장된 키는 유지한다. 이전의 완전한 연결 스냅샷에 들어 있는
  설정 이름·발급 주소로 기존 어댑터를 복구하며, 새 분석에서는 명시적인 제공자 식별자를 사용한다.

키워드 기반 구현 불가 판정·브랜드명 치환·앱 종류별 질문 목록과 저장/API 조건의 추측 보충은 제거했다.
제공자별 키 취급, 앱 등록 및 서명 검증은 실제 지원 범위를 나타내는 계약으로 유지한다.

추가 DB 마이그레이션이나 기존 대화 삭제는 필요하지 않다. 다음 요청에서 현재 명세를 분석해 조건 목록을 갱신한다.

## 우선 등록 권장

| 우선순위 | 제공자 | 환경변수 | 현재 처리 |
|---|---|---|---|
| 1 | OpenAI API | `APP_RUNTIME_OPENAI_API_KEY` | 기존 VibeFactory 서버 프록시 지원 |
| 1 | Google Maps Platform | `GOOGLE_MAPS_API_KEY` | Android 최종 빌드 주입 지원, 앱별 제한 필요 |
| 2 | Firebase | `FIREBASE_CONFIG_JSON` | 프로젝트·보안 규칙·생성 앱별 등록 기능 추가 필요 |
| 2 | Supabase | `SUPABASE_URL`, `SUPABASE_ANON_KEY` | RLS·사용자 격리·클라이언트 주입 기능 추가 필요 |
| 2 | Google OAuth | `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` | 사용자별 OAuth 토큰 서버 저장 기능 추가 필요 |
| 2 | 공공데이터포털 | `DATA_GO_KR_SERVICE_KEY` | 참가자 연구용 키 등록 및 최종 빌드 주입 지원 |
| 2 | OpenWeather | `OPENWEATHER_API_KEY` | 참가자 연구용 키 등록 및 최종 빌드 주입 지원 |
| 3 | SendGrid 이메일 발송 | `SENDGRID_API_KEY` | 서버 예약·발송 어댑터 추가 필요 |
| 3 | Twilio 문자 발송 | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` | 서버 발송 어댑터 추가 필요 |
| 3 | Kakao Developers | `KAKAO_NATIVE_APP_KEY`, `KAKAO_REST_API_KEY` | 제품별 SDK·서버 어댑터 추가 필요 |
| 3 | NAVER Developers / Maps | `NAVER_MAP_CLIENT_ID`, `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | 제품별 SDK·서버 어댑터 추가 필요 |
| 3 | YouTube Data API | `YOUTUBE_API_KEY` | 서버 어댑터와 할당량 관리 추가 필요 |
| 3 | Toss Payments | `TOSS_PAYMENTS_CLIENT_KEY`, `TOSS_PAYMENTS_SECRET_KEY` | 결제 승인·웹훅 서버 구현 추가 필요 |

## 로컬 등록 예시

```bash
mkdir -p ~/.vibefactory
chmod 700 ~/.vibefactory
touch ~/.vibefactory/integrations.env
chmod 600 ~/.vibefactory/integrations.env
```

`~/.vibefactory/integrations.env`에는 실제로 준비한 항목만 기록한다.

```bash
export APP_RUNTIME_OPENAI_API_KEY='...'
export GOOGLE_MAPS_API_KEY='...'
export GOOGLE_MAPS_ALLOWED_PACKAGES='kr.ac.kangwon.hai.generated.example'
```

관리자가 사전 등록한 값은 `run-local-server.sh`로 서버를 다시 시작하면 전체 Task에서 사용할 수 있다. 참가자가 채팅에 등록한 지원 API 키는 해당 Task와 그 Task에서 분기한 작업에만 적용되며 서버 재시작이 필요 없다.

## 참가자와 연구원 역할

### 참가자가 채팅에 등록할 수 있는 항목

- OpenWeather 연구용 API 키: 해당 Task의 최종 앱 빌드에 주입
- 공공데이터포털 일반 인증키: 해당 Task의 최종 앱 빌드에 주입

채팅에는 키만 입력한다. 서버는 형식을 확인한 뒤 등록 상태를 다시 검사하고, 모든 필수 조건이 준비되면 생성 프롬프트 확인 단계로 자동 전환한다.

### 담당 연구원이 설정하는 항목

- OpenAI 서버 API 키, 결제 상태와 사용량 한도. 서버 키가 준비된 조건은 분석 Agent가 별도 확인 질문을 반환해도 사전조건 검토에서 통과시킨다.
- Android 패키지명과 배포 인증서 지문 등록
- Firebase·Kakao·NAVER 등 제공자 애플리케이션 등록
- OAuth 클라이언트, 리디렉션 주소와 동의 화면
- 서비스 계정, 서버 비밀 값, 발신 도메인·전화번호, 결제 계정과 웹훅

참가자 화면에는 패키지명이나 인증서 지문 대신 `담당 연구원에게 문의해 주세요`라고 표시한다. 기술 절차와 실제 설정값은 관리자 문서와 서버 설정에서만 관리한다.

## 주요 발급 경로

- OpenAI: https://platform.openai.com/api-keys
- Google Maps Platform: https://developers.google.com/maps/documentation/android-sdk/get-api-key
- Firebase Android: https://firebase.google.com/docs/android/setup
- Supabase Kotlin: https://supabase.com/docs/guides/getting-started/quickstarts/kotlin
- Google OAuth: https://developers.google.com/identity/protocols/oauth2
- 공공데이터포털: https://www.data.go.kr/
- OpenWeather: https://openweathermap.org/api
- Kakao Developers: https://developers.kakao.com/docs/ko/tutorial/start
- NAVER Developers: https://developers.naver.com/docs/common/openapiguide/appregister.md
- YouTube Data API: https://developers.google.com/youtube/v3/getting-started
- AWS SES: https://docs.aws.amazon.com/ses/latest/dg/setting-up.html
- Toss Payments: https://docs.tosspayments.com/guides/v2/get-started/payment-flow

## Google Maps 추가 주의

`GOOGLE_MAPS_API_KEY`를 한 번 등록하는 것만으로 보안 설정이 끝나지 않는다. 생성 앱마다 패키지명이 다르므로 Google Cloud Console의 Android 앱 제한에 해당 패키지명과 VibeFactory 배포 서명 인증서 SHA를 추가해야 한다. 등록을 마친 패키지명은 `GOOGLE_MAPS_ALLOWED_PACKAGES`에도 쉼표로 구분해 추가한다. 서버는 키와 현재 생성 앱 패키지명이 모두 등록된 경우에만 준비 완료로 판정한다. Maps SDK for Android, Places API, Routes API 등 실제 사용하는 API만 허용한다.

대량 앱 생성에서는 앱마다 별도 키를 만드는 방식이 프로젝트 키 개수와 운영 비용 측면에서 확장되지 않을 수 있다. 연구용 앱 수, 키 재사용 범위, 앱별 패키지 제한, 사용량 상한을 먼저 정해야 한다.
