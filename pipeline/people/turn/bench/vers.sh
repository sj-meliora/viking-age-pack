# 커밋마다 그때의 모델과 셰이더로 같은 자리에서 찍는다: vers.sh <커밋> <출력>
S=/tmp/claude-0/s/486261554514/scratchpad; L=$S/lady3d; D=$S/wt-main; R=/home/user/viking-age-pack; cd $D || exit 1
git checkout -q -f --detach $1 && cd game/godot && sh tools/sync_assets.sh > $L/$2.sync 2>&1
for f in $(git -C $R ls-tree --name-only $1 pipeline/results/lady/ | grep "/lady-"); do git -C $R show $1:$f > assets/people/$(basename $f); done
mv assets/people/lady-day.json data/lady.json; cp $R/game/godot/scripts/testrun.gd scripts/
grep -q '"lady"' scripts/people.gd && echo "$1 people.gd에 lady 있음" || echo "$1 people.gd에 lady 없음"
sh tools/godot.sh --headless --import > $L/$2.imp 2>&1; mkdir -p $L/$2
timeout 500 sh tools/godot.sh --resolution 2340x1080 --fixed-fps 30 -- --test=face --who=lady --scale=1.0 --out=$L/$2 --scenes=noon,late --shots=photo,a-46,photo40,photo78,near --dump=1 '--mats=a=' --video_gaze=1 > $L/$2.log 2>&1; echo "$2 rc=$?"; grep "SCRIPT ERROR\|SHADER ERROR\|Parse Error" -A2 $L/$2.log | head -6 | cut -c1-200; find $L/$2 -name "*.png" | wc -l; TZ=Asia/Seoul date +%H:%M:%S
