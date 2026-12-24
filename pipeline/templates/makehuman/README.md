# MakeHuman의 기본 머리와 기본 사람

사람의 머리를 만들 때 쓰는 해부학적 기본 메시다. 눈두덩, 광대, 코, 입술, 턱, 귀가 이미 사람의 모양으로 만들어져 있어서, `pipeline/humanoid/head_template.py`가 이 메시를 입력 그림의 윤곽과 얼굴의 기준점에 맞게 휜다. 설정에서 `head_template`을 주면 `build.py`가 고리를 쌓는 머리 대신 이것을 쓴다.

## 출처와 사용 조건

- 원본: MakeHuman의 기본 메시 `makehuman/data/3dobjs/base.obj` ([makehumancommunity/makehuman](https://github.com/makehumancommunity/makehuman), master 브랜치)
- 저작권자: Data Collection AB, Joel Palmius, Jonas Hauquier (원본 파일의 머리말)
- 사용 조건: **CC0 1.0 Universal** (퍼블릭 도메인). 원본 파일의 머리말에 "This asset was explicitly released as CC0 in september 2020"라고 적혀 있고, 저장소의 `makehuman/LICENSE.md`에도 에셋은 CC0 1.0 Universal로 공개되었다고 적혀 있다. 출처를 밝힐 의무는 없지만 여기에 적어 둔다.

## 파일

| 파일 | 내용 |
|---|---|
| `head.obj` | 원본의 `body` 무리에서 z = 0.575 m의 수평면보다 위(머리와 목)를 잘라 낸 것. 단위는 m, Blender의 좌표(Z가 위, -Y가 앞)로 옮겼다. 원본은 dm 단위이고 Y가 위, +Z가 앞이다. 열린 곳은 목의 끝 하나뿐이다. |
| `head.json` | 원본의 관절(눈, 머리, 목, 턱, 입)의 자리, 눈알의 가운데와 반지름, 귀를 덮는 타원체. |
| `body-wife.npz` | 아내의 바탕이 되는 온몸. `pipeline/people/template.py`가 기본 메시에 아래의 변형(target)을 더하고 키를 1.68 m에 맞춰 만들었다. 겉면, 눈알, 속눈썹, 관절의 자리, 뼈마다의 가중치가 들어 있다. |
| `face478.npz` | 얼굴의 478개 기준점이 기본 메시의 어느 자리에 있는지 적은 표. 이 저장소에서 만들었다. |

## 손댄 것 (Claude가 정한 결정)

- 원본의 눈알(`helper-l-eye`, `helper-r-eye`)은 반지름이 15 mm라서 눈꺼풀 밖으로 4 mm쯤 나온다. `build.py`는 같은 가운데에 반지름 13.5 mm의 공을 둔다(`radius_fit`).
- 귀는 얇아서(가장자리는 2~4 mm) 복셀로 합칠 때 사라진다. `head_template.py`의 `thicken_ears`가 귀를 겉면의 방향으로 조금 부풀린다(설정의 `ear_thicken`).

## 아내에게 더한 변형 (Claude가 정한 결정)

같은 저장소의 `makehuman/data/targets/`에 있는 변형(CC0 1.0)을 아래의 비율로 더했다. 판은 커밋 `a8bc2d54ff0ac92e78ff71431b1023eda42bf482`다.

- `macrodetails/caucasian-female-young.target`: 1.0

이 뒤의 모양은 `pipeline/people/fit.py`가 입력 그림의 윤곽과 얼굴의 기준점에 맞춰 휜다.
