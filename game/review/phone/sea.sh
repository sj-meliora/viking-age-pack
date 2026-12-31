#!/bin/sh
# 폰 조건(2340x1080 화면을 0.5배로 그려 FSR1로 키움, 안드로이드의 .mobile 설정)으로 원해의 짧은 구간을 굽는다. (#75, Claude가 정한 결정)
# 쓰는 법: sea.sh <출력 폴더> [Godot에 넘길 인자...]   그다음 sea_flow.py <출력 폴더>
#   FILMS 환경 변수로 구간을 고른다: 이름:x:z:뱃머리의 각(도, 180이 북쪽):카메라를 돌린 각:젓는 세기(0~1), ...
#   N 환경 변수는 장수다 (기본 12). 세 구간에 3분쯤 걸린다.
set -e
OUT=$(realpath -m "$1"); shift
HERE=$(cd "$(dirname "$0")" && pwd)
G=${GAME:-$(cd "$HERE/../../godot" && pwd)}
P="$OUT.proj"
mkdir -p "$P" "$OUT"
for f in .godot assets data export_presets.cfg icon.png icon.png.import project.godot scenes scripts shaders tools; do
  [ -e "$P/$f" ] || ln -s "$G/$f" "$P/$f"
done
cp "$HERE/override.cfg" "$P/override.cfg"
FILMS=${FILMS:-still:560:260:174:0:0,sun:560:260:174:180:0,row:560:260:174:20:0.5}
cd "$P"
SCREEN=${SCREEN:-2340x1080}; export SCREEN
timeout 1200 sh "$P/tools/godot.sh" --resolution $SCREEN --fixed-fps 30 -- --test=seafilm --bare=1 --ui=0 --scale=0.5 --from=0 --count=0 \
  --seq="${N:-12}" --films="$FILMS" "$@" --out="$OUT" > "$OUT.log" 2>&1 && rc=0 || rc=$?
echo "rc=$rc"
