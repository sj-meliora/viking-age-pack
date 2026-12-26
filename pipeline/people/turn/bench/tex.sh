# tex.sh <뼈대> <glb> : 색을 다시 내고 셰이더 값과 각도의 지도를 넣는다
S=/tmp/claude-0/s/486261554514/scratchpad; L=$S/lady3d; cd /home/user/viking-age-pack; export LENS=1600 CAM=$L/cam3.npz OMP_NUM_THREADS=2 LP_NUM_THREADS=2
PYTHONPATH=$S/wife3d/mo_lib nice python3 $L/retone.py $1 $2 2>&1 | tail -1 | cut -c1-60 && python3 $L/look.py $2 --new && nice $S/bench/v/bin/python pipeline/people/turn/angle.py pipeline/characters/lady.json --write pipeline/results/lady/work/angle.npz $L/$2 | tail -1
