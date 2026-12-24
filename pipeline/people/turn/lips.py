#!/usr/bin/env python3
"""두 입술이 만나는 선을 영상의 입술 선에 맞춘다. 색을 입히기 전에 한다.

실행: python3 pipeline/people/turn/lips.py <설정.json> <모형 폴더> <시험대 폴더>      (ear.py 다음)

얼굴의 바깥 윤곽과 살결로는 입술 사이의 선이 정해지지 않아서, 만들어진 선이 그려진 선과 어긋나 있었다. 그러면 윗입술의 색이 아랫입술의
면에 칠해지고, 빛을 받으면 입매가 끊겨 보인다. 정면의 큰 그림에서 읽은 선(첫 장의 화소)으로 윗입술의 아랫단과 아랫입술의 윗단을 함께
옮긴다. 입술의 바깥선은 그대로 두고, 그 사이를 고르게 늘리거나 줄인다. 입꼬리는 그림의 입꼬리까지 넓힌다
"""
import sys

import numpy as np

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
    bz, hz = (dict(np.load(os.path.join(work, n))) for n in ("body_t.npz", "hair.npz")); p = np.load(os.path.join(out, cams(out)))["P"][0]; L = np.array(c["line"], float); V = bz["v"].copy(); T = tp.tris[tp.tri_group == 0]; T = T[(V[T][:, :, 1].max(1) < -.05) & (V[T][:, :, 2].min(1) > 1.44) & (V[T][:, :, 2].max(1) < 1.52)]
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


if __name__ == "__main__":
    main()
