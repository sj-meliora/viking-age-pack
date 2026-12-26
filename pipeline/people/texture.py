#!/usr/bin/env python3
"""입력 그림의 색을 몸과 머리카락에 옮긴다. 살과 머리카락의 텍스처를 한 장씩 만든다.

실행: python3 pipeline/people/texture.py <설정.json> <출력 폴더>      (fit.py, hair.py 다음)

방법
1. 겉으로 보이는 곳(머리와 목, 손, 눈알)만 새 무늬 좌표에 모아 1024 × 1024에 담는다. 옷에 가리는 몸은 담지 않는다.
2. 텍스처의 화소마다 겉면의 자리와 법선을 구해, 앞, 왼쪽, 오른쪽(왼쪽 그림을 뒤집은 것), 뒤의 그림에서 색을 읽는다.
   가려지지 않고, 그 그림을 정면으로 볼수록 무겁게 섞는다. 그림 사이의 밝기 차이는 겹치는 곳에서 맞춘다.
   흐린 색은 넓게, 잔무늬는 좁게 섞어서 이음매와 겹친 무늬를 함께 없앤다.
3. 앞모습은 특징점 478개로, 옆모습은 손으로 읽은 특징점으로 그림을 조금 휘어 모양과 맞춘다.
4. 어느 그림에도 보이지 않는 곳은 둘레의 색으로 메운다. 눈동자, 손, 땋은 머리는 그림에서 읽은 색으로 그린다.

결과: skin.png, hair.png(투명도 포함), tex.npz (텍스처를 입힐 면과 무늬 좌표)
"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import carve  # noqa: E402
import conf  # noqa: E402
import occlude  # noqa: E402
import pose  # noqa: E402
import raster as R  # noqa: E402

W, H = 2304, 1728
# 뜬 눈의 테두리를 도는 특징점의 번호: 인물의 오른눈, 왼눈
EYES = ([33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7],
        [362, 398, 384, 385, 386, 387, 388, 466, 263, 249, 390, 373, 374, 380, 381, 382])
DIR = {"front": (0, -1, 0), "left": (1, 0, 0), "right": (-1, 0, 0), "back": (0, 1, 0)}


def lin(a):
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)


def pushpull(img, w):
    """무게 w가 0인 곳을 둘레의 색으로 메운다."""
    lev = [(img * w[..., None], w)]
    while min(lev[-1][1].shape) > 2:
        c, k = lev[-1]
        h, l = c.shape[0] // 2 * 2, c.shape[1] // 2 * 2
        c2 = c[:h, :l].reshape(h // 2, 2, l // 2, 2, 3).sum((1, 3)); k2 = k[:h, :l].reshape(h // 2, 2, l // 2, 2).sum((1, 3))
        s = np.maximum(k2, 1)
        lev.append((c2 / s[..., None], k2 / s))
    out = lev[-1][0] / np.maximum(lev[-1][1], 1e-6)[..., None]
    for c, k in lev[-2::-1]:
        up = nd.zoom(out, (c.shape[0] / out.shape[0], c.shape[1] / out.shape[1], 1), order=1)
        a = np.clip(k, 0, 1)[..., None]
        out = up * (1 - a) + c / np.maximum(k, 1e-6)[..., None] * a
    return out


class Views:
    """입력 그림 세 장(오른쪽은 왼쪽을 뒤집은 것)과, 모델이 가려지는지 보는 깊이."""
    def __init__(self, cfg, occ_v, occ_t, face=None):
        self.h = cfg["height"]
        self.img, self.fg, self.z = {}, {}, {}
        for v in ("front", "left", "back"):
            a = np.asarray(Image.open(os.path.join(ROOT, cfg["images"][v])).convert("RGB"), np.float32) / 255
            self.img[v] = lin(a)
            bg = (a.min(2) > 0.86) & (np.ptp(a, axis=2) < 0.07)
            lab, _ = nd.label(bg)
            keep = np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])
            self.fg[v] = nd.distance_transform_edt(~np.isin(lab, keep[keep > 0]))
        # 얼굴만 크게 그린 그림. 전신 그림의 화소를 이 그림의 화소로 옮기는 식(to)으로 겹친다
        self.close = {}
        for v, f in cfg.get("close", {}).items():
            a = lin(np.asarray(Image.open(os.path.join(ROOT, f)).convert("RGB"), np.float32) / 255)
            for x0, y0, x1, y1 in cfg.get("close_heal", {}).get(v, []):      # 살 위에 늘어진 가는 머리카락: 둘레보다 어두운 가는 줄만 메운다
                b = a[y0:y1, x0:x1]; g = b @ [0.2126, 0.7152, 0.0722]
                lo = nd.gaussian_filter(nd.grey_closing(g, (1, 25)), 3)
                w = np.clip((lo - g) / lo / 0.05, 0, 1); w = nd.gaussian_filter(nd.maximum_filter(w, 3), 1.5)
                far = np.minimum.reduce(np.meshgrid(*[np.minimum(np.arange(n), n - 1 - np.arange(n)) for n in b.shape[:2]], indexing="ij"))
                w = (w * np.clip(far / 25, 0, 1))[..., None]; ok = 1 - w + 1e-3
                fill = nd.gaussian_filter(b * ok, (9, 9, 0)) / nd.gaussian_filter(ok, (9, 9, 0))
                a[y0:y1, x0:x1] = b * (1 - w) + fill * w
            self.sharp = getattr(self, "sharp", {}); self.sharp[v] = a
            a = nd.gaussian_filter(a, (0.8, 0.8, 0))             # 텍스처의 화소가 그림의 화소보다 두 배쯤 크다. 고르지 않고 읽으면 눈썹이 점으로 흩어진다
            self.close[v] = (a, np.array(face["close_" + v]["to"], float), None)
        if "left" in self.close:                                 # 오른쪽은 뒤집은 왼쪽
            a, M, _ = self.close["left"]
            self.close["right"] = (a[:, ::-1], np.array([[M[0, 0], -M[0, 1], a.shape[1] - 1 - M[0, 0] * (W - 1) - M[0, 2]], [-M[1, 0], M[1, 1], M[1, 2] + M[1, 0] * (W - 1)]]), None)
        self.holes = None
        if "front" in self.close:
            from matplotlib.path import Path
            L = np.array(face["close_front"]["points"], float)[:, :2]
            h, w = self.close["front"][0].shape[:2]; self.holes = np.zeros((h, w), bool)
            for ids in EYES:
                q = L[ids]; x0, y0 = (q.min(0) - 6).astype(int); x1, y1 = (q.max(0) + 6).astype(int)
                y, x = np.mgrid[y0:y1, x0:x1]
                k = Path(q).contains_points(np.stack([x.ravel(), y.ravel()], 1)).reshape(x.shape)
                self.holes[y0:y1, x0:x1] |= nd.binary_dilation(k, iterations=2)
        self.img["right"], self.fg["right"] = self.img["left"][:, ::-1], self.fg["left"][:, ::-1]
        for v in DIR:
            self.z[v] = R.raster(R.project(occ_v, v, W, H, self.h), occ_t, W, H)[2]

    def sample(self, P, N, v, warp=None, tol=0.006, edge=3.0):
        """점의 색과 무게. 무게는 얼마나 정면인가 × 보이는가 × 그림의 배경에서 떨어졌는가."""
        q = R.project(P, v, W, H, self.h)
        x, y = q[:, 0], q[:, 1]
        z = nd.maximum_filter(np.where(np.isfinite(self.z[v]), self.z[v], -9), 3)
        zz = nd.map_coordinates(z, [y, x], order=0)
        vis = q[:, 2] < zz + tol
        if warp is not None:
            dx, dy = warp(P)
            x, y = x + dx, y + dy
        c = np.stack([nd.map_coordinates(self.img[v][..., k], [y, x], order=1) for k in range(3)], 1)
        f = nd.map_coordinates(self.fg[v], [y, x], order=1)
        if v in self.close:                                      # 큰 그림에 담긴 곳은 거기에서 읽는다
            a, M, cw = self.close[v]
            x, y = q[:, 0], q[:, 1]
            if cw is not None or warp is not None:               # 옆모습은 전신 그림과 겹치므로 같은 휨을 쓴다
                dx, dy = (cw or warp)(P)
                x, y = x + dx, y + dy
            u = np.stack([x, y, np.ones(len(x))], 1) @ M.T
            w, h = a.shape[1], a.shape[0]
            k = np.clip(np.minimum.reduce([u[:, 0], u[:, 1], w - 1 - u[:, 0], h * 0.92 - u[:, 1]]) / 60, 0, 1)[:, None]
            c2 = np.stack([nd.map_coordinates(a[..., i], [u[:, 1], u[:, 0]], order=1, mode="nearest") for i in range(3)], 1)
            c = c * (1 - k) + c2 * k
            if v == "front" and self.holes is not None:          # 눈꺼풀의 가장자리에 눈동자와 흰자의 색이 묻지 않게 한다
                f = np.where(nd.map_coordinates(self.holes, [u[:, 1], u[:, 0]], order=0, mode="constant"), 0, f)
        face = np.clip(N @ np.array(DIR[v], float), 0, 1)
        return c, face * vis * np.clip((f - edge) / 4, 0, 1)


def warp_from(model, target, s, sigma):
    """모델의 특징점(화면 m)을 그림의 자리(m)로 옮기는 부드러운 이동. 특징점에서 멀면 0."""
    d = target - model
    rbf = RBFInterpolator(model, d, kernel="thin_plate_spline", smoothing=1e-4, neighbors=60)
    tree = cKDTree(model)
    # 1 mm 격자에서 한 번만 풀고 나머지는 사이를 잇는다. 화소마다 풀면 메모리를 수 GB 쓴다
    lo = model.min(0) - 4 * sigma; n = np.ceil((model.max(0) + 4 * sigma - lo) / 1e-3).astype(int) + 1
    g = np.stack(np.meshgrid(*[lo[i] + 1e-3 * np.arange(n[i]) for i in (0, 1)], indexing="ij"), -1).reshape(-1, 2)
    k = np.exp(-(np.maximum(tree.query(g)[0] - sigma, 0) / sigma) ** 2)
    G = np.zeros((len(g), 2)); m = k > 1e-3; G[m] = rbf(g[m]) * k[m][:, None]; G = G.reshape(*n, 2)

    def f(uv):
        q = ((uv - lo) / 1e-3).T
        return tuple(nd.map_coordinates(G[..., i], q, order=1, mode="constant") * a for i, a in ((0, s), (1, -s)))
    return f


def surface(uv_t, P, N, T, w, h):
    """무늬 좌표 위에 메시를 그려 화소마다 겉면의 자리와 법선을 구한다. uv_t: 삼각형 모서리마다의 좌표(위에서 아래로)."""
    Q = np.concatenate([uv_t.reshape(-1, 2) * [w, h] - 0.5, np.zeros((len(T) * 3, 1))], 1)
    tid, bc, _ = R.raster(Q, np.arange(len(T) * 3).reshape(-1, 3), w, h)
    m = tid >= 0
    p = np.zeros((h, w, 3)); n = np.zeros((h, w, 3))
    p[m] = (P[T[tid[m]]] * bc[m][..., None]).sum(1)
    n[m] = (N[T[tid[m]]] * bc[m][..., None]).sum(1)
    n[m] /= np.linalg.norm(n[m], axis=1)[:, None] + 1e-9
    return m, p, n, tid


def blend(m, C, Wt, sigma=12, ref="front", pw=2.5, chroma=1.0, lim=1.6):
    """그림마다의 색 C[v](화소, 3)와 무게 Wt[v]를 섞는다."""
    names = [v for v in C if (Wt[v] > 0.05).sum() > 50]
    # 밝기 맞추기: 기준 그림과 겹치는 곳의 색의 비율
    done, gain = [ref], {ref: np.ones(3)}
    while len(done) < len(names):
        best = None
        for v in names:
            if v in done:
                continue
            for u in done:
                o = np.minimum(Wt[v], Wt[u])
                o = np.where(o > 0.15, o, 0)
                if best is None or o.sum() > best[0]:
                    best = (o.sum(), v, u, o)
        _, v, u, o = best
        if o.sum() > 100:
            a = (C[u] * o[..., None]).sum((0, 1)) * gain[u]; b = (C[v] * o[..., None]).sum((0, 1))
            g = np.clip(a / b, 1 / lim, lim)
            l = np.exp(np.log(g).mean())
            gain[v] = l * (g / l) ** chroma                      # 색조의 차이는 일부만 맞춘다. 다 맞추면 초록이나 붉은 기가 돈다
        else:
            gain[v] = np.ones(3)
        done.append(v)
        print("  밝기 맞추기 %s ← %s: %s (겹친 화소 %d)" % (v, u, gain[v].round(2), (o > 0).sum()))
    low = np.zeros(m.shape + (3,)); lw = np.zeros(m.shape); hi = np.zeros_like(low); hw = np.zeros(m.shape)
    for v in names:
        c = C[v] * gain[v]; w = Wt[v]
        ok = (w > 0.02).astype(float)
        k = nd.gaussian_filter(ok, sigma) + 1e-6
        lo = np.stack([nd.gaussian_filter(c[..., i] * ok, sigma) / k for i in range(3)], -1)
        a = w ** pw
        low += lo * a[..., None]; lw += a
        b = w ** (pw * 4)
        hi += np.where(ok[..., None] > 0, c - lo, 0) * b[..., None]; hw += b
    out = low / np.maximum(lw, 1e-9)[..., None] + hi / np.maximum(hw, 1e-9)[..., None]
    return np.clip(out, 0, 1), np.clip(lw / 0.004, 0, 1), gain


def strands(h, w, rng, scale=1.0):
    """세로로 흐르는 머리카락의 잔무늬 (평균 0, 표준편차 1)."""
    a = np.zeros((h, w))
    for sx, sy, k in ((0.7, 60, 1.0), (1.8, 120, 0.8), (5, 200, 0.7)):
        n = nd.gaussian_filter(rng.standard_normal((h, w)), (sy * scale, sx * scale), mode="wrap")
        a += n / n.std() * k
    return a / a.std()


def main():
    cfg = conf.load(sys.argv[1])
    out = sys.argv[2]
    fc = cfg["fit"]["face"]
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"]))
    bt = np.load(os.path.join(out, "body_t.npz"))
    V0 = bt["aim"].astype(float)                             # 얼굴의 비례를 손질하기 전의 자리. 그림과 겹치므로 색은 여기에서 읽는다
    hz = np.load(os.path.join(out, "hair.npz"))
    V = V0.copy()
    b = np.unique(tp.f[tp.group == 0])
    V[b] += hz["cap_v"][b] - bt["v"][b]
    T = tp.tris[tp.tri_group == 0]
    TU = tp.tris_uv[tp.tri_group == 0]
    parts = ["fall", "braid_l", "braid_r", "knot"]
    # 가려짐: 몸, 눈알, 머리카락을 모두 넣는다
    ov, ot, n = [V], [tp.tris[tp.tri_group <= 2]], len(V)
    for k in parts[:1]:                                      # 땋은 머리에 가린 곳은 그림에도 땋은 머리가 있으니 그대로 옮긴다
        ov.append(hz[k + ".v"]); ot.append(hz[k + ".t"] + n); n += len(ov[-1])
    face = json.load(open(os.path.join(ROOT, "pipeline", "characters", cfg["name"] + "-face.json")))
    views = Views(cfg, np.concatenate(ov), np.concatenate(ot), face)
    N = R.vnormals(V, T)

    # 그림을 조금 휘어 맞추기
    lm = np.array(face["front"], float)
    f478 = np.load(os.path.join(ROOT, "pipeline", "templates", "makehuman", "face478.npz"))
    tri, bcz = tp.of[f478["tri"]], f478["bc"]
    ok = (tri >= 0).all(1)
    pm = (V0[np.maximum(tri, 0)] * bcz[..., None]).sum(1)
    s = R.SPAN * H / cfg["height"]
    ok &= np.linalg.norm(pm[:, [0, 2]] - lm[:, :2], axis=1) < 0.006
    fw = warp_from(pm[ok][:, [0, 2]], lm[ok, :2], s, 0.02)
    if "front" in views.close:                               # 큰 그림의 특징점을 전신 그림의 자리(m)로 옮겨서 따로 휜다
        a, M, _ = views.close["front"]
        q = (np.array(face["close_front"]["points"], float)[:, :2] - M[:, 2]) @ np.linalg.inv(M[:, :2]).T
        o = R.project(np.zeros((1, 3)), "front", W, H, cfg["height"])[0]
        lc = np.stack([(q[:, 0] - o[0]) / s, (o[1] - q[:, 1]) / s], 1)
        okc = (tri >= 0).all(1) & (np.linalg.norm(pm[:, [0, 2]] - lc, axis=1) < 0.006)
        cw = warp_from(pm[okc][:, [0, 2]], lc[okc], s, 0.02)
        views.close["front"] = (a, M, lambda P: cw(P[:, [0, 2]]))
        print("큰 앞모습: 특징점 %d점, 휘는 양 중앙 %.2f mm" % (okc.sum(), np.median(np.linalg.norm(pm[okc][:, [0, 2]] - lc[okc], axis=1)) * 1e3))
    # 옆모습은 완전한 옆이 아니라 조금 앞에서 본 것이다. 얼굴의 가운데에서 먼 점일수록 뒤로 밀려 보인다
    sn = np.sin(np.radians(cfg["carve"].get("relief", {}).get("side_turn", 0.0)))
    hy = lambda P: P[:, 1] + np.abs(P[:, 0]) * sn * (P[:, 1] < 0.045)
    sd = np.array(fc["side"], float)
    k = sd[:, 0].astype(int)
    a = [np.c_[hy(pm[k]), pm[k][:, 2]]]; t = [sd[:, 1:] / 100]
    q = np.array(fc["ear"]["pairs"], float)
    e = V0[tp.of[q[:, 0].astype(int)]]; a.append(np.c_[hy(e), e[:, 2]]); t.append(q[:, 1:])
    a, t = np.concatenate(a), np.concatenate(t)
    e = np.linalg.norm(a - t, axis=1)
    print("옆모습의 특징점마다의 차이(mm):", {(int(k[i]) if i < len(k) else "귀 %d" % (i - len(k))): round(float(x) * 1e3, 1) for i, x in enumerate(e)})
    a, t = a[e < 0.007], t[e < 0.007]
    print("휘기: 앞 %d점 중앙 %.2f mm, 옆 %d점 중앙 %.2f mm 최대 %.2f mm" % (
        ok.sum(), np.median(np.linalg.norm(pm[ok][:, [0, 2]] - lm[ok, :2], axis=1)) * 1e3, len(a),
        np.median(np.linalg.norm(a - t, axis=1)) * 1e3, np.linalg.norm(a - t, axis=1).max() * 1e3))
    sw = warp_from(a, t, s, 0.02)

    def side_warp(P):
        h = hy(P); d = sw(np.c_[h, P[:, 2]])
        return d[0] + (h - P[:, 1]) * s, d[1]
    warps = {"front": lambda P: fw(P[:, [0, 2]]), "left": side_warp, "right": lambda P: (lambda d: (-d[0], d[1]))(side_warp(P)), "back": None}

    # ---- 살 ----
    A = cfg["atlas"]["skin"]
    S = A["size"]
    z_ = S / 1024                                            # 번짐과 여백의 화소 수는 1024를 기준으로 적었다
    cen = V[T].mean(1)
    isl_head = (tp.uv[TU][:, :, 0].min(1) > 0.635) & (tp.uv[TU][:, :, 1].min(1) > 0.14) & (np.abs(cen[:, 0]) < 0.3)
    isl_hand = (tp.uv[TU][:, :, 0].min(1) > 0.565) & (tp.uv[TU][:, :, 1].max(1) < 0.2) & (cen[:, 0] > 0.5)
    isl_handr = (tp.uv[TU][:, :, 0].min(1) > 0.355) & (tp.uv[TU][:, :, 0].max(1) < 0.56) & (tp.uv[TU][:, :, 1].max(1) < 0.2) & (cen[:, 0] < -0.5)
    isl_neck = (cen[:, 2] > A["neck_from"]) & (np.abs(cen[:, 0]) < 0.115) & ~isl_head & (tp.uv[TU][:, :, 1].min(1) > 0.5)
    uv = np.stack([tp.uv[TU][..., 0], 1 - tp.uv[TU][..., 1]], -1)
    def place(mask, box, flip=False):
        """섬의 테두리를 텍스처의 네모(box: x, y, 너비, 높이)에 비율을 지키며 넣는다."""
        q = uv[mask]
        lo, hi = q.reshape(-1, 2).min(0), q.reshape(-1, 2).max(0)
        k = min(box[2] / (hi[0] - lo[0]), box[3] / (hi[1] - lo[1]))
        r = (q - lo) * k + [box[0], box[1]]
        if flip:
            r[..., 0] = (hi[0] - q[..., 0]) * k + box[0]
        return r
    sel = np.concatenate([np.flatnonzero(m) for m in (isl_head, isl_neck, isl_hand, isl_handr)])
    U = np.concatenate([place(isl_head, A["head"]), place(isl_neck, A["neck"]), place(isl_hand, A["hand"]), place(isl_handr, A["hand"], flip=True)])
    kind = np.concatenate([np.full(m.sum(), i) for i, m in enumerate((isl_head, isl_neck, isl_hand, isl_handr))])
    print("살의 삼각형: 머리 %d, 목 %d, 손 %d + %d" % tuple(np.bincount(kind)))
    paint = kind < 3
    m, p, nn, tid = surface(U[paint] / S, V, N, T[sel[paint]], S, S)
    kp = np.where(m, kind[paint][np.maximum(tid, 0)], -1)
    C, Wt = {}, {}
    for v in DIR:
        q = p[m]
        if v == "back":
            # 뒷모습의 땋은 머리는 모형보다 높은 곳을 지난다. 그 자리는 바로 위의 머리카락을 되비춰 읽는다
            zb = A["back_braid"]
            q = q.copy(); q[:, 2] = np.where(q[:, 2] < zb, np.minimum(zb + (zb - q[:, 2]) * 0.8, zb + 0.03), q[:, 2])
        c, w = views.sample(q, nn[m], v, warps[v], tol=9.0 if v == "back" else 0.006)
        C[v] = np.zeros((S, S, 3)); Wt[v] = np.zeros((S, S))
        C[v][m] = c; Wt[v][m] = w
    print({v: (round(float(Wt[v][m].max()), 2), int((Wt[v] > 0.05).sum()), int(np.isnan(Wt[v]).sum())) for v in DIR}, m.sum())
    # 앞모습은 얼굴에서 가장 믿을 만하고, 옆모습은 귀와 관자놀이에서 쓴다
    Wt["front"] *= 1.25
    # 코와 눈 둘레는 앞모습만 쓴다. 옆모습에서는 코의 윤곽 너머로 배경이 비친다
    mid = np.clip((np.abs(p[..., 0]) - 0.040) / 0.018, 0, 1)
    mid = np.where((p[..., 1] < -0.035) & (p[..., 2] < 1.60), mid, 1)
    Wt["left"] *= mid; Wt["right"] *= mid
    # 목에 닿은 끈(회색)과 머리카락의 그림자는 살의 색이 아니다
    hairy = np.zeros(len(V)); hairy[b] = np.clip(hz["depth"][b] / 0.004, 0, 1)
    hmask = np.zeros((S, S)); hmask[m] = (hairy[T[sel[paint]][tid[m]]].mean(1))
    neck = m & (hmask < 0.1) & (p[..., 2] < 1.47)
    for v in DIR:
        c = srgb(C[v])
        sat = (c.max(2) - c.min(2)) / (c.max(2) + 1e-6)
        dark = c.max(2) < 0.50
        bad = neck & ((sat < 0.22) | dark)
        Wt[v][nd.binary_dilation(bad, iterations=int(4 * z_)) & neck] = 0
    # 목의 아래와 어깨 위는 앞모습만 쓴다. 옆모습에서는 머리카락의 그늘이 얼룩으로 남는다
    base = np.clip((1.425 - p[..., 2]) / 0.02, 0, 1) * (kp == 1)
    Wt["left"] *= 1 - base; Wt["right"] *= 1 - base
    hd = kp <= 1
    e0 = V[tp.of[np.array(fc["ear"]["pairs"], float)[:, 0].astype(int)]]
    ear = m & (kp == 0) & (hmask < 0.6) & (np.abs(p[..., 0]) > np.abs(e0[:, 0]).min() - 0.012) & (p[..., 1] > e0[:, 1].min() - 0.004) & (p[..., 1] < e0[:, 1].max() + 0.018) & (p[..., 2] > e0[:, 2].min() - 0.020) & (p[..., 2] < e0[:, 2].max() + 0.016)
    print("귀의 화소 %d" % ear.sum(), "x %.3f y %.3f~%.3f z %.3f~%.3f" % (np.abs(e0[:, 0]).min(), *np.sort(e0[:, 1])[[0, -1]], *np.sort(e0[:, 2])[[0, -1]]))
    for v in DIR:
        Wt[v] = np.where(hd, Wt[v], 0)
    # 살과 머리카락은 그림마다 밝기 차이가 달라서 따로 섞는다. 머리카락의 가장자리는 잔머리 사이로 배경이 비쳐서 더 안쪽만 쓴다
    q = {v: R.project(p[m], v, W, H, cfg["height"]) for v in DIR}
    Hw = {v: Wt[v].copy() for v in DIR}
    for v in DIR:
        f = np.zeros((S, S)); f[m] = nd.map_coordinates(views.fg[v], [q[v][:, 1], q[v][:, 0]], order=1)
        c = srgb(C[v]); sat = (c.max(2) - c.min(2)) / (c.max(2) + 1e-6)
        Hw[v] *= np.clip((f - 8) / 8, 0, 1) * (hmask > 0.02) * np.where((sat < 0.17) & (c.max(2) > 0.5), 0.02, 1)
        rosy = (c[..., 0] - c[..., 1]) / (c[..., 0] - c[..., 2] + 1e-6) > 0.40
        Wt[v] *= (hmask < 0.98) * np.where(neck & ~rosy, 0, 1)
        # 귀의 둘레에는 그림의 머리카락(어둡고 누렇다)과 빈 배경(희다)이 묻는다. 그 자리는 귀의 살빛으로 메운다
        lum = c.max(2); g_ = (c[..., 0] - c[..., 1]) / (c[..., 0] - c[..., 2] + 1e-6)
        Wt[v][nd.binary_dilation(ear & ((lum < 0.44) | ((g_ < 0.44) & (lum < 0.70)) | ((sat < 0.24) & (lum > 0.6))), iterations=int(4 * z_)) & ear] = 0
    print("살:")
    a, ca, _ = blend(m, C, Wt, 12 * z_)
    print("머리의 머리카락:")
    h_, ch, _ = blend(m, C, Hw, 12 * z_, chroma=0.3)
    a = pushpull(a, np.where(hd, ca, 0)); h_ = pushpull(h_, np.where(hd, ch, 0))
    # 정수리는 어느 그림에서도 보이지 않는다. 가르마에서 옆으로 흐르는 머리카락의 결을 그려 넣는다
    seen = nd.gaussian_filter(np.where(hd, np.clip(sum(Hw.values()) / 0.12, 0, 1), 0), 6 * z_)
    h_ = h_ * (1 + 0.20 * (1 - seen) * strands(S, S, np.random.default_rng(11), 0.8 * z_))[..., None].clip(0.5, 1.6)
    gold = golden(views.img["front"], cfg)
    h_ = tint(h_, gold, 0.6)                                      # 땋은 머리, 흘러내린 머리와 빛깔을 맞춘다
    k = nd.gaussian_filter(np.where(m, hmask, 0), 1.5 * z_)[..., None]
    skin = a * (1 - k) + h_ * k
    # 손: 그림에서 읽은 살의 색 위에 붉은 기와 손톱, 굴곡의 그늘을 그린다
    q = R.project(V, "front", W, H, cfg["height"])
    hv = np.unique(T[isl_hand])
    x, y = q[hv, 0], q[hv, 1]
    c = np.stack([nd.map_coordinates(views.img["front"][..., i], [y, x], order=1) for i in range(3)], 1)
    good = nd.map_coordinates(views.fg["front"], [y, x], order=1) > 5
    tone = np.median(c[good], 0)
    face_tone = np.median(skin[(kp == 0) & (hmask < 0.01) & (Wt["front"] > 0.7)], 0)
    print("살의 색(sRGB): 손 %s, 얼굴 %s" % ((srgb(tone) * 255).round(), (srgb(face_tone) * 255).round()))
    tone = tone * 0.6 + face_tone * 0.4
    hn = kp == 2
    cav = cavity(V, T, N)
    cv = np.zeros((S, S)); cv[m] = cav[T[sel[paint]][tid[m]]].mean(1)
    cv = nd.gaussian_filter(np.where(hn, cv, 0), 2 * z_)
    rng = np.random.default_rng(7)
    noise = nd.gaussian_filter(rng.standard_normal((S, S)), 9 * z_); noise /= noise.std()
    fine = nd.gaussian_filter(rng.standard_normal((S, S)), 1.0); fine /= fine.std()
    hand = tone * (1 + 0.018 * noise + 0.012 * fine)[..., None] * (1 - np.clip(-cv, 0, 1)[..., None] * [0.28, 0.40, 0.42]) * (1 + np.clip(cv, 0, 1)[..., None] * [0.05, 0.0, -0.02])
    # 손가락 끝과 손등의 마디는 붉고, 마디에는 가로 주름이, 끝에는 손톱이 있다
    ph, nh = p[hn], nn[hn]; red = np.zeros(len(ph)); line = np.zeros(len(ph)); nail = np.zeros(len(ph)); rim = np.zeros(len(ph))
    bz = np.load(os.path.join(out, "body_t.npz"))
    J = {q[2:]: bz[q].astype(float) for q in bz.files if q.startswith("j_finger")}
    wr = bz["j_wrist.L"].astype(float)
    up = np.cross(J["finger2-1.L"] - wr, J["finger5-1.L"] - wr); up /= np.linalg.norm(up); up = up if up[2] > 0 else -up   # 손등의 쪽
    for i in range(1, 6):
        a0, a1 = J["finger%d-3.L" % i], J["finger%d-3-tail.L" % i]; ax = (a1 - a0) / np.linalg.norm(a1 - a0)
        d = (ph - a0) @ ax; r = np.linalg.norm(ph - a0 - d[:, None] * ax, axis=1); on = r < 0.014
        end = d[on & (d < 0.05)].max(); red = np.maximum(red, np.clip((d - end + 0.022) / 0.018, 0, 1) * on * 0.9)
        # 손톱의 쪽: 엄지는 손등과 다른 쪽을 보므로, 끝마디에서 손등에 가까운 결의 평균을 쓴다
        u = up - ax * (up @ ax)
        if i == 1:
            u = np.cross(ax, np.cross(up + np.array([0, -1.4, 0]), ax))
        u /= np.linalg.norm(u); w_ = np.cross(ax, u); rad = r[on & (np.abs(d - end + 0.008) < 0.004)].max()
        half, long_ = 0.80 * rad, (0.0115 if i in (1, 3) else 0.0100 if i != 5 else 0.0082)
        x_ = ((ph - a0) @ w_) / half; y_ = (d - (end - 0.0012 - long_ / 2)) / (long_ / 2); front = (nh @ u > 0.35) & on
        e_ = (np.abs(x_) ** 2.6 + np.abs(y_) ** 2.6) ** (1 / 2.6)
        nail = np.maximum(nail, front * np.clip((1.0 - e_) / 0.10, 0, 1)); rim = np.maximum(rim, front * np.exp(-((e_ - 1.04) / 0.09) ** 2) * np.clip(0.8 - y_, 0.25, 1))
        for k_, s_ in ((1, 0.010), (2, 0.0065), (3, 0.0055)):
            c_ = J["finger%d-%d.L" % (i, k_)]; q_ = ph - c_; f_ = q_ @ ax; g_ = np.linalg.norm(q_ - f_[:, None] * ax, axis=1) < 0.017
            back = g_ * np.clip((nh @ up) / 0.5, 0, 1); red = np.maximum(red, 0.55 * back * np.exp(-(f_ / s_) ** 2))
            if k_ > 1:
                line = np.maximum(line, g_ * np.maximum.reduce([np.exp(-((f_ - o_) / 0.00055) ** 2) for o_ in (-0.0022, 0.0, 0.0021)]) * np.where(nh @ up > 0, 0.8, 0.6))
    hc_ = hand[hn] * (1 - red[:, None] * [0.02, 0.17, 0.15]) * (1 - 0.22 * line[:, None] * [0.7, 1, 1])
    hc_ = hc_ * (1 - nail[:, None]) + nail[:, None] * tone * [1.05, 0.98, 1.0]
    hand[hn] = hc_ * (1 - 0.30 * rim[:, None] * [0.6, 1, 1])
    skin = np.where(hn[..., None], hand, skin)
    fill = pushpull(skin, m.astype(float))
    skin = np.where(m[..., None], skin, fill)
    # 눈알: 눈동자의 색을 그림에서 읽어 그린다
    ex, ey, es = A["eye"]
    iris = eye(views, lm, cfg, es, rng, face)
    skin[ey:ey + es, ex:ex + es] = iris
    # 속눈썹의 선: 뜬 눈의 위 가장자리를 따라 짙은 갈색을 칠한다. 바깥쪽으로 갈수록 굵다
    V1 = bt["v"].astype(float); mm_, p1_, n1_, _ = surface(U[paint] / S, V1, R.vnormals(V1, T), T[sel[paint]], S, S)
    lash = np.zeros((S, S))
    for g, sd_ in ((1, 1), (2, -1)):
        up_, dn_, c_ = carve.rims(V1, tp, g)
        near = m & (np.linalg.norm(p1_ - c_, axis=2) < 0.024) & (p[..., 1] < 0)
        q_ = p1_[near]
        for pts, w0, w1, k0, zf in ((up_, 0.0006, 0.0011, 0.90, 1), (dn_, 0.0004, 0.0006, 0.22, -1)):
            d_, i_ = cKDTree(pts).query(q_); t_ = np.clip((pts[i_, 0] - c_[0]) * sd_ / 0.014 * 0.5 + 0.5, 0, 1); w_ = w0 + (w1 - w0) * t_
            lash[near] = np.maximum(lash[near], k0 * np.exp(-(d_ / w_) ** 2 * 0.7) * np.interp(t_, [0, 0.12, 0.3], [0.2, 0.7, 1]))
    lash = nd.gaussian_filter(lash, 0.6 * z_)[..., None]
    skin = skin * (1 - lash) + np.array([0.022, 0.010, 0.007]) * lash
    # 콧구멍과 입술 사이의 안쪽은 어둡고 붉다. 그림의 밝은 살이 안쪽까지 묻어 들어가면 흰 선으로 드러난다
    P_ = p1_[m]; o_ = np.array([0.0, float(V1[np.unique(tp.f[tp.group == 1])].mean(0)[1]) - 0.02, 1.50])
    k_ = np.flatnonzero((np.abs(P_[:, 0]) < 0.034) & (P_[:, 1] < o_[1] + 0.02) & (np.abs(P_[:, 2] - 1.487) < 0.036) & (kp[m] == 0))
    near = (np.abs(V1[tp.tris] - o_).max(2).min(1) < 0.09) & (tp.tri_group == 0)
    D_ = np.array([[np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)] for a in np.radians([-60, -30, 0, 30, 60]) for e in np.radians([-35, -10, 15, 40])])
    see = np.mean([occlude.one((d, V1, tp.tris[near], P_[k_] + n1_[m][k_] * 0.0004, o_, 0.09, 700, 0.0009)) for d in D_], 0)
    deep = np.zeros(m.sum()); deep[k_] = 1 - np.clip((see - 0.16) / 0.26, 0, 1); q_ = np.zeros((S, S))
    deep[(np.abs(P_[:, 0]) < 0.034) & (P_[:, 1] >= o_[1] + 0.02) & (P_[:, 1] < o_[1] + 0.075) & (np.abs(P_[:, 2] - 1.487) < 0.036) & (kp[m] == 0)] = 1   # 입안의 깊은 곳
    q_[m] = deep
    q_ = np.clip(nd.gaussian_filter(q_, 0.8 * z_), 0, 1)[..., None] * 0.92
    skin = skin * (1 - q_) + np.array([0.055, 0.016, 0.012]) * q_
    # 투명도에는 눈구멍의 자리를 적는다. 게임이 거기에 되비친 빛을 더해서 눈 둘레가 새까매지지 않게 한다 (skin.gdshader)
    lift = np.zeros((S, S))
    for g in (1, 2):
        o = V0[np.unique(tp.f[tp.group == g])].mean(0)
        lift = np.maximum(lift, np.exp(-((p[..., 0] - o[0]) / 0.021) ** 2 - ((p[..., 2] - o[2] - 0.007) / 0.0135) ** 2) * (p[..., 1] < -0.03) * m)
    lift = nd.gaussian_filter(lift, 2 * z_); lift[ey:ey + es, ex:ex + es] = 0
    # 투명도에는 셰이더가 읽는 자리를 적는다: 0.5는 살, 0.5보다 크면 머리카락, 작으면 되비친 빛을 더할 눈구멍 (skin.gdshader).
    # 살의 셈(붉게 번지는 빛, 짙은 채도)이 두피의 머리카락에도 쓰여서 관자놀이가 붉고 어두웠다
    mark = 0.5 + 0.5 * nd.gaussian_filter(np.where(m, hmask, 0), z_) - 0.4 * lift
    Image.fromarray((np.dstack([srgb(skin), mark]) * 255 + 0.5).astype("u1")).save(os.path.join(out, "skin.png"))
    np.save(os.path.join(out, "skin_mask.npy"), np.stack([m, hmask, kp == 2], -1).astype("f4"))

    # ---- 머리카락 ----
    B = cfg["atlas"]["hair"]
    HS = B["size"]
    hair = np.zeros((HS, HS, 3)); alpha = np.ones((HS, HS)); hcov = np.zeros((HS, HS))
    save = {}
    x0, y0, w0, h0 = B["fall"]
    fv, ft_, fu, inner = hz["fall.v"], hz["fall.t"], hz["fall.uv"], hz["fall.inner"] > 0.5
    fn = R.vnormals(fv, ft_)
    ti = inner[ft_].mean(1) > 0.5
    m1, p1, n1, _ = surface(fu[ft_[~ti]], fv, fn, ft_[~ti], w0, h0)
    C, Wt = {}, {}
    F = cfg["hair"]["fall"]
    uu = (np.arange(w0) + 0.5) / w0 * 2 - 1                       # 왼쪽 앞 끝 -1, 뒤 0, 오른쪽 앞 끝 1
    zz = p1[..., 2]
    zz = np.where(zz < 1.26, 1.26 - (1.26 - zz) * 0.46, zz)      # 끝은 가닥 사이로 살이 비쳐서, 그 위의 머리카락을 늘려 쓴다
    zz = np.where(zz > 1.538, 1.538 - (zz - 1.538) * 0.8, zz)    # 매듭과 땋은 머리의 아래에서 되비춘다
    # 뒷모습의 머리카락 안쪽만, 옆으로 돌아간 곳까지 펴서 읽는다. 옆모습은 팔과 어깨에 가려 쓰지 않는다
    half = np.interp(zz, F["z"][::-1], F["half"][::-1]) * np.interp(zz, [1.16, 1.24, 1.32, 1.42, 1.50], [0.66, 0.76, 0.80, 0.82, 0.90])
    P_ = p1.copy()
    # 옆으로 돌아간 곳을 둥근 면 그대로 펴면, 그림의 가장자리 한 줄이 넓게 늘어나 가로 얼룩이 된다. 그래서 고르게 펴는 쪽을 섞는다
    P_[..., 0] = -(0.30 * np.sin(np.clip(uu, -1, 1) * np.pi / 2) + 0.66 * np.clip(uu, -1, 1))[None] * half
    P_[..., 2] = zz
    c, w = views.sample(P_[m1], np.broadcast_to([0, 1.0, 0], P_[m1].shape), "back", None, tol=9.0, edge=4)
    C["back"] = np.zeros((h0, w0, 3)); Wt["back"] = np.zeros((h0, w0)); C["back"][m1] = c; Wt["back"][m1] = w
    cc = srgb(C["back"]); isw = (cc.max(2) - cc.min(2)) / (cc.max(2) + 1e-6)
    rosy = (cc[..., 0] - cc[..., 1]) / (cc[..., 0] - cc[..., 2] + 1e-6) > 0.52
    Wt["back"][(isw < 0.16) | nd.binary_opening(rosy & (cc[..., 0] > 0.55), iterations=2)] = 0
    print("흘러내린 머리:")
    fc_, cv1, _ = blend(m1, C, Wt, ref="back")
    fc_ = pushpull(fc_, cv1)
    st = strands(h0, w0, np.random.default_rng(3))
    base = nd.gaussian_filter(fc_, (3, 1, 0))
    side_ = np.clip((np.abs(uu) - 0.35) / 0.45, 0, 1)[None, :, None] * 0.80      # 옆은 결의 방향으로 길게 고른다
    fc_ = fc_ * (1 - side_) + nd.gaussian_filter(fc_, (34, 0.8, 0)) * side_
    fc_ = np.clip(fc_ * (1 + 0.12 * st[..., None]) * (1 - 0.26 * np.abs(uu)[None, :, None] ** 2), 0, 1)
    # 뒷모습의 가장자리와 끝에는 살과 옷의 붉은빛, 회색빛이 섞여 있다. 앞에서 보이는 옆쪽일수록 앞모습의 황금빛을 따르게 한다
    fc_ = tint(fc_, gold, np.clip(0.45 + 0.55 * side_ / 0.80, 0, 1))
    hair[y0:y0 + h0, x0:x0 + w0] = fc_
    # 안쪽 면: 앞에서 목 옆으로 보이는 머리. 바깥보다 어둡다
    x1, y1, w1, h1 = B["inner"]
    m2, p2, n2, _ = surface(fu[ft_[ti]], fv, fn, ft_[ti], w1, h1)
    c, w = views.sample(p2[m2], np.broadcast_to([0, -1.0, 0], p2[m2].shape), "front", None, tol=0.03, edge=6)
    small = np.zeros((h1, w1, 3)); sw_ = np.zeros((h1, w1)); small[m2] = c
    cc = srgb(small[m2]); rosy = (cc[:, 0] - cc[:, 1]) / (cc[:, 0] - cc[:, 2] + 1e-6) > 0.46
    ok2 = (w > 0) & (np.abs(p2[m2][:, 0]) > 0.062) & (p2[m2][:, 2] > 1.425) & ~rosy
    sw_[m2] = ok2
    sw_ = nd.binary_erosion(sw_ > 0, iterations=2).astype(float)
    rest = np.stack([nd.zoom(base[..., i], (h1 / h0, w1 / w0), order=1) for i in range(3)], -1)
    rest = tint(nd.gaussian_filter(rest, (10, 2.5, 0)), gold, 1.0) * (0.74 + 0.16 * strands(h1, w1, np.random.default_rng(4)))[..., None]
    k = np.clip(nd.gaussian_filter(sw_, 3), 0, 1)[..., None]
    small = pushpull(small, sw_) * k * 0.9 + rest * (1 - k)
    print("안쪽 면: 앞모습에서 읽은 화소 %d" % sw_.sum())
    hair[y1:y1 + h1, x1:x1 + w1] = np.clip(small, 0, 1)
    # 판의 아래 끝은 가닥마다 다른 길이로 끝난다
    for (xa, ya, wa, ha), seed in ((B["fall"], 11), (B["inner"], 12)):
        alpha[ya:ya + ha, xa:xa + wa] = tips(ha, wa, np.random.default_rng(seed))
    uvo = (fu * [w0 - 1, h0 - 1] + [x0 + 0.5, y0 + 0.5]) / HS
    uvi = (fu * [w1 - 1, h1 - 1] + [x1 + 0.5, y1 + 0.5]) / HS
    save["fall.uv"] = np.where(ti[:, None, None], uvi[ft_], uvo[ft_])
    # 땋은 머리: 가닥을 따라 흐르는 결. u는 가닥의 둘레, v는 길이
    x2, y2, w2, h2 = B["braid"]
    tone = np.median(fc_[cv1 > 0.5].reshape(-1, 3), 0)
    bright = np.percentile(fc_[cv1 > 0.5], 85, axis=0); darkc = np.percentile(fc_[cv1 > 0.5], 12, axis=0)
    st = strands(h2, w2, np.random.default_rng(5), 0.7)
    a = (np.arange(w2) + 0.5) / w2 * 2 * np.pi
    top = np.clip(np.cos(a), -1, 1) * 0.5 + 0.5                 # 겉을 향한 쪽이 밝고, 가닥 사이가 어둡다
    k = np.clip(top[None] ** 1.3 * 0.92 + 0.20 * st, 0, 1.2)[..., None]
    hair[y2:y2 + h2, x2:x2 + w2] = np.clip(np.where(k < 0.5, darkc * 0.5 + (tone * 0.9 - darkc * 0.5) * k * 2, tone * 0.9 + (bright - tone * 0.9) * (k - 0.5) * 2), 0, 1)
    for q in ("braid_l", "braid_r", "knot"):
        u = hz[q + ".uv"][hz[q + ".t"]].copy()
        d = u[:, :, 0] - u[:, :1, 0]                            # 관의 이음매를 넘는 삼각형
        u[:, :, 0] -= np.round(d)
        u[:, :, 1] -= np.floor(u[:, :, 1].min(1))[:, None]
        u[..., 0] = np.clip(u[..., 0], 0, 1)
        lo = u[..., 1].min(1); L = u[..., 1].max(1)
        u[..., 1] = np.clip(u[..., 1], 0, 1)
        save[q + ".uv"] = (u * [w2 - 1, h2 - 1] + [x2 + 0.5, y2 + 0.5]) / HS
    rgba = np.dstack([srgb(hair), alpha])
    Image.fromarray((np.clip(rgba, 0, 1) * 255 + 0.5).astype("u1")).save(os.path.join(out, "hair.png"))
    np.savez(os.path.join(out, "tex.npz"), skin_t=T[sel], skin_uv=U / S, skin_kind=kind, **save)


def golden(img, cfg):
    """앞모습에서 목 양옆으로 내려온 머리카락의 색: 밝기 -> (빨강, 초록, 파랑)의 비. 선형의 색으로 셈한다."""
    H, W = img.shape[:2]; tall = cfg["height"]; k = R.SPAN * H / tall; r = tall / 1.68       # 재는 자리는 키 1.68 m인 아내에서 정했다
    z, x = np.mgrid[1.40:1.50:0.001, 0.060:0.105:0.001] * r
    c = np.concatenate([img[(R.TOP * H + (tall - z) * k).astype(int), (W / 2 + s * x * k).astype(int)].reshape(-1, 3) for s in (-1, 1)])
    l = c @ [0.2126, 0.7152, 0.0722]; v = srgb(c); hue = (v[:, 0] - v[:, 2]) / (v[:, 0] + 1e-6)
    c, l = c[(hue > 0.30) & (l > 0.012)], l[(hue > 0.30) & (l > 0.012)]          # 흰 배경과 살을 뺀다
    q = np.quantile(l, np.linspace(0.04, 0.96, 8)); r = np.array([np.median((c / l[:, None])[(l >= a) & (l <= b)], 0) for a, b in zip(q[:-1], q[1:])])
    print("앞머리의 빛깔: 밝기 %s, 빨강/파랑 %s" % (((q[1:] + q[:-1]) / 2).round(3), (r[:, 0] / r[:, 2]).round(2)))
    return (q[1:] + q[:-1]) / 2, r


def tint(c, gold, k):
    """밝기는 두고 빛깔만 k만큼 옮긴다."""
    l = (c * [0.2126, 0.7152, 0.0722]).sum(-1)
    g = np.stack([np.interp(l, gold[0], gold[1][:, i]) for i in range(3)], -1) * l[..., None]
    return np.clip(c + (g - c) * k, 0, 1)


def cavity(V, T, N):
    """정점마다 오목한 정도(+는 볼록, -는 오목). 이웃의 평균이 법선 쪽에 있으면 오목하다."""
    n = len(V)
    s = np.zeros_like(V); k = np.zeros(n)
    for a, b in ((0, 1), (1, 2), (2, 0)):
        np.add.at(s, T[:, a], V[T[:, b]]); np.add.at(k, T[:, a], 1)
        np.add.at(s, T[:, b], V[T[:, a]]); np.add.at(k, T[:, b], 1)
    d = s / np.maximum(k, 1)[:, None] - V
    L = np.linalg.norm(d, axis=1).clip(1e-5)
    c = -(d * N).sum(1) / np.maximum(L, 4e-4)
    for _ in range(2):
        s = np.zeros(n); k = np.zeros(n)
        for a, b in ((0, 1), (1, 2), (2, 0)):
            np.add.at(s, T[:, a], c[T[:, b]]); np.add.at(k, T[:, a], 1)
        c = 0.5 * c + 0.5 * s / np.maximum(k, 1)
    return np.clip(c, -1, 1)


def eye(views, lm, cfg, es, rng, face):
    """눈알의 앞면. 네모의 한 변이 눈알의 지름(설정)이고, 가운데가 눈동자다."""
    e = cfg["eye"]
    s = R.SPAN * H / cfg["height"]
    for i in (468, 473):
        r = np.mean([np.linalg.norm(lm[i, :2] - lm[i + k, :2]) for k in (1, 2, 3, 4)])
    c = lin(np.array(e["iris"]) / 255)
    print("눈동자의 반지름 %.1f mm" % (r * 1e3))
    y, x = np.mgrid[0:es, 0:es]
    x = (x + 0.5) / es * 2 - 1; y = (y + 0.5) / es * 2 - 1
    d = np.hypot(x, y) * e["radius"]                                       # m
    t = np.arctan2(y, x)
    ri = r
    f = sum(np.cos(t * k + p) * a for k, p, a in zip(rng.integers(9, 60, 14), rng.uniform(0, 6.3, 14), rng.uniform(0.3, 1, 14))) / 3
    q = np.clip(d / ri, 0, 1)
    iris = c * (1.12 + 0.13 * f * np.clip(q * 1.5 - 0.4, 0, 1))[..., None]
    iris = iris * (1.06 - 0.92 * np.clip((q - 0.62) / 0.30, 0, 1) ** 1.5)[..., None]                 # 그림의 눈동자는 둘레의 짙은 테가 굵다
    iris = iris + (np.array([0.30, 0.22, 0.10]) - iris) * (0.10 * np.clip(1 - np.abs(q - 0.48) / 0.16, 0, 1))[..., None]
    if "front" in views.close:                                   # 큰 그림의 눈동자 무늬를 편다
        q, rel = iris_from(views.sharp["front"], np.array(face["close_front"]["points"], float))
        q = np.clip(q * e.get("iris_gain", 1.0), 0, 1); u_ = [np.clip(d / ri / 0.98, 0, 1) * (q.shape[0] - 1), (t % (2 * np.pi)) / (2 * np.pi) * q.shape[1] + 8]
        q_ = np.pad(q, ((0, 0), (8, 8), (0, 0)), mode="wrap")
        iris = np.stack([nd.map_coordinates(q_[..., i], u_, order=1, mode="nearest") for i in range(3)], -1)
        print("눈동자의 무늬: 그림에서 보이는 몫 %.2f, 색(sRGB) %s" % (rel, (srgb(np.median(q[int(q.shape[0] * 0.5):int(q.shape[0] * 0.8)].reshape(-1, 3), 0)) * 255).round()))
    scl = np.array(e["white"]) * (1 - 0.30 * np.clip((d - ri * 1.3) / (ri * 1.2), 0, 1)[..., None] * [0.8, 1.05, 1.1])
    soft = lambda a, b: np.clip((b - a) / (0.14 * ri) + 0.5, 0, 1)[..., None]
    out = scl + (iris - scl) * soft(d, ri)
    out = out + (np.array([0.006, 0.006, 0.007]) - out) * soft(d, ri * e.get("pupil", 0.31))
    # 눈꺼풀의 그늘과 맺힌 빛은 눈동자가 움직여도 제자리에 있어야 하므로 게임의 셰이더(skin.gdshader)가 그린다. 그림에 칠해 두었더니
    # 눈이 새까만 구멍으로 보였다
    return np.clip(out, 0, 1)


def iris_from(a, L, n=96, m=720):
    """큰 앞모습에서 인물의 왼눈(그림의 오른쪽)의 눈동자를 (반지름, 방위)로 편다. 왼눈은 초록빛, 오른눈은 푸른빛으로 나와서 왼눈의
    것을 두 눈에 쓴다. 눈꺼풀에 가린 방위와 맺힌 빛은, 위아래나 좌우로 뒤집은 방위의 무늬로 부드럽게 이어 메운다."""
    from matplotlib.path import Path
    c = L[473, :2]; r0 = np.mean([np.linalg.norm(L[k, :2] - c) for k in (474, 475, 476, 477)])
    r = np.linspace(0, 0.98, n)[:, None]; t = (np.arange(m) / m * 2 * np.pi)[None]
    x, y = c[0] + r0 * r * np.cos(t), c[1] + r0 * r * np.sin(t)
    q = np.stack([nd.map_coordinates(a[..., i], [y, x], order=1) for i in range(3)], -1)
    wrap = ("nearest", "wrap")
    ok = Path(L[EYES[1], :2]).contains_points(np.stack([x.ravel(), y.ravel()], 1)).reshape(x.shape) & (y > c[1] - r0 * 0.42)
    ok = nd.minimum_filter(ok, (7, 25), mode=wrap)
    lum = q @ [0.2126, 0.7152, 0.0722]
    def prof(v):
        p = np.array([np.median(v[i][ok[i]], 0) if ok[i].sum() > 20 else np.full(v.shape[2:], np.nan) for i in range(n)]).reshape(n, -1)
        for k in range(p.shape[1]):
            g = ~np.isnan(p[:, k]); p[:, k] = np.interp(np.arange(n), np.flatnonzero(g), p[g, k])
        return p
    ok &= nd.maximum_filter(lum, (5, 9), mode=wrap) < prof(lum)[:, 0][:, None] * 2.1        # 맺힌 빛
    p = nd.gaussian_filter1d(prof(q), 1.5, axis=0)
    w = nd.gaussian_filter(ok.astype(float), (3, 14), mode=wrap) * ok
    slow = np.stack([nd.gaussian_filter(q[..., i] / p[:, None, i] * ok, (8, 40), mode=wrap) for i in range(3)], -1) / np.maximum(nd.gaussian_filter(ok.astype(float), (8, 40), mode=wrap), 1e-3)[..., None]
    det = q / p[:, None] / np.maximum(slow, 0.2)                 # 넓은 그늘은 지우고 결만 남긴다
    i = np.arange(m); num = np.zeros_like(q); den = np.zeros((n, m))
    for idx, k in ((i, 1.0), ((-i) % m, 0.10), ((m // 2 - i) % m, 0.02), ((i + m // 2) % m, 0.004)):
        num += det[:, idx] * (w[:, idx] * k)[..., None]; den += w[:, idx] * k
    det = np.where(den[..., None] > 1e-5, num / np.maximum(den, 1e-5)[..., None], 1)
    c = np.clip(p[:, None] * np.clip(det, 0.35, 2.4), 0, 1)
    edge = 0.40; k = np.clip((r - edge) / 0.05, 0, 1); k = (k * k * (3 - 2 * k))[..., None]      # 동공의 가장자리
    c = np.where((r < edge + 0.05)[..., None], c[int(n * (edge + 0.08))][None], c)
    return c * k + np.array([0.008, 0.008, 0.009]) * (1 - k), ok.mean()


def tips(h, w, r, start=0.80):
    """머리끝의 투명도. 다발마다 폭이 줄며 다른 길이로 끝나고, 다발의 가에는 가는 가닥이 갈라져 나온다."""
    y = (np.arange(h) + 0.5) / h
    al = (y < start).astype(float)[:, None] * np.ones((1, w))
    x = (np.arange(w)[None] + 0.5) / w
    t = np.clip((y - start) / (1 - start), 0, 1)
    n = 17
    def lock(c, wd, end, drift, bend):
        k = np.clip(1 - t / end, 0, 1)
        cx = c + drift * t + bend * np.sin(t * 4.5 + c * 20) * t
        return (np.abs(x - cx[:, None]) < (wd * k ** 0.75)[:, None]) & (t < end)[:, None]
    for i in range(n):
        c = (i + 0.5 + r.uniform(-0.25, 0.25)) / n
        side = np.clip((abs(c - 0.5) - 0.28) / 0.22, 0, 1)
        end = r.uniform(0.62, 0.99) * (1 - 0.55 * side)
        d = r.normal(0, 0.012); b = r.normal(0, 0.006)
        al[lock(c, 0.046, end, d, b)] = 1
        for _ in range(9):
            al[lock(c + r.normal(0, 0.030), r.uniform(0.003, 0.009), min(end * r.uniform(0.85, 1.12), 0.995), d + r.normal(0, 0.016), b + r.normal(0, 0.006))] = 1
    a = nd.gaussian_filter(al, 0.6)
    # 아주 가는 가닥과 위에 이어지지 않고 떠 있는 조각은 지운다. 멀리서는 끊겨서 등에 붙은 밝은 점으로 보였다
    a = np.minimum(a, nd.gaussian_filter(nd.binary_opening(a > 0.4, np.ones((1, 4))).astype(float), 0.6))
    lab, _ = nd.label(a > 0.35)
    keep = np.unique(lab[int(0.3 * h)])
    return np.where(np.isin(lab, keep[keep > 0]), a, 0)


if __name__ == "__main__":
    main()
