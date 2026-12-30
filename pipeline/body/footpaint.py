"""footpaint.py: 모양을 고친 발(toes.py)에 원본 앞 그림의 발을 다시 입힌다.

    python3 pipeline/body/footpaint.py <설정.json> <작업 폴더> <glb> <limb.png> <나갈 limb.png> [--show=<그림>]

바탕의 벌어진 발가락에 그림을 투영했을 때에는 발가락 사이의 흰 배경이 엄지에 묻어 희끄무레했다. 그림은 카메라가 발등을 내려다보고 있어서, 몸 전체를 맞춘 투영(정면)으로는 발이 맞지 않는다.
  1. 서 있는 자세의 발을 내려다보는 각도(pitch)로 투영한다. 축척은 몸 전체의 키로 정하고, 발마다 좌우와 위아래만 맞춘다.
  2. 발가락 사이의 골, 발가락의 끝, 발의 가장자리를 그림에서 읽은 자리(marks, 화소)에 맞추고, 그 사이는 매끄럽게 휜다(얇은 판).
  3. 그림에서 보이는 살만 칠한다. 보이지 않는 발가락의 옆과 밑은 그림의 발가락 살색의 가운데 값으로 채운다. 발등의 색이 지금 텍스처와 같아지게 밝기를 맞춘다.

설정(foot_paint): picture, scale(화소/m, 게임 축척이 아닌 파일 축척), pitch(도), marks {R|L: {gaps: [[위 x, y], [아래 x, y]] 엄지 쪽부터 네 개, tips: 다섯 끝, side: [[x, y] 가장자리(엄지 쪽 볼, 엄지 옆, 새끼발가락 옆)]}},
facing(이보다 비스듬한 살은 옅게), feather(보이는 자리의 경계를 부드럽게 하는 폭, 화소), pale(살의 붉은 기가 발등의 몇 배보다 적으면 색을 되돌리는가 [다, 안]), back(칠이 끝나는 앞뒤 자리: 발가락 끝에서 잰 거리 [온전히, 없음] m)
"""
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd
from scipy.spatial import cKDTree
from scipy.interpolate import RBFInterpolator
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, toes
from shape import Template


def step(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def raster(X, Y, val, T, W, H, depth=None):
    """삼각형을 (X, Y) 화소에 채운다. val: 점마다의 값(여러 칸), depth가 있으면 큰 쪽이 앞이다"""
    out = np.zeros((H, W, val.shape[1])); zb = np.full((H, W), -np.inf); on = np.zeros((H, W), bool)
    for t in T:
        x, y = X[t], Y[t]; x0, x1, y0, y1 = max(0, int(np.floor(x.min()))), min(W - 1, int(np.ceil(x.max()))), max(0, int(np.floor(y.min()))), min(H - 1, int(np.ceil(y.max())))
        den = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
        if x1 < x0 or y1 < y0 or abs(den) < 1e-12: continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1)); a = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / den; b = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / den; c = 1 - a - b
        m = (a >= -1e-3) & (b >= -1e-3) & (c >= -1e-3); v = a[..., None] * val[t[0]] + b[..., None] * val[t[1]] + c[..., None] * val[t[2]]
        if depth is not None: d = a * depth[t[0]] + b * depth[t[1]] + c * depth[t[2]]; m &= d > zb[y0:y1 + 1, x0:x1 + 1]; zb[y0:y1 + 1, x0:x1 + 1][m] = d[m]
        out[y0:y1 + 1, x0:x1 + 1][m] = v[m]; on[y0:y1 + 1, x0:x1 + 1] |= m
    return out, on, zb


def uv_of(path, name):
    import struct
    b = open(path, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; g = json.loads(b[20:20 + n]); B = b[28 + n:]
    for m in g["meshes"]:
        for p in m["primitives"]:
            if g["materials"][p["material"]]["name"] == name: a = g["accessors"][p["attributes"]["TEXCOORD_0"]]; v = g["bufferViews"][a["bufferView"]]; o = v.get("byteOffset", 0) + a.get("byteOffset", 0); return np.frombuffer(B, "<f4", a["count"] * 2, o).reshape(-1, 2)
    raise SystemExit("재질이 없다: " + name)


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]; show = next((x.split("=", 1)[1] for x in sys.argv if x.startswith("--show=")), None)
    cfg = C.config(a[0]); D = cfg["foot_paint"]; tp = Template.of(cfg); dn = np.load(os.path.join(a[1], "down.npz")); T0 = np.load(os.path.join(a[1], "shape.npz"))["tris"]; wt = toes.template_weight(tp)
    B = toes.shape(dn["v"], wt, T0, cfg["toes"], say=False); gl = J.Glb(a[2]); p = next(q for q in gl.prims if q["name"] == "limb")
    names = [m["name"] for m in gl.g["materials"]]; uv = uv_of(a[2], next(n for n in names if "limb" in n)); P = gl.skin(gl.sample("idle")[1][:1], p)[0]; T = p["tri"]
    bind = np.stack([p["pos"][:, 0], -p["pos"][:, 2], p["pos"][:, 1]], 1); low = np.nonzero(P[:, 1] < .16)[0]; body = np.nonzero(tp.body & (B[:, 2] < .16))[0]; d, i = cKDTree(B[body]).query(bind[low])
    idw = np.zeros((len(P), 11))
    for c, (k, s) in enumerate([(k, s) for s in "RL" for k in range(1, 6)]): idw[low, c + 1] = wt(k, s)[body[i]]
    toe = np.where(idw[:, 1:].max(1) > .5, idw[:, 1:].argmax(1) + 1, 0); N = J_normals(P, T)
    pic = np.asarray(Image.open(C.at(D["picture"])).convert("RGB"), float); img = Image.open(a[3]); alpha = img.getchannel("A") if img.mode == "RGBA" else None; tex = np.asarray(img.convert("RGB"), float).copy(); H, W = tex.shape[:2]
    t = np.radians(D["pitch"]); cam = np.array([0, np.sin(t), np.cos(t)]); up = np.array([0, np.cos(t), -np.sin(t)]); k = D["scale"]; boards = []
    for s, sx, off in (("R", -1, 0), ("L", 1, 5)):
        M = D["marks"][s]; own = (P[:, 0] * sx > 0) & (P[:, 1] < .16); F = T[own[T].all(1)]; q = np.stack([P[:, 0], P @ up], 1); near = P @ cam
        tipv = [np.nonzero(toe == off + j)[0] for j in range(1, 6)]; low_pt = np.array([[np.mean(q[v][np.argsort(q[v][:, 1])[:12], 0]), q[v][:, 1].min()] for v in tipv]); goal = np.array(M["tips"], float)
        ox = np.mean(goal[:, 0] - low_pt[:, 0] * k); oy = np.mean(goal[:, 1] + low_pt[:, 1] * k); px = np.stack([q[:, 0] * k + ox, -q[:, 1] * k + oy], 1)
        # 발가락의 표시를 크게(4배) 그려 골과 가장자리의 자리를 메시에서 읽는다
        Z = 6; x0, y0 = goal.min(0) - [30, 80]; X, Y = (px[:, 0] - x0) * Z, (px[:, 1] - y0) * Z; w, h = int((np.ptp(goal[:, 0]) + 60) * Z), int((np.ptp(goal[:, 1]) + 95) * Z); one = np.eye(6)[np.where((toe > off) & (toe <= off + 5), toe - off, 0)]; lab, on, zb = raster(X, Y, one, F, w, h, near); lab = np.where(on, lab.argmax(-1), -1)
        src, dst = [], []
        def add(m, g): src.append([m[0] / Z + x0, m[1] / Z + y0]); dst.append(g)
        inner = 1 if s == "R" else -1                                               # 엄지가 있는 쪽(그림에서 오른쪽이 +)
        for j in range(4):                                                         # 발가락 j+1과 j+2 사이의 골: 두 발가락이 함께 있는 줄마다 마주 보는 가장자리의 가운데
            g = []
            for r in range(h):
                a1, a2 = np.nonzero(lab[r] == j + 1)[0], np.nonzero(lab[r] == j + 2)[0]
                if len(a1) > 3 and len(a2) > 3: e1 = a1.min() if inner > 0 else a1.max(); e2 = a2.max() if inner > 0 else a2.min(); g.append((r, (e1 + e2) / 2))
            g = np.array(g); G = np.array(M["gaps"][j], float)
            for f in (.12, .5, .85): r = g[int(f * (len(g) - 1))]; add((r[1], r[0]), G[0] + (G[1] - G[0]) * f)
        for j in range(5): r = np.nonzero((lab == j + 1).any(1))[0].max(); c = np.nonzero(lab[r - 3] == j + 1)[0].mean(); add((c, r), goal[j])
        for gx, gy in M["side"]:                                                   # 발의 가장자리: 같은 높이의 줄에서 살의 끝
            r = int(np.clip((gy - y0) * Z, 0, h - 1)); c = np.nonzero(on[r])[0]; mid = goal[:, 0].mean(); add((c.max() if gx > mid else c.min(), r), (gx, gy))
        src, dst = np.array(src), np.array(dst, float); warp = RBFInterpolator(src, dst, kernel="thin_plate_spline", smoothing=D.get("smooth", 2.0)); print("%s발: 표시 %d개, 휘기 전의 차이 %.1f화소, 휜 뒤 %.1f화소" % ("오른" if s == "R" else "왼", len(src), np.linalg.norm(src - dst, axis=1).mean(), np.linalg.norm(warp(src) - dst, axis=1).mean()))
        # 텍스처의 화소마다: 그림의 자리, 보는 각도, 가려짐
        front = P[tipv[0], 2].max(); val = np.concatenate([px, (N @ cam)[:, None], near[:, None], (front - P[:, 2])[:, None], idw[:, 1:].sum(1)[:, None], P[:, 1:2]], 1); tx, ton, _ = raster(uv[:, 0] * W - .5, uv[:, 1] * H - .5, val, F, W, H); yy, xx = np.nonzero(ton); v = tx[yy, xx]
        gx, gy = (v[:, 0] - x0) * Z, (v[:, 1] - y0) * Z; inb = (gx >= 1) & (gy >= 1) & (gx < w - 1) & (gy < h - 1); zz = np.where(np.isfinite(zb), zb, -9.); zs = np.where(inb, nd.map_coordinates(nd.maximum_filter(zz, 3), [np.clip(gy, 0, h - 1), np.clip(gx, 0, w - 1)], order=0), 9.); seen = step((v[:, 2] - D["facing"][0]) / (D["facing"][1] - D["facing"][0])) * (zs - v[:, 3] < .0035)
        at = warp(v[:, :2]); col = np.stack([nd.map_coordinates(pic[..., c], [at[:, 1], at[:, 0]], order=3, mode="nearest") for c in range(3)], 1).clip(0, 255); sat = col.max(1) - col.min(1); seen *= step((sat - 18) / 14)          # 흰 배경은 옮기지 않는다
        # 보이는 자리의 경계를 텍스처에서 부드럽게 한다. 넓히지는 않는다
        g = np.zeros((H, W)); g[yy, xx] = seen; m = ton.astype(float); f = nd.gaussian_filter(g, D["feather"]) / np.maximum(nd.gaussian_filter(m, D["feather"]), 1e-3); seen = np.minimum(seen, step(f[yy, xx] * 2 - 1))
        dors = (seen > .9) & (v[:, 4] > .05) & (v[:, 4] < .085); gain = np.median(tex[yy, xx][dors], 0) / np.median(col[dors], 0); toeskin = np.median(col[(seen > .8) & (v[:, 5] > .6)], 0) * gain
        part = step((D["back"][1] - v[:, 4]) / (D["back"][1] - D["back"][0])); fill = tex[yy, xx] * (1 - part[:, None]) + (toeskin * .55 + np.median(tex[yy, xx][dors], 0) * .45) * part[:, None]; put = fill * (1 - (seen * part)[:, None]) + col * gain * (seen * part)[:, None]
        tex[yy, xx] = put; print("  발등에 맞춘 밝기 %s, 칠한 화소 %d개(그림이 보인 곳 %d개)" % (np.round(gain, 2), len(yy), (seen * part > .5).sum()))
        # 흰 배경이 섞여 희거나 푸르게 뜬 살(발등의 바깥쪽, 발목 뒤)은 밝기를 두고 색만 발등의 살색으로 되돌린다
        now = tex[yy, xx]; lum = now @ [.3, .59, .11]; tone = np.median(tex[yy, xx][dors], 0); tone = tone / (tone @ [.3, .59, .11]); warm = (now[:, 0] - now[:, 2]) / np.maximum(lum, 1); w0 = tone[0] - tone[2]; m = step((w0 * D["pale"][1] - warm) / (w0 * (D["pale"][1] - D["pale"][0]))) * step((.15 - v[:, 6]) / .03)
        low = np.minimum(lum, np.median(lum[dors]) * 1.05); tex[yy, xx] = now * (1 - m[:, None]) + (low[:, None] * tone) * m[:, None]; print("  희거나 푸른 살의 색을 되돌린 화소 %d개" % (m > .5).sum())
        # 여백으로 번지게 해서 이음매에 옛 색이 비치지 않게 한다
        ring = nd.binary_dilation(ton, iterations=6) & ~nd.binary_dilation(other(uv, T, own, W, H), iterations=1) & ~ton; idx = nd.distance_transform_edt(~ton, return_distances=False, return_indices=True); tex[ring] = tex[idx[0][ring], idx[1][ring]]
        if show: boards.append((s, src, dst, x0, y0, w, h, Z, lab))
    out = Image.fromarray(tex.round().clip(0, 255).astype(np.uint8)); alpha and out.putalpha(alpha); out.save(a[4]); print("저장", a[4])
    if show:
        o = Image.new("RGB", (sum(b[5] for b in boards) + 10, max(b[6] for b in boards) * 2), "white"); x = 0; pal = np.array([[205, 205, 205], [230, 90, 90], [240, 170, 60], [120, 200, 90], [80, 160, 240], [180, 110, 220], [255, 255, 255]], np.uint8)
        for s, src, dst, x0, y0, w, h, Z, lab in boards:
            im = Image.fromarray(pal[lab]); d = ImageDraw.Draw(im); [d.ellipse([(m[0] - x0) * Z - 4, (m[1] - y0) * Z - 4, (m[0] - x0) * Z + 4, (m[1] - y0) * Z + 4], fill=(0, 0, 0)) for m in src]; o.paste(im, (x, 0)); im = Image.fromarray(pic[int(y0):int(y0) + h // Z, int(x0):int(x0) + w // Z].astype(np.uint8)).resize((w, h), Image.LANCZOS); d = ImageDraw.Draw(im); fx, fy = x0 - int(x0), y0 - int(y0)
            [d.ellipse([(m[0] - x0 + fx) * Z - 4, (m[1] - y0 + fy) * Z - 4, (m[0] - x0 + fx) * Z + 4, (m[1] - y0 + fy) * Z + 4], fill=(0, 90, 255)) for m in dst]; o.paste(im, (x, h)); x += w + 10
        o.save(show)


def other(uv, T, own, W, H):
    """다른 살의 UV가 차지한 화소(발의 색을 번지게 하지 않을 곳)"""
    m = Image.new("L", (W, H)); d = ImageDraw.Draw(m); [d.polygon([(uv[i, 0] * W, uv[i, 1] * H) for i in t], fill=1, outline=1) for t in T[~own[T].all(1)]]; return np.asarray(m) > 0


def J_normals(P, T):
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); _, w = np.unique(P.round(6), axis=0, return_inverse=True); w = w.ravel(); N = np.zeros((w.max() + 1, 3))
    for i in range(3): np.add.at(N, w[T[:, i]], n)
    N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12; return N[w]


if __name__ == "__main__": main()
