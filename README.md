# VibeFactory

휴대폰에서 만들고 싶은 앱을 설명하면 Mac에서 Codex가 코드를 작성하고 서버가 설치 파일(APK)을 만듭니다. 먼저 USB로 연결한 안드로이드폰에 **Vibe Factory**를 설치합니다. 이 앱에서 **숫자 세기 앱**을 만들어 같은 폰에 설치해 봅니다.

[Codex 로그인](#2-codex-로그인) · [서버 실행](#4-실제-서버-실행) · [호스트 앱 설치](#5-휴대폰에-호스트-앱-설치) · [서버 주소 바꾸기](#호스트-앱의-서버-주소-바꾸기) · [문제 해결](#막히는-지점별-확인-방법)

> **이미 `MOCK_CODEX=1`로 실행했다면** 서버를 켠 터미널에서 `Ctrl+C`를 누르세요. [Codex 로그인](#2-codex-로그인)과 [서명키 준비](#3-서명키-준비)를 마친 뒤 [실제 서버 실행](#4-실제-서버-실행)의 `MOCK_CODEX=0` 명령을 복사해 실행합니다. 같은 주소로 호스트 앱을 설치해 뒀다면 [새 채팅](#6-첫-앱-만들기)부터 시작하세요.

| 하고 싶은 일 | `MOCK_CODEX` | `INTENT_AGENT_ENABLED` | 필요한 것 |
| --- | --- | --- | --- |
| **Codex로 첫 앱 만들기** | **0** | **0** | Codex 로그인, APK 서명키 |
| [AI가 요구사항도 정리하게 하기](#ai로-요구사항까지-정리하기) | 0 | 1 | 위 준비물과 OpenAI API 키 |
| [서버 연결만 확인하기](#연결만-확인하기) | 1 | 0 | Python |

첫 번째 방법으로도 **Codex가 실제로 코드를 작성합니다.** `INTENT_AGENT_ENABLED=0`은 채팅 내용을 별도 AI가 검토하는 단계만 끕니다. 아래 예제는 ChatGPT 계정으로 Codex에 로그인하므로 별도의 OpenAI API 키를 발급받을 필요가 없습니다. 코드 생성에는 해당 계정의 Codex 사용량이 소모됩니다.

## 1. Mac 준비

인터넷에 연결된 Mac, 데이터 전송이 되는 USB 케이블, **회선 전화번호를 읽을 수 있는 Android 8.0 이상 휴대폰**이 필요합니다. 호스트 앱은 전화번호와 기기 ID로 대화 기록을 구분합니다. 번호를 읽지 못하면 채팅을 시작할 수 없습니다.

터미널 창 두 개를 사용합니다. **A는 서버용**, **B는 휴대폰 설치용**입니다. 우선 A에서 시작하세요.

### 소스 받기

이미 소스가 있다면 이 README가 있는 폴더로 이동하세요. 터미널에 `cd`를 입력하고 한 칸 띄운 다음, Finder에서 폴더를 터미널로 끌어다 놓고 Enter를 누릅니다.

GitHub에서 처음 받는다면 다음 명령을 실행하세요. Mac에서 명령줄 개발 도구 설치를 요청하면 설치를 마치고 다시 실행합니다.

```bash
git clone https://github.com/Lsom5064/VibeFactory.git "$HOME/VibeFactory"
cd "$HOME/VibeFactory"
```

`ls`를 실행했을 때 아래 파일과 세 폴더가 함께 보이면 됩니다. 아래 명령은 모두 이 폴더에서 실행합니다.

| 파일 또는 폴더 | 역할 |
| --- | --- |
| [run-local-server.sh](run-local-server.sh) | 서버 실행 스크립트 |
| [server/](server/) | 요청을 받아 Codex를 실행하고 앱을 빌드하는 FastAPI 서버 |
| [vibefactory/](vibefactory/) | 휴대폰에서 대화하고 APK를 받는 호스트 앱. Android Studio에서 열 프로젝트 |
| [BaseProject/](BaseProject/) | 서버가 새 앱을 만들 때마다 복사하는 Android 프로젝트. 직접 설치할 필요가 없습니다. |

### 개발 도구 설치

[Homebrew](https://brew.sh/ko/)가 없다면 먼저 설치하고 설치 마지막에 나오는 **Next steps**를 따르세요. 이미 설치한 도구는 건너뛰어도 됩니다. 마지막 줄은 [Codex CLI](https://developers.openai.com/codex/cli/) 설치 명령입니다.

```bash
brew install python@3.13
brew install --cask temurin@17
brew install --cask codex
```

[Android Studio](https://developer.android.com/studio)를 설치하고 초기 설정을 마칩니다. 시작 화면에서 **More Actions → SDK Manager**를 엽니다. 프로젝트가 열려 있다면 **Tools → SDK Manager**에 있습니다.

1. **SDK Platforms**에서 **Android SDK Platform 36**을 선택합니다.
2. **SDK Tools**에서 **Android SDK Platform-Tools**와 **Android SDK Build-Tools 35.0.0**을 선택합니다. 버전이 안 보이면 **Show Package Details**를 켭니다.
3. **Apply**를 눌러 설치하고 상단의 **Android SDK Location**을 확인합니다.

터미널 A에서 아래를 실행합니다. SDK 위치가 다르면 `ANDROID_HOME`만 실제 경로로 바꾸세요.

```bash
export JAVA_HOME="$(/usr/libexec/java_home -v 17)"
export ANDROID_HOME="$HOME/Library/Android/sdk"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$PATH"
python3.13 --version
java -version
adb version
ls "$ANDROID_HOME/platforms/android-36/android.jar" "$ANDROID_HOME/build-tools/35.0.0/apksigner"
```

Python 3.13, Java 17, adb 버전과 마지막 두 파일 경로가 나오는지 확인합니다. Python 3.11 이상을 이미 쓰고 있다면 아래 명령의 `python3.13`을 해당 실행 파일 이름으로 바꿔도 됩니다.

## 2. Codex 로그인

**서버를 실행할 Mac의 같은 사용자 계정**으로 터미널 A에서 실행합니다.

```bash
codex --version
codex login
```

1. 브라우저가 열리면 Codex를 사용할 수 있는 ChatGPT 계정으로 로그인하고 연결을 승인합니다. 자동으로 열리지 않으면 터미널에 나온 로그인 주소를 직접 엽니다.
2. 터미널로 돌아와 아래 명령으로 로그인 상태를 확인합니다. 이미 로그인해 있다면 이 명령만 실행해도 됩니다.

```bash
codex login status
```

`Logged in using ChatGPT`처럼 로그인 방식이 표시되면 됐습니다. `Not logged in`이면 다음 단계로 넘어가기 전에 다시 로그인하세요. 브라우저 인증이 어려우면 `codex login --device-auth`를 실행하고 터미널에 나온 주소와 일회용 코드로 인증할 수 있습니다. [Codex 인증 안내](https://developers.openai.com/codex/auth/)

## 3. 서명키 준비

Android에 설치할 APK에는 서명이 필요합니다. 호스트 앱은 Gradle이 디버그 키로 서명합니다. **새로 생성하는 앱**은 서버에 별도 키가 필요합니다.

처음 한 번만 터미널 A에 아래 블록 전체를 붙여 넣으세요. 임의의 비밀번호를 만들고 키와 설정 파일을 소스 폴더 밖에 저장합니다. 마지막 닫는 괄호까지 복사하세요. 기존 파일은 덮어쓰지 않습니다.

```bash
(
  set -e
  umask 077
  mkdir -p "$HOME/.vibefactory/signing"
  cd "$HOME/.vibefactory/signing"
  if [ -e generated-app.jks ] || [ -e generated-app-signing.env ]; then
    echo "기존 서명 파일이 있어 새로 만들지 않았습니다."
    exit 0
  fi
  export VF_PASS="$(openssl rand -hex 32)"
  keytool -genkeypair -storetype JKS -keystore generated-app.jks \
    -alias vibefactory -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=VibeFactory" -storepass:env VF_PASS -keypass:env VF_PASS
  cat > generated-app-signing.env <<EOF
export GENERATED_APP_KEYSTORE_PATH="$HOME/.vibefactory/signing/generated-app.jks"
export GENERATED_APP_KEYSTORE_PASSWORD="$VF_PASS"
export GENERATED_APP_KEY_ALIAS="vibefactory"
export GENERATED_APP_KEY_PASSWORD="$VF_PASS"
EOF
  echo "서명키 준비 완료"
)
```

`서명키 준비 완료`가 나오면 다음 두 파일이 생깁니다. JKS 형식에 대한 경고가 나와도 완료 문구와 두 파일이 확인되면 진행할 수 있습니다.

```bash
ls -l "$HOME/.vibefactory/signing/generated-app.jks" \
      "$HOME/.vibefactory/signing/generated-app-signing.env"
```

기존 파일이 있다고 나오면 두 파일이 모두 있는지 확인하세요. 설정 파일에는 키 경로, 비밀번호, 별칭이 들어 있습니다. 설치한 앱을 나중에 [업데이트하려면 같은 키](https://developer.android.com/studio/publish/app-signing)가 필요하므로 두 파일을 안전하게 보관하고 GitHub에 올리지 마세요.

## 4. 실제 서버 실행

**터미널 A**에서 실행합니다. 모의 서버를 켜 둔 상태라면 먼저 해당 창에서 `Ctrl+C`로 종료하세요. `MOCK_CODEX` 값은 서버를 시작할 때 읽습니다. 소스 파일은 수정할 필요가 없습니다.

```bash
PYTHON_BIN=python3.13 HOST=127.0.0.1 PORT=8000 SERVER_BASE_URL=http://127.0.0.1:8000 \
  MOCK_CODEX=0 INTENT_AGENT_ENABLED=0 LOCAL_SERVER_PROMPTS=0 \
  ./run-local-server.sh
```

첫 실행 시 `server/.venv`를 만들고 필요한 Python 패키지를 설치합니다. 로그에 아래 항목이 보이면 **A는 그대로 켜 두고 B로 이동**합니다.

- `SERVER_BASE_URL=http://127.0.0.1:8000`
- `GENERATED_APP_KEYSTORE_PATH=` 뒤에 방금 만든 키 파일의 경로
- `Application startup complete.`

**터미널 B**에서 서버 응답을 확인합니다.

```bash
curl -fsS http://127.0.0.1:8000/health
```

`{"status":"ok"}`가 나오면 서버가 요청을 받을 준비가 됐습니다. 이 응답만으로 Codex 로그인이나 APK 빌드까지 확인되지는 않습니다.

## 5. 휴대폰에 호스트 앱 설치

1. 휴대폰 설정에서 **빌드 번호**를 일곱 번 누릅니다. 갤럭시는 보통 **휴대전화 정보 → 소프트웨어 정보**에 있습니다.
2. **개발자 옵션 → USB 디버깅**을 켜고 Mac과 휴대폰을 USB로 연결합니다. 잠금을 풀고 이 Mac의 USB 디버깅을 허용합니다.
3. **터미널 B**에서도 소스 폴더로 이동하고 Java와 Android SDK 경로를 설정합니다. 다른 위치에 소스를 받았다면 첫 줄을, SDK 위치가 다르면 `ANDROID_HOME`을 바꾸세요.

```bash
cd "$HOME/VibeFactory"
export JAVA_HOME="$(/usr/libexec/java_home -v 17)"
export ANDROID_HOME="$HOME/Library/Android/sdk"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$PATH"
adb devices
```

기기 번호 옆에 `device`가 표시된 휴대폰 한 대만 연결하세요. 목록이 비면 데이터 케이블과 [USB 디버깅 설정](https://developer.android.com/studio/run/device)을 확인합니다. `unauthorized`라면 휴대폰에서 디버깅 허용 창을 확인하고 `adb devices`를 다시 실행하세요.

**터미널 B**에서 휴대폰의 8000번 포트를 Mac으로 연결하고 호스트 앱을 설치합니다. 다른 서버를 쓰려면 [호스트 앱의 서버 주소 바꾸기](#호스트-앱의-서버-주소-바꾸기)를 먼저 읽으세요.

```bash
adb reverse tcp:8000 tcp:8000
VIBE_SERVER_BASE_URL=http://127.0.0.1:8000 \
  ./vibefactory/gradlew -p vibefactory :app:installDebug
```

> `VIBE_SERVER_BASE_URL`을 빼면 [기본 설정](vibefactory/app/build.gradle.kts)에 따라 연구실 서버로 전화번호와 기기 ID가 전송될 수 있습니다. 주소가 있는 줄부터 `:app:installDebug`까지 함께 복사하세요.

`BUILD SUCCESSFUL`이 나오면 휴대폰 브라우저에서 `http://127.0.0.1:8000/health`를 엽니다. Mac과 같은 응답이 나오면 휴대폰에서 **Vibe Factory**를 열고 전화 권한을 허용합니다. USB 방식으로 서버에 접속하는 동안에는 케이블을 연결해 두세요.

## 6. 첫 앱 만들기

**새 채팅**에서 아래 문장을 보내세요. 외부 서비스나 별도의 데이터가 필요 없는 예제입니다.

> 숫자 세기 앱을 만들어줘. 처음에는 0을 보여 주고, +1 버튼을 누르면 1씩 더해 줘. 초기화 버튼을 누르면 0으로 돌아가게 해 줘. 로그인과 서버 저장은 필요 없어.

1. 추가 질문이 오면 같은 채팅에서 답합니다. 예를 들어 저장 여부를 물으면 “앱을 다시 열 때는 0부터 시작해 줘”라고 답하세요.
2. **내용 확인·수정**을 누릅니다. **앱 요청 내용 확인** 화면에서 **이 내용으로 앱 만들기**를 눌러야 코드 생성이 시작됩니다.
3. 서버가 코드를 작성하고 빌드하는 동안 터미널 A를 열어 둡니다. 첫 빌드는 Gradle과 라이브러리를 내려받아 시간이 걸릴 수 있습니다.
4. 완료 메시지가 뜨면 **다운로드** 또는 **APK 다운로드**를 누릅니다. Android가 설치 권한을 요청하면 직접 빌드한 Vibe Factory에 대해 **이 출처 허용**을 켜고 돌아와 **설치**를 누릅니다.
5. **앱 열기**를 누르고 `+1`을 두 번 눌러 2가 되는지, **초기화**를 눌러 0으로 돌아가는지 확인합니다.

수정도 해 보려면 같은 채팅에 “숫자를 1씩 줄이는 −1 버튼도 넣어 줘”라고 보내세요. 새 버전이 완성되면 다시 내려받아 업데이트합니다.

다 썼다면 터미널 A에서 `Ctrl+C`로 서버를 끄고 B에서 `adb reverse --remove tcp:8000`을 실행합니다. 다음에 같은 주소로 실행할 때는 호스트 앱을 다시 설치할 필요가 없습니다. 새 터미널에 [Java와 SDK 경로](#1-mac-준비)를 설정하고 [서버를 켠 뒤](#4-실제-서버-실행) USB를 연결하고 `adb reverse tcp:8000 tcp:8000`을 다시 실행하세요.

## 호스트 앱의 서버 주소 바꾸기

Vibe Factory는 **빌드할 때 접속 주소를 APK에 저장**합니다. 설치된 앱에는 서버를 고르는 메뉴가 없습니다. [호스트 앱 설정](vibefactory/app/build.gradle.kts)에서 읽는 `VIBE_SERVER_BASE_URL`을 바꾸고 호스트 앱을 다시 빌드해 설치합니다.

- **이미 운영 중인 서버로 접속**한다면 휴대폰에서 해당 서버의 `/health`가 열리는지 확인한 뒤 아래 **B**만 실행하세요.
- **내 Mac에서 USB 대신 Wi-Fi로 연결**하려면 **A와 B를 모두** 바꿉니다. 아래는 Mac의 IP가 `192.168.0.20`인 예입니다. Mac의 **시스템 설정 → Wi-Fi → 연결된 네트워크의 세부사항 → TCP/IP**에서 IPv4 주소를 확인하고 예시의 IP를 모두 교체하세요.

전화번호와 요청 내용이 전송됩니다. HTTP 예제는 신뢰할 수 있는 내부망에서만 사용하세요. 서버를 인터넷에 그대로 공개하지 마세요.

### A. 서버가 알려 줄 다운로드 주소 바꾸기

서버를 `Ctrl+C`로 끄고 같은 터미널에서 다시 실행합니다. 아래는 [첫 앱 예제](#4-실제-서버-실행)와 같은 생성 설정입니다. AI로 요구사항을 검토하고 있었다면 `INTENT_AGENT_ENABLED=1`을 유지하세요.

```bash
PYTHON_BIN=python3.13 HOST=192.168.0.20 PORT=8000 \
  SERVER_BASE_URL=http://192.168.0.20:8000 \
  MOCK_CODEX=0 INTENT_AGENT_ENABLED=0 LOCAL_SERVER_PROMPTS=0 \
  ./run-local-server.sh
```

휴대폰을 같은 Wi-Fi에 연결하고 브라우저에서 `http://192.168.0.20:8000/health`를 엽니다. `{"status":"ok"}`가 나오지 않으면 Mac의 IP, 방화벽, 두 기기가 같은 네트워크에 있는지 먼저 확인하세요.

### B. 호스트 앱에 새 주소를 넣고 설치하기

[5단계](#5-휴대폰에-호스트-앱-설치)처럼 휴대폰을 USB로 연결하고 터미널 B에서 실행합니다. 예를 들어 서버 주소가 `https://apps.example.org`라면 첫 줄의 `http://192.168.0.20:8000` 전체를 그 주소로 바꿉니다. **주소 끝에 `/health`, `/generate` 등은 붙이지 마세요.**

```bash
VIBE_SERVER_BASE_URL=http://192.168.0.20:8000 \
  ./vibefactory/gradlew -p vibefactory :app:installDebug
```

설치가 끝나면 USB를 빼고 Vibe Factory를 다시 열어 **새 채팅**을 시작하세요. Wi-Fi 연결에는 `adb reverse`가 필요 없습니다. 앱에서 메시지를 보냈을 때 새 서버 터미널에 `POST /generate`가 찍히면 연결된 것입니다. 서버를 바꿔도 기존 서버의 대화와 저장 데이터가 자동으로 옮겨지지는 않습니다.

빌드에 들어간 주소는 터미널 B에서 다음 명령으로 확인할 수 있습니다.

```bash
grep 'VIBE_SERVER_BASE_URL =' vibefactory/app/build/generated/source/buildConfig/debug/kr/ac/kangwon/hai/vibefactory/BuildConfig.java
```

### Android Studio에서 주소를 지정하려면

1. [vibefactory/](vibefactory/)를 열고 Gradle JDK를 17로 설정합니다.
2. Mac의 `~/.gradle/gradle.properties`에 아래 한 줄을 추가하거나 기존 값을 수정합니다. 파일이 없으면 터미널에서 `mkdir -p "$HOME/.gradle"`을 실행한 후 `nano "$HOME/.gradle/gradle.properties"`로 만들 수 있습니다.

```properties
VIBE_SERVER_BASE_URL=http://192.168.0.20:8000
```

3. 저장하고 **Sync Project with Gradle Files**를 실행한 뒤 휴대폰을 선택하고 **Run**을 누릅니다. 터미널 명령 앞에 한 번 지정한 주소는 Android Studio에 저장되지 않습니다.

환경변수 → Gradle 속성 → 코드의 기본 주소 순서로 적용됩니다. 환경변수가 남아 있으면 터미널에서 `unset VIBE_SERVER_BASE_URL`로 해제하세요. `local.properties`의 `sdk.dir`은 Android SDK 경로입니다.

### 어떤 주소를 써야 하나요?

| 연결 방법 | 서버가 요청을 받는 `HOST` | `VIBE_SERVER_BASE_URL`과 `SERVER_BASE_URL`에 넣을 주소 |
| --- | --- | --- |
| USB와 `adb reverse` | `127.0.0.1` | `http://127.0.0.1:8000` |
| 같은 Wi-Fi | Mac의 내부 IP | 예시 `http://192.168.0.20:8000` |
| Mac의 Android 에뮬레이터 | `127.0.0.1` | `http://10.0.2.2:8000` |

`HOST`에 쓰는 `0.0.0.0`은 모든 인터페이스에서 요청을 받는 설정이므로 휴대폰 접속 주소로 쓰지 않습니다. 포트를 바꾸면 `PORT`, 두 주소와 USB의 `adb reverse` 명령도 같은 포트로 맞추세요. 에뮬레이터는 전화번호를 읽지 못하면 채팅 화면에 들어갈 수 없습니다.

**채팅은 되는데 다운로드만 실패**하면 서버의 `SERVER_BASE_URL`을 확인하세요. 서버가 이 값으로 APK 링크를 만들고, 생성한 앱도 데이터 저장이나 AI 요청에 이 주소를 사용합니다. 이미 설치한 생성 앱이 새 서버를 사용하려면 그 앱도 새 주소로 다시 빌드해 설치해야 합니다. 서버만 이전했다면 새 서버에도 기존 작업 정보가 있어야 같은 작업을 이어갈 수 있습니다.

## AI로 요구사항까지 정리하기

“운동 기록 앱을 만들어줘”처럼 짧은 요청에 대해 AI가 필요한 화면이나 저장 방식을 물어보게 하려면 이 설정을 사용하세요. **Codex 로그인은 코드 생성용이고, 이 단계는 OpenAI API 키를 별도로 사용합니다.** [API 사용량은 ChatGPT 구독과 별도로 청구됩니다](https://developers.openai.com/api/docs/quickstart).

1. [OpenAI Platform의 API Keys](https://platform.openai.com/api-keys)에서 사용할 프로젝트를 선택하고 **Create new secret key**로 키를 만듭니다. 해당 조직의 [결제 설정과 잔액](https://platform.openai.com/settings/organization/billing/overview)도 확인하세요.
2. 서버를 `Ctrl+C`로 끄고 터미널 A에서 설정 파일을 엽니다.

```bash
mkdir -p "$HOME/.vibefactory"
touch "$HOME/.vibefactory/integrations.env"
chmod 600 "$HOME/.vibefactory/integrations.env"
nano "$HOME/.vibefactory/integrations.env"
```

3. 편집기에 아래 한 줄을 넣고 따옴표 안의 예시를 발급받은 키로 바꿉니다. 기존 `OPENAI_API_KEY` 줄이 있으면 그 줄만 수정합니다. `Ctrl+O`, Enter, `Ctrl+X` 순서로 저장하고 닫습니다. 이 키는 호스트 앱, 채팅, Git 저장소에 넣지 마세요.

```bash
export OPENAI_API_KEY='여기에_발급받은_키를_붙여넣으세요'
```

4. 터미널 A에서 아래 명령으로 다시 시작합니다. [4단계](#4-실제-서버-실행)와 달라진 값은 `INTENT_AGENT_ENABLED=1`입니다. 휴대폰에서는 **새 채팅**을 엽니다.

```bash
PYTHON_BIN=python3.13 HOST=127.0.0.1 PORT=8000 SERVER_BASE_URL=http://127.0.0.1:8000 \
  MOCK_CODEX=0 INTENT_AGENT_ENABLED=1 LOCAL_SERVER_PROMPTS=0 \
  ./run-local-server.sh
```

생성된 앱 자체에서 AI 요약이나 대화 기능을 쓸 때는 서버가 `APP_RUNTIME_OPENAI_API_KEY`를 우선 사용하고, 없으면 `OPENAI_API_KEY`를 사용합니다. 이때의 모델은 `APP_RUNTIME_MODEL`로 지정합니다. 다른 서비스는 [외부 연동 안내](server/EXTERNAL_INTEGRATIONS.md)를 참고하세요.

## 막히는 지점별 확인 방법

| 증상 | 확인할 것 |
| --- | --- |
| `command not found` 또는 `Permission denied` | [1단계](#1-mac-준비)에서 해당 도구의 버전을 확인하세요. 압축을 푼 뒤 실행 권한만 없다면 `chmod +x run-local-server.sh vibefactory/gradlew BaseProject/gradlew`를 실행합니다. |
| `Address already in use` | 8000번 포트를 사용 중인 이전 서버 창에서 `Ctrl+C`를 누르세요. 다른 프로그램이라면 아래 [서버 주소 바꾸기](#호스트-앱의-서버-주소-바꾸기)을 참고해 포트를 바꿉니다. |
| Mac에서만 `/health`가 열림 | B에서 `adb devices`를 확인하고 `adb reverse tcp:8000 tcp:8000`을 다시 실행합니다. USB를 뺐다가 꽂으면 다시 연결해야 합니다. |
| 휴대폰 브라우저는 되지만 앱이 연결되지 않음 | B에서 [5단계](#5-휴대폰에-호스트-앱-설치)의 주소를 포함한 설치 명령을 다시 실행합니다. 이미 빌드한 호스트 앱은 서버를 재시작해도 접속 주소가 바뀌지 않습니다. |
| 첫 화면에서 전화 권한 안내가 반복됨 | 앱 설정에서 전화 권한을 확인하세요. 허용 후에도 회선 번호를 읽지 못하면 번호가 인식되는 다른 실기기가 필요합니다. |
| 요청을 보냈는데 생성이 시작되지 않음 | 최신 메시지에서 **내용 확인·수정 → 이 내용으로 앱 만들기**를 눌렀는지 확인하세요. 모의 서버에서 만든 대화라면 [실제 서버](#4-실제-서버-실행)를 켜고 새 채팅을 만듭니다. |
| 요구사항 검토 중 실패 | `INTENT_AGENT_ENABLED=1`이면 API 키, 결제 상태, `INTENT_AGENT_MODEL` 사용 권한을 확인합니다. 첫 예제는 [4단계](#4-실제-서버-실행)로 다시 시작해도 됩니다. |
| 코드 생성 중 로그인 또는 모델 오류 | A에서 서버를 끄고 `codex login status`로 계정을 확인합니다. 모델을 사용할 수 없다는 메시지라면 아래 방법으로 변경합니다. |
| `SDK location not found`, `apksigner` 오류 | 문제가 난 터미널에서 [1단계](#1-mac-준비)의 SDK 경로와 Build-Tools를 확인합니다. 서버는 `ANDROID_SDK_ROOT`를 `ANDROID_HOME`보다 먼저 확인합니다. |
| 서명 설정이 없거나 키 파일을 찾지 못함 | [3단계](#3-서명키-준비)의 두 파일과 A의 시작 로그에서 키 경로를 확인합니다. 키가 이미 있으면 설정 파일의 경로·별칭·비밀번호를 기존 키에 맞추세요. |
| 채팅은 되지만 APK 다운로드가 안 됨 | A의 `SERVER_BASE_URL`이 휴대폰에서 열리는 주소인지 확인하세요. 주소를 바꾸면 서버를 다시 켜고 앱을 다시 빌드합니다. |

### 모델 변경

실행 스크립트의 `CODEX_MODEL`과 `INTENT_AGENT_MODEL` 기본값은 모두 `gpt-6.1-sol`입니다. 계정에 따라 사용할 수 있는 모델이 다릅니다.

- **코드 생성**은 A에서 `codex`를 열고 `/model`로 사용 가능한 모델을 확인하세요. CLI를 종료한 뒤 [4단계](#4-실제-서버-실행) 명령의 `LOCAL_SERVER_PROMPTS=0`을 `LOCAL_SERVER_PROMPTS=1`로 바꾸면 시작할 때 모델 번호를 고를 수 있습니다. 추론 강도와 빠른 모드는 Enter로 기본값을 선택해도 됩니다.
- **요구사항 검토**는 `~/.vibefactory/integrations.env`에 `export INTENT_AGENT_MODEL='사용할_모델_ID'`를 추가하고 서버를 다시 시작합니다. API 프로젝트에서 쓸 수 있고 Responses API와 구조화된 출력을 지원하는 모델이 필요합니다.

## 연결만 확인하기

Python만 설치된 Mac에서 서버가 켜지는지 먼저 확인할 때 사용하세요. 카운터 앱을 만들었다면 이 단계는 건너뛰세요.

```bash
PYTHON_BIN=python3.13 HOST=127.0.0.1 PORT=8000 SERVER_BASE_URL=http://127.0.0.1:8000 \
  MOCK_CODEX=1 INTENT_AGENT_ENABLED=0 LOCAL_SERVER_PROMPTS=0 \
  ./run-local-server.sh
```

터미널 B에서 실행합니다.

```bash
curl -fsS http://127.0.0.1:8000/health
curl -fsS 'http://127.0.0.1:8000/tasks?device_id=handoff-check'
```

`{"status":"ok"}`와 `{"tasks":[]}`가 나오면 연결된 것입니다. 빈 목록은 `handoff-check` 기기 ID로 만든 작업이 없다는 뜻입니다. 실제 코드 생성 여부는 서버를 시작할 때 지정한 `MOCK_CODEX` 값으로 결정됩니다.

이 모드에서는 Codex가 요청한 코드를 작성하지 않습니다. 실제 앱을 만들려면 A에서 `Ctrl+C`를 누르고 [도구 설치](#1-mac-준비), [Codex 로그인](#2-codex-로그인), [서명키 준비](#3-서명키-준비) 후 [4단계 명령](#4-실제-서버-실행)으로 다시 켜세요. 같은 주소를 쓰면 호스트 앱을 재설치할 필요가 없습니다.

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

- 서명 설정 파일은 `GENERATED_APP_SIGNING_ENV_FILE`, 외부 연동 설정 파일은 `VIBEFACTORY_INTEGRATIONS_ENV_FILE`로 위치를 바꿀 수 있습니다.
- 호스트 앱의 설치 파일만 필요하면 [5단계](#5-휴대폰에-호스트-앱-설치) 명령에서 `:app:installDebug`를 `:app:assembleDebug`로 바꾸세요. 파일은 `vibefactory/app/build/outputs/apk/debug/app-debug.apk`에 생깁니다.
