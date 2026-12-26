#!/usr/bin/env python3
"""도는 영상의 빛을 살과 머리카락의 색에서 떼어 낸다.

실행: python3 pipeline/people/turn/light.py <설정.json> <모형 폴더> <시험대 폴더>      (settle.py 다음, paint.py 앞)

영상에서는 빛이 카메라에 붙어 있고 머리만 돈다. 그래서 같은 볼이 정면에서는 어둡고 옆에서는 밝아서, 색을 그대로 입힌 모형은 어느 장에도 꼭 맞을 수
없다. 겉면의 한 점을 여러 장에서 읽으면 [그 점의 색] x [카메라에서 본 법선의 밝기] x [그 장의 노출]로 나뉜다. 로그에서는 더하기이므로 최소제곱으로
푼다. 법선의 밝기는 3차 구면 조화 함수로 적고, 살과 머리카락을 따로 푼다. 결과: <시험대 폴더>/light.npz
"""
import sys

import numpy as np
from PIL import Image

from common import GL, H, cams, frame, matte, nd, os, proj, rot, signed
import conf


def basis(n):
    """카메라 좌표의 법선(오른쪽, 뒤, 위)에서 3차까지의 구면 조화 함수. 상수는 뺀다."""
    x, y, z = n[..., 0], -n[..., 1], n[..., 2]
    return np.stack([x, y, z, x * y, y * z, x * z, x * x - z * z, 3 * y * y - 1, x * (x * x - 3 * z * z), z * (3 * x * x - z * z), y * (x * x - z * z), x * y * z, x * (5 * y * y - 1), z * (5 * y * y - 1), y * (5 * y * y - 3)], -1)


def even(cfg, work, P, T):
    """빛을 셈할 때 쓰는 살의 법선. 잔굴곡을 고르게 하고, 귀는 귓바퀴의 주름이 없어질 만큼 더 고르게 한다. 주름마다 빛을 나누면 이음매에 밝은 줄이 생긴다."""
    v0 = np.load(os.path.join(work, "body_t.npz"))["v0"]; bx = cfg["fit"]["face"]["ear"]; n0 = len(v0); w = np.unique(np.round(P * 1e5).astype(int), axis=0, return_inverse=True)[1].ravel(); m = w.max() + 1; t = w[T]; f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); N = np.zeros((m, 3))
    for c in range(3): np.add.at(N, t[:, c], f)
    unit = lambda v: v / (np.linalg.norm(v, axis=1)[:, None] + 1e-12); N = unit(N); near = np.zeros(m); d = np.stack([np.maximum(bx["inner"] - np.abs(v0[:, 0]), 0), np.maximum(np.maximum(bx["lo"][0] - v0[:, 1], v0[:, 1] - bx["hi"][0]), 0), np.maximum(np.maximum(bx["lo"][1] - v0[:, 2], v0[:, 2] - bx["hi"][1]), 0)], 1); near[w[:n0]] = np.clip(1 - np.linalg.norm(d, axis=1) / .012, 0, 1); near = near[:, None]
    for it in range(40):
        q = N * 2
        for a, b in ((0, 1), (1, 2), (2, 0)): np.add.at(q, t[:, a], N[t[:, b]]); np.add.at(q, t[:, b], N[t[:, a]])
        N = unit(q) if it < 6 else unit(N * (1 - near) + unit(q) * near)
    return N[t]


class Light:
    """풀어 둔 빛. gain(법선, 장, 종류)은 그 장에서 그 법선이 받는 빛의 몫(카메라를 마주 보는 면이 1)."""

    def __init__(self, path):
        self.on = os.path.exists(path)
        if self.on: z = np.load(path); self.w, self.g, self.f0 = z["w"], z["g"], basis(np.array([0, -1.0, 0]))

    def gain(self, n, p, i, hair):
        """n: 모형 좌표의 법선 (N, 3), p: 카메라, i: 장, hair: 머리카락인 곳."""
        if not self.on: return np.ones(np.shape(n))
        B = np.clip(basis(n @ rot(*p[:3]).T) - self.f0, -4, 4); h = np.asarray(hair)[..., None]; return np.exp(np.clip(np.where(h, B @ self.w[1], B @ self.w[0]) + self.g[i], -1.2, 1.2))


def main():
    import score
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; P, T, UV, K, e = score.load(cfg, work); cam = np.load(os.path.join(out, cams(out)))["P"]; gl = GL(); F = list(range(0, len(cam), 8)); g = np.random.default_rng(3)
    Nv = score.normals(P, T); Nv[K < 1] = even(cfg, work, P, T[K < 1]); mark = np.asarray(Image.open(os.path.join(work, "skin.png")).convert("RGBA"))[..., 3] > 200
    k = np.flatnonzero((K < 2) & (P[T][:, :, 2].min(1) > cfg["turn"]["light"]["above"])); a = np.linalg.norm(np.cross(P[T[k, 1]] - P[T[k, 0]], P[T[k, 2]] - P[T[k, 0]]), axis=1); t = k[g.choice(len(k), 60000, p=a / a.sum())]; r = g.dirichlet((1, 1, 1), len(t))
    X, N, uv = (P[T[t]] * r[..., None]).sum(1), (Nv[t] * r[..., None]).sum(1), (UV[t] * r[..., None]).sum(1); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-9; j = (np.clip(uv, 0, .9999) * mark.shape[0]).astype(int); hair = (K[t] == 1) | mark[j[:, 1], j[:, 0]]
    I, W, B = [], [], []
    for i in F:
        a = frame(os.path.join(out, "f"), i); m = matte(a)[2]; sd = signed(m); a = np.stack([nd.gaussian_filter(np.where(m, a[..., c], 0), 2.5) / (nd.gaussian_filter(m.astype("f4"), 2.5) + 1e-3) for c in range(3)], -1); Q = proj(P * 1e3, cam[i]); tid, bc = gl.ids_of(Q, T); z = nd.maximum_filter(np.where(tid >= 0, (Q[T[np.maximum(tid, 0)], 2] * bc).sum(-1), -1e3), 3)
        q = proj(X * 1e3, cam[i]); s = lambda v, o=1: nd.map_coordinates(v, [q[:, 1], q[:, 0]], order=o, mode="nearest"); n = N @ rot(*cam[i][:3]).T; c = np.stack([s(a[..., q_]) for q_ in range(3)], 1)
        W.append(np.where((-n[:, 1] > .25) & (q[:, 2] < s(z, 0) + 1.5) & (s(sd) < -5) & (q[:, 1] < H - 4) & (c.min(1) > 12), np.clip(-n[:, 1], 0, 1), 0)); I.append(np.log(np.maximum(c, 4) / 255)); B.append(basis(n))
    I, W, B = np.array(I), np.array(W), np.array(B); nb = B.shape[-1]; f0 = basis(np.array([0, -1.0, 0])); B = B - f0; w = np.zeros((2, nb, 3)); G = np.zeros((len(F), 3)); V = W.copy(); use = (W > 0).sum(0) >= 5
    dm = lambda A, V_: A - (A * V_[..., None]).sum(0) / (V_.sum(0)[:, None] + 1e-9)
    before = None
    for it in range(12):
        for h in (0, 1):
            k = use & (hair == bool(h)); V_ = V[:, k]; b = dm(B[:, k], V_).reshape(-1, nb); y = dm(I[:, k] - G[:, None], V_).reshape(-1, 3); v = V_.ravel(); A = (b * v[:, None]).T @ b; w[h] = np.linalg.solve(A + cfg["turn"]["light"]["stiff"] * v.sum() * np.eye(nb), (b * v[:, None]).T @ y)
        R = I - np.where(hair[None, :, None], B @ w[1], B @ w[0]); D = dm(R - G[:, None], V); G = G + (D * (V * use)[..., None]).sum(1) / (V * use).sum(1)[:, None] * .8; G -= G[0]; s_ = np.abs(D).mean(-1); V = W / (1 + (s_ / .05) ** 2)      # 그늘과 번들거림은 덜 믿는다
        if before is None: d0 = dm(I, W); before = [np.sqrt((d0[:, use & (hair == bool(h))] ** 2 * W[:, use & (hair == bool(h)), None]).sum() / W[:, use & (hair == bool(h))].sum() / 3) for h in (0, 1)]
    D = dm(R - G[:, None], W); after = [np.sqrt((D[:, use & (hair == bool(h))] ** 2 * W[:, use & (hair == bool(h)), None]).sum() / W[:, use & (hair == bool(h))].sum() / 3) for h in (0, 1)]
    full = np.stack([np.interp(np.arange(len(cam)), F, G[:, c]) for c in range(3)], 1); np.savez(os.path.join(out, "light.npz"), w=w, g=full)
    print("장마다 달라지는 정도(표준편차): 살 %.1f%% -> %.1f%%, 머리카락 %.1f%% -> %.1f%%, 노출의 폭 %.1f%%" % (100 * before[0], 100 * after[0], 100 * before[1], 100 * after[1], 100 * np.ptp(full.mean(1))))


if __name__ == "__main__":
    main()
