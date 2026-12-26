---
title: 안드로이드 빌드와 릴리즈, 서명
kind: 부품
status: 지금
updated: 2026-12-24
sources:
  - game/README.md "엔진 (Claude가 정한 결정)"
  - game/README.md "릴리즈"
  - game/README.md "동작 시험의 값 (옷을 입은 원본 모델, 1/60초 간격)"
  - game/README.md "남은 한계"
  - .github/workflows/hero-walk-android.yml
  - game/godot/export_presets.cfg
---

# 안드로이드 빌드와 릴리즈, 서명

게임이나 모델을 바꾼 커밋을 푸시하면 GitHub Actions(`hero-walk-android`)가 Godot 4.8로 동작 시험을 돌리고, 통과하면 arm64 APK를 내보내 서명을 확인한 뒤 릴리즈로 올린다. main의 빌드는 정식 릴리즈(Latest), 다른 브랜치의 빌드는 사전 릴리즈다. 서명 키는 비밀 값이 없으면 Actions의 캐시에 만들어 두고 매주 꺼내 봐서 지워지지 않게 하며, 이 방법은 Claude가 정한 결정이다.

## 사실과 결정

- **언제 도나:** `game/godot/**`, 주인공과 롱하우스와 가구의 GLB, 땅(`terrain.json`, `terrain.bin`, `far.png`), 나무와 임포스터, 워크플로 자신을 바꾼 푸시와 손으로 돌릴 때(workflow_dispatch)다. 같은 브랜치의 앞선 빌드는 취소한다(`concurrency`).
- **단계 (`.github/workflows/hero-walk-android.yml`):**
  1. Godot 4.8-stable 편집기와 내보내기 템플릿을 받아 SHA-512를 확인한다(캐시에 둔다).
  2. Android SDK에서 Godot 4.8이 요구하는 판(platform-tools, build-tools 36.1.0, platforms android-36)을 깐다. Java는 temurin 17이다.
  3. 모델을 가져오고 동작 시험을 돌린다. `tools/check_motion.py`의 기준을 하나라도 벗어나면 APK를 만들지 않는다.
  4. APK(arm64)를 내보내고 `apksigner verify --print-certs`로 서명 인증서의 DN과 SHA-256을 찍는다. 판의 이름은 `0.1.<빌드 번호>`이고, `config/version`에 커밋과 함께 적는다.
  5. 릴리즈 `hero-walk-v0.1.<빌드 번호>`를 만들어 APK를 붙인다. 예전의 사전 릴리즈와 초안은 새 릴리즈가 올라간 뒤에 지운다. APK는 Actions의 작업 결과로도 14일 남는다.
- **공개:** 주인공은 공개해도 된다(사용자가 정함). 그래서 릴리즈를 게시해서, 로그인하지 않아도 폰의 GitHub 앱과 저장소의 첫 화면에서 받을 수 있다.
- **사전 릴리즈:** 작업 브랜치의 판은 사전 릴리즈로 내서 "Latest"가 늘 main의 판을 가리키게 한다. 같은 브랜치의 다음 빌드가 나오면 지운다(Claude가 정한 결정). 2026-12-26까지는 어느 브랜치의 빌드든 모든 사전 릴리즈를 지웠다. 두 세션이 다른 브랜치에서 일하면 서로의 판을 지우게 되어 바꿨다.
- **설치:** 폰에서 저장소의 Releases를 열고 APK를 받아 연다. 처음에는 브라우저에 "출처를 알 수 없는 앱 설치"를 허용해야 한다.
- **서명 키:**
  - 저장소의 비밀 값 `HERO_WALK_KEYSTORE_BASE64`, `HERO_WALK_KEYSTORE_PASSWORD`, `HERO_WALK_KEYSTORE_ALIAS`가 있으면 그것을 쓴다.
  - 없으면 처음 빌드에서 키를 만들어 Actions의 캐시(`hero-walk-keystore-v1`)에 두고 계속 쓴다(Claude가 정한 결정). 이 환경에서는 비밀 값을 넣을 수 없어서 이렇게 했다.
  - 2026-12-26부터 키를 main의 캐시(`hero-walk-keystore-v2`)에서 먼저 꺼낸다. 그 전의 v1은 브랜치마다 따로 생겨서 브랜치마다 서명이 달랐다. v2는 main의 빌드만 넣으므로, 그 뒤에 갈라진 브랜치의 판은 서로 덮어 깔 수 있다(Claude가 정한 결정). 0.1.105까지의 작업 브랜치의 판은 다른 키라서, 새 판을 깔 때 앱을 한 번 지워야 한다.
  - 캐시는 7일 동안 쓰지 않으면 지워진다. 매주 월요일 03:17(UTC)에 예약된 작업(`keep-signing-key`)이 main의 캐시를 꺼내 본다(Claude가 정한 결정).
- **패키지와 렌더러:** 내보내기 설정은 `game/godot/export_presets.cfg`(arm64)에 있다. Vulkan을 열지 못하는 기기에서는 OpenGL ES 3(Compatibility)로 물러난다(`rendering_device/fallback_to_opengl3`, `game/README.md` "엔진").

## 왜 그렇게 했나 (근거, 잰 값)

- 같은 키로 서명해야 폰에 깔린 앱을 지우지 않고 새 판으로 바꿀 수 있다(`game/README.md` "릴리즈").
- 캐시가 브랜치마다 따로 있어서, main의 첫 빌드는 작업 브랜치와 다른 키를 만든다. 작업 브랜치 `claude/festive-ritchie-b0srf9`의 0.1.5는 main의 0.1.4와 서명 인증서의 SHA-256 지문이 달랐고, 같은 브랜치의 0.1.6은 다시 main의 키로 서명되어 같았다. 브랜치의 캐시가 없어진 것으로 보지만, 이 환경에서는 캐시 목록을 볼 수 없어 확인하지 못했다.
- 그래서 작업 브랜치의 판을 덮어 깔 수 있는지는 판마다 빌드 기록에 찍힌 지문으로 확인한다. 지문이 다른 판은 앱을 지우고 깔아야 한다.
- **에뮬레이터 시험이 떨어진 까닭 (2026-12-22, `57d60aa`):** 앱은 멀쩡했다. 느린 에뮬레이터에서 첫 프레임까지 81초가 걸리는 동안 Activity가 다시 만들어졌고, Godot이 스스로를 끄면서("Force quitting Godot instance") 사진 시험이 돌지 못했다. `tools/device_test.sh`가 이 경우에만 앱을 두 번까지 다시 띄운다. 다른 까닭으로 꺼지면 그대로 실패한다.

## 해 보고 버린 것

- **예전 릴리즈를 먼저 지우기:** 2026-12-24 밤에 0.1.97의 릴리즈를 만들다 HTTP 403으로 실패했고, 0.1.96은 이미 지워져서 받을 판이 없었다. 빌드가 도는 7분 사이에 워크플로 파일을 고친 커밋을 푸시한 것이 원인으로 추정된다. GitHub의 기본 토큰은 워크플로를 바꿀 권한이 없어서, 옛 워크플로가 든 커밋에 새 태그를 붙이지 못한다. 그래서 새 릴리즈를 먼저 만들고, 빌드가 도는 동안에는 워크플로를 고쳐 푸시하지 않는다.

## 남은 문제

- APK가 크다. 가족 다섯에 맞춘 가구를 넣은 0.1.19는 113.2 MB였다. 가구의 GLB마다 같은 텍스처가 따로 들어가 11.8 MB를 차지한다(`game/README.md` "남은 한계"). 옷을 입힌 원본 모델도 29.1 MB다.
- 비밀 값으로 키를 넣지 않아서, 캐시가 지워지면 키가 바뀌고 앱을 다시 깔아야 한다.
- 판마다 서명 지문을 확인하는 것은 손으로 하는 일이다. 받은 APK는 `python3 -I game/review/apk_key.py <a.apk>`로 읽는다(v1, v2, v3의 지문과 아는 키인지). **작업 환경의 스크래치에 있는 `apksigner`는 내보내기 과정만 시험하려고 만든 빈 스크립트다.** 아무것도 검사하지 않고 0으로 끝나므로 그것으로 확인하지 않는다(2026-12-22).

## 관련된 쪽

- [폰의 재기 버튼](phone-bench.md)
- [그리는 양과 성능 예산](perf-budget.md)
