# 영주의 아내의 모델

[`pipeline/people/`](../../people)이 만든 결과다. `game/godot/tools/sync_assets.sh`가 게임으로 가져간다. 사진과 도는 영상에 맞추는 작업의 상황과 남은 문제는 [`wiki/world/lady.md`](../../../wiki/world/lady.md)에 있다. 이 인물은 옷을 다 입은 모습으로만 만든다.

| 파일 | 내용 |
|---|---|
| `lady-day.glb`, `lady-day.json` | 옷 입은 모델. 서 있기(`idle`)와 걷기(`walk`, 1.21 m/s) |
| `lady-swim.glb`, `lady-swim-limb.png` | 수영복 차림의 체형 참고 모델과 몸 전체의 그림. 새 스크립트 [`pipeline/body/`](../../body)가 만든다(12-27). 얼굴, 머리카락은 0.1.102의 것(`work/head-base.glb`)을 쓰고, 속눈썹은 두 모델에 같은 스크립트([`lashes.py`](../../body/lashes.py))로 만들었고, 두개골은 보통 여성의 모양으로 손봤다(12-28). 몸은 수영복 그림 세 장에 맞췄다(7.8등신). 12-29 아침에 팔의 단면을 둥글게 고치고, 삼각근과 가슴 상단이 이어지는 모양을 다시 빚고([`deltoid.py`](../../body/deltoid.py)), 몸의 명암과 살빛을 팔을 내린 원본에 맞췄다([`armround.py`](../../body/armround.py), [`bodypaint.py`](../../body/bodypaint.py), [`evenskin.py`](../../body/evenskin.py)). 12-29 낮에 등과 팔의 명암, 비키니의 선과 색, 등의 매듭, 서 있을 때의 아래팔과 손을 원본에 더 맞췄다(몸의 채점 75.1점). 칠하기 전의 텍스처는 `work/limb-base.png`다. 이 파일이 있으면 게임이 낮 옷 대신 쓴다. 사전 릴리즈용이고, 메인 릴리즈에는 옷을 더 입은 판을 넣는다(사용자의 결정). 12-29 저녁에 어깨끈의 턱, 살의 결과 붉은 기, 배꼽, 가슴팍의 굴곡을 고쳐 처음부터 다시 만들었다(`body_make`, 76.1점). 12-30 저녁에 어깨와 윗등을 둥글게 펴고 쇄골을 다듬었다([`roundness.py`](../../body/roundness.py), [`clavpaint.py`](../../body/clavpaint.py), 76.4점). 12-30 밤에 오른쪽 귀를 덮던 머리띠, 벌어진 발가락([`toes.py`](../../body/toes.py), [`footpaint.py`](../../body/footpaint.py)), 짧은 아래팔과 긴 손, 걸을 때 굳어 있던 팔꿈치를 고치고 어깨관절을 1.5 cm 더 앞으로 옮겼다. 12-30 밤에는 팔꿈치에서 아래팔을 안으로 모으고([`shoulderfit.py`](../../body/shoulderfit.py)의 `--fore`), 정수리의 살빛 얼룩을 지운 머리카락(`lady-hair.png`, [`crownpaint.py`](../../body/crownpaint.py))을 함께 넣었다(76.3점) |
| `lady-skin.png`, `lady-hair.png` | 살과 머리카락의 색. 살의 오른쪽에는 오른쪽 영상의 가는 결을 옮겼다(12-28, [`facedetail.py`](../../body/facedetail.py)). 옮기기 전의 바탕은 `work/skin-base.png`다. 12-28 저녁에 머리선, 눈가, 입술, 눈동자, 살결을 원본에 맞춰 다시 칠했다(차례대로 `hairpaint.py`, `eyepaint.py`, `photopaint.py`, `eyeball.py`, `neckgrain.py`, `skinpatch.py`). 12-29 아침에 눈썹의 털, 눈꺼풀, 흰자, 콧구멍, 입꼬리, 살결의 세기를 다시 맞췄다(`anglepaint.py`, `evenpaint.py`, `skinpatch.py`, `grainlevel.py`). 사이사이에 게임에서 찍은 그림이 필요해서 아직 명령 하나로는 다시 만들 수 없다. 코 둘레의 맞춤은 결과를 조금 부드럽게 한 뒤에 얹었는데, 그 단계는 스크립트에 없다. `lady-swim-limb.png`는 `paint.py`의 결과에 `neckgrain.py`와 `skinpatch.py`를 차례로 돌린 것이다. 12-29 저녁에 등으로 흘러내린 머리카락의 끝을 다시 그렸다([`hairlock.py`](../../body/hairlock.py)). 옷을 입은 모델도 같은 그림을 쓴다 12-30에 어깨 아래의 머리카락을 원본 뒷모습과 옆모습의 가닥으로 다시 칠했다([`hairback.py`](../../body/hairback.py)). `work/hair-alpha.png`는 0.1.214의 머리카락의 투명도이고, 잔머리의 자리를 정할 때 읽는다(`hair.tuck`) |
| `lady-turn-skin.png`, `lady-turn-hair.png` | 고개를 돌린 각도마다의 명암. 각도 다섯 층을 세로로 이은 그림이고, 게임이 화소를 읽어서 쌓으므로 압축하지 않고 불러들인다. 12-28에 커밋 `5666bd3`의 것으로 바꿨다: 오른쪽 두 층이 오른쪽 영상으로 잰 값이다. 12-29 아침에 윤곽의 가장자리와 귓불 밑까지 다시 맞추고, 담는 한도를 4분의 1에서 네 배까지로 넓혔다(`neckedge.py`, `turnrange.py`, `eartone.py`, `turnspots.py`, `underear.py`). 한도는 `lady-day.json`의 `look.turn_at`의 셋째 값(2)이다. 지도와 이 값은 반드시 함께 바꾼다 |
| `lady-swim-turn-neck.png`, `lady-swim-turn-neck.json` | 몸 전체의 각도별 명암 지도와 그 셈의 계수. 목은 도는 영상에서 재고([`neckturn.py`](../../body/neckturn.py), `work/neck-turn.png`), 나머지 살은 팔을 내린 원본의 빛을 살의 방향으로 재서 적었다([`bodylight.py`](../../body/bodylight.py), 12-29). 여섯째 층은 뒤에서 본 명암이다. 계수는 채점에만 쓰고 게임은 읽지 않는다 |
| `lady-cloth.png`, `lady-cloth-orm.png`, `lady-cloth-n.png`, `lady-weave.png` | 옷의 색, 거칠기와 금속, 굴곡, 가까이서 보이는 짜임 |
| `compare-head.jpg` | 도는 영상의 여섯 장(위)과, 같은 카메라와 빛으로 그린 옷 입은 모델(아래). 모델의 머리는 몸에 맞춰 0.878배로 줄여 두었으므로, 견줄 때에만 영상의 크기로 되돌렸다 |
| `compare-clothed.jpg`, `compare-top.jpg` | 옷 입은 사진 석 장(위)과 같은 카메라로 그린 모델(아래) |
| `right-side.jpg` | 영상에 찍히지 않은 오른쪽 얼굴을 고치기 전(위, 0.1.100)과 고친 뒤(아래). 왼쪽 얼굴, 뒤집은 오른쪽 얼굴의 차례로 44도와 80도를 놓았다 |
| `poses.jpg` | 서 있는 자세와 걷는 자세를 여섯 방향에서 본 모습 |
| `game.jpg` | 시험용 사본의 게임에서 찍은 모습. 왼쪽부터 늦은 오후, 한낮, 흐린 날, 뒷모습이다 |
| `ingame-face.jpg` | 왼쪽부터 사진, 게임에서 빛과 색을 고치기 전, 고친 뒤(폰의 해상도 50%), 고친 뒤(해상도 100%). 모두 한낮이다 |
| `compare-ingame.jpg` | 왼쪽부터 사진과 영상, 0.1.100의 모델, 0.1.102의 모델이다. 위부터 정면, 44도, 80도이고, 같은 각도와 크기로 놓았다. 게임은 한낮, 해상도 100%다 |
| `compare-back.jpg` | 뒷모습. 왼쪽부터 원본 사진, 0.1.101, 0.1.102다. 한낮, 해상도 100%다 |
| `compare-phone.jpg` | 폰과 같은 해상도(50%)로 찍은 지금 모습을 정면 사진, 영상의 44도와 견준 그림 |
| `versions.jpg` | 사용자가 0.1.102를 고를 때 본 그림. 왼쪽부터 원본, 12-25 저녁 보고의 판, 0.1.100, 0.1.102, 0.1.103, 0.1.104. 위부터 정면, 왼쪽 44도, 왼쪽 80도, 오른쪽 44도다. 지금 게임의 모델은 0.1.102다 |
| `work/` | 이어서 작업할 때 쓰는 중간 결과: 머리의 정점(`head.npz`), 머리카락, 색, 영상 240장의 카메라(`cam3.npz`), 시선, 떼어 낸 빛, 게임 화면에서 되먹인 색의 배율(`gain.npz`) |
| `work/body-next/` | 몸의 후보를 만들 때 쓰는 폴더. 후보의 다섯 파일(`lady-swim.glb`, `lady-swim-limb.png`, `lady-swim-turn-neck.png`, `lady-swim-turn-neck.json`, `lady-hair.png`)은 사용자가 승인하면 게임의 파일로 옮긴다. 12-31 새벽의 후보는 머리카락 끝만 고친 판이고(`lady-swim.glb`와 `lady-hair.png`, 바꾼 설정은 `hair-ends.json`, 견준 그림은 `compare-hair-ends.jpg`), 승인을 기다린다. 12-30 저녁에 사용자가 승인한 후보(76.4점)를 옮겼다("응 새 몸 넣고 사전 릴리즈로 내줘"). 0.1.223과 다른 점은 네 가지다: 어깨와 윗등의 튀어나온 굴곡을 펴고, 어깨 끝을 원본의 윤곽까지 채우고, 쇄골을 어깨가 시작되는 곳까지만 이어 좌우를 같게 하고, 쇄골 위의 가는 그늘을 칠했다. 설정은 `lady.json`에 합쳤다. 12-30 밤에는 귀, 발가락, 아래팔과 손, 팔꿈치, 어깨관절을 고친 판을 승인받아 옮겼다(견준 그림: `compare-ear-toes.jpg`, `compare-hand-ingame.jpg`, `compare-walk-hand.jpg`, `compare-joint-forward.jpg`, `compare-joint-top.jpg`, `compare-joint-3cm.jpg`). 0.1.225와 견준 그림은 `compare-shoulder-front.jpg`(원본, 0.1.223, 새 몸의 정면), `compare-shoulder-angles.jpg`(여섯 각도), `compare-views.jpg`와 `compare-views-t.jpg`(여섯 칸 비교), `compare-walk.jpg`(걷는 모습)다. 아래는 0.1.223에 넣은 후보의 기록이다. 12-30 낮에 사용자가 승인한 후보(73.8점)를 옮겼다("릴리즈 해줘"). 0.1.214와 다른 점은 다섯 가지다: 머리카락의 앞끝을 승모의 등성이 뒤로 물리고, 정면에서 옆머리와 잔머리 사이로 배경이 보이던 틈을 없애고, 머리카락에 가려 있던 윗등과 뒷목의 턱을 들이고, 어깨 아래의 머리카락을 등에 얹어 원본의 가닥으로 칠하고, 옆에서 비어 보이던 두께를 가닥으로 채웠다. 설정은 `lady.json`에 합쳤다. 견준 그림은 `compare-hair.jpg`(뒷머리), `compare-hair-side.jpg`(옆에서 본 두께)이고(여섯 칸 비교와 걷는 모습은 새 몸의 그림으로 바꿨다), 그 앞의 시험판은 `compare-front-hair.jpg`(정면의 머리카락), `compare-upper-back.jpg`(옆과 뒤 45도), `compare-hair-back-talk.jpg`(말 걸기 거리), `compare-hair-back-walk.jpg`(걷는 모습), `compare-hair-back-six-down.jpg`와 `compare-hair-back-six-t.jpg`(여섯 칸 비교)다. `compare-hair-open-*.jpg`는 그 앞의 시험판이다. 아래는 0.1.214에 넣은 후보의 기록이다. 0.1.213과 다른 점은 여섯 가지다: 어깨와 위팔의 앞뒤 두께를 깎고, 어깨관절을 1.5 cm 앞으로 옮기고, 허벅지의 가로선을 없애고, 어깨 앞과 겨드랑이의 그늘을 원본에 맞추고, 머리카락 옆 가닥의 점선을 없애고, 등의 매듭 둘레의 붉은 자국을 지웠다. 견준 그림은 `compare-rebuilt-talk.jpg`(말 걸기 거리), `compare-rebuilt-six-down.jpg`와 `compare-rebuilt-six-t.jpg`(여섯 칸 비교), `compare-knot-hair.jpg`(등의 매듭과 옆머리)다. 나머지 `compare-*.jpg`는 그 전의 후보들이다. 다시 만드는 명령은 [`pipeline/body/README.md`](../../body/README.md)의 `body_make`다. 12-30 밤에는 사용자가 "응 시험판 게임에 넣고 사전 릴리즈로 내줘"라고 해서, 아래팔을 모으고 정수리를 고친 시험판을 넣었다(비교 그림은 `compare-forearm.jpg`, `compare-crown.jpg`) |

| 잰 것 | 값 |
|---|---|
| 삼각형 | 44,675 (살 22,309, 머리카락 9,378, 잔머리 894, 옷 10,730, 속눈썹 1,364) |
| 뼈 | 116 |
| 키 | 파일 안에서는 1.68 m. 게임이 1.0238배로 키워 172 cm로 그린다 |
| 옷 입은 사진과 겹친 비율 (12-25 아침에 잰 값) | 앞 95.6%, 왼쪽 94.6%, 뒤 93.7% |

## 출처와 사용 조건

- **모양과 색:** 사용자가 제미나이로 만든 그림과 영상([`inputs/people/`](../../../inputs/people)의 `lady-*`)에서 옮겼다. 사용 조건은 [`inputs/README.md`](../../../inputs/README.md)에 있다.
- **바탕 메시:** MakeHuman의 기본 사람, CC0 1.0 ([`pipeline/templates/makehuman/README.md`](../../templates/makehuman/README.md)).
- **손의 살 (`lady-swim-limb.png`):** MakeHuman 1.1.1의 젊은 여성 살 그림에서 두 손만 옮겼다, CC0 1.0 ([`pipeline/templates/makehuman/README.md`](../../templates/makehuman/README.md)의 "손의 살 그림").
- **동작:** CMU의 모션 캡처 `82_08`(서 있기)과 `43_01`(걷기) ([`pipeline/mocap/README.md`](../../mocap/README.md)). `lady-swim.glb`는 여성의 기록을 쓴다: ACCAD Female 1의 `B03_Walk1`(걷기)과 `A04_Look`(서 있기의 느린 흔들림). 이 기록은 CC BY 3.0이라 출처를 적어야 한다: "Motion capture data by the Advanced Computing Center for the Arts and Design (ACCAD), The Ohio State University, licensed under CC BY 3.0. Modified: averaged into a symmetric loop and retargeted."
