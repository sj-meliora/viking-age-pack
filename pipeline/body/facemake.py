"""facemake.py: 얼굴이나 몸의 텍스처와 각도별 빛 지도를 원본에 맞추는 단계들을 명령 하나로 차례대로 돌린다.

    MODELS=<폴더> python3 pipeline/body/facemake.py <설정.json> <촬영장> <작업 폴더> [--from=<단계 번호>] [--to=<단계 번호>] [--dry]
    MODELS=<폴더> python3 pipeline/body/facemake.py <설정.json> <촬영장> <작업 폴더> --what=body_make --made=<make.py의 작업 폴더>      (몸)

make.py가 몸을 만드는 것처럼, 얼굴도 설정 하나로 다시 만들 수 있게 한다(사용자: "모델과 모델을 만드는 과정 그 자체까지 재사용 가능한 자산으로 확보"). 전에는 스크립트를 하나씩 손으로 돌렸다.
설정: face_make = {start 처음의 파일들(<작업>/now에 넣는다: 이름 → 경로), look 촬영에 쓸 게임 설정, steps 차례}. 차례의 한 줄은 다음의 하나다.
  - "shoot": 지금의 파일들을 촬영장에 넣고 한낮을 찍는다. 뒤의 단계는 가장 가까운 앞의 그림을 쓴다. "shoot bare"는 3D 속눈썹을 끄고 찍는다(anglepaint.py의 lash 차례가 쓴다)
  - "shoot body": 몸을 고른 빛(<단계>/st)과 한낮(<단계>/day)에 찍는다. 카메라는 cams/lady-body.json이다. 몸의 단계는 두 그림을 함께 읽는다
  - "이름" 또는 "이름 덧붙일 말": 아래의 STEPS에 있는 스크립트를 지금의 파일에 돌리고, 결과로 바꾼다. 덧붙일 말은 스크립트에 그대로 넘긴다
단계마다 <작업>/<번호>-<이름>/에 결과를 남기므로 --from으로 중간부터 다시 돌릴 수 있다. 하나라도 실패하면 멈춘다.
메모리를 많이 쓰는 단계(HEAVY)의 앞에서는 촬영장의 게임을 닫는다. 도는 영상의 그림은 <작업>/video에서 읽는다(없으면 facescore.py가 만든다).
"""
import json, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..", "..")
HEAVY = {"anglepaint", "faceturn", "neckedge", "bodylight", "bodypaint", "bodyscore", "bodyshade", "reliefpaint", "pitpaint"}
# 스크립트마다: 고치는 파일, 인자. {in} 지금의 파일, {out} 나갈 파일, {now} 지금의 폴더, {to} 나갈 폴더, {glb} 모델, {shot} 가장 가까운 앞의 한낮 폴더, {before} 그 앞의 한낮 폴더, {made} make.py의 작업 폴더(몸), {who} 인물의 이름
SKIN, TURN, NECK, HAIR, LIMB = "skin.png", "turn-skin.png", "swim-turn-neck.png", "turn-hair.png", "swim-limb.png"; BODY = "{made} {glb} {in} {shot}/st {out}"
STEPS = {
    "hairpaint": (SKIN, "{glb} {shot} {in} {out}"), "eyeball": (SKIN, "{in} {out}"), "eyepaint": (SKIN, "{in} {out}"), "photopaint": (SKIN, "{glb} {shot} {in} {out}"), "facedetail": (SKIN, "{glb} {shot} {in} {out}"),
    "anglepaint": (SKIN, "{glb} {shot} {in} {out}"), "skinpatch": (SKIN, "{in} {out}"), "evenpaint": (SKIN, "{glb} {in} {out}"), "grainlevel": (SKIN, "{glb} {shot} {in} {out}"), "lids": (SKIN, "{lids} {in} {out}"), "cornerpaint": (SKIN, "{glb} {shot} {in} {out}"),
    "faceturn": (TURN, "{glb} {shot} {in} {out}"), "turnspots": (TURN, "{in} {out}"), "eartone": (TURN, "{glb} {shot} {in} {out}"), "neckedge": (NECK, "{glb} {shot} {in} {out}"), "neckturn": (NECK, "{glb} {shot} {out}"),
    "glb": ("swim.glb", "{made} {to}"), "plain": (None, "{made}"), "lashes": ("swim.glb", "{in} {out}"), "hairlock": ("hair.png", "{in} {out}"), "hairback": ("hair.png", "{glb} {in} {out}"), "crownpaint": ("hair.png", "{in} {out} {glb}"), "underear": (None, "{glb} {shot} {now} {to}"), "relight": (None, "{glb} {before} {shot} {now} {to}"), "lashes": ("swim.glb", "{in} {out}"), "hairlight": (None, "{shot} {to}"),
    "bodylight": (NECK, "{made} {glb} {shot}/st,{shot}/day {in} {out}"), "bodypaint": (LIMB, "{made} {glb} {in} {shot}/st {shot}/day {out}"), "evenskin": (LIMB, "{glb} {in} {out}"), "bowpaint": (LIMB, BODY), "cuppaint": (LIMB, BODY), "bottompaint": (LIMB, BODY), "navelpaint": (LIMB, BODY), "clavpaint": (LIMB, "{made} {glb} {in} {out}"), "innerleg": (LIMB, "{glb} {in} {out}"), "skingrain": (LIMB, "{glb} {in} {out}"), "footpaint": (LIMB, "{made} {glb} {in} {out}"), "strapmesh": ("swim.glb", "{in} {out}"), "hairshade": (LIMB, "{glb} {in} {hair} {out}"), "reliefpaint": (LIMB, BODY),
    "strappaint": (None, "{made} {now}/{who}-swim-limb.png {to}/{who}-swim-limb.png {now}/{who}-swim-turn-neck.png {to}/{who}-swim-turn-neck.png --glb={glb}"), "bodyshade": (NECK, "{made} {glb} {shot}/st,{shot}/day {in} {out}"), "pitpaint": (None, "{made} {glb} {now}/{who}-swim-limb.png {shot}/st {to}/{who}-swim-limb.png {now}/{who}-swim-turn-neck.png {to}/{who}-swim-turn-neck.png"),
    "bodyscore": (None, "{made} {to} 판={glb}:{shot}/st,{shot}/day")}


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]; o = dict((x[2:].split("=", 1) + ["1"])[:2] for x in sys.argv[1:] if x.startswith("--")); cfg = json.load(open(a[0])); M = cfg[o.get("what", "face_make")]; made = os.path.abspath(o.get("made", "")); stage, work = os.path.abspath(a[1]), os.path.abspath(a[2]); who = M.get("who", "lady"); now = work + "/now"; os.makedirs(now, exist_ok=True)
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
            print("%02d 찍기%s" % (i, " (속눈썹 없이)" if more == ["bare"] else ""), flush=True); look = os.path.join(ROOT, M["look"])
            if more == ["bare"]: L = json.load(open(look)); L["look"]["lash"] = L["look"].get("lash", [0, 0, 0, 0])[:3] + [0.0]; look = work + "/bare.json"; json.dump(L, open(look, "w"))
            for d, c in ((("/st", ["--studio"]), ("/day", [])) if more == ["body"] else (("", None),)):
                if "dry" not in o and run(shoot("shot", stage, to + d, "--model=" + now, "--look=" + look, *([] if c is None else ["--cams=" + HERE + "/cams/lady-body.json"] + c)), work + "/%02d-shoot.log" % i): sys.exit("찍지 못했다: %s/%02d-shoot.log" % (work, i))
            continue
        if done: continue
        if i > last: break
        own, form = STEPS[name]
        if name == "neckedge" and more: own = TURN                                          # --jaw와 --face는 얼굴의 지도를 고친다
        f = "%s-%s" % (who, own) if own else ""; words = {"in": now + "/" + f, "out": to + "/" + f, "now": now, "hair": "%s/%s-hair.png" % (now, who), "to": to, "glb": "%s/%s-swim.glb" % (now, who), "shot": shots[-1] if shots else "", "before": shots[-2] if len(shots) > 1 else "", "lids": os.path.join(ROOT, M.get("lids", "")), "made": made, "who": who}
        if name == "relight" and "--hair" in more or name == "relight" and "hairlight" in M["steps"][max(i - 2, 0):i]: words["before"] = next("%s/%02d-hairlight" % (work, j) for j in range(i - 1, -1, -1) if M["steps"][j] == "hairlight")      # 머리카락의 빛은 hairlight.py가 만든 목표 그림에 맞춘다
        order = ["python3", "%s/%s.py" % (HERE, name)] + (["thin"] if name == "lids" else []) + [os.path.abspath(a[0])] + [w.format(**words) for w in form.split()] + more; print("%02d %s" % (i, line), flush=True)
        if "dry" in o: print("   ", " ".join(order)); continue
        os.makedirs(to, exist_ok=True); os.makedirs(env["FRAMES"], exist_ok=True)
        if not os.path.lexists(to + "/video"): os.symlink(os.path.abspath(env["FRAMES"]), to + "/video")      # 단계마다 도는 영상을 따로 풀어서 한 단계에 350 MB, 모두 10 GB를 쓰고 디스크가 가득 찼다(12-31)
        [subprocess.run(shoot("close", stage)) for _ in [0] if name in HEAVY]
        if name == "neckturn" and "--start" not in more: shutil.copy(words["in"], words["out"])                 # 이 스크립트만 받은 지도를 제자리에서 고친다
        if run(order, to + ".log"): sys.exit("실패했다: %s.log" % to)
        for n in os.listdir(to):
            if n.startswith(who + "-"): shutil.copy(to + "/" + n, now)
    print("다 됐다. 결과:", now)


if __name__ == "__main__": main()
