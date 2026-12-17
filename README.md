# VibeFactory

VibeFactory에서 만들고 싶은 앱을 설명하면 서버가 코드를 작성하고 APK를 빌드합니다. 휴대폰에 설치해서 써 보고, 바꾸고 싶은 부분은 같은 채팅에서 이어서 요청할 수 있습니다.

Android Studio에서 프로젝트를 열 때는 [vibefactory/](vibefactory/)를 선택하세요. 실험에서 참가자들이 사용한 호스트 앱입니다. [BaseProject/](BaseProject/)는 [서버](server/)가 새 앱을 만들 때마다 복사해 쓰는 Android 프로젝트입니다.

## 로컬에서 실행하기

macOS 기준입니다. 안드로이드폰 한 대를 USB로 연결해서 먼저 서버와 통신이 되는지 확인해 봅니다. 여기까지는 API 키와 서명키가 필요 없습니다.

### 서버

Python 3.11 이상이 필요합니다. 이 README가 있는 폴더에서 [run-local-server.sh](run-local-server.sh)를 실행합니다.

```bash
HOST=127.0.0.1 SERVER_BASE_URL=http://127.0.0.1:8000 \
  MOCK_CODEX=1 INTENT_AGENT_ENABLED=0 LOCAL_SERVER_PROMPTS=0 \
  ./run-local-server.sh
```

첫 실행 때 `server/.venv`를 만들고 패키지를 설치합니다. `python3` 대신 다른 버전을 쓰려면 명령 앞에 `PYTHON_BIN=python3.13`처럼 붙이면 됩니다.

서버를 켜 둔 채 다른 터미널에서 확인합니다.

```console
$ curl -fsS http://127.0.0.1:8000/health
{"status":"ok"}
$ curl -fsS 'http://127.0.0.1:8000/tasks?device_id=handoff-check'
{"tasks":[]}
```

처음에는 작업 목록이 비어 있습니다. `MOCK_CODEX=1`로 띄운 서버에서는 실제로 설치할 수 있는 APK가 나오지 않습니다.

### 휴대폰에 Vibe Factory 설치하기

JDK 17과 Android Studio를 설치하고 SDK Manager에서 Android SDK Platform 36, Build-Tools, Platform-Tools를 받습니다. 아래는 Mac의 기본 SDK 경로입니다. 설치 위치가 다르면 `ANDROID_HOME`을 바꿔 주세요.

```bash
export JAVA_HOME="$(/usr/libexec/java_home -v 17)"
export ANDROID_HOME="$HOME/Library/Android/sdk"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$PATH"
```

휴대폰에서 USB 디버깅을 켜고 Mac에 연결합니다. `adb devices`에 기기 상태가 `device`로 나오면 이 README가 있는 폴더에서 실행하세요.

```bash
adb reverse tcp:8000 tcp:8000
cd vibefactory
VIBE_SERVER_BASE_URL=http://127.0.0.1:8000 ./gradlew :app:installDebug
```

`VIBE_SERVER_BASE_URL`을 생략하면 [기본 설정](vibefactory/app/build.gradle.kts)에 따라 연구실 서버(`http://KangwonHaiLab.iptime.org:8000`)로 연결될 수 있습니다. 요청에 기기 ID와 전화번호가 포함되니 접속 주소를 먼저 확인하세요.

휴대폰 브라우저에서 `http://127.0.0.1:8000/health`를 열어 봅니다. Mac에서만 열리면 `adb reverse tcp:8000 tcp:8000`을 다시 실행해 보세요. USB를 뺐다가 꽂으면 연결이 풀릴 때가 있습니다.

같은 서버를 쓰는 참가자에게는 같은 APK를 설치하면 됩니다. 기기 ID는 앱이 자동으로 만듭니다. 처음 실행할 때 전화 권한을 허용해야 하고, 회선 번호를 읽지 못하면 채팅 화면으로 넘어가지 못합니다. 이때는 번호를 읽을 수 있는 실기기(API 26 이상)로 테스트하세요.

### Android Studio에서 바로 실행하기

Gradle JDK를 17로 맞추고, `~/.gradle/gradle.properties`에 아래 한 줄을 추가합니다. 터미널에서 빌드할 때 지정한 주소는 Android Studio에 저장되지 않습니다.

```properties
VIBE_SERVER_BASE_URL=http://127.0.0.1:8000
```

같은 이름의 환경변수가 있으면 그 값이 우선합니다. SDK 경로는 `vibefactory/local.properties`의 `sdk.dir`에서 확인할 수 있습니다.

## 에뮬레이터나 Wi-Fi로 연결하려면

서버 주소를 두 곳에 지정합니다. 호스트 앱은 `VIBE_SERVER_BASE_URL`로 요청을 보내고, 서버는 `SERVER_BASE_URL`로 APK 다운로드 링크를 만듭니다. 생성한 앱도 `SERVER_BASE_URL`로 접속합니다.

| 접속 방법 | 서버의 `HOST` | 두 변수에 넣을 주소 |
| --- | --- | --- |
| USB로 연결한 휴대폰 | `127.0.0.1` | `http://127.0.0.1:8000` |
| 서버와 같은 Mac에서 실행한 에뮬레이터 | `127.0.0.1` | `http://10.0.2.2:8000` |
| 같은 Wi-Fi에 연결한 휴대폰 | `0.0.0.0` | 예를 들어 `http://192.168.0.20:8000` |

Wi-Fi에서는 예시 IP를 서버 컴퓨터의 내부 IP로 바꿔 주세요. 신뢰할 수 있는 내부망에서만 사용합니다. `adb reverse`는 USB로 연결할 때만 필요합니다.

채팅은 되는데 APK 다운로드만 안 된다면 서버 시작 로그에서 `SERVER_BASE_URL`을 확인해 보세요. 주소가 APK에 들어가므로 주소를 바꾼 뒤에는 서버를 재시작하고 해당 앱도 다시 빌드해야 합니다. `PORT`를 바꿀 때는 두 URL과 USB 연결 명령의 포트도 맞춰 주세요.

## 실제로 앱 만들기

`Ctrl+C`로 모의 서버를 끕니다. 새 앱은 서버에서 빌드하므로 서버 터미널에도 위의 `JAVA_HOME`, `ANDROID_HOME`, `PATH` 설정이 필요합니다. 서버를 다른 컴퓨터에서 돌린다면 그쪽에도 JDK 17과 Android SDK Platform 36, Build-Tools를 설치하세요.

### 서버 계정과 서명키

서버에서 `codex --version`으로 CLI 설치를 확인하고 `codex login`으로 로그인합니다. 코드 생성에는 이 계정을, 채팅에서 요구사항을 정리할 때는 OpenAI API 키를 씁니다.

`mkdir -p ~/.vibefactory/signing`으로 폴더를 만들고 아래 두 파일을 작성합니다. 서버가 시작할 때 읽어 오는 파일입니다. 키와 비밀번호는 소스에 넣거나 공유하지 마세요.

`~/.vibefactory/integrations.env`

```bash
export OPENAI_API_KEY='<서버에서 사용할 API 키>'
```

`~/.vibefactory/signing/generated-app-signing.env`

```bash
export GENERATED_APP_KEYSTORE_PATH="$HOME/.vibefactory/signing/generated-app.jks"
export GENERATED_APP_KEYSTORE_PASSWORD='<키 저장소 비밀번호>'
export GENERATED_APP_KEY_ALIAS='<키 별칭>'
export GENERATED_APP_KEY_PASSWORD='<키 비밀번호>'
```

서버는 이 키로 새 APK에 서명합니다. Android Studio의 **Build → Generate Signed Bundle / APK → APK → Create new**에서 키를 만들고 `GENERATED_APP_KEYSTORE_PATH`에 서버의 키 파일 절대 경로를 넣어 주세요. 이미 설치된 앱을 업데이트하려면 기존 서명과 호환되는 키가 필요합니다.

### 서버 다시 띄우기

`run-local-server.sh`가 있는 폴더에서 실행합니다. 아래는 USB 연결 예시입니다.

```bash
HOST=127.0.0.1 SERVER_BASE_URL=http://127.0.0.1:8000 \
  MOCK_CODEX=0 INTENT_AGENT_ENABLED=1 LOCAL_SERVER_PROMPTS=0 \
  ./run-local-server.sh
```

이제부터는 모델 사용량이 발생합니다. Vibe Factory에서 **새 채팅**을 열고 “버튼을 누를 때마다 숫자가 1씩 올라가는 앱을 만들어 줘”라고 요청해 보세요. 요구사항을 확인하고 생성이 끝나면 **APK 다운로드**를 눌러 설치할 수 있습니다.

요구사항 검토 중에 오류가 나면 API 키와 `INTENT_AGENT_MODEL`을, 코드 생성 중이면 Codex 로그인과 `CODEX_MODEL`을 확인하세요. 생성한 앱의 AI 기능에 다른 키나 모델을 쓰려면 `integrations.env`에 `APP_RUNTIME_OPENAI_API_KEY`나 `APP_RUNTIME_MODEL`을 지정하면 됩니다.

다른 API가 필요한 앱은 [외부 서비스 연동 안내](server/EXTERNAL_INTEGRATIONS.md)를 참고하세요.

## 작업 파일과 DB

`server/`와 `BaseProject/`는 `run-local-server.sh` 옆에 두고 `vibefactory/`는 따로 옮겨도 됩니다. 작업 파일은 기본적으로 `server/`에 저장됩니다.

```text
server/
├── native_workspaces/   # 작업별 코드, 수정 이력, 로그, APK
├── native_tasks.db      # 생성·수정 요청과 진행 상태
├── native_app_data.db   # 생성한 앱에서 저장한 데이터
└── .native_tooling/     # 빌드 캐시
```

실험 당시의 DB는 NAS에 그대로 두고 로컬에서는 새 DB를 쓰세요. 예를 들어 작업 파일과 DB를 소스 밖에 모아 두려면 서버를 띄우기 전에 아래처럼 설정합니다.

```bash
mkdir -p "$HOME/VibeFactoryData"
export WORKSPACES_ROOT="$HOME/VibeFactoryData/workspaces"
export DB_PATH="$HOME/VibeFactoryData/tasks.db"
export APP_DATA_DB_PATH="$HOME/VibeFactoryData/app-data.db"
```

경로를 바꿔도 기존 데이터는 원래 자리에 남습니다. 템플릿은 `BASE_PROJECT_PATH`, 빌드 캐시는 `BUILD_CACHE_ROOT`로 위치를 바꿀 수 있습니다. 작업별 빌드 과정은 [서버 README](server/README.md)에 정리돼 있습니다.

## 참고

- 두 설정 파일은 `VIBEFACTORY_INTEGRATIONS_ENV_FILE`과 `GENERATED_APP_SIGNING_ENV_FILE`로 경로를 바꿀 수 있습니다.
- 설치 명령에서 `:app:installDebug`를 `:app:assembleDebug`로 바꾸면 `vibefactory/app/build/outputs/apk/debug/app-debug.apk`만 만듭니다.
- 압축을 푼 뒤 실행 권한 오류가 나면 이 폴더에서 `chmod +x run-local-server.sh vibefactory/gradlew BaseProject/gradlew`를 실행하세요.
- `apksigner`를 찾지 못하면 서버의 Build-Tools 설치 경로를 확인하세요. 서버는 `ANDROID_SDK_ROOT`를 `ANDROID_HOME`보다 먼저 확인합니다.
