# 주인공의 결과

[`pipeline/README.md`](../../README.md)의 "주인공: 사진에 맞춘 형태와 텍스처, 뼈대와 동작"에서 쓰는 그림과 모델이다. 모두 이 repo의 스크립트로 만들었다.

## 출처와 사용 조건

`hero.glb`와 `hero-8k.glb`에는 다음이 들어 있다.

| 들어 있는 것 | 출처 | 사용 조건 |
|---|---|---|
| 형태와 텍스처의 바탕인 입력 그림 | 사용자가 제미나이로 만들어서 넣은 주인공의 그림 ([`inputs/README.md`](../../../inputs/README.md)) | 공개해도 된다(사용자가 정함). 이 그림으로 만든 모델에도 같은 조건을 따른다. |
| 머리의 바탕 메시 | MakeHuman의 기본 메시 ([`templates/makehuman/README.md`](../../templates/makehuman/README.md)) | CC0 1.0 Universal |
| 동작 | CMU Graphics Lab Motion Capture Database (Bruce Hahne의 BVH 변환, [`mocap/README.md`](../../mocap/README.md)) | 연구와 상업적 제품에 모두 쓸 수 있다. 감사의 글을 함께 적기를 권한다: "The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217." |

## 파일

| 파일 | 내용 |
|---|---|
| `hero.glb` | 원래 모델. 삼각형 94,370, 텍스처 2048, 뼈 60개, 동작 3개, 눈 깜빡임(morph target) |
| `hero-8k.glb` | 줄인 모델. 삼각형 8,000, 색 텍스처와 노멀 맵 2048, 깜빡임 없음 |
| `scores.json` | 윤곽과 색의 점수, A 자세의 사진과 견준 상체의 윤곽, 동작마다 고른 프레임과 빠르기와 발의 미끄러짐, 어깨의 높이(둘째 작업)와 목과 팔과 묶은 머리의 값(셋째 작업, `neck_arm_ponytail`), 두 팔과 두 다리의 좌우 차이(넷째 작업, `arm_symmetry`), 걷기에서 팔을 앞과 뒤로 보내는 거리와 같은 폭으로 흔드는 사람들의 분포(다섯째 작업, `arm_back_swing`), 가슴의 골과 몸통의 폭과 걸음새의 전후(PR #10 뒤의 작업, `chest_shoulder_gait`), 발목 위의 꺾임과 왼다리의 앞뒤 두께(다리의 옆선 작업, `ankle`), 발을 사진에 맞춘 값과 발끝 각도와 걷기의 발꿈치 높이(발 작업, `feet`) |
| `motion-eval.json` | 동작의 지표(자세, 관절의 각도, 어깨의 높이, 걸음, 튐, 파고듦)를 모델과 원본 모션 캡처에서 잰 값과 범위를 벗어난 지표 ([`motion_eval.py`](../../humanoid/motion_eval.py)) |
| `deform-eval.json` | 동작마다 선형 스키닝이 접은 면의 넓이(cm²)를 어깨, 엉덩이, 그 밖으로 나눈 값 ([`deform_eval.py`](../../humanoid/deform_eval.py)) |
| `shoulder-eval.json` | 서 있기의 어깨선과 어깨의 바깥 윤곽을 팔을 내린 앞모습 사진과 견준 값(cm) ([`shoulder_eval.py`](../../humanoid/shoulder_eval.py)) |
| `pec-eval.json` | 쉬는 자세에서 대흉근 아래 경계의 골 깊이(mm)와 기울기의 꺾임(도)을 가슴의 가운데에서 5~13 cm 떨어진 곳마다 잰 값 ([`pec_eval.py`](../../humanoid/pec_eval.py)) |
| `photo-vs-model.jpg` | 입력 그림, 모델, 겹친 그림 |
| `tunic/` | 첫 옷인 튜닉의 그림과 값 ([`tunic/README.md`](tunic/README.md)) |
| `belt/` | 튜닉 위에 두른 허리띠의 그림과 값 ([`belt/README.md`](belt/README.md)) |
| `head-before-after.jpg`, `head-clay-before-after.jpg` | 머리. 윗줄이 PR #8의 결과, 아랫줄이 이번 결과 |
| `body-side-before-after.jpg` | 몸 전체의 왼쪽 옆모습을 사진과 겹친 그림. 윗줄이 이 PR의 첫 결과, 아랫줄이 이번 결과 |
| `feet-before-after.jpg` | 왼발을 사진과 겹친 그림. 위의 두 줄이 첫 결과, 아래의 두 줄이 이번 결과 |
| `fingers-before-after.jpg` | 손가락을 사진과 겹친 그림. 윗줄이 첫 결과, 아랫줄이 이번 결과 |
| `shin-line-before-after.jpg` | 정강이의 옅은 줄. 왼쪽이 고치기 전, 오른쪽이 고친 뒤 |
| `body.jpg`, `body-clay.jpg` | 쉬는 자세(A 자세)의 몸 |
| `crown-before-after.jpg`, `nape-before-after.jpg`, `hand-before-after.jpg` | 정수리, 목덜미, 손등. 윗줄이 고치기 전, 아랫줄이 고친 뒤 |
| `arm-before-after.jpg`, `hand-walk-before-after.jpg` | 쉬는 자세의 팔과 걷기 중의 왼손. 윗줄이 팔을 내린 옆모습의 그림을 입히고 손가락을 모으기 전, 아랫줄이 그 뒤 |
| `run-front-before-after.jpg` | 앞에서 본 뛰기. 윗줄이 처음의 모션 캡처(35_17, 다리가 엇갈린다), 아랫줄이 바꾼 모션 캡처(35_25) |
| `ponytail-side-before-after.jpg` | 옆모습의 머리를 사진과 겹친 그림. 윗줄이 묶은 머리의 아래쪽을 채우기 전, 아랫줄이 채운 뒤 |
| `ponytail-stain-before-after.jpg` | 묶은 머리의 얼룩. 왼쪽이 고치기 전, 오른쪽이 고친 뒤 |
| `idle-before-after.jpg` | 서 있기. 윗줄이 처음에 고른 구간, 아랫줄이 이번 구간 |
| `idle-feet-before-after.jpg`, `feet-run-before-after.jpg` | 서 있기와 뛰기의 발. 윗줄이 발 고정을 고치기 전, 아랫줄이 고친 뒤. 뛰기는 두 줄 모두 처음의 모션 캡처(35_17)다 |
| `walk-left-heel-before-after.jpg` | 땅에 고정한 카메라로 옆에서 본 걷기의 왼발(0~8번째 프레임). 윗줄이 발가락과 발의 기울기를 맞추기 전(발꿈치가 뜬다), 아랫줄이 맞춘 뒤 |
| `toe-off-before-after.jpg` | 발을 차고 나갈 때. 첫째와 둘째 줄이 걷기의 오른발(24~31번째 프레임)의 전후, 셋째와 넷째 줄이 뛰기의 왼발(0~6번째 프레임)의 전후 |
| `shoulder-a-photo-before-after.jpg` | A 자세의 앞모습 사진에 모델을 겹친 그림. 빨강은 사진에만 있는 곳, 파랑은 모델에만 있는 곳. 윗줄이 승모근을 높이고 삼각근을 늦추기 전, 아랫줄이 그 뒤 |
| `a-pose-photo-vs-model.jpg` | A 자세의 앞과 뒤의 사진(왼쪽)과 같은 자세로 빛 없이 구운 모델(오른쪽) |
| `shoulder-idle-before-after.jpg` | 서 있기의 30번째 프레임의 어깨(앞, 30도, 옆). 첫째와 둘째 줄이 텍스처를 입힌 모델의 전후, 셋째와 넷째 줄이 회색 모델의 전후 |
| `nails-before-after.jpg` | 쉬는 자세의 왼손을 세 방향에서 본 그림. 윗줄이 손톱을 칠하기 전, 아랫줄이 칠한 뒤 |
| `breath-before-after.jpg` | 서 있기의 43번째 프레임(들숨이 가장 깊은 때). 윗줄이 숨을 넣기 전, 가운데 줄이 넣은 뒤, 아랫줄이 둘의 차이를 네 배로 밝힌 것 |
| `pose-idle-before-after.jpg`, `pose-walk-before-after.jpg`, `pose-run-before-after.jpg` | 서 있기, 걷기, 뛰기를 고르게 나눈 프레임. 위의 두 줄이 PR #9의 결과, 아래의 두 줄이 PR #9 뒤의 첫째 작업의 결과이고, 각 두 줄은 앞에서 20도 돌린 방향과 왼쪽 옆이다 |
| `pose-run-front-before-after.jpg` | 앞에서 본 뛰기. 윗줄이 PR #9, 아랫줄이 첫째 작업의 결과 |
| `pec-rest-before-after.jpg` | 쉬는 자세(A 자세)의 대흉근과 겨드랑이(회색, 면을 각지게 굽힘; 35도와 70도). 윗줄이 PR #9, 아랫줄이 첫째 작업의 결과 |
| `shoulder-run-before-after.jpg` | 뛰기의 7번째와 17번째 프레임의 어깨(회색; 앞, 왼쪽 옆, 뒤). 프레임마다 윗줄이 위팔의 비틀림 뼈와 대흉근의 가중치를 고치기 전, 아랫줄이 고친 뒤 |
| `shoulder-photo-before-after.jpg` | 서 있기의 40번째 프레임의 어깨를 눈높이에서 본 그림. 왼쪽부터 팔을 내린 앞모습 사진, PR #9(첫째 작업 뒤), 둘째 작업의 결과. 윗줄은 앞, 아랫줄은 35도 돌린 방향 |
| `shoulder-line-before-after.jpg` | 팔을 내린 앞모습 사진에 서 있기의 윤곽(100번째 프레임)을 겹친 그림. 빨강은 사진에만, 파랑은 모델에만 있는 곳. 왼쪽이 PR #9(첫째 작업 뒤), 오른쪽이 둘째 작업의 결과 |
| `shoulder-walk-run-before-after.jpg` | 걷기의 10번째 프레임과 뛰기의 8번째 프레임의 어깨(앞, 40도, 왼쪽 옆). 위에서 아래로 걷기의 PR #9와 둘째 작업, 뛰기의 PR #9와 둘째 작업 |
| `neck-before-after.jpg` | 서 있기의 40번째 프레임을 눈높이에서 본 그림. 왼쪽부터 팔을 내린 사진, 둘째 작업의 결과, 셋째 작업의 결과. 윗줄은 앞(`hero-body.png`), 아랫줄은 왼쪽 옆(`hero-body-a-left.png`) |
| `nape-trap-before-after.jpg` | 목의 밑동 뒤와 묶은 머리를 가까이 본 그림. 왼쪽부터 팔을 내린 옆모습 사진, 둘째 작업, 셋째 작업. 윗줄은 서 있기의 옆, 가운데 줄은 뛰기의 8번째 프레임의 옆, 아랫줄은 같은 프레임을 뒤에서 45도 돌린 방향 |
| `walk-arm-before-after.jpg` | 걷기를 고르게 나눈 프레임의 팔. 위에서 아래로 둘째 작업의 앞, 셋째 작업의 앞, 둘째 작업의 옆, 셋째 작업의 옆 |
| `ponytail-before-after.jpg` | 걷기의 10번째, 뛰기의 8번째와 16번째 프레임의 묶은 머리(왼쪽 옆). 윗줄이 둘째 작업, 아랫줄이 셋째 작업 |
| `ponytail-lift.jpg` | 묶은 머리를 드는 각도(`motion.ponytail.lift_deg`)를 견준 그림. 왼쪽부터 T 자세의 옆모습 사진, 6도, 9도, 12도(지금). 윗줄은 서 있기의 40번째 프레임, 아랫줄은 걷기의 10번째 프레임 |
| `arm-swing-symmetry.png` | 두 손이 골반보다 앞에 있는 거리를 한 바퀴에 걸쳐 그린 그래프. 오른손은 반 주기 밀어서 겹쳤다. 위가 걷기, 아래가 뛰기이고, 왼쪽이 넷째 작업의 전, 오른쪽이 뒤 |
| `walk-lr-before-after.jpg` | 걷기를 고르게 나눈 여덟 프레임. 왼팔은 왼쪽 옆에서, 오른팔은 오른쪽 옆에서 반 주기 뒤의 프레임을 그려 좌우를 뒤집었다. 위의 두 줄이 넷째 작업의 전, 아래의 두 줄이 뒤 |
| `arm-back-swing.png` | 걷기에서 팔을 뒤로 보내는 거리. 회색은 CMU 모션 캡처에서 22명이 걸은 기록 26개의 52팔(팔 길이를 49 cm로 맞춤), 주황은 다섯째 작업의 전, 파랑은 뒤다. 왼쪽은 옆에서 본 팔의 앞끝과 뒤끝, 오른쪽은 손목이 흔들린 전체 폭과 어깨관절보다 뒤로 간 거리 |
| `walk-arm-back-before-after.jpg` | 걷기에서 팔이 가장 앞에 올 때(옆), 가장 뒤로 갈 때(옆, 뒤쪽 비스듬히). 윗줄이 다섯째 작업의 전, 아랫줄이 뒤 |
| `chest-line-before-after.jpg` | 쉬는 자세의 가슴(회색; 앞, 35도). 윗줄이 PR #10 뒤의 작업의 전, 아랫줄이 뒤 |
| `torso-game-before-after.jpg` | 게임 화면(Godot, Vulkan)에서 본 서 있기의 상체. 왼쪽부터 앞의 전, 앞의 뒤, 뒤의 전, 뒤의 뒤 |
| `gait-walk-before-after.jpg`, `gait-run-before-after.jpg` | 걷기와 뛰기를 고르게 나눈 여섯 프레임(회색). 위의 두 줄이 PR #10 뒤의 작업의 전, 아래의 두 줄이 뒤이고, 각 두 줄은 앞과 왼쪽 옆이다 |
| `game-walk-run-before-after.jpg` | 게임 화면에서 본 걷기(윗줄)와 뛰기(아랫줄)의 한 프레임. 왼쪽이 전, 오른쪽이 뒤 |
| `fold-run-before-after.jpg` | 뛰기의 19번째 프레임(어깨의 접힌 넓이가 가장 큰 때)에 접힌 면을 빨갛게 칠한 그림(앞, 60도, 120도, 뒤). 윗줄이 전, 아랫줄이 뒤 |
| `shoulder-width-game.jpg` | 게임 화면에서 본 서 있기의 상체. 어깨를 넓힌 거리 0 cm(main), 2.5 cm, 4 cm(PR #11의 첫 판)를 나란히 놓았다 |
| `shoulder-width-photo.jpg` | 서 있기의 앞모습 윤곽을 팔을 내린 사진(`hero-body.png`)에 겹친 그림. 0, 2.5, 4 cm. 빨강은 사진에만, 파랑은 모델에만 있는 곳 |
| `skeleton-a-pose.jpg` | 쉬는 자세(A 자세)의 몸에 겹친 뼈대(앞, 왼쪽 옆). 빨강은 목뼈와 머리, 보라는 빗장뼈, 주황은 등뼈 |
| `neck-motion-before-after.jpg` | 옆에서 본 목. 윗줄이 PR #11의 첫 판, 아랫줄이 목의 가중치를 고친 뒤이고, 왼쪽부터 서 있기, 걷기의 7번째, 뛰기의 5번째 프레임. 가로선은 쉬는 자세의 C1, 턱 끝, C7, 목의 오목한 곳, 높이 1.50 m |
| `neck-fold-before-after.jpg` | 목의 밑동 앞에 접힌 면을 빨갛게 칠한 그림(걷기의 9번째, 뛰기의 7번째와 10번째 프레임). 위에서부터 가중치를 고치기 전(2.5 cm), 범위를 좁게 잡은 시험, 지금 |
| `chest-neck-before-after.jpg` | 텍스처를 입혀 가까이 그린 가슴과 목(앞, 35도). 왼쪽 두 칸이 PR #11의 첫 판(4 cm), 오른쪽 두 칸이 지금이고, 위에서부터 서 있기, 걷기, 뛰기 |
| `leg-photo-before-after.jpg` | 쉬는 자세의 왼다리 윤곽(빨강)을 왼쪽 옆모습 사진에 겹친 그림. 초록 점은 사진에서 찾은 카메라에 가까운 왼다리의 앞선이다. 왼쪽이 다리의 옆선 작업의 전, 오른쪽이 뒤 |
| `leg-side-before-after.jpg` | 옆에서 본 왼다리(회색; 서 있기, 걷기의 10·18번째, 뛰기의 5·12번째 프레임). 윗줄이 다리의 옆선 작업의 전, 아랫줄이 뒤 |
| `foot-photo-before-after.jpg` | 쉬는 자세의 왼발 윤곽(빨강)을 사진에 겹친 그림. 초록 점은 사진에서 찾은 가까운 왼발의 윤곽이다. 왼쪽부터 앞, 왼쪽 옆이고, 윗줄이 발 작업의 전, 아랫줄이 뒤 |
| `foot-clay-before-after.jpg` | 쉬는 자세의 발(회색; 앞, 35도, 옆, 위). 윗줄이 발 작업의 전, 아랫줄이 뒤 |
| `foot-toe-out.png` | 디딘 발의 발끝이 바깥으로 벌어진 각도. 회색은 CMU 모션 캡처의 사람들(걷기 27명의 발 61개, 뛰기 8명의 발 18개), 띠는 가운데 절반, 주황은 발 작업의 전, 파랑은 뒤 |
| `idle.jpg`, `walk.jpg`, `run.jpg`, `ponytail-run.jpg`, `blink.jpg` | 동작을 고르게 나눈 프레임의 띠. 걷기와 뛰기는 위에서부터 앞, 왼쪽 옆, 오른쪽 옆이다(넷째 작업부터) |
| `idle.gif`, `walk.gif`, `run.gif`, `blink.gif` | 동작의 움직이는 그림 (크기를 줄였다). 걷기와 뛰기는 왼쪽부터 앞, 왼쪽 옆, 오른쪽 옆이다(넷째 작업부터) |
| `lod-90k-vs-8k.jpg` | 원래 모델(윗줄)과 줄인 모델(아랫줄) |

PR #9 뒤의 첫째 작업(뼈대와 동작)에서 다시 만든 것은 두 GLB, `scores.json`의 동작, `motion-eval.json`, `deform-eval.json`, `pose-*-before-after.jpg`, `shoulder-run-before-after.jpg`, `pec-rest-before-after.jpg`, 그리고 동작의 띠와 GIF(`idle`, `walk`, `run`, `ponytail-run`, `blink`)다. 나머지 그림은 그 전의 것이다. 형태와 텍스처는 바뀌지 않았다. 쉬는 자세(A 자세)는 T 자세의 모델을 뼈대로 구운 것이라, 대흉근 둘레의 가중치가 바뀌면서 대흉근의 바깥 끝과 겨드랑이, 삼각근의 앞쪽(높이 1.34~1.58 m)이 최대 1.5 cm 달라졌다(꼭짓점 47,171개 가운데 2,986개가 1 mm보다 많이 움직였다). 몸의 윤곽은 그대로다. 그래서 쉬는 자세를 보여 주는 그 전의 그림(`body.jpg`, `body-clay.jpg`, `arm-before-after.jpg`, `a-pose-photo-vs-model.jpg`, `shoulder-a-photo-before-after.jpg`, `lod-90k-vs-8k.jpg`)은 그 둘레가 지금과 조금 다르다. 바뀐 곳은 `pec-rest-before-after.jpg`에 있다.

둘째 작업(어깨의 높이)에서 다시 만든 것은 두 GLB, `scores.json`의 `shoulder`와 숨쉬기, `motion-eval.json`, `deform-eval.json`, `shoulder-eval.json`, `shoulder-photo-before-after.jpg`, `shoulder-line-before-after.jpg`, `shoulder-walk-run-before-after.jpg`, 그리고 동작의 띠와 GIF다. 동작만 바뀌었고 쉬는 자세의 메시는 그대로다. 첫째 작업의 전후 그림(`pose-*-before-after.jpg`, `shoulder-run-before-after.jpg`)은 그때 만든 것이라, 그 그림에서 첫째 작업의 결과는 어깨가 지금보다 3 cm쯤 높다.

셋째 작업(목과 승모근, 걷기의 팔, 묶은 머리)에서 다시 만든 것은 두 GLB, `scores.json`의 `shape_and_texture`와 `neck_arm_ponytail`, `motion-eval.json`, `deform-eval.json`, `shoulder-eval.json`, `neck-before-after.jpg`, `nape-trap-before-after.jpg`, `walk-arm-before-after.jpg`, `ponytail-before-after.jpg`, `ponytail-lift.jpg`, 그리고 동작의 띠와 GIF다. 이번에는 형태도 바꿨다. 목 바로 밑의 등 위쪽(높이 1.50~1.63 m, 가운데에서 좌우로 약 10 cm)을 최대 1.5 cm 앞으로 깎았고, 묶은 머리의 끝을 0.1~0.5 cm 뒤로 뺐다. 그래서 쉬는 자세나 뒷모습을 보여 주는 그 전의 그림(`body.jpg`, `body-clay.jpg`, `photo-vs-model.jpg`, `body-side-before-after.jpg`, `nape-before-after.jpg`, `ponytail-side-before-after.jpg`, `lod-90k-vs-8k.jpg` 등)은 그 둘레가 지금과 조금 다르다. 둘째 작업의 전후 그림(`shoulder-*-before-after.jpg`)에서 둘째 작업의 결과는 지금보다 고개를 더 숙이고 있다.

넷째 작업(두 팔의 박자와 폭, 좌우 맞추기)에서 다시 만든 것은 두 GLB, `scores.json`의 `motion`과 `arm_symmetry`, `motion-eval.json`, `deform-eval.json`, `shoulder-eval.json`, `arm-swing-symmetry.png`, `walk-lr-before-after.jpg`, 그리고 동작의 띠와 GIF다. 형태와 텍스처는 바뀌지 않았다. 걷기와 뛰기의 좌우를 맞춰서 다리의 움직임도 조금 바뀌었으므로, 걷기와 뛰기를 보여 주는 그 전의 그림(`pose-*-before-after.jpg`, `toe-off-before-after.jpg`, `walk-left-heel-before-after.jpg`, `walk-arm-before-after.jpg`, `ponytail-before-after.jpg` 등)의 "이번"은 지금과 조금 다르다.

다섯째 작업(팔을 뒤로 보내는 거리)에서 다시 만든 것은 두 GLB, `scores.json`의 `arm_back_swing`, `motion-eval.json`, `deform-eval.json`, `arm-back-swing.png`, `walk-arm-back-before-after.jpg`, 그리고 걷기와 뛰기의 띠와 GIF(`walk`, `run`, `ponytail-run`)다. 형태와 텍스처, 서 있기는 바뀌지 않았다. 걷기의 팔이 바뀌었으므로, 걷기의 팔을 보여 주는 그 전의 그림(`walk-arm-before-after.jpg`, `walk-lr-before-after.jpg`, `arm-swing-symmetry.png`, `pose-walk-before-after.jpg` 등)의 "이번"은 팔이 지금보다 앞쪽에서 흔들린다. 뛰기는 손이 엉덩이를 뚫지 않게 팔을 조금 더 벌렸을 뿐이다.

PR #10 뒤의 작업(가슴의 가로줄, 어깨의 폭, 전사의 걸음새)에서 다시 만든 것은 두 GLB, `scores.json`의 `shape_and_texture`와 `motion`과 `chest_shoulder_gait`, `motion-eval.json`, `deform-eval.json`, `shoulder-eval.json`, `pec-eval.json`, 이 작업의 전후 그림 여섯 개, 그리고 서 있기와 걷기와 뛰기의 띠와 GIF다. 형태(대흉근의 아래 경계)와 뼈대(어깨띠의 폭)를 바꿨으므로, 쉬는 자세나 동작을 보여 주는 그 전의 그림은 모두 가슴과 어깨가 지금과 다르다. 특히 서 있기에서 어깨 폭(높이 1.48 m)이 51.6 cm에서 56.9 cm가 되었고, 그 전의 그림의 "이번"은 어깨가 지금보다 좁다. `ponytail-run.jpg`와 `blink.jpg`는 다시 굽지 않았다.

PR #11에 더한 작업(어깨 2.5 cm, 목의 가중치)에서 다시 만든 것은 두 GLB, `scores.json`의 `chest_shoulder_gait`와 `neck_weights`, `motion-eval.json`, `deform-eval.json`, `shoulder-eval.json`, `pec-eval.json`, 위의 새 그림 여섯 개, 그리고 서 있기와 걷기와 뛰기의 띠와 GIF다. 어깨를 4 cm에서 2.5 cm로 줄였으므로, PR #10 뒤의 작업의 전후 그림(`chest-line-before-after.jpg`, `torso-game-before-after.jpg`, `gait-*-before-after.jpg`, `game-walk-run-before-after.jpg`, `fold-run-before-after.jpg`)에서 "뒤"는 어깨가 지금보다 한쪽에 1.5 cm 넓다. `ponytail-run.jpg`와 `blink.jpg`는 다시 굽지 않았다.

다리의 옆선 작업(PR #13, 발목 위의 꺾임과 넓적다리)에서 다시 만든 것은 두 GLB, `scores.json`의 `shape_and_texture`와 `motion`과 `ankle`, `motion-eval.json`, `deform-eval.json`, `leg-photo-before-after.jpg`, `leg-side-before-after.jpg`, 그리고 걷기와 뛰기의 띠와 GIF(`walk`, `run`)다. 정강이와 무릎, 넓적다리의 앞선을 1.5~5.5 cm 뒤로 옮기고 종아리를 얇게 했으므로, 다리를 보여 주는 그 전의 그림(`body.jpg`, `body-clay.jpg`, `photo-vs-model.jpg`, `body-side-before-after.jpg`, `feet-before-after.jpg`, `pose-*-before-after.jpg`, `gait-*-before-after.jpg`, `idle.jpg`, `idle.gif` 등)은 다리가 지금보다 두껍고 발이 2.6 cm 앞에 있다.

발 작업(PR #13, 발의 모양과 발끝 각도)에서 다시 만든 것은 두 GLB, `scores.json`의 `shape_and_texture`와 `motion`과 `feet`, `motion-eval.json`, `deform-eval.json`, `foot-photo-before-after.jpg`, `foot-clay-before-after.jpg`, `foot-toe-out.png`, 그리고 걷기와 뛰기의 띠와 GIF(`walk`, `run`)다. 발을 3.7 cm 짧게 하고 발꿈치를 뒤로, 발끝을 낮고 좁게 다시 만들었고, 쉬는 자세의 발끝 각도를 23도에서 10도로, 디딘 발의 각도를 걷기 5도와 뛰기 3도로 모았다. 그래서 발을 보여 주는 그 전의 그림(`feet-before-after.jpg`, `idle-feet-before-after.jpg`, `feet-run-before-after.jpg`, `walk-left-heel-before-after.jpg`, `toe-off-before-after.jpg`, `leg-side-before-after.jpg`, `idle.jpg`, `idle.gif` 등)은 발이 지금보다 길고 바깥으로 벌어져 있다.

신발 가죽 작업(PR #13, 무광의 길든 가죽)에서는 신발의 텍스처만 바꾸었다. 다시 만든 것은 [`outfit`](outfit)의 두 GLB와 `photo-vs-model.jpg`, [`legwear`](legwear)의 `photo-vs-model.jpg`, [`shoes`](shoes)의 `photo-vs-model.jpg`와 `closeup.jpg`, 그리고 새 그림 `shoes/leather-before-after.jpg`와 `shoes/game-leather-before-after.jpg`다. 맨몸의 GLB와 동작, 평가 값은 그대로다.
