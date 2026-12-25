#!/usr/bin/env python3
"""두 입술이 만나는 선을 영상의 입술 선에 맞춘다. 색을 입히기 전에 한다.

실행: python3 pipeline/people/turn/lips.py <설정.json> <모형 폴더> <시험대 폴더>      (ear.py 다음)

얼굴의 바깥 윤곽과 살결로는 입술 사이의 선이 정해지지 않아서, 만들어진 선이 그려진 선과 어긋나 있었다. 그러면 윗입술의 색이 아랫입술의
면에 칠해지고, 빛을 받으면 입매가 끊겨 보인다. 정면의 큰 그림에서 읽은 선(첫 장의 화소)으로 윗입술의 아랫단과 아랫입술의 윗단을 함께
옮긴다. 입술의 바깥선은 그대로 두고, 그 사이를 고르게 늘리거나 줄인다. 입꼬리는 그림의 입꼬리까지 넓힌다

색을 입힌 뒤에 형태를 더 고쳤으면 --paint를 붙여 다시 한다. 선을 맞춘 다음, 정면에서 보이는 입술의 화소를 큰 사진에서 다시 칠하고 가려진 안쪽은 어둡게
둔다. 넓은 색은 전의 것을 따른다. turn.lips.paint = out 입술의 바깥선에서 다 칠하는 폭과 사라지는 폭(mm), line 입술선에서 이 안쪽은 넓은 색을 견줄 때
뺀다(mm), wide 넓은 색의 굵기(화소), behind 가려졌다고 보는 깊이(mm), deep 가려진 자리가 어두워지는 깊이(mm)와 가장 어두운 밝기
"""
import sys

import numpy as np
from PIL import Image

from common import GL, ROOT, cams, nd, os, proj, rot
import conf
import pose
from shape import sm


def seam(gl, V, T, p, x0, x1, y0, y1, s):
    """입술이 만나는 선: 위에서 내려오면서, 아래를 보던 면(윗입술)이 위를 보는 면(아랫입술)으로 바뀌는 줄."""
    q = p.copy(); q[3] *= s; q[4], q[5] = (p[4] - x0) * s, (p[5] - y0) * s; Q = proj(V * 1e3, q); tid, _ = gl.ids_of(Q, T); f = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); f /= np.linalg.norm(f, axis=1)[:, None] + 1e-12; n = np.where(tid >= 0, (f @ rot(*p[:3]).T)[np.maximum(tid, 0), 2], 0)
    d = nd.uniform_filter1d(n, 9, axis=0); d = np.roll(d, -5, 0) - np.roll(d, 5, 0); r = d[12:-12].argmax(0) + 12; return nd.median_filter(r / s + y0, 9)


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; c = cfg["turn"]["lips"]; tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); body = np.unique(tp.f[tp.group == 0])
    bz, hz = (dict(np.load(os.path.join(work, n))) for n in ("body_t.npz", "hair.npz")); p = np.load(os.environ["CAM"] if "CAM" in os.environ else os.path.join(out, cams(out)))["P"][0]; L = np.array(c["line"], float); V = bz["v"].copy(); T = tp.tris[tp.tri_group == 0]; T = T[(V[T][:, :, 1].max(1) < -.05) & (V[T][:, :, 2].min(1) > 1.44) & (V[T][:, :, 2].max(1) < 1.52)]
    zc = 1.510 - (L[:, 1].mean() - p[5]) / p[3] / 1e3      # 입술 선의 높이(m)
    E = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); u, n = np.unique(E, axis=0, return_counts=True); ring = np.unique(u[n == 1]); ring = ring[(np.abs(V[ring, 0]) < .030) & (np.abs(V[ring, 2] - zc) < .008) & (V[ring, 1] > c.get("ring_y", -.112))]; print("입술의 높이 %.4f m, 안쪽 고리의 정점 %d개" % (zc, len(ring)))
    x0, x1, y0, y1, s = L[0, 0] - 6, L[-1, 0] + 6, L[:, 1].min() - 26, L[:, 1].max() + 34, 6; gl = GL(int((x1 - x0) * s), int((y1 - y0) * s)); xs = np.arange(int((x1 - x0) * s)) / s + x0; up, lo = np.array(c["upper"], float), np.array(c["lower"], float); D = np.zeros_like(V)
    # 입꼬리를 그림의 입꼬리까지: 안쪽 고리의 끝을 넓힌다
    q = proj(V[ring] * 1e3, p); mid = (L[0, 0] + L[-1, 0]) / 2; half = (L[-1, 0] - L[0, 0]) / 2; ex = np.array([q[:, 0].min(), q[:, 0].max()]); g = np.array([L[0, 0] + 3 - ex[0], L[-1, 0] - 3 - ex[1]])
    for it in range(int(c.get("rounds", 4))):
        Q = proj(V[body] * 1e3, p); r = seam(gl, V, T, p, x0, x1, y0, y1, s); k = (xs > L[0, 0] + 8) & (xs < L[-1, 0] - 8); e = np.interp(xs, L[:, 0], L[:, 1]) - r; e = nd.gaussian_filter1d(np.interp(xs, xs[k], e[k]), 2.5 * s); print("%d 입술 선의 어긋남 중앙 %.2f, 가장 큰 %.2f mm" % (it, *(lambda v: (np.median(v), v.max()))(np.abs(e[k]) / p[3])))
        now = np.interp(Q[:, 0], xs, nd.gaussian_filter1d(r, 2.0 * s)); a, b = np.interp(Q[:, 0], up[:, 0], up[:, 1]), np.interp(Q[:, 0], lo[:, 0], lo[:, 1]); m = float(c["fade"]); t = np.where(Q[:, 1] < now, (Q[:, 1] - (a - m)) / np.maximum(now - (a - m), 1), ((b + m) - Q[:, 1]) / np.maximum((b + m) - now, 1)); w = sm(t) * (Q[:, 2] < float(c["deep"])) * sm((half + 10 - np.abs(Q[:, 0] - mid)) / 10)
        dy = np.interp(Q[:, 0], xs, e) * w; dx = np.zeros(len(Q))
        if it == 0:
            for j, sg in enumerate((-1, 1)): z = (Q[:, 0] - mid) * sg; dx += g[j] * sm((z - half * .35) / (half * .55)) * sm((half * 1.45 - z) / (half * .45)) * w
        V[body] += np.stack([dx, np.zeros(len(Q)), -dy], 1) / p[3] @ rot(*p[:3]) / 1e3
    D = V - bz["v"]; print("입술: 가장 많이 옮긴 곳 %.1f mm" % (np.linalg.norm(D, axis=1).max() * 1e3)); bz["v"] = V; bz["aim"] = V; hz["cap_v"] = hz["cap_v"] + D; np.savez(os.path.join(work, "body_t.npz"), **bz); np.savez(os.path.join(work, "hair.npz"), **hz)



def paint():
    """정면에서 보이는 입술을 큰 사진의 화소로 다시 칠한다."""
    import score
    from paint import texels
    from scipy.spatial import cKDTree
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; c = cfg["turn"]["lips"]; o = c["paint"]; p = np.load(os.environ["CAM"])["P"][0]; M = np.array(cfg["ribbon"]["head"]["photo2frame"], float); inv = np.linalg.inv(M[:, :2]).T; f = os.path.join(work, "skin.png")
    P, T, UV, K, _ = score.load(cfg, work); P = P * 1e3; T, UV = T[K == 0], UV[K == 0]; to = lambda q: (q - M[:, 2]) @ inv; img = np.asarray(Image.open(f).convert("RGBA")).astype("f4"); n = img.shape[0]; td, bc = texels(GL(n, n, 1), UV, n); mm = p[3] / M[0, 0]      # 사진의 화소/mm
    L, U, D = (to(np.array(c[k], float)) for k in ("line", "upper", "lower")); x0, y0 = np.floor(U.min(0) - 40); x1, y1 = np.ceil(D.max(0) + 40); z = 4; q = proj(P, p); q = np.concatenate([(to(q[:, :2]) - [x0, y0]) * z, q[:, 2:] + 100], 1); gl = GL(int((x1 - x0) * z), int((y1 - y0) * z)); tid, w = gl.ids_of(q, T); Z = np.where(tid >= 0, (q[T[np.maximum(tid, 0)]][..., 2] * w).sum(-1), 1e3)
    y, x = np.nonzero(td >= 0); X = (P[T[td[y, x]]] * bc[y, x][..., None]).sum(1); Q = proj(X, p); V = to(Q[:, :2]); k = (V > [x0 + 2, y0 + 2]).all(1) & (V < [x1 - 2, y1 - 2]).all(1) & (Q[:, 2] < p_near(Q, V, x0, x1)); y, x, V, dz = y[k], x[k], V[k], Q[k, 2] + 100
    G = nd.minimum_filter(Z, 3); hid = dz - nd.map_coordinates(G, [(V[:, 1] - y0) * z - .5, (V[:, 0] - x0) * z - .5], order=1); see = 1 - sm((hid - o["behind"]) / o["behind"])
    up, lo, ln = (np.interp(V[:, 0], a[:, 0], a[:, 1]) for a in (U, D, L)); poly = np.concatenate([U, D[::-1]]); t = np.linspace(0, 1, 40)[:, None]; edge = np.concatenate([a + (b - a) * t for a, b in zip(poly, np.roll(poly, -1, 0))]); far = cKDTree(edge).query(V)[0] / mm; far = np.where((V[:, 1] > up) & (V[:, 1] < lo) & (V[:, 0] > L[0, 0]) & (V[:, 0] < L[-1, 0]), 0, far); amt = sm((o["out"][1] - far) / (o["out"][1] - o["out"][0]))
    ph = np.asarray(Image.open(os.path.join(ROOT, cfg["ribbon"]["photo"])).convert("RGB")).astype("f4"); ph = nd.gaussian_filter(ph, (.6, .6, 0)); S = lambda a, b: np.stack([nd.map_coordinates(ph[..., i], [b, a], order=1) for i in range(3)], 1); C = S(V[:, 0], V[:, 1]); near = np.abs(V[:, 1] - ln) / mm
    R, W = np.zeros((n, n, 3)), np.zeros((n, n)); old = img[y, x, :3]; g = see * (near > o["line"]) * (far < o["out"][1]); R[y, x] = np.log(np.maximum(old, 8) / np.maximum(C, 8)) * g[:, None]; W[y, x] = g; b = np.maximum(nd.gaussian_filter(W, o["wide"]), 1e-4); R = np.stack([nd.gaussian_filter(R[..., i], o["wide"]) for i in range(3)], -1) / b[..., None]; R = np.exp(R[y, x])
    xs = np.arange(int(x0), int(x1)); rows = np.interp(xs, L[:, 0], L[:, 1])[:, None] + np.arange(-6, 7); c0 = np.stack([S(xs, rows[:, i]) for i in range(13)], 1); j = c0.mean(-1).argmin(1); dark = nd.gaussian_filter1d(c0[np.arange(len(xs)), j], 3, axis=0); dark = np.stack([np.interp(V[:, 0], xs, dark[:, i]) for i in range(3)], 1) * R; fall = np.exp(-np.maximum(hid - o["behind"], 0) / o["deep"][0])[:, None]; inner = dark * fall + np.array([1.25, .85, .8]) * o["deep"][1] * (1 - fall)
    new = C * R * see[:, None] + inner * (1 - see[:, None]); a = amt[:, None]; img[y, x, :3] = np.clip(old * (1 - a) + new * a, 0, 255); Image.fromarray(img.round().astype("u1")).save(f); print("다시 칠한 화소 %d (보이는 것 %d), 바뀐 정도의 가운데 %.1f" % ((amt > 0).sum(), ((amt > .5) & (see > .5)).sum(), np.median(np.abs(new - old).mean(1)[(amt > .5) & (see > .5)])))


def p_near(Q, V, x0, x1):
    """입의 안쪽 깊은 곳과 뒤통수를 빼는 깊이의 한계(mm)."""
    return np.percentile(Q[(V[:, 0] > x0) & (V[:, 0] < x1), 2], 0) + 60


if __name__ == "__main__":
    main()
    if "--paint" in sys.argv: paint()
