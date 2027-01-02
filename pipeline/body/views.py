"""게임 안에서 인물을 앞, 왼쪽 옆, 뒤에서 찍어 원본 그림과 견준다 (사용자: "문제점이 수정될때마다 인게임 내에서 정면, 측면, 뒷면 사진을 찍어서 원본 사진과 대조한 것을 나에게 보여줘", 12-27).

    python3 pipeline/body/views.py <설정.json> <작업 폴더> <결과.jpg> 이름=<glb>[@<그 glb의 작업 폴더>] [...] [--reuse]

- 작업 폴더에는 make.py가 만든 see.npz와 down.npz가 있어야 한다 (그림의 축척과 자리).
- glb마다 같은 폴더의 <인물>-*.png(텍스처와 각도별 빛 지도)와 함께 게임의 assets/people/에 넣고, 가져오기를 한 뒤, 시험(--test=film)으로 세 방향을 찍는다.
  다 찍으면 assets/people/을 처음의 내용으로 되돌리고, 설정의 views.restore는 저장소의 결과로 되돌린다.
- 카메라는 9 m 떨어져 배꼽 높이에서 수평으로, 세로 화각 12도로 찍는다: 원근이 거의 없는 입력 그림과 같게 하려는 것이다.
- 그림은 게임의 카메라와 같은 축척으로 다시 그려서, 원본 그림의 칸과 게임의 칸에 겹쳐 그린 원본의 윤곽(빨강)이 같은 자리에 온다.
  세 방향 모두 팔을 내린 그림과 견준다(pictures.down, down_left, down_back). 설정에 down_left나 down_back이 없으면 그 방향은 T 자세 그림과 견준다.
  게임의 인물은 서 있기 동작의 2.6초 장면이다.
- 팔을 내린 옆과 뒤 그림의 축척과 자리는 같은 방향의 T 자세 그림(see.py가 정함)에서 옮겨 온다: 키(정수리에서 발바닥)의 비로 축척을,
  발바닥으로 높이를, 두 그림에서 같은 모습인 다리(무릎 아래에서 발목 위)의 가운데로 가로의 자리를 맞춘다.
  (사용자: "결과가 나올때마다 인게임 내에서, 팔 내린 앞 옆 뒤랑 비교한 스크린샷을 첨부해", 12-27)
- glb 뒤에 @작업 폴더를 붙이면 T 자세로도 찍어서 T 자세 그림 세 장과 견준다(<결과>-t.jpg). T 자세는 보기 전용 glb로 만든다: 그 작업 폴더의
  move.npz에서 서 있기(idle)를 T 자세(bones.npz의 쉬는 자세, 발바닥을 땅에 놓음)로 바꿔 glb.py로 쓰고, 텍스처와 빛 지도는 glb 곁의 것을 넣는다. 게임의 코드는 바꾸지 않는다.
  (사용자: "T자 포즈하고도 비교해. 그럼 비교는 총 6번을 하는거야", 12-27)
- 원본의 윤곽은 모형과 같은 자리에 놓는다: 그림의 축척은 0.1.102의 머리에 맞춰 정했으므로, glb마다 동작 속 머리가 묶은 자세보다 오른 만큼
  (judge.Glb.head_rise: 발바닥을 땅에 놓으려고 몸 전체를 올린 몫) 윤곽도 올린다. 그림의 다리(엉덩관절과 발목 사이)는 모형과 같은
  배율로 늘여 그린다(shape.npz의 legs_map): 사용자가 고른 7.8등신은 그림(7.5등신)의 다리를 늘인 것이라, 늘이지 않으면 발이 7 cm 어긋난다.
- 게임의 칸에는 땅(발이 딛는 높이)과 땅에서 172 cm의 높이에 파란 점선을 긋는다(사용자: "인게임 내에서 172cm 가 되어야", 12-27).
- 윤곽은 셋이다: 원본의 몸(빨강: 머리카락을 뺀 얼굴, 목, 등, 허리와 팔다리. 머리카락은 see.py와 같은 분할 모델로 찾는다), 원본의 머리카락(주황),
  모형의 몸(하늘색: 머리카락과 속눈썹을 뺀 메시를 서 있기의 같은 장면으로 게임과 같은 축척에 비춘다). 머리카락의 윤곽만으로는 그 안쪽의
  얼굴, 목, 등의 선을 견줄 수 없다(사용자: "머리카락 말고 얼굴, 목, 등, 허리의 실루엣하고도 비교를 해. 머리카락 실루엣 안쪽으로는 라인이 안맞잖아", 12-27).
  원본에서 머리카락이 몸의 앞(카메라 쪽)에 걸친 곳은 빨간 선이 몸이 아니라 머리카락의 가장자리를 따른다.
"""
import hashlib, os, sys, json, shutil, subprocess, glob
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, see as SEE
from down import calibrate
import judge as J

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GAME = os.environ.get("GAME", os.path.join(ROOT, "game", "godot"))                              # 빌드처럼 푼 사본에서 찍을 때 바꾼다
GODOT = os.environ.get("GODOT", "/opt/godot-dl/Godot_v4.8-stable_linux.x86_64")
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
REUSE = False                                                                                  # --reuse: 이미 찍은 그림이 있으면 판만 다시 만든다


KEPT = {}                                                                                      # 게임 폴더에서 덮어쓴 파일의 처음 내용


def beside(glb):
    """glb와 함께 게임에 넣을 그림: 같은 폴더의 <인물>-*.png(몸과 얼굴의 텍스처, 각도별 빛 지도)"""
    d = os.path.dirname(os.path.abspath(glb)); who = os.path.basename(glb).split("-")[0]; return sorted(os.path.join(d, f) for f in os.listdir(d) if f.startswith(who + "-") and f.endswith(".png"))


def shoot(cfg, glb, out):
    """glb 하나를 게임에 넣고 세 방향을 찍는다. 반환: 방향 이름 → 그림 경로. REUSE면 이미 찍은 그림이 다 있을 때 다시 찍지 않는다"""
    V = cfg["views"]; people = os.path.join(GAME, "assets", "people"); base = os.path.splitext(os.path.basename(glb))[0]
    done = {k: os.path.join(out, "%s-v0-c%d-000.png" % (V["time"], i)) for i, k in enumerate(V["angles"])}
    # glb 곁에 없는 그림은 저장소의 게임 파일로 채운다. 안 그러면 바로 앞에 찍은 판의 그림이 남아 섞인다(12-29에 0.1.208의 칸에 새 후보의 머리카락이 들어갔다)
    who = os.path.basename(glb).split("-")[0]; put = {os.path.basename(f): f for f in beside(os.path.join(ROOT, "pipeline", "results", who, who + "-"))}; put.update({os.path.basename(f): f for f in [glb] + beside(glb)})
    mark = os.path.join(out, "shot.json"); now = {k: hashlib.sha1(open(f, "rb").read()).hexdigest() for k, f in sorted(put.items())}
    # 다시 쓰는 것은 같은 파일로 찍은 그림뿐이다. 이름만 같고 내용이 다른 판의 옛 그림을 쓰지 않는다
    if REUSE and os.path.exists(mark) and json.load(open(mark)) == now and all(os.path.exists(f) for f in done.values()): return done
    for f in [mark] + list(done.values()):
        if os.path.exists(f): os.remove(f)
    for src in put.values():
        to = os.path.join(people, os.path.basename(src)); KEPT.setdefault(to, open(to, "rb").read() if os.path.exists(to) else None); shutil.copy(src, to)
    with open(os.path.join(out, "import.log"), "w") as f: subprocess.run([GODOT, "--headless", "--path", GAME, "--import"], stdout=f, stderr=subprocess.STDOUT, timeout=1500)
    cams = ",".join("%g:%g:%g:%g" % (a, V["distance"], V["height"], V["height"]) for a in V["angles"].values())
    args = ["sh", "tools/godot.sh", "--fixed-fps", "30", "--", "--test=film", "--who=" + V["who"], "--scale=0.5", "--out=" + out, "--times=" + V["time"],
            "--from=" + V["place"], "--fov=%g" % V["fov"], "--cam=" + cams, "--warm=%g" % V["warm"]]
    with open(os.path.join(out, "film.log"), "w") as f: subprocess.run(args, cwd=GAME, stdout=f, stderr=subprocess.STDOUT, timeout=1500)
    if all(os.path.exists(f) for f in done.values()): json.dump(now, open(mark, "w"), indent=1)
    return done


def tpose_glb(cfg, work, dest, glb):
    """작업 폴더의 몸을 T 자세로 세운 보기 전용 glb를 dest에 쓴다(서 있기 동작이 T 자세다). 텍스처와 빛 지도는 glb 곁의 것을 쓴다: glb.py는 바탕 그림을 적으므로, 그대로 찍으면 칠을 고친 것이 T 자세의 칸에 보이지 않는다(12-29에 그렇게 찍힌 것을 찾았다). 반환: glb 경로"""
    import move as MV
    tw = os.path.join(dest, "tpose-work"); shutil.rmtree(tw, ignore_errors=True); os.makedirs(tw)
    for f in os.listdir(work):
        if f.endswith((".npz", ".png")) and f != "move.npz": os.symlink(os.path.abspath(os.path.join(work, f)), os.path.join(tw, f))
    bn = np.load(os.path.join(work, "bones.npz")); dn = np.load(os.path.join(work, "down.npz")); sh = np.load(os.path.join(work, "shape.npz"))
    mv = dict(np.load(os.path.join(work, "move.npz"))); rig = MV.Rig(bn, dn); F = 2
    W = np.repeat(bn["rest"][None].astype(float), F, 0)
    soles = {s: MV.sole_points(rig, bn, dn, float(sh["floor"]), s) for s in "LR"}
    W[:, :, 2, 3] -= min(MV.lowest(W, soles[s]).min() for s in "LR")                # 발바닥을 땅(파일 안 높이 0)에 놓는다
    Q, P = rig.local(W); mv.update({"idle.W": W, "idle.Q": Q, "idle.P": P})
    np.savez_compressed(os.path.join(tw, "move.npz"), **mv)
    # 어깨와 등을 다듬는 단계는 서 있는 자세에서 재므로 T 자세의 몸에 하면 팔이 뭉개진다(12-30). 그 단계를 뺀 glb에서는 T 자세의 관절 값만 얻고, 메시는 게임에 넣는 glb의 것을 쓴다
    plain = {k: v for k, v in C.config(cfg["_path"]).items() if k not in ("shoulder_fit", "shoulder_round")}; plain["upper_back"] = {k: v for k, v in (plain.get("upper_back") or {}).items() if k != "fair"}
    pc = os.path.join(tw, "tpose.json"); json.dump(plain, open(pc, "w"), ensure_ascii=False); out = os.path.join(dest, "tpose-glb")
    with open(os.path.join(dest, "tpose-glb.log"), "w") as f:
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "glb.py"), pc, tw, out], stdout=f, stderr=subprocess.STDOUT)
    if r.returncode: raise SystemExit("T 자세 glb를 쓰지 못했다: " + os.path.join(dest, "tpose-glb.log"))
    for src in beside(glb): shutil.copy(src, out)
    path = os.path.join(out, cfg["export"]["name"] + ".glb"); stand_t(glb, path); return path


def stand_t(glb, path):
    """glb의 서 있기를 path의 glb(T 자세)의 관절 값으로 바꿔 path에 덮어쓴다. 메시, 가중치, 걷기는 glb의 것이다."""
    import judge as J, shoulderfit as SF, struct
    t, g = J.Glb(path), J.Glb(glb); b = bytearray(g.b); tb = bytearray(t.b); node = lambda gl, i: gl.g["nodes"][i].get("name", i); val = {}
    for c in t.anims["idle"]["channels"]: val[(node(t, c["target"]["node"]), c["target"]["path"])] = SF.view(t, tb, t.anims["idle"]["samplers"][c["sampler"]]["output"])[0].copy()
    miss = 0
    for c in g.anims["idle"]["channels"]:
        k = (node(g, c["target"]["node"]), c["target"]["path"]); o = SF.view(g, b, g.anims["idle"]["samplers"][c["sampler"]]["output"])
        if k not in val:                                                         # T 자세에서 움직이지 않아 적지 않은 값: 마디의 처음 값이다. 위팔은 shoulder_fit이 길이를 바꾸므로 glb의 것을 쓴다
            n = c["target"]["node"] if k[0].startswith("upper_arm.") else None; own = g.g["nodes"][n] if n is not None else next(x for x in t.g["nodes"] if x.get("name") == k[0]); miss += 1
            val[k] = own.get(k[1], {"translation": [0, 0, 0], "rotation": [0, 0, 0, 1], "scale": [1, 1, 1]}[k[1]])
        o[:] = val[k]
    j = json.dumps(g.g, ensure_ascii=False, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4); b += b"\0" * (-len(b) % 4)
    open(path, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(b)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(b), 0x004E4942) + bytes(b)); print("T 자세의 관절 값 %d개를 넣음, 그 가운데 마디의 처음 값 %d개" % (len(val), miss))


def restore(cfg):
    people = os.path.join(GAME, "assets", "people")
    for to, old in KEPT.items(): os.remove(to) if old is None else open(to, "wb").write(old)
    if os.path.abspath(GAME) == os.path.join(ROOT, "game", "godot"):             # 푼 사본에서는 처음 내용만 되돌린다. 저장소의 파일을 더 넣으면 판이 섞인다
        for src in cfg["views"]["restore"]: shutil.copy(C.at(src), people)
    # 파일만 되돌리면 게임은 마지막에 찍은 판의 캐시(.godot/imported)를 계속 쓴다
    subprocess.run([GODOT, "--headless", "--path", GAME, "--import"], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, timeout=1500)
    for f in subprocess.run(["git", "ls-files", "--others", "--exclude-standard", "shaders/"], cwd=GAME, capture_output=True, text=True).stdout.split():
        os.remove(os.path.join(GAME, f))                               # 가져오기가 만든 셰이더의 .uid (저장소에 넣지 않는다)


def calibrate_like(view, mask, mask_t, cal_t, legs=(0.08, 0.42)):
    """같은 방향의 T 자세 그림(mask_t, cal_t)에서 팔을 내린 그림(mask)의 축척과 자리를 옮겨 온다"""
    def ends(m):
        rows = np.nonzero(m.any(1))[0]; return rows.min(), rows.max()
    s_t, u0_t, v0_t = cal_t; top_t, sole_t = ends(mask_t); top, sole = ends(mask)
    s = s_t * (sole_t - top_t) / (sole - top); v0 = sole + (v0_t - sole_t) * s_t / s
    off = []
    for z in np.linspace(legs[0], legs[1], 40):                         # 무릎 아래에서 발목 위: 두 그림에서 같은 모습
        rt, r = int(round(v0_t - z / s_t)), int(round(v0 - z / s)); ct, c = np.nonzero(mask_t[rt])[0], np.nonzero(mask[r])[0]
        if len(ct) and len(c): off.append((c.min() + c.max()) / 2 - ((ct.min() + ct.max()) / 2 - u0_t) * s_t / s)
    return (s, float(np.median(off)), v0)


def strings_off(img, mask, s, width=0.008):
    """윤곽에서 늘어진 끈을 뺀다: 줄마다 가로로 width m보다 좁은 수영복 색(어둡고 푸른)의 토막이 한쪽 끝에서 흰 배경에 닿으면 끈으로 본다.
    끈은 몸이 아니어서, 맨몸의 윤곽(빨간 선)이 끈을 감싸면 등이 실제보다 뒤에 있는 것처럼 보인다(12-27, 사용자: "끈이랑 등을 구분 못하면 어떻게 해?").
    등의 가슴띠처럼 몸을 가로지르는 넓은 토막과, 살 위에 놓인 끈(양쪽이 살)은 그대로 둔다"""
    f = img.astype(np.float32); lum = f.mean(-1); navy = (lum < 120) & (f[..., 2] > f[..., 0] - 20); bg = lum > 238
    m = mask.copy() if mask.shape == img.shape[:2] else None
    if m is None: return mask
    w = max(2, int(round(width / s))); n = 0
    for v in np.nonzero(navy.any(1))[0]:
        row = navy[v]; d = np.diff(np.r_[0, row.astype(np.int8), 0]); a, b = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
        for x0, x1 in zip(a, b):
            if x1 - x0 > w: continue
            if bg[v, max(x0 - 3, 0):x0].any() or bg[v, x1:x1 + 3].any(): m[v, x0:x1] = False; n += 1
    if not n: return m
    m = nd.binary_opening(m, iterations=1); lab, k = nd.label(m)                                   # 끈이 빠져 떨어져 나간 매듭 조각도 뺀다
    if k > 1:
        size = np.bincount(lab.ravel()); size[0] = 0; m = size[lab] > 0.02 * size.max()
    return m


def pictures(cfg, work, pose="down", only=None):
    """방향마다 (그림, 실루엣, 머리카락, 축척, 축의 이름, 그림의 이름). pose가 "t"면 T 자세 그림 세 장(see.py가 정한 축척). only: 이 방향들만"""
    see = np.load(os.path.join(work, "see.npz")); P = cfg["pictures"]; sh = cfg["see"]["shadow"]; out = {}
    fit = lambda m, img: m if m.shape == img.shape[:2] else np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize((img.shape[1], img.shape[0]), Image.NEAREST)) > 127
    seg = lambda img: SEE.hair(img, SEE.model_file(os.path.join(work, "models"), "selfie_multiclass.tflite", SEE.SEG_URL))
    if pose == "t":
        for k in only or ("front", "left", "back"):
            img = np.asarray(Image.open(C.at(P[k])).convert("RGB"))
            out[k] = (img, strings_off(img, fit(see["mask." + k], img), see["cal." + k][0]), fit(see["hair." + k], img), see["cal." + k], k, "T 자세 %s 그림" % {"front": "앞", "left": "옆", "back": "뒤"}[k])
        return out
    if not only or "front" in only:
        img = np.asarray(Image.open(C.at(P["down"])).convert("RGB")); m = SEE.silhouette(img, sh)
        cal = calibrate(img, m, float(see["height"]), float(see["floor"])); out["front"] = (img, strings_off(img, m, cal[0]), seg(img), cal, "front", "팔을 내린 앞 그림")
    for k in [k for k in ("left", "back") if not only or k in only]:
        img_t = np.asarray(Image.open(C.at(P[k])).convert("RGB")); mt = fit(see["mask." + k], img_t)
        name = {"left": "옆", "back": "뒤"}[k]
        if P.get("down_" + k):
            img = np.asarray(Image.open(C.at(P["down_" + k])).convert("RGB")); m = SEE.silhouette(img, sh)
            cal = calibrate_like(k, m, mt, see["cal." + k]); out[k] = (img, strings_off(img, m, cal[0]), seg(img), cal, k, "팔을 내린 %s 그림" % name)
        else:
            out[k] = (img_t, mt, fit(see["hair." + k], img_t), see["cal." + k], k, "T 자세 %s 그림" % name)
    return out


def model_mask(glb, view, size, at, cols, rows, shape):
    """게임 안 모형의 몸(머리카락과 속눈썹을 뺀 살)이 칸에서 차지하는 곳. 서 있기의 at초 장면, 원근이 거의 없으므로 평행으로 비춘다.
    cols(X), rows(Y): 게임의 m → 칸의 화소. 게임은 모형의 원점을 땅에 놓고 size배로 키운다"""
    gl = J.Glb(glb); t, W = gl.sample("idle"); f = int(np.argmin(np.abs(t - at % (t[-1] + (t[1] - t[0] if len(t) > 1 else 1)))))
    im = Image.new("L", (shape[1], shape[0]), 0); dr = ImageDraw.Draw(im)
    for p in gl.prims:
        if p["name"] in ("hair", "strand", "lash"): continue
        V = gl.skin(W[f:f + 1], p)[0] * size
        X = {"front": V[:, 0], "back": -V[:, 0], "left": -V[:, 2]}[view]
        U = np.stack([cols(X), rows(V[:, 1])], -1)
        for tri in p["tri"]: dr.polygon([tuple(U[i]) for i in tri], fill=255)
    return np.asarray(im) > 0


def edge(m, width=1):
    return nd.binary_dilation(m & ~nd.binary_erosion(m, iterations=1), iterations=width)


def board(cfg, work, shots, out_path, pose="down"):
    """shots: [(이름, 방향 → 그림 경로, 윤곽을 올릴 높이 m, glb)]"""
    V = cfg["views"]; size = V["size"]; pics = pictures(cfg, work, pose); x0, x1, y0, y1 = V["box_t" if pose == "t" else "box"]
    lm = np.load(os.path.join(work, "shape.npz"))["legs_map"]                                 # [늘이기 전, 늘인 뒤]의 높이
    pose_name = "T 자세" if pose == "t" else "팔을 내린 자세"
    f_big = ImageFont.truetype(FONT, 26); f_small = ImageFont.truetype(FONT, 20)
    rows = []
    for view in V["angles"]:
        img, mask, hair, cal, axis, src = pics[view]; tiles = []
        title = {"front": "앞", "left": "왼쪽 옆", "back": "뒤"}[view] + ", %s (원본: %s, 다리는 모형처럼 늘임)" % (pose_name, src)
        first = Image.open(shots[0][1][view]); W, H = first.size
        ppm = (H / 2) / (V["distance"] * np.tan(np.radians(V["fov"] / 2)))                    # 화소/m (몸의 가운데를 지나는 면)
        r_node = H / 2 + V["height"] * ppm                                                     # 발이 딛는 땅의 줄
        cs = np.arange(int(W / 2 + x0 * ppm), int(W / 2 + x1 * ppm)); rs = np.arange(max(0, int(r_node - y1 * ppm)), min(H, int(r_node - y0 * ppm)))
        cc, rr = np.meshgrid(cs, rs); h = (cc - W / 2) / ppm / size

        def draw(rise):
            """원본 그림을 게임의 칸에 다시 그린다: 모형을 rise(m)만큼 올린 자리, 다리는 모형처럼 늘인 그림"""
            z = np.interp((r_node - rr) / ppm / size - rise, lm[1], lm[0])                    # 게임의 m → 모형 파일의 m → 늘이기 전(그림)의 m
            Pm = {"front": np.stack([h, 0 * h, z], -1), "back": np.stack([-h, 0 * h, z], -1), "left": np.stack([0 * h, h, z], -1)}[view].reshape(-1, 3)
            uv = np.round(C.to_pixel(axis, Pm, cal)).astype(int).reshape(len(rs), len(cs), 2)
            ok = (uv[..., 0] >= 0) & (uv[..., 0] < img.shape[1]) & (uv[..., 1] >= 0) & (uv[..., 1] < img.shape[0])
            u = np.clip(uv[..., 0], 0, img.shape[1] - 1); v = np.clip(uv[..., 1], 0, img.shape[0] - 1)
            pic = np.where(ok[..., None], img[v, u], 255).astype(np.uint8); mk = ok & mask[v * mask.shape[0] // img.shape[0], u * mask.shape[1] // img.shape[1]]
            hk = mk & hair[v * hair.shape[0] // img.shape[0], u * hair.shape[1] // img.shape[1]]
            hk = nd.binary_opening(hk, iterations=2); body = nd.binary_opening(mk & ~hk, iterations=2)  # 머리카락을 뺀 몸: 얼굴, 목, 등, 허리의 윤곽
            return pic, edge(mk) & ~nd.binary_dilation(body, iterations=2), edge(body)
        pic, hair_line, body_line = draw(shots[-1][2]); pic = pic.copy(); pic[hair_line] = (255, 150, 0); pic[body_line] = (235, 30, 30)
        tiles.append(("원본 그림 (윤곽을 겹침)", Image.fromarray(pic)))
        ground, tall = int(round(r_node)) - rs[0], int(round(r_node - 1.72 * ppm)) - rs[0]
        for name, sh, rise, glb in shots:
            g = np.asarray(Image.open(sh[view]).convert("RGB"))[rs[0]:rs[-1] + 1, cs[0]:cs[-1] + 1].copy()
            for y in (ground, tall):                                                           # 땅과 172 cm의 파란 점선
                for yy in (y - 1, y):
                    if 0 <= yy < g.shape[0]: g[yy, (np.arange(g.shape[1]) // 8) % 2 == 0] = (20, 60, 255)
            _, hair_line, body_line = draw(rise)
            mm = model_mask(glb, view, size, V["warm"], lambda X: W / 2 + X * ppm - cs[0], lambda Y: r_node - Y * ppm - rs[0], g.shape[:2])
            g[hair_line] = (255, 150, 0); g[body_line] = (235, 30, 30); g[edge(mm) & ~body_line] = (0, 210, 255); t = Image.fromarray(g)
            ImageDraw.Draw(t).text((4, max(tall - 22, 0)), "172 cm", fill=(20, 60, 255), font=ImageFont.truetype(FONT, 18)); tiles.append((name, t))
        rows.append((title, tiles))
    tw, th = rows[0][1][0][1].size; gap = 10; head = 36; lab = 28; key = 40
    o = Image.new("RGB", (len(rows[0][1]) * (tw + gap) - gap, key + len(rows) * (th + head + lab)), "white"); d = ImageDraw.Draw(o); x = 6
    for c, s in (((235, 30, 30), "원본의 몸(머리카락을 뺀 얼굴, 목, 등, 허리, 팔다리)"), ((255, 150, 0), "원본의 머리카락"), ((0, 210, 255), "모형의 몸(머리카락을 뺀)"), ((20, 60, 255), "땅과 172 cm")):
        d.rectangle((x, 12, x + 26, 22), fill=c); d.text((x + 32, 4), s, fill=(0, 0, 0), font=f_small); x += 44 + int(d.textlength(s, font=f_small))
    f_small = ImageFont.truetype(FONT, 20 if tw > 380 else 16)
    for ri, (title, tiles) in enumerate(rows):
        y = key + ri * (th + head + lab); d.text((6, y + 4), title, fill=(0, 0, 0), font=f_big)
        for ci, (name, t) in enumerate(tiles):
            x = ci * (tw + gap); d.text((x + 4, y + head), name, fill=(0, 0, 0), font=f_small); o.paste(t, (x, y + head + lab))
    o.save(out_path, quality=90)
    return o.size


def rise_of(glb):
    gl = J.Glb(glb); _, W = gl.sample("idle"); return gl.head_rise(W)


def main(cfg_path, work, out_path, specs):
    cfg = C.config(cfg_path); cfg["_path"] = os.path.abspath(cfg_path); shots, tshots = [], []
    try:
        for spec in specs:
            name, rest = spec.split("=", 1); glb, _, gwork = rest.partition("@")
            d = os.path.join(work, "views", name.replace(" ", "_").replace("/", "_")); os.makedirs(d, exist_ok=True)
            shots.append((name, shoot(cfg, os.path.abspath(glb), d), rise_of(glb), glb))
            if gwork:
                dt = os.path.join(d, "t"); os.makedirs(dt, exist_ok=True); tg = tpose_glb(cfg, gwork, dt, glb)
                tshots.append((name, shoot(cfg, tg, dt), rise_of(tg), tg))
    finally:
        restore(cfg)
    print("%s: %s" % (out_path, board(cfg, work, shots, out_path)))
    if tshots:
        tp = os.path.splitext(out_path)[0] + "-t" + os.path.splitext(out_path)[1]; print("%s: %s" % (tp, board(cfg, work, tshots, tp, "t")))


if __name__ == "__main__":
    REUSE = "--reuse" in sys.argv; args = [a for a in sys.argv[1:] if a != "--reuse"]
    main(args[0], args[1], args[2], args[3:])
