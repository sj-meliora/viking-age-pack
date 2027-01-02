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
| `body-lady.npz` | 영주의 아내의 바탕이 되는 온몸. 만든 방법은 `body-wife.npz`와 같고, 두 파일은 바이트까지 같다. |
| `targets/breast/*.target` | 영주의 아내의 바탕에 더하는 가슴 변형(아래 "영주의 아내에게 더한 가슴 변형"). 원본 그대로 옮겼다. |
| `skins/hands-young-lightskinned-female2.png` | 젊은 여성의 살 그림에서 두 손만 잘라 낸 것. `pipeline/body/paint.py`의 `hand_skin`이 영주의 아내의 손에 쓴다(아래 "손의 살 그림"). |
| `face478.npz` | 얼굴의 478개 기준점이 기본 메시의 어느 자리에 있는지 적은 표. 이 저장소에서 만들었다. |

## 손댄 것 (Claude가 정한 결정)

- 원본의 눈알(`helper-l-eye`, `helper-r-eye`)은 반지름이 15 mm라서 눈꺼풀 밖으로 4 mm쯤 나온다. `build.py`는 같은 가운데에 반지름 13.5 mm의 공을 둔다(`radius_fit`).
- 귀는 얇아서(가장자리는 2~4 mm) 복셀로 합칠 때 사라진다. `head_template.py`의 `thicken_ears`가 귀를 겉면의 방향으로 조금 부풀린다(설정의 `ear_thicken`).

## 아내에게 더한 변형 (Claude가 정한 결정)

같은 저장소의 `makehuman/data/targets/`에 있는 변형(CC0 1.0)을 아래의 비율로 더했다. 판은 커밋 `a8bc2d54ff0ac92e78ff71431b1023eda42bf482`다.

- `macrodetails/caucasian-female-young.target`: 1.0

이 뒤의 모양은 `pipeline/people/fit.py`가 입력 그림의 윤곽과 얼굴의 기준점에 맞춰 휜다.

## 영주의 아내에게 더한 가슴 변형 (Claude가 정한 결정, 12-27)

같은 저장소, 같은 판(`a8bc2d54ff0ac92e78ff71431b1023eda42bf482`)의 `makehuman/data/targets/breast/`에서 아래 여섯 파일을 원본 그대로 `targets/breast/`에 옮겼다. 파일마다 머리말에 "This asset was explicitly released as CC0 in september 2020"라고 적혀 있다. `pipeline/body/shape.py`의 `Template.of`가 `pipeline/body/lady.json`의 `shape.morph`에 적은 비율대로 바탕에 더한다. 단위는 MakeHuman의 dm(Y가 위, +Z가 앞)이라 배율 0.1046455(0.1 x 1.68 m / 기본 메시에 젊은 여자 변형을 더한 키 16.0542 dm)로 옮긴다. 이 배율로 옮긴 기본 메시는 `body-lady.npz`와 6e-5 mm 안으로 맞는다.

| 파일 | 비율 | 하는 일 |
|---|---|---|
| `female-young-averagemuscle-averageweight-maxcup-maxfirmness.target` | 0.6 | 컵을 키우고 탄력을 높인다 |
| `breast-point-decr.target` | 1.0 | 끝의 뾰족함을 줄인다 |
| `breast-dist-decr.target` | 0.6 | 두 가슴의 간격을 좁힌다 |
| `breast-trans-up.target` | 0.5 | 위로 올린다 |
| `breast-volume-vert-up.target` | 0.5 | 윗부분을 채운다 |
| `nipple-point-decr.target` | 1.0 | 젖꼭지의 끝을 낮춘다. 이 파일이 옮기는 점은 윤곽 맞추기에서 당기지 않는 점으로도 쓴다 |

## 손의 살 그림 (Claude가 정한 결정, 12-28)

- 원본: MakeHuman 1.1.1의 `data/skins/textures/young_lightskinned_female_diffuse2.png`(2048 × 2048). 지금의 GitHub 저장소에는 살 그림이 없어서, 우분투의 옛 꾸러미 `makehuman-data_1.1.1-1.2_all.deb`(old-releases.ubuntu.com)에서 꺼냈다.
- 사용 조건: **CC0 1.0 Universal**. MakeHuman의 `LICENSE.md`가 "bundled assets"의 "Textures"를 CC0로 공개한다고 적었다.
- 손댄 것: 두 손이 있는 자리(가로 720~1584, 세로 1620~2048 화소)를 잘랐다. 왼손 엄지손톱에 은색 얼룩이 있어서, 왼쪽 절반을 오른쪽 절반을 뒤집은 것으로 바꿨다. 두 손의 텍스처 좌표는 좌우 대칭이다.
