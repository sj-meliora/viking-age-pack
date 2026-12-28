"""make.py: 인물 하나의 몸을 설정 파일 하나로 처음부터 게임 파일까지 만든다. 단계를 차례대로 돌리고, 하나라도 실패하면 멈춘다.

쓰는 법: python3 pipeline/body/make.py <설정.json> <작업 폴더> <결과 폴더> [--from=<단계>] [--judge=<이름=옛.glb> ...]
  예: python3 pipeline/body/make.py pipeline/body/lady.json /tmp/lady-work pipeline/results/lady
  --from=move   앞 단계의 결과가 작업 폴더에 있으면 그 단계부터 다시 돌린다
  --judge=...   다 만든 뒤 judge.py로 새 파일과 견준다(여러 개 가능)

단계: see shape bones down move hair paint glb finish (각 스크립트의 맨 위 설명을 본다)
"""
import os
import subprocess
import sys
import time

STEPS = ["see", "shape", "bones", "down", "move", "hair", "paint", "glb", "finish"]
HERE = os.path.dirname(os.path.abspath(__file__))


def run(step, args):
    t0 = time.time()
    r = subprocess.run([sys.executable, os.path.join(HERE, step + ".py")] + args, capture_output=True, text=True)
    log = os.path.join(args[1], step + ".log")
    with open(log, "w") as f: f.write(r.stdout + r.stderr)
    print("%-6s %5.0f초  %s" % (step, time.time() - t0, "됨" if r.returncode == 0 else "실패: " + log), flush=True)
    return r.returncode == 0


def main(argv):
    pos = [a for a in argv if not a.startswith("--")]
    if len(pos) != 3: print(__doc__); return 2
    cfg, work, out = pos
    start = next((a.split("=", 1)[1] for a in argv if a.startswith("--from=")), STEPS[0])
    judge = [a.split("=", 1)[1] for a in argv if a.startswith("--judge=")]
    os.makedirs(work, exist_ok=True); os.makedirs(out, exist_ok=True)
    for step in STEPS[STEPS.index(start):]:
        if not run(step, [cfg, work] + ([out] if step in ("glb", "finish") else [])): return 1
    if judge:
        import json
        name = json.load(open(cfg))["export"]["name"]
        pic = json.load(open(cfg))["pictures"]["down"]                         # 인물의 팔을 내린 그림과 윤곽을 견준다
        r = subprocess.run([sys.executable, os.path.join(HERE, "judge.py"), work, "new=" + os.path.join(out, name + ".glb")] + judge + ["--picture=" + pic], text=True)
        return r.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
