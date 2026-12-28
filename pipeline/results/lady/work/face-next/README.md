# 다음 얼굴 후보 (2026-12-29 새벽, 57.2점)

게임에 넣을지 사용자의 판정을 기다리는 후보다. 게임과 사전 릴리즈는 이 폴더를 읽지 않는다. 승인되면 아래의 파일을 옮기고 이 폴더를 지운다.

| 파일 | 승인되면 옮길 자리 |
|---|---|
| `lady-skin.png`, `lady-swim-turn-neck.png`, `lady-turn-skin.png`, `lady-turn-hair.png` | `pipeline/results/lady/`의 같은 이름 |
| 속눈썹을 다시 만든 모델 | 파일은 두지 않았다. `python3 pipeline/body/lashes.py pipeline/body/lady.json pipeline/results/lady/<모델>.glb pipeline/results/lady/<모델>.glb`를 `lady-swim.glb`와 `lady-day.glb`에 한 번씩 돌린다(설정을 먼저 합친다. 돌릴 때마다 같은 파일이 나온다) |
| `settings.json` | 이 후보를 만든 설정에서 달라진 항목만 적었다. `pipeline/body/lady.json`의 같은 묶음에 합친다 |
| `settings.json`의 `look`: 속눈썹의 색과 진하기(`lash`), 빛 지도의 한도(`turn_at`의 셋째 값 1 → 2) | `pipeline/results/lady/lady-day.json`과 `pipeline/characters/lady.json`의 `look`. 빛 지도와 한도는 반드시 함께 바꾼다. 하나만 바꾸면 얼굴의 명암이 틀어진다 |
| `lidline.json` | `lids.py`가 쓰는 눈꺼풀 가장자리의 자리. `pipeline/results/lady/work/`에 둔다 |

- 몸과 게임의 코드는 0.1.181과 같다. 모델은 속눈썹 메시만 다르고, 살 텍스처와 세 빛 지도가 다르다.
- 점수는 57.2점이다. main은 46.4점, 0.1.181은 54.9점이고, 재는 오차는 1~2점이다. 속눈썹을 다시 만들기 전의 판은 57.9점과 58.0점이었다. 오차 안의 차이이고, 채점에는 속눈썹의 항목이 없다.
- 0.1.181과 다른 점(까닭과 잰 값은 [`wiki/world/lady.md`](../../../../../wiki/world/lady.md)에 있다):
  - 눈: 윗눈꺼풀에 눌어붙은 속눈썹 띠, 쌍꺼풀의 선, 흰자의 윗그늘과 분홍 기, 동공의 크기, 눈동자의 테두리, 아래 속눈썹.
  - 눈썹: 털을 원본에서 통째로 옮겼고, 눈썹 밑의 빗금과 꼬리 둘레의 얼룩을 지웠다.
  - 코와 입: 콧구멍의 색과 가장자리, 콧구멍 사이의 흰 조각, 콧방울 옆의 골, 코끝과 입술의 윤기, 두 입꼬리.
  - 빛: 턱 밑과 귀 밑의 톱니, 옆에서 볼 때 이마와 눈썹 머리와 콧등의 앞쪽이 검게 눌리던 것.
  - 살: 볼의 모공, 오른쪽 턱 뒤에 삼각형 모양으로 남은 옛 조각, 오른쪽 볼의 흰 점. 살결의 세기를 자리마다 정면 사진에 맞췄다. 오른쪽 볼의 빛 지도에 번져 있던 영상의 점을 지웠다.
  - 속눈썹: 길이를 4 mm에서 10 mm로 늘리고 위로 휘게 했다. 눈꺼풀을 따라가던 굵은 검은 띠는 가늘게 했다.
  - 귀: 정면에서 빛을 등진 오른쪽 귀가 원본보다 두 배쯤 밝던 것.
- 만든 차례: `anglepaint.py`의 `wing`부터 `iris`까지(`corner`는 두 번) → `brow` → `white` → `brow_tone` → `evenpaint.py` → `lower` → `skinpatch.py`의 `jaw`, `nose_end` → `under_nose`. 빛 지도는 `neckedge.py`(목)와 `--jaw`, `--face`를 새로 찍은 그림으로 두세 번씩 돌렸다. 차례마다 바로 앞의 결과를 찍은 그림을 넣는다. 그 뒤에 `grainlevel.py`(두 번) → `turnrange.py`(얼굴과 머리카락의 지도, 1 → 2) → `neckedge.py --face` → `eartone.py` → `turnspots.py` → `lashes.py`를 돌렸다.
- 확인한 것(12-29 새벽): 한낮의 아홉 각도, 저녁과 집 안의 세 각도, 반쯤 감은 눈과 감은 눈, 낮 옷 모델의 한낮. 새로 깨진 곳은 없었다. 낮 옷 모델은 목의 메시가 달라서 60도에서 턱선에 옅은 밝은 선이 보인다.
- `lady-skin.png`는 여러 스크립트를 차례로 돌려 만들었고, 아직 명령 하나로 다시 만들 수 없다. 코 둘레의 맞춤(`nose` 차례)은 결과를 조금 부드럽게 한 뒤에 얹었는데, 그 단계는 스크립트에 없다. 그래서 결과를 그대로 보관한다.
- 텍스처의 출처는 영주의 아내의 다른 텍스처와 같다([`../../README.md`](../../README.md)).
