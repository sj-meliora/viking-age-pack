#!/usr/bin/env python3
"""귀와 흘러내린 머리 사이의 구멍을 막는다. 목 옆 머리의 앞면(front.v)에서 바깥 가장자리를 흘러내린 머리에 다시 붙이고, 땋은 머리의 밑까지 위로 잇는다.

실행: python3 pipeline/people/turn/hold.py <설정.json> <모형 폴더> <시험대 폴더>   (front.py --inner 다음, ribbon.py 앞. 한 번만)

front.py --tuck은 윗단이 귀 뒤로 삐져나오지 않게 단을 통째로 귀 뒤로 넣었다. 그러면 귀와 흘러내린 머리 사이로 어두운 속이 들여다보인다. 여기서는
목 쪽의 칸만 귀 뒤에 두고, 바깥쪽의 칸은 흘러내린 머리의 앞 가장자리에 맞붙인다. 정면에서 보이는 자리의 색은 원본 사진에서 다시 읽는다
"""
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw

from common import GL, ROOT, cams, frame, nd, os, proj
import conf
import light
from fringe import cutout
from paint import texels


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; f = cfg["turn"]["front"]; o = f["hold"]; tk = f["tuck"]; hz = dict(np.load(os.path.join(work, "hair.npz"), allow_pickle=True)); tx = dict(np.load(os.path.join(work, "tex.npz")))
    if "front.held" in hz: sys.exit("이미 붙였다. front.py --inner까지 끝난 모형에서 다시 시작한다")
    nv, nu = f["grid"]; nc = f["cols"]; r0 = f["rows"][0]; V = hz["front.v"].astype(float).reshape(2, -1, nc, 3); nr = V.shape[1]; F = hz["fall.v"][:nv * nu].astype(float).reshape(nv, nu, 3); T = hz["front.t"]; uv = np.zeros((len(hz["front.v"]), 2)); uv[T.reshape(-1)] = tx["front.uv"].reshape(-1, 2); uv = uv.reshape(2, nr, nc, 2)
    g = np.clip((np.arange(nc) - o["cols"][0]) / (o["cols"][1] - o["cols"][0]), 0, 1); g = g * g * (3 - 2 * g); add = o["add"]; k = len(add) + 1; W, U, N = [], [], []
    for i, q in enumerate(V):
        s = np.sign(q[..., 0].mean()); e = min((0, nu - 1), key=lambda c: np.linalg.norm(F[r0 + nr - 1, c] - q[-1, -1])); a = np.clip((q[..., 2] - (q[..., 2].max() - tk["over"])) / tk["over"], 0, 1) ** 1.5 * g; q[..., 1] -= tk["back"] * a; q[..., 0] += s * tk["in"] * a
        d = F[r0:r0 + nr, e] - q[:, -1]; print("%s: 바깥 가장자리와 흘러내린 머리의 어긋남(mm) %.1f" % ("왼쪽" if s > 0 else "오른쪽", np.abs(d).max() * 1e3)); q += d[:, None] * g[None, :, None] ** 2
        top = [F[r, e] for r in add]; top = [top[0] + np.array([-s, 1, 1]) * o["up"]] + top; q = np.concatenate([np.stack([q[0] + (p - q[0, -1]) * np.maximum(g, .6)[:, None] for p in top]), q]); W.append(q)
        l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q[:, nc // 2 + 1], axis=0), axis=1))]; l /= l[-1]; u = np.stack(np.broadcast_arrays(uv[i, 0, 0, 0] + (uv[i, -1, 0, 0] - uv[i, 0, 0, 0]) * l[:, None], uv[i, 0, :, 1][None]), -1); U.append(u); N.append(l)
    W, U = np.stack(W), np.stack(U); m = W.shape[1]; I = np.arange(m * nc).reshape(m, nc); A = np.concatenate([np.stack([I[:-1, :-1], I[1:, :-1], I[1:, 1:]], -1).reshape(-1, 3), np.stack([I[:-1, :-1], I[1:, 1:], I[:-1, 1:]], -1).reshape(-1, 3)]); flip = [T[(T < (i + 1) * nr * nc).all(1) & (T >= i * nr * nc).all(1)][0] - i * nr * nc for i in (0, 1)]; Z = []
    for i, t in enumerate(flip): old = V[i].reshape(-1, 3)[t]; a, b = divmod(t[0], nc); want = np.cross(old[1] - old[0], old[2] - old[0]); x = W[i].reshape(-1, 3); fn = np.cross(x[A[:, 1]] - x[A[:, 0]], x[A[:, 2]] - x[A[:, 0]]); Z.append((A if (fn[:, 1].sum() < 0) else A[:, ::-1]) + i * m * nc)
    # 그림: 줄이 늘어난 만큼 옛 그림을 눌러 옮기고, 정면에서 보이는 자리는 사진의 색으로 바꾼다
    p = os.path.join(work, "hair.png"); img = np.asarray(Image.open(p).convert("RGBA")).astype("f4"); n = img.shape[0]; gl = GL(n, n, 1); X, TT, UU = W.reshape(-1, 3), np.concatenate(Z), U.reshape(-1, 2); td, bc = texels(gl, UU[TT], n); y, x = np.nonzero(td >= 0); q = TT[td[y, x]]; B = bc[y, x][..., None]; Y = (X[q] * B).sum(1); side = (q[:, 0] >= m * nc).astype(int)
    lo = uv[0, 0, 0, 0]; hi = uv[0, -1, 0, 0]; at = (x + .5) / n; l = np.empty(len(x))
    for i in (0, 1): s_ = side == i; new = N[i]; old = np.r_[np.zeros(k), np.linspace(0, 1, nr)]; l[s_] = np.interp((at[s_] - lo) / (hi - lo), new, old)
    was = np.stack([nd.map_coordinates(img[..., c], [y, (lo + l * (hi - lo)) * n - .5], order=1, mode="nearest") for c in range(3)], 1)
    cam = np.load(os.path.join(out, cams(out)))["P"][0]; v0 = frame(os.path.join(out, "f"), 0).astype(float); H, Wd = v0.shape[:2]; M = np.array(cfg["ribbon"]["head"]["photo2frame"], float); ph = np.asarray(Image.open(os.path.join(ROOT, cfg["ribbon"]["photo"])).convert("RGB")); z2 = 2; S2 = np.diag([z2, z2, 1.0]) @ np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1.0]]); a2 = cv2.warpAffine(ph, (S2 @ np.r_[M, [[0, 0, 1]]])[:2], (Wd * z2, H * z2), flags=cv2.INTER_AREA).astype(float); a1 = cv2.resize(a2, (Wd, H), interpolation=cv2.INTER_AREA)
    al, _ = cutout(v0); b = np.load(os.path.join(work, "body_t.npz")); hide = Image.new("L", (Wd, H)); dr = ImageDraw.Draw(hide)
    for vv, tt in [(b["v"], tx["skin_t"])] + [(hz[c + ".v"], hz[c + ".t"]) for c in ("knot", "braid_l", "braid_r")]:
        keep = vv[tt][..., 2].min(1) > 1.3; c = proj(vv.astype(float) * 1e3, cam)[:, :2]; [dr.polygon([tuple(e) for e in c[t]], fill=255) for t in tt[keep]]
    skin = nd.binary_dilation(np.asarray(hide) > 0, iterations=o["gap"]); low = np.arange(H)[:, None] > proj(np.array([[0, 0, o["neck"][0] * 1e3]]), cam)[0, 1]; skin |= low & nd.binary_dilation(skin, iterations=o["neck"][1]); hair = (al > .9) & ~skin & (nd.uniform_filter(v0[..., 0] - v0[..., 2], 5) > o["warm"]); same = np.median(v0[hair], 0) / np.median(a1[hair], 0); print("사진과 영상의 머리카락 색의 비", same.round(3)); share = nd.gaussian_filter(nd.binary_erosion(hair, iterations=2).astype("f4"), 1.5)
    fn = np.cross(X[TT[:, 1]] - X[TT[:, 0]], X[TT[:, 2]] - X[TT[:, 0]]); nn = np.zeros_like(X); [np.add.at(nn, TT[:, c], fn) for c in range(3)]; nn /= np.linalg.norm(nn, axis=1)[:, None] + 1e-12; ny = (nn[q] * B).sum(1); ny /= np.linalg.norm(ny, axis=1)[:, None] + 1e-9; c = proj(Y * 1e3, cam); look = lambda im, r=1: nd.map_coordinates(im, [c[:, 1] * r, c[:, 0] * r], order=1, mode="nearest")
    lt = light.Light(os.path.join(out, "light.npz")); rgb = np.stack([look(a2[..., e], z2) for e in range(3)], 1) * same / lt.gain(ny, cam, 0, np.ones(len(Y), bool)).mean(1, keepdims=True).clip(*o["light"]); w = np.clip(look(share) * 1.6 - .3, 0, 1) * np.clip((-ny[:, 1] - .12) / .2, 0, 1) * np.clip((Y[:, 2] - o["low"]) / .02, 0, 1)
    y0, y1, x0, x1 = y.min(), y.max() + 1, x.min(), x.max() + 1; P = np.zeros((y1 - y0, x1 - x0, 3)); Q = np.zeros(P.shape[:2]); P[y - y0, x - x0] = rgb; Q[y - y0, x - x0] = w; half = np.zeros(Q.shape, int); half[y - y0, x - x0] = side + 1; fill, sw = 0, 0
    for r, e in ((2, 1), (6, .1), (18, .01), (50, .001)): w_ = nd.gaussian_filter(np.where(Q > .6, 1.0, 0), (r * .35, r)); fill = fill + e * np.stack([nd.gaussian_filter(np.where(Q > .6, P[..., d], 0), (r * .35, r)) for d in range(3)], -1); sw = sw + e * w_
    fill = (fill / (sw + 1e-9)[..., None])[y - y0, x - x0]; dist = nd.distance_transform_edt(Q < .6)[y - y0, x - x0]; dark = o["dark"] + (1 - o["dark"]) * np.exp(-dist / o["fade"]); grain = was.mean(1); grain = grain / np.maximum(nd.gaussian_filter(np.where(half > 0, 0, 0).astype(float) + 0, 1).sum() + grain.mean(), 1)
    up = np.clip((Y[:, 2] - o["old"][0]) / (o["old"][1] - o["old"][0]), 0, 1); under = was * (1 - up)[:, None] + fill * (dark * np.clip(grain, .7, 1.3))[:, None] * up[:, None]; new = under * (1 - w)[:, None] + rgb * w[:, None]; l1 = new.mean(1, keepdims=True) + 1e-6; ref = np.median((rgb / (rgb.mean(1, keepdims=True) + 1e-6))[w > .8], 0); lack = np.clip(1 - ((new[:, :1] - new[:, 2:]) / l1) / (ref[0] - ref[2]), 0, 1); new = new * (1 - lack) + l1 * ref * lack      # 배경의 잿빛이나 푸른빛이 묻은 자리는 밝기만 남기고 머리카락의 색조로 바꾼다
    img[y, x, :3] = new.clip(0, 255); img[y, x, 3] = 255
    print("사진에서 다시 읽은 몫 %.2f, 정점 %d, 삼각형 %d" % ((w > .5).mean(), len(X), len(TT))); Image.fromarray(img.round().astype("u1")).save(p)
    hz["front.v"], hz["front.t"], tx["front.uv"] = X.astype(hz["front.v"].dtype), TT.astype(T.dtype), UU[TT].astype(tx["front.uv"].dtype); hz["front.held"] = np.array(1); np.savez(os.path.join(work, "hair.npz"), **hz); np.savez(os.path.join(work, "tex.npz"), **tx)


if __name__ == "__main__":
    main()
