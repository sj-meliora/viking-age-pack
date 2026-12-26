# 색만 다시 써서 glb 폴더에 넣는다: retone.py <뼈대 폴더> <glb 폴더>
import sys; sys.path[:0]=["/home/user/viking-age-pack/pipeline/people","/home/user/viking-age-pack/pipeline/humanoid"]
import os, conf, export
L="/tmp/claude-0/s/486261554514/scratchpad/lady3d/"; c=conf.load("/home/user/viking-age-pack/pipeline/characters/lady.json"); export.tone(c,L+sys.argv[1],L+sys.argv[2],c["export"]["tone"])
