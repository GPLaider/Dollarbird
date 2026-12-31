# 자산 출처와 이용 조건

새 설치 코드와 테스트, 도구는 GPL-3.0-or-later로 제공합니다. [GPL 전문](../COPYING)은 [원 프로젝트의 COPYING](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/COPYING)과 같습니다. 두 PNG에는 아래 원본의 고지와 사용 범위가 적용됩니다.

## 가져온 파일

출처는 GPLaider 및 Dollarbird Linux 기여자의 [Dollarbird-Linux 보관소](https://github.com/GPLaider/Dollarbird-Linux/tree/64e9971c7699ba57ce500a38f6b46f19de47d058)입니다. 두 파일 모두 원본 Git 객체와 바이트 단위로 대조했습니다. 이미지의 픽셀과 메타데이터를 수정하지 않았습니다.

| 이 저장소 | 원본 경로 | 용도 |
| --- | --- | --- |
| [dollarbird-neon.png](../payload/assets/dollarbird-neon.png) | [assets/wallpapers/dollarbird-neon.png](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/assets/wallpapers/dollarbird-neon.png) | 일반판 로그인과 Plasma 바탕화면, 1672 × 941 |
| [watermark.png](../payload/assets/watermark.png) | [root/usr/share/icons/hicolor/64x64/apps/dollarbird-logo.png](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/root/usr/share/icons/hicolor/64x64/apps/dollarbird-logo.png) | BGRT 워터마크, 64 × 64 |

```text
f5cc70297796d44e7b0c27f7e0eb6ef2c0c248385c456ca251e1b79b6afe8a1c  payload/assets/dollarbird-neon.png
121df5dcb5ad9d0e41322b1cb9673cd3c1314c52b29176809bc453dc80e9da4f  payload/assets/watermark.png
```

- **로고**. [소유자 허가 원문](LOGO-PERMISSION.md)은 [원본 고지](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/assets/branding/README.md)의 사본입니다. 2026년 8월 30일 소유자가 제공한 GPT 생성 wing-D를 Dollarbird Linux 프로젝트의 브랜딩에 사용·수정·재배포하도록 허용합니다. 이 프로젝트는 같은 Dollarbird의 후속 배포 도구로 로고를 사용합니다. [원본 생성 도구](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/scripts/extract-dollarbird-logo.py#L86-L95)에서 각 크기의 아이콘이 만들어지는 경로를 확인할 수 있습니다. 이 허가가 다른 프로젝트의 상표 사용이나 다른 그림까지 포괄하지는 않습니다.
- **배경**. [원본 라이선스 고지](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/README.md#licensing)는 Dollarbird 변경분을 GPL-3.0-or-later로 명시합니다. 이 PNG는 [원본 패키지 목록](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/packaging/dollarbird-assets.list#L5)에 포함되며 [빌드 스크립트](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/scripts/fetch-echo-theme.sh#L54-L55)에서 프로젝트 자체 파일을 가져옵니다. [혼합 자산 패키지](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/packaging/dollarbird-assets.spec)는 제3자 테마도 포함해 `GPL-3.0-only AND GPL-3.0-or-later`로 표기합니다. 배경 PNG에는 별도 파일 단위 라이선스가 없어 이 두 고지를 함께 보존하고 GPLv3 조건으로 원본을 제공합니다. 로고 허가를 배경의 재배포 근거로 사용하지 않았습니다.

## 참고한 설정과 제외한 항목

일반판의 [Plasma Login 기본값](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/root/etc/plasmalogin.conf.d/10-dollarbird.conf), [기본 이미지 생성 단계](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/root/usr/libexec/dollarbird/configure-native-image#L42-L48), [KDE 세션 배경 설정](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/root/usr/libexec/dollarbird/session-setup#L6-L26)을 참고했습니다. [기본값 패키지](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/packaging/dollarbird-defaults.spec)의 표기는 GPL-3.0-or-later입니다. 이 저장소의 구현은 로그인 배경에 필요한 키만 편집하고 기존 세션과 인증 설정을 보존합니다.

원본의 ISO 빌드, 설치기, 부트로더, 독자 Plymouth 스크립트, Lite 화면, 인증용 QML, Parrot Echo, Sweet Mars, Flat Remix, Papirus, 패널 레이아웃은 포함하지 않습니다. 관련 원본 고지는 [THIRD_PARTY.md](https://github.com/GPLaider/Dollarbird-Linux/blob/64e9971c7699ba57ce500a38f6b46f19de47d058/THIRD_PARTY.md)에 있습니다. Plasma, SDDM, Plymouth와 그 테마는 사용자의 배포판이 설치한 파일을 사용합니다. BGRT는 설치 시 로컬에서 기본 테마 설명과 PNG를 별도 디렉터리로 복사합니다. 이 저장소에는 배포판의 암호창이나 스피너 리소스가 없습니다.
