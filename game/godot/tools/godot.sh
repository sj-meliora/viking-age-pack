#!/bin/sh
# 이 환경에서 Godot을 화면 없이 띄워 그림을 그린다: 가상 화면(Xvfb)과 CPU로 도는 Vulkan(lavapipe)을 쓴다.
# 쓰는 법: tools/godot.sh [Godot의 인자...] -- [게임의 인자...]
# GODOT 변수로 편집기의 경로를, SCREEN 변수로 가상 화면의 크기(기본 1600x720)를 바꿀 수 있다.
# 폰과 같은 화면(예: SCREEN=2340x1080)으로 구울 때 쓴다 (#27).
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
GODOT=${GODOT:-/opt/godot-dl/Godot_v4.8-stable_linux.x86_64}
if [ -f /opt/lavapipe/lvp_icd.json ]; then
  export VK_ICD_FILENAMES=/opt/lavapipe/lvp_icd.json GALLIVM_PERF=no_aos_sampling LP_PERF=no_rast_linear
fi
# 그래픽 캐시에는 이 프로세서에 맞춘 기계어가 들어 있다. 실행 환경이 다른 프로세서로 옮겨지면 "Illegal instruction"으로 멈추므로 프로세서마다 따로 둔다
if [ -z "${MESA_SHADER_CACHE_DIR:-}" ] && [ -r /proc/cpuinfo ]; then
  export MESA_SHADER_CACHE_DIR="${HOME:-/root}/.cache/mesa-$(grep -m1 -E '^(flags|Features)' /proc/cpuinfo | md5sum | cut -c1-8)"
  mkdir -p "$MESA_SHADER_CACHE_DIR"
fi
SCREEN=${SCREEN:-1600x720}
exec xvfb-run -a -s "-screen 0 ${SCREEN}x24" "$GODOT" --path "$here" --resolution "$SCREEN" "$@"
