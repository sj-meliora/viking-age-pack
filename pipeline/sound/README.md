# 게임의 소리

시험용 게임의 바람, 물가, 개울, 폭포, 화덕의 소리를 코드로 만든다(이슈 #38). 결과는 [`game/godot/assets/sound/`](../../game/godot/assets/sound)에 들어간다. 게임에서 어떻게 들려주는지는 [`game/README.md`](../../game/README.md)의 "소리"에 있다.

## 출처와 사용 조건

- 모든 소리는 [`make_sounds.py`](make_sounds.py)가 난수와 식으로 만든 것이다. 녹음이나 다른 사람의 에셋은 들어 있지 않다.
- 물방울의 식은 K. van den Doel의 "Physically based models for liquid sounds"(2005)를 따른다.
- 값을 고를 때에는 공개된 녹음 모음(ESC-50, CC BY-NC)과 결의 통계를 견줬다. 녹음은 재는 데에만 쓰고 저장소와 게임에 넣지 않았다.

## 쓰는 법

```sh
python3 pipeline/sound/make_sounds.py                       # 모두 다시 만든다 (약 20초, numpy, scipy, ffmpeg)
python3 pipeline/sound/listen.py <yamnet.tflite> <파일> ...  # 분류기가 무엇으로 듣는지
```

## 소리

| 파일 | 길이 | 내용 |
|---|---|---|
| `wind.ogg` | 23초, 되풀이 | 잔잔할 때 귓가를 스치는 바람과 살랑이는 풀 (양쪽 귀) |
| `gust.ogg` | 17초, 되풀이 | 풀밭을 쓸고 지나가는 센 바람 |
| `brook.ogg` | 19초, 되풀이 | 개울의 물방울과 물살 |
| `falls.ogg` | 29초, 되풀이 | 멀리서 떨어지는 폭포 |
| `shore.ogg` | 28초, 되풀이 | 물가의 바닥에 깔리는 물결 |
| `swash0~6.ogg` | 5.2초, 한 번 | 자갈 위로 밀려왔다 물러나는 물결 하나 |
| `fire.ogg` | 31초, 되풀이 | 화덕의 불과 튀는 불티 |

- **이음매:** 되풀이하는 소리는 둥근 버퍼 위에서 만들어서 끝과 처음이 저절로 이어진다. 이음매의 턱은 모두 보통의 표본 사이의 차이보다 작다.
- **길이:** 서로 나누어떨어지지 않게 해서, 겹쳐 들을 때 같은 조합이 되풀이되지 않게 했다.
