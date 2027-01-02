# 영주의 아내를 고치고 견줄 때 쓴 작은 스크립트

만들던 컨테이너의 경로가 그대로 적혀 있다. 새 컨테이너에서는 `sh setup.sh <스크래치 폴더>`를 먼저 돌린다. 꾸러미와 Godot을 갖추고, 스크립트를 `<스크래치 폴더>/lady3d`에 옮기면서 아래의 경로를 바꾸고, 0.1.102를 다시 내서 바이트를 견주고, 게임에서 찍어 `base102.jpg`를 만든다(4코어에서 15분쯤). 손으로 할 때에는 아래의 경로를 새 환경에 맞게 바꾼다. 게임의 결과를 바꾸지 않는 도구다.

| 적힌 경로 | 내용 | 다시 만드는 법 |
|---|---|---|
| `$S/lady3d` (`$L`) | 작업 폴더 | 아무 빈 폴더 |
| `$L/<머리>` | 영상의 크기로 만든 머리 | [`work/head/`](../../../results/lady/work/head)에 [`work/skin.png`](../../../results/lady/work/skin.png), `work/hair.png`, `work/hair.npz`를 더한다 |
| `$L/<뼈대>` | 뼈대까지 끝난 폴더 | [`work/rig/`](../../../results/lady/work/rig) |
| `$L/cam3.npz`, `$O/settled.npz` | 왼쪽, 오른쪽 영상의 장마다의 카메라 | `work/cam3.npz`, `work/cam-right.npz` |
| `$L/b8/f`, `$O/f` | 두 영상을 푼 그림 `001.png`부터 | `inputs/people/lady-face-turn.mp4`, `lady-face-turn-right.mp4`를 푼다 |
| `$S/wt-main` | 시험용으로 따로 꺼낸 작업 트리 | `git worktree add` 뒤에 `game/godot/tools/bootstrap.sh`, `sync_assets.sh` |
| `$S/bench/v/bin/python`, `$S/wife3d/mo_lib` | opencv, moderngl, scikit-image, meshoptimizer가 있는 파이썬 | pip으로 설치 |

| 스크립트 | 하는 일 |
|---|---|
| `retone.py`, `tex.sh` | 형태는 두고 색만 다시 내보낸다 |
| `look.py` | 설정의 `look`을 모델의 json에 옮긴다 |
| `go.sh`, `pair.sh` | 모델을 시험용 게임에 넣고 정한 각도와 시각에서 찍는다. `--shots`의 `photo`는 정면, `photo40`은 왼쪽 44도, `photo78`은 왼쪽 80도, `a-46`은 오른쪽 44도다 |
| `fb.sh` | 찍은 그림을 영상과 견줘 색을 한 번 되먹인다 |
| `pairv.py` | 영상의 장과 게임의 그림을 같은 자리와 크기로 놓고 어긋난 거리와 색을 잰다 |
| `dmap.py` | 원본과 게임의 색 차이를 자리마다 그림으로 그린다 |
| `flat.py` | 내보낸 텍스처를 빛 없이 그려서, 얼룩이 그림에 있는지 빛에서 생기는지 가른다 |
| `eye3.py` | 두 눈을 크게 놓고 견준다 |
| `vers.sh`, `verboard.py` | 지난 판들을 그때의 셰이더로 찍어 같은 틀로 나란히 놓는다 |
| `setup.sh` | 새 컨테이너에서 위의 준비를 한 번에 한다 |
| `side.py`, `frames.json` | 원본과 판들을 [`versions.jpg`](../../../results/lady/versions.jpg)와 같은 틀로 나란히 놓는다: `side.py <출력> noon b102/a:0.1.102 <폴더>:<제목>`. 원본 칸은 `versions.jpg`의 첫 열이고, `frames.json`은 그 그림의 0.1.102 칸을 다시 찍은 0.1.102에서 찾은 자리다 |
| `turncl.py`, `dressed.py`, `pub.sh` | 결과 폴더의 비교 그림을 만든다 |
| `spots.py` | 살 텍스처의 작은 점과 주근깨를 지운 판을 만든다(후보 1, 커밋 5666bd3의 `export.tone.clear`를 그대로 옮김). 사용자가 고르기 전의 비교용이라 내보내기에는 넣지 않았다 |
