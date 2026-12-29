# 게임의 소리

시험용 게임의 바람, 물가, 개울, 폭포, 화덕의 소리(이슈 #38)와 발소리, 새, 양, 돼지의 소리(이슈 #42)를 실제 녹음을 다듬어 만든다. 결과는 [`game/godot/assets/sound/`](../../game/godot/assets/sound)에 들어간다. 게임에서 어떻게 들려주는지는 [`game/README.md`](../../game/README.md)의 "소리"에 있다.

## 출처와 사용 조건

| 쓰는 곳 | 만든 사람과 녹음 | 사용 조건 | 바꾼 것 |
|---|---|---|---|
| `wind`, `gust` | felix.blume, [freesound 217506](https://freesound.org/people/felix.blume/sounds/217506/) | CC0 1.0 | 높낮이와 크기를 고르고 되풀이되게 이음. `gust`는 두 배 빠르게 돌린 것을 섞음 |
| `brook` | Yuval, [freesound 197023](https://freesound.org/people/Yuval/sounds/197023/) | CC0 1.0 | 네 토막을 이음 |
| `falls` | gluckose, [freesound 333987](https://freesound.org/people/gluckose/sounds/333987/) | CC0 1.0 | 1.4~1.75배 느리게 돌려 여섯 겹으로 쌓음 |
| `shore`, `swash0~6` | Luftrum, [freesound 48412](https://freesound.org/people/Luftrum/sounds/48412/) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 물결 하나씩 잘라 내고 낮은 소리를 뺌 |
| `breeze0~5` | Wildfire Games, 0 A.D. (`windleaves_10`, `windleaves_11`). https://www.wildfiregames.com/ | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | 느리게 돌려 겹치고, 풀잎이 스치는 녹음(Mito551, 아래)을 잘게 뿌림 |
| `torch` | Wildfire Games, 0 A.D. (`sz11`~`sz15`) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | 다섯 토막을 잇고 높은 소리를 줄임 |
| `torch`의 낮은 소리 | dobroide, [freesound 4211](https://freesound.org/people/dobroide/sounds/4211/) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | 튀는 소리를 누르고 700 Hz 아래만 씀 |
| `fire` | Dynamicell, [freesound 17548](https://www.freesound.org/people/Dynamicell/sounds/17548/) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | 세 토막을 잇고 바닥 잡음을 줄임 |
| `step_path`, `step_grass`, `step_gravel`, `step_wood`에 섞은 흙 밟는 소리와 풀 밟는 소리 | Mito551, minetest-game (`default_dirt_footstep`, `default_grass_footstep`) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | 빠르기를 조금씩 바꿔 여섯으로 나누고, 다른 녹음과 섞음 |
| `step_gravel` | Ali_6868, [freesound 꾸러미 21608](https://freesound.org/people/Ali_6868/packs/21608/) | CC0 1.0 | 한 걸음씩 자르고 흙 밟는 소리를 얹음 |
| `step_wood` | swuing, freesound [38873](https://freesound.org/people/swuing/sounds/38873/), [38874](https://freesound.org/people/swuing/sounds/38874/), [38876](https://freesound.org/people/swuing/sounds/38876/) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | 260 Hz 위를 8 dB 올림 |
| `step_wood` | Erdie, [freesound 41579](https://freesound.org/people/Erdie/sounds/41579/) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | 단단한 바닥을 밟는 소리를 얹음 |
| `step_water` | EminYILDIRIM, [freesound 608663](https://freesound.org/people/EminYILDIRIM/sounds/608663/)과 swuing 38873 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), CC BY 3.0 | 한 걸음씩 자름 |
| `step_snow` | Ryding, [freesound 94337](https://freesound.org/people/Ryding/sounds/94337/) | CC0 1.0 | 한 걸음씩 자름 |
| `bird_*` | kvgarlic, [freesound 156826](https://freesound.org/people/kvgarlic/sounds/156826/) | CC0 1.0 | 울음 열넷을 잘라 냄 |
| `oar_stroke_*`, `hull_lap_*`, `splash_*` | AGFX, [freesound 꾸러미 1253](https://freesound.org/people/AGFX/packs/1253/) (minetest-game의 `default_water_footstep`) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | 빠르기를 바꾸고, 날이 드는 때에 맞게 앞을 자름. 뱃전의 물결은 낮은 쪽을 남김 |
| `oar_creak_*`, `oar_back_0` | Falcet, [freesound 439365](https://freesound.org/people/Falcet/sounds/439365/) | CC0 1.0 | 삐걱이는 자리만 잘라 바탕의 잡음을 줄임 |
| `sail_flap_*` | Clint Bellanger 외, Flare (`inventory_cloth`). https://flarerpg.org/ | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | 천이 스치는 소리를 느리게 돌려 펄럭이는 때마다 놓고, 바람 녹음(위의 freesound 217506)을 같은 모양으로 잘라 밑에 깖 |
| `gull_*` | eleonora_diana, [freesound 345024](https://freesound.org/people/eleonora_diana/sounds/345024/) ("seagul at Arnastapi.wav") | CC0 1.0 | 울음 여섯 마디를 자르고 바람 소리를 줄임 |
| `rain_drops`, `rain_pour` | vibe_crc, [freesound 50056](https://freesound.org/people/vibe_crc/sounds/50056/)과 [50058](https://freesound.org/people/vibe_crc/sounds/50058/) | CC0 1.0 | 낮은 울림과 7 kHz 위를 덜고 이음매를 이음 |
| `oar_drip_*` | Yuval, freesound 197023 (위의 개울) | CC0 1.0 | 높은 소리만 남겨 1초씩 자름 |
| `hit_wood_*`, `hit_axe_*`, `hit_shield_*`, `swing_*`, `bow_loose_*`, `arrow_hit_*` | Wildfire Games, 0 A.D. (`sling_wood`, `lumber_tree`, `shield_wood`, `pike_attack`, `bow_attack`, `arrow_dirt`). https://www.wildfiregames.com/ | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | 필요한 자리만 자르고 빠르기와 높은 소리를 고름 (`make_training.py`) |
| `sheep_*` | Unknown Horizons Team | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | 울음 여섯을 잘라 냄 |
| `pig_*` | MegaGlest (Titus Tscharntke) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | 앞뒤를 자르고 크기를 맞춤 |

**`breeze*.ogg`, `torch.ogg`, `step_{path,grass,gravel,wood}_*.ogg`, `sheep_*.ogg`, `pig_*.ogg`, `sail_flap_*.ogg`는 CC BY-SA 3.0이다.** 다듬은 파일도 같은 조건으로 나눈다. 이 조건은 이 파일들에만 걸리고, 다른 소리나 게임의 코드에는 걸리지 않는 것으로 본다(Claude의 판단이며 법률 검토는 아니다). 제품에 쓸 때에는 조건이 더 가벼운 녹음으로 바꾸는 것을 제안한다.

- 갈매기와 비의 녹음은 소리 자료 묶음 [FSD50K](https://huggingface.co/datasets/Fhrozen/FSD50k)에 든 파일을 받는다. 묶음 전체는 CC BY 4.0이고, 클립마다의 조건은 `metadata/dev_clips_info_FSD50K.json`에 따로 적혀 있다. 이 클립은 CC0다. 이 묶음에는 조건이 저마다인 클립이 섞여 있으므로(갈매기 104개 가운데 CC0 42, CC BY 43, 비상업 18), 쓸 때마다 클립의 줄을 확인한다.
- 다른 녹음은 freesound에서 바로 받지 않고, 우분투 저장소의 `blanket` 0.8.0, `minetest-data` 5.6.1, `cdogs-sdl-data` 2.0.0, `unknown-horizons` 2019.1, `megaglest-data` 3.13.0, `0ad-data` 0.0.26, `flare-game` 1.14 꾸러미에서 받는다. 만든 사람과 조건은 꾸러미의 문서(`SOUNDS_LICENSING.md`, 모드마다의 `README.txt`, `copyright`)에서 옮겼다.
- CC BY와 CC BY-SA인 녹음은 만든 사람을 적어야 쓸 수 있다. 그래서 이 표와 릴리즈의 설명에 이름을 적는다. 소리를 바꾸면 두 곳을 함께 고친다.
- 받은 꾸러미는 저장소에 넣지 않는다. [`make_sounds.py`](make_sounds.py), [`make_life.py`](make_life.py), [`make_boat.py`](make_boat.py)가 받아서 지문(SHA-256)을 확인한다.

## 쓰는 법

```sh
python3 pipeline/sound/make_sounds.py                       # 모두 다시 만든다 (약 20초. 처음에는 0 A.D.의 꾸러미 1.4 GB를 받아 풀 자리 5 GB가 든다. numpy, scipy, ffmpeg, dpkg-deb)
python3 pipeline/sound/make_life.py                         # 발소리와 짐승의 소리 (약 1분, 꾸러미 500 MB를 임시 폴더에 받는다)
python3 pipeline/sound/make_training.py                     # 무술 훈련의 소리 (#68, 처음에는 1.4 GB를 받는다)
python3 pipeline/sound/make_boat.py                         # 배의 소리 (#63, 약 10초)
python3 pipeline/sound/make_gulls.py                        # 원해의 새 떼 (#80, 몇 초)
python3 pipeline/sound/make_rain.py                         # 원해의 비 (몇 초)
python3 pipeline/sound/listen.py <yamnet.tflite> <파일> ...  # 분류기가 무엇으로 듣는지
```

## 소리

| 파일 | 길이 | 내용 |
|---|---|---|
| `wind.ogg` | 12초, 되풀이 | 잔잔할 때의 낮은 바람 (양쪽 귀) |
| `gust.ogg` | 21초, 되풀이 | 겨울에 지나가는 센 바람 |
| `breeze0~5.ogg` | 8~10초, 한 번 | 나뭇잎이 한 번 일었다가 잦아드는 산들바람 |
| `brook.ogg` | 15초, 되풀이 | 돌 사이로 졸졸 흐르는 개울 |
| `falls.ogg` | 21초, 되풀이 | 멀리서 떨어지는 폭포의 낮은 울림 |
| `shore.ogg` | 57초, 되풀이 | 조금 떨어져서 들리는 물가 |
| `swash0~6.ogg` | 5초, 한 번 | 밀려왔다 물러나는 물결 하나 |
| `fire.ogg` | 11초, 되풀이 | 화덕의 장작불 |
| `torch.ogg` | 22초, 되풀이 | 횃불의 작은 불 |
| `step_{grass,path,gravel,wood,water,snow}_*.ogg` | 0.2~0.4초, 한 번 | 한 걸음. 땅마다 다섯에서 일곱 가지 |
| `bird_0~13.ogg` | 1~3초, 한 번 | 작은 새의 울음 하나 |
| `oar_stroke_0~5.ogg` | 1.5초, 한 번 | 노의 날이 물에 들어 물을 미는 소리 |
| `oar_drip_0~3.ogg` | 1초, 한 번 | 날에서 떨어지는 물 |
| `oar_creak_0~2.ogg`, `oar_back_0.ogg` | 0.4~1초, 한 번 | 당길 때와 되돌릴 때 노걸이의 삐걱임 |
| `hull_lap_0~5.ogg` | 1.4초, 한 번 | 뱃전에 닿는 잔물결 하나 |
| `splash_0~2.ogg` | 0.8초, 한 번 | 물고기가 물을 치는 소리 |
| `hit_wood_0~4.ogg`, `hit_axe_0~3.ogg`, `hit_shield_0~2.ogg` | 0.3~0.5초, 한 번 | 말뚝을 치는 목검과 도끼, 방패로 막기 |
| `swing_0~3.ogg`, `bow_loose_0~3.ogg`, `arrow_hit_0~3.ogg` | 0.3~0.9초, 한 번 | 휘두르는 바람, 튕기는 시위, 꽂히는 화살 |
| `sail_flap_0~3.ogg` | 1.2~1.6초, 한 번 | 돛이 두세 번에서 다섯 번 펄럭이는 소리. 줄을 늦추거나 바람을 마주할 때, 올리고 내릴 때 난다 |
| `gull_0~5.ogg` | 1.6~2.3초, 한 번 | 절벽의 갈매기 여러 마리가 겹쳐 우는 한 마디 |
| `rain_drops.ogg`, `rain_pour.ogg` | 9초와 12초쯤, 되풀이 | 방울이 하나하나 들리는 비와 세차게 쏟아지는 비 |
| `sheep_0~5.ogg`, `pig_0~5.ogg` | 0.3~1.7초, 한 번 | 양과 돼지의 울음 하나 |

까마귀는 아직 넣지 않았다. `tuxpaint-stamps`의 갈매기와 까마귀는 GPL-2라서 쓰지 않는다. 새의 녹음은 북아메리카에서 한 것이라, 노르웨이의 새로 바꾸는 것이 낫다.

## 산들바람의 알갱이

0 A.D.의 나뭇잎 녹음은 나무 전체를 멀리서 담은 것이라 잎 하나하나가 들리지 않는다. 1.5~6 kHz에서 0.01초마다 잰 크기의 들쭉날쭉함이 고른 잡음의 1.1배뿐이어서, 그대로 쓰면 잡음으로 들릴 수 있다. 그래서 풀잎이 스치는 녹음을 0.1~0.28초씩 떼어 크기를 따라 뿌렸다. 들쭉날쭉함이 2.3배쯤일 때 분류기의 "나뭇잎 스치는 소리"와 "바람"의 점수가 가장 높았다(0.08, 0.07). 더 거칠면(5배 넘게) "타닥거림"과 "폭발"로 듣는다. 점수가 모두 낮아서, 산들바람으로 들리는지는 사용자의 판정이 필요하다.

## 처음에는 합성했다

첫 판(0.1.81)은 모든 소리를 난수와 식으로 만들었다. 사용자가 "공통적으로 배경에 들리는 지지직거리는 노이즈가 엄청 크고 거슬려"라고 판정해서 버렸다. 바람과 폭포, 물가의 소리가 모두 잡음을 걸러 만든 것이라 빈틈없는 바닥이 늘 깔렸다. 낮은 소리를 못 내는 폰 스피커에서는 그 바닥만 남는다.

## 배의 소리 (#63)

[`make_boat.py`](make_boat.py)가 만들고, 게임의 `boat_sounds.gd`가 낸다. 아래는 모두 Claude가 정한 결정이다.

- **배의 녹음을 통째로 되풀이하지 않는다.** 바탕에 고른 잡음이 깔려 있다. 사용자가 거슬린다고 판정한 것과 같은 종류라서, 소리 하나하나만 잘라 쓴다.
- **삐걱임은 나무로 들리는 자리만 쓴다.** 녹음에는 열네 군데가 있는데, 짧게 자르면 분류기가 대부분을 돼지나 트림으로 들었다. 빠르기 여섯과 거르는 높이 셋을 바꿔 가며 찾았고, 두 자리와 되돌릴 때의 한 자리만 남겼다. 게임에서는 노가 물에 들 때 절반이 안 되게만 난다.
- **뱃전의 물결은 천천히 커지게 자른다.** 처음에는 앞이 급하고 어두워서, 바람이 센 날에 분류기가 "폭발"과 "총소리"로 들었다. 1.4초로 늘리고 높은 소리를 남기고, 둘레의 물결(`swash`)을 작게 섞으니 "배"로 바뀌었다.

| 게임에서 받아 적은 소리 (`--test=sound --spots=…`) | 분류기가 듣는 것 |
|---|---|
| `row`: 잔잔한 날 끝까지 밀어 젓기 | 배 0.43, 노 젓는 배 0.36 |
| `row-gale`: 바람이 센 날 젓기 | 배 0.49, 노 젓는 배 0.38 |
| `drift-gale`: 바람이 센 날 떠 있기 | 배 0.30, 노 젓는 배 0.23 |

듣기 좋은지는 사용자의 판정을 기다린다.

## 갈매기 (#80, Claude가 정한 결정)

아이슬란드 서쪽 아르나르스타피의 절벽에서 녹음한 소리를 쓴다. 게임의 새 떼는 세가락갈매기인데, 그 바닷가에서 가장 흔한 갈매기가 세가락갈매기라고 한다(검색 결과의 요약만 읽었다). 녹음의 설명에는 갈매기라고만 적혀 있어서, 녹음된 새의 종류는 확인하지 못했다.

- **1.3~2초로 길게 자른다.** 울음 하나를 0.7초로 짧게 자르니 분류기가 새로 듣지 못했다(새의 세 항목을 더해 0.1~0.2). 여러 마리가 겹쳐 우는 마디를 통째로 쓰니 0.5~1.4가 되었다.
- **잡음은 덜 지운다.** 바람은 1 kHz 아래에, 울음은 1.7 kHz 위에 있어서 거르기만 해도 대부분 나뉜다. 바닥의 잡음을 세게 지우면 전화벨이나 음악으로 듣는 토막이 생긴다.
- **게임에서 받아 적은 크기 (1.5~7 kHz):** 떼에서 60 m면 꼭대기가 -38 dB로 집의 새소리(-44 dB)보다 조금 크고, 260 m면 물소리 사이로 작게 들린다. 350 m쯤부터 들리기 시작한다. 받아 적는 자리는 `--test=sound --spots=flock-near,flock-far`다.
