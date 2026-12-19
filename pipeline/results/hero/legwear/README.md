# 주인공의 바지와 각반

[`pipeline/README.md`](../../../README.md)의 "주인공의 옷: 바지, 각반, 신발"에서 쓰는 그림과 값이다. 모두 이 repo의 스크립트로 만들었다.

## 출처와 사용 조건

| 들어 있는 것 | 출처 | 사용 조건 |
|---|---|---|
| 바지와 각반이 살에서 뜬 두께, 각반의 높이, 바지와 각반의 색 | 사용자가 제미나이로 만들어서 넣은 옷 입은 주인공의 그림과 맨몸의 그림 ([`inputs/README.md`](../../../../inputs/README.md)) | 공개해도 된다(사용자가 정함). 이 그림으로 만든 모델에도 같은 조건을 따른다. |
| 몸과 뼈대, 동작, 튜닉, 허리띠 | 위의 폴더의 주인공, 튜닉, 허리띠 ([`../README.md`](../README.md), [`../tunic/README.md`](../tunic/README.md), [`../belt/README.md`](../belt/README.md)) | 같은 조건을 따른다. |

천의 텍스처는 그림을 투영하지 않고 [`outfit_export.py`](../../../humanoid/outfit_export.py)가 노이즈로 만든다.

## 파일

`photo-vs-model.jpg`, `walk.gif`, `run.gif`, `walk-strip.jpg`, `run-strip.jpg`, `trousers-vis.*`는 발을 사진에 다시 맞춘 지금의 판이다([`pipeline/README.md`](../../../README.md)의 "발의 모양과 발끝 각도"). `legs.json`, `side-before-after.jpg`, `trousers-eval.json`은 다리의 옆선을 고친 판에서 만들었다. 발의 작업은 바지와 각반의 형태를 바꾸지 않았다. 게임용 GLB는 [`../outfit`](../outfit)에 있다.

| 파일 | 내용 |
|---|---|
| `legs.json` | 옷 그림과 맨몸 그림의 다리 윤곽을 견줘서 잰 값 ([`legwear_profile.py`](../../../humanoid/legwear_profile.py)). 무릎 아래(0.18~0.46 m)의 앞쪽 두께는 두 그림에서 카메라에 가까운 왼다리끼리 견줬다. 높이마다 앞모습의 바깥쪽과 안쪽 두께(`front`), 옆모습의 앞쪽과 뒤쪽 두께(`side`), 색으로 찾은 각반의 위 끝과 아래 끝, 튜닉 아랫단의 높이(`bands_*_marks`), 바지와 각반의 색 |
| `photo-vs-model.jpg` | 옷 그림(A 자세의 앞, 왼쪽 옆)과 텍스처를 입힌 모델(앞, 왼쪽 옆, 뒤)에서 높이 0~0.85 m만 잘라 1.4배로 키운 것 ([`garment_photo.py`](../../../humanoid/garment_photo.py), 표본 128) |
| `walk.gif`, `run.gif` | 걷기와 뛰기. 비스듬한 앞(30도), 왼쪽 옆, 뒤에서 다리를 가까이 구웠다 ([`render_anim.py`](../../../humanoid/render_anim.py)) |
| `walk-strip.jpg`, `run-strip.jpg` | 위의 GIF에서 고른 프레임을 늘어놓은 띠 |
| `side-before-after.jpg` | 옆에서 본 왼다리(텍스처; 서 있기, 걷기의 10·18번째, 뛰기의 5·12번째 프레임). 윗줄이 다리의 옆선을 고치기 전(발목 위가 꺾인 판), 아랫줄이 뒤 ([`pipeline/README.md`](../../../README.md)의 "다리의 옆선") |
| `trousers-eval.json` | 가리지 않은 몸을 같은 뼈대에 묶어서, 살이 바지를 뚫은 넓이와 깊이, 바지가 늘어난 정도를 잰 값 ([`garment_eval.py`](../../../humanoid/garment_eval.py)를 `OUTER=trousers INNER=bare`로) |
| `trousers-vis.json`, `trousers-vis-worst.png` | 튜닉 밖으로 보이는 바지의 넓이와, 가장 많이 보인 프레임을 칠한 그림 ([`garment_vis_eval.py`](../../../humanoid/garment_vis_eval.py)를 `INNER=trousers`로). 빨강(`red_*`)은 튜닉을 뚫고 보이는 바지이고, 노랑(`yel_mean`)은 아랫단 밑으로 보이는 넓적다리의 바지라서 본래 보이는 곳이다 |

## 만든 순서

```
python3 pipeline/humanoid/legwear_profile.py pipeline/results/hero/legwear/legs.json
python3 pipeline/humanoid/legwear.py out/hero-body.blend out/hero-belt.blend pipeline/results/hero/legwear/legs.json out/hero-legs.blend
python3 pipeline/humanoid/shoes.py   out/hero-body.blend out/hero-legs.blend out/hero-shoes.blend
OUTER=trousers INNER=bare python3 pipeline/humanoid/garment_eval.py out/bare.blend out/trousers-eval.json idle:8 walk:1 run:1
INNER=trousers python3 pipeline/humanoid/garment_vis_eval.py out/hero-shoes.blend out/trousers idle:10 walk:2 run:1
SAVE_BLEND=out/hero-outfit.blend python3 pipeline/humanoid/outfit_export.py out/hero-shoes.blend out/check.glb
SAMPLES=128 python3 pipeline/humanoid/garment_photo.py out/hero-outfit.blend out/photo.jpg
AZ=30,90,180 RES=420 SAMPLES=32 ZOOM=2.0 CZ=0.24 SPEED=1.144 python3 pipeline/humanoid/render_anim.py out/hero-outfit.blend walk out/walk
AZ=30,90,180 RES=420 SAMPLES=32 ZOOM=2.0 CZ=0.24 SPEED=2.905 python3 pipeline/humanoid/render_anim.py out/hero-outfit.blend run out/run
```

- `hero-body.blend`는 가리지 않은 맨몸이고, `hero-belt.blend`는 [`../belt/README.md`](../belt/README.md)의 허리띠까지 입힌 파일이다.
- `bare.blend`는 `hero-shoes.blend`에 가리지 않은 몸(`hero-body`)을 `bare`라는 이름으로 불러와서 같은 뼈대에 묶은 파일이다. 옷의 파일에서는 바지에 덮인 살을 지웠으므로, 살이 바지를 뚫는지는 이 파일로 잰다.
- `photo-vs-model.jpg`는 `photo.jpg`의 다섯 칸에서 높이 0~0.85 m를 잘라 붙였다. blend 파일은 올리지 않았고, 위의 순서로 다시 만든다.
