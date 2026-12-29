#!/bin/sh
# 주인공의 모델(맨몸과 옷 입은 모델, 각각 원본과 가벼운 판)과 빠르기를 pipeline/results/hero에서,
# 롱하우스의 모델과 충돌 정보를 pipeline/results/longhouse에서, 가구의 모델과 충돌 상자, 거는 점을
# pipeline/results/furniture에서, 땅의 높이와 층, 걸을 수 있는 범위, 바위와 나무의 자리, 먼 땅의 상세 지도를
# pipeline/results/terrain에서, 울타리와 길을 pipeline/results/farm에서, 나무의 모델과 숲의 그림을 pipeline/results/vegetation에서
# game/godot으로 가져온다.
# 가져온 파일은 git에 올리지 않는다(.gitignore). 모델을 다시 만들면 이 스크립트를 다시 돌린다.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
src="$here/../../pipeline/results/hero"
mkdir -p "$here/assets/hero" "$here/data"
cp "$src/hero.glb" "$src/hero-8k.glb" "$here/assets/hero/"
rm -f "$here/assets/hero"/hero-tunic*   # 옛 이름(튜닉과 허리띠만 입은 판)의 모델과, 그 모델에서 불러들인 텍스처
cp "$src/outfit/hero-outfit.glb" "$src/outfit/hero-outfit-lod.glb" "$here/assets/hero/"
cp "$src/use/hero-use.glb" "$here/assets/hero/"   # 앉기, 눕기의 동작과 맨발 (#47)
cp "$src/use/furniture-motion.json" "$here/data/"
cp "$src/training/training-motion.json" "$src/training/training-motion.bin" "$here/data/"   # 무술 훈련의 동작 (#68)
python3 - "$src/scores.json" "$here/data/hero.json" <<'PY'
import json, sys
m = json.load(open(sys.argv[1]))["motion"]
json.dump({"speeds": {k: m[k]["speed"] for k in ("walk", "run")}}, open(sys.argv[2], "w"), indent=2)
PY
house="$here/../../pipeline/results/longhouse"
mkdir -p "$here/assets/longhouse"
cp "$house/longhouse.glb" "$here/assets/longhouse/"
python3 - "$house/longhouse.json" "$here/data/longhouse.json" <<'PY'
import json, sys
j = json.load(open(sys.argv[1]))
json.dump(dict(j["game"], ridge=j["ridge"], roof_edge=j["roof_edge"]), open(sys.argv[2], "w"), indent=1)
PY
furn="$here/../../pipeline/results/furniture"
mkdir -p "$here/assets/furniture"
cp "$furn"/*.glb "$here/assets/furniture/"
cp "$furn/furniture.json" "$here/data/furniture.json"
terr="$here/../../pipeline/results/terrain"
cp "$terr/terrain.json" "$terr/terrain.bin" "$here/data/"
cp "$terr/offshore.json" "$terr/offshore.bin" "$terr/offshore-calm.bin" "$here/data/" # 원해의 땅 (#76)과 섬 가까이에서 파도가 낮아지는 표 (#78)
# 바자울과 길: 메시(wattle.glb), 자리(farm.json), 땅에 칠할 그림(farm_ground.png). 다리(bridge.glb)와 밭(farm_crops.png, crops*.png)
farm="$here/../../pipeline/results/farm"
mkdir -p "$here/assets/farm"
cp "$farm/wattle.glb" "$farm/farm_ground.png" "$farm/bridge.glb" "$here/assets/farm/"
cp "$farm/farm_crops.png" "$farm/crops.png" "$farm/crops_barley.png" "$farm/crops_oats.png" "$farm/crops_edge.png" "$here/assets/farm/"
[ -f "$farm/sheaves.glb" ] && cp "$farm/sheaves.glb" "$here/assets/farm/" # 가을의 볏단 (sheaves.py)
cp "$farm/garden.glb" "$farm/veg.png" "$farm/hay_col.png" "$farm/hay_nrm.png" "$farm/hay_card.png" "$here/assets/farm/"
cp "$farm/yard.glb" "$farm/larder.png" "$here/assets/farm/"
cp "$farm/farm.json" "$here/data/farm.json"
cp "$farm/yard.json" "$here/data/yard.json"
cp "$farm/beach.glb" "$farm/fish.png" "$here/assets/farm/"
cp "$farm/beach.json" "$here/data/beach.json"
cp "$farm/catch.glb" "$farm/catch.png" "$here/assets/farm/" # 낚은 물고기와 추 (catch.py, #62)
cp "$farm/training.glb" "$farm/rope.png" "$farm/rope_nrm.png" "$here/assets/farm/" # 감긴 밧줄의 그림은 해변도 쓴다 (rope.py)
cp "$farm/training.json" "$here/data/training.json"
cp "$farm/gear.glb" "$here/assets/farm/" # 손에 쥐는 목검, 도끼, 화살, 화살통 (gear.py, #68)
# 레이드 배와 노 젓는 사람 (#64): 배의 모델(raidship.py), 사람의 색(rower.py), 구워 둔 동작(testrun.gd의 --test=bakecrew)
raid="$here/../../pipeline/results/raid"
mkdir -p "$here/assets/raid"
cp "$raid/raidship.glb" "$raid/rower-color.png" "$here/assets/raid/"
cp "$raid/raidship.json" "$raid/crew.json" "$raid/crew.bin" "$here/data/"
# 돼지와 양 (#23, pipeline/animals): 모델과 동작(glb), 그림 두 장씩. 그림은 폰의 압축 형식으로 불러들인다
anim="$here/../../pipeline/results/animals"
mkdir -p "$here/assets/animals"
cp "$anim"/*.glb "$anim"/*.png "$here/assets/animals/"
cp "$anim/animals.json" "$here/data/animals.json"
for f in "$here/assets/animals"/*.png; do
case "$f" in *_nrm.png) nm=1;; *) nm=0;; esac
[ -f "$f.import" ] || cat > "$f.import" <<IMP
[remap]

importer="texture"
type="CompressedTexture2D"

[params]

compress/mode=2
compress/high_quality=true
compress/normal_map=$nm
mipmaps/generate=true
detect_3d/compress_to=0
IMP
done
# 사람들 (#44~#46, pipeline/people): 아내와 영주의 아내의 모델과 동작(glb), 살과 머리카락과 옷의 그림.
# lady-turn-*(고개를 돌릴 때의 명암)은 게임이 화소를 읽어서 층으로 쌓으므로, 압축하지 않고 불러들인다. 폰에는 압축을 푸는 기능이 없다
wife="$here/../../pipeline/results/wife"
mkdir -p "$here/assets/people"
cp "$wife"/*.glb "$wife"/wife-*.png "$here/assets/people/"
cp "$wife/wife-day.json" "$here/data/wife.json"
lady="$here/../../pipeline/results/lady"
cp "$lady/lady-day.glb" "$lady"/lady-*.png "$here/assets/people/"
cp "$lady/lady-day.json" "$here/data/lady.json"
for f in "$here/assets/people"/*.png; do
case "$f" in *-n.png) nm=1;; *) nm=0;; esac
mode=2; mip=true
case "$f" in *-turn-*) mode=0; mip=false;; esac
[ -f "$f.import" ] || cat > "$f.import" <<IMP
[remap]

importer="texture"
type="CompressedTexture2D"

[params]

compress/mode=$mode
compress/high_quality=true
compress/normal_map=$nm
mipmaps/generate=$mip
detect_3d/compress_to=0
IMP
done
# 텍스처는 폰의 GPU가 압축된 채로 읽는 형식(ASTC 4x4)으로 불러들인다: 폰이 읽는 양과 메모리가 4분의 1이 된다 (#26).
# GLB에 든 그림은 project.godot의 [importer_defaults]가 같은 값으로 정한다. 압축하지 않는 것은 게임이 화소를 읽는
# 그림(farm_ground, farm_crops, lady-turn-*)뿐이다. 폰의 실행 파일에는 압축을 푸는 기능이 없다
tex_import() { # tex_import <그림> <compress/mode: 0은 그대로, 2는 압축>
cat > "$1.import.new" <<IMP
[remap]

importer="texture"
type="CompressedTexture2D"

[params]

compress/mode=$2
compress/high_quality=true
compress/normal_map=2
mipmaps/generate=true
detect_3d/compress_to=0
IMP
# 이미 같은 값으로 불러들인 그림은 건드리지 않는다. 값이 다르면 고쳐 써서 다시 불러들이게 한다
if [ -f "$1.import" ] && grep -q "^compress/mode=$2" "$1.import" && grep -q "^mipmaps/generate=true" "$1.import"; then rm "$1.import.new"; else mv "$1.import.new" "$1.import"; fi
}
for t in farm_ground farm_crops; do tex_import "$here/assets/farm/$t.png" 0; done
for t in crops crops_barley crops_oats crops_edge veg hay_col hay_nrm hay_card fish catch larder rope rope_nrm; do tex_import "$here/assets/farm/$t.png" 2; done
# 노 젓는 사람의 색: 알파가 머리카락의 몫이라서, 비치는 그림으로 보고 가장자리의 색을 고치지 않게 한다
r="$here/assets/raid/rower-color.png"
grep -q "^process/fix_alpha_border=false" "$r.import" 2>/dev/null || cat > "$r.import" <<IMP
[remap]

importer="texture"
type="CompressedTexture2D"

[params]

compress/mode=2
compress/high_quality=true
mipmaps/generate=true
process/fix_alpha_border=false
detect_3d/compress_to=0
IMP
# 먼 땅의 상세 지도: 멀리서 보므로 밉맵을 만든다
mkdir -p "$here/assets/terrain"
cp "$terr/far.png" "$terr/offshore-map.png" "$terr/offshore-chart.png" "$here/assets/terrain/"
tex_import "$here/assets/terrain/far.png" 2
tex_import "$here/assets/terrain/offshore-map.png" 2
tex_import "$here/assets/terrain/offshore-chart.png" 0
# 집의 맵의 지도 그림과 그림이 덮는 범위 (#90, pipeline/terrain/minimap.py)
cp "$terr/home-map.png" "$terr/home-map-winter.png" "$here/assets/terrain/"
cp "$terr/home-map.json" "$here/data/"
for t in home-map home-map-winter; do tex_import "$here/assets/terrain/$t.png" 2; done
# 확대 지도의 테두리와 원해의 항해 지도, 표시자의 아이콘 (#93, pipeline/ui/map_art.py)
mkdir -p "$here/assets/ui"
cp "$here/../../pipeline/results/ui"/*.png "$here/assets/ui/"
cp "$here/../../pipeline/results/ui/map-art.json" "$here/data/"
for f in "$here/assets/ui"/*.png; do tex_import "$f" 2; done
# 나무: 가까이 심는 모델(GLB)과 숲에 심는 멀리서 쓰는 그림(아틀라스)을 pipeline/results/vegetation에서 가져온다
veg="$here/../../pipeline/results/vegetation"
if [ -f "$veg/impostor.json" ]; then
	mkdir -p "$here/assets/vegetation"
	cp "$veg/pine.glb" "$veg/spruce.glb" "$veg/birch.glb" "$veg/impostor-color.png" "$veg/impostor-normal.png" "$here/assets/vegetation/"
	cp "$veg/impostor.json" "$here/data/impostor.json"
	cp "$veg/birch-winter-color.png" "$veg/impostor-birch-winter.png" "$here/assets/vegetation/" # 겨울의 자작나무 (#33)
	# 숲의 아틀라스는 밉맵을 만든다: 기본값(밉맵 없음)으로 불러들이면 몇 화소짜리 먼 나무가 원본 그림을 그대로 찍어서,
	# 카메라가 조금만 움직여도 숲이 깜박였다(#28). 예전에 기본값으로 만들어진 .import도 고쳐 쓴다.
	for t in impostor-color impostor-normal birch-winter-color impostor-birch-winter; do tex_import "$here/assets/vegetation/$t.png" 2; done
	cp "$veg/trees.json" "$here/data/trees.json"
fi
echo "synced: $(ls "$here/assets/hero"/*.glb | wc -l) hero models, longhouse, $(ls "$here/assets/furniture"/*.glb | wc -l) furniture, terrain, speeds -> data/hero.json"
