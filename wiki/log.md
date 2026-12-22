# 위키의 기록

위키를 고친 기록이다. 위에서 아래로 시간 순서이고, 덧붙이기만 한다. 한 줄의 형식은 다음과 같다.

`- 날짜 시각(한국 시간) [수집|질의|점검|개선|깨달음] 무엇을 했나: 고친 쪽 (원본 자료)`

- 2026-12-22 08:50 [수집] 위키를 만들었다. 규칙(`README.md`)을 쓰고, 하위 에이전트 셋이 원본 자료를 읽어 `hero/`(14쪽), `world/`(14쪽), `game/`(16쪽)을 채웠다 (repo의 README들, PR #8~#14, #24, #34, 이슈 #7, #15~#33)
- 2026-12-22 09:40 [수집] `game/frame-pacing.md`를 썼다: 자동 화질의 해상도 변경과 Swappy의 30 fps 제한 (커밋 94bbc23, Godot 4.8 소스)
- 2026-12-22 09:55 [수집] `method/` 네 쪽을 썼다: 자연스러움을 찾는 방법, 지표와 지각의 교훈, 조사 자료, 분업 (사용자의 요청, 하위 에이전트의 웹 조사)
- 2026-12-22 10:00 [점검] `lint.py`를 만들고 `index.md`를 쪽들에서 만들었다
- 2026-12-22 10:20 [수집] `game/photo-capture.md`를 썼다: 사진 저장을 MediaStore로 바꾸고 에뮬레이터 시험을 만든 일, 첫 시험의 실패 원인 (커밋 c6b000c, 49669cc, CI 실행 50928060943의 작업 기록)
- 2026-12-22 10:25 [점검] `CLAUDE.md`에 위키 폴더와 쓰는 법을 넣고, `lint.py`의 요약 뽑기를 고쳤다. 오류 0
- 2026-12-22 10:30 [수집] `game/photo-capture.md`에 에뮬레이터 시험의 결과를 적었다: 처음 판은 안드로이드가 사진 폴더를 거부했고, MediaStore로 넣는 지금 판은 통과했다 (Actions 실행 50930140592)
- 2026-12-22 11:05 [수집] `game/reflection-wobble.md`를 썼다: 사용자가 말한 것은 깜박임이 아니라 비친 모양의 흔들림이었고, 비친 그림을 느린 물결로 밀고 물결을 0.6배로 늦춰 폰 조건의 위치 떨림을 약 70% 줄였다. `method/metric-vs-perception.md`에 "현상의 이름을 바꿔 적으면 엉뚱한 것을 잰다"를, `method/naturalness-method.md`에 원리 6, 7을, `game/frame-pacing.md`에 Swappy의 고정 모드와 실제 프레임 간격을, `game/review-harness.md`에 지표 3을 더했다 (사용자의 말, `water.gdshader`, `review.py`, `project.godot`)
- 2026-12-22 12:00 [수집] 사용자가 보낸 폰의 사진 세 장에서 물에 비친 모양이 네모 조각으로 깨진 것을 찾았다. `game/reflection-wobble.md`에 큰 삼각형의 보간 오차라는 원인과 재현(`debug_interp`), 고친 방법, 달릴 때의 카메라 흔들림을 적었다. `method/metric-vs-perception.md`와 `method/naturalness-method.md`(원리 8)에 "사용자의 기기가 그린 그림을 먼저 본다"를, `game/photo-capture.md`에 폰에서 사진이 저장된 것을, `game/sky-clouds.md`에 휜 구름의 면을 더했다 (사용자의 사진과 말, 커밋 db91a7f)
- 2026-12-22 12:05 [깨달음] 사용자가 위키의 용도를 "쌓인 지식을 통해 프로젝트도 개선하고 깨달음도 얻는 용도"로 정했다. Karpathy의 원문과 견줘 빠진 종합의 층을 `insights/`로 만들었다: 깨달음 네 쪽(`measure-blind-spot.md`, `shared-assumption.md`, `many-records.md`, `user-points-to-cause.md`)과 `improvements.md` (위키의 모든 쪽, 원문 gist)
- 2026-12-22 12:07 [개선] 모든 쪽의 "남은 문제" 220개를 읽고 여섯 가지를 `insights/improvements.md`에 차례로 올렸다. 1번은 `game/review/color_stats.py`로 재서 사실인지 확인했다 (`lint.py --open`)
- 2026-12-22 12:08 [점검] 사용자의 판정("이제 안흔들리네")과 재기의 결과(평균 30, 느린 1% 28.9)를 "아직 모른다"고 적은 여덟 쪽을 고쳤다. `lint.py`에 `--open`과 `--stale`을 더했다
- 2026-12-22 12:14 [점검] 위키가 "원본이 오래됐다"고 적어 둔 여섯 곳을 원본에서 바로잡고(`longhouse.py`와 `furniture.py`의 머리 주석, `pipeline/vegetation/README.md`, `pipeline/terrain/README.md`, `game/README.md`, `inputs/README.md`), 쪽들의 "남은 문제"에서 지웠다. `method/naturalness-method.md`에 ColorVideoVDP를 쓴 것처럼 적은 줄도 고쳤다
- 2026-12-22 13:40 [개선] 개선 거리 1번(화면의 색)을 끝냈다. 땅과 집이 받는 하늘빛만 올리고 숲, 먼 산, 안개, 눈에 보이는 하늘은 되돌렸다. 채도의 위쪽(S90)은 해 0.83에서 0.60, 밝기(L50)는 46에서 57이 됐다 (`game/light-weather.md`)
- 2026-12-22 14:30 [개선] 굵은 풀잎을 가는 풀잎과 밑풀로 바꾸고, 땅에 짧은 풀의 그림을 깔고, 먼 풀밭에 풀 무더기의 무늬를 넣었다. 뗏장 지붕도 어둡게 맞췄다 (`game/grass-ground.md`, `world/longhouse.md`)
- 2026-12-22 14:55 [개선] 먼 벽에 벼랑의 그림을 넣고 폭포를 다섯 갈래로 나눴다. 눈가림 평가자 둘 모두 일곱 쌍 전부에서 새 판을 골랐다 (`game/rocks-cliffs.md`, `game/blind-critics.md`)
- 2026-12-22 15:00 [깨달음] 새 그림을 밉맵 없이 불러들인 실수가 숲에 이어 벼랑에서 되풀이됐다. "값을 바꿔도 결과가 그대로면, 그 값은 쓰이지 않고 있다"를 새로 적고, `tools/review.py`가 굽기 전에 검사하게 했다 (`insights/settings-that-never-arrive.md`)
- 2026-12-22 15:50 [수집] 집 안의 밝기가 바깥의 하늘빛을 따라 바뀌는 것을 재서 되돌렸다. 집 안을 덮은 줄 알았던 프로브의 주변광은 0으로 꺼도 평균 밝기를 2%만 바꾼다 (`game/light-weather.md`, `world/longhouse-interior.md`)
- 2026-12-22 16:50 [개선] 서쪽 바위에 판과 틈을 넣고, 공중에 뜬 돌을 없애고, 벽 밑에 돌무더기를 쌓았다. 눈가림 평가자 셋 모두 여섯 쌍 전부에서 새 판을 골랐다. 큰 모양이 둥근 것은 개선 거리 1번으로 남겼다 (`game/rocks-cliffs.md`, `game/blind-critics.md`)
- 2026-12-22 17:35 [개선] 먼 숲을 무리 지은 숲으로 만들었다. 점무늬가 없어지고 숲의 깜박임이 8.5에서 3.9%로 줄어 이슈 #28의 목표를 넘었다. 개선 거리에는 평가자 셋이 함께 꼽은 가까운 나무의 잎과 검은 물을 맨 위에 올리고, 일곱 개를 지키려고 APK 줄이기를 뺐다. APK는 `game/android-release.md`의 남은 문제에 있다 (`game/forest-impostors.md`, `game/blind-critics.md`, `game/perf-budget.md`)
- 2026-12-22 17:35 [수집] 작업 환경의 `apksigner`가 빈 스크립트인 것을 알고, APK에서 지문을 직접 읽는 `game/review/apk_key.py`를 만들었다. 에뮬레이터 시험이 떨어진 까닭도 적었다 (`game/android-release.md`)
- 2026-12-22 17:37 [점검] main의 판과 바로 견주니, 기준선과 견줄 때에는 보이지 않던 먼 벽의 깜박임이 드러났다(낮은 화질 3.6에서 10.8%). 기준선은 물과 숲을 고치기 전의 판이라, 그 사이에 좋아졌다가 다시 나빠진 것을 가린다. 앞으로 묶음을 낼 때에는 `review.py compare`로 main의 판과도 견준다 (`game/rocks-cliffs.md`)
- 2026-12-22 18:36 [수집] 사용자의 판정: 0.1.50에서 물과 벽의 깜박임이 느껴지지 않는다. PR #35를 병합했고, 병합한 판을 자가 점검의 새 기준선으로 삼았다 (`game/rocks-cliffs.md`)
- 2026-12-22 19:03 [수집] 사용자의 요청으로 밭의 크기를 다섯 식구의 곡식에 맞췄다: 필요 약 5,700 m², 배치안 약 5,960 m² (초안 440 m²). [피요르드 농장의 배치 초안](world/farm-layout.md)
- 2026-12-22 19:17 [수집] 사용자가 개울 건너로 밭을 넓히고 집 옆 밭은 빼자고 했다. 게임이니 넓이를 정확히 맞출 필요는 없다. 밭은 약 5,240 m². [피요르드 농장의 배치 초안](world/farm-layout.md)
- 2026-12-22 20:24 [수집] 사용자가 "농장 채우기"를 골랐고, 0.1.50의 재기 결과를 사진으로 보내왔다: 평균 29.9, 느린 1% 28.0 fps, GPU 21.7 ms, 해상도 55% (`game/phone-bench.md`)
- 2026-12-22 20:24 [수집] 바자울과 길, 개울의 물과 통나무 다리, 보리밭과 귀리밭 5,303 m², 지붕의 연기를 게임에 넣었다. 새 쪽 [농장의 울타리, 다리, 밭](world/farm-fields.md)
- 2026-12-22 20:24 [깨달음] 자갈 위의 풀은 그림을 줄이는 도구가 투명도를 곱해서 생긴 오류였다. "값이 닿지 않은 일"에 일곱째로 더하고, 문서에 적은 규칙을 구운 결과에서 재는 것을 바꿀 일에 넣었다 (`insights/settings-that-never-arrive.md`)
