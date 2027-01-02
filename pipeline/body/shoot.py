"""shoot.py: 게임을 띄워 둔 채 모델, 텍스처, 빛 지도, 셰이더를 바꿔 넣으며 얼굴을 같은 카메라로 되풀이해 찍는다.

    python3 pipeline/body/shoot.py setup <촬영장>                     # 저장소의 게임을 베끼고 촬영 기능(shoot.patch)을 더한다. 저장소의 게임은 바뀌지 않는다
    python3 pipeline/body/shoot.py shot <촬영장> <나갈 폴더> [--cams=pipeline/body/cams/lady.json] [--model=폴더] [--look=json] [--shader=파일] [--scenes=noon,evening,hall] [--studio] [--clothes]
    python3 pipeline/body/shoot.py close <촬영장>

--model: 폴더에 있는 <인물>-*.glb와 png를 게임에 넣는다(없는 파일은 지금 것을 그대로 쓴다). --look: 게임의 data/<인물>.json으로 넣을 설정. --clothes: 수영복 모델을 빼고 낮 옷 모델을 찍는다.
--scenes에 evening+45처럼 적으면 인물이 그만큼(도) 돌아서서, 해를 마주 보거나 등진 그림을 얻는다(아무 빛에나 붙인다). 저녁과 늦은 오후는 +45 둘레에서 카메라가 왼쪽 62도일 때 해가 바로 뒤에 온다.
--scenes의 hall-b, hall-l, hall-r: 밤에 집 안에서 화덕의 불을 등지거나(b) 옆으로 받는(l, r) 장면. hall(불을 마주 본 장면)에서는 보이지 않던 턱 밑의 흠이 여기에서 보인다. 불을 켠 채 인물이 아니라 빛을 옮긴다.
--studio: 사진과 같은 고른 흰 빛과 회색 배경. facescore.py의 모양 채점에 쓴다. --who: 인물의 이름(기본 lady).
게임이 떠 있지 않으면 스스로 띄운다(약 5분). 한 세트는 60~90초다. 그림은 1600x900, 한낮의 그림은 noon-<각도>.png다.
지키는 것 (값은 모두 Claude가 정했다)
  - 해상도 배율은 세트마다 1로 되돌린다. 게임의 자동 화질이 되풀이하는 동안 해상도를 낮춰서 뒤의 그림이 흐려진 일이 있다(wiki/method/metric-vs-perception.md).
  - 스튜디오의 빛으로 찍은 바로 다음에는 저녁이 한낮의 빛으로 찍힌다. 그래서 그때에는 한낮을 한 장 먼저 찍는다.
  - 찍을수록 메모리를 더 쓰므로 LIMIT 세트마다 게임을 새로 띄운다. 게임은 12 GB쯤 쓴다. 메모리를 많이 쓰는 스크립트(anglepaint.py, faceturn.py)는 close 뒤에 돌린다.
필요한 것: Godot 4.8(GODOT 환경 변수, 기본은 game/godot/tools/godot.sh와 같다), xvfb-run, lavapipe
"""
import glob, json, os, shutil, signal, subprocess, sys, time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GODOT = os.environ.get("GODOT", "/opt/godot-dl/Godot_v4.8-stable_linux.x86_64")
STUDIO = "0.7/1.4/1.0/-20/30"                                              # 하늘빛/앞빛/노출/앞빛의 방위(도)/높이(도)
LIMIT = 25


class Stage:
    def __init__(self, top):
        self.top = os.path.abspath(top); self.game = self.top + "/game/godot"; self.keep = self.top + "/keep"; self.next = self.top + "/next.json"; self.log = self.top + "/loop.log"; self.memo = self.top + "/state.json"
        self.env = dict(os.environ, XDG_DATA_HOME=self.top + "/data", SCREEN="1600x900")
        self.state = json.load(open(self.memo)) if os.path.exists(self.memo) else {"pid": 0, "sets": 0, "studio": False}

    def save(self): json.dump(self.state, open(self.memo, "w"))

    def alive(self):
        try: os.kill(self.state["pid"], 0) if self.state["pid"] else 1 / 0
        except (OSError, ZeroDivisionError): return False
        return "Z" not in open("/proc/%d/stat" % self.state["pid"]).read().rsplit(")", 1)[1].split()[0]

    def load(self): subprocess.run([GODOT, "--headless", "--path", self.game, "--import"], env=self.env, stdout=open(self.top + "/import.log", "w"), stderr=subprocess.STDOUT, timeout=900)

    def setup(self):
        if os.path.exists(self.top): sys.exit("이미 있는 폴더다: " + self.top)
        os.makedirs(self.keep); shutil.copytree(ROOT + "/game", self.top + "/game", ignore=shutil.ignore_patterns(".godot", "screenshots", "review", "build"))
        for d in ("pipeline", "inputs", "tests"): os.symlink(ROOT + "/" + d, self.top + "/" + d)
        subprocess.run(["git", "apply", ROOT + "/pipeline/body/shoot.patch"], cwd=self.top, check=True, env=dict(os.environ, GIT_CEILING_DIRECTORIES=os.path.dirname(self.top)))
        subprocess.run(["sh", self.game + "/tools/sync_assets.sh"], check=True); self.load(); self.load(); self.save(); print("촬영장", self.top)

    def close(self):
        if self.alive(): os.killpg(self.state["pid"], signal.SIGTERM)
        self.state.update(pid=0, sets=0, studio=False); self.save()

    def open(self, who, cams):
        self.close(); first = self.top + "/first"; os.makedirs(first, exist_ok=True); json.dump({"warm": cams["warm"]}, open(first + "/cams.json", "w"))
        if os.path.exists(self.next): os.remove(self.next)
        p = subprocess.Popen(["sh", "tools/godot.sh", "--fixed-fps", "30", "--", "--test=face", "--who=" + who, "--scale=1.0", "--scenes=noon", "--dump=1", "--out=" + first, "--headcams=" + first + "/cams.json", "--loop=" + self.next],
                             cwd=self.game, env=self.env, stdout=open(self.log, "w"), stderr=subprocess.STDOUT, start_new_session=True)
        self.state["pid"] = p.pid; self.save()

    def ask(self, out, cams, args, reload=()):
        """게임에 한 세트를 부탁하고 다 찍을 때까지 기다린다"""
        os.makedirs(out, exist_ok=True); json.dump(cams, open(out + "/cams.json", "w")); line = "LOOPED " + out; had = open(self.log).read().count(line + "\n")
        json.dump({"reload": list(reload), "args": dict(args, out=out, headcams=out + "/cams.json"), "drop": [] if "studio" in args else ["studio"]}, open(self.next + ".tmp", "w")); os.replace(self.next + ".tmp", self.next)
        while open(self.log).read().count(line + "\n") == had:
            if not self.alive(): sys.exit("게임이 꺼졌다. 메모리가 모자랐을 수 있다: " + self.log)
            time.sleep(1)
        self.state["sets"] += 1; self.state["studio"] = "studio" in args; self.save()

    def shot(self, out, o):
        who = o.get("who", "lady"); out = os.path.abspath(out); cams = json.load(open(o.get("cams", ROOT + "/pipeline/body/cams/%s.json" % who))); cams = {"warm": cams.get("warm", next(iter(cams.values()))), **cams}
        for f in glob.glob(out + "/*.png"): os.remove(f)
        put = {}; people = self.game + "/assets/people/"; swim = "%s-swim.glb" % who
        for f in glob.glob(people + who + "-*"):                                                 # 처음 것을 남겨 둔다. --clothes로 뺀 모델을 다시 넣을 때 쓴다
            if f.endswith((".glb", ".png")) and not os.path.exists(self.keep + "/" + os.path.basename(f)): shutil.copy(f, self.keep)
        if "model" in o:
            for f in sorted(glob.glob(o["model"] + "/" + who + "-*")):
                if f.endswith((".glb", ".png")): put[os.path.basename(f)] = f; shutil.copy(f, self.keep)
        if "clothes" in o:
            put.pop(swim, None)
            for f in (swim, swim + ".import"):
                if os.path.exists(people + f): os.remove(people + f)
        elif not os.path.exists(people + swim) and os.path.exists(self.keep + "/" + swim): put[swim] = self.keep + "/" + swim
        for n, f in put.items(): shutil.copy(f, people + n + ".tmp0"); os.replace(people + n + ".tmp0", people + n)
        reload = ["res://assets/people/" + n for n in sorted(put, key=lambda n: n.endswith(".glb"))]
        if "look" in o: shutil.copy(o["look"], self.game + "/data/%s.json" % who)
        if "shader" in o: n = os.path.basename(o["shader"]); shutil.copy(o["shader"], self.game + "/shaders/" + n); reload.append("res://shaders/" + n)
        if put or "clothes" in o: self.load()
        if not self.alive() or self.state["sets"] >= LIMIT: self.open(who, cams)
        args = {"who": who, "scenes": o.get("scenes", "noon")}
        if "studio" in o: args["studio"] = STUDIO if o["studio"] == "1" else o["studio"]
        elif self.state["studio"] and args["scenes"] != "noon": self.ask(self.top + "/first", {"warm": cams["warm"]}, {"who": who, "scenes": "noon"}, reload)
        self.ask(out, cams, args, reload); print("찍음", out, len(glob.glob(out + "/*.png")), "장")


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]; o = dict((x[2:].split("=", 1) + ["1"])[:2] for x in sys.argv[1:] if x.startswith("--")); s = Stage(a[1])
    {"setup": s.setup, "close": s.close, "shot": lambda: s.shot(a[2], o)}[a[0]]()


if __name__ == "__main__": main()
