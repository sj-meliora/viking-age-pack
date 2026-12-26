# pair.sh <결과> <장면> <찍기> <재질의 가지들> [더 넣는 인자]: 마주 선 자세와 두 쪽 얼굴을 찍는다
S=/tmp/claude-0/s/486261554514/scratchpad; L=$S/lady3d; cd $S/wt-main/game/godot || exit 1; mkdir -p $L/$1
timeout 590 sh tools/godot.sh --resolution 2340x1080 --fixed-fps 30 -- --test=face --who=lady --scale=${SC:-1.0} --out=$L/$1 --scenes=$2 --shots=$3 --dump=1 --mats="$4" $5 > $L/$1.log 2>&1; echo "$1 rc=$?"; grep "SCRIPT ERROR\|SHADER ERROR" -A3 $L/$1.log | head -8; TZ=Asia/Seoul date +%H:%M:%S
