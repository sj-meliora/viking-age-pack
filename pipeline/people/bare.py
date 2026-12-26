#!/usr/bin/env python3
"""옷이 없는 차림(수영복)에서 드러나는 몸 전체의 텍스처를 맨몸 그림에서 읽는다.

실행: python3 pipeline/people/bare.py <설정.json>#swim <출력 폴더>      (stand.py 다음)

살 지도(tex.npz)에서 머리, 목, 손만 남기고, 나머지 몸의 삼각형을 모두 이 그림에 담는다. 밤 옷의 limb.py와 같은 이름
(limb.png, limb.npz)으로 내므로, preview.py, export.py, 게임은 밤 옷의 드러나는 팔다리와 같은 길로 그린다.
- 좌표: 바탕 메시(MakeHuman)의 무늬 좌표를 그대로 늘여 쓴다. 바탕 메시가 같은 인물은 배치가 같다. (Claude가 정한 결정)
- 오른쪽 몸: 앞과 뒤 그림은 제자리에서 읽고, 옆은 왼쪽 그림을 뒤집어 읽는다(texture.Views의 right).
- 머리카락에 가린 자리는 읽지 않는다: 머리카락의 메시를 그림마다 그려서, 가린 화소의 무게를 0으로 한다.
- 수영복: 그림에 그려진 색을 그대로 담는다. 파랑이 빨강보다 뚜렷이 크고 어두운 화소만 수영복으로 본다(그늘진 살은 푸른 기가 돌아도 살이다).
  살은 목의 살색으로, 수영복은 제 중앙값으로 넓은 밝기만 고르게 한다.
- 목과 손의 가장자리: 살 지도와 맞닿는 곳은 살 지도의 색으로 서서히 넘어가게 한다.
결과: limb.png, limb.npz (t: 몸의 삼각형, uv: 모서리마다의 좌표, cover: 모두 False)
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import cloth_texture as CT  # noqa: E402
import conf  # noqa: E402
import pose  # noqa: E402
import raster as R  # noqa: E402
import texture as TX  # noqa: E402

HAIR = ("fall", "braid_l", "braid_r", "knot", "front", "fringe")
smooth = lambda t: (lambda c: c * c * (3 - 2 * c))(np.clip(t, 0, 1))


def split(T, tex, V, A):
    """살 지도에 남길 삼각형(머리, 목, 손)과 이 그림에 담을 삼각형을 가른다. 살 지도의 kind: 0 머리, 1 목, 2와 3 손."""
    key = {tuple(q): i for i, q in enumerate(tex["skin_t"].tolist())}; at = np.array([key.get(tuple(q), -1) for q in T.tolist()])
    kind = np.where(at >= 0, tex["skin_kind"][np.maximum(at, 0)], -1); c = V[T].mean(1)
    keep = (kind == 1) | (kind == 2) | (kind == 3) | ((kind == 0) & (c[:, 2] > A["head_from"]))
    return ~keep, at


def even(o, sel, tone, sigma, amount):
    """넓게 번진 밝기를 tone에 맞춘다. sel 안의 화소만 섞어서 잰다."""
    l = np.stack([nd.gaussian_filter(np.where(sel, o[..., i], 0), sigma) for i in range(3)], -1) / np.maximum(nd.gaussian_filter(sel.astype(float), sigma), 1e-3)[..., None]
    return np.where(sel[..., None], np.clip(o * (tone / np.maximum(l, 1e-4)) ** amount, 0, 1), o)


def main():
    cfg = conf.load(sys.argv[1]); out = sys.argv[2]; A = cfg["atlas"]["bare"]; W, H = A["size"]
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"]))
    V = np.load(os.path.join(out, "body_t.npz"))["v"].astype(float); tex = np.load(os.path.join(out, "tex.npz")); hz = np.load(os.path.join(out, "hair.npz"))
    T = tp.tris[tp.tri_group == 0]; TU = tp.uv[tp.tris_uv[tp.tri_group == 0]]; N = R.vnormals(V, T)
    use, at = split(T, tex, V, A); f = T[use]
    u = np.stack([TU[use][..., 0], 1 - TU[use][..., 1]], -1); lo, hi = u.reshape(-1, 2).min(0), u.reshape(-1, 2).max(0); p_ = A["pad"]
    k = min((W - 2 * p_) / (hi - lo)[0], (H - 2 * p_) / (hi - lo)[1]); uv = ((u - lo) * k + p_) / [W, H]
    print("이 그림에 담는 삼각형 %d (살 지도에서 옮겨 온 것 %d), 바탕 메시의 좌표를 %.0f배로 늘임" % (len(f), (at[use] >= 0).sum(), k))
    m, p, nn, tid = TX.surface(uv, V, N, f, W, H)
    # 무늬 좌표가 겹치는 섬이 있으면 한쪽이 다른 쪽을 덮는다. 삼각형의 넓이와 덮은 화소를 견준다
    e1, e2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]; a2 = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) / 2 * W * H; got = np.bincount(tid[m], minlength=len(f))
    big = a2 > 20; print("넓이가 20화소를 넘는 삼각형 %d개 중 화소를 절반도 못 얻은 것 %d개 (겹친 좌표)" % (big.sum(), (got[big] < 0.5 * a2[big]).sum()))

    c_ = dict(cfg); c_["cloth"] = dict(cfg["cloth"], images=cfg["images"]); views = CT.Views(c_, V, T)
    hair = {}
    for v in ("front", "left", "right", "back"):              # 그림마다 머리카락의 깊이. 몸보다 카메라에 가까운 머리카락만 가린다(등 뒤의 머리는 앞 그림의 가슴을 가리지 않는다)
        g = np.full((TX.H, TX.W), np.inf)
        for kk in [a for a in HAIR if a + ".v" in hz.files]:
            Q = R.project(views.persp(hz[kk + ".v"].astype(float), v), v, TX.W, TX.H, views.h); g = np.minimum(g, R.raster(Q, hz[kk + ".t"], TX.W, TX.H)[2])
        hair[v] = nd.minimum_filter(g, 2 * A["hair_grow"] + 1)
    C, Wt = {}, {}
    for v in ("front", "left", "right", "back"):
        col, wt = views.read(p[m], nn[m], v, warp=None, tol=0.02, edge=5)
        Q = R.project(views.persp(p[m], v), v, TX.W, TX.H, views.h); x = np.clip(np.round(Q[:, 0]).astype(int), 0, TX.W - 1); y = np.clip(np.round(Q[:, 1]).astype(int), 0, TX.H - 1)
        wt = wt * ~(hair[v][y, x] < Q[:, 2] - 0.004)
        if "hair_color" in A:                                    # 그림의 머리카락이 모델의 것보다 넓게 퍼진 자리: 노란 머리카락의 색은 등과 어깨에서 읽지 않는다
            sc = TX.srgb(col); wt = wt * ~((sc[:, 2] < A["hair_color"][0] * sc[:, 0]) & (p[m][:, 2] > A["hair_color"][1]))
        for x0, y0, x1, y1 in A.get("skip", {}).get(v, []):    # 몸에서 떨어져 늘어진 끈처럼, 그림에는 있지만 살 위에 찍으면 안 되는 자리
            wt = wt * ~((x >= x0) & (x < x1) & (y >= y0) & (y < y1))
        a = np.zeros((H, W, 3)); b = np.zeros((H, W)); a[m], b[m] = col, wt; C[v], Wt[v] = a, b
    # 그림마다의 밝기를 살의 화소로만 맞춘다. 수영복의 가는 끈은 그림마다 자리가 조금씩 달라서, 섞어 재면 비율이 크게 틀어진다
    isk = lambda c: (TX.srgb(c)[..., 0] > TX.srgb(c)[..., 2] * 1.08) & (c.max(-1) > 0.05)
    done = ["front"]
    for v in ("left", "right", "back"):
        u = max(done, key=lambda u: (np.minimum(Wt[v], Wt[u]) > 0.15).sum()); o = (np.minimum(Wt[v], Wt[u]) > 0.15) & isk(C[v]) & isk(C[u])
        g = np.clip((C[u][o]).sum(0) / np.maximum(C[v][o].sum(0), 1e-6), 1 / 1.8, 1.8); l = np.exp(np.log(g).mean()); g = l * (g / l) ** 0.5
        C[v] = C[v] * g; done.append(v); print("  살로 맞춘 밝기 %s ← %s: %s (겹친 살 화소 %d)" % (v, u, g.round(3), o.sum()))
    o, cov, _ = TX.blend(m, C, Wt, sigma=A["sigma"], ref="front", lim=1.0001); print("그림에서 읽은 비율 %.3f" % (cov[m] > 0.5).mean())
    o = TX.pushpull(o, np.where(m, cov, 0)); o = TX.pushpull(o, m.astype(float))

    # 수영복과 살을 가른다: 살은 빨강이 파랑보다 크고, 남색 수영복은 그 반대다
    s = TX.srgb(o); suit = m & (s[..., 2] > s[..., 0] * A["suit"][0]) & (s.max(-1) < A["suit"][1])
    suit = nd.binary_closing(nd.binary_opening(suit, iterations=1), iterations=2) & m; skin = m & ~suit
    sk = TX.lin(np.asarray(Image.open(os.path.join(out, "skin.png")).convert("RGB")) / 255.); S = len(sk)
    e = (tex["skin_kind"] == 1) & (V[tex["skin_t"]].mean(1)[:, 2] < A["tone_below"]); q = np.clip((tex["skin_uv"][e].mean(1) * S).astype(int), 0, S - 1)
    tone = np.median(sk[q[:, 1], q[:, 0]], 0); print("목의 살색(sRGB) %s, 수영복의 몫 %.3f" % (np.round(TX.srgb(tone) * 255).astype(int), suit[m].mean()))
    o = even(o, skin, tone, A["blur"], A["even"])
    o = even(o, suit, np.median(o[suit], 0), A["blur"], A["suit_even"])
    # 살 지도와 맞닿는 가장자리: 살 지도의 색으로 넘어간다
    kt = tex["skin_t"]; kk = tex["skin_kind"]; keep = np.isin(kk, (1, 2, 3)); cc = V[kt[keep]].mean(1); qq = np.clip((tex["skin_uv"][keep].mean(1) * S).astype(int), 0, S - 1)
    d, i = cKDTree(cc).query(p[skin]); w = (1 - smooth(d / A["seam"]))[:, None]; o[skin] = o[skin] * (1 - w) + sk[qq[i, 1], qq[i, 0]] * w
    full = nd.binary_dilation(m, iterations=2); i = nd.distance_transform_edt(~full, return_distances=False, return_indices=True); o = o[i[0], i[1]]
    Image.fromarray((TX.srgb(o) * 255 + 0.5).astype("u1")).save(os.path.join(out, "limb.png"))
    np.savez(os.path.join(out, "limb.npz"), t=f, uv=uv, cover=np.zeros(len(f), bool))
    print("limb.png %dx%d, 삼각형 %d" % (W, H, len(f)))


if __name__ == "__main__":
    main()
