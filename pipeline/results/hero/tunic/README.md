# 주인공의 튜닉

[`pipeline/README.md`](../../../README.md)의 "주인공의 옷: 튜닉"에서 쓰는 그림과 값이다. 모두 이 repo의 스크립트로 만들었다.

## 출처와 사용 조건

| 들어 있는 것 | 출처 | 사용 조건 |
|---|---|---|
| 튜닉의 두께와 아랫단, 소매의 굵기 | 사용자가 제미나이로 만들어서 넣은 옷 입은 주인공의 그림 ([`inputs/README.md`](../../../../inputs/README.md)) | 공개해도 된다(사용자가 정함). 이 그림으로 만든 모델에도 같은 조건을 따른다. |
| 몸과 뼈대, 동작 | 위의 폴더의 주인공 ([`../README.md`](../README.md)의 "출처와 사용 조건") | 같은 조건을 따른다. |

## 파일

`profiles.json` 말고는 허리띠를 두르기 전의 튜닉(꼭짓점 약 16,000)에서 만든 그림과 값이다. 그 뒤로 [`garment.py`](../../../humanoid/garment.py)의 기본값을 바꿔서, 지금의 튜닉은 허리띠 위의 품이 더 좁고 꼭짓점이 약 60,000이다. 지금의 튜닉은 [`../belt/`](../belt)에 있다.

| 파일 | 내용 |
|---|---|
| `profiles.json` | 옷 입은 그림과 맨몸 그림의 윤곽에서 잰 옷의 두께(m). 높이마다의 옆 두께(`front_lat`)와 앞뒤 두께(`side_dep`), 아랫단(`hem_front`, `hem_side`), 소매(`sleeve_L`, `sleeve_R`) ([`garment_profile.py`](../../../humanoid/garment_profile.py)) |
| `photo-vs-model.jpg` | 옷 입은 그림(A 자세의 앞, 왼쪽 옆)과 모델(앞, 왼쪽 옆, 뒤). 모델의 팔은 그림에 맞춰 9도 더 내렸다 ([`garment_photo.py`](../../../humanoid/garment_photo.py)) |
| `walk.gif`, `run.gif` | 걷기와 뛰기. 앞, 왼쪽 옆, 뒤 ([`render_anim.py`](../../../humanoid/render_anim.py)) |
| `walk-strip.jpg`, `run-strip.jpg` | 위의 GIF에서 고른 프레임을 늘어놓은 띠 |
| `clay-sleeve-before-after.jpg` | 회색으로 가까이 구운 튜닉. 윗줄이 소매를 4 cm의 창으로 편 판, 아랫줄이 지금의 8 cm ([`garment_still.py`](../../../humanoid/garment_still.py)) |
| `skin-vis.json` | 동작마다 옷 밖으로 보이는 맨살의 넓이(cm²). 프레임과 방향마다의 값과, 평균(`red_mean`)과 가장 많이 보인 방향(`red_max_view`), 아랫단 밑의 넓적다리(`yel_mean`), 목둘레(`neck_mean`) ([`garment_vis_eval.py`](../../../humanoid/garment_vis_eval.py)) |
| `skin-vis-worst.png` | 동작마다 맨살이 가장 많이 보인 프레임을 여섯 방향에서 칠한 그림. 파랑은 옷, 초록은 원래 보이는 살, 빨강은 옷 안에 있어야 할 살, 노랑은 아랫단 밑의 넓적다리, 자홍은 목둘레 |
| `garment-eval.json` | 동작마다 살이 옷을 뚫은 넓이와 천이 늘어난 정도 ([`garment_eval.py`](../../../humanoid/garment_eval.py)) |
