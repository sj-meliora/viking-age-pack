"""hairfall.py: 옆에서 볼 때 직선으로 잘려 보이는 머리카락의 경계를, 원본 옆모습의 물결치는 가닥으로 덮는다

    python3 pipeline/body/hairfall.py <설정.json> <지금.glb> <머리카락 텍스처.png> <나갈.glb> <나갈 텍스처.png>
    python3 pipeline/body/hairfall.py --free <설정.json> <옷 입은.glb> <지금 머리카락 텍스처.png> <나갈.glb>

귀 뒤에서 어깨 뒤로 넘어가는 머리카락의 앞 가장자리는 메시가 평평한 판이라서, 옆에서 보면 비스듬한 직선이었고 끝이 뾰족한 모서리로 끝났다(사용자, 12-31: "머리카락을 옆에서 보면 경계가 직선인데").
  1. 그 가장자리를 따라 얇은 가닥의 면을 좌우에 하나씩 얹는다. 머리카락이나 살의 가장 바깥 면에서 gap만큼 떠 있고, 뼈의 가중치와 막힌 정도는 가까운 머리카락의 값이라 함께 움직인다. 재질은 늘지 않는다.
  2. 텍스처의 빈 칸(cell)에 원본 옆모습의 머리카락으로 가닥을 그린다. 가닥마다 다르게 물결치고, 아래로 갈수록 가닥이 갈라져 저마다 다른 높이에서 가늘어진다. 앞으로 흘러나온 잔가닥(loose)을 몇 올 더한다.
  3. 색과 밝기는 그 자리의 지금 머리카락에 맞춘다(넓은 명암만).
--free: 옷 입은 모델은 같은 텍스처를 쓴다. 그 모델의 가닥 가운데 칸(cell)을 가리키면서 지금 투명해서 보이지 않는 삼각형(보이는 화소 150개 이하)을 뺀다. 빼지 않으면 새로 그린 가닥이 엉뚱한 자리에 나타난다. 보이는 삼각형이 걸쳐 있으면 멈춘다.
설정 hair.fall: cell [u0, u1, v0, v1], h [위, 아래](cm), edge [[높이, 앞 가장자리의 앞뒤 자리 cm], ...](서 있는 자세, 앞이 +), wide [앞으로 나가는 폭, 뒤로 덮는 폭](cm), from {x [앞, 뒤], h [위, 아래]} 원본 옆모습에서 가닥이 곧게 흐르는 자리(몸의 가운데에서 뒤로 cm, 높이 cm), rim 가닥의 가장자리를 어둡게 하는 몫, lock [좁은, 넓은](cm), ends [짧은, 긴 끝의 높이](cm), taper(cm), top [가닥마다 시작을 낮추는 거리, 가장 많이](cm), root 가닥이 시작에서 제 폭이 되기까지의 길이(cm. 짧으면 가까이에서 시작점이 톱니처럼 보인다), point 시작의 뾰족한 정도(클수록 가늘다), wave [폭 cm, 길이 cm], loose {n, out, wide}, gap(m), lean 앞 가장자리에서 면이 목 쪽으로 들어가는 기울기의 한도, contrast 결의 대비, open 빛이 막힌 정도의 한도(목 옆의 막힌 값을 그대로 받으면 어둡다), gain 게임에서 둘레의 머리카락과 견줘 잰 색의 차이(rgb, 단), rows, cols, seed, broad(cm)
높이와 폭의 cm는 게임의 크기(키 172 cm)다. 값은 Claude가 정했다(12-31).
"""
import os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, hairback as HB
from haircurtain import read, write

K = HB.K; st = HB.st; lin, gam = HB.lin, HB.gam


def load(src):
    """서 있기의 평균 자세의 점(cm)과 법선, 텍스처의 자리, 재질별"""
    gl = J.Glb(src); g = gl.g; W = gl.sample("idle")[1]; B = (W[np.linspace(0, len(W) - 1, 9).astype(int)[:-1]][:, gl.joints] @ gl.ibm).mean(0); out = {}
    for m in g["meshes"]:
        for q in m["primitives"]:
            n = g["materials"][q["material"]]["name"]
            if n not in ("skin", "limb", "hair"): continue
            O = {k: read(g, gl.b, i).copy() for k, i in q["attributes"].items()}; T = read(g, gl.b, q["indices"]).reshape(-1, 3).astype(int); w = O["WEIGHTS_0"].astype(float); w /= w.sum(1, keepdims=True); A = np.einsum("nk,nkij->nij", w, B[O["JOINTS_0"].astype(int)])
            out[n] = dict(q=q, O=O, T=T, w=w, j=O["JOINTS_0"].astype(int), X=np.einsum("nij,nj->ni", A[:, :3], np.c_[O["POSITION"], np.ones(len(w))]) * K, uv=O["TEXCOORD_0"].astype(float))
    return gl, B, out


def dust(P, T, uv, size=.12, seed=0):
    """삼각형 위에 고르게 뿌린 점"""
    rng = np.random.default_rng(seed); a = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1) / 2; m = np.maximum((a / size ** 2).astype(int), 3); f = np.repeat(np.arange(len(T)), m); u, v = np.sqrt(rng.random(len(f))), rng.random(len(f)); b = np.stack([1 - u, u * (1 - v), u * v], 1)[..., None]
    return (P[T[f]] * b).sum(1), (uv[T[f]] * b).sum(1)


def side(D, alpha, s, r=.2, box=(120, 176, -22, 16)):
    """옆에서 본 칸마다 가장 바깥의 자리: (머리카락, 살, 머리카락의 텍스처 자리)"""
    y0, y1, z0, z1 = box; H, W = int((y1 - y0) / r), int((z1 - z0) / r); g = {}
    for n in ("hair", "skin", "limb"):
        P, uv = dust(D[n]["X"], D[n]["T"][(D[n]["X"][D[n]["T"]][..., 1].mean(1) > y0 - 2)], D[n]["uv"]); ok = np.ones(len(P), bool)
        if n == "hair": N = len(alpha); ok = alpha[np.clip((uv[:, 1] * N).astype(int), 0, N - 1), np.clip((uv[:, 0] * N).astype(int), 0, N - 1)] > .45
        P, uv = P[ok], uv[ok]; i, j = ((y1 - P[:, 1]) / r).astype(int), ((P[:, 2] - z0) / r).astype(int); m = (i >= 0) & (i < H) & (j >= 0) & (j < W) & (s * P[:, 0] > 0); o = np.argsort(s * P[m, 0]); G = np.full((H, W), np.nan); G[i[m][o], j[m][o]] = (s * P[m, 0])[o]; g[n] = G
        if n == "hair": U = np.full((H, W, 2), np.nan); U[i[m][o], j[m][o]] = uv[m][o]
    return g["hair"], np.fmax(g["skin"], g["limb"]), U


def cone(G, a):
    """앞뒤로 a(칸마다)보다 가파르게 들어가지 않는 바깥 면. 머리카락은 앞 가장자리에서 목 쪽으로 가파르게 말려 들어간다. 면이 그 비탈을 따라가면 텍스처가 옆으로 늘어나서, 비스듬한 앞에서 넓은 물결무늬로 보인다"""
    F = np.nan_to_num(G, nan=-99.); n = F.shape[1]
    for j in range(1, n): F[:, j] = np.maximum(F[:, j], F[:, j - 1] - a)
    for j in range(n - 2, -1, -1): F[:, j] = np.maximum(F[:, j], F[:, j + 1] - a)
    return np.where(F < 0, np.nan, F)


def paint(S, pic, tex, near, rng, x0=None):
    """칸에 그릴 가닥: (색, 투명도). 가로가 위에서 아래, 세로가 앞에서 뒤"""
    N = len(tex); u0, u1, v0, v1 = S["cell"]; x = slice(int(u0 * N), int(u1 * N)); y = slice(int(v0 * N), int(v1 * N)); W, H = x.stop - x.start, y.stop - y.start; Q = 4; h = np.linspace(S["h"][0], S["h"][1], W); f, b = S["wide"]; t = np.linspace(-f, b, H * Q); hh, tt = np.meshgrid(h, t); L = h[0] - hh
    wv = lambda k: S["wave"][0] * np.sin(2 * np.pi * (L[0] / (S["wave"][1] * k[0]) + k[1])) * st(L[0] / 5) + .4 * S["wave"][0] * np.sin(2 * np.pi * (L[0] / (S["wave"][1] * .47 * k[0]) + k[2])) * st(L[0] / 5)
    A = np.zeros((H * Q, W)); shade = np.ones((H * Q, W)); sx = np.zeros((H * Q, W)); at = -.15; i = 0; ks = []; locks = []; F = S["from"]
    while at < b:          # 굵은 가닥을 앞에서 뒤로 놓는다. 가닥마다 물결의 길이와 끝나는 높이가 다르다
        w = rng.uniform(*S["lock"]); k = (rng.uniform(.85, 1.2), rng.random() if not ks else ks[-1][1] + rng.uniform(-.12, .18), rng.random()); ks.append(k); long = rng.uniform(0, 1) if i else S.get("first", .35); end = S["ends"][0] + (S["ends"][1] - S["ends"][0]) * np.clip(.55 * long + .45 * at / b, 0, 1)
        body = st((h - end) / S["taper"]) ** .7 * st((h[0] - rng.uniform(*S["top"]) - h) / S.get("root", 3.)) ** S.get("point", .6); locks.append((at + w / 2 + wv(k) + S.get("part", .25) * (rng.random() - .5) * (1 - body), (w / 2 + .12) * body, F["x"][0] + (F["x"][1] - F["x"][0]) * np.clip((at + w / 2) / b, 0, 1), .05)); at += w; i += 1
    o = S["loose"]; strands = []
    for q in range(o["n"]):          # 앞으로 흘러나온 잔가닥
        k = (rng.uniform(.8, 1.4), rng.random(), rng.random()); a0, a1 = sorted(rng.uniform(.04, .98, 2) * (h[0] - h[-1])); a1 = max(a1, a0 + 6); z = st((L[0] - a0) / 4) * (1 - st((L[0] - a1 + 1.5) / 3)); strands.append((-rng.uniform(.1, 1) * o["out"] * z + 1.3 * wv(k) + .15, rng.uniform(*o["wide"]) / 2 * np.clip((a1 - L[0]) / 3, .35, 1) * st((L[0] - a0) / 1.5) * (L[0] < a1), rng.uniform(*F["x"]), .03))
    for m, half, x_, soft in locks[::-1] + strands:          # 뒤의 가닥부터 앞의 가닥이 덮는다. 색은 원본의 곧게 흐르는 자리에서 읽어서, 결이 가닥을 따라 흐른다
        d = tt - m[None]; a = np.clip((half[None] - np.abs(d)) / soft + .5, 0, 1) * (half > 0)[None]; on = a > .5; sx = np.where(on, x_ + d, sx); rim = 1 - S.get("rim", .3) * st((np.abs(d) / np.maximum(half[None], 1e-3) - .55) / .45); shade = np.where(on, rim, shade); A = np.maximum(A, a)
    hs = F["h"][0] + (F["h"][1] - F["h"][0]) * L / (h[0] - h[-1]); c, _, _ = pic.at(sx.ravel(), hs.ravel()); c = c.reshape(H * Q, W, 3).astype(float) * shade[..., None]; e = nd.distance_transform_edt(A < .5, return_distances=False, return_indices=True); c = c[e[0], e[1]]; shrink = lambda I: cv2.resize(I.astype(np.float32), (W, H), interpolation=cv2.INTER_AREA).astype(float)
    c, A = shrink(c), shrink(A); cm = (h[0] - h[-1]) / W, (f + b) / H; sg = [S["broad"] / cm[1], S["broad"] / cm[0]]; low = lambda I: np.stack([nd.gaussian_filter(I[..., q], sg, mode="nearest") for q in range(3)], -1)
    C1 = lin(np.clip(c, 0, 1)); C1 = C1 * np.clip(low(near) / np.maximum(low(C1), 1e-4), .2, 5); y_ = C1 @ [.2126, .7152, .0722]; k = np.log(np.maximum(y_, 1e-4) / np.maximum(nd.gaussian_filter(y_, sg, mode="nearest"), 1e-4)); k = np.exp((S.get("contrast", 1.) - 1) * k); return gam(np.clip(C1 * k[..., None] * 2. ** np.array(S.get("gain", [0, 0, 0])), 0, 1)), A, x, y


def free(cfg_path, src, tex, dst):
    u0, u1, v0, v1 = C.config(cfg_path)["hair"]["fall"]["cell"]; gl = J.Glb(src); g = gl.g; A = np.asarray(Image.open(tex).convert("RGBA"))[..., 3]; N = len(A); put = {}
    for m in g["meshes"]:
        for q in m["primitives"]:
            n = g["materials"][q["material"]]["name"]
            if n not in ("hair", "strand"): continue
            uv = read(g, gl.b, q["attributes"]["TEXCOORD_0"]).astype(float); T = read(g, gl.b, q["indices"]).reshape(-1, 3).astype(int); u = uv[T]; hit = (u[..., 0].max(1) > u0) & (u[..., 0].min(1) < u1) & (u[..., 1].max(1) > v0) & (u[..., 1].min(1) < v1); cut = np.zeros(len(T), bool); bad = 0
            for i in np.flatnonzero(hit):
                M = np.zeros((N, N), np.uint8); cv2.fillConvexPoly(M, np.round(u[i] * N).astype(np.int32), 1); inside = M[int(v0 * N):int(v1 * N), int(u0 * N):int(u1 * N)].any()
                if not inside: continue
                if (A[M > 0] > 8).sum() <= 150: cut[i] = True
                else: bad += 1
            print("%s: 칸에 걸친 삼각형 %d개, 그 가운데 보이지 않아서 뺀 것 %d개, 보이는 것 %d개" % (n, cut.sum() + bad, cut.sum(), bad)); assert bad == 0, "보이는 가닥이 칸을 쓴다. 다른 칸을 고른다"
            if cut.any(): put[q["indices"]] = T[~cut].astype(np.uint32).reshape(-1, 1); g["accessors"][q["indices"]]["componentType"] = 5125
    write(g, gl.b, put, dst)


def main(cfg_path, src, tex, dst, tex_out):
    cfg = C.config(cfg_path); S = cfg["hair"]["fall"]; gl, B, D = load(src); g = gl.g; im = np.asarray(Image.open(tex).convert("RGBA")).astype(float) / 255; N = len(im); alpha = im[..., 3]; pic = HB.Picture(cfg["hair"]["locks"]["left"], cfg["hair"]["locks"]["tall"]); hair = D["hair"]; at = hair["q"]["attributes"]; O = hair["O"]
    new = {k: [] for k in at}; tris = []; base = len(O["POSITION"]); r = .2; box = (120, 176, -22, 16); out = im.copy(); NB = len(B); cells = []; rows, cols = S["rows"], S["cols"]; tree = cKDTree(hair["X"])

    def add(X, nn, uv, F, hang):          # 서 있는 자세의 점을 묶은 자세로 되돌려 더한다. 가중치는 가까운 머리카락의 평균
        nonlocal base
        d, i = tree.query(hang, k=S.get("k", 10)); w = 1 / (d + .3) ** 2; w /= w.sum(1, keepdims=True); FW = np.zeros((len(X), NB))
        for a in range(i.shape[1]):
            for b in range(4): np.add.at(FW, (np.arange(len(X)), hair["j"][i[:, a], b]), w[:, a] * hair["w"][i[:, a], b])
        o = np.argsort(-FW, 1)[:, :4]; ww = np.take_along_axis(FW, o, 1); ww /= ww.sum(1, keepdims=True); A = np.einsum("nk,nkij->nij", ww, B[o]); I = np.linalg.inv(A); rec = {"POSITION": np.einsum("nij,nj->ni", I[:, :3], np.c_[X / K, np.ones(len(X))]), "NORMAL": np.einsum("nij,nj->ni", I[:, :3, :3], nn), "TEXCOORD_0": uv, "JOINTS_0": o, "WEIGHTS_0": ww}; rec["NORMAL"] /= np.linalg.norm(rec["NORMAL"], axis=1, keepdims=True)
        for k in at:
            if k not in rec:
                v = O[k][i].astype(float); rec[k] = (v * w[..., None]).sum(1)
                if k.startswith("COLOR") and "open" in S: full = np.iinfo(O[k].dtype).max if O[k].dtype.kind == "u" else 1.; rec[k][:, 3] = np.minimum(rec[k][:, 3], (128 + 127 * S["open"]) / 255 * full)
            new[k].append(np.round(rec[k]) if O[k].dtype.kind == "u" and k != "JOINTS_0" else rec[k])
        tris.append(F + base); base += len(X)

    grid = lambda a, b: np.array([[i * b + j, i * b + j + 1, (i + 1) * b + j + 1, i * b + j, (i + 1) * b + j + 1, (i + 1) * b + j] for i in range(a - 1) for j in range(b - 1)]).reshape(-1, 3)
    for n, s in enumerate((1, -1)):
        hx, bx, U = side(D, alpha, s); top = np.fmax(cone(hx, S.get("lean", .5) * r), bx); idx = nd.distance_transform_edt(np.isnan(top), return_distances=False, return_indices=True); top = top[idx[0], idx[1]]; top = nd.gaussian_filter(nd.maximum_filter(nd.median_filter(top, 5), 3), S.get("even", 3.))
        h = np.linspace(S["h"][0], S["h"][1], rows); f, b = S["wide"]; t = np.linspace(-f, b, cols); e = np.interp(-h, [-a[0] for a in S["edge"]], [a[1] for a in S["edge"]]); hh, tt = np.meshgrid(h, t, indexing="ij"); z = e[:, None] - tt; ij = [(box[1] - hh) / r - .5, (z - box[2]) / r - .5]; x = nd.map_coordinates(top, ij, order=1, mode="nearest") + S["gap"] * 100
        gy, gz = np.gradient(top, r); nn = np.stack([np.ones_like(x) * s, nd.map_coordinates(gy, ij, order=1, mode="nearest"), -nd.map_coordinates(gz, ij, order=1, mode="nearest")], -1).reshape(-1, 3); nn /= np.linalg.norm(nn, axis=1, keepdims=True)
        if n == 0:          # 칸은 하나를 좌우가 함께 쓴다. 색은 왼쪽의 머리카락에 맞춘다
            u0, u1, v0, v1 = S["cell"]; w, hgt = int(u1 * N) - int(u0 * N), int(v1 * N) - int(v0 * N); hs, ts = np.meshgrid(np.linspace(*S["h"], w), np.linspace(-f, b, hgt)); vis = ~np.isnan(hx) & (np.nan_to_num(hx, nan=-9) >= np.nan_to_num(bx, nan=-9) - .1); q = nd.distance_transform_edt(~vis, return_distances=False, return_indices=True); i = np.clip(((box[1] - hs) / r).astype(int), 0, len(hx) - 1); j = np.clip(((np.interp(-hs, [-a[0] for a in S["edge"]], [a[1] for a in S["edge"]]) - np.maximum(ts, S.get("inside", .25) + .5) - box[2]) / r).astype(int), 0, hx.shape[1] - 1); uu = U[q[0][i, j], q[1][i, j]]; near = lin(im[np.clip((uu[..., 1] * N).astype(int), 0, N - 1), np.clip((uu[..., 0] * N).astype(int), 0, N - 1), :3])
            col, al, sx, sy = paint(S, pic, im, near, np.random.default_rng(S["seed"])); out[sy, sx, :3] = col; out[sy, sx, 3] = al
        uv = np.stack([u0 + (u1 - u0) * (S["h"][0] - hh) / (S["h"][0] - S["h"][1]), v0 + (v1 - v0) * (tt + f) / (f + b)], -1).reshape(-1, 2); uv = np.clip(uv, [u0 + .5 / N, v0 + 1.5 / N], [u1 - .5 / N, v1 - 1.5 / N]); X = np.stack([s * x, hh, z], -1).reshape(-1, 3); F = grid(rows, cols); add(X, nn, uv, F if s > 0 else F[:, ::-1], np.stack([s * x, hh, np.minimum(z, e[:, None] - .8)], -1).reshape(-1, 3))
    put = {at[k]: np.vstack([O[k], np.vstack(new[k])]).astype(O[k].dtype) for k in at}; put[hair["q"]["indices"]] = np.concatenate([hair["T"].reshape(-1), np.concatenate(tris).reshape(-1)]).astype(np.uint32).reshape(-1, 1); g["accessors"][hair["q"]["indices"]]["componentType"] = 5125; write(g, gl.b, put, dst)
    e = nd.distance_transform_edt(out[..., 3] < .5, return_distances=False, return_indices=True); u0, u1, v0, v1 = [int(round(v * N)) for v in S["cell"]]; bleed = out[..., :3][e[0], e[1]]; w = out[v0:v1, u0:u1, 3:]; out[v0:v1, u0:u1, :3] = np.where(w < .35, bleed[v0:v1, u0:u1], out[v0:v1, u0:u1, :3])
    a = np.asarray(Image.open(tex).convert("RGBA")).copy(); a[v0:v1, u0:u1] = np.clip(out[v0:v1, u0:u1] * 255 + .5, 0, 255).astype(np.uint8); Image.fromarray(a).save(tex_out); print("머리카락의 앞 경계에 가닥을 더함: 점 %d개, 삼각형 %d개, 저장 %s" % (base - len(O["POSITION"]), sum(map(len, tris)), dst))


if __name__ == "__main__": free(*sys.argv[2:6]) if sys.argv[1] == "--free" else main(*sys.argv[1:6])
