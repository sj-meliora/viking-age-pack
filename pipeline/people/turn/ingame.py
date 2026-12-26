#!/usr/bin/env python3
"""게임 화면의 색을 영상과 점마다 견주어, 다른 만큼을 텍스처에 되먹인다.

실행: python3 pipeline/people/turn/ingame.py <설정.json> <머리의 폴더> <영상을 푼 폴더> <glb 폴더> <게임 그림의 폴더> <gain.npz> [--measure]

시험대(score.py)는 빛이 없는 그림으로 견준다. 게임에서는 해와 하늘, 톤 매핑이 색을 다시 바꾸므로, 시험대에서 맞은 색이 화면에서는 어긋난다.
그래서 게임이 찍은 그림(testrun.gd의 --test=face --dump=1)에 적힌 카메라와 뼈로 게임 화면의 화소가 텍스처의 어느 점인지 셈하고, 같은 점이
영상에서 가지는 색과의 비를 여러 시각의 빛에서 평균 내어 gain.npz에 쌓는다. 내보내기(export.py)가 그 비를 텍스처에 곱한다.
한 번에 다 맞지 않으므로(톤 매핑은 곱셈이 아니다) 찍기와 되먹이기를 두세 번 되풀이한다. --measure는 재기만 한다.

설정의 turn.ingame: shots {그림의 이름: 영상의 장}, scenes [장면들], soft [살, 머리카락] 번지는 폭(텍스처의 화소), step 한 번에 고치는 몫, limit [밝기, 색조] 배율의 한계(2의 거듭제곱),
tint {살, 머리카락} 색조가 번지는 폭(0이면 한 값).
"""
import json
import os
import struct
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import common  # noqa: E402
import conf  # noqa: E402
import preview  # noqa: E402
from paint import texels  # noqa: E402

STEP = 60.0                                                  # gain.npz의 눈금: 2의 거듭제곱을 60으로 나눈 정수
lin = lambda a: np.where(a <= 0.04045, a / 12.92, ((np.maximum(a, 0) + 0.055) / 1.055) ** 2.4)
srgb = lambda a: np.where(a <= 0.0031308, a * 12.92, 1.055 * np.clip(a, 1e-9, None) ** (1 / 2.4) - 0.055)


def lab(c):
    """선형의 색을 Lab으로."""
    x = (c @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]])) / [.9505, 1, 1.089]
    f = np.where(x > .008856, np.cbrt(np.maximum(x, 1e-9)), 7.787 * x + 16 / 116); return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def read_glb(path):
    """glb의 면을 재질마다: 자리, 무늬 좌표, 뼈와 몫, 삼각형. 그리고 뼈의 이름과 묶인 자리의 역행렬."""
    b = open(path, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n]); o = 28 + n
    D = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}; N = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

    def acc(i):
        a = j["accessors"][i]; w = j["bufferViews"][a["bufferView"]]; d = np.dtype(D[a["componentType"]]); k = N[a["type"]]
        r = np.ndarray((a["count"], k), d, b, o + w.get("byteOffset", 0) + a.get("byteOffset", 0), (w.get("byteStride", d.itemsize * k), d.itemsize)).copy()
        return r.astype(float) / np.iinfo(d).max if a.get("normalized") else r
    out = {}
    for m in j["meshes"]:
        for p in m["primitives"]:
            q = p["attributes"]; out[j["materials"][p["material"]]["name"].split("-")[-1]] = dict(v=acc(q["POSITION"]).astype(float), uv=acc(q["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in q else None, j=acc(q["JOINTS_0"]).astype(int), w=acc(q["WEIGHTS_0"]).astype(float), t=acc(p["indices"]).reshape(-1, 3).astype(int))
    s = j["skins"][0]; return out, [j["nodes"][i]["name"] for i in s["joints"]], acc(s["inverseBindMatrices"]).astype(float).reshape(-1, 4, 4).transpose(0, 2, 1)


class Shot:
    """게임 그림 한 장: 세계의 점을 화소로."""

    def __init__(self, png):
        self.im = lin(np.asarray(Image.open(png).convert("RGB")).astype("f4") / 255); self.h, self.w = self.im.shape[:2]; self.d = json.load(open(png[:-4] + ".json"))

    def pose(self, names, inv, m):
        full = lambda r: np.vstack([np.array(r).reshape(3, 4), [0, 0, 0, 1]])
        M = np.stack([full(self.d["bones"][n.replace(".", "_") if n not in self.d["bones"] else n]) for n in names]) @ inv
        q = np.c_[m["v"], np.ones(len(m["v"]))]; w = m["w"] / m["w"].sum(1, keepdims=True)
        return np.einsum("nk,nkij,nj->ni", w, M[m["j"]], q)[:, :3]

    def project(self, X):
        c = np.array(self.d["camera"]).reshape(3, 4); p = (X - c[:, 3]) @ c[:, :3]; f = self.h / 2 / np.tan(np.radians(self.d["fov"]) / 2); z = -p[..., 2]
        return np.stack([self.w / 2 + f * p[..., 0] / z, self.h / 2 - f * p[..., 1] / z, z * 1e3], -1)


def view(gl, Q, T, uv, kind, sel, tx, image, scale=1.0):
    """텍스처의 화소마다 그 그림에서의 색과, 보이는 몫. Q: 정점의 화소 자리와 깊이(mm), sel: 이 텍스처를 쓰는 삼각형, tx: 텍스처의 화소 → (sel 안의 번호, 무게중심)."""
    Q = Q.copy(); Q[:, 2] -= np.median(Q[T[sel]][..., 2]); tid, bc = gl.ids_of(Q, T, uv, kind); depth = np.where(tid >= 0, (Q[T[np.maximum(tid, 0)]][..., 2] * bc).sum(-1), 1e6)
    t, w = tx; y, x = np.nonzero(t >= 0); f = T[sel][t[y, x]]; P = (Q[f] * w[y, x][..., None]).sum(1); a, b = Q[f[:, 1]] - Q[f[:, 0]], Q[f[:, 2]] - Q[f[:, 0]]; s = np.stack([scale, scale, 1.0]) if np.ndim(scale) else np.array([scale, scale, 1.0])
    n = np.cross(a * s, b * s); face = np.abs(n[:, 2]) / np.maximum(np.linalg.norm(n, axis=1), 1e-9)
    ix, iy = np.round(P[:, 0] - .5).astype(int), np.round(P[:, 1] - .5).astype(int); inside = (ix > 1) & (iy > 1) & (ix < gl.w - 2) & (iy < gl.h - 2); d = nd.maximum_filter(np.where(depth > 1e5, -1e6, depth), 3)
    seen = np.zeros(len(P)); i = inside; seen[i] = (P[i, 2] < d[iy[i], ix[i]] + 3) & (nd.binary_erosion(tid >= 0, iterations=2)[iy[i], ix[i]])
    c = np.stack([nd.map_coordinates(image[..., k], [P[:, 1] - .5, P[:, 0] - .5], order=1, mode="nearest") for k in range(3)], 1)
    C = np.zeros(t.shape + (3,), "f4"); W_ = np.zeros(t.shape, "f4"); C[y, x] = c; W_[y, x] = seen * np.clip((face - .3) / .4, 0, 1); return C, W_


def apart(o):
    """머리카락 그림에서 따로 다루는 네모 [x0, y0, x1, y1, 벗어나는 한계]의 목록. 네모 하나만 적어도 된다."""
    a = o.get("apart", []); a = [a] if a and not isinstance(a[0], list) else a; return [[int(v) for v in b[:4]] + [b[4] if len(b) > 4 else .2] for b in a]


def even(o, nm, t, on, pos=None):
    """쌓인 배율을 매끈하게 잇는다. 정면에서 잰 값과 옆에서 잰 값은 빛이 달라서 서로 다르고, 만나는 곳에 선이 섰다. 그래서 넓게 번지게 하고, 가운뎃값에서 벗어나는 폭을 막는다.
    even {살, 머리카락: [밝기가 번지는 폭, 어둡게, 밝게 벗어나는 한계, 색조가 번지는 폭, 색조의 한계]}
    focus {at [앞에서 본 자리 x, z](mm), size [가로, 세로 반지름], fade 가장자리의 몫, even 위와 같은 다섯 값}: 정면에서 똑똑히 보이는 코와 입은 좁게 번지게 해서, 코 밑과 윗입술에 지는 게임의 그늘까지 고친다.
    out(얼굴의 가운데에서 옆으로 이만큼 나간 살만, mm)을 적으면 at은 옆에서 본 자리 [y, z]다. 귀에 쓴다"""
    if nm not in o.get("even", {}): return t
    s, lo, hi, st, lt = o["even"][nm]; e = t.mean(-1); m = np.median(e[on]); w = nd.gaussian_filter(on.astype(float), s) + 1e-4; e = nd.gaussian_filter(np.where(on, e, m), s, mode="nearest"); c = t - t.mean(-1, keepdims=True); mc = np.median(c[on], 0); c = nd.gaussian_filter(np.where(on[..., None], c, mc), (st, st, 0), mode="nearest")
    d = e - m; d = np.where(d > 0, hi * np.tanh(d / hi), lo * np.tanh(d / lo)); r = (m + d)[..., None] + mc + np.clip(c - mc, -lt, lt)
    if nm == "skin" and "focus" in o and pos is not None:
        for f in o["focus"]:
            s, lo, hi, st, lt = f["even"]; e = t.mean(-1); W1 = lambda z: np.maximum(nd.gaussian_filter(on.astype(float), z), 1e-4); b1 = lambda a, z: nd.gaussian_filter(np.where(on, a, 0), z) / W1(z); e1 = b1(e, s) - m; e1 = np.where(e1 > 0, hi * np.tanh(e1 / hi), lo * np.tanh(e1 / lo)); c1 = np.stack([b1(c0_, st) for c0_ in np.moveaxis(t - t.mean(-1, keepdims=True), -1, 0)], -1)
            r1 = (m + e1)[..., None] + mc + np.clip(c1 - mc, -lt, lt); side = "out" in f; d_ = np.hypot((pos[..., 1 if side else 0] - f["at"][0]) / f["size"][0], (pos[..., 2] - f["at"][1]) / f["size"][1]); k = np.clip((1 - d_) / f["fade"], 0, 1); k = (k * k * (3 - 2 * k) * ((np.abs(pos[..., 0] - o.get("mid", 4.4)) > f["out"]) & (np.abs(pos[..., 0]) < 1e5) if side else pos[..., 1] < f.get("front", -60)))[..., None]; r = r * (1 - k) + r1 * k
    for x0, y0, x1, y1, lim in apart(o) if nm == "hair" else []: q = t[y0:y1, x0:x1]; r[y0:y1, x0:x1] = np.median(q, (0, 1)) + np.clip(nd.gaussian_filter(q, (6, 6, 0), mode="nearest") - np.median(q, (0, 1)), -lim, lim)      # 머리띠와 땋은 머리는 흘러내린 머리와 색이 달라서 따로 잇는다
    return r


def main():
    a = [q for q in sys.argv[1:] if not q.startswith("--")]; cfg = conf.load(a[0]); head, vid, gdir, shots, gpath = a[1:6]; o = cfg["turn"]["ingame"]; A = cfg["atlas"]; name = cfg["name"]
    pr, names, inv = read_glb(os.path.join(gdir, "%s-day.glb" % name)); cams = np.load(os.environ["CAM"])["P"] if "CAM" in os.environ else np.load(os.path.join(vid, common.cams(vid)))["P"]
    P, _, T, UV, K, _ = preview.load(cfg, head); P = P * 1e3; eyes = [q for q in range(len(K)) if K[q] == 0]
    n = o.get("size", 1024); tools = common.GL(n, n, 1); m = {}
    order = ("skin", "hair", "cloth", "lash", "strand"); base, V0, F0, U0, K0 = 0, [], [], [], []
    for i, k in enumerate(order):
        q = pr[k]; F0.append(q["t"] + base); U0.append(q["uv"][q["t"]] if q["uv"] is not None else np.zeros((len(q["t"]), 3, 2))); K0.append(np.full(len(q["t"]), {"hair": 1, "strand": 1}.get(k, 0))); base += len(q["v"])
    F0, U0, K0m = np.concatenate(F0), np.concatenate(U0), np.repeat([0, 1, 2, 3, 1], [len(pr[k]["t"]) for k in order]); K0 = np.concatenate(K0)
    tile = lambda uv: (lambda c: (c[:, 0] * A["skin"]["size"] > A["skin"]["eye"][0]) & (c[:, 1] * A["skin"]["size"] > A["skin"]["eye"][1]))(uv.mean(1))
    neck = P[T].mean(1)[:, 2] > o.get("from", 1480.0); jobs = []      # (이름, 텍스처, 시험대의 삼각형, glb의 삼각형)
    for nm, k in (("skin", 0), ("hair", 1)): jobs.append((nm, (K == k) & neck & ~(tile(UV) & (k == 0)), (K0m == k) & ~(tile(U0) & (k == 0))))
    ex = lambda V, F: V[F].mean(1)[:, 0]; g0 = np.concatenate([pr[k]["v"] for k in order])
    for s, nm in ((1, "eye.L"), (-1, "eye.R")): jobs.append((nm, (K == 0) & tile(UV) & (ex(P, T) * s > 0), (K0m == 0) & tile(U0) & (ex(g0, F0) * s > 0)))
    texB = [texels(tools, UV[q[1]], n) for q in jobs]; texG = [texels(tools, U0[q[2]], n) for q in jobs]
    stored = dict(np.load(gpath)) if os.path.exists(gpath) else {}; old = {k: v.astype("f4") / STEP for k, v in stored.items() if "." not in k}; S = {q[0]: [np.zeros((n, n, 3)), np.zeros((n, n))] for q in jobs}; rep = {}
    glb = common.GL(); hair = lambda f: np.asarray(Image.open(f).convert("RGBA")); glb.texture("hair", hair(os.path.join(head, "hair.png"))); ref = {}
    for sh, f in o["shots"].items():
        im = lin(common.frame(vid, f) / 255); Q = common.proj(P, cams[f]); ref[sh] = [view(glb, Q, T, UV, K, np.nonzero(q[1])[0], t, im, 1 / cams[f][3]) for q, t in zip(jobs, texB)]
    pool = {"skin": [], "hair": []}; rawl = {}               # 밝기의 단계마다 견주기
    for nm in pool:
        g = lin(np.asarray(Image.open(os.path.join(head, nm + ".png")).convert("RGB")).astype("f4") / 255) @ np.array([.2126, .7152, .0722]); s = g.shape[0] // n; rawl[nm] = np.log2(g.reshape(n, s, n, s).mean((1, 3)) + 1e-3)
        for x0, y0, x1, y1, _ in apart(o) if nm == "hair" else []: rawl[nm][y0:y1, x0:x1] = np.nan
    gls = None; soft = dict(zip(("skin", "hair"), o["soft"]))
    for sc in o["scenes"]:
        for sh in o["shots"]:
            png = os.path.join(shots, "%s-%s.png" % (sc, sh))
            if not os.path.exists(png): continue
            z = Shot(png)
            if gls is None: gls = common.GL(z.w, z.h); gls.texture("hair", hair(os.path.join(gdir, "%s-hair.png" % name)))
            else: gls = common.GL(z.w, z.h); gls.texture("hair", hair(os.path.join(gdir, "%s-hair.png" % name)))
            Q = z.project(np.concatenate([z.pose(names, inv, pr[k]) for k in order])); mm = np.median(Q[:, 2]) / (z.h / 2 / np.tan(np.radians(z.d["fov"]) / 2))
            for q, t, (rc, rw) in zip(jobs, texG, ref[sh]):
                gc, gw = view(gls, Q, F0, U0, K0, np.nonzero(q[2])[0], t, z.im, mm); w = rw * gw; s = soft.get(q[0], 1.5)
                if q[0] in pool: f = (w > .3) & np.isfinite(rawl[q[0]]); pool[q[0]].append((rc[f], gc[f], rawl[q[0]][f], o.get("share", {}).get(sh, 1.0)))
                B = lambda x: nd.gaussian_filter(x, (s, s) + (0,) * (x.ndim - 2)); b = B(w)
                r, g = B(rc * w[..., None]) / np.maximum(b, 1e-4)[..., None], B(gc * w[..., None]) / np.maximum(b, 1e-4)[..., None]; on = (b > .15) & (w > 0); L = np.log2(np.maximum(r, 2e-3) / np.maximum(g, 2e-3)) * on[..., None]
                k = o.get("share", {}).get(sh, 1.0) * (not q[0].startswith("eye") or sh == list(o["shots"])[0])      # 눈은 정면에서만: 영상의 눈동자는 카메라를 따라 돈다
                S[q[0]][0] += k * L * (b * on)[..., None] ** 2; S[q[0]][1] += k * (b * on) ** 2
                if "--parts" in sys.argv and q[0] in ("skin", "hair"):     # 부위마다의 평균 색
                    al = np.asarray(Image.open(os.path.join(gdir, "%s-skin.png" % name)).convert("RGBA").resize((n, n)))[..., 3]; box = lambda x0, y0, x1, y1: np.pad(np.ones((y1 - y0, x1 - x0), bool), ((y0, n - y1), (x0, n - x1)))
                    for nm, m_ in ({"이마의 머리뿌리": al > 200} if q[0] == "skin" else {"흘러내린 머리의 위": box(4, 4, 764, 250), "흘러내린 머리의 가운데": box(4, 250, 764, 600), "흘러내린 머리의 아래": box(4, 600, 764, 1020), "앞 옆머리 왼": box(772, 108, 1020, 172), "앞 옆머리 오른": box(772, 174, 1020, 238), "머리띠": box(770, 248, 1022, 485), "땋은 머리": box(772, 492, 1020, 1020)}).items():
                        f = (w > .3) & m_
                        if f.sum() > 60: print("%-6s %-8s %-14s 영상 %s 게임 %s" % (sc, sh, nm, lab(rc[f].mean(0)[None])[0].round(0).astype(int).tolist(), lab(gc[f].mean(0)[None])[0].round(0).astype(int).tolist()))
                if on.any() and "--spread" in sys.argv:
                    f = w > .3; a_, b_ = lab(rc[f]), lab(gc[f]); u = (5, 25, 50, 75, 95); print("%-6s %-6s %-8s 밝기의 분포(5 25 50 75 95%%) 영상 %s 게임 %s, 색조 a b 영상 %s 게임 %s" % (q[0], sc, sh, np.percentile(a_[:, 0], u).round(0).astype(int).tolist(), np.percentile(b_[:, 0], u).round(0).astype(int).tolist(), np.median(a_[:, 1:], 0).round(1).tolist(), np.median(b_[:, 1:], 0).round(1).tolist()))
                if on.any(): d = lab(r[on]) - lab(g[on]); e = np.linalg.norm(d, axis=1); rep.setdefault(q[0], []).append((sc, sh, float(np.median(e)), float(np.percentile(e, 90)), *np.median(d, 0).round(1).tolist(), int(on.sum())))
    for k, v in rep.items():
        print("%s: 색 차이(ΔE) 중앙 %.1f, 90%% %.1f" % (k, np.median([q[2] for q in v]), np.median([q[3] for q in v])))
        for q in v: print("   %-6s %-8s ΔE %.1f / %.1f, 영상 − 게임 L %+.1f a %+.1f b %+.1f (%d점)" % q)
    if "--measure" in sys.argv: return
    out = {}; curve = {k: v for k, v in stored.items() if "." in k}
    for nm, bins in o.get("curve", {}).items():              # 영상과 게임에서 밝기의 순위가 같은 화소끼리 견준다. 자리가 조금 어긋나도 대비가 줄지 않는다
        q = np.linspace(0, 1, bins + 1); G, W_, Kn = np.zeros((bins, 3)), 0, np.zeros(bins)
        for rc, gc, rl, sh in pool[nm]:
            i, j = np.argsort(rc @ [.2126, .7152, .0722]), np.argsort(gc @ [.2126, .7152, .0722]); m = len(i); e = [np.s_[int(q[b] * m):max(int(q[b + 1] * m), 1)] for b in range(bins)]; G += sh * np.array([np.log2((rc[i[e_]].mean(0) + 2e-3) / (gc[j[e_]].mean(0) + 2e-3)) for e_ in e]); Kn += sh * np.quantile(rl, (q[1:] + q[:-1]) / 2); W_ += sh
        G /= W_; Kn /= W_; G = nd.gaussian_filter1d(G, .7, axis=0, mode="nearest"); G -= np.median(G.mean(1)) if nm in o.get("even", {}) else 0      # 전체의 밝기는 자리마다의 배율이 맡는다
        if nm + ".knot" in stored: k0, c0 = stored[nm + ".knot"], stored[nm + ".curve"]; G = G * o["step"] + np.stack([np.interp(Kn, k0, c0[:, i]) for i in range(3)], 1)
        else: G = G * o["step"]
        G = np.clip(G, -.6, .6); curve[nm + ".knot"], curve[nm + ".curve"] = Kn.astype("f4"), G.astype("f4"); print(nm, "밝기의 단계마다 곱할 값", (2 ** G).round(2).tolist())
    for nm, sel, _ in jobs[:2]:
        s, w = S[nm]; g = s / np.maximum(w, 1e-6)[..., None]; t, bc = texB[0 if nm == "skin" else 1]; y, x = np.nonzero(t >= 0); X = (P[T[sel][t[y, x]]] * bc[y, x][..., None]).sum(1); own = w[y, x]; mid = float(o.get("mid", 4.4))
        see = own > .02; tr = cKDTree(X[see]); d, i = tr.query(X * [-1, 1, 1] + [2 * mid, 0, 0]); mw = own[see][i] * np.exp(-(d / 4) ** 2); mg = g[y[see], x[see]][i]      # 반대쪽 얼굴에서 잰 값
        c = np.minimum(own, 1); mw = np.minimum(mw, 1) * o.get("mirror", .5); v = (g[y, x] * c[:, None] + mg * mw[:, None]) / np.maximum(c + mw, 1e-6)[:, None]; h = np.minimum(c + mw, 1)
        med = np.median(g[y[see], x[see]], 0); ramp = np.clip((X[:, 2] - o["from"]) / 40, 0, 1); h = h * ramp * ramp * (3 - 2 * ramp); G = np.zeros((n, n, 3)); H = np.zeros((n, n)); G[y, x] = v; H[y, x] = h; pos = np.full((n, n, 3), 1e6); pos[y, x] = X
        gray = G.mean(-1, keepdims=True); tint = G - gray; r = np.zeros((n, n, 3)); left = np.ones((n, n, 1))
        def near(A, s): return nd.gaussian_filter(A * H[..., None], (s, s, 0)) / np.maximum(nd.gaussian_filter(H, s), 1e-5)[..., None]
        tone_ = near(tint, o["tint"][nm]) if o["tint"][nm] else np.broadcast_to((med - med.mean()), tint.shape)      # 색조는 넓게 번지게 한다. 배경이 한두 점 섞여도 초록 얼룩이 생기지 않는다
        for s in (1, 2, 4, 8, 16, 32, 64):                   # 안 보인 곳은 가까운 값부터 차례로 넓게 찾아 잇는다. 잰 곳의 끝에 선이 서지 않는다
            a = np.clip(nd.gaussian_filter(H, s) * 2.5, 0, 1)[..., None]; r = r + left * a * near(gray, s); left = left * (1 - a)
        r = r + left * med.mean(); a = np.clip(nd.gaussian_filter(H, 24) * 8, 0, 1)[..., None]; r = r + tone_ * a + (med - med.mean()) * (1 - a)
        r = nd.gaussian_filter(r, (1, 1, 0)); print(nm, "이번에 곱할 값의 중앙", (2 ** med).round(3).tolist()); t = old.get(nm, 0) + r * o["step"]; e = t.mean(-1, keepdims=True); out[nm] = even(o, nm, np.clip(e, -o["limit"][0], o["limit"][0]) + np.clip(t - e, -o["limit"][1], o["limit"][1]), H > .02, pos)
    ex_, ey_, ew = [q * n / A["skin"]["size"] for q in A["skin"]["eye"]]; y, x = np.mgrid[:n, :n]; d = np.hypot(x + .5 - ex_ - ew / 2, y + .5 - ey_ - ew / 2) / ew; bins = np.linspace(0, .5, 26); L = np.zeros((25, 3)); w = np.zeros(25)
    for q in ("eye.L", "eye.R"):                             # 눈알은 좌우가 한 그림을 쓴다. 가운데에서의 거리마다 하나의 값
        s, c = S[q]; k = np.digitize(d, bins) - 1; on = c > .02
        for b in range(25):
            i = on & (k == b)
            if i.sum() > 3: L[b] += np.median((s / np.maximum(c, 1e-6)[..., None])[i], 0) * i.sum(); w[b] += i.sum()
    have = w > 0; mids = (bins[1:] + bins[:-1]) / 2; prof = np.stack([np.interp(mids, mids[have], nd.gaussian_filter1d(L[have, i] / w[have], .8, mode="nearest")) for i in range(3)], 1) if have.any() else L; print("눈알의 거리마다 곱할 값(초록)", (2 ** prof[:, 1]).round(2).tolist())
    z = o.get("eye", {}); edge, lim, tint = z.get("edge", .252), z.get("limit", .5), z.get("tint", .08); was = old.get("eye", np.zeros((25, 3))); new = np.zeros((25, 3))      # 거리마다 따로 맞추면 눈동자 둘레에 푸른 고리가 생겨 눈동자가 커 보인다. 홍채와 흰자의 두 값만 쓴다
    for on in ((mids > .09) & (mids < edge - .02), (mids > edge + .03) & (mids < edge + .17)):
        q = np.average(prof[on], axis=0, weights=w[on] + 1e-6) * o["step"] + np.median(was[on], 0); e = q.mean(); new[(mids < edge) == (mids[on][0] < edge)] = np.clip(e, -lim, lim) + np.clip(q - e, -tint, tint)
    new[mids < .084] = np.minimum(new[mids < .084], 0); new = was if z.get("hold") else new; out["eye"] = new; print("눈동자와 흰자에 쌓인 배율", (2 ** new[[5, -1]]).round(2).tolist()); os.makedirs(os.path.dirname(os.path.abspath(gpath)), exist_ok=True); np.savez_compressed(gpath, **{k: np.round(v * STEP).astype("i1") for k, v in out.items()}, **curve); print("저장", gpath, os.path.getsize(gpath) // 1024, "KB")


if __name__ == "__main__":
    main()
