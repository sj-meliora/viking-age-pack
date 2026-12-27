"""게임 안에서 인물을 앞, 왼쪽 옆, 뒤에서 찍어 원본 그림과 견준다 (사용자: "문제점이 수정될때마다 인게임 내에서 정면, 측면, 뒷면 사진을 찍어서 원본 사진과 대조한 것을 나에게 보여줘", 12-27).

    python3 pipeline/body/views.py <설정.json> <작업 폴더> <결과.jpg> 이름=<glb> [이름=<glb> ...]

- 작업 폴더에는 make.py가 만든 see.npz와 down.npz가 있어야 한다 (그림의 축척과 자리).
- glb마다 같은 폴더의 <이름>-limb.png와 함께 게임의 assets/people/에 넣고, 가져오기를 한 뒤, 시험(--test=film)으로 세 방향을 찍는다.
  다 찍으면 assets/people/의 두 파일을 저장소의 결과(설정의 views.restore)로 되돌린다.
- 카메라는 9 m 떨어져 배꼽 높이에서 수평으로, 세로 화각 12도로 찍는다: 원근이 거의 없는 입력 그림과 같게 하려는 것이다.
- 그림은 게임의 카메라와 같은 축척으로 다시 그려서, 원본 그림의 칸과 게임의 칸에 겹쳐 그린 원본의 윤곽(빨강)이 같은 자리에 온다.
  앞은 팔을 내린 그림(down)과, 옆과 뒤는 T 자세 그림과 견준다 (팔을 내린 옆과 뒤 그림은 없다). 게임의 인물은 서 있기 동작의 2.6초 장면이다.
"""
import os, sys, json, shutil, subprocess, glob
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, see as SEE
from down import calibrate

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GAME = os.path.join(ROOT, "game", "godot")
GODOT = os.environ.get("GODOT", "/opt/godot-dl/Godot_v4.8-stable_linux.x86_64")
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"


def shoot(cfg, glb, out):
    """glb 하나를 게임에 넣고 세 방향을 찍는다. 반환: 방향 이름 → 그림 경로"""
    V = cfg["views"]; people = os.path.join(GAME, "assets", "people"); base = os.path.splitext(os.path.basename(glb))[0]
    for src in (glb, os.path.join(os.path.dirname(glb), base + "-limb.png")): shutil.copy(src, people)
    with open(os.path.join(out, "import.log"), "w") as f: subprocess.run([GODOT, "--headless", "--path", GAME, "--import"], stdout=f, stderr=subprocess.STDOUT, timeout=1500)
    cams = ",".join("%g:%g:%g:%g" % (a, V["distance"], V["height"], V["height"]) for a in V["angles"].values())
    args = ["sh", "tools/godot.sh", "--fixed-fps", "30", "--", "--test=film", "--who=" + V["who"], "--scale=0.5", "--out=" + out, "--times=" + V["time"],
            "--from=" + V["place"], "--fov=%g" % V["fov"], "--cam=" + cams, "--warm=%g" % V["warm"]]
    with open(os.path.join(out, "film.log"), "w") as f: subprocess.run(args, cwd=GAME, stdout=f, stderr=subprocess.STDOUT, timeout=1500)
    return {k: os.path.join(out, "%s-v0-c%d-000.png" % (V["time"], i)) for i, k in enumerate(V["angles"])}


def restore(cfg):
    people = os.path.join(GAME, "assets", "people")
    for src in cfg["views"]["restore"]: shutil.copy(C.at(src), people)
    for f in subprocess.run(["git", "ls-files", "--others", "--exclude-standard", "shaders/"], cwd=GAME, capture_output=True, text=True).stdout.split():
        os.remove(os.path.join(GAME, f))                               # 가져오기가 만든 셰이더의 .uid (저장소에 넣지 않는다)


def pictures(cfg, work):
    """방향마다 (그림, 실루엣, 축척, 축의 이름)"""
    see = np.load(os.path.join(work, "see.npz")); P = cfg["pictures"]; out = {}
    img = np.asarray(Image.open(C.at(P["down"])).convert("RGB")); m = SEE.silhouette(img, cfg["see"]["shadow"])
    out["front"] = (img, m, calibrate(img, m, float(see["height"]), float(see["floor"])), "front")
    for k in ("left", "back"):
        img = np.asarray(Image.open(C.at(P[k])).convert("RGB")); out[k] = (img, see["mask." + k], see["cal." + k], k)
    return out


def board(cfg, work, shots, out_path):
    V = cfg["views"]; size = V["size"]; pics = pictures(cfg, work); x0, x1, y0, y1 = V["box"]
    f_big = ImageFont.truetype(FONT, 26); f_small = ImageFont.truetype(FONT, 20)
    titles = {"front": "앞 (원본: 팔을 내린 앞 그림)", "left": "왼쪽 옆 (원본: T 자세 옆 그림)", "back": "뒤 (원본: T 자세 뒤 그림)"}
    rows = []
    for view in V["angles"]:
        img, mask, cal, axis = pics[view]; tiles = []
        first = Image.open(shots[0][1][view]); W, H = first.size
        ppm = (H / 2) / (V["distance"] * np.tan(np.radians(V["fov"] / 2)))                    # 화소/m (몸의 가운데를 지나는 면)
        r_node = H / 2 + V["height"] * ppm                                                     # 발이 딛는 땅의 줄
        cs = np.arange(int(W / 2 + x0 * ppm), int(W / 2 + x1 * ppm)); rs = np.arange(max(0, int(r_node - y1 * ppm)), min(H, int(r_node - y0 * ppm)))
        cc, rr = np.meshgrid(cs, rs); h = (cc - W / 2) / ppm / size; z = (r_node - rr) / ppm / size   # 게임의 m → 모형 파일의 m
        Pm = {"front": np.stack([h, 0 * h, z], -1), "back": np.stack([-h, 0 * h, z], -1), "left": np.stack([0 * h, h, z], -1)}[view].reshape(-1, 3)
        uv = np.round(C.to_pixel(axis, Pm, cal)).astype(int).reshape(len(rs), len(cs), 2)
        ok = (uv[..., 0] >= 0) & (uv[..., 0] < img.shape[1]) & (uv[..., 1] >= 0) & (uv[..., 1] < img.shape[0])
        u = np.clip(uv[..., 0], 0, img.shape[1] - 1); v = np.clip(uv[..., 1], 0, img.shape[0] - 1)
        pic = np.where(ok[..., None], img[v, u], 255).astype(np.uint8); mk = ok & mask[v * mask.shape[0] // img.shape[0], u * mask.shape[1] // img.shape[1]]
        rim = nd.binary_dilation(mk & ~nd.binary_erosion(mk, iterations=1), iterations=1)
        tiles.append(("원본 그림", Image.fromarray(pic)))
        for name, sh in shots:
            g = np.asarray(Image.open(sh[view]).convert("RGB"))[rs[0]:rs[-1] + 1, cs[0]:cs[-1] + 1].copy()
            g[rim] = (235, 40, 40); tiles.append((name, Image.fromarray(g)))
        rows.append((titles[view], tiles))
    tw, th = rows[0][1][0][1].size; gap = 10; head = 36; lab = 28
    o = Image.new("RGB", (len(rows[0][1]) * (tw + gap) - gap, len(rows) * (th + head + lab)), "white"); d = ImageDraw.Draw(o)
    for ri, (title, tiles) in enumerate(rows):
        y = ri * (th + head + lab); d.text((6, y + 4), title, fill=(0, 0, 0), font=f_big)
        for ci, (name, t) in enumerate(tiles):
            x = ci * (tw + gap); d.text((x + 4, y + head), name + ("" if ci == 0 else " (빨강: 원본의 윤곽)"), fill=(0, 0, 0), font=f_small); o.paste(t, (x, y + head + lab))
    o.save(out_path, quality=90)
    return o.size


def main(cfg_path, work, out_path, specs):
    cfg = C.config(cfg_path); shots = []
    try:
        for spec in specs:
            name, glb = spec.split("=", 1); d = os.path.join(work, "views", name.replace(" ", "_").replace("/", "_")); os.makedirs(d, exist_ok=True)
            shots.append((name, shoot(cfg, os.path.abspath(glb), d)))
    finally:
        restore(cfg)
    print("%s: %s" % (out_path, board(cfg, work, shots, out_path)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])
