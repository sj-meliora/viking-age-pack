"""설정의 수치를 바꿔 가며 만들고 평가해서, 점수가 가장 높은 값을 고른다.

실행: python3 pipeline/humanoid/improve.py <설정.json> <출력 폴더> 이름=값,값,... [이름=값,값,...] [--write]

- 수치를 하나씩 차례로 본다. 한 수치의 가장 좋은 값을 정한 뒤에 다음 수치로 넘어간다.
- 점수는 evaluate.py의 total이다. 사람이 보지 않아도 고친 결과가 나아졌는지 판단하려는 것이다.
- --write를 붙이면 고른 값을 설정 파일에 적는다. 붙이지 않으면 결과만 보여준다.
- 마지막에는 고른 값으로 다시 만들어서, 출력 폴더에 그 결과가 남는다.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
args = [a for a in sys.argv[1:] if a != "--write"]
write = "--write" in sys.argv
cfg_path, out = args[0], args[1]
sys.path.insert(0, HERE)
import analyze as A  # noqa: E402

cfg = A.load_config(cfg_path)  # 첫 번째 복장을 본다.
tmp = os.path.join(out, "_try.json")
os.makedirs(out, exist_ok=True)


def score(c):
    json.dump(c, open(tmp, "w"))
    for script in ("build.py", "evaluate.py"):
        r = subprocess.run([sys.executable, os.path.join(HERE, script), tmp, out],
                           capture_output=True, text=True)
        if r.returncode:
            print(r.stderr[-800:])
            return -1.0
    return json.load(open(os.path.join(out, "scores.json")))["total"]


best = score(cfg)
print(f"처음: {best}")
log = [dict(param=None, value=None, total=best)]
for spec in args[2:]:
    name, vals = spec.split("=")
    for raw in vals.split(","):
        val = json.loads(raw)
        if cfg.get(name) == val:
            continue
        s = score({**cfg, name: val})
        log.append(dict(param=name, value=val, total=s))
        mark = ""
        if s > best + 1e-4:
            best, cfg[name], mark = s, val, "  ← 채택"
        print(f"{name} = {val}: {s}{mark}")
print(f"끝: {score(cfg)}")
os.remove(tmp)
json.dump(log, open(os.path.join(out, "improve.json"), "w"), indent=1)
if write:  # 인물의 설정에서 첫 번째 복장의 수치만 고쳐 적는다.
    full = json.load(open(cfg_path))
    o = next(iter(full["outfits"].values()))
    o.update({k: v for k, v in cfg.items() if k not in ("name", "height", "views", "parts")})
    with open(cfg_path, "w") as f:
        json.dump(full, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("설정 파일에 적었다:", cfg_path)
