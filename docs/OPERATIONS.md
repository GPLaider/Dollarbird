# 변경 범위와 복구

## 설치기까지 고정하기

일반 실행 경로는 [README](../README.md)에 있습니다. `main`의 첫 스크립트는 바뀔 수 있습니다. 아래 명령은 특정 [설치기 소스](https://github.com/GPLaider/Dollarbird/blob/636d9e6ef5b8cc50f8b418391eec7068ba0c4b55/install.sh)와 SHA-256을 고정해 미리보기만 실행합니다. 해시는 신뢰하는 사본과 대조하세요. 같은 저장소에서 받은 설명서와 해시만으로 배포자의 신원을 독립적으로 증명할 수는 없습니다.

```sh
(
    set -eu
    file=$(mktemp)
    trap 'rm -f "$file"' 0
    curl -qfsSL --proto '=https' --proto-redir '=https' \
      https://raw.githubusercontent.com/GPLaider/Dollarbird/636d9e6ef5b8cc50f8b418391eec7068ba0c4b55/install.sh \
      -o "$file"
    printf '%s  %s\n' 34a788347266959307a54f9e5a1734d91f5aee0519192fbd4a26f09979fdf5dd "$file" | sha256sum -c -
    sh "$file" plan
)
```

- 온라인 설치기는 [페이로드의 정확한 Git 커밋](https://github.com/GPLaider/Dollarbird/tree/1f33281b2adbcb467bc5113a4be5f39abc6a12c2/payload)을 지정합니다. 내려받는 주소는 GitHub Raw로 고정합니다. 개인 토큰이나 로그인 정보가 필요 없습니다.
- 사용자 전용 임시 디렉터리에 정해진 파일만 내려받고 각각의 해시를 확인합니다. 다운로드나 검증이 하나라도 실패하면 Python 페이로드를 실행하지 않습니다. `--local`도 저장소에서 복사한 파일에 같은 검사를 합니다.
- 미리보기, 선택, 확인, 사용자 배경 변경에는 관리자 권한이 필요 없습니다. `login`과 `boot` 중 실제로 변경할 항목이 있을 때만 별도 Python 시스템 작업을 `sudo`로 실행합니다. 시스템 작업은 필요한 모듈과 자산을 표준 입력으로 받아 전송 해시를 확인하고, 경로와 변경 계획을 다시 계산합니다. 비밀번호는 기존 sudo가 처리합니다. 이 명령에 대한 별도 sudoers 예외를 만들지 마세요.

## 어떤 파일이 바뀌나요?

| 항목 | 쓰는 위치 | 보존하는 내용 |
| --- | --- | --- |
| `wallpaper` | `$XDG_DATA_HOME/dollarbird-kde/dollarbird-neon.png`, Plasma의 화면별 `Image` 값 | 기존 패널과 앱릿, 배경 플러그인, 현재 사용자가 아닌 계정 |
| `login` | `/usr/share/backgrounds/dollarbird-kde/dollarbird-neon.png` 및 아래 설정 한 곳 | 사용자 목록, 자동 로그인, 세션, PAM, 로그인 관리자 선택 |
| `boot` | `/usr/share/plymouth/themes/dollarbird-kde-bgrt/`, `/etc/plymouth/plymouthd.conf`의 `[Daemon] Theme`, 실행 중인 커널의 부팅 이미지 | 배포판의 원본 테마, 암호 입력 UI, 부트로더 구성, 암호화 설정 |

### 바탕화면

`XDG_DATA_HOME`의 기본값은 `~/.local/share`입니다. [Plasma 스크립팅 API](https://develop.kde.org/docs/plasma/scripting/api/)로 현재 접근 가능한 화면의 ID와 기존 `Image` 값을 저장합니다. 키가 없던 기본 상태는 API가 돌려준 빈 값으로 복원합니다. 데스크톱 설정 파일 전체를 되돌리지는 않습니다. 설치 후 사용자가 고른 다른 이미지는 유지합니다. 제거할 때는 원래 모니터와 활동, 데이터 디렉터리를 다시 사용할 수 있어야 합니다.

### 로그인

- [Plasma Login](https://github.com/KDE/plasma-login-manager)은 Plasma 6에서 `/etc/plasmalogin.conf`의 `[Greeter] WallpaperPluginId`와 `[Greeter][Wallpaper][org.kde.image][General]`의 `Image` 및 `PreviewImage`만 편집합니다.
- [SDDM](https://man.archlinux.org/man/sddm.conf.5.en)은 기본값, 배포판 설정, 관리자 설정과 `/etc/sddm.conf`를 순서대로 확인합니다. `breeze`, `breeze-fedora`, `kubuntu` 또는 같은 디렉터리의 해당 테마로 연결되는 `debian-theme`·`ubuntu-theme`만 고려합니다. `/usr/share/sddm/themes/<테마>/theme.conf.user`의 `[General] background`와 지원되는 경우 `type`만 편집합니다. QML이나 로그인 화면 실행 파일은 설치하지 않습니다.
- 패키지가 설치되어 있어도 활성 또는 설정된 관리자를 식별하지 못하면 해당 항목을 건너뜁니다. 현재 로그인 화면이 바뀌지 않으면 재부팅 후 확인하세요.

Ubuntu 24.04에 Kubuntu 설정만 추가한 최소 설치에서는 기본 SDDM 테마가 가리키는 `/usr/share/wallpapers/KubuntuLight/contents/images/5120x2880.png`가 없을 수 있습니다. 이 경우 원래 설정을 복원해도 배경이 흰색으로 표시됩니다. 기본 이미지를 제공하는 `kubuntu-wallpapers` 패키지와 테마의 `background` 경로를 확인하세요. Dollarbird는 이 패키지를 설치하거나 원래 테마 파일을 수정하지 않습니다.

### 부팅

설치된 `bgrt.plymouth`의 `two-step` 모듈과 `UseFirmwareBackground=true`를 확인합니다. 배포판이 공급한 암호 입력 칸·자물쇠·키보드·스피너 PNG와 설정을 별도 테마에 복사합니다. 이름과 이미지 경로를 구분하고 `watermark.png`를 Dollarbird 로고로 둡니다. 펌웨어 로고, 디스크 키, `crypttab`과 커널 옵션을 수정하지 않습니다.

| 도구 | 지원하는 일반 이미지 |
| --- | --- |
| [dracut](https://man7.org/linux/man-pages/man8/dracut.8.html) | `/boot/initramfs-<실행 커널>.img` |
| [mkinitcpio](https://man.archlinux.org/man/mkinitcpio.8.en) | `/boot/initramfs-<pkgbase>.img`, 기본 프리셋과 기존 `plymouth` 훅 필요 |
| [mkinitramfs](https://manpages.debian.org/trixie/initramfs-tools-core/mkinitramfs.8.en.html) | `/boot/initrd.img-<실행 커널>`, 인식 가능한 Plymouth 훅 필요 |

Ubuntu 계열의 훅이 [update-alternatives](https://manpages.debian.org/trixie/dpkg/update-alternatives.1.en.html)를 사용하면 `default.plymouth`의 기존 선택과 자동·수동 모드를 보관합니다. 선택한 동안만 자체 항목을 등록하고 제거 시 원래 모드로 되돌립니다. 자동 모드에서는 현재 배포판 우선순위가 적용됩니다.

`/boot`에 기존 이미지 크기와 16 MiB 이상의 추가 여유가 있는지 확인하고 같은 파일시스템에서 임시 이미지를 빌드합니다. 실제 필요 공간은 빌더와 압축 방식에 따라 늘 수 있습니다. 목록에서 `init`, 기존 주요 암호화 도구의 존재, 설치 시 전용 테마와 암호 UI, 제거 시 테마 부재를 검사합니다. 기존 이미지에 임시 하드 링크를 만들고 검사가 통과한 새 이미지를 원자적으로 교체합니다. 빌드·검사·교체 실패 시 기존 이미지와 설정으로 돌아갑니다. 검사만으로 모든 하드웨어의 부팅이나 암호 해제를 보장할 수는 없습니다.

**범위는 작업 시점의 실행 커널 하나**입니다. 정상 제거 시 복원한 설정으로 initramfs를 새로 생성하므로 이전 이미지와 바이트가 다를 수 있습니다. 그동안 다른 커널 이미지가 만들어졌다면 이전 로고가 남을 수 있습니다. 해당 이미지는 배포판의 커널 관리 절차로 별도 갱신하세요. UKI, 커스텀 프리셋, 별도 서명이 필요한 부팅 체인은 검증 대상에서 제외합니다.

## 복원과 중단 처리

설치 전의 파일 내용, 권한, 소유자, 확장 속성과 관리 대상의 SHA-256을 저장합니다. 새로 만든 파일은 제거할 때 삭제합니다. 디렉터리는 비어 있을 때만 정리합니다. 기존에 있던 관리 대상 외의 파일은 지우지 않습니다.

| 기록 | 위치 |
| --- | --- |
| 사용자 배경 | `$XDG_STATE_HOME/dollarbird-kde/wallpaper.json`, 기본 `~/.local/state/dollarbird-kde/wallpaper.json` |
| 로그인·부팅 | `/var/lib/dollarbird-kde/login.json`, `/var/lib/dollarbird-kde/boot.json` |
| 작업 도중의 복원 기록 | 위 각 디렉터리의 `pending.json` |

이 파일들의 권한은 `0600`이며 원래 설정이 들어 있습니다. 내용을 공개 이슈에 그대로 올리지 마세요. `status`는 기록의 존재 여부를 표시합니다. 전체 파일을 다시 검사하는 명령은 아닙니다.

1. **평소 제거**는 설치했던 계정에서 `sh ./install.sh --local remove all --dry-run`으로 대상을 확인한 다음 `--dry-run`을 빼고 실행합니다. 시스템 항목만 다른 관리자 계정에서 제거해도 원래 계정의 배경은 유지됩니다.
2. **처리 가능한 오류**가 발생하면 해당 작업 전 상태로 복원합니다. 사용자와 시스템의 복구 기록은 분리됩니다. 두 영역의 커밋 사이에 전원이 끊기면 이미 완료된 영역은 `status`를 보고 별도로 제거해야 할 수 있습니다.
3. **강제 종료 후**에는 실행 중인 설치기가 없는지 확인하고 `sh ./install.sh --local status`를 실행합니다. `Recovery pending`이 있으면 같은 계정과 화면 구성에서 `sh ./install.sh --local recover`를 실행합니다. 복구 후 상태를 다시 확인합니다. 원격 명령은 [README](../README.md#상태-확인과-복구)에 있습니다.
4. **설치 후 수정된 파일**은 자동으로 덮어쓰지 않습니다. 오류에 표시된 파일과 원복 기록을 안전하게 보관하세요. 사용자 변경분을 분리하고 설치 직후 내용과 일치하도록 되돌린 다음 제거하고, 필요한 변경분만 다시 반영합니다. 설치 당시 파일 사본이 없거나 복구가 실패하면 기록을 삭제하지 말고 관리자에게 복원을 요청하세요. 부팅 관련 문제가 해결되기 전에는 재부팅하지 마세요.
