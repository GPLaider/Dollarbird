# 테스트와 지원 근거

2027년 1월 1일 한국 시각에 x86-64 QEMU/KVM 가상 머신 네 대를 사용했습니다. 배포판의 클라우드 이미지에 KDE 및 필요한 구성 요소를 설치한 환경입니다. 각 게스트에 독립된 디스크와 일반 사용자 계정을 두었습니다. 개발 호스트의 로그인 화면, 부팅 이미지, 실제 사용자 세션에 설치하지 않았습니다.

## 게스트에서 확인한 조합

| 게스트 | 실행 커널 | Plasma와 로그인 관리자 | 부팅 도구 | 배경 시험용 세션 |
| --- | --- | --- | --- | --- |
| Fedora Cloud Base 45-1.4 | `7.2.11-300.fc45.x86_64` | 6.8.4, Plasma Login 6.8.4 | dracut | KWin 가상 Wayland |
| Arch Linux cloudimg 20261215.640028, 업데이트 후 | `7.3.11-arch1-2` | 6.8.4, Plasma Login 6.8.4 | mkinitcpio | KWin 가상 Wayland |
| Ubuntu 24.04.5 LTS, Kubuntu 설정 | `6.8.0-155-generic` | 5.27.12, SDDM 0.20.0 `kubuntu` | mkinitramfs, update-alternatives | Xvfb |
| Debian 13 trixie generic | `6.12.123+deb13-amd64` | 6.3.6, SDDM 0.21.0 `debian-theme` → Breeze | mkinitramfs | Xvfb |

Fedora Cloud는 콘솔 부팅이 기본이라 재부팅 후 게스트에서 Plasma Login 서비스를 직접 시작했습니다. Arch에서 관리자 미선택, 실행 커널 모듈 누락, `plymouth` 훅 누락 상태를 각각 확인했습니다. 게스트 설정 단계에서만 관리자를 활성화하고 필요한 훅을 준비했습니다. Ubuntu는 `kubuntu-settings-desktop`과 SDDM을 사용했습니다. 실제 배포판 ID는 `ubuntu`였으며 별도 `kubuntu` ID는 테스트용 파일 트리로 검증했습니다.

## 실증한 범위

- 네 게스트에서 `--local`과 `127.0.0.1`의 HTTP 서버로 로그인·부팅 항목을 설치하고 다시 적용한 뒤 제거했습니다. 적용 후 실제 initramfs의 테마, 워터마크, 기본 입력 리소스와 `two-step.so`를 확인했습니다. 재적용 전후에는 이미지와 원복 기록의 SHA-256이 같았습니다. 제거 후에는 전용 테마가 빠졌고 원래 설정의 체크섬·권한·소유자 및 파일 부재 상태가 복원됐습니다.
- 실제 부팅 이미지로 재부팅하고 네 게스트의 Plasma Login 또는 SDDM에서 일반판 배경을 확인했습니다. 사용자의 배경은 각 게스트에서 별도 임시 홈, D-Bus, 실제 `plasmashell`을 사용해 적용·재적용·제거하고 화면별 `Image` 값을 대조했습니다.
- Fedora에서 실제 Plymouth 렌더러에 그래픽 스플래시를 요청해 로고·스피너와 기본 암호 입력 칸을 확인했습니다. 시험용 프롬프트를 표시했으며 암호를 입력하거나 디스크를 해제하지 않았습니다.
- 네 게스트에서 루프백 서버의 Python 코드와 마지막 PNG를 각각 변조하자 실행 전에 SHA-256 오류로 중단했습니다. 터미널이 없는 기본 실행은 미리보기, 명시적 변경 요청은 `--yes` 없이는 중단하는 동작을 확인했습니다.
- 게스트 전용 마운트 네임스페이스에서 생성기가 오류를 반환하게 하여 설치·제거 실패를 각각 시험했습니다. 각 실행 직전의 설정과 부팅 이미지 해시가 보존됐습니다. 시스템 작업을 강제 종료했을 때 새 작업이 차단되고 `status`로 복원 기록을 찾은 뒤 `recover`로 복구했습니다. Ubuntu의 `default.plymouth` 자동·수동 모드를 각각 확인했습니다.
- 위 과정에서 `/etc/crypttab`, 해당 로그인 관리자의 PAM 파일, `/etc/default/grub`, `/etc/mkinitcpio.conf`, 로그인 관리자 선택 경로의 원본 또는 부재 상태를 대조했습니다.

**실증하지 않은 범위**에는 별도 Fedora KDE 및 Kubuntu 설치 매체에서 시작한 전체 설치 과정, 실제 펌웨어의 ACPI BGRT, 물리 GPU·다중 모니터, 실제 LUKS 해제, Secure Boot·UKI, 각 배포판의 모든 버전이 포함됩니다. 게스트는 테스트 계정의 sudo 권한을 미리 구성했습니다. 일반 계정의 sudo 암호 프롬프트나 조직별 인증 정책은 환경마다 다를 수 있습니다.

## 로컬 검증

저장소 루트에서 일반 사용자로 실행합니다. Python 표준 라이브러리와 POSIX 셸, curl, sha256sum을 사용합니다. 테스트는 임시 파일과 루프백 HTTP만 사용하며 `sudo`나 실제 initramfs 생성기를 호출하지 않습니다.

```sh
sh -n install.sh
python3 -B tools/pin.py --check
python3 -B -m unittest discover -s tests -v
```

[설정 시험](../tests/test_kit.py)은 다섯 개의 배포판 ID를 모사한 파일 트리와 가짜 D-Bus, 빌더를 사용합니다. 설치·반복·제거, 권한, 심볼릭 링크, 동시 실행, 설정 충돌, 화면 분리, 저장장치 도구 누락, 이미지 교체 직후 실패를 검사합니다. [설치기 시험](../tests/test_bootstrap.py)은 실제 `sh`와 `curl`을 실행해 검증된 도움말만 호출하고 누락·변조·잘못된 주소를 검사합니다.

루프백 설치기만 별도로 시험하려면 임시 디렉터리에 공개 가능한 파일만 복사하고 서버를 엽니다.

```sh
(
    set -eu
    dir=$(mktemp -d)
    trap 'rm -rf -- "$dir"' 0
    cp -R install.sh payload "$dir/"
    python3 -m http.server --bind 127.0.0.1 --directory "$dir" 8787
)
```

다른 터미널에서 아래 명령을 실행한 뒤 서버는 `Ctrl+C`로 끝냅니다.

```sh
curl -fsSL http://127.0.0.1:8787/install.sh | sh -s -- --local-http 8787 plan
```

## 공개 Raw 검증

[공개 시점의 설치기](https://github.com/GPLaider/Dollarbird/blob/d82c38b72d9d99164e6385c96aa432ef17f08a7d/install.sh)로 네 게스트에서 GitHub 인증 없이 검사했습니다. `main/install.sh`와 [고정 설치기](OPERATIONS.md#설치기까지-고정하기)는 같은 SHA-256이었습니다.

- Fedora의 가상 Wayland 세션에서 README의 한 줄 명령을 그대로 실행하고 터미널에서 `all`과 `y`를 입력했습니다. 다시 실행해 `r`로 배경만 제거한 뒤 나머지 두 항목이 유지되는지 확인했습니다. 재부팅 후 같은 메뉴에서 로그인과 부팅을 제거했습니다.
- 나머지 세 게스트에서 `sh -s -- apply login boot --yes`와 `sh -s -- restore login boot --yes`로 공개 설치기를 실행했습니다. 실제 Plasma 세션에서도 공개 URL로 배경을 적용하고 제거했습니다.
- 네 게스트에서 적용과 제거 후 각각 재부팅해 로그인 관리자의 동작과 배경을 확인했습니다. 별도로 시스템 작업을 강제 종료한 뒤 공개 설치기의 `recover --yes`로 기존 파일과 부팅 이미지 해시가 복구됐습니다.
- 최소 Ubuntu 게스트는 [Kubuntu 기본 배경 파일이 누락된 상태](OPERATIONS.md#로그인)와 `kubuntu-wallpapers` 24.04.2를 준비한 상태를 각각 확인했습니다. 두 경우 모두 원래 설정이 복원됐고, 후자의 재부팅 화면에서 Kubuntu 기본 배경을 확인했습니다.
- 각 게스트의 기본 Python에서 같은 테스트 32개를 실행했습니다. Fedora 3.15, Arch 3.14, Ubuntu 3.12, Debian 3.13에서 모두 통과했습니다.

### 다시 시험하기

폐기 가능한 가상 머신을 준비하고 [README](../README.md#시작하기)의 한 줄 명령을 일반 계정에서 실행합니다. 사용자용 curl 설정과 GitHub 인증이 없는지 확인합니다. 번호를 고르고 변경 목록을 확인한 뒤 승인합니다. `status`와 initramfs 목록을 확인하고 같은 항목을 다시 적용해 `Nothing to change.`를 확인합니다. 재부팅하여 로그인 화면을 확인하고 `r`로 같은 항목을 원복합니다. `recover`는 중단된 기록이 있을 때만 별도로 수행합니다.

## 유지보수

신규 배포판은 [detect.py](../payload/detect.py)의 `DISTROS`에 명시적인 ID와 패키지·부팅 도구 조합을 등록합니다. `ID_LIKE`만으로 추정하지 않습니다. 새 레이아웃은 [boot.py](../payload/boot.py)에서 이미지 위치, 훅, 검사 방법을 먼저 검증하고 해당 환경의 실패·원복 시험을 추가합니다.

페이로드를 변경할 때는 먼저 `payload/`를 커밋합니다. `python3 tools/pin.py HEAD`로 커밋과 파일별 해시를 갱신하고 위 검증을 다시 실행합니다. 설치기를 별도 커밋한 뒤 [고정 설치기 안내](OPERATIONS.md#설치기까지-고정하기)의 설치기 커밋과 SHA-256, README의 페이로드 링크도 함께 갱신하세요.
