#!/usr/bin/env python3
"""오른쪽으로 도는 영상에서 머리띠의 무늬, 땋은 머리의 가닥, 관자놀이와 흘러내린 머리의 결을 가져온다.

실행: CAM=<오른쪽 카메라.npz> python3 pipeline/people/turn/right.py <설정.json> <머리의 폴더> <오른쪽 영상을 푼 폴더> <glb 폴더> <결과 right.npz> [--look=<그림>]

오른쪽 영상이 없을 때에는 왼쪽의 완성된 색을 뒤집어 썼다(twin.py). 무늬의 차례와 머릿결이 원본과 달랐다. 여기서는 텍스처의 화소마다 영상에서 그 자리가 찍힌 색을 읽고,
넓은 밝기와 색은 완성된 텍스처의 것을 그대로 두고 가는 결만 바꾼다. 넓은 색은 게임 화면을 재서 맞춘 것(ingame.py, angle.py)이라 영상의 색으로 바꾸면 다시 어긋난다.
살은 옮기지 않는다. 영상의 볼에는 점이 있는데, 사용자가 점과 주근깨가 없는 살을 골랐다. 이마 위의 머리뿌리처럼 살의 텍스처에 칠해진 머리카락만 바꾼다.
glb 폴더의 텍스처는 이 단계를 넣지 않고 내보낸 것이어야 한다. 결과는 export.py의 tone.right가 twin 뒤에 쓴다.

설정: turn.right = {frames 읽을 장들(앞의 것부터 겹쳐 칠한다), face [카메라를 향하는 정도의 시작, 다 믿는 값], wide {살, 머리카락, 머리띠와 땋은 머리} 이 폭(화소)보다 넓은 색은 그대로 둔다,
drift 뒤의 장을 앞의 장에서 읽은 자리에 맞춰 옮기는 한계(화소). 첫 장은 옮기지 않는다. 뒤집어 쓴 무늬에 맞추면 머리띠의 무늬가 휜다, side [옮기기 시작하는 각, 다 옮긴 각](정면 0도, 오른쪽 옆 90도), scalp 살의 텍스처에서 머리카락으로 보는 투명도, gain [결의 세기의 한계], hue [머리띠의 자리에서 머리카락으로 보는 붉은 정도, 땋은 머리의 자리에서 머리띠로 보는 정도](붉은색과 푸른색의 비, 2의 거듭제곱), bare 머리띠가 물러난 자리로 보는 거리(mm)}
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

if __name__ == "__main__":      # export.py는 apply만 쓴다. 그때에는 cv2와 그리는 도구가 없어도 된다
    import cv2

    HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.dirname(HERE)]
    import common
    import conf
    import ingame
    import preview
    from paint import texels

step = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
lum = lambda a: a @ np.array([.2126, .7152, .0722])


def even(a, m, s):
    """자리가 있는 화소끼리만 번지게 한 값."""
    w = nd.gaussian_filter(m.astype("f4"), s); b = np.stack([nd.gaussian_filter(np.where(m, a[..., c], 0).astype("f4"), s) for c in range(a.shape[-1])], -1); return b / np.maximum(w, 1e-4)[..., None]


def bands(cfg, n):
    """머리띠와 땋은 머리의 네모(왼, 위, 오른, 아래). 네모끼리는 색이 번지지 않는다."""
    r = [[int(v * n / 1024) for v in q[:4]] for q in ingame.apart(cfg["turn"]["ingame"])]; return r


def spread(col, got, to, good, most):
    """to의 화소를 가장 가까운 good의 색으로 채운다. most(화소)보다 멀면 두고, 채운 자리는 읽은 것으로 친다."""
    far, (iy, ix) = nd.distance_transform_edt(~good, return_indices=True); k = to & ~good & (far < most); col[k] = col[iy[k], ix[k]]; got[k] = 1


def drift(ref, new, m, lim):
    """new를 ref의 자리에 맞추는 옮김. 넓게 번지게 해서 가닥을 끊지 않는다."""
    f = lambda a: cv2.createCLAHE(3, (16, 16)).apply((np.clip(np.where(m, a, np.median(a[m])), 0, 1) ** (1 / 2.2) * 255).astype("u1")); d = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM); d.setFinestScale(2); u = d.calc(f(ref), f(new), None); w = nd.gaussian_filter(m.astype("f4"), 14); u = np.stack([nd.gaussian_filter(np.where(m, np.clip(u[..., c], -lim, lim), 0), 14) / np.maximum(w, 1e-3) for c in range(2)], -1); return u


def main():
    a = [q for q in sys.argv[1:] if not q.startswith("--")]; cfg = conf.load(a[0]); head, vid, gdir, dst = a[1:5]; o = cfg["turn"]["right"]; cams = np.load(os.environ["CAM"])["P"]; hz = np.load(os.path.join(head, "hair.npz"), allow_pickle=True); P, _, T, UV, K, _ = preview.load(cfg, head); P = P * 1e3; gl = common.GL(); out = {}; look = [q[7:] for q in sys.argv if q.startswith("--look=")]; A = cfg["atlas"]["skin"]; ax = np.array(cfg["turn"]["twin"]["axis"]) * 1e3
    tile = (UV.mean(1) * A["size"] > np.array(A["eye"][:2])).all(1); FN = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    for nm, sel in (("skin", (K == 0) & ~tile), ("hair", K == 1)):
        base = np.asarray(Image.open(os.path.join(gdir, "%s-%s.png" % (cfg["name"], nm))).convert("RGBA")).astype("f4") / 255; n = base.shape[0]; S = np.nonzero(sel)[0]; tid, bc = texels(common.GL(n, n, 1), UV[S], n); y, x = np.nonzero(tid >= 0); t = S[tid[y, x]]; X = (P[T[t]] * bc[y, x][..., None]).sum(1)
        VN = np.zeros_like(P); [np.add.at(VN, T[S][:, c], FN[S]) for c in range(3)]; N = (VN[T[t]] * bc[y, x][..., None]).sum(1); N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
        ang = np.degrees(np.arctan2(-(X[:, 0] - ax[0]), -(X[:, 1] - ax[1]))); ang = np.where(ang < -90, ang + 360, ang); where = step(ang, *o["side"]) * (X[:, 0] < ax[0])
        bare = np.zeros((n, n), bool)
        if nm == "skin" and "band.was" in hz.files:      # 머리띠의 앞 가장자리를 물려서 드러난 머리뿌리: 띠에 가려 있던 자리라 텍스처의 색이 없다. 넓은 색은 둘레의 머리뿌리에서 잇는다
            a_, b_ = hz["band.was"] * 1e3, hz["knot.v"].astype(float).reshape(2 * cfg["hair"]["crown"]["strips"], 8, -1, 3)[:, 1] * 1e3; b_ = np.concatenate([q for q in b_ if q[:, 0].mean() < 0]); d_ = cKDTree(np.concatenate([a_ + (b_ - a_) * t for t in np.linspace(-.5, 1.9, 26)])).query(X)[0]; bare[y, x] = (d_ < o["bare"]) & (X[:, 0] < ax[0]); print("머리띠가 물러나 드러난 화소 %d" % bare.sum())
        if nm == "skin": where = np.maximum(where * step(nd.gaussian_filter(base[..., 3], 2)[y, x], *o["scalp"]) * (X[:, 2] > 1500), nd.gaussian_filter(bare.astype("f4"), 2)[y, x])
        on = np.zeros((n, n), bool); on[y, x] = True; cut = bands(cfg, n) if nm == "hair" else []; B = np.log2(ingame.lin(base[..., :3]) + .004); col, got = np.zeros((n, n, 3), "f4"), np.zeros((n, n), "f4")
        for f in o["frames"]:
            fr = common.frame(vid, f); im = ingame.lin(cv2.resize(fr.astype("u1"), None, fx=2, fy=2, interpolation=cv2.INTER_LANCZOS4).astype("f4") / 255); mt = nd.binary_erosion(common.matte(fr)[2], iterations=2); Q = common.proj(P, cams[f]); hit, hb = gl.ids_of(Q, T); z = np.where(hit >= 0, (Q[T[np.maximum(hit, 0)], 2] * hb).sum(-1), 1e4); q = common.proj(X, cams[f]); iy, ix = np.clip(q[:, 1].astype(int), 0, common.H - 1), np.clip(q[:, 0].astype(int), 0, common.W - 1); cs = np.abs((N @ common.rot(*cams[f][:3]).T)[:, 1])
            see = (q[:, 2] < nd.maximum_filter(z, 3)[iy, ix] + 1.5) & mt[iy, ix] & (K[np.maximum(hit[iy, ix], 0)] == (0 if nm == "skin" else 1)); w = np.zeros((n, n), "f4"); w[y, x] = step(cs, *o["face"]) * see; w = np.minimum(w, nd.gaussian_filter(nd.binary_erosion(w > .02, iterations=3).astype("f4"), 2)); c = np.zeros((n, n, 3), "f4")
            mx, my = np.zeros((n, n), "f4"), np.zeros((n, n), "f4"); mx[y, x], my[y, x] = q[:, 0] * 2 - .5, q[:, 1] * 2 - .5; c = np.clip(cv2.remap(im, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), 0, None); m = w > .02
            if m.sum() < 100: continue
            u = drift(np.where(got > .3, lum(col), lum(c)), lum(c), m, o["drift"]) if got.any() else np.zeros((n, n, 2), "f4"); yy, xx = np.mgrid[:n, :n].astype("f4"); s = lambda v: cv2.remap(v, xx + u[..., 0].astype("f4"), yy + u[..., 1].astype("f4"), cv2.INTER_LINEAR); c, w = s(c), s(w) * on; k = (w * (1 - got))[..., None]; col = (col * got[..., None] + c * k) / np.maximum(got[..., None] + k, 1e-6); got = got + k[..., 0]; print("%s %d번 장: 읽은 화소 %d, 옮긴 거리(화소) 중앙 %.1f" % (nm, f, m.sum(), np.median(np.linalg.norm(u[m], axis=1))))
        for (x0, y0, x1, y1), blue in zip(cut, (True, False)):   # 머리띠의 자리에 찍힌 머리카락과, 땋은 머리의 자리에 찍힌 머리띠는 쓰지 않는다
            q = np.s_[y0:y1, x0:x1]; c = nd.gaussian_filter(col[q], (1.5, 1.5, 0)); e = np.log2((c[..., 0] + .004) / (c[..., 2] + .004)); bad = (e > o["hue"][0]) if blue else (e < o["hue"][1]); got[q] *= 1 - np.clip(nd.gaussian_filter(nd.binary_dilation(bad & (got[q] > .05), iterations=5).astype("f4"), 3) * 1.6, 0, 1)
        if bare.any():      # 드러난 머리뿌리의 끝에 찍힌 머리띠의 파랑은 버리고, 가장 가까운 머리카락의 색을 띠 밑까지 잇는다
            c = nd.gaussian_filter(col, (1, 1, 0)); bad = nd.binary_dilation((np.log2((c[..., 0] + .004) / (c[..., 2] + .004)) < o["hue"][1]) & (got > .02) & (nd.binary_dilation(bare, iterations=20)), iterations=4); got[bad] = 0; spread(col, got, bare, (got > .5) & ~bad, 60)
        for (x0, y0, x1, y1), blue in zip(cut, (True, False)):      # 머리띠의 가장자리: 머리카락이 찍힌 화소는 가장 가까운 남색 천의 색으로 채운다. 흰 실을 고르면 짧은 줄이 늘어선다
            if blue: q = np.s_[y0:y1, x0:x1]; g = got[q]; c = col[q]; spread(c, g, on[q] & (g < .5), (g > .9) & (np.log2((c[..., 0] + .004) / (c[..., 2] + .004)) < -.4), 40); col[q], got[q] = c, g
        V = np.log2(col + .004); ok = got > .05; new = np.zeros((n, n, 3), "f4"); W_ = np.zeros((n, n), "f4"); parts = [(np.s_[y0:y1, x0:x1], o["wide"]["band"], None) for x0, y0, x1, y1 in cut]; rest = np.ones((n, n), bool)
        for q, _, _ in parts: rest[q] = False
        for q, wide, r in parts + [(np.s_[:, :], o["wide"][nm], rest)]:
            m = ok[q] & (True if r is None else r); v, b = V[q], B[q]
            if m.sum() < 100: continue
            free = m & ~bare[q]; d, e = v - even(v, m, wide), b - even(b, m, wide); w = np.zeros((n, n), "f4"); w[y, x] = where; w = w[q] * m; g = np.clip(np.sqrt((lum(e)[w > .5] ** 2).mean() / (lum(d)[w > .5] ** 2).mean()), *o["gain"]) if (w > .5).any() else 1; print("%s 부위 %s: 결의 세기 %.2f배" % (nm, wide, g)); z = np.where(bare[q][..., None], even(b, free & (w > .5), wide * 1.5) + even(v, m, wide) - even(v, free, wide * 1.5), even(b, m, wide)) + d * g if bare[q].any() else even(b, m, wide) + d * g; h = got[q] * w; new[q] = np.where((h > 0)[..., None], z, new[q]); W_[q] = np.maximum(W_[q], h)
        k = W_ > .004; yy, xx = np.nonzero(k); srgb = lambda v: np.where(v <= .0031308, v * 12.92, 1.055 * np.maximum(v, 1e-6) ** (1 / 2.4) - .055); c8 = (srgb(np.clip(2 ** new - .004, 0, 1)) * 255).round().astype("u1"); out.update({nm + ".at": np.stack([yy, xx], 1).astype("u2"), nm + ".w": (W_[k] * 255).round().astype("u1"), nm + ".rgb": c8[k], nm + ".n": n}); print("%s: 바꾸는 화소 %d" % (nm, k.sum()))
        if bare.any(): f = n // 256; out["skin.bare"] = bare.reshape(256, f, 256, f).mean((1, 3)) > .1
        if look: q = base.copy(); q[..., :3] = q[..., :3] * (1 - W_[..., None]) + c8 / 255. * W_[..., None]; Image.fromarray((np.concatenate([base[..., :3], q[..., :3], (srgb(col)).clip(0, 1)], 1) * 255).astype("u1")).save(look[0] + "-" + nm + ".jpg", quality=92)
    np.savez_compressed(dst, **out); print("저장", dst, os.path.getsize(dst) // 1024, "KB")


def apply(a, z, nm):
    """완성된 텍스처 a(0~1)에 오른쪽의 결을 쓴다."""
    assert a.shape[0] == int(z[nm + ".n"]), (nm, a.shape); y, x = z[nm + ".at"].astype(int).T; w = z[nm + ".w"].astype("f4")[:, None] / 255; a[y, x, :3] = a[y, x, :3] * (1 - w) + z[nm + ".rgb"].astype("f4") / 255 * w; return a


if __name__ == "__main__":
    main()
