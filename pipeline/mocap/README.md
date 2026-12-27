# 모션 캡처

인물의 동작(서 있기, 걷기, 뛰기)을 만들 때 쓰는 실제 사람의 움직임 기록이다. [`humanoid/motion.py`](../humanoid/motion.py)가 이 기록을 인물의 뼈대에 옮긴다.

## 출처와 사용 조건

- 원본: 카네기 멜런 대학교(CMU)의 모션 캡처 데이터베이스 ([mocap.cs.cmu.edu](http://mocap.cs.cmu.edu))
- 파일 형식: Bruce Hahne가 원본(ASF/AMC)을 BVH로 바꾼 판 ("cgspeed" 변환, 120 fps, 첫 프레임은 변환한 사람이 넣은 T 자세)
- 받은 곳: [una-dinosauria/cmu-mocap](https://github.com/una-dinosauria/cmu-mocap)의 `data/` (위의 BVH 변환을 그대로 올린 저장소)
- 사용 조건: 변환판의 READMEFIRST.txt에 적힌 원문을 옮긴다.

  > CMU places no restrictions on the use of the original dataset, and I (Bruce) place no additional restrictions on the use of this particular BVH conversion.

  CMU의 원문은 다음과 같다. 연구와 상업적 제품에 모두 쓸 수 있다.

  > Use this data! This data is free for use in research and commercial projects worldwide. If you publish results obtained using this data, we would appreciate it if you would send the citation to your published paper to jkh+mocap@cs.cmu.edu, and also would add this text to your acknowledgments section: "The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217."

- 감사의 글: 에셋을 내놓을 때 위의 문장("The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217.")을 함께 적는 것을 권한다. 의무는 아니다.

## 넣은 파일

| 파일 | CMU의 설명 | 쓰는 동작 | 고른 까닭 (Claude가 정한 결정) |
|---|---|---|---|
| [`cmu/82_08.bvh`](cmu/82_08.bvh) | stand still; casual walk forward | 서 있기 (`idle`) | 서 있기 후보 8개(111_28, 113_21, 137_28, 137_41, 140_06, 140_07, 77_02, 82_08)를 1초 간격으로 구워서 견주었다. 이 클립의 앞 8초가 팔을 늘어뜨리고 가볍게 둘러보는, 가장 평범한 서 있기였다. 그 가운데 3.5초를 쓴다(아래). 다른 후보는 목을 풀거나, 다리를 꼬거나, 싸울 자세를 잡거나, 손을 허리에 올렸다. |
| [`cmu/35_01.bvh`](cmu/35_01.bvh) | walk | 걷기 (`walk`) | 한 사람(35번)이 평지를 곧게 걷는다. 걸음의 주기가 고르다. |
| [`cmu/35_25.bvh`](cmu/35_25.bvh) | run/jog | 뛰기 (`run`) | 걷기와 같은 사람이라서 두 동작의 자세와 체격이 이어진다. 이 사람의 뛰기 10개(35_17~35_26)의 보폭의 너비(디딘 두 발목의 옆 거리)를 재서 가장 넓은 것을 골랐다(아래). |
| [`cmu/35_17.bvh`](cmu/35_17.bvh) | run/jog | 처음에 쓴 뛰기. 지금은 쓰지 않는다. | 결과의 전후 그림에서 "전"을 다시 만들 때 쓴다. |
| [`cmu/43_01.bvh`](cmu/43_01.bvh) | walk | 아내의 걷기 (`walk`) | 걷기 기록 38개에서 몸의 비례와 걸음새를 쟀다. 어깨와 골반의 너비의 비가 1.57로 가장 작고, 골반의 기울기가 8.8도로 여자의 평균(9.4도)에 가깝고, 두 팔을 26도와 28도로 고르게 흔든다. CMU는 이 사람의 성별을 적지 않았다. |
| [`cmu/143_18.bvh`](cmu/143_18.bvh) | Sit Down And Get Up | 주인공이 의자에 앉고 일어서기 (#47, 작업 중) | 앉는 구간과 일어서는 구간의 몸통과 팔을 옮겨 쓴다 ([`../humanoid/furniture_motion.py`](../humanoid/furniture_motion.py)). |
| [`cmu/14_31.bvh`](cmu/14_31.bvh) | sit on stepstool, stand up | 앉아 있는 자세 (#47, 작업 중) | 앉아서 쉬는 구간의 몸통만 쓴다. |

어느 구간을 쓰는지는 `motion.py`가 고른다. 걷기와 뛰기는 끝과 처음의 자세가 가장 비슷한 한 주기를 고른다. 서 있기는 발을 옮기지 않는 구간 가운데에서 몸과 고개가 가장 차분하고 끝과 처음이 비슷한 3.5초를 고른다(주인공은 3.24~6.74초). 고른 프레임은 결과의 `analysis.json`의 `motion`에 적는다.

서 있기를 고르고 다듬는 방법 (Claude가 정한 결정):

- **떨림을 거른 뒤에 잰다.** 120 fps의 기록은 프레임 사이의 떨림이 커서, 그대로 속도를 재면 떨림이 차분함의 비용을 지배한다. 0.05초 폭의 가우스 필터로 거른 뒤에 잰다.
- **고개의 움직임을 비용에 넣는다.** 가슴에 대한 머리의 각속도(`head_turn`)와, 창 안에서 고개가 평균 방향에서 가장 멀어진 각도(`head_range`)를 더한다. 처음의 6초는 고개를 옆으로 크게 돌리는 구간을 포함해서, 고리로 돌리면 둘러보는 동작이 매번 반복되어 눈에 띄었다. 그래서 길이도 3.5초로 줄였다.
- **고개의 평균 방향을 앞으로 되돌린다(`head_center`).** 고른 구간에서도 모션 캡처의 사람은 고개를 옆으로 50도쯤 돌린 채 서 있다. 구간 전체에서 머리의 평균 방향이 쉬는 자세의 방향이 되도록, 그 차이를 목과 머리에 절반씩 나누어 되돌린다. 구간 안의 작은 움직임은 그대로 남는다.

뛰기를 바꾼 까닭 (Claude가 정한 결정):

- 처음에 쓴 35_17은 앞에서 보면 두 다리가 X자로 엇갈렸다. 모션 캡처의 원본에서 재 보니, 이 사람이 왼발을 몸의 가운데보다 오른쪽에, 오른발을 왼쪽에 디뎌서 보폭의 너비가 -2.4 cm였다(엇갈려 디딤). 옮기는 과정에서 생긴 것이 아니라 이 기록의 뛰는 버릇이다.
- 같은 사람의 뛰기 10개의 보폭의 너비(cm, 기록 전체에서 디딘 발목의 평균): 35_17 -2.4, 35_18 1.7, 35_19 -1.6, 35_20 -1.6, 35_21 2.0, 35_22 -2.9, 35_23 1.8, 35_24 -0.6, 35_25 4.1, 35_26 -0.9. 빠르기는 모두 3.0~3.4 m/s다.
- 35_25가 가장 넓고, 골반이 옆으로 흔들리는 폭(2.3 cm)도 다른 기록과 비슷해서 곧게 뛴 기록이다. 발꿈치를 더 높이 차올리고 두 발이 모두 뜨는 순간이 있다.


## ACCAD의 여성 기록 (영주의 아내)

영주의 아내의 걷기와 서 있기는 [`accad/`](accad)의 기록을 쓴다. [`../body/gait.py`](../body/gait.py)가 옮긴다. CMU의 기록은 대부분 걷는 사람의 성별이 적혀 있지 않아서, 여성이 걸었다고 적힌 기록을 새로 골랐다(Claude가 정한 결정).

- 원본: 오하이오 주립대학교 ACCAD(Advanced Computing Center for the Arts and Design)의 Open Motion Project, "Female 1" ([accad.osu.edu](https://accad.osu.edu/research/motion-lab/mocap-system-and-data))
- 파일 형식: BVH, 30 fps. 받은 그대로 넣었다.
- 사용 조건: [Creative Commons Attribution 3.0 Unported](https://creativecommons.org/licenses/by/3.0/). 상업적 제품에도 쓸 수 있지만 **출처를 적어야 한다.** 에셋이나 게임을 내놓을 때 다음 문장을 함께 적는다.

  > Motion capture data by the Advanced Computing Center for the Arts and Design (ACCAD), The Ohio State University, licensed under CC BY 3.0. Modified: averaged into a symmetric loop and retargeted.

| 파일 | 쓰는 동작 | 쓰는 방법 |
|---|---|---|
| [`accad/Female1_B03_Walk1.bvh`](accad/Female1_B03_Walk1.bvh) | 걷기 (`walk`) | 걸음 5주기와 그 좌우를 뒤집은 5주기를 겹쳐 평균을 낸 대칭 한 주기 |
| [`accad/Female1_A04_Look.bvh`](accad/Female1_A04_Look.bvh) | 서 있기 (`idle`) | 5.5초부터 8초 동안의 느린 흔들림만. 고개를 돌리는 움직임과 자세는 쓰지 않는다 |

## 팔 흔들기의 기준값

[`arm-swing-reference.json`](arm-swing-reference.json)은 여러 사람이 걸을 때 팔을 앞뒤로 흔드는 모양을 잰 값이다. 주인공의 걷기에서 팔을 뒤로 보내는 거리를 맞출 때 기준으로 썼다([`../README.md`](../README.md)의 "팔을 뒤로 보내는 거리").

- **잰 기록**: 위의 출처와 같은 CMU 모션 캡처의 BVH 변환에서, CMU의 설명이 "walk"인 평범한 걷기를 사람마다 하나씩(7, 8, 16, 35번은 둘) 고른 29명의 33개다. 기록의 이름은 [`../humanoid/arm_reference.py`](../humanoid/arm_reference.py)의 `CLIPS`에 있다. 그 가운데 3개는 0.7 m/s 넘게 걷는 구간이 짧아서 빠지고, 팔을 등 뒤로 모으거나 팔꿈치를 크게 굽힌 4개는 재지만 기준에서 뺀다. 기준은 22명이 걸은 기록 26개의 팔 52개다.
- **넣지 않은 파일**: 받은 BVH는 저장소에 넣지 않았다. `python3 pipeline/humanoid/arm_reference.py <BVH 폴더> pipeline/mocap/arm-swing-reference.json --download`를 실행하면 같은 곳(una-dinosauria/cmu-mocap)에서 받아서 다시 잰다.
- **사용 조건**: 위의 "출처와 사용 조건"과 같다. JSON에는 잰 값만 있고 동작의 기록은 들어 있지 않다.
- **고른 방법 (Claude가 정한 결정)**: 뛰기나 특별한 걸음(뒤로 걷기, 짐을 들고 걷기, 다친 걸음 등)이 아니라 설명이 그냥 "walk"인 기록을 골랐다. 한 사람이 결과를 좌우하지 않도록 사람마다 하나씩 고르고, 기록이 적은 사람만 둘을 넣었다.


## 발끝 각도의 기준값

[`foot-angle-reference.json`](foot-angle-reference.json)은 여러 사람이 걷고 뛸 때 디딘 발의 발끝이 바깥으로 벌어진 각도를 잰 값이다. 주인공의 발끝을 사진 대신 사람들의 범위에 맞출 때 기준으로 썼다([`../README.md`](../README.md)의 "발의 모양과 발끝 각도").

- **잰 기록**: 걷기는 위의 "팔 흔들기의 기준값"과 같은 기록이고, 뛰기는 CMU의 설명이 "run"이나 "jog"인 16개다. 뛰기의 기록 이름은 [`../humanoid/foot_angle_reference.py`](../humanoid/foot_angle_reference.py)의 `RUN`에 있다. 걷기는 0.7~2.0 m/s, 뛰기는 2.0 m/s가 넘는 구간에서 디딘 프레임이 6개 넘는 발만 남아서, 걷기는 27명의 발 61개, 뛰기는 8명의 발 18개다.
- **잰 값**: 발목에서 발볼로 가는 선이 골반이 나아가는 방향에서 바깥으로 벌어진 각도(도)의 발마다의 중앙값이다. 걷기의 중앙값은 0.1도(가운데 절반 -4.5~4.2도), 뛰기는 -4.1도(-7.8~11.0도)다.
- **넣지 않은 파일**: 받은 BVH는 저장소에 넣지 않았다. `python3 pipeline/humanoid/foot_angle_reference.py <BVH 폴더> pipeline/mocap/foot-angle-reference.json --download`를 실행하면 같은 곳에서 받아서 다시 잰다.
- **사용 조건**: 위의 "출처와 사용 조건"과 같다. JSON에는 잰 값만 있고 동작의 기록은 들어 있지 않다.


## 뛰는 사람들의 기준값

[`run-reference.json`](run-reference.json)은 여러 사람이 뛸 때의 팔, 골반, 다리의 지표를 잰 값이다. 주인공의 뛰기를 책의 넓은 범위가 아니라 사람들의 범위에 견줄 때 쓴다.

- **잰 기록**: 위의 출처와 같은 CMU 모션 캡처의 BVH 변환에서, CMU의 설명이 "run"이나 "jog"인 기록이다. 이름은 [`../humanoid/run_reference.py`](../humanoid/run_reference.py)의 `MORE`와 `foot_angle_reference.py`의 `RUN`에 있다. 18개 가운데 15개에서 한 주기를 잘라 낼 수 있었고, 사람은 여섯이다. 기록 대부분이 1.1~1.4초로 짧아서 한 사람에 한두 주기뿐인 기록이 많다.
- **재는 방법**: 주인공을 재는 함수([`../humanoid/gait_metrics.py`](../humanoid/gait_metrics.py))로 그대로 잰다. 기록마다 주기들의 중앙값을, 사람마다 기록들의 중앙값을 내어 한 사람이 한 번만 세어지게 한다.
- **다시 재기**: `python3 pipeline/humanoid/run_reference.py <BVH 폴더> pipeline/mocap/run-reference.json --download --hero pipeline/results/hero/motion-eval.json`. 받은 BVH는 저장소에 넣지 않았다.
- **한계**: 여섯 사람의 10~90%는 거의 가장 작은 사람과 가장 큰 사람이다. 범위라기보다 "이만큼은 사람마다 다르다"는 뜻으로 읽는다.
- **사용 조건**: 위의 "출처와 사용 조건"과 같다. JSON에는 잰 값만 있고 동작의 기록은 들어 있지 않다.
