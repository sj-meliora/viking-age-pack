# 아내의 게임용 모델

[`pipeline/people/`](../../people)이 만든 결과다. 게임은 이 폴더의 파일을 `game/godot/tools/sync_assets.sh`로 가져가 쓴다.

| 파일 | 내용 |
|---|---|
| `wife-day.glb` | 낮 옷을 입은 모델. 서 있기(`idle`, 3.5초)와 걷기(`walk`, 1.21 m/s) |
| `wife-night.glb` | 밤 옷(아마 옷과 낮은 신)을 입은 모델. 뼈대와 동작은 낮 옷과 같다. 메시가 셋이다: 몸과 옷, 맨발(`wife-night_feet`), 신(`wife-night_shoes`) |
| `wife-day.json`, `wife-night.json` | 걷기의 빠르기, 삼각형과 뼈의 수, 키 |
| `wife-skin.png`, `wife-hair.png` | 살과 머리카락의 색(머리카락은 투명도 포함), 1024². 두 옷차림이 함께 쓴다 |
| `wife-cloth.png`, `wife-cloth-orm.png`, `wife-cloth-n.png` | 옷의 색, 거칠기와 금속, 굴곡, 2048 × 1024 |
| `wife-night-cloth*.png`, `wife-night-limb.png` | 밤 옷의 같은 그림 석 장(2048 × 1024)과, 아래팔과 종아리와 발의 색(1024 × 512) |

| 잰 것 | 값 |
|---|---|
| 삼각형, 낮 옷 | 19,640 (살 6,575, 머리카락 6,099, 옷 6,966) |
| 삼각형, 밤 옷 | 신을 신었을 때 19,251 (살 6,280, 머리카락 6,099, 옷 4,534, 팔다리 1,300, 신 1,038). 맨발은 신 대신 1,500 |
| 밤 옷의 윤곽과 그림의 차이 | 앞, 뒤, 옆에서 가운데값 2 mm, 가장 큰 곳 8.5 mm(앞에서 본 아랫단 가까이) |
| 뼈 | 116 (몸 59, 치마 48, 머리카락 9) |
| 키 | 1.68 m |
| 걷기 | 1.21 m/s, 분당 112걸음, 두 발의 옆 간격 9.2 cm |
| 팔 | 앞뒤로 34.5도를 흔들고, 흔들림의 가운데가 뒤로 13도에 있다. 팔꿈치는 16~34도로 굽는다 |

## 출처와 사용 조건

- **모양과 색:** 사용자가 제미나이로 만든 그림([`inputs/people/`](../../../inputs/people)의 `wife-*.png`)에서 옮겼다. 사용 조건은 [`inputs/README.md`](../../../inputs/README.md)에 있다.
- **바탕 메시:** MakeHuman의 기본 사람, CC0 1.0 ([`pipeline/templates/makehuman/README.md`](../../templates/makehuman/README.md)).
- **동작:** CMU의 모션 캡처 `82_08`(서 있기)과 `43_01`(걷기) ([`pipeline/mocap/README.md`](../../mocap/README.md)).
