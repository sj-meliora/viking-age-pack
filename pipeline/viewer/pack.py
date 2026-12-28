#!/usr/bin/env python3
"""모델 검증대에 넣을 자료를 묶는다: 견줄 판의 glb와 그림, 원본 자료(도는 영상의 장, 전신 그림), 장마다의 카메라.

    python3 pipeline/viewer/pack.py pipeline/viewer/lady.json <결과 폴더> [--three=<three 패키지의 폴더>]

- 결과 폴더는 그대로 올리는 정적 웹 쪽이다: index.html, app.js, style.css, data/. three.js는 CDN에서 읽는다.
  --three를 주면 그 폴더의 three.js를 vendor/에 함께 싣는다(CDN에 닿지 않는 곳에서 시험할 때).
- 설정의 판이나 원본 자료에 rev가 있으면 작업 폴더의 파일이 아니라 그 브랜치나 커밋의 파일을 읽는다(git show).
  그래서 여러 브랜치의 판을 체크아웃하지 않고 함께 묶을 수 있다.
- 카메라는 뷰어가 바로 쓰도록 glb의 좌표(m, y가 위, z가 앞)로 바꿔 적는다. 도는 영상의 카메라는
  pipeline/people/turn/common.py의 proj와 같은 식이다(원근이 있는 카메라, 거리는 설정의 lens).
- numpy와 Pillow, ffmpeg만 쓴다.
"""
import hashlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))


def read(path, rev=None):
    """저장소의 파일을 읽는다. rev가 있으면 그 판의 것."""
    if rev:
        return subprocess.check_output(["git", "-C", ROOT, "show", "%s:%s" % (rev, path)])
    with open(os.path.join(ROOT, path), "rb") as f:
        return f.read()


def commit(rev):
    return subprocess.check_output(["git", "-C", ROOT, "rev-parse", "--short", rev or "HEAD"]).decode().strip()


def store(out, sub, data, ext):
    """내용의 해시로 이름을 지어 한 번만 적는다. 반환: data/에서의 경로"""
    name = "%s/%s%s" % (sub, hashlib.sha1(data).hexdigest()[:12], ext)
    path = os.path.join(out, "data", name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with open(path, "wb") as f:
            f.write(data)
    return name


def glb_info(b):
    """glb의 머리말만 읽어 재질마다의 점과 삼각형, 뼈, 동작, 크기를 적는다."""
    n = struct.unpack("<I", b[12:16])[0]
    j = json.loads(b[20:20 + n])
    acc = j["accessors"]
    mats = [m.get("name") for m in j.get("materials", [])]
    parts = {}
    lo = np.full(3, np.inf)
    hi = np.full(3, -np.inf)
    box = {}
    for m in j["meshes"]:
        for p in m["primitives"]:
            name = mats[p["material"]]
            a = acc[p["attributes"]["POSITION"]]
            d = parts.setdefault(name, {"points": 0, "triangles": 0})
            d["points"] += a["count"]
            d["triangles"] += acc[p["indices"]]["count"] // 3
            lo = np.minimum(lo, a["min"])
            hi = np.maximum(hi, a["max"])
            q = box.setdefault(name, [list(a["min"]), list(a["max"])])
            q[0] = [min(u, v) for u, v in zip(q[0], a["min"])]
            q[1] = [max(u, v) for u, v in zip(q[1], a["max"])]
    anims = {}
    for a in j.get("animations", []):
        t = max(acc[s["input"]]["max"][0] for s in a["samplers"])
        anims[a.get("name")] = round(t, 3)
    return {"parts": parts, "bones": len(j["skins"][0]["joints"]) if j.get("skins") else 0, "animations": anims,
            "box": [[round(float(v), 4) for v in lo], [round(float(v), 4) for v in hi]],
            "part_box": {k: [[round(float(x), 4) for x in v[0]], [round(float(x), 4) for x in v[1]]] for k, v in box.items()},
            "bytes": len(b), "generator": j.get("asset", {}).get("generator")}


def rot(y, x, r):
    cy, sy, cx, sx, cr, sr = np.cos(y), np.sin(y), np.cos(x), np.sin(x), np.cos(r), np.sin(r)
    return np.array([[cr, 0, -sr], [0, 1, 0], [sr, 0, cr]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]) @ np.array([[cy, sy, 0], [-sy, cy, 0], [0, 0, 1]])


def to_glb(v):
    """머리의 좌표(x 왼쪽, y 뒤, z 위)를 glb의 좌표(x 왼쪽, y 위, z 앞)로"""
    return [float(v[0]), float(v[2]), float(-v[1])]


def turn_cam(p, c0, lens, join):
    """장 하나의 카메라. common.proj: q = R (X - C0), k = p3 * lens / (lens + q.y), 화소 = (p4 + k q.x, p5 - k q.z).
    카메라는 영상의 크기로 만든 머리에 맞춰 풀었고, glb의 머리는 그것을 줄여 몸에 얹은 것이다(conf.joined: (X - from) * scale + to).
    모델을 되돌리는 대신 카메라의 자리를 같은 식으로 옮긴다. 원근의 카메라에서는 같은 그림이 된다."""
    R = rot(*p[:3])
    pos = (np.asarray(c0, float) + R.T @ np.array([0.0, -lens, 0.0])) / 1000.0
    if join:
        pos = (pos - np.array([0.0, *join["from"]])) * join["scale"] + np.array([0.0, *join["to"]])
    return {"pos": [round(v, 6) for v in to_glb(pos)],
            "right": [round(v, 6) for v in to_glb(R.T @ np.array([1.0, 0, 0]))],
            "up": [round(v, 6) for v in to_glb(R.T @ np.array([0, 0, 1.0]))],
            "f": round(float(p[3] * lens), 3), "c": [round(float(p[4]), 2), round(float(p[5]), 2)],
            "yaw": round(float(np.degrees(p[0])), 2)}


def pack_turn(r, out, tmp):
    z = np.load(io.BytesIO(read(r["cams"], r.get("rev"))))["P"]
    join = json.loads(read(r["join"], r.get("rev"))).get("join") if r.get("join") else None
    video = os.path.join(tmp, r["id"] + ".mp4")
    with open(video, "wb") as f:
        f.write(read(r["video"], r.get("rev")))
    d = os.path.join(tmp, r["id"])
    os.makedirs(d, exist_ok=True)
    step = int(r.get("step", 4))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vf", "select=not(mod(n\\,%d))" % step, "-vsync", "0", "-q:v", "2", os.path.join(d, "%03d.jpg")], check=True)
    files = sorted(os.listdir(d))
    frames = []
    size = None
    for k, name in enumerate(files):
        i = k * step
        if i >= len(z):
            break
        with open(os.path.join(d, name), "rb") as f:
            b = f.read()
        size = size or Image.open(io.BytesIO(b)).size
        frames.append({"n": i, "file": store(out, "refs", b, ".jpg"), "cam": turn_cam(z[i], r["c0"], float(r["lens"]), join)})
    return {"id": r["id"], "label": r["label"], "kind": "turn", "size": list(size), "frames": frames, "about": r.get("about", ""),
            "source": "%s, %s @ %s" % (r["video"], r["cams"], commit(r.get("rev")))}


HEAD = 0.12       # 가로 자리를 맞출 때 보는 몫: 그림의 위쪽 12% (머리). 뷰어의 app.js도 같은 값을 쓴다


def figure_box(im):
    """배경(흰색이나 옅은 잿빛)이 아닌 곳의 칸과, 머리의 가로 가운데. 발밑의 그림자는 바닥을 따라 옆으로 길게 번지므로
    가로 자리는 칸의 가운데가 아니라 머리로 맞춘다."""
    a = np.asarray(im.convert("RGB")).astype(int)
    m = ((a.max(2) - a.min(2)) > 18) | (a.max(2) < 150)
    ys = np.where(m.sum(1) > 3)[0]
    xs = np.where(m.sum(0) > 3)[0]
    top, bottom = int(ys[0]), int(ys[-1]) + 1
    hx = np.where(m[top:top + int((bottom - top) * HEAD)].sum(0) > 0)[0]
    return [int(xs[0]), top, int(xs[-1]) + 1, bottom], float(hx[0] + hx[-1] + 1) / 2


def pack_still(r, out):
    im = Image.open(io.BytesIO(read(r["image"], r.get("rev")))).convert("RGB")
    box, head_x = figure_box(im)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=93)
    return {"id": r["id"], "label": r["label"], "kind": "still", "view": r["view"], "size": list(im.size), "box": box, "head_x": head_x,
            "height_m": r.get("height_m"), "file": store(out, "refs", b.getvalue(), ".jpg"), "about": r.get("about", ""),
            "source": "%s @ %s" % (r["image"], commit(r.get("rev")))}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = dict((a[2:].split("=", 1) + ["1"])[:2] for a in sys.argv[1:] if a.startswith("--"))
    cfg = json.load(open(args[0]))
    out = os.path.abspath(args[1])
    tmp = os.path.join(out, ".tmp")
    os.makedirs(tmp, exist_ok=True)
    man = {"name": cfg["name"], "title": cfg["title"], "versions": [], "refs": []}
    for v in cfg["versions"]:
        rev = v.get("rev")
        b = read(v["glb"], rev)
        tex = {}
        for k, p in v["textures"].items():
            t = read(p, rev)
            tex[k] = {"file": store(out, "tex", t, os.path.splitext(p)[1]), "size": list(Image.open(io.BytesIO(t)).size), "bytes": len(t), "path": p}
        info = json.loads(read(v["info"], rev)) if v.get("info") else {}
        man["versions"].append({"id": v["id"], "label": v["label"], "about": v.get("about", ""), "glb": store(out, "models", b, ".glb"), "textures": tex,
                                "stats": glb_info(b), "info": info, "source": "%s @ %s" % (v["glb"], commit(rev))})
        print("판", v["id"], man["versions"][-1]["source"])
    for r in cfg["refs"]:
        man["refs"].append(pack_turn(r, out, tmp) if r["kind"] == "turn" else pack_still(r, out))
        print("원본", r["id"], man["refs"][-1]["source"])
    shutil.rmtree(tmp)
    with open(os.path.join(out, "data", "manifest.json"), "w") as f:
        json.dump(man, f, ensure_ascii=False, separators=(",", ":"))
    for name in os.listdir(os.path.join(HERE, "app")):
        shutil.copy(os.path.join(HERE, "app", name), out)
    three = opt.get("three")
    if three:                                   # CDN에 닿지 않는 곳에서 시험할 때: three.js를 쪽의 파일로 함께 싣고 importmap을 그쪽으로 돌린다
        for src in ("build/three.module.js", "examples/jsm/loaders/GLTFLoader.js", "examples/jsm/controls/OrbitControls.js", "examples/jsm/utils/BufferGeometryUtils.js"):
            dst = os.path.join(out, "vendor", "three", src)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy(os.path.join(three, src), dst)
        page = os.path.join(out, "index.html")
        html = open(page).read()
        cdn = "https://cdn.jsdelivr.net/npm/three@0.170.0/"
        assert html.count(cdn) == 2, "index.html의 importmap이 바뀌었다"
        open(page, "w").write(html.replace(cdn + "build/", "./vendor/three/build/").replace(cdn + "examples/jsm/", "./vendor/three/examples/jsm/"))
    total = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(out) for f in fs)
    count = sum(len(fs) for _, _, fs in os.walk(out))
    print("묶음", out, "파일 %d개, %.1f MB" % (count, total / 1e6))


if __name__ == "__main__":
    main()
