# 얼굴을 원본에 맞춘 후보 (게임에 넣지 않음)

사용자의 판정을 기다리는 후보의 재료다. 이 폴더는 게임이 가져가지 않는다(`sync_assets.sh`는 위 폴더의 `lady-*`만 복사한다). 채점은 53.2점이다(main 46.4, 0.1.163 39.1). 까닭과 잰 값은 [`wiki/world/lady.md`](../../../../wiki/world/lady.md)의 "얼굴을 원본에 맞추기"에 있다.

| 파일 | 내용 |
|---|---|
| `settings.json` | 모델을 만드는 설정. `pipeline/body/lady.json`에 귀, 콧방울, 머리선, 머리띠, 귓불, 몸의 살빛을 고치는 값을 더한 것 |
| `lady-skin.png` | 오른쪽 살에 오른쪽 영상의 결을 옮긴 살 텍스처(`facedetail.py`를 두 번 돌림). 낮 옷 모델도 함께 쓰는 그림이라, 바꾸면 낮 옷의 얼굴도 같이 바뀐다 |
| `lady-turn-skin.png`, `lady-turn-hair.png` | 각도별 명암 지도. 커밋 `5666bd3`(0.1.104)의 것이다. 오른쪽 두 층이 오른쪽 영상으로 잰 값이다. 사용자가 되돌리게 한 0.1.103과 0.1.104에서 가져온 것은 이 빛뿐이다 |
| `lady-swim-turn.png` | 목의 각도별 명암 지도 |
| `lady-day.json` | 빛의 방향(`swing` 0), 눈머리의 색(`caruncle`), 머리선의 반사(`hair_sheen`)를 고친 값 |
| `hairline-a.npz`, `hairline-b.npz` | 이마의 머리선을 옮기는 양(`hairline.py`) |
| `game.patch` | 필요한 게임 코드의 변경: `skin.gdshader`의 `hair_sheen`, `people.gd`의 목 명암 지도. 사용자의 승인 뒤에 넣는다 |

만드는 법: `python3 pipeline/body/make.py pipeline/results/lady/candidate/settings.json <작업 폴더> <나갈 폴더>`. 그림은 모두 이 저장소의 스크립트가 참고 그림과 영상(`inputs/`)에서 만든 것이다.
