# 레이드 배의 노 젓는 사람

레이드 배([`pipeline/structures/raidship.py`](../structures/raidship.py))에서 노를 젓는 스물여섯 사람의 모델과 동작을 만든다. (#64, Claude가 정한 결정)

서른 명을 주인공의 모델로 그리면 가벼운 판으로도 64만 삼각형이다. 그래서 1,257 삼각형짜리 사람 하나를 만들고, 노 젓는 동작을 그림에 구워 두고, 셰이더가 사람마다 제 때를 읽게 했다. 게임은 뼈대를 셈하지 않는다.

## 만드는 순서

```sh
# 1. 주인공의 가벼운 모델을 줄이고 색을 한 장에 옮긴다 (약 20초)
python3 pipeline/crew/rower.py pipeline/results/hero/outfit/hero-outfit-lod.glb /tmp/crew
# 2. 낚싯배의 노 젓는 자세를 입혀 꼭짓점이 간 자리를 굽는다 (약 10초, 화면 없이). game/godot에서 돌린다
godot --headless --path . -- --test=bakecrew --bare=1 --src=/tmp/crew/rower.glb --out=/tmp/crew
# 3. 배의 모델
python3 pipeline/structures/raidship.py /tmp/crew
```

`rower-color.png`, `crew.bin`, `crew.json`, `raidship.glb`, `raidship.json`을 [`pipeline/results/raid/`](../results/raid)에 넣고, `game/godot/tools/sync_assets.sh`로 게임에 가져온다. `rower.glb`는 굽는 데에만 쓰므로 저장소에 넣지 않는다.

## 구운 것

- `crew.bin`(1.3 MB): UV, 꼭짓점의 색, 삼각형, 자리(16비트 소수), 법선(8비트)을 이어 붙인 것이다. 크기는 `crew.json`에 있다. 그림의 가로는 꼭짓점, 세로는 때다.
- 동작은 셋이다: 날을 낮게 든 젓기, 높게 든 젓기(각각 32장), 노를 거두고 쉬기(8장). 물결에 따라 앞의 둘 사이를 이어서, 손이 노에서 떨어지지 않은 채로 날이 물을 따라간다.
- 꼭짓점의 색 R은 튜닉, G는 바지와 각반, B는 고개를 따라 도는 몫이다. 색 그림의 알파는 1에서 머리카락과 수염의 몫을 뺀 것이다. 게임이 이것으로 사람마다 옷과 머리카락의 색을 바꾼다.
- 꼭짓점의 색 A는 사람마다 다르게 바꿀 자리다: 1~79는 모자의 가장자리에서 잰 거리, 96~160은 턱수염, 176~255는 묶은 머리다. 셰이더가 이것으로 모자를 씌우고, 수염을 기르고, 묶은 머리를 거둔다. 얼굴의 폭과 길이, 살빛, 몸집도 사람마다 조금씩 다르다. (2026-12-28, Claude가 정한 결정)

## 확인하는 법

- `--test=crew`: 사람이 노를 저어 배가 나아가는지, 당길 때 날이 물에 드는지, 되돌릴 때 물에 닿지 않는지, 손이 노에서 떨어지지 않는지 잰다. 화면 없이 3초쯤 걸린다.
- `--test=seatrip`: 원해의 메뉴로 배를 바꿨다가 되돌리고, 낚싯배의 값이 그대로 돌아오는지 본다.

## 출처와 사용 조건

사람은 이 저장소의 주인공을 줄인 것이다. 주인공의 출처와 조건은 [`pipeline/results/hero/README.md`](../results/hero/README.md)를 따른다. 배와 동작은 이 저장소의 스크립트로 만들었고, 다른 사람의 에셋을 쓰지 않았다.
