# ZMK Dongle Battery Desktop

[English](README.md)

ZMK 분할 키보드의 양쪽 절반에서 최신 배터리 기록을 읽어 보여주는 Windows 및 macOS용 데스크톱 앱입니다. USB 동글은 ZMK split central로 동작하며 BLE를 통해 각 절반의 데이터를 전달합니다. 앱은 동글의 USB 시리얼 포트와 사용자 지정 ZMK Studio RPC를 사용합니다. 동글 자체의 배터리 잔량을 표시하거나 실시간 전압을 측정하지는 않습니다.

Corne, Sweep, Lily58, Sofle 및 일반 예시 키보드 윤곽을 지원하며, 수동 새로 고침, 주기 설정, 선택적 시스템 트레이 기능을 제공합니다.

## 1. 키보드 펌웨어 준비

이 앱은 펌웨어를 생성하거나 플래시하지 않습니다. 기본 ZMK 펌웨어만으로는 사용할 수 없습니다. 동글 중심의 정상적인 split 구성, 사용자 지정 Studio RPC가 포함된 호환 ZMK 포크, 그리고 동글과 양쪽 키보드에 설치된 배터리 기록 모듈이 필요합니다. 사용하는 하드웨어의 ZMK 설정 저장소를 바탕으로 작업하고, 매니페스트를 변경하거나 펌웨어를 플래시하기 전에 백업하세요.

아래 내용은 통합 예시이며 모든 키보드에 그대로 적용되는 완성 설정은 아닙니다. [배터리 기록 모듈](https://github.com/cormoran/zmk-module-battery-history)과 [원본 구현의 펌웨어 요구사항](https://github.com/ericklv/zmk-dongle-battery-dux-shell#firmware)을 참고하세요. 모듈과 포크는 변경될 수 있으므로 호환되는 버전을 사용하고, 재현 가능한 빌드를 위해 테스트한 커밋을 고정하세요.

### 모듈과 호환 ZMK 포크 추가

기존 `config/west.yml` 매니페스트에 아래 내용을 반영하세요. 이미 사용하는 다른 remote와 project는 유지하고, 기존 `zmk` project 항목을 교체하세요. `zmk` 항목을 중복으로 추가하지 마세요.

```yaml
manifest:
  remotes:
    - name: cormoran
      url-base: https://github.com/cormoran
  projects:
    - name: zmk-module-battery-history
      remote: cormoran
      revision: main
    - name: zmk
      remote: cormoran
      revision: main+dya
      import:
        file: app/west.yml
  self:
    path: config
```

`main+dya`는 원본 구현에서 문서화한 사용자 지정 프로토콜 포크의 예시 revision이며, 향후 모듈 revision과의 호환성을 보장하지 않습니다. 빌드에 사용할 호환 조합을 확인하고 revision을 고정하세요.

### 펌웨어 빌드 3개 모두 설정

동글, 왼쪽 절반, 오른쪽 절반 각각에 적용되는 설정에 다음 옵션을 추가하세요.

```conf
CONFIG_ZMK_BATTERY_REPORTING=y
CONFIG_SETTINGS=y
CONFIG_ZMK_BATTERY_HISTORY=y
CONFIG_ZMK_SPLIT_RELAY_EVENT=y
```

추가로 **동글 central**에는 다음 옵션을 적용하세요.

```conf
CONFIG_ZMK_STUDIO=y
CONFIG_ZMK_BATTERY_HISTORY_STUDIO_RPC=y
```

사용 중인 구성에 맞는 `.conf` 파일에 옵션을 넣으세요. 공유 `config/<keyboard>.conf`가 세 빌드 모두에 적용될 수 있고, Studio 옵션은 동글 전용 shield `.conf`에 둘 수 있습니다. 정확한 파일 이름과 설정 적용 순서는 보드 및 shield 구성에 따라 다릅니다. 예시의 자리표시자 이름을 그대로 복사하지 마세요. 옵션이 실제로 적용됐는지 빌드 결과의 `zephyr/.config` 또는 빌드 로그에서 확인하세요. 양쪽 키보드에는 보드에 맞는 배터리 감지와 보고 기능도 필요합니다. 모듈이 없는 배터리 센서를 만들어 주지는 않습니다.

동글 빌드에서 `studio-rpc-usb-uart` snippet을 활성화해 USB로 Studio에 연결할 수 있도록 하세요. 예를 들어 기존 `build.yaml`의 **동글 항목**에 `snippet`을 추가합니다(일부 구성에서는 파일명이 `build.yml`일 수 있습니다).

```yaml
include:
  - board: <your-dongle-board>
    shield: <your-dongle-shield>
    snippet: studio-rpc-usb-uart
  - board: <your-left-board>
    shield: <your-left-shield>
  - board: <your-right-board>
    shield: <your-right-shield>
```

실제 빌드에 필요한 다른 필드와 shield는 유지하세요. Studio 잠금 기능이 활성화되어 동글에서 `unlock required`가 보고되면 연결 전에 펌웨어에서 설정한 Studio 잠금 해제 절차를 따르세요. 이 앱은 동글 잠금을 해제하지 않습니다.

### 빌드, 플래시 및 확인

1. ZMK 설정을 커밋하고 푸시한 다음 기존 ZMK GitHub Actions 빌드를 실행하거나, 기존 ZMK/west 환경을 사용해 로컬에서 빌드하세요. 오류와 Kconfig 경고를 확인하고, 옵션이 적용됐다고 가정하지 말고 의존성 또는 revision 호환성 문제를 해결하세요.
2. 빌드 산출물을 내려받아 각각에 맞는 동글, 왼쪽, 오른쪽 펌웨어를 해당 컨트롤러에 플래시하세요. 보드의 일반 부트로더 절차를 사용하세요. 한 보드의 이미지를 다른 보드에 플래시하지 마세요. 자세한 내용은 [ZMK 빌드 및 플래시 안내](https://zmk.dev/docs/user-setup)를 참고하세요.
3. 양쪽 절반의 전원을 켜고 동글과 정상적으로 split 연결을 구성하세요. 각 절반이 배터리 기록을 남길 때까지 기다립니다. 이후 **데이터 전송이 가능한** USB 케이블로 동글을 컴퓨터에 연결하세요.
4. 동글에 USB 시리얼 포트가 나타나는지, 아래 설명대로 앱이 양쪽 절반의 데이터를 읽을 수 있는지 확인하세요. 펌웨어 빌드 성공만으로 올바른 이미지가 플래시되었거나 BLE relay가 동작한다고 볼 수는 없습니다.

기록 갱신은 모듈의 기록 주기와 임계값에 따라 달라집니다. 해당되는 경우 모듈의 `CONFIG_ZMK_BATTERY_SKIP_IF_USB_POWERED` 옵션은 기본적으로 활성화되어 있으므로 USB로 충전 중이면 표시된 기록이 오래된 상태로 남을 수 있습니다. 절반 키보드의 USB 전원을 분리하고 새 기록이 저장될 때까지 기다리세요. USB 전원 연결 중에도 기록하려면 양쪽 절반에서 이 옵션을 `n`으로 설정할 수 있습니다. 사용 중인 revision의 옵션과 기본값은 모듈의 Kconfig를 참고하세요.

## 2. 컴퓨터에서 앱 실행

### 독립 실행형 앱

[Releases](../../releases)에 배포 파일이 있으면 운영체제에 맞는 ZIP을 내려받아
압축을 풀고 Windows에서는 `ZmkDongleBattery.exe`, macOS에서는
`ZmkDongleBattery.app`을 실행하세요. macOS는 Apple Silicon용 `macos-arm64`와
Intel용 `macos-intel` 중 선택하세요. Python 설치는 필요하지 않습니다.
서명 및 공증되지 않은 빌드에는 Windows 또는 macOS의 보안 경고가 나타날 수 있습니다.
macOS에서 앱을 차단하면 시스템 설정의 개인정보 보호 및 보안에서 확인할 수 있습니다.

릴리스가 아직 없다면 GitHub Actions의 **Build desktop apps** 실행이 성공한 뒤
해당 실행의 **Artifacts**에서 같은 ZIP을 내려받을 수 있습니다. 아티팩트 다운로드에는
GitHub 로그인이 필요하며 보관 기간이 제한됩니다. 앱은 각 대상 OS에서 빌드되며,
USB 연결과 실제 사용은 해당 컴퓨터에서 확인해야 합니다.

### 브라우저에서 열기

[웹 배터리 모니터](https://5h100ky.github.io/zmk-dongle-battery-desktop/)를 최신
Chrome 또는 Edge에서 열고 **Connect USB dongle**을 누른 뒤 동글 포트를 선택하세요.
웹 페이지는 GitHub Pages에서 정적 파일로 제공되며, 배터리 조회는 브라우저와 선택한
USB 포트 사이에서 직접 이루어집니다. 시리얼 데이터는 서버로 전송되지 않습니다.
다운로드한 아티팩트의 `index.html`을 직접 열어도 됩니다. 브라우저가 USB 포트
권한을 요청합니다. 직접 열기가 브라우저에서 차단되면 저장소의 `web/` 폴더를
localhost 정적 서버로 제공하세요(예: `python -m http.server 8000 --directory web`).

웹 버전은 트레이와 백그라운드 자동 새로 고침을 제공하지 않습니다. 브라우저가
열려 있고 동글이 연결되어 있는 동안 설정한 주기로 자동 새로 고침합니다. 기본값은
1시간이며 분 단위는 1~10,080, 시간 단위는 1~596 범위에서 설정할 수 있습니다.
연결 직후에도 한 번 읽습니다. USB 시리얼을 지원하지 않는 브라우저에서는 실행되지
않습니다. 출처 1은 왼쪽, 출처 2는 오른쪽 절반이며 표시값은 펌웨어가 마지막으로
저장한 기록이므로 새로 고침이 실시간 배터리 측정을 의미하지는 않습니다. 트레이
표시나 브라우저를 닫은 뒤의 백그라운드 실행이 필요하면 독립 실행형 앱을 사용하세요.

### 소스에서 실행

Python 3.10 이상이 필요합니다. 저장소를 다운로드하거나 clone한 뒤 저장소 루트에서 터미널을 여세요. 아래 명령은 저장소 안에 격리된 Python 가상 환경 `.venv`를 만들고 해당 환경의 Python을 직접 사용합니다. 가상 환경 활성화는 선택 사항입니다.

### Windows (PowerShell)

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m zmk_dongle_battery
```

`py -3`이 Python 3.10보다 낮은 버전을 선택하면 Python 3.10 이상 설치 경로를 명시해 실행하세요. 동글이 COM 포트로 표시되지 않으면 장치 관리자, USB 케이블, 플래시된 펌웨어, 보드 또는 제조사의 드라이버 안내를 확인하세요.

### macOS (터미널)

```sh
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m zmk_dongle_battery
```

`python3 --version`이 3.10보다 낮으면 Python 3.10 이상 인터프리터를 사용하세요. 가상 환경을 활성화하려면 `source .venv/bin/activate`를 실행한 뒤 `python`과 `python -m pip`를 사용하고, 작업이 끝나면 `deactivate`를 실행하세요. 가상 환경에 설치하는 데 관리자 권한은 필요하지 않습니다.

### 가상 머신에서 macOS 호스트 사용

Python 가상 환경은 가상 머신이 아니며 USB 장치 소유권을 바꾸지 않습니다. Parallels, VMware, UTM 또는 다른 VM에서 Windows를 사용하는 경우, **게스트 OS 안에** 앱을 설치하고 Windows 안내대로 실행한 다음 VM의 USB passthrough 설정으로 실제 동글을 게스트에 연결하세요. 키보드를 입력 장치로 공유하는 것만으로는 충분하지 않습니다. 앱을 실행하는 게스트에서 Studio 시리얼 인터페이스가 COM 포트로 보여야 합니다. USB passthrough 지원 여부와 드라이버는 VM 및 게스트 OS에 따라 다릅니다. 동글을 호스트와 게스트의 시리얼 클라이언트에서 동시에 사용할 수는 없습니다. 또는 동글을 macOS에 연결한 상태로 macOS 앱을 호스트에서 실행하세요. Linux 게스트는 지원 대상이 아닙니다.

### 연결 및 사용

1. ZMK Studio 또는 동글의 시리얼 포트를 사용하는 다른 프로그램을 종료하세요.
2. 앱을 열고 동글을 연결한 다음, 필요하면 **Rescan**을 누르세요. 포트를 선택합니다(Windows에서는 `COM...`, macOS에서는 보통 `/dev/cu.usbmodem...`). 포트가 여러 개 표시되면 동글을 분리했을 때 목록과 비교하세요.
3. 예시 키보드 배치를 선택하고 **Refresh now**를 누르세요. BLE relay에서 누락된 항목을 재시도하기 때문에 첫 조회에는 몇 초가 걸릴 수 있습니다.
4. 새로 고침 주기를 분 또는 시간 단위로 설정하세요. 앱은 선택한 레이아웃, 포트, 주기를 저장합니다. 범위는 1~10,080분 또는 1~596시간입니다. 트레이를 사용할 수 있으면 최소화하거나 창을 닫을 때 앱이 트레이로 숨겨집니다. `L`, `R` 아이콘의 숫자는 각각 왼쪽과 오른쪽의 배터리 백분율이며, `--`는 기록이 없음을 뜻합니다. 아이콘 메뉴 또는 툴팁에서도 값을 확인할 수 있습니다. 메뉴의 **Open**을 선택하면 창이 열리고, **Quit**을 선택하면 완전히 종료됩니다. 트레이를 사용할 수 없으면 일반적으로 최소화되며 창을 닫을 때 앱이 종료됩니다.

앱은 source 1을 왼쪽, source 2를 오른쪽으로 표시합니다. source ID는 split 주변 장치를 식별하며 물리적인 좌우를 독립적으로 검증하지 않습니다. 양쪽이 반대로 보이면 펌웨어의 split source 할당을 확인하세요. 현재 앱에는 좌우 전환 설정이 없습니다. 한쪽 데이터가 없으면 `--%`로 표시됩니다. 표시되는 값은 마지막으로 수신한 기록이며 현재 배터리 잔량이 아닐 수도 있습니다.

### 문제 해결

- **포트가 나타나지 않음:** 케이블, 전원, USB 데이터 연결, Studio USB snippet, 드라이버를 확인하세요. VM을 사용한다면 앱이 실행 중인 시스템으로 USB passthrough가 설정됐는지도 확인하세요.
- **포트 사용 중 또는 응답 없음:** 다른 시리얼/Studio 프로그램을 종료하고 동글의 포트를 선택한 뒤 다시 시도하세요. 펌웨어에서 요구한다면 Studio 잠금을 해제하세요.
- **배터리 기록이 활성화되지 않음:** 실제 플래시된 빌드에서 동글의 모듈, 사용자 지정 ZMK 포크 및 Studio RPC Kconfig를 확인하세요.
- **한쪽 또는 양쪽 데이터가 없음:** 양쪽 키보드를 깨우고 동글에 연결하세요. 세 장치 모두의 배터리 보고, 모듈, relay 설정을 확인하세요. 기록이 저장될 때까지 기다린 뒤 다시 시도하세요. 앱은 최대 5회 재시도합니다.
- **충전 후에도 값이 오래됨:** 최신 배터리 기록이 충전 전 기록일 수 있습니다. 위의 USB 전원 기록 옵션을 확인하세요. 새로 고침에 실패해도 화면에는 마지막 값이 유지되며 상태 영역에 오류가 표시됩니다.

## 독립 실행형 앱 빌드

**대상 운영체제에서** 빌드 추가 항목을 설치한 다음 저장소 루트에서 PyInstaller를 실행하세요(Windows에서는 가상 환경의 Python 실행 파일을 사용하세요).

```sh
.venv/bin/python -m pip install -e ".[build]"
.venv/bin/python -m PyInstaller --noconfirm --clean --windowed --name ZmkDongleBattery src/zmk_dongle_battery/__main__.py
```

결과물은 `dist/`에 생성됩니다. Windows와 macOS용 빌드는 각각 해당 운영체제에서 따로 수행하세요. 한 플랫폼에서 다른 플랫폼용으로 교차 컴파일되는 바이너리가 아닙니다. 패키징 및 USB 접근은 각 대상 컴퓨터에서 별도로 확인해야 합니다.

GitHub Actions의 **Build desktop apps**는 각 OS용 ZIP을 아티팩트로 생성합니다.
`v`로 시작하는 태그를 푸시하면 세 빌드가 모두 성공한 후 ZIP을 첨부한 릴리스를
생성합니다. 자동 생성된 앱은 서명 또는 공증되지 않습니다.

## 개발

```sh
python -m pip install -e ".[test]"
python -m pytest
node --test tests/test_web_protocol.mjs
```

## 키보드 윤곽 및 저작자 표시

Corne, Sofle, Lily58 윤곽 데이터는 원본 Dux Shell 위젯의 윤곽 정의를 바탕으로 수정되었습니다. Sweep의 단순화된 윤곽은 Sweep v2.2 플레이트의 외곽선을 참고해 그렸습니다. 출처 및 라이선스 고지는 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)와 `licenses/`를 확인하세요. 키보드 윤곽은 설명용이며 제조용 도면이 아닙니다.

## 라이선스

이 프로젝트는 GNU Affero General Public License 버전 3 이상으로 배포됩니다. 자세한 내용은 [`LICENSE`](LICENSE)를 참고하세요.
