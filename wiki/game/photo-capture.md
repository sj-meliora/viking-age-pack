---
title: 사진 저장
kind: 부품
status: 지금
updated: 2026-12-23
sources:
  - game/godot/scripts/main.gd (take_photo, save_picture, _save_mediastore)
  - game/godot/scripts/devicetest.gd
  - game/godot/tools/device_test.sh
  - .github/workflows/hero-walk-device.yml
  - 커밋 c6b000c, 49669cc
  - Actions 실행 50930140592 (hero-walk-device, 커밋 49669cc)의 작업 기록
  - Godot 4.8 안드로이드 템플릿을 디컴파일한 StorageScope, MediaStoreData, GodotActivity
  - 사용자의 보고 2026-12-21 ("재기는 되는데 사진 저장이 안되네")
  - 사용자가 보낸 폰의 사진 세 장 2026-12-22
---

# 사진 저장

게임의 "사진" 단추는 화면을 PNG로 찍어 폰의 갤러리(사진 모음의 `Pictures/HeroWalk` 앨범)에 넣는다. 처음 판은 Godot의 파일 쓰기로 `Pictures` 폴더에 썼는데, 사용자의 폰에서 사진이 저장되지 않았다(2026-12-21). 그래서 안드로이드의 사진 모음(MediaStore)에 직접 넣도록 바꾸고(커밋 c6b000c), 이를 CI의 안드로이드 에뮬레이터에서 시험하는 구조를 만들었다. 에뮬레이터(안드로이드 14)에서 처음 판의 방식은 안드로이드가 거부했고, 지금의 방식은 사진을 `Pictures/HeroWalk/`에 넣었다(실행 50930140592). 2026-12-22에 사용자가 폰에서 찍은 사진 세 장(3120×1440, 화면의 단추 없이)을 보내와서, 폰에서도 저장되는 것으로 보인다.

## 사실과 결정

- **처음 판의 방식:** `OS.get_system_dir(SYSTEM_DIR_PICTURES)` 아래에 폴더를 만들고 `Image.save_png`로 썼다.
- **Godot 4.8이 안드로이드에서 하는 일 (템플릿을 디컴파일해서 읽음):**
  - 안드로이드 11(SDK 30) 이상에서 `/storage/emulated/0` 아래의 길은 "공유 저장소"로 본다. 다만 `Download`와 `Documents`는 앱이 직접 쓰는 길로 본다.
  - 공유 저장소에 쓸 때는 MediaStore의 `Files` 모음에 이름과 상대 경로만 넣고, 파일의 종류(mime_type)는 넣지 않는다.
  - **처음 판이 실패한 까닭 (에뮬레이터에서 확인함):** 안드로이드가 이 쓰기를 거부했다. 작업 기록에 `java.lang.IllegalArgumentException: Primary directory Pictures not allowed for content://media/external_primary/file; allowed directories are [Download, Documents]`가 찍혔고, 이어서 Godot이 `Can't save PNG`를 냈다(실행 50930140592). `Files` 모음은 사진 폴더를 받지 않는다. 사진 폴더에는 `Images` 모음으로 그림의 종류를 붙여 넣어야 한다.
- **지금의 방식 (Claude가 정한 결정):**
  1. 안드로이드에서는 먼저 `JavaClassWrapper`로 안드로이드의 `ContentResolver`를 불러 `MediaStore.Images`에 `image/png`로 넣는다. 상대 경로는 `Pictures/HeroWalk/`다. 권한을 묻지 않아도 되는 방식이다.
  2. 그것이 실패하면 `Download` 폴더에 파일로 쓴다.
  3. 그것도 실패하면 앱의 폴더에 쓰고, 실패한 까닭을 모두 화면의 알림에 적는다.
  - 데스크톱에서는 `Pictures/HeroWalk`에 쓴다.
- **쓰기 확인:** 파일로 쓴 뒤에는 다시 읽어서 크기가 같은지 본다. 처음 판은 쓰기가 실패해도 알림이 "저장했다"고 했을 수 있다.
- **기기 시험 (Claude가 정한 결정):**
  - `scripts/devicetest.gd`가 네 가지 방식(처음 판, MediaStore, 다운로드, 사진 단추)을 차례로 시험하고 결과를 `DEVICE_TEST` 줄로 찍는다.
  - `tools/device_test.sh`가 APK를 깔고, 앱을 켜고, 결과와 사진 모음의 목록을 모은다.
  - `.github/workflows/hero-walk-device.yml`이 x86_64 에뮬레이터(안드로이드 14)에서 이를 돌린다. 사진이 `Pictures/HeroWalk/`에 들어가야 통과다.

## 왜 그렇게 했나

- 안드로이드 10부터는 앱이 공유 폴더에 파일을 직접 쓰는 대신 MediaStore를 쓰게 되어 있다. MediaStore로 넣으면 권한을 묻지 않고, 갤러리에도 바로 보인다.
- 사용자가 폰에서 매번 확인하기 어렵다. 그래서 저장 기능은 CI의 에뮬레이터에서 시험하고, 사용자에게는 마지막 확인만 부탁한다([지표가 줄었는데 사용자는 나아진 것을 못 느꼈다](../method/metric-vs-perception.md)).

### 에뮬레이터 시험의 결과 (실행 50930140592, 커밋 49669cc)

| 방식 | 결과 |
|---|---|
| 처음 판 (`save_png`로 `Pictures/HeroWalk`) | 실패: 위의 `IllegalArgumentException` |
| MediaStore의 `Images`에 넣기 | 성공: `relative_path=Pictures/HeroWalk/`, `mime_type=image/png`, 18,252 바이트 |
| `Download`에 파일로 쓰기 | 성공 |
| 사진 단추(`take_photo`) | 성공: `Pictures/HeroWalk/herowalk-20261222-000144.png`, MediaStore의 목록에 보임 |

## 해 보고 버린 것

- **에뮬레이터의 첫 시험(커밋 c6b000c):** 실패했다. 원인은 둘이었다.
  - 시험의 인자(`--device-test=photo`)를 인텐트로 넘겼는데, Godot은 밖으로 열린 Activity에서는 인텐트의 인자를 보안상 지운다. 그래서 시험용 APK의 `command_line/extra_args`에 넣도록 바꿨다(커밋 49669cc).
  - 앱이 시작하자마자 죽었다. 에뮬레이터의 GPU가 Forward+(Vulkan)를 돌리지 못하는 것으로 보고, 시험용 APK만 호환 렌더러로 내보내게 했다(같은 커밋).
## 남은 문제

- **결과물을 이 환경에서 내려받지 못한다.** 작업 결과물(artifact)이 있는 저장소 주소를 이 환경의 네트워크가 막는다. 그래서 중요한 결과를 작업 기록에도 찍게 했다.
- **실제 폰의 확인:** 0.1.68에서도 사용자가 폰의 사진 다섯 장을 보냈다. 그래서 `fc1e2df` 뒤의 판도 폰에서 켜지고 사진을 저장하는 것이 확인됐다. 전에 사용자가 보낸 사진은 화면을 그대로 담은 3120×1440의 그림이었다. 갤러리의 `HeroWalk` 앨범에 보이는지는 사용자가 따로 말하지 않았다.
- **에뮬레이터의 사진은 거의 비어 있었다:** 사진 단추가 저장한 PNG는 1,579 바이트였다. 화면을 그대로 담았다면 이보다 훨씬 크다. 시험용 APK가 호환 렌더러로 에뮬레이터의 화면을 그려서 화면이 거의 한 빛이었을 것으로 보지만, 그림을 내려받아 보지 못해서 확인하지 않았다. 폰의 사진은 비어 있지 않았다.
- **`fc1e2df`부터 에뮬레이터 시험이 끝나지 않는다 (2026-12-23):** `1c7826d`까지는 8~11분 만에 통과했다. 그 뒤의 다섯 판은 끝나지 못했다. 넷은 다음 커밋이 올라와 취소됐고, `89e4de4`는 50분 제한에 걸려 끊겼다(실행 51156643793).
  - **본 것:** 앱을 띄우고 1분쯤 뒤에 adb가 에뮬레이터를 잃었고, 시험 스크립트가 기기를 기다리며 멈췄다. 사진 저장의 코드는 `1c7826d`에서 바뀌지 않았다.
  - **짐작:** `fc1e2df`에서 땅의 셰이더가 538줄에서 667줄로 늘었다. 시험용 APK는 호환 렌더러를 쓰는데, 통과한 판에서도 "셰이더의 유니폼이 한도를 넘는다"는 오류가 났다. 그래서 더 커진 셰이더를 번역하다 에뮬레이터가 죽은 것으로 본다. 에뮬레이터가 남긴 기록이 없어서 확인하지는 못했다. 폰은 다른 렌더러(Forward+, Vulkan)를 쓰므로 이 일이 폰에서도 멈춘다는 뜻은 아니지만, 폰에서 켜진다는 증거도 아니다.
  - **할 일:** 기기 시험은 땅과 숲을 그리지 않고 사진 저장만 시험하게 하고, 에뮬레이터를 잃으면 바로 실패로 끝내게 한다.

## 관련된 쪽

- [폰의 재기 버튼](phone-bench.md)
- [안드로이드 빌드와 릴리즈, 서명](android-release.md)
