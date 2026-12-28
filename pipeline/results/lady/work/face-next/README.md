# 윤기를 낮추는 얼굴 후보 (2026-12-29 아침)

게임의 셰이더를 고쳐야 해서 사용자의 승인을 기다리는 후보다. 게임과 사전 릴리즈는 이 폴더를 읽지 않는다. 승인되면 아래의 파일을 옮기고 이 폴더를 지운다.

- **무엇이 달라지나:** 저녁과 집 안의 빛에서 콧등과 볼에 보이는 붉은 띠가 없어진다. 살이 해와 하늘을 비추는 정도가 원본보다 세서 생기는 띠다. 한낮의 모습은 거의 같게 맞췄다.

| 파일 | 승인되면 할 일 |
|---|---|
| `skin.patch` | `git apply`로 `game/godot/shaders/skin.gdshader`에 넣는다. 값 하나(`gloss`)와 곱하는 줄 하나다. 기본값이 1이라 다른 인물은 그대로다 |
| `lady-turn-skin.png`, `lady-swim-turn-neck.png` | `pipeline/results/lady/`의 같은 이름에 옮긴다. 셰이더의 값과 반드시 함께 바꾼다 |
| `settings.json` | `relight`는 `pipeline/body/lady.json`에, `look`은 `pipeline/results/lady/lady-day.json`과 `pipeline/characters/lady.json`의 `look`에 합친다 |

- 머리카락의 빛 지도, 살 텍스처, 모델은 게임에 넣은 판과 같다.
- 만든 방법: `gloss`를 0.3으로 낮춘 뒤 `relight.py`로 한낮의 모습을 되돌리고(두 번), `underear.py`로 귓불 밑을 맞췄다(두 번).
- 점수는 58.2점이다. 재는 오차는 1~2점이다. 이 점수는 카메라를 향한 속눈썹을 옅게 그리는 셰이더까지 넣고 잰 값이고, 그 셰이더는 버렸다.
- 넣을 때에는 [`wiki/game/render-techniques.md`](../../../../../wiki/game/render-techniques.md)도 함께 고친다.
