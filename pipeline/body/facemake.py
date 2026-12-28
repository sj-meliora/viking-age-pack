"""facemake.py: 얼굴의 살 텍스처와 각도별 빛 지도를 원본에 맞추는 단계들을 명령 하나로 차례대로 돌린다.

    MODELS=<폴더> python3 pipeline/body/facemake.py <설정.json> <촬영장> <작업 폴더> [--from=<단계 번호>] [--to=<단계 번호>] [--dry]

make.py가 몸을 만드는 것처럼, 얼굴도 설정 하나로 다시 만들 수 있게 한다(사용자: "모델과 모델을 만드는 과정 그 자체까지 재사용 가능한 자산으로 확보"). 전에는 스크립트를 하나씩 손으로 돌렸다.
설정: face_make = {start 처음의 파일들(<작업>/now에 넣는다: 이름 → 경로), look 촬영에 쓸 게임 설정, steps 차례}. 차례의 한 줄은 다음의 하나다.
  - "shoot": 지금의 파일들을 촬영장에 넣고 한낮을 찍는다. 뒤의 단계는 가장 가까운 앞의 그림을 쓴다. "shoot bare"는 3D 속눈썹을 끄고 찍는다(anglepaint.py의 lash 차례가 쓴다)
  - "이름" 또는 "이름 덧붙일 말": 아래의 STEPS에 있는 스크립트를 지금의 파일에 돌리고, 결과로 바꾼다. 덧붙일 말은 스크립트에 그대로 넘긴다
단계마다 <작업>/<번호>-<이름>/에 결과를 남기므로 --from으로 중간부터 다시 돌릴 수 있다. 하나라도 실패하면 멈춘다.
메모리를 많이 쓰는 단계(HEAVY)의 앞에서는 촬영장의 게임을 닫는다. 도는 영상의 그림은 <작업>/video에서 읽는다(없으면 facescore.py가 만든다).
"""
import json, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..", "..")
HEAVY = {"anglepaint", "faceturn", "neckedge"}
# 스크립트마다: 고치는 파일, 인자. {in} 지금의 파일, {out} 나갈 파일, {now} 지금의 폴더, {to} 나갈 폴더, {glb} 모델, {shot} 가장 가까운 앞의 한낮 폴더, {before} 그 앞의 한낮 폴더
SKIN, TURN, NECK, HAIR = "skin.png", "turn-skin.png", "swim-turn-neck.png", "turn-hair.png"
STEPS = {
    "hairpaint": (SKIN, "{glb} {shot} {in} {out}"), "eyeball": (SKIN, "{in} {out}"), "eyepaint": (SKIN, "{in} {out}"), "photopaint": (SKIN, "{glb} {shot} {in} {out}"), "facedetail": (SKIN, "{glb} {shot} {in} {out}"),
    "anglepaint": (SKIN, "{glb} {shot} {in} {out}"), "skinpatch": (SKIN, "{in} {out}"), "evenpaint": (SKIN, "{glb} {in} {out}"), "grainlevel": (SKIN, "{glb} {shot} {in} {out}"), "lids": (SKIN, "{lids} {in} {out}"), "cornerpaint": (SKIN, "{glb} {shot} {in} {out}"),
    "faceturn": (TURN, "{glb} {shot} {in} {out}"), "turnspots": (TURN, "{in} {out}"), "eartone": (TURN, "{glb} {shot} {in} {out}"), "neckedge": (NECK, "{glb} {shot} {in} {out}"), "neckturn": (NECK, "{glb} {shot} {out}"),
    "underear": (None, "{glb} {shot} {now} {to}"), "relight": (None, "{glb} {before} {shot} {now} {to}"), "lashes": ("swim.glb", "{in} {out}"), "hairlight": (None, "{shot} {to}")}


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]; o = dict((x[2:].split("=", 1) + ["1"])[:2] for x in sys.argv[1:] if x.startswith("--")); cfg = json.load(open(a[0])); M = cfg["face_make"]; stage, work = os.path.abspath(a[1]), os.path.abspath(a[2]); who = M.get("who", "lady"); now = work + "/now"; os.makedirs(now, exist_ok=True)
    first, last = int(o.get("from", 0)), int(o.get("to", len(M["steps"]) - 1)); shots = []; env = dict(os.environ, FRAMES=os.environ.get("FRAMES", work + "/video"))
    if first == 0 and "dry" not in o:
        for n, p in M["start"].items(): shutil.copy(os.path.join(ROOT, p), "%s/%s-%s" % (now, who, n))
    run = lambda c, log: subprocess.run(c, env=env, cwd=ROOT, stdout=open(log, "w"), stderr=subprocess.STDOUT).returncode
    shoot = lambda *c: ["python3", HERE + "/shoot.py", *c]
    for i, line in enumerate(M["steps"]):
        name, *more = line.split(); to = "%s/%02d-%s" % (work, i, name); done = i < first
        if name == "shoot":
            shots.append(to)
            if done or i > last: continue
            print("%02d 찍기%s" % (i, " (속눈썹 없이)" if more else ""), flush=True); look = os.path.join(ROOT, M["look"])
            if more == ["bare"]: L = json.load(open(look)); L["look"]["lash"] = L["look"].get("lash", [0, 0, 0, 0])[:3] + [0.0]; look = work + "/bare.json"; json.dump(L, open(look, "w"))
            if "dry" not in o and run(shoot("shot", stage, to, "--model=" + now, "--look=" + look), work + "/%02d-shoot.log" % i): sys.exit("찍지 못했다: %s/%02d-shoot.log" % (work, i))
            continue
        if done: continue
        if i > last: break
        own, form = STEPS[name]
        if name == "neckedge" and more: own = TURN                                          # --jaw와 --face는 얼굴의 지도를 고친다
        f = "%s-%s" % (who, own) if own else ""; words = {"in": now + "/" + f, "out": to + "/" + f, "now": now, "to": to, "glb": "%s/%s-swim.glb" % (now, who), "shot": shots[-1] if shots else "", "before": shots[-2] if len(shots) > 1 else "", "lids": os.path.join(ROOT, M.get("lids", ""))}
        if name == "relight" and "--hair" in more or name == "relight" and "hairlight" in M["steps"][max(i - 2, 0):i]: words["before"] = next("%s/%02d-hairlight" % (work, j) for j in range(i - 1, -1, -1) if M["steps"][j] == "hairlight")      # 머리카락의 빛은 hairlight.py가 만든 목표 그림에 맞춘다
        order = ["python3", "%s/%s.py" % (HERE, name)] + (["thin"] if name == "lids" else []) + [os.path.abspath(a[0])] + [w.format(**words) for w in form.split()] + more; print("%02d %s" % (i, line), flush=True)
        if "dry" in o: print("   ", " ".join(order)); continue
        os.makedirs(to, exist_ok=True); [subprocess.run(shoot("close", stage)) for _ in [0] if name in HEAVY]
        if name == "neckturn" and "--start" not in more: shutil.copy(words["in"], words["out"])                 # 이 스크립트만 받은 지도를 제자리에서 고친다
        if run(order, to + ".log"): sys.exit("실패했다: %s.log" % to)
        for n in os.listdir(to):
            if n.startswith(who + "-"): shutil.copy(to + "/" + n, now)
    print("다 됐다. 결과:", now)


if __name__ == "__main__": main()
