#!/usr/bin/env python3
"""영상에 찍히지 않은 오른쪽의 완성된 색을, 다 맞춘 왼쪽에서 뒤집어 옮기는 지도를 만든다.

실행: python3 pipeline/people/turn/twin.py <설정.json> <모형 폴더> <twin.npz>      (canthus.py와 lash.py 뒤. export.py가 텍스처의 마지막에 쓴다)

mirror.py는 그때까지 칠한 색을 한 번 옮길 뿐이다. 그 뒤의 단계(턱 밑, 눈꺼풀, 게임 화면으로 되먹인 배율)는 영상에 찍힌 왼쪽만 좋아지게 해서, 오른쪽의 관자놀이와
귀에 얼룩이 남고 볼이 주황색이 되고 목이 갈색이었다. 사용자가 "그 반대쪽 얼굴은 완성도가 좀 떨어지는 것 같기도 해"라고 했다 (2026-12-26).
그래서 색을 모두 맞춘 다음에 옮긴다. 정면 사진에서 보이는 자리는 그대로 두어 정면의 닮음을 지킨다.
살은 틀의 좌우 짝(정점의 짝)으로, 목 옆의 머리와 흘러내린 머리는 격자의 좌우 짝으로 잇는다. 머리띠와 뒷머리는 옮기지 않는다.
땋은 머리는 두 쪽의 가닥이 다른 자리에서 갈라지므로, 가닥의 마디를 맞춘 표(rows)로 길이 방향의 자리를 바꿔서 옮긴다. 정면에서 보이는 윗부분은 사진의 가닥을 그대로 둔다.
설정: turn.twin = nose [옮기기 시작하는 면의 방향, 다 옮긴 방향](도), [높이의 범위], [축에서의 너비, 앞뒤의 끝](m), flank [코의 가운데에서 이만큼 멀면 면의 방향에 상관없이 옮기기 시작하는 거리, 다 옮긴 거리](m), axis [머리의 축 x, y](m), skin [옮기기 시작하는 각, 다 옮긴 각](정면 0도, 오른쪽 옆 90도), hair, fall [시작, 다 옮긴, 줄이기 시작, 끝나는 각], from [옮기지 않는 높이, 다 옮기는 높이](m, 손은 옮기지 않는다), size [살, 머리카락, 고개를 돌릴 때의 지도]의 한 변
turn.twin.braid = rows [[오른쪽의 자리, 왼쪽의 자리], ...](정수리 0, 귀 뒤 1), down [옮기기 시작하는 자리, 다 옮긴 자리], back [[자리의 시작, 끝], [머리띠 쪽 0에서 뒤쪽 1까지의 시작, 끝]](그보다 위에서도 옮기는 뒤쪽 면)
"""
import os
import sys

import numpy as np
from scipy import ndimage as nd
from scipy.spatial import cKDTree

from common import GL
import conf
from paint import texels

M = np.array([-1.0, 1.0, 1.0])
step = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / max(b - a, 1e-6), 0, 1))


def main():
    cfg = conf.load(sys.argv[1]); work, dst = sys.argv[2:4]; o = cfg["turn"]["twin"]; b, h, tx = (np.load(os.path.join(work, n), allow_pickle=True) for n in ("body_t.npz", "hair.npz", "tex.npz")); out = {}
    ang = lambda X: np.degrees(np.arctan2(-(X[:, 0] - o["axis"][0]), -(X[:, 1] - o["axis"][1])))
    def weight(X, a): p = ang(X); p = np.where(p < -90, p + 360, p); return step(p, a[0], a[1]) * (1 - step(p, a[2], a[3]) if len(a) > 2 else 1) * (X[:, 0] < o["axis"][0])
    def keep(nm, n, y, x, q, w): k = w > .002; out.update({nm + ".at": np.stack([y[k], x[k]], 1).astype("u2"), nm + ".from": np.diff(((q[k] * n - .5) * 16).round().astype("i4"), axis=0, prepend=0).astype("i4"), nm + ".w": w[k].astype("f2"), nm + ".n": n}); print("%s: 옮기는 화소 %d, 다 옮기는 화소 %d" % (nm, k.sum(), (w > .99).sum()))
    # 살
    v0, V = b["v0"], b["v"]; pair = cKDTree(v0).query(v0 * M)[1]; t, uv = tx["skin_t"], tx["skin_uv"]; key = {tuple(sorted(a)): i for i, a in enumerate(t.tolist())}; tw = np.full(len(t), -1); co = np.zeros((len(t), 3), int)
    for i, a in enumerate(pair[t].tolist()):
        j = key.get(tuple(sorted(a)), -1); tw[i] = j
        if j >= 0: q = t[j].tolist(); co[i] = [q.index(z) for z in a]
    n = o["size"][0]; td, bc = texels(GL(n, n, 1), uv, n); out["skin.in"] = np.packbits(td >= 0); y, x = np.nonzero(td >= 0); s = td[y, x]; k = (tw[s] >= 0) & (tw[s] != s); y, x, s = y[k], x[k], s[k]; w3 = bc[y, x]; X = (V[t[s]] * w3[..., None]).sum(1)
    e = cfg["atlas"]["skin"]["eye"]; r = n / cfg["atlas"]["skin"]["size"]; eye = (x >= e[0] * r) & (x < (e[0] + e[2]) * r) & (y >= e[1] * r) & (y < (e[1] + e[2]) * r); hand = step(X[:, 2], *o["from"]) * (np.abs(X[:, 0]) < .25)      # 눈알의 그림은 두 눈이 함께 쓴다. 높이로 뚝 끊으면 깃 위의 살에 색의 단이 졌다
    w = weight(X, o["skin"])
    if "nose" in o:                                          # 콧방울과 코의 옆면: 자리는 정면에 가깝지만 면이 옆을 보아서 정면 사진에 비스듬히 스쳐 찍혔다. 면이 오른쪽을 보는 만큼 옮긴다
        (a0, a1), (z0, z1), (wide, deep) = o["nose"]; N = np.zeros_like(V); g = np.cross(V[t[:, 1]] - V[t[:, 0]], V[t[:, 2]] - V[t[:, 0]])
        for c in range(3): np.add.at(N, t[:, c], g)
        N = (N[t[s]] * w3[..., None]).sum(1); N *= np.sign((N * (X - [0, 0, X[:, 2].mean()])).sum()); f = np.degrees(np.arctan2(-N[:, 0], -N[:, 1])); r = step(X[:, 2], z0, z0 + .006) * (1 - step(X[:, 2], z1 - .012, z1)) * (1 - step(o["axis"][0] - X[:, 0], wide - .006, wide)) * (X[:, 1] < deep) * (X[:, 0] < o["axis"][0])
        w = np.maximum(w, np.maximum(step(f, a0, a1), step(o["axis"][0] - X[:, 0], *o["flank"]) if "flank" in o else 0) * r)      # 콧방울과 볼 사이의 골은 앞이나 안쪽을 보므로, 가운데에서 먼 만큼도 옮긴다
    keep("skin", n, y, x, (uv[tw[s][:, None], co[s]] * w3[..., None]).sum(1), w * ~eye * hand)
    n = o["size"][2]; td, bc = texels(GL(n, n, 1), uv, n); y, x = np.nonzero(td >= 0); s = td[y, x]; k = tw[s] >= 0; y, x, s = y[k], x[k], s[k]; X = (V[t[s]] * bc[y, x][..., None]).sum(1); k = (X[:, 2] > o["from"][0]) & (np.abs(X[:, 0]) < .25); y, x, s = y[k], x[k], s[k]
    out.update({"skin.pair.n": n, "skin.pair.at": np.stack([y, x], 1).astype("u2"), "skin.pair.from": ((uv[tw[s][:, None], co[s]] * bc[y, x][..., None]).sum(1) * n - .5).astype("f4")})      # 고개를 돌릴 때의 지도(angle.py)가 쓰는, 두 쪽 모두의 짝
    # 머리카락
    n = o["size"][1]; gl = GL(n, n, 1); out["hair.in"] = np.packbits(texels(gl, np.concatenate([tx[q] for q in tx.files if not q.startswith("skin")]), n)[0] >= 0); Y, XX, Q, W = [], [], [], []
    t, v, uv = h["front.t"], h["front.v"], tx["front.uv"]; c = len(t) // 2; td, bc = texels(gl, uv[c:], n); y, x = np.nonzero(td >= 0); s = td[y, x]; w3 = bc[y, x]; X = (v[t[c:][s]] * w3[..., None]).sum(1); assert (t[c:] == t[:c, ::-1] + len(v) // 2).all(), "앞머리의 왼쪽과 오른쪽의 격자가 다르다"
    Y.append(y); XX.append(x); Q.append((uv[:c][s][:, ::-1] * w3[..., None]).sum(1)); W.append(weight(X, o["front"]))
    t, v, uv = h["fall.t"], h["fall.v"], tx["fall.uv"]; m = int(np.prod(cfg["turn"]["front"]["grid"]))
    for k in ((t < m).all(1), (t >= m).all(1)):      # 바깥 면과 안쪽 면. 격자가 좌우로 고르므로 그림의 가로만 뒤집는다
        lo, hi = uv[k].reshape(-1, 2).min(0), uv[k].reshape(-1, 2).max(0); td, bc = texels(gl, uv[k], n); y, x = np.nonzero(td >= 0); s = td[y, x]; X = (v[t[k][s]] * bc[y, x][..., None]).sum(1)
        Y.append(y); XX.append(x); Q.append(np.stack([lo[0] + hi[0] - (x + .5) / n, (y + .5) / n], 1)); W.append(weight(X, o["fall"]))
    if "braid" in o:                                         # 땋은 머리: 두 쪽의 격자가 같으므로 가로는 그대로, 길이 방향은 마디의 표로
        q = o["braid"]; (la, lb), (ra, rb) = ((u.min(0), u.max(0)) for u in (tx[g + ".uv"].reshape(-1, 2) for g in ("braid_l", "braid_r"))); y, x = np.nonzero(texels(gl, tx["braid_r.uv"], n)[0] >= 0); u, w = ((np.stack([x, y], 1) + .5) / n - ra).T / (rb - ra)[:, None]; rows = np.array(q["rows"], float)
        Y.append(y); XX.append(x); Q.append(la + np.stack([u, np.interp(w, rows[:, 0], rows[:, 1])], 1) * (lb - la)); W.append(np.maximum(step(w, *q["down"]), step(w, *q["back"][0]) * step(u, *q["back"][1])))
    n2 = o["size"][2]; gl = GL(n2, n2, 1); P, F = [], []; t, uv = h["front.t"], tx["front.uv"]; c = len(t) // 2; td, bc = texels(gl, uv, n2); y, x = np.nonzero(td >= 0); s = td[y, x]; P.append(np.stack([y, x], 1)); F.append((uv[(s + c) % (2 * c)][:, ::-1] * bc[y, x][..., None]).sum(1)); t, uv = h["fall.t"], tx["fall.uv"]
    for k in ((t < m).all(1), (t >= m).all(1)): lo, hi = uv[k].reshape(-1, 2).min(0), uv[k].reshape(-1, 2).max(0); y, x = np.nonzero(texels(gl, uv[k], n2)[0] >= 0); P.append(np.stack([y, x], 1)); F.append(np.stack([lo[0] + hi[0] - (x + .5) / n2, (y + .5) / n2], 1))
    out.update({"hair.pair.n": n2, "hair.pair.at": np.concatenate(P).astype("u2"), "hair.pair.from": (np.concatenate(F) * n2 - .5).astype("f4")})
    keep("hair", n, *(np.concatenate(z) for z in (Y, XX, Q, W))); np.savez_compressed(dst, **out); print("저장", dst, os.path.getsize(dst) // 1024, "KB")


def other_side(m, tex, z, nm, soft):
    """고개를 돌릴 때의 지도 m(다섯 층: 오른쪽 옆, 오른쪽 비스듬히, 정면, 왼쪽 비스듬히, 왼쪽 옆)의 오른쪽 두 층을, 왼쪽에서 본 모습을 그대로 뒤집은 모습이 되게 셈한다.
    정면 사진에서 온 색은 두 쪽이 다르므로(볼의 붉은 기, 코의 옆), 그 차이까지 넓게 번지게 해서 층에 더한다. tex: 완성된 텍스처(선형의 색)."""
    n = int(z[nm + ".pair.n"]); f = tex.shape[0] // n; B = tex[..., :3].reshape(n, f, n, f, 3).mean((1, 3)); y, x = z[nm + ".pair.at"].astype(int).T; q = z[nm + ".pair.from"].T[::-1]; on = np.zeros((n, n)); on[y, x] = 1; d = np.maximum(nd.gaussian_filter(on, soft), 1e-3)[..., None]
    see = lambda a: np.stack([nd.map_coordinates(a[..., c], q, order=1, mode="nearest") for c in range(3)], 1); r = np.zeros((n, n, 3)); r[y, x] = np.log2((see(B) + .004) / (B[y, x] + .004)); r = nd.gaussian_filter(r, (soft, soft, 0)) / d
    for a, b in ((1, 3), (0, 4)): u = m[a].copy(); u[y, x] = see(m[b]) + r[y, x]; m[a] = np.where(on[..., None] > 0, u, m[a])
    print(nm, "두 쪽의 색의 차이(2의 거듭제곱) 중앙 %.2f, 90%% %.2f" % tuple(np.percentile(np.abs(r[y, x]), [50, 90]))); return m


def apply(a, z, nm, pad=8):
    """완성된 텍스처 a(0~1, 투명도까지)에 지도 z를 쓴다. 조각의 바깥은 옮긴 화소로 이어 칠해서, 작게 줄인 그림(밉맵)에서 옛 색이 새지 않게 한다."""
    n = int(z[nm + ".n"]); assert a.shape[0] == n, (nm, a.shape, n); y, x = z[nm + ".at"].astype(int).T; q = (np.cumsum(z[nm + ".from"], 0) / 16).T[::-1]; w = z[nm + ".w"].astype("f4"); src = a.copy()
    for c in range(a.shape[2]): a[y, x, c] = src[y, x, c] * (1 - w) + nd.map_coordinates(src[..., c], q, order=1, mode="nearest") * w
    on = np.zeros((n, n), bool); on[y, x] = True; d, (iy, ix) = nd.distance_transform_edt(~on, return_indices=True); k = (d > 0) & (d < pad) & ~np.unpackbits(z[nm + ".in"])[:n * n].reshape(n, n).astype(bool); a[k] = a[iy[k], ix[k]]; return a


if __name__ == "__main__":
    main()
