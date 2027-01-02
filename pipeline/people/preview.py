#!/usr/bin/env python3
"""색을 입힌 모델을 여러 방향에서 그려 입력 그림과 견준다. 옷에 가리는 몸통은 짙은 회색 운동복으로 칠한다.

실행: python3 pipeline/people/preview.py <설정.json> <출력 폴더> <그림> [방향(도),방향,...] [가운데 z] [보이는 높이 m] [칸의 너비]
방향 0은 앞, 90은 인물의 왼쪽, 180은 뒤.
"""
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import carve  # noqa: E402
import conf  # noqa: E402
import pose  # noqa: E402
import raster as R  # noqa: E402
from cloth_texture import weld_normals  # noqa: E402
from texture import lin, srgb  # noqa: E402


PAGE = {0: 0, 1: 1, 2: 2, 3: 3, 4: 3, 5: 2}                   # 재질마다의 텍스처: 살, 머리카락, 옷, 팔다리, 신에 가리는 발, 밤의 신발


def load(cfg, out, keys=None, show="shod"):
    """그릴 면을 모은다: 정점, 법선, 삼각형, 모서리마다의 무늬 좌표, 재질의 번호(-1은 한 가지 색), 색.
    show: 밤 옷에서 shod는 신을 신은 모습, bare는 맨발, all은 둘 다."""
    keys = [] if keys is None else keys
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"]))
    V0 = np.load(os.path.join(out, "body_t.npz"))["v"]
    hz, tx = np.load(os.path.join(out, "hair.npz")), np.load(os.path.join(out, "tex.npz"))
    V = V0.copy(); b = np.unique(tp.f[tp.group == 0]); V[b] = hz["cap_v"][b]
    T = tp.tris[tp.tri_group == 0]
    key = {tuple(t): i for i, t in enumerate(tx["skin_t"].tolist())}
    rest = np.array([tuple(t) not in key for t in T.tolist()])
    P, N, TT, UV, K, C, n = [], [], [], [], [], [], 0
    def add(v, nn, t, uv, k, col, name="body"):
        nonlocal n
        keys.append(name)
        P.append(v); N.append(nn); TT.append(t + n); UV.append(uv); K.append(np.full(len(t), k)); C.append(col); n += len(v)
    nb = R.vnormals(V, T)
    add(V, nb, tx["skin_t"], tx["skin_uv"], 0, np.zeros((len(tx["skin_t"]), 3)))
    c = V[T[rest]].mean(1)
    skin = lin(np.array([198, 152, 131]) / 255.); cloth = lin(np.array([70, 74, 80]) / 255.)
    wear = (c[:, 2] > 0.70) & (np.abs(c[:, 0]) < 0.185)
    add(V, nb, T[rest], np.zeros((rest.sum(), 3, 2)), -1, np.where(wear[:, None], cloth, skin))
    ex, ey, es = cfg["atlas"]["skin"]["eye"]; S = cfg["atlas"]["skin"]["size"]
    for g in (1, 2):
        t = tp.tris[tp.tri_group == g]; v = V0[np.unique(t)]
        c0 = carve.ball(v)[[0, 2]]
        q = np.stack([(V0[t][..., 0] - c0[0]), -(V0[t][..., 2] - c0[1])], -1) / cfg["eye"]["radius"]
        uv = (np.clip(q, -0.98, 0.98) * 0.5 + 0.5) * es / S + np.array([ex, ey]) / S
        add(V0, R.vnormals(V0, t), t, uv, 0, np.zeros((len(t), 3)))
    for k in ("fall", "braid_l", "braid_r", "knot", "front", "fringe", "lash"):
        if k + ".v" not in hz.files or k + ".uv" not in tx.files:   # 목 옆의 앞면(turn/front.py)과 속눈썹(lash.py)은 만든 모형에만 있다
            continue
        v, t = hz[k + ".v"], hz[k + ".t"]
        add(v, R.vnormals(v, t), t, tx[k + ".uv"], 1, np.zeros((len(t), 3)), k)
    if os.path.exists(os.path.join(out, "cloth-tex.npz")) and "--body" not in sys.argv:
        cl, ct = np.load(os.path.join(out, "cloth.npz")), np.load(os.path.join(out, "cloth-tex.npz"))
        # 옷에 가리는 몸은 뺀다
        c = V[TT[0]].mean(1)
        cu = cfg["cloth"]["shift"]["cuff"]; night = os.path.exists(os.path.join(out, "limb.npz"))
        keep = (c[:, 2] > cfg["cloth"].get("skin_from", 1.335)) & (np.abs(c[:, 0]) < 0.16) | (np.abs(c[:, 0]) > cu - 0.04)
        if "skin_tuck" in cfg["cloth"] and not night:       # 깃의 가장자리보다 이만큼 더 안쪽의 살은 뺀다. 걸을 때 어깨의 살이 깃을 뚫고 나온다
            from scipy.spatial import cKDTree
            sv, st = np.asarray(cl["shift.v"], float), cl["shift.t"]; e = np.sort(np.concatenate([st[:, [0, 1]], st[:, [1, 2]], st[:, [2, 0]]]), 1); at = np.unique(np.round(sv, 5), axis=0, return_inverse=True)[1].ravel(); u, n_ = np.unique(np.sort(at[e], 1), axis=0, return_counts=True); rim = np.isin(at, u[n_ == 1]) & (sv[:, 2] > cfg["cloth"].get("skin_from", 1.335)) & (np.abs(sv[:, 0]) < 0.16)
            up = c[:, 2] > cfg["cloth"].get("skin_from", 1.335); d, i = cKDTree(sv[rim]).query(c); mid = np.array([0, sv[rim][:, 1].mean()]); out_ = np.linalg.norm(c[:, :2] - mid, axis=1) > np.linalg.norm(sv[rim][i][:, :2] - mid, axis=1); keep &= ~(up & out_ & (c[:, 2] < sv[rim][i][:, 2] + 0.004) & (d > cfg["cloth"]["skin_tuck"]) & (np.abs(c[:, 0]) < 0.16))
        TT[0], UV[0], K[0], C[0] = TT[0][keep], UV[0][keep], K[0][keep], C[0][keep]
        c = V[T[rest]].mean(1); keep = (np.abs(c[:, 0]) > cu - 0.04) & (not night)
        TT[1], UV[1], K[1], C[1] = TT[1][keep], UV[1][keep], K[1][keep], C[1][keep]
        if night:
            lz = np.load(os.path.join(out, "limb.npz"))
            for k, m in ((3, ~lz["cover"]), (4, lz["cover"] & (show != "shod"))):
                add(V, nb, lz["t"][m], lz["uv"][m], k, np.zeros((m.sum(), 3)))
        for k in ct.files:
            k = k[:-3]; v, t = cl[k + ".v"], cl[k + ".t"]
            if night and "shoe" in k and show == "bare":
                continue
            add(v, weld_normals(v, t), t, ct[k + ".uv"], 5 if night and "shoe" in k else 2, np.zeros((len(t), 3)), k)
    elif os.path.exists(os.path.join(out, "limb.npz")) and "--body" not in sys.argv:
        # 옷이 없는 차림(bare.py): 살 지도에는 머리, 목, 손만 남기고, 나머지 몸은 드러나는 몸의 그림(limb)으로 그린다
        lz = np.load(os.path.join(out, "limb.npz")); drop = {tuple(q) for q in lz["t"].tolist()}
        keep = np.array([tuple(q) not in drop for q in tx["skin_t"].tolist()])
        TT[0], UV[0], K[0], C[0] = TT[0][keep], UV[0][keep], K[0][keep], C[0][keep]
        TT[1], UV[1], K[1], C[1] = TT[1][:0], UV[1][:0], K[1][:0], C[1][:0]
        add(V, nb, lz["t"], lz["uv"], 3, np.zeros((len(lz["t"]), 3)))
    return [np.concatenate(a) for a in (P, N, TT, UV, K, C)]


def shade(args):
    G, tex, yaw, zc, hh, W, H = args
    P, N, T, UV, K, C = G
    a = np.radians(yaw)
    M = np.array([[np.cos(a), np.sin(a), 0], [-np.sin(a), np.cos(a), 0], [0, 0, 1]])
    s = H / hh
    p, n = P @ M.T, N @ M.T
    Q = np.stack([W / 2 + p[:, 0] * s, H / 2 + (zc - p[:, 2]) * s, p[:, 1]], 1)
    def look(tri):
        tid, bc, z = R.raster(Q, tri, W, H)
        return tid, bc, z
    # 투명한 머리끝은 나중에 덧그린다
    al = np.zeros(len(T), bool)
    al[K == 1] = True
    img = np.full((H, W, 3), 0.90); zb = np.full((H, W), np.inf)
    for sel in (np.flatnonzero(~al), np.flatnonzero(al)):
        if not len(sel):
            continue
        for peel in range(4):
            tid, bc, z = look(T[sel])
            m = (tid >= 0) & (z < zb)
            f = sel[np.maximum(tid, 0)]
            col = C[f].copy(); alpha = np.ones((H, W))
            for k in PAGE:
                u = m & (K[f] == k)
                if not u.any():
                    continue
                q = (UV[f[u]] * bc[u][..., None]).sum(1); t = tex[PAGE[k]]; h, w = t.shape[:2]
                xy = np.clip(q * [w, h] - 0.5, 0, [w - 1.001, h - 1.001]); i = xy.astype(int); r = xy - i
                v = sum(t[i[:, 1] + b, i[:, 0] + c] * ((r[:, 0] if c else 1 - r[:, 0]) * (r[:, 1] if b else 1 - r[:, 1]))[:, None] for b in (0, 1) for c in (0, 1))
                col[u] = v[:, :3]; alpha[u] = v[:, 3]
            nn = (n[T[f]] * bc[..., None]).sum(2); nn /= np.linalg.norm(nn, axis=2)[..., None] + 1e-9
            nn = np.where((np.isin(K[f], (1, 2, 5)) & (nn[..., 1] > 0))[..., None], -nn, nn)
            L = np.array([-0.40, -0.75, 0.55]); L /= np.linalg.norm(L)
            lit = 0.62 + 0.20 * nn[..., 2] + 0.55 * np.clip(nn @ L, 0, 1)
            on = m & (alpha > 0.5)
            img[on] = (col * lit[..., None])[on]; zb[on] = z[on]
            if not (sel.size and al[sel[0]]):
                break
            cut = np.unique(tid[m & (alpha <= 0.5)])             # 구멍이 난 면을 걷어 내고 그 뒤를 다시 그린다
            if len(cut) == 0:
                break
            keep = np.ones(len(sel), bool); keep[cut] = False; sel = sel[keep]
    return (srgb(img) * 255 + 0.5).astype("u1")


def main():
    cfg = conf.load(sys.argv[1]); out = sys.argv[2]
    yaws = [float(a) for a in sys.argv[4].split(",")] if len(sys.argv) > 4 else [0, 90, 180]
    zc, hh, w = (float(a) for a in (sys.argv[5:8] if len(sys.argv) > 7 else (0.86, 1.80, 700)))
    G = load(cfg, out)
    sys.argv = [a for a in sys.argv if a != "--body"]
    tex = []
    for f in ("skin.png", "hair.png", "cloth.png", "limb.png"):
        if not os.path.exists(os.path.join(out, f)):
            tex.append(np.zeros((2, 2, 4), np.float32)); continue       # 자리만 채운다: 재질의 번호와 그림의 차례가 어긋나지 않게
        a = np.asarray(Image.open(os.path.join(out, f)).convert("RGBA"), np.float32) / 255
        tex.append(np.dstack([lin(a[..., :3]), a[..., 3] if f == "hair.png" else np.ones(a.shape[:2])]))
    W, H = int(w), int(w * 1.25)
    with Pool(min(4, len(yaws))) as p:
        ims = p.map(shade, [(G, tex, y, zc, hh, W, H) for y in yaws])
    n = 3 if len(ims) > 4 else len(ims)
    rows = [np.concatenate(ims[i:i + n] + [np.full_like(ims[0], 255)] * (n - len(ims[i:i + n])), 1) for i in range(0, len(ims), n)]
    Image.fromarray(np.concatenate(rows, 0)).save(sys.argv[3], quality=90)


if __name__ == "__main__":
    main()
