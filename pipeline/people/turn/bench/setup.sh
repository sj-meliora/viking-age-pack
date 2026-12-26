#!/bin/sh
# 새 컨테이너에서 영주의 아내를 0.1.102부터 이어서 고칠 준비를 한다: setup.sh <스크래치 폴더> [--no-shot]
#   1) 꾸러미(xvfb, lavapipe, EGL, scipy, scikit-image, meshoptimizer, opencv, moderngl)
#   2) 시험용 작업 트리($S/wt-main)와 Godot 4.8 (game/godot/tools/bootstrap.sh)
#   3) 이 폴더의 스크립트를 $S/lady3d에 옮기면서 적힌 경로를 이 환경의 것으로 바꾼다
#   4) 두 영상을 장마다 푼다($L/b8/f, $L/rv/f). 영상의 크기로 만든 머리를 모은다($L/head)
#   5) work/rig에서 0.1.102를 다시 내고($L/g102), 결과 폴더의 파일과 바이트까지 같은지 본다
#   6) 0.1.102를 게임에서 네 각도로 찍고($L/b102/a), versions.jpg와 같은 틀로 놓는다($L/base102.jpg)
# 이미 있는 것은 건너뛴다. 4코어에서 내보내기 4분, 찍기 10분쯤 걸린다.
set -eu
[ $# -ge 1 ] || { echo "쓰는 법: setup.sh <스크래치 폴더> [--no-shot]"; exit 1; }
S=$(mkdir -p "$1" && cd "$1" && pwd); L=$S/lady3d; B=$(cd "$(dirname "$0")" && pwd); R=$(cd "$B/../../../.." && pwd)
W=$R/pipeline/results/lady/work; C=$R/pipeline/characters/lady.json; mkdir -p "$L"

echo "1) 꾸러미"
need=""; command -v xvfb-run >/dev/null 2>&1 || need="$need xvfb"
ls /usr/share/vulkan/icd.d/lvp_icd*.json >/dev/null 2>&1 || need="$need mesa-vulkan-drivers"
ldconfig -p | grep -q libEGL.so.1 || need="$need libegl1 libgl1"
if [ -n "$need" ]; then apt-get update -q >/dev/null && apt-get install -y -q $need >/dev/null; fi
pk=""; for m in scipy:scipy skimage:scikit-image meshoptimizer:meshoptimizer cv2:opencv-python-headless moderngl:moderngl; do
  python3 -c "import ${m%%:*}" 2>/dev/null || pk="$pk ${m#*:}"; done
[ -z "$pk" ] || python3 -m pip install -q $pk

echo "2) 시험용 작업 트리"
[ -d "$S/wt-main" ] || git -C "$R" worktree add -q --detach "$S/wt-main" HEAD
(cd "$S/wt-main/game/godot" && sh tools/bootstrap.sh --no-bpy > "$L/boot.log" 2>&1) || { tail -5 "$L/boot.log"; exit 1; }

echo "3) 스크립트를 옮긴다"
for f in "$B"/*.py "$B"/*.sh "$B"/frames.json; do
  [ "$(basename "$f")" = setup.sh ] && continue
  sed -e "s#/tmp/claude-0/s/486261554514/scratchpad#$S#g" -e "s#/home/user/viking-age-pack#$R#g" \
      -e "s#\$S/bench/v/bin/python#python3#g" -e "s#PYTHONPATH=\$S/wife3d/mo_lib ##g" \
      -e "s#timeout 5[0-9]0 #timeout 1200 #" "$f" > "$L/$(basename "$f")"; done   # 4코어의 CPU로는 찍기가 590초에 겨우 끝난다

echo "4) 영상과 머리"
for v in b8:lady-face-turn rv:lady-face-turn-right; do
  d=$L/${v%%:*}/f; mkdir -p "$d"; [ -f "$d/240.png" ] || python3 - "$R/inputs/people/${v#*:}.mp4" "$d" <<'PY'
import cv2, sys
c = cv2.VideoCapture(sys.argv[1]); i = 0
while True:
    ok, f = c.read()
    if not ok: break
    i += 1; cv2.imwrite("%s/%03d.png" % (sys.argv[2], i), f)
print(sys.argv[1], i, "장")
PY
done
mkdir -p "$L/head"; cp "$W"/head/* "$L/head/"; cp "$W/skin.png" "$W/hair.png" "$W/hair.npz" "$L/head/"   # work/hair.npz(속눈썹 444개, 모델과 같음)가 head/의 옛것을 덮는다

echo "5) 0.1.102를 다시 낸다"
[ -d "$L/rig" ] || cp -r "$W/rig" "$L/rig"
if [ ! -f "$L/g102/lady-turn-skin.png" ]; then
  mkdir -p "$L/g102"; (cd "$R" && OMP_NUM_THREADS=4 python3 pipeline/people/export.py "$C" "$L/rig" "$L/g102" > "$L/export.log" 2>&1)
  python3 "$L/look.py" g102 --new; (cd "$R" && python3 pipeline/people/turn/angle.py "$C" --write "$W/angle.npz" "$L/g102" | tail -1)
fi
bad=0; for f in "$R"/pipeline/results/lady/lady-*; do cmp -s "$f" "$L/g102/$(basename "$f")" || { echo "다름: $(basename "$f")"; bad=1; }; done
[ $bad = 0 ] && echo "   결과 폴더의 열 파일과 바이트까지 같다" || { echo "0.1.102와 다르게 나왔다. 멈춘다"; exit 1; }

[ "${2:-}" = "--no-shot" ] && { echo "준비 끝 (찍기는 건너뜀)"; exit 0; }
echo "6) 0.1.102를 찍는다"
[ -f "$L/b102/a/noon-a-46.png" ] || (cd "$R" && sh "$L/go.sh" g102 b102 noon photo,photo40,photo78,a-46,near 'a=' '--video_gaze=1')
python3 "$L/side.py" base102.jpg noon "b102/a:0.1.102:이 환경에서 다시 찍음"
echo "준비 끝: $L/base102.jpg"
