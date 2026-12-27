#!/bin/sh
# 새 환경에서 자가 점검(tools/review.py)과 화면 없는 실행(tools/godot.sh)에 필요한 것을 갖춘다.
# 이미 있는 것은 건너뛰므로, 몇 번을 돌려도 된다.
#   - Godot 4.8 편집기 (GODOT 변수, 기본 /opt/godot-dl)
#   - 가상 화면(xvfb)과 CPU로 도는 Vulkan(lavapipe, 없으면 mesa의 것)
#   - 파이썬 꾸러미: numpy, pillow, scipy, scikit-image, bpy(모델을 다시 구울 때)
#   - 에셋 가져오기(sync_assets.sh)와 불러들이기(--import)
# 쓰는 법: sh tools/bootstrap.sh [--no-bpy]
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
GODOT=${GODOT:-/opt/godot-dl/Godot_v4.8-stable_linux.x86_64}
URL=https://github.com/godotengine/godot/releases/download/4.8-stable/Godot_v4.8-stable_linux.x86_64.zip

if [ ! -x "$GODOT" ]; then
  echo "Godot 내려받기: $URL"
  d=$(dirname "$GODOT"); mkdir -p "$d"
  tmp=$(mktemp -d)
  curl -fsSL -o "$tmp/godot.zip" "$URL"
  python3 -c "import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$tmp/godot.zip" "$d"
  chmod +x "$GODOT"
  rm -rf "$tmp"
fi
"$GODOT" --version | head -1

if ! command -v xvfb-run >/dev/null 2>&1; then
  echo "xvfb 설치"; apt-get install -y -q xvfb >/dev/null
fi
if [ ! -f /opt/lavapipe/lvp_icd.json ] && ! ls /usr/share/vulkan/icd.d/lvp_icd*.json >/dev/null 2>&1; then
  echo "lavapipe 설치 (mesa-vulkan-drivers)"; apt-get install -y -q mesa-vulkan-drivers >/dev/null
fi

pkgs=""
for m in numpy:numpy PIL:pillow scipy:scipy skimage:scikit-image; do
  python3 -c "import ${m%%:*}" 2>/dev/null || pkgs="$pkgs ${m#*:}"
done
if [ "${1:-}" != "--no-bpy" ]; then python3 -c "import bpy" 2>/dev/null || pkgs="$pkgs bpy"; fi
if [ -n "$pkgs" ]; then echo "pip 설치:$pkgs"; python3 -m pip install -q $pkgs; fi

cd "$here"
sh tools/sync_assets.sh
"$GODOT" --headless --path . --import >/dev/null 2>&1 || true
python3 tools/phone_textures.py   # 시험이 폰과 같은 텍스처를 빠르게 그리게 한다
echo "준비 끝"
