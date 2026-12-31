# Dollarbird

Fedora KDE를 우선 지원하는 선택형 브랜딩 도구입니다. 지금 쓰는 Plasma 환경에서 **바탕화면, 로그인 배경, 부팅 로고**를 각각 적용하고 원래 설정으로 되돌릴 수 있습니다. [기존 Dollarbird Linux](https://github.com/GPLaider/Dollarbird-Linux)는 아카이브로 유지하며 독립 ISO는 더 이상 제작하지 않습니다.

[![일반판에서 가져온 파란색 Dollarbird 날개 배경](payload/assets/dollarbird-neon.png)](docs/PROVENANCE.md)

## 시작하기

Plasma에 로그인한 **일반 사용자**의 터미널에서 실행하세요. 맨 앞에 `sudo`를 붙이지 마세요.

```sh
curl -fsSL https://raw.githubusercontent.com/GPLaider/Dollarbird/main/install.sh | sh
```

환경을 탐지한 뒤 메뉴를 표시합니다. `1 2`처럼 여러 항목을 고르거나 `all`로 모두 선택하세요. 변경 목록을 확인하고 `y`를 입력해야 적용합니다. 파이프로 실행할 때 입력은 `/dev/tty`에서 받습니다.

| 입력 | 동작 | 범위 |
| --- | --- | --- |
| `Enter` 또는 `p` | 적용 계획과 건너뛸 이유 표시 | 읽기 전용 |
| `1` | 현재 사용자의 KDE 배경 변경 | 사용자 |
| `2` | 기존 Plasma Login 또는 SDDM의 배경 변경 | 시스템, sudo |
| `3` | 배포판 BGRT의 암호창을 유지하고 Dollarbird 로고 추가 | 시스템, sudo |
| `r` | 제거할 번호 또는 `all`을 선택해 원복 | 선택한 항목 |
| `q` | 종료 | 변경 없음 |

**부팅을 선택하기 전에** 다른 커널이나 복구 매체로 부팅할 수 있는지 확인하세요. `boot`는 실행 중인 커널의 initramfs를 새로 만듭니다. 패키지나 커널 업데이트 중에는 실행하지 마세요. 배경은 바로 바뀌고 로그인과 부팅 화면은 다음 로그인 화면 시작 또는 재부팅 때 반영됩니다. 설치 중 세션을 종료하거나 로그인 관리자를 재시작하지 않습니다.

### 미리보기와 개별 적용

```sh
curl -fsSL https://raw.githubusercontent.com/GPLaider/Dollarbird/main/install.sh | sh -s -- plan
curl -fsSL https://raw.githubusercontent.com/GPLaider/Dollarbird/main/install.sh | sh -s -- apply wallpaper login
curl -fsSL https://raw.githubusercontent.com/GPLaider/Dollarbird/main/install.sh | sh -s -- apply boot
```

`plan`은 `preview`와 같습니다. `apply`와 `remove`는 `--dry-run`으로 변경 범위만 확인할 수 있습니다. 터미널이 없으면 기본 실행은 미리보기로 끝납니다. 비대화식 변경은 `apply login --yes`처럼 동작과 대상을 명시해야 하며 시스템 작업에는 기존 sudo 권한이 필요합니다. `SKIP`은 해당 항목을 변경하지 않았다는 뜻입니다. 같은 항목을 다시 적용하면 최초 백업과 기존 설치를 유지합니다.

### 상태 확인과 복구

```sh
curl -fsSL https://raw.githubusercontent.com/GPLaider/Dollarbird/main/install.sh | sh -s -- status
curl -fsSL https://raw.githubusercontent.com/GPLaider/Dollarbird/main/install.sh | sh -s -- remove all --dry-run
curl -fsSL https://raw.githubusercontent.com/GPLaider/Dollarbird/main/install.sh | sh -s -- remove all
```

- **정상 제거**에는 `remove boot`, `remove wallpaper login` 또는 `remove all`을 사용하세요. `restore`와 `uninstall`도 같은 동작입니다. 사용자가 나중에 고른 다른 바탕화면은 보존합니다.
- **중단된 작업**은 `status`에서 `Recovery pending`이 표시될 때 아래 명령으로 시작 전 상태를 복구하세요. 복구가 완료될 때까지 부팅을 미루고 `pending.json`과 백업을 보관하세요.
- **설정 충돌**이 있으면 다른 변경을 덮어쓰지 않도록 제거를 중단합니다. 변경한 파일을 별도로 보관하고 [복원 절차](docs/OPERATIONS.md#복원과-중단-처리)를 따르세요.

```sh
curl -fsSL https://raw.githubusercontent.com/GPLaider/Dollarbird/main/install.sh | sh -s -- recover
```

### 로컬·오프라인 실행

저장소의 `install.sh`와 같은 버전의 `payload/`를 함께 준비합니다. `--local`은 첫 번째 인수로 지정하세요. 네트워크 없이도 같은 SHA-256 검사를 수행합니다.

```sh
git clone https://github.com/GPLaider/Dollarbird.git
cd Dollarbird
sh ./install.sh --local plan
sh ./install.sh --local
sh ./install.sh --local status
```

## 지원 범위

일반적인 쓰기 가능한 KDE 시스템과 Plasma 5·6을 대상으로 합니다. `/etc/os-release`와 설치된 `plasma-workspace`, 로그인 관리자, Plymouth, 빌드·검사 도구를 확인합니다. 버전은 실제로 검사한 조합입니다.

| 순서 | 환경 | 확인한 로그인 화면 | 부팅 이미지 도구 |
| --- | --- | --- | --- |
| 1 | Fedora 45, Plasma 6.8.4 | Plasma Login | `dracut` + `lsinitrd` |
| 2 | Arch Linux, Plasma 6.8.4 | Plasma Login | `mkinitcpio` + `lsinitcpio`, 기존 `plymouth` 훅 필요 |
| 3 | Ubuntu 24.04.5 + Kubuntu 설정, Plasma 5.27.12 | SDDM `kubuntu` | `mkinitramfs` + `lsinitramfs`, `default.plymouth` 대안 |
| 4 | Debian 13, Plasma 6.3.6 | SDDM `debian-theme` → Breeze | `mkinitramfs` + `lsinitramfs` |

- 공통으로 POSIX `sh`, `sha256sum`, `mktemp`, `/usr/bin/python3` 3.9 이상이 필요합니다. 온라인 실행에는 `curl`이 추가됩니다. 설치기가 의존 패키지를 설치하지 않습니다.
- 바탕화면은 로그인한 Plasma 세션에서 `qdbus` 계열 또는 `gdbus`로 접근할 수 있는 `org.kde.image` 화면만 지원합니다. 슬라이드쇼, 잠긴 화면, 다른 플러그인은 그대로 둡니다.
- 로그인 관리자, 테마, Lite 화면으로의 전환이나 PAM·자동 로그인·LUKS 설정 변경은 없습니다. 시스템 설정에는 필요한 작업만 `sudo`로 실행합니다.
- 부팅 로고는 설치된 Plymouth의 기본 `two-step` BGRT와 일반 initramfs가 필요합니다. 현재 커널만 다시 빌드하며 다른 커널이나 커널 인수는 수정하지 않습니다. 현재 부팅에 `rhgb` 또는 `splash`가 없거나 그래픽 스플래시가 비활성화되어 있으면 로고가 보이지 않을 수 있습니다.
- 미지원 배포판, 불명확한 로그인 테마, 읽기 전용 시스템 영역, UKI 전용 구성 등은 해당 변경을 건너뛰거나 안전 검사가 끝나는 지점에서 중단합니다.

## 신뢰와 검증

`main/install.sh`는 갱신될 수 있으므로 한 줄 명령은 해당 시점의 GitHub Raw 설치기를 신뢰합니다. 설치기는 고정된 [페이로드 커밋](https://github.com/GPLaider/Dollarbird/tree/1f33281b2adbcb467bc5113a4be5f39abc6a12c2/payload)의 코드 6개와 PNG 2개를 받아 내장된 SHA-256 값과 모두 대조한 뒤 실행합니다. 첫 스크립트까지 고정하려면 [검토 가능한 설치기와 해시](docs/OPERATIONS.md#설치기까지-고정하기)를 사용하세요.

- [파일 변경 범위, 백업과 복구](docs/OPERATIONS.md)
- [배포판별 VM 실증 범위와 재현 테스트](docs/TESTING.md)
- [이미지 출처와 이용 조건](docs/PROVENANCE.md) · [GPL-3.0-or-later 코드의 라이선스](COPYING)
