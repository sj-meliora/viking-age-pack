# 주인공의 허리띠

[`pipeline/README.md`](../../../README.md)의 "주인공의 옷: 허리띠"에서 쓰는 그림과 값이다. 모두 이 repo의 스크립트로 만들었다.

## 출처와 사용 조건

| 들어 있는 것 | 출처 | 사용 조건 |
|---|---|---|
| 허리띠의 높이와 기울기, 폭, 버클과 늘어진 끝의 크기와 자리 | 사용자가 제미나이로 만들어서 넣은 옷 입은 주인공의 그림 ([`inputs/README.md`](../../../../inputs/README.md)) | 공개해도 된다(사용자가 정함). 이 그림으로 만든 모델에도 같은 조건을 따른다. |
| 튜닉, 몸과 뼈대, 동작 | 위의 폴더의 주인공과 튜닉 ([`../README.md`](../README.md), [`../tunic/README.md`](../tunic/README.md)) | 같은 조건을 따른다. |

## 파일

그림과 값은 모두 지금의 판(상의의 품을 줄이고 허리띠를 따라 주름을 넣은 판)이다. 고치기 전의 판과 견준 그림은 `*-before-after.jpg`다.

| 파일 | 내용 |
|---|---|
| `photo-vs-model.jpg` | 옷 입은 그림(A 자세의 앞, 왼쪽 옆)과 모델(앞, 왼쪽 옆, 뒤). 모델의 팔은 그림에 맞춰 9도 더 내렸다 ([`garment_photo.py`](../../../humanoid/garment_photo.py)) |
| `photo-waist.jpg` | 위의 그림에서 허리 둘레만 잘라 두 배로 키운 것. 그림과 모델을 앞과 왼쪽 옆에서 견준다 |
| `clay-rest.jpg` | 쉬는 자세의 허리띠를 가까이 구운 그림. 왼쪽부터 앞, 40도, 왼쪽 옆(90도), 뒤. 살은 회색, 튜닉은 파랑이고 허리띠는 제 재질(가죽, 놋쇠)이다 ([`garment_still.py`](../../../humanoid/garment_still.py)) |
| `strap-before-after.jpg` | 뛰기의 6, 12, 18번째 프레임. 윗줄은 늘어진 끝이 밑의 천의 가중치를 받은 판([`belt.py`](../../../humanoid/belt.py)만 돌린 것), 아랫줄은 늘어진 끝에 뼈 여덟 개를 넣은 판([`belt_strap.py`](../../../humanoid/belt_strap.py)). 상의의 품을 줄이고 주름을 넣기 전의 튜닉으로 구웠다 |
| `fit-before-after.jpg` | 쉬는 자세의 상반신. 윗줄은 품을 줄이고 주름을 넣기 전(커밋 `9f2e36f`), 아랫줄은 지금. 게임에 가까운 빛(`AMB=0.3 SUN=3.5 SUN_TILT=55 SUN_AZ=40`)으로 구웠다 |
| `waist-before-after.jpg` | 위와 같은 비교를 허리 둘레만 가까이 구운 것. 왼쪽부터 앞, 40도, 왼쪽 옆, 뒤 |
| `walk-before-after.jpg`, `run-before-after.jpg` | 걷기의 20번째, 뛰기의 5번째 프레임에서 같은 비교. 앞, 40도, 뒤 |
| `walk.gif`, `run.gif` | 걷기와 뛰기. 앞, 왼쪽 옆, 뒤 ([`render_anim.py`](../../../humanoid/render_anim.py)) |
| `walk-strip.jpg`, `run-strip.jpg` | 위의 GIF에서 고른 프레임을 늘어놓은 띠 |
| `belt-eval.json` | 동작마다 튜닉이 허리띠 앞으로 나온 넓이(`poke_*`), 튜닉에 덮인 허리띠의 넓이(`covered_*`, 부분마다), 허리띠의 부분마다 모서리가 늘어나고 줄어든 비율(`stretch_max`, `shrink_min`, 프레임마다의 `p99`) ([`belt_eval.py`](../../../humanoid/belt_eval.py)) |
| `garment-eval.json` | 허리띠를 두른 튜닉에서 살이 옷을 뚫은 넓이와 천이 늘어난 정도 ([`garment_eval.py`](../../../humanoid/garment_eval.py)) |
| `skin-vis.json`, `skin-vis-worst.png` | 허리띠를 두른 튜닉에서 옷 밖으로 보이는 맨살의 넓이와, 가장 많이 보인 프레임을 칠한 그림. 허리띠는 옷으로 센다 ([`garment_vis_eval.py`](../../../humanoid/garment_vis_eval.py)) |

## 만든 순서

```
python3 pipeline/humanoid/belt.py       out/hero-body.blend out/hero-tunic.blend out/belt-skin.blend   # 허리띠를 두르고 튜닉의 허리를 누른다
python3 pipeline/humanoid/belt_strap.py out/belt-skin.blend out/hero-belt.blend                        # 늘어진 끝에 뼈를 넣고 동작에 굽는다
python3 pipeline/humanoid/belt_eval.py      out/hero-belt.blend out/belt-eval.json idle:8 walk:1 run:1
python3 pipeline/humanoid/garment_eval.py   out/hero-belt.blend out/garment-eval.json idle:8 walk:1 run:1
python3 pipeline/humanoid/garment_vis_eval.py out/hero-belt.blend out/skin idle:10 walk:2 run:2
python3 pipeline/humanoid/garment_photo.py  out/hero-belt.blend out/photo-vs-model.jpg 9
EL=0.15 ZOOM=3.0 CZ=0.53 SAMPLES=24 python3 pipeline/humanoid/garment_still.py out/hero-belt.blend out/clay-rest.png rest 1 0,40,90,180 420
EL=0.0 ZOOM=2.2 CZ=0.47 SAMPLES=16 python3 pipeline/humanoid/garment_still.py out/hero-belt.blend out/run6.png run 6 0,40,90 360
AZ=0,90,180 RES=360 SAMPLES=16 python3 pipeline/humanoid/render_anim.py out/hero-belt.blend walk out/walk
AMB=0.3 SUN=3.5 SUN_TILT=55 SUN_AZ=40 EL=0.15 ZOOM=2.0 CZ=0.62 SAMPLES=16 python3 pipeline/humanoid/garment_still.py out/hero-belt.blend out/fit.png rest 1 0,40,90,180 360
```

`hero-tunic.blend`는 [`../tunic/README.md`](../tunic/README.md)의 튜닉이다. blend 파일은 올리지 않았고, 위의 순서로 다시 만든다.
