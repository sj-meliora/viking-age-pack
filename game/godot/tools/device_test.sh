#!/bin/bash
# 안드로이드 에뮬레이터(또는 adb에 붙은 기기)에 시험용 APK를 깔고 기기 시험(scripts/devicetest.gd)을 돌린다.
# 쓰는 법: tools/device_test.sh <APK> <결과 폴더>
# 결과 폴더에 result.json(시험 결과), screen.png(화면), logcat.txt, mediastore.txt(사진 모음의 목록),
# ls.txt(사진과 다운로드 폴더의 목록), pictures/(사진 모음에 들어간 파일)를 남긴다.
set -u
# 에뮬레이터가 죽으면 adb는 기기를 끝없이 기다린다. 그래서 모든 명령에 제한 시간을 둔다(설치만 5분, 나머지는 1분).
adb() { local t=60; [ "$1" = install ] && t=300; timeout "$t" "$(type -P adb)" "$@"; }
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
# 막 켜진 에뮬레이터는 앱이 뜨는 동안(80초쯤) 화면의 설정을 바꾸기도 한다. 그러면 안드로이드가 Activity를 다시 만들고,
# Godot은 남은 엔진을 스스로 끈다("Force quitting Godot instance"). 시험할 것은 사진의 저장이므로 앱이 이렇게
# 꺼졌을 때만 두 번까지 다시 띄우고, 다시 띄운 것을 기록에 남긴다. 그 밖의 까닭으로 죽으면 실패로 둔다.
adb shell am start -W -n "$ACT"
# 로딩 고리: 게임이 스레드를 멈춰 둔 동안(SPINNER_BLOCK) 화면을 찍는다. 찍을 때마다 고리의 각도가 달라야 한다 (scripts/spinner.gd)
# 막 켜진 에뮬레이터가 앱을 끄면(아래의 설명) 여기서도 다시 띄운다. 그러지 않으면 바탕 화면을 찍는다
again=0
for i in $(seq 1 90); do
	adb logcat -d | grep -q "SPINNER_BLOCK on=true" && break
	sleep 2
	if [ "$i" -gt 5 ] && [ "$again" -lt 3 ] && [ -z "$(adb shell pidof "$PKG" | tr -d '\r')" ]; then
		again=$((again + 1))
		echo "고리를 찍기 전에 앱이 꺼졌다. 다시 띄운다 ($again번째)"
		adb shell am start -W -n "$ACT"
	fi
done
adb logcat -d | grep -o "SPINNER_BLOCK.*"
# 여섯 장을 쉬지 않고 찍으면 1.3초 안에 끝난다. 막 켜진 에뮬레이터가 그때 잠깐 멈추면 모두 같은 그림이 되어, 잘 도는 고리도 실패로 나왔다(2027-01-02에 두 번).
# 고리를 띄워 두는 25초 안에서 간격을 벌려 찍는다
sleep 1
for i in 1 2 3 4 5 6; do adb exec-out screencap -p > "$OUT/ring$i.png"; sleep 1.3; done
echo "찍은 뒤의 앱: $(adb shell pidof "$PKG" | tr -d '\r')  맨 앞: $(adb shell dumpsys activity activities | grep -m1 -E "topResumedActivity|mResumedActivity" | tr -d '\r')"
adb logcat -d | grep -c "SPINNER_END" | sed 's/^/찍는 동안 끝난 횟수(0이어야 함): /'
python3 "$(dirname "$0")/check_ring.py" "$OUT"/ring?.png | tee "$OUT/ring.txt"
found=0
starts=$((1 + again))
for i in $(seq 1 200); do
	sleep 2
	if [ "$(adb get-state 2>/dev/null)" != device ]; then
		sleep 10
		if [ "$(adb get-state 2>/dev/null)" != device ]; then echo "에뮬레이터를 잃었다 ($i번째 확인)"; exit 1; fi
	fi
	if adb logcat -d | grep -q "DEVICE_TEST "; then found=1; break; fi
	if [ -z "$(adb shell pidof "$PKG" | tr -d '\r')" ] && [ "$i" -gt 5 ]; then
		quits=$(adb logcat -d | grep -c "Force quitting Godot instance")
		if [ "$quits" -lt "$starts" ] || [ "$starts" -ge 3 ]; then echo "앱이 꺼졌다 (띄운 횟수 $starts, 스스로 끈 횟수 $quits)"; break; fi
		starts=$((starts + 1))
		echo "Activity가 다시 만들어져 앱이 스스로 꺼졌다. 다시 띄운다 ($starts번째)"
		adb shell am start -W -n "$ACT"
	fi
done
sleep 3
adb exec-out screencap -p > "$OUT/screen.png"
adb logcat -d > "$OUT/logcat.txt"
grep -o "DEVICE_TEST .*" "$OUT/logcat.txt" | head -1 | sed 's/^DEVICE_TEST //' > "$OUT/result.json"
adb shell content query --uri content://media/external/images/media --projection _display_name:relative_path:_size:mime_type > "$OUT/mediastore.txt" 2>&1
adb shell ls -la /sdcard/Pictures/HeroWalk /sdcard/Download > "$OUT/ls.txt" 2>&1
adb pull /sdcard/Pictures/HeroWalk "$OUT/pictures" > /dev/null 2>&1
# 앱을 벗어난 뒤에도 뒤에서 도는지 (사용자가 "게임을 껐는데도 뒤늦게 폰이 뜨거워져"라고 했다): 앱이 쓴 CPU를 앞에 있을 때, 홈으로 나갔을 때,
# 끝냈을 때 잰다. 한 초에 100이면 코어 하나를 다 쓴 것이다
cpu() { # $1초 동안 앱의 모든 스레드가 쓴 CPU(%)
	local p a b
	p=$(adb shell pidof "$PKG" | tr -d '\r')
	[ -z "$p" ] && { echo "꺼짐"; return; }
	a=$(adb shell cat "/proc/$p/stat" | awk '{print $14+$15}')
	sleep "$1"
	b=$(adb shell cat "/proc/$p/stat" | awk '{print $14+$15}')
	[ -z "$b" ] && { echo "꺼짐"; return; }
	echo $(((b - a) / $1))
}
adb root > /dev/null 2>&1; sleep 3
{
	echo "LEFT front $(cpu 8)"
	adb shell input keyevent KEYCODE_HOME
	sleep 6
	echo "LEFT home $(cpu 15)"
	P=$(adb shell pidof "$PKG" | tr -d '\r')
	[ -n "$P" ] && adb shell top -H -b -n 1 -d 3 -p "$P" | sed -n 1,16p
	adb shell dumpsys media.audio_flinger 2>/dev/null | grep -ciE "standby: no" | sed 's/^/LEFT 깨어 있는 소리 장치 /'
	adb shell dumpsys power 2>/dev/null | grep -i "wake_lock" | grep -i "herowalk" | sed 's/^/LEFT 잡고 있는 것 /'
	sleep 20
	echo "LEFT home-later $(cpu 10)"
	adb shell am start -W -n "$ACT" > /dev/null # 두 번째로 앞에 오면 devicetest.gd가 스스로 끝낸다
	sleep 12
	echo "LEFT quit $(cpu 5)"
} | tee "$OUT/left.txt"
adb logcat -d | grep -E "QUIT_TEST|Force quitting|Unable to exit" | tail -5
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
