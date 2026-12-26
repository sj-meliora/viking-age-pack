# 식구의 모델: 아내

입력 그림([`inputs/wife.md`](../../inputs/wife.md))에서 아내의 몸, 머리카락, 옷(낮 옷과 밤 옷), 뼈대, 동작을 만들어 게임용 GLB로 내보낸다(이슈 #44, #45, #46). 주인공은 관을 쌓아 몸을 만들었지만(`pipeline/humanoid`), 아내는 MakeHuman의 기본 사람(CC0)을 그림에 맞춰 휜다. 동작을 옮기는 스크립트는 주인공의 것(`pipeline/humanoid/motion.py`)을 그대로 쓴다. 방법과 값은 Claude가 정한 결정이고, 모양과 색, 걷는 모습은 사용자가 판정한다.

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
python3 pipeline/people/still.py $CFG $OUT            # 대기 동작의 고개 흔들림을 줄이고 평균을 정면으로 맞춘다 (설정에 still이 있는 인물만)
python3 pipeline/people/drape.py $CFG $OUT            # 치마와 머리카락의 움직임을 셈해 뼈에 옮긴다
python3 pipeline/people/export.py $CFG $OUT $GLB      # GLB와 그림, 빠르기
python3 pipeline/people/posed.py $CFG $OUT <그림.jpg> 0,40,90,180 0.86 1.80 400 --clip=walk:0,8,16   # 싼 확인용 그림
```

밤 옷은 설정 뒤에 `#night`를 붙여 같은 스크립트로 만든다. 몸과 머리카락, 살의 그림은 낮 옷과 같은 것을 쓰므로 `OUT`에서 가져온다. `motion.py`는 주인공의 스크립트라서 `#night`를 모르고, 설정 파일만 준다.

```sh
N=<밤 옷의 중간 결과 폴더>; for f in analysis.json body_t.npz hair.npz tex.npz skin.png hair.png; do cp $OUT/$f $N/; done
python3 pipeline/people/night.py $CFG#night $N            # 밤 옷과 낮은 신의 형태
python3 pipeline/people/cloth_texture.py $CFG#night $N    # 천과 가죽의 그림
python3 pipeline/people/limb.py $CFG#night $N             # 드러나는 아래팔, 종아리, 발의 그림
python3 pipeline/people/rig.py $CFG#night $N; python3 pipeline/humanoid/motion.py $CFG $N body
python3 pipeline/people/bake.py $CFG#night $N; python3 pipeline/people/drape.py $CFG#night $N
python3 pipeline/people/export.py $CFG#night $N $GLB
```

`rig.py`부터 `drape.py`까지 2분 20초, 나머지는 하나에 1분 안쪽이다. `export.py`에는 `pip install meshoptimizer`가 필요하다. `template.py`는 MakeHuman의 저장소가 있을 때 바탕 메시를 다시 만드는 스크립트이고, 결과가 [`pipeline/templates/makehuman/`](../templates/makehuman)에 들어 있어서 평소에는 돌리지 않는다.

| 파일 | 하는 일 |
|---|---|
| `template.py`, `pose.py` | 기본 사람에 나이, 성별, 체형을 더하고, T 자세로 세운다 |
| `align.py` | 새 전신 그림의 크기와 자리를 기준 화면에 맞추고, T 자세에서 벗어난 만큼(팔의 처짐, 굽은 팔꿈치, 잘린 손끝)을 잰다. 새 인물의 그림이 오면 가장 먼저 돌린다 |
| [`proportion.py`](proportion.py) | 그림 도구가 머리를 크게 그린 전신 그림의 비례를 고친다. 머리를 줄이고, 줄어든 만큼 치마를 늘인다. `align.py`보다 먼저 돌린다 |
| `measure.py`, `raster.py`, `fit.py` | 앞, 옆, 뒤의 윤곽과 얼굴의 478개 점에 맞춰 메시를 휜다 |
| `hair.py` | 머리띠처럼 두른 땋은 머리, 뒤통수의 매듭, 등의 가운데까지 흘러내리는 머리 |
| [`crown.py`](crown.py) | 관처럼 두른 땋은 머리와 머리띠, 풀어 내린 긴 머리(영주의 아내). `hair.py`가 설정에 `hair.crown`이 있으면 부른다 |
| `texture.py`, `cloth_texture.py` | 그림의 색을 메시에 옮기고, 가려진 곳과 손톱, 결을 그린다 |
| `cloth.py` | 낮 옷: 속 드레스, 어깨끈 드레스, 어깨끈, 브로치, 가죽신 |
| `night.py`, `limb.py` | 밤 옷: 헐렁한 아마 옷과 낮은 신, 드러나는 팔다리의 그림 |
| `conf.py` | `wife.json#night`처럼 적으면 `wear.night`에 적힌 값을 바탕의 설정에 겹쳐 읽는다 |
| [`stand.py`](stand.py), [`strands.py`](strands.py) | 도는 영상에 맞춘 머리를 옷 입은 전신의 몸에 얹고, 흘러내린 머리를 어깨에 맞게 늘어뜨린다 |
| `rig.py` | 주인공과 같은 이름의 뼈 59개에 치마의 뼈 48개, 머리카락의 뼈 9개를 더한다 |
| `bake.py`, `drape.py` | 치마와 머리카락을 그물로 놓고 몸에 부딪히며 움직이는 것을 셈한 뒤, 뼈의 움직임으로 옮긴다 |
| `export.py` | 삼각형을 줄이고, 색을 게임의 빛에 맞추고, GLB를 쓴다 |
| `preview.py`, `posed.py` | 싼 확인용 그림 |

결과와 잰 값은 [`pipeline/results/wife/README.md`](../results/wife/README.md)에 있다.

## 도는 영상에 장마다 맞추기 (`turn/`)

스크립트마다 하는 일과 읽는 설정의 목록은 [`turn/README.md`](turn/README.md)에 있다.

정면에서 옆까지 도는 영상([`inputs/people/wife-face-turn.mp4`](../../inputs/people/wife-face-turn.mp4))의 장마다 같은 각도로 모델을 그려 견주고, 그 어긋남으로 머리의 형태와 색을 고친다. `texture.py`까지 만든 중간 결과에서 시작하고, 끝나면 `rig.py`부터 다시 돌린다.

```sh
T=pipeline/people/turn; B=<시험대 폴더>       # 영상을 장마다 B/f/001.png로 풀고, 특징점(lm.npz)과 정면의 특징점(ref.npz)을 넣어 둔다
python3 $T/shape.py $CFG $OUT $B            # 윤곽, 특징점, 정면의 턱선으로 형태와 카메라를 푼다
python3 pipeline/people/hair.py $CFG $OUT; python3 $T/hairfit.py $CFG $OUT $B; python3 pipeline/people/hair.py $CFG $OUT
python3 $T/settle.py $CFG $OUT $B --rounds=6   # 이웃한 장끼리 어긋난 만큼 형태와 카메라를 함께 고친다
python3 $T/ear.py $CFG $OUT $B              # 귀의 주름을 영상의 자리로 옮기고, 귀 뒤의 머리카락을 눕힌다
python3 $T/lips.py $CFG $OUT $B             # 두 입술이 만나는 선과 입꼬리를 그림에 맞춘다
python3 $T/front.py $CFG $OUT $B            # 목과 흘러내린 머리 사이의 빈틈을, 영상에서 잰 경계선부터 덮는 면으로 잇는다
python3 pipeline/people/lash.py $CFG $OUT   # 속눈썹을 한 올씩 심는다
python3 $T/ends.py $CFG $OUT                # 머리끝의 높이를 뒷모습의 그림에 맞추고, 안쪽 면은 그보다 위에서 끝낸다
python3 $T/paint.py $CFG $OUT $B            # 영상에서 색을 입힌다. 목 옆처럼 머리카락의 안쪽이 보이는 곳도 그림과 영상에서 옮기고, 어디에서도 보이지 않는 곳만 가닥을 지어낸다
python3 $T/back.py $CFG $OUT $B             # 영상에 없는 뒤와 정수리를 칠한다. 뒤는 옷 입은 뒷모습의 그림에서, 정수리는 새로 그린 가닥으로. 영상이 보는 곳은 건드리지 않는다
for i in 0 1 2 3; do python3 $T/aim.py $CFG $OUT $B --from=$((i*60)) --to=$((i*60+60)) --part=$i & done; wait; python3 $T/aim.py $CFG $OUT $B --join   # 입힌 색으로 장마다의 카메라를 다시 푼다
#   그다음 hairfit까지 마친 형태(ear.py를 돌리기 전에 떠 둔 것)로 돌아가 settle.py --again --rounds=3, ear.py, lips.py, front.py, lash.py, ends.py, paint.py, back.py를 다시 돌린다
python3 $T/score.py $CFG $OUT $B <이름> --step=1 --video   # 장마다의 점수, 비교 그림, 나란히 도는 영상
python3 $T/landmarks.py $B <이름> <face.task>   # 영상과 렌더에서 같은 도구로 이목구비를 찾아 거리(mm)와 부위의 크기를 견준다
```

### 깊이까지 푸는 새 순서 (영주의 아내)

`shape.py`와 `settle.py`까지 끝난 모형에서 시작한다. 카메라의 거리와 머리 전체의 깊이를 영상에서 다시 풀어서, 옆으로 돌 때 머리카락과 귀가 미끄러지던 것을 줄였다.

```sh
python3 pipeline/people/crown.py $CFG $OUT; python3 $T/eyefit.py $CFG $OUT $B; python3 $T/nose.py $CFG $OUT; python3 $T/ear.py $CFG $OUT $B; python3 $T/lips.py $CFG $OUT $B
python3 $T/front.py $CFG $OUT $B; python3 pipeline/people/lash.py $CFG $OUT; python3 $T/ends.py $CFG $OUT
python3 $T/track.py $CFG $OUT $B            # 머리 겉면의 점 1만 5천 개를 장마다 따라가서 카메라를 다시 푼다. 풀 때 쓰지 않은 점의 오차가 줄 때에만 바꾼다
python3 $T/fuse.py $CFG $OUT $B             # 이웃한 장의 시차와 윤곽으로 머리 전체의 깊이를 매끄러운 격자 하나로 고친다
python3 $T/relief.py $CFG $OUT $B           # 얼굴의 잔굴곡, 옆얼굴의 윤곽, 귓바퀴와 귓불, 머리띠의 끝을 맞춘다 (--only=face|ear|band)
python3 $T/paint.py $CFG $OUT $B --only=tex; python3 $T/eyes.py $CFG $OUT $B    # 눈동자의 그림과 장마다의 시선
python3 $T/light.py $CFG $OUT $B            # 카메라에 붙은 빛을 살과 머리카락의 색에서 떼어 낸다
python3 $T/paint.py $CFG $OUT $B --only=skin & python3 $T/paint.py $CFG $OUT $B --only=hair & wait
python3 $T/pinna.py $CFG $OUT $B            # 귀와 그 둘레를 여러 장에서 한꺼번에 다시 칠해서 이음매를 없앤다
python3 $T/back.py $CFG $OUT $B; python3 $T/wrap.py $CFG $OUT $B    # 영상에 없는 뒤와 긴 머리의 겉을 그림에서 이어 칠한다
python3 $T/rear.py $CFG $OUT                # 땋은 머리의 뒤쪽 면을 앞쪽 무늬로 채우고, 뒷머리의 색을 뒷모습의 그림 쪽으로 옮긴다 (한 번만)
python3 $T/mend.py $CFG $OUT $B             # 콧방울의 옆, 턱 밑, 목의 옆처럼 비스듬히만 보인 살의 자국을 둘레의 살로 메운다
python3 $T/grain.py $CFG $OUT $B            # 흘러내린 머리의 물결과 가닥을, 자리마다 가장 똑바로 본 한 장에서 되살린다 (한 번만)
python3 $T/level.py $CFG $OUT $B            # 넓은 자리의 색을 영상에 되먹인다
python3 $T/mirror.py $CFG $OUT              # 영상에 찍히지 않은 오른쪽 옆면을 왼쪽을 뒤집어 채운다 (한 번만)
python3 $T/level.py $CFG $OUT $B --only=hair; python3 $T/front.py $CFG $OUT $B --tuck      # 머리카락의 색만 다시 맞추고, 귀 뒤로 삐져나온 가장자리를 넣는다 (맨 마지막에 한 번만)
python3 $T/throat.py $CFG $OUT $B              # 목과 어깨의 살을 살인 화소만으로 다시 칠하고, 목 옆의 머리카락 판을 잘라 낸다 (한 번만)
python3 $T/lobe.py $CFG $OUT                   # 뒤집힌 귓불의 면을 편다 (한 번만)
python3 $T/hollow.py $CFG $OUT                 # 콧구멍, 눈머리, 귀 옆의 머리카락처럼 영상이 못 본 오목한 곳을 칠한다 (한 번만)
python3 pipeline/people/lash.py $CFG $OUT      # 색까지 만든 뒤에 다시 돌리면 위아래 속눈썹의 색을 따로 칠한다
python3 $T/axis.py $CFG $OUT                   # 코를 얼굴의 가운데선으로 옮긴다 (한 번만)
python3 $T/lids.py $CFG $OUT $B                # 눈꺼풀의 가장자리를 정면의 큰 그림에서 읽은 윤곽에 붙인다 (한 번만)
python3 $T/hollow.py $CFG $OUT --only=pit; python3 pipeline/people/lash.py $CFG $OUT; python3 $T/eyes.py $CFG $OUT $B; python3 $T/level.py $CFG $OUT $B --near
python3 $T/front.py $CFG $OUT $B --inner       # 목 옆 머리의 안쪽 면을 만든다
python3 $T/hold.py $CFG $OUT $B                # 귀와 흘러내린 머리 사이의 구멍을 막는다 (한 번만)
python3 pipeline/people/ribbon.py $CFG $OUT    # 머리띠의 무늬를 가까이서 찍은 사진에서 다시 입힌다
python3 $T/jaw.py $CFG $OUT $B                 # 귀 앞의 볼과 턱의 윤곽을 정면 사진에서 읽은 선에 맞춘다
python3 $T/bib.py $CFG $OUT $B                 # 목의 앞쪽과 턱 밑을 가까이서 찍은 사진에서 칠한다
python3 $T/pore.py $CFG $OUT $B                # 눈썹의 털, 살결, 입술의 주름을 가까이서 찍은 사진에서 옮기고, 턱선 둘레의 튀는 밝기를 고른다
python3 $T/plait.py $CFG $OUT $B               # 땋은 머리의 앞쪽과 얼굴 옆의 머리카락을 가까이서 찍은 사진에서 다시 그린다
python3 $T/throat.py $CFG $OUT $B              # 턱 밑에서 목으로 꺾이는 모서리를 영상의 옆윤곽에 맞추고, 머리와 목의 텍스처가 만나는 띠의 얼룩을 잇는다
python3 $T/edge.py $CFG $OUT $B                # 턱 끝에서 귀 밑까지의 선을 영상 여섯 장과 정면 사진에 한꺼번에 맞춘다
python3 $T/under.py $CFG $OUT $B               # 턱선 둘레의 살을 영상에서 다시 칠한다 (한 번만)
python3 $T/seat.py $CFG $OUT                   # 머리띠 앞의 검은 줄을 앞머리의 결로 다시 칠하고, 머리카락을 띠에 닿게 올린다 (한 번만)
python3 $T/lips.py $CFG $OUT $B --paint        # 두 입술이 맞닿는 선을 정면 사진의 자리로 옮기고, 보이는 입술을 사진의 화소로 다시 칠한다
python3 $T/profile.py $CFG $OUT $B             # 옆얼굴의 윤곽을 높이마다 영상의 열네 장에 맞춘다 (--measure는 재기만 한다)
python3 $T/wing.py $CFG $OUT                   # 콧구멍의 선과 콧방울의 주름을 영상에서 읽은 자리로 옮긴다 (한 번만, --measure는 재기만 한다)
python3 $T/nosepaint.py $CFG $OUT $B           # 코와 인중을 새 형태 위에 영상의 화소로 다시 칠한다
python3 $T/reseat.py $CFG $OUT                 # 귀를 지금의 카메라에 다시 맞춘다 (한 번만, --measure는 재기만 한다)
python3 $T/pinna.py $CFG $OUT $B --skin       # 옮긴 귀의 살만 다시 칠한다
python3 $T/bandfit.py $CFG $OUT $B            # 머리띠의 앞 가장자리를 영상의 여러 장에 맞춘다 (한 번만, --measure는 재기만 한다)
python3 $T/lock.py $CFG $OUT $B               # 귀 밑의 머리 다발을 영상의 자리로 내고, 다발과 땋은 머리의 뒤쪽, 머리띠 옆의 두피를 다시 칠한다 (한 번만, --paint는 칠하기만 한다)
python3 $T/tuck.py $CFG $OUT                  # 옆에서 본 뒷머리의 윤곽을 영상에 맞춘다 (한 번만)
python3 $T/lidpaint.py $CFG $OUT $B          # 윗눈꺼풀의 줄무늬와 눈꼬리의 얼룩을 고르고, 눈꺼풀의 자리를 lidmask.npz에 남긴다 (한 번만)
python3 $T/canthus.py $CFG $OUT             # 눈꼬리 바깥의 절벽을 매끈하게 잇고, 눈머리에서 눈알을 뚫은 살을 뒤로 민다 (한 번만)
python3 pipeline/people/lash.py $CFG $OUT     # 속눈썹을 새 눈꺼풀에 다시 심는다
python3 $T/symm.py $CFG $OUT                 # 왼쪽의 형태를 오른쪽에 옮긴다. 한 번만 돌린다
python3 $T/braidback.py $CFG $OUT            # 오른쪽 땋은 머리를 뒤로 물리고 머리띠를 그만큼 넓힌다. 한 번만 돌린다
python3 $T/rearfit.py $CFG $OUT <왼쪽 영상의 폴더>:<카메라.npz> <오른쪽 영상의 폴더>:<카메라.npz>      # 뒤통수의 오른쪽을 맞춘다. 한 번만 돌린다
# 옷 입은 몸에 얹은 뒤(stand.py), 옷을 만들기 전에
python3 $T/fringe.py $CFG $OUT $B              # 앞에서 본 옆머리의 바깥선을, 영상에서 오려 낸 가닥의 판으로 만든다
python3 $T/rootshade.py $CFG $OUT              # 귀 뒤에서 앞으로 드러난 머리카락 안쪽 면의 가장자리를 떼고, 바깥 면의 맨 윗줄에 옅은 그늘을 드리운다 (한 번만)
python3 $T/tips.py $CFG $OUT                   # 머리끝의 색과 모양을 뒤와 옆의 사진에서 가져오고, 안쪽에 세로판을 세워 옆에서 본 두께를 낸다
python3 $T/score.py $CFG $OUT $B <이름> --light    # 떼어 낸 빛을 다시 입혀서 채점한다
```

#### 게임 화면에서 맞추기

시험대에서 맞은 색도 게임의 해와 톤 매핑을 지나면 달라진다. 그래서 게임이 찍은 그림을 영상과 점마다 견주고, 다른 만큼을 내보낼 때 텍스처에 곱한다.

```sh
# game/godot에서: 사진과 같은 자리에서 찍는다. --dump=1이 카메라와 뼈의 자리를 함께 적는다
sh tools/godot.sh --resolution 2340x1080 --fixed-fps 30 -- --test=face --scale=1.0 --out=<그림 폴더> --scenes=noon,cloud,late --shots=photo,photo40,photo78 --dump=1
python3 $T/ingame.py $CFG $OUT <영상을 푼 폴더> $GLB <그림 폴더> pipeline/results/lady/work/gain.npz     # 재고, 배율을 쌓는다 (--measure는 재기만)
python3 $T/gainjaw.py $CFG $OUT pipeline/results/lady/work/gain.npz     # 턱선 둘레의 배율을 고르게 해서, 목의 그늘이 볼에 얼룩으로 남지 않게 한다
python3 $T/fine.py $CFG $OUT $GLB <그림 폴더> pipeline/results/lady/work/fine.npz     # 얼굴 가운데(눈, 코, 입, 앞볼)를 텍스처의 화소마다 정면 사진에 맞춘다. ingame.py는 자리를 묶어 고쳐서 가는 줄이 남는다
python3 pipeline/people/export.py $CFG $RIG $GLB                                                      # 쌓인 배율을 곱해 다시 내보낸다. 두세 번 되풀이한다
# 위의 되풀이가 끝난 뒤에: 고개를 돌릴 때의 명암을 각도마다 맞춘다
python3 $T/angle.py $CFG $OUT <영상을 푼 폴더> $GLB <그림 폴더> pipeline/results/lady/work/angle.npz    # 정면, 44도, 80도에서 남은 차이를 지도로 쌓는다
python3 $T/angle.py $CFG $OUT <오른쪽 영상의 폴더> $GLB <그림 폴더> pipeline/results/lady/work/angle.npz --right      # CAM에 오른쪽 카메라를 준다. 오른쪽에서 찍은 그림(a-46, a-73.5)과 견줘 오른쪽의 두 층을 쌓는다
python3 $T/angle.py $CFG --write pipeline/results/lady/work/angle.npz $GLB                                # 지도를 그림 두 장(<이름>-turn-skin.png, -hair.png)으로 낸다
python3 $T/rankcurve.py $CFG $OUT <영상을 푼 폴더> $GLB <그림 폴더> pipeline/results/lady/work/gain.npz       # 귀, 땋은 머리, 머리띠의 색을 자리가 아니라 밝기의 순위로 맞춘다
# 영상에 찍히지 않은 오른쪽: 머리의 형태(정점의 짝과 무늬 좌표)가 바뀔 때마다 다시 만든다
python3 $T/plate.py $CFG $OUT <영상을 푼 폴더> $GLB <게임의 정면 그림> pipeline/results/lady/work/plate.npz       # 정면의 옆머리 윤곽을 맡은 반투명한 판의 밝기를 사진에 맞춘다. 이 판은 시험대의 모형에 없어서 ingame.py가 재지 못한다
python3 $T/twin.py $CFG $OUT pipeline/results/lady/work/twin.npz                                          # 다 맞춘 왼쪽의 색을 오른쪽에 뒤집어 옮기는 지도. export.py가 색의 마지막에, angle.py --write가 명암의 지도에 쓴다
python3 $T/right.py $CFG $OUT <오른쪽 영상의 폴더> $GLB pipeline/results/lady/work/right.npz               # 머리띠의 무늬와 머릿결을 오른쪽 영상에서 가져온다. $GLB는 tone.right 없이 내보낸 것이어야 한다. export.py가 색의 맨 끝에 쓴다
python3 $T/mane.py $CFG $OUT pipeline/results/lady/work/mane.npz                                          # 뒤를 향한 머리카락의 자리. export.py(export.tone.mane)가 그 자리의 채도만 뒷모습 사진에 맞추고, 땋은 관의 뒤쪽 면을 밝힌다
```

- 배율은 셋이다. 자리마다의 배율(넓게 번지게 해서 정면과 옆이 만나는 곳에 선이 서지 않게 한다), 밝기의 단계마다의 곡선(`turn.ingame.curve`), 홍채와 흰자의 두 값(`turn.ingame.eye`).
- [`weave.py`](weave.py): 가까이서 찍은 사진의 모직 올을 이음매 없는 무늬로 만들어, 둘째 무늬 좌표로 옷에 겹친다(`weave`).
- `export.lidwall`: 눈꺼풀의 가장자리에서 눈알까지 벽을 세워, 옆에서 볼 때 눈꼬리로 머리의 속이 보이지 않게 한다. `deep`은 벽의 깊이, `from`과 `full`은 눈의 가운데에서 바깥으로 벽이 시작되고 다 서는 자리(m)다.
- `export.wisps`: 속눈썹 한 올을 이 수만큼의 마디로 굽힌 띠로 만든다. 게임은 `look.lash_root`(뿌리의 반폭 m, 화면에서 붙드는 폭 화소)가 있으면 `shaders/lash.gdshader`로 그린다. 둘은 함께 써야 한다.
- `export.slide`: 삼각형을 줄이면 무늬가 그물을 따라 밀려서 머리카락의 결이 잘게 꺾인다. 줄이기 전의 그물에서 같은 자리의 색을 찾아 그림을 옮겨 그린다.
- `export.tone.lid`는 눈꺼풀 둘레에서 원본보다 진한 색을 누르고, 푸르스름해진 안쪽 면에는 살의 색조를 돌려준다. 되먹임이 쌓이면서 테두리와 접힌 선은 주황빛 실선이, 안쪽 면은 눈알의 색이 되었다.
- `export.tone.under`는 안쪽 머리카락의 아래 끝을 채운다. 사진에서는 어깨에 가려진 자리라 살색이 찍혔고, 게임에서는 어깨 위의 주황빛 조각으로 보였다. 머리카락이 찍힌 자리를 뒤집어 잇는다.
- `export.tone.shade`는 귀 뒤와 땋은 머리 밑에서 시작하는 머리카락에 그늘을 드리운다. 이 자리는 원본에서 그늘인데, 게임에서는 해를 바로 받아 하얀 쐐기로 보였다.
- `export.tone.band`는 가슴의 은빛 띠를, `export.tone.coin`은 은화를 따로 맞춘다. 드레스의 밝은 색을 누르는 단계(`soft`)를 띠까지 거치게 하면 무늬가 바래고, 은화는 매끈해서 해를 받으면 하얗게 뜬다.
- `export.tone.corner`는 입꼬리의 점들을 둘레의 색으로 고르게 하고, `export.tone.flush`는 정면에서 사진과 색이 다른 자리(창백한 이마와 콧등, 누런 눈꺼풀)의 밝기와 색조를 옮기고, `export.tone.tear`는 검게 찍힌 눈머리를 살빛으로 끌어올리고, `export.tone.nostril`은 콧구멍의 안을 고른 짙은 색으로, 그 둘레를 살색으로 칠하고, `turn.twin.nose`는 콧방울과 코의 옆면을 면의 방향에 따라 왼쪽에서 옮긴다.
- `export.tone.bib`는 깃 위의 살에서 넓은 색 얼룩을 지우고, 턱 밑과 가슴의 밝기를 사진에 맞춘다. 결과 굴곡의 그늘은 그대로 둔다.
- `beads.py <설정> <뼈대 폴더>`는 육각형 구슬을 아홉 각으로 늘린다. `rig.py` 다음, `export.py` 앞에 부른다.
- `rootshade.py`는 삼각형을 떼므로, 돌린 뒤에는 `export.py`로 GLB를 다시 내야 한다. `plate.py`는 색만 바꾼다.
- 손은 도는 영상에 없어서 되먹임을 받지 못한다. `export.tone.hand`에 텍스처의 칸, 세 색에 곱하는 값, 결의 배율을 적는다. 게임의 한낮에서 잰 손과 전신 그림의 손을 견줘 정한다.
- 옷의 색(`export.tone.cloth`, `gold`, `other`, `ribbon.collar.tone`)은 게임의 한낮에 앞에서 찍은 그림과 전신 그림을 같은 자리에서 견줘 정한다. 텍스처를 그림과 같은 값으로 두면 해 아래에서 두 배쯤 밝게 나온다.
- `turn.rankcurve.*.level`이 `all`이면 그 자리의 밝기를 정면만이 아니라 모든 각도에서 함께 맞춘다. 머리띠는 정면만 보고 밝혔다가 옆에서 새파랗게 되어서 바꿨다.
- 게임 쪽의 값은 설정의 `look`에 적는다: `portrait`(앞빛의 세기), `wide`, `soft`, `ao`, `lift`, `under_tint`, `deep`(가장 어두운 머리카락의 바탕색), `lash`(속눈썹의 색과 짙은 정도). 적지 않은 인물은 옛 모습 그대로다.
  - 눈: `glint`(맺힌 빛의 자리, 크기, 세기)와 `glint_soft`(가장자리의 부드러움), `glint_turn`(비스듬히 볼 때 맺힌 빛이 사라지는 범위), `veil`(비스듬히 볼 때 눈동자에 끼는 옅은 잿빛), `iris_turn`(비스듬히 볼 때 눈동자를 줄이는 몫), `eye_ball`(그림의 가로와 세로 반지름, 공의 반지름, 깊이의 눈금, mm). `eye_ball`을 적으면 `export.py`가 눈알의 깊이를 정점 색에 적고, 셰이더가 눈동자를 반듯한 공 위에 그린다. `glint_roll`은 고개를 돌릴 때 맺힌 빛이 미끄러지는 정도, `corner_far`는 먼 쪽 눈의 눈꼬리 그늘을 덜어 내는 정도다.
  - 귀: `ear`(그림에서의 자리와 크기), `ear_other`(오른쪽 귀의 어긋남). 이 자리에는 비스듬한 면의 그늘을 걸지 않는다.
  - 비스듬한 면의 그늘: `fall`, `fall_tint`, `fall_neck`. 머리카락: `hair_sun`, `hair_dim`, `hair_inner`(흘러내린 머리의 안쪽 면을 어둡게 하는 몫).
  - `turn_at`은 `angle.py --write`가 적는다. 오른쪽의 두 층은 오른쪽 영상에서 잰 것이 있으면 그것을 쓰고, 없으면 왼쪽에서 본 모습을 뒤집은 모습이 되게 셈한다. 뒤집어 셈할 때에는 텍스처를 다시 낸 다음에 돌린다.
  - `strand_fade`는 정면의 윤곽만 맡는 머리 가장자리의 판을 옅게 하기 시작하는 각과 다 없애는 각이다. `cloth_bounce`는 그늘진 옷이 되받는 빛의 [천의 색을 띠는 몫, 잔털이 흩는 몫]이고, `cloth_away`는 해를 등진 면에서 그 두 몫에 곱하는 값이다. 볕이 드는 앞쪽의 색을 건드리지 않고 뒤쪽만 밝힌다.
  - `eye_deep`은 눈에서 가장 어두운 자리의 바탕색이고, `eye_side`는 `eye_dim`(비스듬히 볼 때 눈알을 어둡게 하는 몫)이 드는 각의 범위(정면 쪽을 보는 정도의 코사인)다.
  - `ear_flat`은 귀의 [빛을 고르게 하는 몫, 왼쪽 귀가 보는 방향 셋]이고, `ear_satur`는 귀에서만 쓰는 채도다. `inner_color`는 머리카락 안쪽 면의 [색 셋, 덮는 몫]이다. `caruncle`은 눈머리의 붉은 살로, 흰자에 곱하는 [색 셋, 세기]다.

- `tail.py`는 `settle.py`가 마지막 장들의 카메라를 밀어 놓았을 때 한 번만 쓴다. `track.py`를 돌리면 필요 없다.
- `depth.py`는 `track.py`, `fuse.py`, `relief.py`가 함께 쓰는 함수의 모음이다.
- 카메라나 형태를 바꾸면 `light.npz`와 `gaze.npz`를 다시 풀어야 한다.

- **필요한 것:** `moderngl`과 EGL(소프트웨어 렌더러로 된다), `opencv-python-headless`. 특징점은 MediaPipe로 재었고, 모델은 repo에 넣지 않는다.
- **합격선 (Claude가 정한 결정):** 얼굴선 0.7 mm, 머리선 1.5 mm, 목선(목의 살이 머리카락으로 바뀌는 자리) 2.0 mm, 이목구비 1.0 mm, 살의 색 4.0, 머리카락의 색 6.0, 결 0.5. 지금의 점수와 남은 문제는 [`wiki/method/turntable-bench.md`](../../wiki/method/turntable-bench.md)에 있다.

## 방법

- **몸:** 얼굴의 기준점은 가운데값 0.32 mm, 몸의 윤곽은 0.2~0.3 mm로 그림과 맞는다. 옷에 가려지는 곳은 굴곡 없이 매끈하게 둔다. 낮 옷의 모델에는 얼굴, 목, 두 손만, 밤 옷의 모델에는 거기에 아래팔, 종아리, 발만 들어간다. 옷에 가려지는 몸은 넣지 않는다.
- **팔을 내린 자세:** 몸은 T 자세에서 맞추고, 뼈대는 팔을 43도 내린 자세에서 쉰다. 어깨선의 높이를 팔을 내린 그림에 맞췄다. 주인공 때 어깨가 올라가 보이던 까닭이 여기에 있었다.
- **손:** 입력 그림의 손은 손가락을 모두 벌리고 있어서 그대로 두면 걸을 때 뻣뻣해 보인다. 약손가락과 새끼손가락을 가운뎃손가락 쪽으로 모으고, 힘을 뺀 손처럼 조금 굽혔다.
- **걷기의 기록:** 주인공의 걸음을 쓰지 않고 CMU의 `43_01`을 골랐다. 걷기 기록 38개에서 어깨와 골반의 너비의 비, 골반의 기울기, 두 팔의 폭을 재서, 어깨가 가장 좁고(비 1.57) 골반이 여자의 평균(9.4도)에 가깝게(8.8도) 기울고 두 팔을 고르게 흔드는 기록을 골랐다. CMU는 이 사람의 성별을 적지 않았다. 그래서 여자의 기록이라고 말할 수는 없고, 몸의 비례와 걸음새가 가장 가까운 기록이다.
- **치마:** 치마의 앞뒤와 두 겹을 하나의 그물로 놓고, 다리에 부딪히고 무게로 처지고 조금 늦게 따라오는 것을 셈한다. 그 결과를 둘레 12줄, 높이 4칸의 뼈에 옮긴다. 게임은 셈을 하지 않고 뼈만 움직인다.
- **밤 옷 (#45):** 어깨와 소매는 몸의 메시를 천의 두께만큼 띄워서 만들고, 가슴 아래는 그림에서 읽은 폭의 고리로 만들어 한 장으로 잇는다. 몸에 붙지 않고 가슴에서 곧게 떨어지는 옷이다. 아랫단은 그림에서 종아리의 가운데에 있다. 바닥 가까이는 그림에서 2~3 cm 높게 보이므로 그만큼 되돌렸다.
- **밤에 신는 신 (Claude가 정한 결정):** 걸을 때 신을 신는 것은 사용자가 정했다. 그림은 맨발이라서, 낮의 가죽신을 복사뼈 아래에서 잘라 끈 없이 꿰는 낮은 신으로 만들었다. 발은 따로 된 메시라서, 신을 벗는 동작(#47)에서 신과 바꿔 보이면 된다.
- **색:** 입력 그림의 색에는 스튜디오의 밝은 빛이 섞여 있어서, 그대로 쓰면 게임의 해 아래에서 얼굴이 하얗게 날아가고 드레스가 지나치게 붉다. 주인공과 나란히 세워 놓고 밝기와 채도를 낮췄다(`wife.json`의 `export.tone`).

## 해 보고 버린 것

- **벌린 손가락을 그대로 두기:** 걷는 동안 손이 갈퀴처럼 보였다.
- **무늬 그림의 빈 곳을 비워 두기:** 줄어든 그림에서 옆 조각의 색이 섞여, 드레스의 등 가운데 이음매에 흰 점선이 보였다. 빈 곳을 가까운 색으로 채우고, 무늬 좌표를 가장자리에서 5화소 안으로 들였다.
- **앞섶의 트임으로 살을 보이기:** 그림에는 끈으로 여민 트임 사이로 살이 가늘게 보인다. 게임의 거리에서는 분홍색 넥타이처럼 보여서, 맞닿아 그늘진 천으로 바꿨다.
- **밤 옷의 윗부분과 몸통을 따로 칠하기:** 두 그림이 만나는 가슴 아래에 가로줄이 보였다. 만나는 곳의 모양을 한 장으로 펴고, 양쪽의 색을 가운데 값으로 맞췄다.
- **살의 가장자리 빛:** 주인공에게는 어울리지만, 살빛이 밝은 아내의 얼굴은 하얗게 날아갔다.

## 남은 것

- 서 있기의 첫 자세에서 왼쪽 뒤꿈치가 16 mm 떠 있다. 기록 속의 사람이 몸무게를 옮기는 모습이라 그대로 두었다.
- 소매의 천은 좌우로 뒤집어 이은 그림이라, 아주 가까이에서 보면 마름모무늬가 옅게 보인다.
- 소맷부리와 손목 사이가 조금 벌어져 있다.
- 누운 자세와 신을 벗는 동작은 아직 없다(#47).
