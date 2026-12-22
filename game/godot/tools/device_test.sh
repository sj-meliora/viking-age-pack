#!/bin/bash
# 안드로이드 에뮬레이터(또는 adb에 붙은 기기)에 시험용 APK를 깔고 기기 시험(scripts/devicetest.gd)을 돌린다.
# 쓰는 법: tools/device_test.sh <APK> <결과 폴더>
# 결과 폴더에 result.json(시험 결과), screen.png(화면), logcat.txt, mediastore.txt(사진 모음의 목록),
# ls.txt(사진과 다운로드 폴더의 목록), pictures/(사진 모음에 들어간 파일)를 남긴다.
set -u
APK=$1
OUT=$2
PKG=io.github.sjmeliora.herowalk
mkdir -p "$OUT"
adb install -r "$APK" > "$OUT/install.log" 2>&1 || { cat "$OUT/install.log"; exit 1; }
ACT=$(adb shell cmd package resolve-activity --brief "$PKG" | tail -1 | tr -d '\r')
echo "activity: $ACT"
adb logcat -c
# 시험의 인자(--device-test=photo)는 APK를 내보낼 때 command_line/extra_args로 넣는다.
# Godot은 밖으로 열린 Activity에서는 인텐트로 받은 command_line_params를 보안상 지운다.
adb shell am start -W -n "$ACT"
found=0
for i in $(seq 1 120); do
	sleep 2
	if adb logcat -d | grep -q "DEVICE_TEST "; then found=1; break; fi
done
sleep 3
adb exec-out screencap -p > "$OUT/screen.png"
adb logcat -d > "$OUT/logcat.txt"
grep -o "DEVICE_TEST .*" "$OUT/logcat.txt" | head -1 | sed 's/^DEVICE_TEST //' > "$OUT/result.json"
adb shell content query --uri content://media/external/images/media --projection _display_name:relative_path:_size:mime_type > "$OUT/mediastore.txt" 2>&1
adb shell ls -la /sdcard/Pictures/HeroWalk /sdcard/Download > "$OUT/ls.txt" 2>&1
adb pull /sdcard/Pictures/HeroWalk "$OUT/pictures" > /dev/null 2>&1
adb shell am force-stop "$PKG"
# 결과물(artifact)을 내려받지 못하는 곳에서도 읽을 수 있게, 중요한 것은 작업 기록에도 찍는다.
PIDS=$(grep -o "Start proc [0-9]*:$PKG" "$OUT/logcat.txt" | grep -o "[0-9]*" | sort -u | tr '\n' '|' | sed 's/|$//')
echo "== 앱의 logcat (pid: $PIDS) =="
if [ -n "$PIDS" ]; then grep -E "^[0-9-]+ [0-9:.]+ +($PIDS) " "$OUT/logcat.txt" | tail -150; fi
echo "== 죽은 기록 =="
grep -E " F (DEBUG|libc)|AndroidRuntime|FATAL" "$OUT/logcat.txt" | tail -40
echo "== 사진 모음 =="
cat "$OUT/mediastore.txt"
cat "$OUT/ls.txt"
if [ "$found" != 1 ]; then
	echo "DEVICE_TEST 줄이 나오지 않았다."
	exit 1
fi
echo "== 결과 =="
cat "$OUT/result.json"
