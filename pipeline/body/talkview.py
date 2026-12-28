"""말 걸기의 카메라로 얼굴을 찍어, 원본의 도는 영상에서 같은 각도의 장과 나란히 놓는다 (사용자: "너도 그걸 얼굴 리뷰하는데 쓰도록 추가하고", 2026-12-28).

    python3 pipeline/body/talkview.py <설정.json> <결과.jpg> 이름=<glb> [...] [--time=noon] [--reuse]

- 폰에서 사용자가 보는 것과 같은 화면이다: 게임의 말 걸기(talk.gd)로 "이야기하기"를 고르고, 손가락으로 돌린 것처럼 카메라를 돌려 찍는다
  (--test=talkfilm, 폰의 화면 크기 2340x1080). 빛, 그림자, 톤 매핑, 시선이 모두 게임의 것이다.
- glb마다 같은 폴더의 <이름>-limb.png와 함께 게임의 assets/people/에 넣고 찍은 뒤, 저장소의 결과(설정의 views.restore)로 되돌린다.
  게임 폴더는 GAME 환경 변수로 바꿀 수 있다(빌드처럼 푼 사본에서 찍을 때).
- 상대는 말하는 동안 이쪽을 보느라 고개를 돌린다. 그래서 돌린 각이 아니라, 얼굴이 향한 쪽에서 잰 카메라의 각(testrun.gd의 SEEN 줄)으로 영상의 장을 고른다.
- 첫 줄은 원본(도는 영상의 장), 다음 줄부터 glb의 판이다. 칸마다 머리의 크기와 자리가 같다(1 m의 화소와 머리 가운데의 자리로 맞춘다).
  영상은 1.6 m 떨어진 곳에서, 말 걸기는 그보다 가까이에서 찍으므로 코처럼 앞으로 나온 곳이 게임에서 조금 더 크게 보인다.
- 설정의 talk: who, shots(각도 목록), box(머리 가운데에서 왼쪽, 위, 오른쪽, 아래로 자르는 크기, m), size(게임이 모델을 키우는 몫), videos(영상, 장마다의 카메라, 영상의 원점에서 머리 가운데까지의 화소 mid).
"""
import json, os, re, shutil, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GAME = os.environ.get("GAME", os.path.join(ROOT, "game", "godot"))
GODOT = os.environ.get("GODOT", "/opt/godot-dl/Godot_v4.8-stable_linux.x86_64")
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"


def shoot(T, glb, out, time, reuse):
    """glb를 게임에 넣고 각도마다 찍는다. 반환: [(그림, 각, 위아래, x, y, 1 m의 화소)]"""
    os.makedirs(out, exist_ok=True); log = os.path.join(out, "film.log")
    if not (reuse and os.path.exists(log)):
        people = os.path.join(GAME, "assets", "people"); base = os.path.splitext(os.path.basename(glb))[0]
        for src in (glb, os.path.join(os.path.dirname(glb), base + "-limb.png")):
            if os.path.exists(src): shutil.copy(src, people)
        with open(os.path.join(out, "import.log"), "w") as f: subprocess.run([GODOT, "--headless", "--path", GAME, "--import"], stdout=f, stderr=subprocess.STDOUT, timeout=1500)
        shots = ",".join("face:2:%g" % a if a else "face:2" for a in T["shots"])
        with open(log, "w") as f:
            subprocess.run(["sh", "tools/godot.sh", "--fixed-fps", "30", "--", "--test=talkfilm", "--who=" + T["who"], "--time=" + time, "--shots=" + shots, "--out=" + os.path.abspath(out)],
                           cwd=GAME, stdout=f, stderr=subprocess.STDOUT, timeout=1500, env=dict(os.environ, SCREEN="2340x1080"))
    rows = []
    for m in re.finditer(r"^SEEN (\S+) yaw (\S+) pitch (\S+) x (\S+) y (\S+) px_per_m (\S+) dist (\S+)(?: view (\S+))?", open(log, errors="ignore").read(), re.M):
        f = os.path.join(out, m[1]); k = Image.open(f).height / float(m[8] or 720)                # 게임이 적은 자리는 화면의 논리 크기(높이 720)의 것이다
        rows.append((f, float(m[2]), float(m[3])) + tuple(float(m[j]) * k for j in (4, 5, 6)))
    return rows


def video(T):
    """도는 영상의 장과 장마다의 카메라. 반환: [(영상, 장 번호, 각(도), 1 m의 화소, 가운데 x, y)]"""
    rows = []
    for v in T["videos"]:
        z = np.load(os.path.join(ROOT, v["cams"]))["P"]
        for i, p in enumerate(z): rows.append((os.path.join(ROOT, v["file"]), i, np.degrees(p[0]) * v.get("sign", 1), p[3] * 1000.0, p[4] + v["mid"][0] * np.sin(p[0]), p[5] + v["mid"][1]))
    return rows


def frame(path, i, tmp):
    f = os.path.join(tmp, "%s-%03d.png" % (os.path.splitext(os.path.basename(path))[0], i))
    if not os.path.exists(f): subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-vf", "select=eq(n\\,%d)" % i, "-vsync", "0", "-frames:v", "1", f], check=True)
    return Image.open(f).convert("RGB")


def cell(im, x, y, ppm, box, h):
    """머리 가운데 (x, y)에서 box(m)만큼 잘라 높이 h로 맞춘다"""
    l, t, r, b = box; k = h / ((t + b) * ppm); w = int(round((l + r) * ppm * k))
    return im.transform((w, h), Image.AFFINE, (1 / k, 0, x - l * ppm, 0, 1 / k, y - t * ppm), Image.BICUBIC, fillcolor=(235, 235, 235))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]; opt = dict((a[2:].split("=", 1) + ["1"])[:2] for a in sys.argv[1:] if a.startswith("--"))
    cfg = json.load(open(args[0])); T = cfg["talk"]; dest = args[1]; time = opt.get("time", "noon"); H = 520
    work = os.path.splitext(dest)[0]; os.makedirs(work, exist_ok=True); sets = []
    try:
        for k, a in enumerate(args[2:]):
            name, glb = a.split("=", 1); sets.append((name, shoot(T, glb, os.path.join(work, "v%d" % k), time, "reuse" in opt)))
    finally:
        for f in cfg["views"]["restore"]: shutil.copy(os.path.join(ROOT, f), os.path.join(GAME, "assets", "people"))
        # 파일만 되돌리면 게임은 마지막에 찍은 판의 캐시(.godot/imported)를 계속 쓴다. 그 폴더에서 다른 시험을 하면 옛 모델로 재게 된다(12-28에 겪었다)
        subprocess.run([GODOT, "--headless", "--path", GAME, "--import"], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, timeout=1500)
    V = video(T); font = ImageFont.truetype(FONT, 22); size = T["size"]
    n = len(sets[0][1]); assert all(len(s[1]) == n for s in sets), "찍은 장의 수가 판마다 다르다"
    order = np.argsort([s[1] for s in sets[0][1]]); rows = []
    ref = []
    for j in order:                                                                            # 영상에 없는 각도(뒤)는 비워 둔다
        yaw = sets[0][1][j][1]; q = min(V, key=lambda r: abs(r[2] - yaw)); near = abs(q[2] - yaw) < 6
        im = cell(frame(q[0], q[1], work), q[4], q[5], q[3], [b / size for b in T["box"]], H) if near else None
        ref.append((im, "원본 영상 %.0f도" % q[2] if near else "영상에 없는 각도"))
    rows.append(ref)
    for name, s in sets: rows.append([(cell(Image.open(s[j][0]).convert("RGB"), s[j][3], s[j][4], s[j][5], T["box"], H), "%s %.0f도" % (name, s[j][1])) for j in order])
    w = max(c[0].width for r in rows for c in r if c[0] is not None); o = Image.new("RGB", (n * (w + 8), len(rows) * (H + 38)), "white"); d = ImageDraw.Draw(o)
    for i, r in enumerate(rows):
        for k, (im, t) in enumerate(r):
            if im is not None: o.paste(im, (k * (w + 8), i * (H + 38) + 32))
            d.text((k * (w + 8) + 6, i * (H + 38) + 4), t, fill=(0, 0, 0), font=font)
    o.save(dest, quality=92); print(dest, o.size)


if __name__ == "__main__": main()
