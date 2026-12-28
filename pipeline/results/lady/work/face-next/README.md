# 다음 얼굴 후보 (2026-12-28 저녁, 54.9점)

게임에 넣을지 사용자의 판정을 기다리는 후보다. 게임과 사전 릴리즈는 이 폴더를 읽지 않는다. 승인되면 아래의 파일을 옮기고 이 폴더를 지운다.

| 파일 | 승인되면 옮길 자리 |
|---|---|
| `lady-swim.glb`, `lady-swim-limb.png`, `lady-swim-turn-neck.png`, `lady-skin.png`, `lady-turn-skin.png` | `pipeline/results/lady/`의 같은 이름 |
| `look.json` | 달라진 값만 `pipeline/results/lady/lady-day.json`과 `pipeline/characters/lady.json`에 |
| `skin.gdshader.patch` | `game/godot/shaders/skin.gdshader`에 적용(눈에 맺힌 빛 `lamp`, 눈동자의 높이 `eye_up`) |
| `lady.json` | 이 후보를 만든 설정. 새로 생긴 항목만 `pipeline/body/lady.json`에. `face_score`, `head_reuse.lobe`, `neck_turn.on`은 저장소의 값을 지킨다 |

- 0.1.172(53.2점)와 다른 점: 머리선, 관자놀이와 귀, 눈동자의 그림과 높이, 윗눈꺼풀, 눈에 맺힌 빛, 얼굴과 목의 살결, 깜박일 때 따라 내려오는 눈꺼풀, 입가와 콧구멍과 쇄골에 남아 있던 주황색 조각, 목의 보랏빛, 골반을 지나는 끈. 까닭과 잰 값은 [`wiki/world/lady.md`](../../../../../wiki/world/lady.md)에 있다.
- `lady-skin.png`는 여러 스크립트를 차례로 돌려 만들었고(`hairpaint.py`, `eyepaint.py`, `photopaint.py`, `eyeball.py`, `neckgrain.py`, `skinpatch.py` 등), 아직 명령 하나로 다시 만들 수 없다. 그래서 결과를 그대로 보관한다.
- 텍스처의 출처는 영주의 아내의 다른 텍스처와 같다([`../../README.md`](../../README.md)).
- 낮 옷 모델(`lady-day.glb`)에 이 후보의 살 텍스처와 빛을 입혀 한낮의 네 각도(정면, 양쪽 40도, 왼쪽 옆)에서 찍어 보았고, 깨지는 곳은 없었다(12-28).
