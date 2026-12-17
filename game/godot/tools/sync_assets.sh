#!/bin/sh
# 주인공의 모델(맨몸과 튜닉, 각각 원본과 가벼운 판)과 빠르기를 pipeline/results/hero에서 game/godot으로 가져온다.
# 가져온 파일은 git에 올리지 않는다(.gitignore). 모델을 다시 만들면 이 스크립트를 다시 돌린다.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
src="$here/../../pipeline/results/hero"
mkdir -p "$here/assets/hero" "$here/data"
cp "$src/hero.glb" "$src/hero-8k.glb" "$here/assets/hero/"
cp "$src/outfit/hero-tunic.glb" "$src/outfit/hero-tunic-lod.glb" "$here/assets/hero/"
python3 - "$src/scores.json" "$here/data/hero.json" <<'PY'
import json, sys
m = json.load(open(sys.argv[1]))["motion"]
json.dump({"speeds": {k: m[k]["speed"] for k in ("walk", "run")}}, open(sys.argv[2], "w"), indent=2)
PY
echo "synced: $(ls "$here/assets/hero"/*.glb | wc -l) models, speeds -> data/hero.json"
