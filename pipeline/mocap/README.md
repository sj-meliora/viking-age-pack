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

어느 구간을 쓰는지는 `motion.py`가 고른다. 걷기와 뛰기는 끝과 처음의 자세가 가장 비슷한 한 주기를 고른다. 서 있기는 발을 옮기지 않는 구간 가운데에서 몸과 고개가 가장 차분하고 끝과 처음이 비슷한 3.5초를 고른다(주인공은 3.24~6.74초). 고른 프레임은 결과의 `analysis.json`의 `motion`에 적는다.

서 있기를 고르고 다듬는 방법 (Claude가 정한 결정):

- **떨림을 거른 뒤에 잰다.** 120 fps의 기록은 프레임 사이의 떨림이 커서, 그대로 속도를 재면 떨림이 차분함의 비용을 지배한다. 0.05초 폭의 가우스 필터로 거른 뒤에 잰다.
- **고개의 움직임을 비용에 넣는다.** 가슴에 대한 머리의 각속도(`head_turn`)와, 창 안에서 고개가 평균 방향에서 가장 멀어진 각도(`head_range`)를 더한다. 처음의 6초는 고개를 옆으로 크게 돌리는 구간을 포함해서, 고리로 돌리면 둘러보는 동작이 매번 반복되어 눈에 띄었다. 그래서 길이도 3.5초로 줄였다.
- **고개의 평균 방향을 앞으로 되돌린다(`head_center`).** 고른 구간에서도 모션 캡처의 사람은 고개를 옆으로 50도쯤 돌린 채 서 있다. 구간 전체에서 머리의 평균 방향이 쉬는 자세의 방향이 되도록, 그 차이를 목과 머리에 절반씩 나누어 되돌린다. 구간 안의 작은 움직임은 그대로 남는다.

뛰기를 바꾼 까닭 (Claude가 정한 결정):

- 처음에 쓴 35_17은 앞에서 보면 두 다리가 X자로 엇갈렸다. 모션 캡처의 원본에서 재 보니, 이 사람이 왼발을 몸의 가운데보다 오른쪽에, 오른발을 왼쪽에 디뎌서 보폭의 너비가 -2.4 cm였다(엇갈려 디딤). 옮기는 과정에서 생긴 것이 아니라 이 기록의 뛰는 버릇이다.
- 같은 사람의 뛰기 10개의 보폭의 너비(cm, 기록 전체에서 디딘 발목의 평균): 35_17 -2.4, 35_18 1.7, 35_19 -1.6, 35_20 -1.6, 35_21 2.0, 35_22 -2.9, 35_23 1.8, 35_24 -0.6, 35_25 4.1, 35_26 -0.9. 빠르기는 모두 3.0~3.4 m/s다.
- 35_25가 가장 넓고, 골반이 옆으로 흔들리는 폭(2.3 cm)도 다른 기록과 비슷해서 곧게 뛴 기록이다. 발꿈치를 더 높이 차올리고 두 발이 모두 뜨는 순간이 있다.

