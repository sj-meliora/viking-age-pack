---
title: 폰에서만 생기는 떨림 (프레임 간격과 자동 해상도)
kind: 주제
status: 지금
updated: 2026-12-22
sources:
  - game/godot/scripts/main.gd (커밋 94bbc23의 MAX_FPS, _reapply_pace, _update_auto)
  - game/godot/scripts/testrun.gd (커밋 94bbc23의 --from=start, --scalewalk)
  - Godot 4.8-stable 소스 core/config/engine.cpp, main/main.cpp, servers/rendering/rendering_device.cpp, drivers/vulkan/rendering_device_driver_vulkan.cpp
  - Godot 4.8-stable 소스 drivers/vulkan/swappy (Swappy의 모드), core/config/project_settings.cpp (`display/window/frame_pacing/android/swappy_mode`)
  - game/godot/project.godot, scripts/bench.gd, scripts/main.gd (#27 셋째 판의 swappy_mode, 실제 프레임 간격)
  - 사용자의 보고 2026-12-21 ("24 fps 에서 30 fps 왔다갔다해"), 2026-12-22 ("평균 30 느린 28.9", "시야를 어떻게 돌리느냐에 따라 흔들림이 멈췄다가 다시 생기기도 해")
  - 커밋 94bbc23
  - '이슈 #27'
  - 사용자의 판정 2026-12-21, 2026-12-22 08:00 (한국 시간)
  - https://developer.android.com/games/sdk/frame-pacing
  - https://docs.godotengine.org/en/4.8/tutorials/rendering/jitter_stutter.html
---

# 폰에서만 생기는 떨림 (프레임 간격과 자동 해상도)

사용자는 이 환경의 깜박임 지표가 70% 넘게 줄어든 뒤에도 "시작하자마자 물가를 향해 달려가면 떨림이 아직도 심해"라고 판정했다. 그래서 이 환경에서는 나올 수 없고 폰에서만 생기는 원인 두 가지를 찾아 고쳤다(커밋 94bbc23): 켤 때 10초 동안 매초 해상도를 바꾸던 자동 화질과, 30 fps 제한이 안드로이드의 프레임 간격 조정기(Swappy)에 다시 전해지지 않는 Godot 4.8의 문제다. 그다음 판(#27 셋째 판)에서는 Swappy가 부하에 따라 30 fps와 24 fps를 오가지 않게 고정 모드로 두고, 실제 프레임 간격을 재서 화면과 재기에 보이게 했다. 이 고침들만으로는 흔들림이 없어지지 않았다(0.1.44의 판정). 가장 큰 원인은 물의 자리를 계산하는 정밀도였고, 그것을 고친 0.1.45에서 없어졌다([물에 비친 모양의 흔들림](reflection-wobble.md)).

## 사실과 결정

### 자동 화질이 해상도를 자주 바꿈

- **예전의 동작 (커밋 bbb3176까지):** 자동 화질은 배율 1.0(높음)에서 시작했다. 1초마다 GPU 시간을 보고, 27 ms보다 길면 배율을 0.05 낮추고 18 ms보다 짧으면 0.05 올렸다.
- **그래서 생긴 일:** 폰에서 가장 낮은 배율 0.5까지 내려가는 데 10초 걸렸고, 그동안 매초 해상도와 FSR, 밉맵의 기울기가 바뀌었다. 해상도가 바뀔 때마다 물결과 먼 숲의 잔무늬가 한꺼번에 바뀌어 화면 전체가 떨린다. 사용자가 본 장면("시작하자마자 물가를 향해 달려가면")이 정확히 이 10초 안에 든다.
- **서 있을 때의 떨림:** 사용자는 "물가에 붙어 서있으면 시야에 따라서 계속 떨리기도 해"라고도 했다. 보는 방향에 따라 GPU 시간이 18~27 ms 경계를 오가면 배율이 매초 오르내릴 수 있다. 이것은 폰에서 확인하지 않은 가설이다.
- **고친 것 (Claude가 정한 결정, 커밋 94bbc23):**
  - 0.5(또는 지난번에 자리 잡은 배율)에서 시작한다. 자리 잡은 배율은 `user://settings.cfg`에 남긴다.
  - 2초 잇달아 무거울 때만 낮춘다.
  - 6초 잇달아 가볍고 주인공이 움직일 때만 올린다.
  - 한 번 바꾼 뒤 15초는 바꾸지 않는다.
  - 한 번 무거웠던 배율로는 그동안 다시 올리지 않는다. 그래서 오르내림을 되풀이하지 않는다.

### 30 fps 제한이 Swappy에 다시 전해지지 않음

- **Godot 4.8의 동작:** 30 fps 제한(`Engine.max_fps`)을 Swappy에 알리는 곳은 두 군데뿐이다. 켤 때(`main.cpp`)와 `Engine.set_max_fps`를 부를 때(`engine.cpp`)다.
- **문제:** 화면 버퍼를 다시 만들면(`swap_chain_resize`) Swappy의 간격을 화면의 주사율(120 Hz라면 8.33 ms)로 되돌리고, 30 fps 제한은 다시 걸지 않는다. 버퍼는 켤 때와 다른 앱에서 돌아올 때 다시 만들어진다.
- **결과로 짐작하는 것:** Godot의 CPU 쪽 제한은 33.3 ms를 기다리는데 Swappy는 8.33 ms 단위로 내보낸다. 그러면 프레임이 25, 33, 42 ms처럼 들쑥날쑥하게 나갈 수 있다. 게임 안의 시계로는 고른 30 fps라서, 게임의 "재기"(평균 30, 느린 1% 28.9)에도 잡히지 않는다. 안드로이드의 문서도 33/16/49 ms 같은 간격을 사람이 끊김으로 느낀다고 적는다([Frame Pacing](https://developer.android.com/games/sdk/frame-pacing)).
- **고친 것 (Claude가 정한 결정):** 1초마다 `Engine.max_fps = 30`을 다시 건다. `Engine.set_max_fps`는 같은 값이어도 매번 Swappy에 전한다(`engine.cpp`).
- **시험에서는 끈다:** 시험은 `--fixed-fps`로 프레임을 하나씩 넘기므로, `testrun.gd`가 `main.pace_fps = 0`으로 끈다.

### Swappy가 30 fps와 24 fps를 오감 (#27 셋째 판)

- **사용자의 보고:** 2026-12-21에 "24 fps 에서 30 fps 왔다갔다해"라고 했다. 2026-12-22에는 비친 모양의 흔들림이 "시야를 어떻게 돌리느냐에 따라 … 멈췄다가 다시 생기기도 해"라고 했다.
- **Godot 4.8의 기본값:** `display/window/frame_pacing/android/swappy_mode`의 기본값은 2(auto_fps_auto_pipeline)다. 이 모드에서 Swappy는 GPU가 시간을 넘기면 fps를 스스로 낮추고(120 Hz 화면에서 4칸의 30 fps에서 5칸의 24 fps로), 미리 그리기(pipelining)도 부하에 따라 켜고 끈다.
- **가설 (폰에서 확인하지 않음):** 보는 방향에 따라 GPU 시간이 경계를 넘나들면 Swappy가 30과 24 fps를 오가고, 그때마다 프레임의 간격이 바뀐다. 흐르는 물결은 화면에서 계속 움직이는 거의 유일한 것이라서, 간격이 바뀌면 물결과 비친 그림이 덜컥거린다. "시야에 따라 멈췄다가 다시 생김"과 "24에서 30을 오감"이 이 가설과 맞는다.
- **고친 것 (Claude가 정한 결정):** `swappy_mode=0`(pipeline_forced_on)으로 둔다. 이 모드는 fps를 스스로 바꾸지 않고 `Engine.max_fps`(30)를 따른다. GPU가 33 ms를 넘기면 그 프레임만 늦는다.
- **재는 것:** Godot의 fps는 고르게 다듬은 값이라 들쑥날쑥한 간격을 숨긴다. 그래서 실제 시각(`Time.get_ticks_usec`)으로 프레임 사이의 시간을 따로 잰다.
  - 왼쪽 위의 글: 최근 60 프레임 가운데 33.3 ms에서 4.2 ms 넘게 벗어난 프레임의 비율("고르지 않은 간격 %").
  - 재기의 결과 창: 고르지 않은 프레임의 비율, 실제 간격으로 잰 느린 1%의 fps, 가장 긴 간격, Swappy의 모드.
  - 이 환경(lavapipe)에서 재면 프레임이 수백 ms씩 걸려 고르지 않은 프레임이 100%로 나온다. 이 값은 폰에서만 뜻이 있다.

## 왜 그렇게 했나

- **이 환경이 볼 수 없는 것:** 자가 점검은 언제나 고정된 배율과 고른 프레임 간격으로 굽는다. 그래서 두 원인 모두 지표에 나타날 수 없었다. 같은 장면을 예전의 자동 화질처럼 해상도를 바꾸며 굽는 시험(`--scalewalk=1`)을 만들어, 고치기 전과 후를 견주는 그림을 만든다.
- **해상도를 고정하지 않은 이유:** 폰이 0.5보다 높은 배율을 감당하면 화면이 더 선명하다. 그래서 자동 화질을 없애지 않고, 바꾸는 횟수만 드물게 했다.

## 남은 문제

- **효과를 따로 가르지 못함:** 흔들림은 0.1.45에서 없어졌지만, 이 쪽의 세 고침이 얼마나 도왔는지는 모른다. 사용자가 재기의 새 줄("고르지 않은 프레임 / 실제 간격 / Swappy")과, 흔들림이 보일 때 왼쪽 위의 "고르지 않은 간격"을 알려 주면 확인할 수 있다. Swappy 가설은 폰의 Perfetto 기록(FrameTimeline)으로 확인할 수 있다([Perfetto](https://perfetto.dev/docs/data-sources/frametimeline)).
- **배율이 올라갈 때의 한 번:** 15초에 한 번 이하로 줄었지만, 배율이 오를 때 화면이 한 번 바뀌는 것은 남는다.

## 관련된 쪽

- [깜박임과 떨림](flicker.md)
- [화질 단계와 자동 해상도](quality-presets.md)
- [폰의 재기 버튼](phone-bench.md)
- [물에 비친 모양의 흔들림](reflection-wobble.md)
- [지표가 줄었는데 사용자는 나아진 것을 못 느꼈다](../method/metric-vs-perception.md)
