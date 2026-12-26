#!/bin/sh
# 폰 조건(2340x1080 화면을 0.5배로 그려 FSR1로 키움, 안드로이드의 .mobile 설정)으로 물가의 구간을 굽는다. (#27, Claude가 정한 결정)
# 쓰는 법: run.sh <출력 폴더> [Godot에 넘길 인자...]
#   SEQS 환경 변수로 구간을 고른다 (기본: 물가에 서서 보는 세 구간).
#   예: SEQS=shore-close,shore-run run.sh /tmp/out --wparam=wave_speed:0.6
# game/godot을 가리키는 심볼릭 링크로 거울 프로젝트를 만들고, 그 안에만 override.cfg를 둔다. 원래 프로젝트는 바꾸지 않는다.
# 결과: <출력 폴더>/seq/high-sun/<구간>/NNN.png, 물의 가면 mNNN.png(물은 하늘색), cams.json, 로그는 <출력 폴더>.log
set -e
OUT=$(realpath -m "$1"); shift
HERE=$(cd "$(dirname "$0")" && pwd)
G=${GAME:-$(cd "$HERE/../../godot" && pwd)} # GAME: 다른 커밋을 꺼낸 폴더의 game/godot을 굽는다 (review.py가 쓴다)
P="$OUT.proj"
mkdir -p "$P"
for f in .godot assets data export_presets.cfg icon.svg icon.svg.import project.godot scenes scripts shaders tools; do
  [ -e "$P/$f" ] || ln -s "$G/$f" "$P/$f"
done
cp "$HERE/override.cfg" "$P/override.cfg"
SEQS=${SEQS:-shore-still-fall,shore-still-sun,shore-still-down}
cd "$P"
SCREEN=${SCREEN:-2340x1080}; export SCREEN
timeout 2400 sh "$P/tools/godot.sh" --resolution $SCREEN --fixed-fps 30 -- --test=review --qualities=high --scale=0.5 \
  --moods=sun --views= --seqs="$SEQS" --seq-low="$SEQS" "$@" --out="$OUT" > "$OUT.log" 2>&1 && rc=0 || rc=$?
echo "rc=$rc $(grep -o 'review done in [0-9]* s' "$OUT.log" || true)"
