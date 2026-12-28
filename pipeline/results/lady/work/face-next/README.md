# 0.1.183 다음의 얼굴 후보 (2026-12-29 아침)

사용자의 승인을 기다리는 후보다. 게임과 사전 릴리즈는 이 폴더를 읽지 않는다. 승인되면 아래의 파일을 옮기고 이 폴더를 지운다.

## 0.1.183과 다른 것

- **머리카락의 명암:** 정면에서 화면 왼쪽의 머리카락이 원본보다 40%쯤 밝던 것을 맞췄다.
- **눈머리:** 하얗게 뭉쳐 보이던 눈의 안쪽 구석을 원본의 분홍빛 눈물언덕으로 바꿨다.
- **눈에 맺힌 빛과 흰자의 가장자리:** 맺힌 빛의 세기를 낮추고, 흰자 가장자리의 그늘을 원본에 맞췄다.
- **60도의 이마와 관자놀이:** 빛 지도의 두 층 사이에 있는 각도라서 원본보다 어둡던 것을 밝혔다. 정면과 코는 건드리지 않았다.
- **저녁과 집 안의 콧등:** 콧등과 볼에 보이는 붉은 띠가 없어진다. 살이 해와 하늘을 비추는 정도가 원본보다 세서 생기는 띠다. **이것만 게임의 코드(셰이더 두 줄)를 고쳐야 한다.**

점수는 58.9점이다(0.1.183은 57.6점, main은 46.4점). 재는 오차는 1~2점이라 점수만으로는 0.1.183보다 낫다고 할 수 없다.

## 넣는 법

| 파일 | 코드를 고칠 때 | 코드를 고치지 않을 때 |
|---|---|---|
| `lady-skin.png`, `lady-turn-hair.png` | `pipeline/results/lady/`의 같은 이름에 옮긴다 | 같다 |
| `lady-turn-skin.png`, `lady-swim-turn-neck.png` | 옮긴다 | 옮기지 않는다. 대신 `no-code/lady-turn-skin.png`를 옮긴다 |
| `skin.patch` | `git apply`로 `game/godot/shaders/skin.gdshader`에 넣는다. 기본값이 1이라 다른 인물은 그대로다 | 넣지 않는다 |
| `settings.json`의 `look` | `pipeline/results/lady/lady-day.json`과 `pipeline/characters/lady.json`의 `look`에 합친다 | `gloss`를 빼고 합친다 |

- 모델(`lady-swim.glb`)과 몸의 텍스처는 게임에 넣은 판과 같다.
- 만든 차례: `cornerpaint.py`(눈머리) → `hairlight.py` → `relight.py`와 `relight.py --hair` → `faceturn.py between`. 윤기를 낮춘 판의 지도에는 같은 변화만큼 더했다.
- 확인한 것: 한낮의 아홉 각도, 저녁과 집 안의 네 각도, 반쯤 감은 눈, 낮 옷 모델의 한낮. 새로 깨진 곳은 없었다.
- 셰이더를 넣을 때에는 [`wiki/game/render-techniques.md`](../../../../../wiki/game/render-techniques.md)도 함께 고친다.
