#!/usr/bin/env python3
"""옷 입은 그림의 색을 드레스와 신발에 옮긴다. 옷의 텍스처 한 장(색, 거칠기와 금속, 법선)을 만든다.

실행: python3 pipeline/people/cloth_texture.py <설정.json> <출력 폴더>      (cloth.py, hair.py 다음)

texture.py와 같은 방법으로 앞, 왼쪽, 오른쪽(왼쪽을 뒤집은 것), 뒤의 그림에서 읽는다. 다른 점은 셋이다.
1. 그림의 원근을 넣는다. 카메라에 가까운 아랫단은 그림에서 더 낮게 보이므로, 그 자리에서 읽어야 한다.
2. 천의 색이 아닌 화소(머리카락, 브로치, 끈, 배경)는 색으로 걸러 내고 둘레의 천으로 메운다.
3. 윗단의 남색 띠와 아랫단의 바느질 선은 그림에서 읽은 색으로 다시 그려 선을 또렷하게 한다.
"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import raster as R  # noqa: E402
import texture as TX  # noqa: E402
from texture import DIR, H, W, lin, pushpull, srgb  # noqa: E402


class Views(TX.Views):
    def __init__(self, cfg, V, T):
        self.cam = cfg["cloth"]["camera"]
        c = {"height": cfg["height"], "images": cfg["cloth"]["images"]}
        super().__init__(c, V[:3], np.array([[0, 1, 2]]))
        for v in DIR:
            Q = R.project(self.persp(V, v), v, W, H, self.h)
            self.z[v] = R.raster(Q, T, W, H)[2]

    def persp(self, P, v):
        d = P @ np.array(DIR[v], float)                      # 카메라 쪽으로 나온 거리
        f = self.cam["distance"] / (self.cam["distance"] - d)
        q = P * f[:, None]
        q[:, 2] = self.cam["height"] + (P[:, 2] - self.cam["height"]) * f
        ax = 1 if v in ("front", "back") else 0
        q[:, ax] = P[:, ax]                                  # 깊이는 그대로 둔다
        return q

    def read(self, P, N, v, **k):
        return self.sample(self.persp(P, v), N, v, **k)


def hsv_like(c):
    s = srgb(c)
    mx, mn = s.max(-1), s.min(-1)
    return s, (mx - mn) / (mx + 1e-6), mx


def is_red(c):
    s, sat, mx = hsv_like(c)
    return (s[..., 0] / (s[..., 1] + 1e-6) > 1.75) & (s[..., 1] / (s[..., 2] + 1e-6) < 1.6) & (mx > 0.18) & (mx < 0.70)


def is_grey(c):
    s, sat, mx = hsv_like(c)
    return (sat < 0.27) & (sat > 0.05) & (mx > 0.22) & (mx < 0.78) & (s[..., 0] >= s[..., 2] - 0.01)


def main():
    cfg = json.load(open(sys.argv[1])); out = sys.argv[2]
    A = cfg["atlas"]["cloth"]
    tw, thh = A["size"]
    C = dict(np.load(os.path.join(out, "cloth.npz")))
    hz = np.load(os.path.join(out, "hair.npz"))
    names = ["shift", "cuffs", "dress", "under", "strap_l", "strap_r", "brooch_l", "brooch_r", "shoe_l", "shoe_r"]
    vs, ts, n = [], [], 0
    for k in names:
        vs.append(C[k + ".v"]); ts.append(C[k + ".t"] + n); n += len(vs[-1])
    vs.append(hz["fall.v"]); ts.append(hz["fall.t"] + n)
    views = Views(cfg, np.concatenate(vs), np.concatenate(ts))
    img = np.zeros((thh, tw, 3)); done = np.zeros((thh, tw), bool)
    rough = np.full((thh, tw), 0.92); metal = np.zeros((thh, tw)); bump = np.zeros((thh, tw))
    UV = {}
    rng = np.random.default_rng(3)

    def bake(uv, P, N, T, box, ok, use=("front", "left", "right", "back"), sigma=12, tol=0.02, ref="front", edge=4):
        x, y, w, h = box
        m, p, nn, tid = TX.surface(uv, P, N, T, w, h)
        C_, Wt = {}, {}
        for v in use:
            c, k = views.read(p[m], nn[m], v, warp=None, tol=tol, edge=edge)
            a = np.zeros((h, w, 3)); b = np.zeros((h, w)); a[m] = c; b[m] = k
            good = ok(a)
            good = nd.binary_erosion(nd.binary_opening(good, iterations=1) | ~m, iterations=4)
            C_[v], Wt[v] = a, b * good
        o, cov, _ = TX.blend(m, C_, Wt, sigma=sigma, ref=ref, lim=2.6)
        o = pushpull(o, np.where(m, cov, 0))
        # 그림의 경계에서 들어온 밝은 점과 줄을 지운다
        l = np.log(np.maximum(o @ [0.3, 0.59, 0.11], 1e-3)); md = nd.median_filter(l, 15)
        bad = nd.binary_dilation(np.abs(l - md) > 0.38, iterations=2)
        o = pushpull(o, (~bad).astype(float))
        # 메운 곳은 매끈하므로, 잘 읽힌 곳의 천의 결을 이어 붙인다
        l = np.log(np.maximum(o @ [0.3, 0.59, 0.11], 1e-3)); hi = l - nd.gaussian_filter(l, 5)
        good = nd.minimum_filter((cov > 0.9) & m, 41)
        if good.any():
            r_, c_ = np.unravel_index(np.argmax(nd.distance_transform_edt(np.pad(good, 1))[1:-1, 1:-1]), good.shape)
            q = 30 + int(min(nd.distance_transform_edt(np.pad(good, 1))[1:-1, 1:-1].max(), 40))
            pt = hi[max(r_ - q, 0):r_ + q, max(c_ - q, 0):c_ + q]
            pt = np.concatenate([pt, pt[::-1]]); pt = np.concatenate([pt, pt[:, ::-1]], 1)
            tile = np.tile(pt, (h // pt.shape[0] + 1, w // pt.shape[1] + 1))[:h, :w]
            o = o * np.exp(tile * (1 - np.clip(nd.gaussian_filter(np.where(m, cov, 0), 3), 0, 1)))[..., None]
        return m, p, nn, o, cov

    def put(box, m, o):
        x, y, w, h = box
        # 섬의 바깥도 채워서 밉맵에 배경이 번지지 않게 한다
        o = pushpull(o, m.astype(float)) if not m.all() else o
        img[y:y + h, x:x + w] = o; done[y:y + h, x:x + w] = True

    def island(name, box, uv01):
        x, y, w, h = box
        UV[name + ".uv"] = (uv01 * [w - 2, h - 2] + [x + 1, y + 1]) / [tw, thh]

    # ---- 겉 드레스
    for name, okf in (("dress", is_red), ("under", is_grey)):
        v, t, uv = C[name + ".v"], C[name + ".t"], C[name + ".uv"]
        N = weld_normals(v, t)
        box = A[name]
        m, p, nn, o, cov = bake(uv, v, N, t, box, okf)
        print("%s: 그림에서 읽은 비율 %.2f" % (name, (cov[m] > 0.5).mean()))
        h, w = m.shape
        l = o @ [0.3, 0.59, 0.11]
        o = o * (np.median(l) / np.maximum(nd.gaussian_filter(l, (90, 60), mode=("nearest", "wrap")), 1e-4))[..., None] ** 0.55   # 넓은 그늘은 게임의 빛이 넣는다
        if name == "dress":
            D = cfg["cloth"]["dress"]; tz = np.array(D["top"], float)
            a = np.abs(np.degrees(np.arctan2(p[..., 0], -(p[..., 1] + 0.01))))
            d = np.interp(a, tz[:, 0], tz[:, 1]) - p[..., 2]  # 윗단에서 내려온 길이
            B = D["band"]
            navy = lin(np.array(B["color"]) / 255.)
            noise = nd.gaussian_filter(rng.standard_normal((h, w)), 0.8) * 0.18 + nd.gaussian_filter(rng.standard_normal((h, w)), (1.2, 14)) * 0.5
            k = np.clip((d - B["from"]) / 0.0012 + 0.5, 0, 1) * np.clip((B["to"] - d) / 0.0012 + 0.5, 0, 1)
            o = o * (1 - k[..., None]) + navy * (1 + 0.5 * noise)[..., None] * k[..., None]
            e = np.exp(-((d - B["to"] - 0.0012) / 0.0014) ** 2) + np.exp(-((d - B["from"] + 0.0008) / 0.0012) ** 2)
            o = o * (1 - 0.35 * np.clip(e, 0, 1))[..., None]
            bump[box[1]:box[1] + h, box[0]:box[0] + w] += k * 0.6
            band = k > 0.4
        o = weave(o, rng, 0.05 if name == "dress" else 0.09)
        z0 = v[:, 2].min()
        st = np.exp(-((p[..., 2] - z0 - 0.021) / 0.0011) ** 2)
        o = o * (1 - 0.22 * st)[..., None] * (1 - 0.30 * np.exp(-((p[..., 2] - z0) / 0.0025) ** 2))[..., None]
        put(box, m, o); island(name, box, uv)
    # ---- 속 드레스의 윗부분: 앞판, 뒤판, 소매
    v, t = C["shift.v"], C["shift.t"]
    N = R.vnormals(v, t)
    cen, fn = v[t].mean(1), N[t].mean(1)
    sx = cfg["cloth"]["shift"]["seam"]
    kind = np.where(np.abs(cen[:, 0]) > sx, 2, np.where(cen[:, 1] < np.interp(cen[:, 2], *cfg["cloth"]["shift"]["split"]), 0, 1))
    uv = np.zeros((len(t), 3, 2))
    zb, zt, xm = cfg["cloth"]["shift"]["bottom"], 1.43, sx + 0.03
    q = v[t]
    uv[kind == 0] = np.stack([q[..., 0] / (2 * xm) + 0.5, (zt - q[..., 2]) / (zt - zb)], -1)[kind == 0]
    uv[kind == 1] = np.stack([0.5 - q[..., 0] / (2 * xm), (zt - q[..., 2]) / (zt - zb)], -1)[kind == 1]
    # 소매: 팔의 축을 도는 각도. 이음매는 아래쪽
    cu = cfg["cloth"]["shift"]["cuff"]
    ax = np.abs(v[:, 0]); bins = np.linspace(sx - 0.02, cu, 16)
    cy, cz = [], []
    for b in bins:
        e = np.abs(ax - b) < 0.02
        cy.append((v[e, 1].max() + v[e, 1].min()) / 2); cz.append((v[e, 2].max() + v[e, 2].min()) / 2 if b > 0.2 else np.nan)
    cz = np.array(cz); cz[np.isnan(cz)] = cz[~np.isnan(cz)][0] + 0.01
    a = np.arctan2(v[:, 1] - np.interp(ax, bins, cy), -(v[:, 2] - np.interp(ax, bins, cz)))     # 아래 0에서 뒤로
    at = a[t]
    ref_ = np.where(np.sin(at).sum(1) + 0 * at[:, 0] >= 0, 1, -1)
    at = np.where((at < 0) & (ref_[:, None] > 0) & (at > -np.pi / 2), at, at)
    at = np.mod(at, 2 * np.pi)
    wide = np.ptp(at, axis=1) > np.pi
    at[wide] = np.where(at[wide] > np.pi, at[wide] - 2 * np.pi, at[wide])
    lo = at.mean(1) < 0
    at[lo] += 2 * np.pi
    s2 = np.stack([(ax[t] - (sx - 0.03)) / (cu - sx + 0.03), at / (2 * np.pi) * 0.9 + 0.05], -1)
    uv[kind == 2] = s2[kind == 2]
    for k, box, use in ((0, A["yoke_front"], ("front", "left", "right")), (1, A["yoke_back"], ("back", "left", "right")), (2, A["sleeve"], ("front", "back"))):
        sel = (kind == k) & ((cen[:, 0] < 0) if k == 2 else True)
        tt = t[sel]
        m, p, nn, o, cov = bake(np.clip(uv[sel], 0, 1), v, N, tt, box, is_grey, use=use, ref=use[0], tol=0.03 if k == 2 else 0.02)
        print("속 드레스 %d: 그림에서 읽은 비율 %.2f" % (k, (cov[m] > 0.5).mean()))
        l = o @ [0.3, 0.59, 0.11]
        o = o * (np.median(l[m]) / np.maximum(nd.gaussian_filter(l, 60), 1e-4))[..., None] ** 0.6
        put(box, m, weave(o, rng, 0.09))
        u = np.zeros((len(t), 3, 2)); s = kind == k
        x, y, w, h = box
        u[s] = (np.clip(uv[s], 0, 1) * [w - 2, h - 2] + [x + 1, y + 1]) / [tw, thh]
        UV["shift.uv"] = UV.get("shift.uv", 0) + u
    # 앞판, 뒤판, 소매, 속치마의 밝기를 맞춘다
    ref = np.median(img[slice_(A["yoke_front"])].reshape(-1, 3), 0)
    for k in ("yoke_back", "sleeve", "under"):
        q = img[slice_(A[k])]
        g = ref / np.median(q[int(q.shape[0] * (0.55 if k == "under" else 0)):].reshape(-1, 3), 0)
        print("밝기 맞추기", k, g.round(2)); img[slice_(A[k])] *= g ** 0.8
    # 그림의 앞모습에서 읽은 천의 색에 맞춘다
    fr = views.img["front"]; T_ = cfg["cloth"]["tone"]
    for k, names_ in (("red", ("dress",)), ("grey", ("yoke_front", "yoke_back", "sleeve", "under"))):
        x0, y0, x1, y1 = T_[k]["box"]
        want = np.median(fr[y0:y1, x0:x1].reshape(-1, 3), 0) * T_[k]["gain"]
        for q in names_:
            b = A[q]; a_ = img[slice_(b)]
            a_ = a_[int(a_.shape[0] * (0.5 if q == "under" else 0.2)):]
            g = want / np.median(a_.reshape(-1, 3), 0)
            keep = img[slice_(b)].copy(); img[slice_(b)] *= g
            if q == "dress":                                  # 남색 띠는 정한 색 그대로
                img[slice_(b)] = np.where(band[..., None], keep, img[slice_(b)])
            print("천의 색", q, g.round(2))
    # ---- 어깨끈: 드레스의 천
    x, y, w, h = A["strap"]
    src = img[slice_(A["dress"])]
    patch = src[int(src.shape[0] * 0.30):int(src.shape[0] * 0.30) + h, src.shape[1] // 2 - w // 2:src.shape[1] // 2 - w // 2 + w].copy()
    e = np.abs(np.linspace(-1, 1, w))
    patch *= (1 - 0.35 * np.clip((e - 0.86) / 0.14, 0, 1))[None, :, None] * (1 - 0.12 * np.exp(-((e - 0.74) / 0.05) ** 2))[None, :, None]
    img[y:y + h, x:x + w] = patch; done[y:y + h, x:x + w] = True
    for s in "lr":
        island("strap_" + s, A["strap"], C["strap_%s.uv" % s])
    x, y, w, h = A["dark"]
    img[y:y + h, x:x + w] = np.median(img[slice_(A["sleeve"])].reshape(-1, 3), 0) * 0.35
    UV["cuffs.uv"] = np.tile(np.array([x + w / 2, y + h / 2]) / [tw, thh], (len(C["cuffs.t"]), 3, 1))
    # ---- 브로치: 앞모습에서 그대로 읽는다
    b = C["brooch_l.v"]; bt, buv = C["brooch_l.t"], C["brooch_l.uv"]
    box = A["brooch"]
    x, y, w, h = box
    m, p, nn, tid = TX.surface(buv, b, R.vnormals(b, bt), bt, w, h)
    q = views.persp(p[m], "front")
    B = cfg["cloth"]["brooch"]["image"]
    xy = np.stack([B["center"][0] + (p[m][:, 0] - p[m][:, 0].mean()) / np.ptp(p[m][:, 0]) * B["size"][0],
                   B["center"][1] - (p[m][:, 2] - (p[m][:, 2].max() + p[m][:, 2].min()) / 2) / np.ptp(p[m][:, 2]) * B["size"][1]], 1)
    o = np.zeros((h, w, 3)); fr = views.img["front"]
    o[m] = np.stack([nd.map_coordinates(fr[..., i], [xy[:, 1], xy[:, 0]], order=3) for i in range(3)], 1)
    o = pushpull(np.clip(o, 0, 1), nd.binary_erosion(m, iterations=2).astype(float))
    l = o @ [0.3, 0.59, 0.11]
    bump[slice_(box)] += nd.gaussian_filter(l / l.mean(), 1.0) * 2.2
    o = o * (np.median(l[m]) / np.maximum(nd.gaussian_filter(l, 30), 1e-4))[..., None] ** 0.5 * 1.25
    img[slice_(box)] = np.clip(o, 0, 1); metal[slice_(box)] = 0.85; rough[slice_(box)] = 0.42
    island("brooch_l", box, buv); island("brooch_r", box, C["brooch_r.uv"])
    # ---- 신발: 바깥쪽과 안쪽
    v, t = C["shoe_l.v"], C["shoe_l.t"]
    N = R.vnormals(v, t)
    yy = np.linspace(v[:, 1].min(), v[:, 1].max(), 24)
    xm_ = np.array([np.median([v[np.abs(v[:, 1] - a) < 0.012, 0].min(), v[np.abs(v[:, 1] - a) < 0.012, 0].max()]) for a in yy])
    xm_ = nd.gaussian_filter1d(xm_, 2)
    q = v[t]; cen = q.mean(1); sole = N[t].mean(1)[:, 2] < -0.75
    side = cen[:, 0] > np.interp(cen[:, 1], yy, xm_)
    dx = np.abs(q[..., 0] - np.interp(q[..., 1], yy, xm_))
    b = q[..., 2] - 0.75 * dx
    lo, hi = b.min(), b.max()
    u01 = np.stack([(q[..., 1] - yy[0]) / (yy[-1] - yy[0]), (hi - b) / (hi - lo)], -1)
    UVs = np.zeros((len(t), 3, 2))
    leather = lin(np.array(cfg["cloth"]["shoe"]["color"]) / 255.)
    for k, name in ((True, "shoe_out"), (False, "shoe_in")):
        sel = (side == k) & ~sole
        box = A[name]
        x, y, w, h = box
        m, p, nn, tid = TX.surface(u01[sel], v, N, t[sel], w, h)
        g = lambda s1, s2=None: (lambda a: a / a.std())(nd.gaussian_filter(rng.standard_normal((h, w)), (s1, s2 or s1)))
        mot = 1 + 0.08 * g(16) + 0.04 * g(4) + 0.05 * g(0.8)
        # 발등이 접히는 곳의 잔주름과, 발끝과 뒤꿈치가 닳아 밝은 곳, 바닥 가까이의 흙때
        fy = (p[..., 1] - yy[0]) / (yy[-1] - yy[0])
        crease = np.clip(g(1.2, 9) - 0.6, 0, 2) * np.exp(-((fy - 0.36) / 0.07) ** 2) * np.clip((p[..., 2] - 0.02) / 0.02, 0, 1)
        o = leather * mot[..., None] * (1 - 0.12 * crease)[..., None] * (0.72 + 0.4 * np.clip(p[..., 2] / 0.06, 0, 1) * np.clip(1.15 - 0.5 * np.clip((p[..., 2] - 0.08) / 0.06, 0, 1), 0, 1))[..., None]
        wear = np.exp(-((fy - 0.10) / 0.10) ** 2) * 0.35 + np.exp(-((fy - 0.97) / 0.05) ** 2) * 0.2
        o = o * (1 + wear * np.clip(0.7 + 0.4 * g(5), 0, 1.6))[..., None]
        # 밑창과 갑피를 잇는 솔기: 바닥에서 11 mm 위의 골과, 그 아래의 도톰하고 어두운 밑창의 옆면
        seam = np.exp(-((p[..., 2] - 0.011) / 0.0013) ** 2) * (0.7 + 0.3 * np.sign(np.sin(p[..., 1] / 0.0021)))
        o = o * (1 - 0.62 * seam - 0.34 * np.clip((0.0105 - p[..., 2]) / 0.001, 0, 1))[..., None]
        dirt = np.exp(-np.maximum(p[..., 2] - 0.008, 0) / 0.012) * np.clip(0.6 + 0.35 * g(7), 0, 1)
        o = o * (1 - 0.5 * dirt[..., None]) + lin(np.array([112, 96, 78]) / 255.) * 0.5 * dirt[..., None]
        welt = np.exp(-((p[..., 2] - 0.0085) / 0.0014) ** 2)
        seam = np.exp(-((np.abs(p[..., 0] - np.interp(p[..., 1], yy, xm_))) / 0.0012) ** 2) * (nn[..., 1] < 0.4) * (fy > 0.33)
        o = o * (1 - 0.5 * np.clip(welt + seam * 0.8, 0, 1) * m)[..., None]
        bump[slice_(box)] -= np.clip(welt + seam + 0.35 * crease, 0, 1.4) * m * 2.0
        put(box, m, o); rough[slice_(box)] = 0.72
        UVs[sel] = (u01[sel] * [w - 2, h - 2] + [x + 1, y + 1]) / [tw, thh]
    x, y, w, h = A["sole"]
    img[y:y + h, x:x + w] = leather * 0.45; rough[y:y + h, x:x + w] = 0.9
    UVs[sole] = np.array([x + w / 2, y + h / 2]) / [tw, thh]
    UV["shoe_l.uv"] = UVs
    UV["shoe_r.uv"] = UVs[:, [0, 1, 2]].copy()
    # 오른쪽 신발은 삼각형의 감긴 방향을 뒤집었으므로 모서리의 차례도 뒤집는다
    UV["shoe_r.uv"] = UVs[:, ::-1].copy()
    # ---- 법선: 그림의 잔주름의 밝기를 얕은 높이로 읽는다
    l = np.log(np.maximum(img @ [0.3, 0.59, 0.11], 1e-3))
    hh = (nd.gaussian_filter(l, 1.5) - nd.gaussian_filter(l, 16)) * 5.0 + nd.gaussian_filter(rng.standard_normal(l.shape), 0.7) * 0.10
    hh = np.clip(hh, -2.5, 2.5) + bump
    gy, gx = np.gradient(nd.gaussian_filter(hh, 0.7))
    nx, ny = -gx * A["bump"], gy * A["bump"]
    nz = np.ones_like(nx); k = np.sqrt(nx ** 2 + ny ** 2 + 1)
    nm = np.stack([nx / k, ny / k, nz / k], -1) * 0.5 + 0.5
    Image.fromarray((srgb(img) * 255 + 0.5).astype("u1")).save(os.path.join(out, "cloth.png"))
    Image.fromarray((np.stack([np.ones_like(rough), rough, metal], -1) * 255 + 0.5).astype("u1")).save(os.path.join(out, "cloth-orm.png"))
    Image.fromarray((np.clip(nm, 0, 1) * 255 + 0.5).astype("u1")).save(os.path.join(out, "cloth-n.png"))
    np.savez(os.path.join(out, "cloth-tex.npz"), **UV)


def weave(o, rng, k):
    """가로와 세로의 실이 고르지 않은 평직의 결."""
    h, w = o.shape[:2]
    f = lambda a, b: (lambda q: q / q.std())(nd.gaussian_filter(rng.standard_normal((h, w)), (a, b)))
    g = 0.5 * f(0.6, 9) + 0.5 * f(9, 0.6) + 0.35 * f(0.5, 0.5) + 0.3 * f(1.2, 30) + 0.3 * f(30, 1.2)
    return o * np.exp(k * g / g.std())[..., None]


def slice_(b):
    return np.s_[b[1]:b[1] + b[3], b[0]:b[0] + b[2]]


def weld_normals(v, t):
    """이음매에서 겹친 정점의 법선을 같게 한다."""
    N = R.vnormals(v, t)
    u, i = np.unique(v.round(5), axis=0, return_inverse=True)
    i = i.ravel()
    S = np.zeros((len(u), 3)); np.add.at(S, i, N)
    S /= np.linalg.norm(S, axis=1)[:, None] + 1e-12
    return S[i]


if __name__ == "__main__":
    main()
