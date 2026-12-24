# 식구의 모델: 아내

입력 그림([`inputs/wife.md`](../../inputs/wife.md))에서 아내의 몸, 머리카락, 옷, 뼈대, 동작을 만들어 게임용 GLB로 내보낸다(이슈 #44, #45, #46). 주인공은 관을 쌓아 몸을 만들었지만(`pipeline/humanoid`), 아내는 MakeHuman의 기본 사람(CC0)을 그림에 맞춰 휜다. 동작을 옮기는 스크립트는 주인공의 것(`pipeline/humanoid/motion.py`)을 그대로 쓴다. 방법과 값은 Claude가 정한 결정이고, 모양과 색, 걷는 모습은 사용자가 판정한다.

```sh
CFG=pipeline/characters/wife.json; OUT=<중간 결과 폴더>; GLB=pipeline/results/wife
python3 pipeline/people/measure.py $CFG $OUT          # 그림의 윤곽과 얼굴의 기준점을 잰다
python3 pipeline/people/fit.py $CFG $OUT              # 기본 사람을 그림에 맞춘다
python3 pipeline/people/hair.py $CFG $OUT             # 땋은 머리, 매듭, 흘러내린 머리
python3 pipeline/people/texture.py $CFG $OUT          # 살과 머리카락의 그림
python3 pipeline/people/cloth.py $CFG $OUT            # 낮 옷의 형태
python3 pipeline/people/cloth_texture.py $CFG $OUT    # 낮 옷의 그림
python3 pipeline/people/rig.py $CFG $OUT              # 뼈대와 가중치, 팔을 내린 자세
python3 pipeline/humanoid/motion.py $CFG $OUT body    # 서기와 걷기
python3 pipeline/people/bake.py $CFG $OUT             # 동작을 프레임마다의 자세로 굽는다
python3 pipeline/people/drape.py $CFG $OUT            # 치마와 머리카락의 움직임을 셈해 뼈에 옮긴다
python3 pipeline/people/export.py $CFG $OUT $GLB      # GLB와 그림, 빠르기
python3 pipeline/people/posed.py $CFG $OUT <그림.jpg> 0,40,90,180 0.86 1.80 400 --clip=walk:0,8,16   # 싼 확인용 그림
```

`rig.py`부터 `drape.py`까지 2분 20초, 나머지는 하나에 1분 안쪽이다. `export.py`에는 `pip install meshoptimizer`가 필요하다. `template.py`는 MakeHuman의 저장소가 있을 때 바탕 메시를 다시 만드는 스크립트이고, 결과가 [`pipeline/templates/makehuman/`](../templates/makehuman)에 들어 있어서 평소에는 돌리지 않는다.

| 파일 | 하는 일 |
|---|---|
| `template.py`, `pose.py` | 기본 사람에 나이, 성별, 체형을 더하고, T 자세로 세운다 |
| `measure.py`, `raster.py`, `fit.py` | 앞, 옆, 뒤의 윤곽과 얼굴의 478개 점에 맞춰 메시를 휜다 |
| `hair.py` | 머리띠처럼 두른 땋은 머리, 뒤통수의 매듭, 등의 가운데까지 흘러내리는 머리 |
| `texture.py`, `cloth_texture.py` | 그림의 색을 메시에 옮기고, 가려진 곳과 손톱, 결을 그린다 |
| `cloth.py` | 속 드레스, 어깨끈 드레스, 어깨끈, 브로치, 가죽신 |
| `rig.py` | 주인공과 같은 이름의 뼈 59개에 치마의 뼈 48개, 머리카락의 뼈 9개를 더한다 |
| `bake.py`, `drape.py` | 치마와 머리카락을 그물로 놓고 몸에 부딪히며 움직이는 것을 셈한 뒤, 뼈의 움직임으로 옮긴다 |
| `export.py` | 삼각형을 줄이고, 색을 게임의 빛에 맞추고, GLB를 쓴다 |
| `preview.py`, `posed.py` | 싼 확인용 그림 |

결과와 잰 값은 [`pipeline/results/wife/README.md`](../results/wife/README.md)에 있다.

## 방법

- **몸:** 얼굴의 기준점은 가운데값 0.32 mm, 몸의 윤곽은 0.2~0.3 mm로 그림과 맞는다. 옷에 가려지는 곳은 굴곡 없이 매끈하게 둔다. 게임에는 얼굴, 목, 두 손만 들어가고, 옷에 가려지는 몸은 넣지 않는다.
- **팔을 내린 자세:** 몸은 T 자세에서 맞추고, 뼈대는 팔을 43도 내린 자세에서 쉰다. 어깨선의 높이를 팔을 내린 그림에 맞췄다. 주인공 때 어깨가 올라가 보이던 까닭이 여기에 있었다.
- **손:** 입력 그림의 손은 손가락을 모두 벌리고 있어서 그대로 두면 걸을 때 뻣뻣해 보인다. 약손가락과 새끼손가락을 가운뎃손가락 쪽으로 모으고, 힘을 뺀 손처럼 조금 굽혔다.
- **걷기의 기록:** 주인공의 걸음을 쓰지 않고 CMU의 `43_01`을 골랐다. 걷기 기록 38개에서 어깨와 골반의 너비의 비, 골반의 기울기, 두 팔의 폭을 재서, 어깨가 가장 좁고(비 1.57) 골반이 여자의 평균(9.4도)에 가깝게(8.8도) 기울고 두 팔을 고르게 흔드는 기록을 골랐다. CMU는 이 사람의 성별을 적지 않았다. 그래서 여자의 기록이라고 말할 수는 없고, 몸의 비례와 걸음새가 가장 가까운 기록이다.
- **치마:** 치마의 앞뒤와 두 겹을 하나의 그물로 놓고, 다리에 부딪히고 무게로 처지고 조금 늦게 따라오는 것을 셈한다. 그 결과를 둘레 12줄, 높이 4칸의 뼈에 옮긴다. 게임은 셈을 하지 않고 뼈만 움직인다.
- **색:** 입력 그림의 색에는 스튜디오의 밝은 빛이 섞여 있어서, 그대로 쓰면 게임의 해 아래에서 얼굴이 하얗게 날아가고 드레스가 지나치게 붉다. 주인공과 나란히 세워 놓고 밝기와 채도를 낮췄다(`wife.json`의 `export.tone`).

## 해 보고 버린 것

- **벌린 손가락을 그대로 두기:** 걷는 동안 손이 갈퀴처럼 보였다.
- **무늬 그림의 빈 곳을 비워 두기:** 줄어든 그림에서 옆 조각의 색이 섞여, 드레스의 등 가운데 이음매에 흰 점선이 보였다. 빈 곳을 가까운 색으로 채우고, 무늬 좌표를 가장자리에서 5화소 안으로 들였다.
- **살의 가장자리 빛:** 주인공에게는 어울리지만, 살빛이 밝은 아내의 얼굴은 하얗게 날아갔다.

## 남은 것

- 서 있기의 첫 자세에서 왼쪽 뒤꿈치가 16 mm 떠 있다. 기록 속의 사람이 몸무게를 옮기는 모습이라 그대로 두었다.
- 소매의 천은 좌우로 뒤집어 이은 그림이라, 아주 가까이에서 보면 마름모무늬가 옅게 보인다.
- 소맷부리와 손목 사이가 조금 벌어져 있다.
- 밤 옷과 낮은 신, 누운 자세는 아직 없다(#45, #47).
