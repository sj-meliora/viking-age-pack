# 주인공의 신발

[`pipeline/README.md`](../../../README.md)의 "주인공의 옷: 바지, 각반, 신발"과 "신발 가죽의 질감"에서 쓰는 그림과 값이다. 모두 이 repo의 스크립트로 만들었다.

## 출처와 사용 조건

| 들어 있는 것 | 출처 | 사용 조건 |
|---|---|---|
| 신발의 폭과 높이, 위 끝의 기울기, 가죽과 끈의 색 | 사용자가 제미나이로 만들어서 넣은 옷 입은 주인공의 그림 ([`inputs/README.md`](../../../../inputs/README.md)) | 공개해도 된다(사용자가 정함). 이 그림으로 만든 모델에도 같은 조건을 따른다. |
| 발의 형태, 뼈대, 동작, 각반 | 위의 폴더의 주인공과 바지, 각반 ([`../README.md`](../README.md), [`../legwear/README.md`](../legwear/README.md)) | 같은 조건을 따른다. |

가죽의 텍스처는 그림을 투영하지 않고 [`outfit_export.py`](../../../humanoid/outfit_export.py)가 노이즈로 만든다.

## 파일

`photo-vs-model.jpg`, `closeup.jpg`, `shoe-eval.json`은 지금의 판(발을 사진에 다시 맞추고, 발등을 8.5 cm까지 메운 판)이다. `photo-vs-model.jpg`와 `closeup.jpg`는 가죽을 무광으로 바꾼 뒤에 다시 구웠다. 걷기와 뛰기의 발 그림(`*-feet-before-after.*`)과 `photo-before-after.jpg`는 가죽을 바꾸기 전에 구웠다. `vamp-before-after.jpg`와 `smooth-compare.jpg`는 다리의 옆선과 발을 고치기 전에 구웠다. 게임용 GLB는 [`../outfit`](../outfit)에 있다.

| 파일 | 내용 |
|---|---|
| `photo-vs-model.jpg` | 옷 그림(A 자세의 앞, 왼쪽 옆)과 텍스처를 입힌 모델(앞, 왼쪽 옆, 뒤)에서 높이 0~0.24 m만 잘라 세 배로 키운 것 ([`garment_photo.py`](../../../humanoid/garment_photo.py), 표본 128). 그림의 옆모습은 비스듬히 위에서 본 것이라, 모델의 옆모습과 각도가 다르다 |
| `closeup.jpg` | 쉬는 자세의 왼쪽 신발을 가까이 구운 그림. 왼쪽부터 앞, 35도, 왼쪽 옆, 뒤. 게임용으로 내보낸 낮은 신발(삼각형 6,000, 끈은 텍스처)이다 |
| `leather-before-after.jpg` | 위의 그림을 가죽을 바꾸기 전(윗줄, 거칠기 0.4로 고르게 윤이 나는 가죽)과 뒤(아랫줄, 무광의 길든 가죽)로 견준 것 |
| `game-leather-before-after.jpg` | 게임 화면의 신발. 왼쪽이 가죽을 바꾸기 전, 오른쪽이 뒤다. 위부터 서 있기의 앞, 옆, 뛰기. 풀을 숨기고 카메라를 발목 높이로 겨눴다(`--test=shots --only=feet,feet-side,feet-run --grass=0`, [`game/README.md`](../../../../game/README.md)) |
| `photo-before-after.jpg` | 신발의 윤곽(빨강)을 옷 그림(A 자세의 앞, 왼쪽 옆)에 겹친 그림. 옷 그림의 카메라로 원근을 넣어 그렸다([`foot_fit.py`](../../../humanoid/foot_fit.py) `clothed`). 윗줄이 발 작업의 전, 아랫줄이 뒤 |
| `walk-feet-before-after.gif`, `walk-feet-before-after.jpg` | 걷기의 두 발(앞, 35도, 옆). 왼쪽이 발 작업의 전, 오른쪽이 뒤. jpg는 고르게 나눈 프레임의 띠다 |
| `run-feet-before-after.gif`, `run-feet-before-after.jpg` | 뛰기의 두 발. 나머지는 위와 같다 |
| `vamp-before-after.jpg` | 발등을 메우기 전과 뒤. 쉬는 자세, 걷기의 5번째와 12번째, 뛰기의 4번째 프레임에서 왼쪽 신발을 옆과 30도에서 본 것. 텍스처를 굽기 전의 높은 신발(끈은 메시)이다 |
| `smooth-compare.jpg` | 신발의 겉면을 고르게 편 정도(σ)를 견준 그림. 발등을 메우기 전의 판으로 구웠다 |
| `shoe-eval.json` | 발의 살과 각반이 신발을 뚫은 프레임과 깊이, 가죽이 늘어나고 줄어든 비율 ([`shoe_eval.py`](../../../humanoid/shoe_eval.py)) |

## 만든 순서

```
python3 pipeline/humanoid/shoes.py      out/hero-body.blend out/hero-legs.blend out/hero-shoes.blend
python3 pipeline/humanoid/shoe_eval.py  out/hero-shoes.blend out/hero-body.blend out/shoe-eval.json
python3 pipeline/humanoid/foot_fit.py   pipeline/characters/hero.json out/hero-shoes.blend out/shoe-fit clothed
SAVE_BLEND=out/hero-outfit.blend python3 pipeline/humanoid/outfit_export.py out/hero-shoes.blend out/check.glb
SAMPLES=128 python3 pipeline/humanoid/garment_photo.py out/hero-outfit.blend out/photo.jpg
```

- `hero-legs.blend`는 [`../legwear/README.md`](../legwear/README.md)의 바지와 각반까지 입힌 파일이다.
- shoes.py는 [scikit-image](https://scikit-image.org)를 쓴다(`pip install scikit-image`).
- `photo-vs-model.jpg`는 `photo.jpg`의 다섯 칸에서 높이 0~0.24 m를 잘라 붙였다. blend 파일은 올리지 않았고, 위의 순서로 다시 만든다.
