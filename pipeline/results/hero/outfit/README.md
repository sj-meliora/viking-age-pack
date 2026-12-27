# 옷 입은 주인공 (튜닉, 허리띠, 바지와 각반, 신발)

[`pipeline/README.md`](../../../README.md)의 "주인공의 옷: 텍스처와 게임용 모델"과 "주인공의 옷: 바지, 각반, 신발"에서 쓰는 GLB와 그림, 값이다. 모두 이 repo의 스크립트로 만들었다.

## 출처와 사용 조건

| 들어 있는 것 | 출처 | 사용 조건 |
|---|---|---|
| 천과 가죽의 색, 붉은 띠의 폭, 구멍과 끝장식의 자리, 바지와 각반과 신발의 색 | 사용자가 제미나이로 만들어서 넣은 옷 입은 주인공의 그림 ([`inputs/README.md`](../../../../inputs/README.md)) | 공개해도 된다(사용자가 정함). 이 그림으로 만든 모델에도 같은 조건을 따른다. |
| 튜닉, 허리띠, 바지와 각반, 신발, 몸과 뼈대, 동작 | 위의 폴더의 주인공과 옷 ([`../README.md`](../README.md), [`../tunic/README.md`](../tunic/README.md), [`../belt/README.md`](../belt/README.md), [`../legwear/README.md`](../legwear/README.md), [`../shoes/README.md`](../shoes/README.md)) | 같은 조건을 따른다. |

천과 가죽, 놋쇠의 텍스처는 모두 그림을 투영하지 않고 [`outfit_export.py`](../../../humanoid/outfit_export.py)가 노이즈로 만든다.

## 파일

GLB와 텍스처, `photo-vs-model.jpg`, `skin-vis.*`는 발을 사진에 다시 맞춘 지금의 판이다([`pipeline/README.md`](../../../README.md)의 "발의 모양과 발끝 각도"). GLB와 `photo-vs-model.jpg`는 신발의 가죽을 무광으로 바꾼 판이다("신발 가죽의 질감"). 이 작업은 신발의 텍스처만 바꾸었고 메시는 그대로다. 게임 화면의 그림(`game-*`)은 다리의 옆선을 고치기 전의 판이라, 다리가 지금보다 조금 두껍고 발이 길며 바깥으로 벌어져 있다. `detail-photo-vs-model.jpg`, `chest-bridge-before-after.jpg`, `garment-eval.json`, `belt-eval.json`은 튜닉과 허리띠만 입힌 판에서 만들었다. 바지와 신발은 튜닉과 허리띠의 형태를 바꾸지 않았다.

| 파일 | 내용 |
|---|---|
| `hero-outfit.glb` | 게임의 원본 모델. 옷에 덮인 살을 지운 몸(삼각형 29,462), 튜닉(20,000), 허리띠(3,452), 바지와 각반(14,000), 신발(6,000)을 뼈 68개에 묶고, 동작(idle, walk, run)을 넣었다. 튜닉과 바지는 2048, 허리띠와 신발은 1024 텍스처(색, 노멀, AO)다. 신발에는 거칠기 그림이 더 있다. 29.1 MB |
| `hero-outfit-lod.glb` | 게임의 가벼운 판. 몸 4,500, 튜닉 6,000, 허리띠 3,452, 바지 4,999, 신발 2,500 삼각형이다. 몸은 2048, 튜닉과 바지와 허리띠는 1024, 신발은 512 텍스처다. 14.8 MB |
| `photo-vs-model.jpg` | 옷 입은 그림(A 자세의 앞, 왼쪽 옆)과 텍스처를 입힌 모델(앞, 왼쪽 옆, 뒤). 그늘이 옅은 밝은 빛으로 구웠다 ([`garment_photo.py`](../../../humanoid/garment_photo.py), 표본 128) |
| `sole-before-after.jpg` | 뒤에서 본 걷기의 신발 바닥. 거의 검은 밑창이 새까만 구멍처럼 보이던 것을 닳은 가죽으로 칠했다 ([`sole_paint.py`](../../../humanoid/sole_paint.py)). 폰과 같은 조건으로 구웠다 |
| `detail-photo-vs-model.jpg` | 목깃, 허리띠, 가슴의 천을 그림과 모델에서 같은 크기로 잘라 나란히 놓은 것 |
| `chest-bridge-before-after.jpg` | 텍스처 없이 구운 앞가슴. 윗줄은 고치기 전, 아랫줄은 앞가슴의 오목한 곳을 메운 판이다. 왼쪽부터 앞, 비스듬한 앞, 왼쪽 옆 ([`garment.py`](../../../humanoid/garment.py)의 `bridge`) |
| `game-full-vs-lod.jpg` | 게임 화면에서 원본과 가벼운 판을 같은 자리와 빛에서 견준 것 |
| `game-walk.gif`, `game-run.gif` | 게임 화면의 걷기와 뛰기 |
| `garment-eval.json` | 튜닉과 허리띠만 입힌 판에서, 살이 옷을 뚫은 넓이와 깊이, 천이 늘어난 정도 ([`garment_eval.py`](../../../humanoid/garment_eval.py)) |
| `belt-eval.json` | 같은 판에서 튜닉이 허리띠 앞으로 나온 넓이와 허리띠가 늘어난 비율 ([`belt_eval.py`](../../../humanoid/belt_eval.py)) |
| `skin-vis.json`, `skin-vis-worst.png` | 신발까지 입힌 판에서 옷 밖으로 보이는 맨살의 넓이와, 가장 많이 보인 프레임을 칠한 그림 ([`garment_vis_eval.py`](../../../humanoid/garment_vis_eval.py)) |

게임 화면의 그림은 이 환경에서 CPU로 그린 Vulkan(lavapipe)으로 구웠다. 폰의 화면과 다를 수 있다.

## 만든 순서

```
python3 pipeline/humanoid/garment.py        out/hero-body.blend pipeline/results/hero/tunic/profiles.json out/hero-tunic.blend
python3 pipeline/humanoid/belt.py           out/hero-body.blend out/hero-tunic.blend out/belt-skin.blend
python3 pipeline/humanoid/belt_strap.py     out/belt-skin.blend out/hero-belt.blend
python3 pipeline/humanoid/legwear.py        out/hero-body.blend out/hero-belt.blend pipeline/results/hero/legwear/legs.json out/hero-legs.blend
python3 pipeline/humanoid/shoes.py          out/hero-body.blend out/hero-legs.blend out/hero-shoes.blend
python3 pipeline/humanoid/outfit_export.py  out/hero-shoes.blend pipeline/results/hero/outfit/hero-outfit.glb
python3 pipeline/humanoid/outfit_export.py  out/hero-shoes.blend pipeline/results/hero/outfit/hero-outfit-lod.glb '{"body_tris": 4500, "tunic_tris": 6000, "tunic_size": 1024, "trousers_tris": 5000, "trousers_size": 1024, "shoes_tris": 2500, "shoes_size": 512}'
python3 pipeline/humanoid/garment_vis_eval.py out/hero-shoes.blend out/skin idle:10 walk:2 run:2
SAVE_BLEND=out/hero-outfit.blend python3 pipeline/humanoid/outfit_export.py out/hero-shoes.blend out/check.glb
SAMPLES=128 python3 pipeline/humanoid/garment_photo.py out/hero-outfit.blend out/photo-vs-model.jpg
```

outfit_export.py는 `<이름>.blend` 옆의 `<이름>-legwear.json`, `<이름>-shoes.json`, `<이름>-belt-parts.npy`도 읽는다. 앞의 스크립트들이 blend와 함께 만든다. 튜닉과 허리띠만 입힌 판의 값(`garment-eval.json`, `belt-eval.json`)은 `out/hero-belt.blend`로 garment_eval.py와 belt_eval.py를 돌려 만들었다(`idle:8 walk:1 run:1`).

게임 화면의 그림은 [`game/godot`](../../../../game/godot)에서 `tools/sync_assets.sh`로 GLB를 가져온 뒤, `--test=shots --only=near,near-back,near-run,close,play`와 `--test=frames`로 구웠다([`game/README.md`](../../../../game/README.md)). blend 파일은 올리지 않았고, 위의 순서로 다시 만든다.
