# go.sh <glb> <결과> <장면> <찍기> [재질의 가지들] [더 넣는 인자]: 저장소의 게임 스크립트와 셰이더, 이 모형을 시험용 게임에 넣고 찍는다
S=/tmp/claude-0/s/486261554514/scratchpad; L=$S/lady3d; R=/home/user/viking-age-pack/game/godot; D=$S/wt-main/game/godot; cd $D || exit 1
grep -q turn_at $L/$1/lady-day.json || { echo 'turn_at 없음'; exit 1; }
cp $R/shaders/*.gdshader $R/shaders/*.gdshaderinc shaders/; cp $R/scripts/*.gd scripts/; cp $L/$1/lady-* assets/people/; mv assets/people/lady-day.json data/lady.json
sh tools/godot.sh --headless --import > $L/imp.log 2>&1; sh $L/pair.sh "$2" "$3" "$4" "$5" "$6"
