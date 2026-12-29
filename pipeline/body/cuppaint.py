"""cuppaint.py: 비키니의 두 컵을 팔을 내린 앞 그림과 옆 그림의 선에 맞춰 다시 칠한다

    MODELS=<폴더> python3 pipeline/body/cuppaint.py <설정.json> <작업 폴더> <찍은 glb> <지금 몸 텍스처.png> <고른 빛 폴더> <나갈 텍스처.png>

컵은 T 자세의 그림에서 칠한 것이라, 팔을 내리면 위쪽 바깥 가장자리가 원본보다 2~3 cm 바깥에 놓이고 밑단이 1 cm쯤 위에 놓였다(12-29). 가슴의 윤곽은 맞고 칠한 자리만 달랐다.
  1. 앞 그림(u0)과 옆 그림(u90)을 게임에서 찍은 칸에 다시 그려서 컵의 선을 읽는다. 앞의 선은 좌우를 더해 대칭으로 만든다.
  2. 텍스처의 칸마다 선에서 벗어난 거리를 잰다. 바깥 가장자리는 살이 비스듬해서 앞 그림만으로는 자리가 정해지지 않는다. 아래 모서리의 자리는 두 그림의 선을 살이 향한 방향만큼 나누어 따르고, 꼭짓점과 모서리는 팽팽한 천처럼 곧게 잇는다.
  3. 선 밖의 옛 천은 바깥의 살빛으로 메우고, 선 안은 천의 넓은 색에 원본의 주름을 얹어 칠한다. 옆구리로 이어지는 띠(band보다 아래)는 컵의 모서리에서 옛 띠까지 완만하게 잇는다.
컵의 꼭짓점이 옮겨 가므로, 끝나면 어깨끈도 strappaint.py로 그 자리에서부터 다시 칠한다.
설정: cup_paint = {z: [아래, 위](m, 팔 내린 자세에서 고치는 높이), x: 가운데에서의 폭(m), top: 컵의 꼭짓점(앞 그림의 높이 m), band: 띠의 위 가장자리(m), back: 이보다 뒤는 고치지 않는다(m), join: 컵의 모서리에서 옛 띠까지 잇는 길이(mm), under: 이 높이(m)부터 띠까지의 살도 바깥의 살빛으로 메운다(가슴의 밑 주름이 있던 자리에 가는 선이 남았다), wide: 천의 넓은 색을 고르는 거리(mm), look: 바깥 가장자리가 곧아 보이는 각도(앞이 0, 옆이 90), side: 모서리의 자리에서 옆 그림의 선을 따르는 몫, taper: 꼭짓점에서 이만큼(mm) 내려오는 동안은 앞 그림의 선을 더 따른다(끈과 만나는 자리), soft: 가장자리의 부드러운 폭(화소), rim: 옛 천의 테로 보고 지우는 폭(텍스처의 칸), fold: [주름을 가르는 폭(mm), 세기], fill: 살빛을 읽는 거리(mm)}
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodyscore as B, bodypaint as BP, views as VW, strappaint as SP


def cover(A, mm, cut=(.35, .7)):
    """그림에서 천이 덮는 정도(0~1): 둘레의 살보다 붉은색이 얼마나 어두운가"""
    R = A[..., 0].astype(float); ink = np.percentile(R[B.suit(A.astype(np.uint8))], 30); skin = 205.; s = np.clip(((skin - R) / (skin - ink) - cut[0]) / (cut[1] - cut[0]), 0, 1); return s * s * (3 - 2 * s) * (A[..., 2] > A[..., 0] * .82)


def folds(A, m, mm, o):
    """천의 주름: 넓은 명암에 견준 밝기의 비"""
    L = B.lin(A / 255.) @ [.2126, .7152, .0722]; w = nd.binary_erosion(m, iterations=1).astype(float); s = o["fold"][0] * mm; wide = nd.gaussian_filter(L * w, s) / np.maximum(nd.gaussian_filter(w, s), 1e-3); return np.clip(np.where(w > 0, L / np.maximum(wide, 1e-4), 1.), .5, 2.2) ** o["fold"][1]


def main(cfg_path, work, glb, tex, studio, out):
    cfg = C.config(cfg_path); o = cfg["cup_paint"]; gl = J.Glb(glb); rise = VW.rise_of(glb); pics = {a: (v[0], B.holes_open(v[0], v[1], v[3][0])) + v[2:] for a, v in VW.pictures(cfg, work, "down").items()}; see = {}
    for shot, view in (("u0", "front"), ("u90", "left")):
        G = B.Game(gl, os.path.join(studio, "noon-%s.png" % shot)); G.ground = np.array(G.d["camera"]).reshape(3, 4)[1, 3] - json.load(open(os.path.join(studio, "cams.json")))[shot]["feet"][2]
        A, bA, hA, mm = B.original(cfg, pics, work, view, G, rise); d = B.sway(bA, hA, G.body, G.hair, mm); A, bA, hA = [np.roll(x, d, 1) for x in (A, bA, hA)]; see[shot] = (G, A.astype(float), bA, hA)
    p = next(p for p in gl.prims if p["name"] == "limb"); prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float)
    im = np.asarray(Image.open(tex)).astype(float); N = len(im); (r, c), k, w = BP.texels(uv, p["tri"], N); t = p["tri"][k]; at = lambda q: (q[t] * w[..., None]).sum(1); P = SP.geometry(cfg, work, N)[0][r, c]; arm = np.zeros(len(p["pos"])); W = p["w"] / p["w"].sum(1, keepdims=True)
    for i in range(W.shape[1]): arm += W[:, i] * np.array([any(s in gl.jname[j] for s in ("upper_arm", "forearm", "hand")) for j in p["j"][:, i]])
    box = (P[:, 2] > o["z"][0]) & (P[:, 2] < o["z"][1]) & (np.abs(P[:, 0]) < o["x"]) & (P[:, 1] < o["back"]) & (at(arm[:, None])[:, 0] < .5); q0, q9 = at(see["u0"][0].project(see["u0"][0].X["limb"])[0]), at(see["u90"][0].project(see["u90"][0].X["limb"])[0])
    X = see["u0"][0].X["limb"]; key = np.unique(np.round(p["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); tr = p["tri"]; fn = np.cross(X[tr[:, 1]] - X[tr[:, 0]], X[tr[:, 2]] - X[tr[:, 0]]); vn = np.zeros((key.max() + 1, 3)); [np.add.at(vn, key[tr[:, i]], fn) for i in range(3)]; vn = vn[key] / np.maximum(np.linalg.norm(vn[key], axis=1, keepdims=True), 1e-12)
    face = [at(vn) @ np.array(see[s][0].d["camera"]).reshape(3, 4)[:, 2] for s in ("u0", "u90")]; sign = np.sign(np.median(face[0][box & (P[:, 1] < -.08)])); behind = (face[0] * sign < -.1) & (P[:, 1] > -.05); face = [np.abs(f) for f in face]; row = lambda z, q: float(np.median(q[box & (np.abs(P[:, 2] - z) < .002) & (P[:, 1] < -.05), 1]))
    # 앞 그림의 컵: 가운데 선에서 좌우를 더해 대칭으로 만든 거리의 지도(안쪽이 +, 화소)
    G, A, bA, hA = see["u0"]; a = cover(A, mm) * bA; top, low = int(row(o["top"], q0)), int(row(o["z"][0], q0)); m = a > .5; m[:top] = False; m[low:] = False; m = nd.binary_opening(m, iterations=1); lab, n = nd.label(m); size = np.bincount(lab.ravel()); size[0] = 0; m = np.isin(lab, np.argsort(size)[-2:][np.sort(size)[-2:] > 400]); xs = np.nonzero(m.any(0))[0]; mid = (xs[0] + xs[-1]) / 2.
    dist = lambda m: nd.gaussian_filter(nd.distance_transform_edt(m) - nd.distance_transform_edt(~m), 1.); yy, xx = np.mgrid[:G.h, :G.w]; flip = lambda v: nd.map_coordinates(v, [yy, 2 * mid - xx], order=1, mode="nearest"); sd = (dist(m) + flip(dist(m))) / 2; m = sd > 0
    ys = np.nonzero(m.any(1))[0]; ys = ys[ys >= top]; outer = np.array([np.nonzero(m[y])[0].max() - mid for y in ys]); corner = ys[np.argmax(ys * (outer > outer.max() * .9))]; outer = nd.gaussian_filter1d(np.maximum.accumulate(outer), 3, mode="nearest"); inner = np.array([np.abs(np.nonzero(m[y])[0] - mid).min() for y in ys]); far = np.abs(xx - mid); half = np.interp(yy[:, 0], ys, (outer + inner) / 2)[:, None]
    sd = dist(m | ((far > half) & (yy >= ys[0]) & (yy <= corner)))                                    # 바깥 가장자리를 뺀 나머지 선(안쪽, 밑단, 꼭짓점)
    # 옆 그림의 컵: 줄마다 뒤쪽 가장자리
    G9, A9, b9, h9 = see["u90"]; a9 = cover(A9, mm) * b9; t9, l9 = int(row(o["top"], q9)), int(row(o["band"], q9)); m9 = a9 > .5; m9[:t9] = False; m9[l9 + int(12 * mm):] = False; lab, n = nd.label(nd.binary_opening(m9, iterations=1)); m9 = lab == np.argmax(np.bincount(lab.ravel())[1:]) + 1; y9 = np.nonzero(m9.any(1))[0]; y9 = y9[y9 <= l9]; rear = nd.gaussian_filter1d(np.array([np.nonzero(m9[y])[0].max() for y in y9]).astype(float), 3, mode="nearest")
    # 텍스처의 칸마다 선에서 벗어난 거리(바깥이 +)
    x0 = np.abs(q0[:, 0] - mid); up = np.clip((q0[:, 1] - ys[0]) / (o["taper"] * mm), 0, 1); lat, dep = face[0], face[1] * o["side"] * up * up * (3 - 2 * up); k_ = np.maximum(lat + dep, 1e-6); d_out = np.where(behind, 99., (lat * (x0 - np.interp(q0[:, 1], ys, outer)) + dep * (q9[:, 0] - np.interp(q9[:, 1], y9, rear))) / k_); edge = (x0 > np.interp(q0[:, 1], ys, (outer + inner) / 2)) | behind | (P[:, 1] > -.02)
    # 팽팽한 천의 가장자리는 꼭짓점과 아래 모서리를 곧게 잇는다. 두 그림의 선을 모두 지나는 선은 없어서(가슴이 원본보다 앞으로 크다) 앞과 옆의 사이(look도)에서 볼 때 곧은 선으로 정한다: 두 점과 그 보는 방향을 품은 평면으로 자른다
    ends = {}
    for g in (1, -1):                                                                                 # 두 점은 좌우의 가운데로 고른다. 따로 찾으면 모서리의 자리가 좌우로 6 mm 달라서 오른쪽 띠에 혹이 생겼다
        me = box & (P[:, 0] * g > .02) & (P[:, 1] < -.02); f_ = me & (np.abs(q0[:, 1] - ys[0] - 2 * mm) < 1.2) & (np.abs(x0 - np.interp(ys[0] + 2 * mm, ys, outer)) < 1.5); T3 = P[f_].mean(0); f_ = me & (np.abs(d_out) < 1.2) & (np.abs(P[:, 2] - o["band"]) < .002); K3 = P[f_].mean(0); ends[g] = np.stack([T3, K3]) * [g, 1, 1]
    for g in (1, -1):
        me = box & (P[:, 0] * g > .02) & (P[:, 1] < -.02); T3, K3 = (ends[1] + ends[-1]) / 2 * [g, 1, 1]; nrm = np.cross(K3 - T3, [np.sin(np.radians(o["look"])) * g, -np.cos(np.radians(o["look"])), 0]); nrm *= np.sign(nrm[0] * g) / np.linalg.norm(nrm); v = (P - T3) @ nrm; d_out = np.where(box & (P[:, 0] * g > 0) & ~behind, v * 1000 * mm, d_out); e_ = me & (np.abs(v) < .0008) & (P[:, 2] < T3[2]) & (P[:, 2] > K3[2])
        print("바깥 선 %s: 꼭짓점 %s 모서리 %s, 원본과의 차이 앞 평균 %.1f mm, 옆 평균 %.1f mm" % ("LR"[g < 0], T3.round(3), K3.round(3), ((x0 - np.interp(q0[:, 1], ys, outer))[e_] / mm).mean(), ((q9[:, 0] - np.interp(q9[:, 1], y9, rear))[e_] / mm).mean()))
    d_in = -nd.map_coordinates(sd, [q0[:, 1], q0[:, 0]], order=1, mode="nearest"); d = np.where(edge, np.maximum(d_in, d_out), d_in); px = im[r, c, :3]; L = B.lin(px / 255.); old = np.zeros((N, N), bool); old[r, c] = B.suit(px[None].astype(np.uint8))[0]; was = old[r, c]
    # 옆구리의 띠: 컵의 아래 모서리에서 옛 띠의 높이까지 join(mm) 동안 완만하게 잇는다. 그 뒤는 옛 띠를 그대로 둔다. 옆구리의 살은 앞뒤로 뻗어 있어서 앞뒤 자리(y)로 잰다
    new = np.clip(.5 - d / o["soft"], 0, 1); tape = edge & box & (P[:, 2] < o["band"]) & (P[:, 2] > o["z"][0]); ramp = lambda v: np.clip(.5 + v * 1000 * mm / o["soft"], 0, 1); keep_ = np.zeros(len(P), bool)
    for g in (1, -1):
        me = tape & (P[:, 0] * g > .08); e_ = me & (new > .5); z1 = float(np.percentile(P[e_, 2], 3)); y1 = float(np.percentile(P[e_ & (P[:, 2] < z1 + .006), 1], 97)); s = (P[:, 1] - y1) * 1000; u = me & was & (np.abs(s - o["join"]) < 8); lo, hi = np.percentile(P[u, 2], (3, 97)); f = np.clip(1 - s / o["join"], 0, 1); f = f * f * (3 - 2 * f)
        bottom = lo + (z1 - lo) * f; tall = (hi - lo) + .004 * np.exp(-np.clip(s, 0, None) / 6); new = np.maximum(new, np.where(me & (s > -3) & (s <= o["join"]), ramp(P[:, 2] - bottom) * ramp(bottom + tall - P[:, 2]), 0)); keep_ |= me & was & (s > o["join"]); print("띠 %s: 모서리 y %.4f, 밑 %.4f → %.4f, 폭 %.1f mm" % ("LR"[g < 0], y1, z1, lo, (hi - lo) * 1000))
    band = keep_; new = np.where(band, 1., new) * box
    # 살: 옛 천과 그 테가 있던 자리를 바깥의 살빛으로 메운다
    rim = nd.binary_dilation(old, iterations=o["rim"])[r, c]; low = np.clip((P[:, 2] - o["under"]) / .003, 0, 1) * (box & (P[:, 2] < o["band"])); gone = box & (rim | (low > 0)) & (new < 1); rim = rim | (low > 0); good = (P[:, 2] > o["z"][0] - .04) & (P[:, 2] < o["z"][1] + .03) & (P[:, 1] < .08) & ~rim & (at(arm[:, None])[:, 0] < .5) & (np.abs(P[:, 0]) < o["x"] + .03)
    cell = np.unique(np.floor(P[good] / .002).astype(int), axis=0, return_inverse=True)[1].ravel(); cnt = np.bincount(cell).astype(float); Q = np.stack([np.bincount(cell, P[good][:, i]) for i in range(3)], 1) / cnt[:, None]; V = np.stack([np.bincount(cell, L[good][:, i]) for i in range(3)], 1) / cnt[:, None]; near, i = cKDTree(Q).query(P[gone], k=160, distance_upper_bound=.06); s = np.maximum(o["fill"] / 1000., near[:, :1] * .8)
    hit = np.isfinite(near); g = np.exp(-.5 * (np.where(hit, near, 1.) / s) ** 2) * hit; F = L.copy(); wash = np.where(nd.binary_dilation(old, iterations=o["rim"])[r, c], 1., low); have = g.sum(1) > 1e-8; idx = np.nonzero(gone)[0]; v = ((g[..., None] * V[np.where(hit, i, 0)]).sum(1) / np.maximum(g.sum(1), 1e-12)[:, None])[have]; m_ = wash[idx[have]][:, None]; F[idx[have]] = L[idx[have]] * (1 - m_) + v * m_
    # 천: 넓은 색은 지금 텍스처의 것, 주름은 원본의 것
    keep = box & was & ~nd.binary_dilation(~old, iterations=4)[r, c]; cell = np.unique(np.floor(P[keep] / .006).astype(int), axis=0, return_inverse=True)[1].ravel(); cnt = np.bincount(cell).astype(float); Q = np.stack([np.bincount(cell, P[keep][:, i]) for i in range(3)], 1) / cnt[:, None]; V = np.stack([np.bincount(cell, L[keep][:, i]) for i in range(3)], 1) / cnt[:, None]; j = np.nonzero(new > 0)[0]; tr = cKDTree(Q); cloth = 0
    for g in (1, -1):                                                                                 # 넓은 색은 두 컵의 평균을 쓴다. 앞 그림과 옆 그림에서 온 밝기가 오른쪽 컵의 가운데에서 세로선으로 갈렸다
        near, i = tr.query(P[j] * [g, 1, 1], k=120); q = np.exp(-.5 * (near / np.maximum(o["wide"] / 1000., near[:, :1])) ** 2); cloth = cloth + .5 * (q[..., None] * V[i]).sum(1) / q.sum(1)[:, None]
    f0, f9 = folds(A, a > .5, mm, o), folds(A9, a9 > .5, mm, o); rd = lambda f, q: nd.map_coordinates(f, [q[j, 1], q[j, 0]], order=1, mode="nearest"); wa, wb = np.clip(face[0][j] - .25, 0, 1) ** 2, np.clip(face[1][j] - .45, 0, 1) ** 2 * (q9[j, 0] < np.interp(q9[j, 1], y9, rear)); tone = (wa * rd(f0, q0) + wb * rd(f9, q9) + 1e-3) / (wa + wb + 1e-3)
    got = F.copy(); got[j] = F[j] * (1 - new[j])[:, None] + cloth * tone[:, None] * new[j][:, None]; got = np.where(band[:, None], L, got); touch = gone | (new > 0); res = im.copy(); res[r[touch], c[touch], :3] = BP.to_srgb(np.clip(got[touch], 0, 1)) * 255
    has = np.zeros((N, N), bool); has[r, c] = True; e = nd.distance_transform_edt(~has, return_indices=True); pad = (e[0] > 0) & (e[0] < 9); res[pad] = res[tuple(e[1][:, pad])]; Image.fromarray(np.clip(np.round(res), 0, 255).astype(np.uint8)).save(out)
    print("컵: 앞 그림의 줄 %d~%d(모서리 %d), 옆 그림의 줄 %d~%d, 살로 돌린 천 %d칸, 새로 덮은 살 %d칸, 나간 파일 %s" % (ys[0], ys[-1], corner, y9[0], y9[-1], (box & was & (new < .5)).sum(), (box & ~was & (new > .5)).sum(), out)); SP.main(cfg_path, work, out, out, glb=glb)


if __name__ == "__main__": main(*sys.argv[1:7])
