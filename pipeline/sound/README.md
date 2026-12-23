# 게임의 소리

시험용 게임의 바람, 물가, 개울, 폭포, 화덕의 소리를 실제 녹음을 다듬어 만든다(이슈 #38). 결과는 [`game/godot/assets/sound/`](../../game/godot/assets/sound)에 들어간다. 게임에서 어떻게 들려주는지는 [`game/README.md`](../../game/README.md)의 "소리"에 있다.

## 출처와 사용 조건

| 쓰는 곳 | 만든 사람과 녹음 | 사용 조건 | 바꾼 것 |
|---|---|---|---|
| `wind`, `gust` | felix.blume, [freesound 217506](https://freesound.org/people/felix.blume/sounds/217506/) | CC0 1.0 | 높낮이와 크기를 고르고 되풀이되게 이음. `gust`는 두 배 빠르게 돌린 것을 섞음 |
| `brook` | Yuval, [freesound 197023](https://freesound.org/people/Yuval/sounds/197023/) | CC0 1.0 | 네 토막을 이음 |
| `falls` | gluckose, [freesound 333987](https://freesound.org/people/gluckose/sounds/333987/) | CC0 1.0 | 1.4~1.75배 느리게 돌려 여섯 겹으로 쌓음 |
| `shore`, `swash0~6` | Luftrum, [freesound 48412](https://freesound.org/people/Luftrum/sounds/48412/) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 물결 하나씩 잘라 내고 낮은 소리를 뺌 |
| `fire` | Dynamicell, [freesound 17548](https://www.freesound.org/people/Dynamicell/sounds/17548/) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | 세 토막을 잇고 바닥 잡음을 줄임 |

- 녹음은 freesound에서 바로 받지 않고, 우분투 저장소의 `blanket` 0.8.0과 `minetest-data` 5.6.1 꾸러미에서 받는다. 만든 사람과 조건은 두 꾸러미의 문서(`SOUNDS_LICENSING.md`, 모드마다의 `README.txt`)에서 옮겼다.
- CC BY인 두 녹음은 만든 사람을 적어야 쓸 수 있다. 그래서 이 표와 릴리즈의 설명에 이름을 적는다. 소리를 바꾸면 두 곳을 함께 고친다.
- 받은 꾸러미는 저장소에 넣지 않는다. [`make_sounds.py`](make_sounds.py)가 받아서 지문(SHA-256)을 확인한다.

## 쓰는 법

```sh
python3 pipeline/sound/make_sounds.py                       # 모두 다시 만든다 (약 20초, numpy, scipy, ffmpeg, dpkg-deb)
python3 pipeline/sound/listen.py <yamnet.tflite> <파일> ...  # 분류기가 무엇으로 듣는지
```

## 소리

| 파일 | 길이 | 내용 |
|---|---|---|
| `wind.ogg` | 12초, 되풀이 | 잔잔할 때의 낮은 바람 (양쪽 귀) |
| `gust.ogg` | 21초, 되풀이 | 지나가는 센 바람 |
| `brook.ogg` | 15초, 되풀이 | 돌 사이로 졸졸 흐르는 개울 |
| `falls.ogg` | 21초, 되풀이 | 멀리서 떨어지는 폭포의 낮은 울림 |
| `shore.ogg` | 57초, 되풀이 | 조금 떨어져서 들리는 물가 |
| `swash0~6.ogg` | 5초, 한 번 | 밀려왔다 물러나는 물결 하나 |
| `fire.ogg` | 11초, 되풀이 | 화덕의 장작불 |

## 처음에는 합성했다

첫 판(0.1.81)은 모든 소리를 난수와 식으로 만들었다. 사용자가 "공통적으로 배경에 들리는 지지직거리는 노이즈가 엄청 크고 거슬려"라고 판정해서 버렸다. 바람과 폭포, 물가의 소리가 모두 잡음을 걸러 만든 것이라 빈틈없는 바닥이 늘 깔렸다. 낮은 소리를 못 내는 폰 스피커에서는 그 바닥만 남는다.
