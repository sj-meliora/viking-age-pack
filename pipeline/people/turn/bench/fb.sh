# fb.sh <머리> <glb> <뼈대> <게임> : 한 번 되먹이고 텍스처를 다시 낸다
S=/tmp/claude-0/s/486261554514/scratchpad; L=$S/lady3d; PY=$S/bench/v/bin/python; cd /home/user/viking-age-pack; export LENS=1600 CAM=$L/cam3.npz BENCH=$L/b8 OMP_NUM_THREADS=${T:-4} LP_NUM_THREADS=${T:-4}; C=pipeline/characters/lady.json; W=pipeline/results/lady/work
[ -n "$ONLYFINE" ] || { $PY pipeline/people/turn/ingame.py $C $L/$1 $L/b8/f $L/$2 $L/$4 $W/gain.npz | tail -${N:-8}; $PY pipeline/people/turn/gainjaw.py $C $L/$1 $W/gain.npz | tail -2; }
$PY pipeline/people/turn/fine.py $C $L/$1 $L/$2 $L/$4 $W/fine.npz
PYTHONPATH=$S/wife3d/mo_lib python3 $L/retone.py $3 $2 2>&1 | tail -1 | cut -c1-80; python3 $L/look.py $2 --new
