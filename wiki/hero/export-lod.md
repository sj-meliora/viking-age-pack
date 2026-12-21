---
title: GLB 내보내기와 가벼운 판
kind: 부품
status: 지금
updated: 2026-12-21
sources:
  - pipeline/README.md "내보내기"
  - pipeline/README.md "주인공의 옷: 텍스처와 게임용 모델"
  - pipeline/README.md "주인공의 옷: 바지, 각반, 신발"
  - pipeline/README.md "신발 가죽의 질감"
  - pipeline/results/hero/README.md "파일"
  - pipeline/results/hero/outfit/README.md "파일"
  - game/README.md "주인공의 모델과 재질"
  - pipeline/results/hero/scores.json
  - 이슈 #7
  - PR #10
  - PR #13
---

# GLB 내보내기와 가벼운 판

주인공은 맨몸 둘(`hero.glb`, `hero-8k.glb`)과 옷 입은 몸 둘(`hero-outfit.glb`, `hero-outfit-lod.glb`)의 GLB로 나간다. 가벼운 판은 면을 줄이고 UV를 새로 편 뒤, 원본의 색과 굴곡을 텍스처와 노멀 맵으로 굽는다. 게임의 처음 값은 옷을 다 입은 원본(29.1 MB)이다.

## 사실과 결정

| 파일 | 내용 | 크기 (잰 값) |
|---|---|---|
| `pipeline/results/hero/hero.glb` | 맨몸 원본. 삼각형 94,370, 텍스처 2048, 뼈 60개, 동작 3개, 깜빡임(morph target) | 6.9 MB |
| `pipeline/results/hero/hero-8k.glb` | 맨몸 가벼운 판. 삼각형 8,000, 색과 노멀 2048, 깜빡임 없음 | 4.8 MB |
| `pipeline/results/hero/outfit/hero-outfit.glb` | 옷 입은 원본. 몸 29,462 + 튜닉 20,000 + 허리띠 3,452 + 바지 14,000 + 신발 6,000 삼각형, 뼈 68개 | 29.1 MB |
| `pipeline/results/hero/outfit/hero-outfit-lod.glb` | 옷 입은 가벼운 판. 몸 4,500 + 튜닉 6,000 + 허리띠 3,452 + 바지 4,999 + 신발 2,500 | 14.8 MB |

내용은 `pipeline/results/hero/README.md`와 `pipeline/results/hero/outfit/README.md`의 "파일"에서, 크기는 파일을 직접 재서 옮겼다.

- **동작**: 동작마다 애니메이션 하나(idle, walk, run)가 나간다. 눈 깜빡임은 서 있기의 애니메이션 안에 morph target의 `weights` 채널로 들어간다(`export.py`).
- **한 꼭짓점의 영향 4개**: 게임 엔진의 스키닝에 맞게 4개로 자르고 정규화한다.
- **가벼운 판은 UV를 새로 편다**: 원래의 UV를 쓰면 UV의 섬 경계가 무너져서 노멀 맵에 색 띠가 생기고 렌더에 검은 고리가 생겼다.
- **옷의 굽기** (`outfit_export.py`): 높은 옷(튜닉 꼭짓점 6만, 바지 삼각형 20만 7천, 신발 2만 2천)에서 면을 줄인 게임용 옷으로 색, 굴곡(주름, 천의 결, 각반의 띠, 신발의 끈), AO를 굽는다. 허리띠는 3,452개라 줄이지 않고 제 메시에 굽는다. 신발은 거칠기 그림이 하나 더 있다(AO와 한 그림, 빨강 AO, 초록 거칠기).
- **튜닉의 면 수**: 싼 확인으로 높은 튜닉을 2만 개와 6천 개로 줄여 견줬다. 두 판 모두 허리띠 둘레의 주름이 남았고, 6천 개는 팔꿈치 둘레가 조금 각져 보였다. 원본에 2만, 가벼운 판에 6천을 쓴다(Claude가 정한 결정).
- **조합마다 GLB 하나** (Claude가 정한 결정): 몸과 옷을 한 GLB로 내보내서 게임의 코드가 간단하다. 대신 옷을 섞어 입힐 수 없다. 옷이 늘어나면 몸과 옷을 따로 내보내 게임에서 합치는 방식으로 옮긴다.
- **게임으로 가져오기**: 게임은 GLB를 git에 올리지 않고 `game/godot/tools/sync_assets.sh`로 `pipeline/results/hero`와 `pipeline/results/hero/outfit`에서 가져온다(`game/README.md`). 재질은 `hero.gd`의 `_tune_materials`에서 손본다. 살은 거칠기 0.62, 반사 0.42, 가장자리 빛 0.18, 빛 번짐 0.22다. 천은 반사 0.15, 신발은 0.3이다.
- **공개**: 입력 그림으로 만든 모델은 공개해도 된다(사용자가 정함, PR #10).
- **GLB와 블렌더의 일치**: 내보낸 GLB는 블렌더의 메시와 0.00 mm로 같은 것을 작업마다 확인했다(`pipeline/README.md` 다섯째 작업, 전사의 걸음새).

## 왜 그렇게 했나 (잰 값)

- **8,000개의 판에서 사라지는 것** (이슈 #7): 아버지의 맨몸을 90,000개와 8,000개로 견주니, 8,000개에서는 대흉근의 아랫선, 복근, 등의 고랑, 얼굴의 눈과 입이 거의 사라졌다. 텍스처를 입히면 두 판이 거의 구분되지 않았다. 사용자는 여름옷부터 8,000개를 기준으로 판정하기로 정했다.
- **가벼운 판의 옷**: 파일이 원본의 절반이고, 게임 화면의 거리에서는 원본과 거의 같아 보인다(`pipeline/results/hero/outfit/game-full-vs-lod.jpg`). 카메라를 신발 가까이 당겨서 견주지는 않았다.
- **크기가 변한 기록**: 신발에 거칠기 그림을 더해 원본이 28.4에서 29.1 MB로, 가벼운 판이 14.6에서 14.8 MB로 커졌다. PR #11 당시의 맨몸 두 GLB는 7.1 MB와 5.6 MB였다(PR #11 본문).

## 해 보고 버린 것

- **가벼운 판에 원래의 UV를 그대로 쓰기**: 위의 검은 고리 때문에 버렸다.
- **튜닉만 입힌 GLB** (`hero-tunic.glb` 19.0 MB, `hero-tunic-lod.glb` 11.3 MB): 바지와 신발을 더한 뒤 `hero-outfit.glb`와 `hero-outfit-lod.glb`가 대신했다. 지금은 없다.

## 남은 문제

- **원본 GLB가 크다**: 옷 입은 원본이 29.1 MB라서 APK가 그만큼 커진다(PR #13 "남은 한계"). 한 파일이 50 MB를 넘으면 올리지 않고 사용자에게 알린다는 규칙이 있다(`CLAUDE.md`, Claude가 정한 결정).
- **가벼운 판에는 깜빡임이 없다**.
- **게임의 처음 값과 이슈 #7**: 이슈 #7은 8,000개를 판정의 기준으로 삼기로 했는데, 게임의 처음 값은 옷 입은 원본이고 몸은 29,462개다. 판정을 어느 판으로 받을지는 사용자에게 다시 확인해야 한다.
- **Cycles의 그림자 줄**: 줄인 모델을 Cycles로 구우면 옆구리에 어두운 줄이 보이는 각도가 있다. 빛 없이 구운 그림에는 없어서, 면이 적은 모델의 그림자 문제(shadow terminator)로 본다. 실시간 엔진에서 생기는지는 확인하지 않았다.
- **삼각형의 수가 문서마다 다르다**: 맨몸 원본은 94,370(`pipeline/results/hero/README.md`), 약 94,000(`game/README.md`)이다. 옷 입은 원본의 몸은 `pipeline/README.md`의 바지 절의 표에 29,050과 27.8 MB로 남아 있고, 지금의 파일은 29,462와 29.1 MB다(발을 다시 맞추고 신발 가죽을 바꾼 뒤). 신발은 5,999와 6,000으로 적혀 있다.
- **게임의 빠르기**: `game/README.md`의 "걸음"은 두 발이 다 떠 있을 때 걷기 1.145 m/s, 뛰기 3.017 m/s로 옮긴다고 적었다. 지금의 `scores.json`은 걷기 1.144, 뛰기 2.905 m/s다.

## 관련된 쪽

- [뼈대와 가중치](skeleton-rig.md)
- [옷을 만드는 방법](clothing.md)
- [텍스처](textures.md)
- [몸의 형태와 비례](body-shape.md)
