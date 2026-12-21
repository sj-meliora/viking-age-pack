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
# Godot은 command_line_params(문자열 배열)를 명령줄에 덧붙인다. "--" 뒤가 게임의 인자다.
adb shell am start -W -n "$ACT" --esa command_line_params "--,--device-test=photo"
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
if [ "$found" != 1 ]; then
	echo "DEVICE_TEST 줄이 나오지 않았다. logcat의 godot 줄:"
	grep -i "godot" "$OUT/logcat.txt" | tail -60
	exit 1
fi
cat "$OUT/result.json"
