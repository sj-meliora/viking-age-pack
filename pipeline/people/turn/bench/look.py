# 설정의 look을 glb 폴더의 json에 옮긴다: look.py <glb 폴더>
import json,sys; p="/tmp/claude-0/s/486261554514/scratchpad/lady3d/%s/lady-day.json"%sys.argv[1]; d=json.load(open(p)); t=d.get("look",{}).get("turn_at"); d["look"]=json.load(open("/home/user/viking-age-pack/pipeline/characters/lady.json"))["look"]; d["look"].update({"turn_at":t} if t else {}); json.dump(d,open(p,"w"))
assert t or "--new" in sys.argv, "각도의 지도(turn_at)가 없다: angle.py --write를 먼저 돌린다"
