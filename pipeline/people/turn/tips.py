#!/usr/bin/env python3
"""흘러내린 머리의 아래쪽을 옷 입은 사진에 맞춘다. 색과 오린 모양(투명도)을 뒤와 왼쪽의 사진에서 그대로 가져온다.

실행: python3 pipeline/people/turn/tips.py <설정.json> <옷 입은 작업 폴더>      (stand.py와 fringe.py 다음, cloth.py 앞에 한 번만)
결과: hair.png, hair.npz, tex.npz

- 머리끝은 가는 다발이 물결치며 겹친 모양이라, 톱니처럼 자른 판으로는 성기고 뾰족해 보인다. 사진에서 머리카락은 옷과 띠보다 뚜렷이 노래서(b*) 깨끗이 오려진다.
- 등을 보는 면은 뒤의 사진을, 옆을 보는 면은 왼쪽 사진을 읽는다. 오른쪽 옆은 사진이 없어서 왼쪽을 뒤집어 읽는다 (Claude가 정한 결정).
- 사진과 모형의 빛이 다르므로, 위쪽의 겹치는 띠에서 두 색의 비를 재서 맞춘다.
설정 turn.tips: from(사진으로 바꾸기 시작하는 [시작, 끝] 높이, m), key(머리카락으로 보는 b*의 [시작, 끝]), back(등 쪽으로 보는 법선의 [시작, 끝]), side(옆 사진의 모양을 쓰기 시작하는 [시작, 끝] 몫), near([번짐, 시작, 끝]: 뒤의 사진에서 머리카락 가까이로 보는 몫), over(이 높이부터 위는 뒤의 사진과 상관없이 옆 사진을 따른다 [시작, 끝], m), slim([좁히는 몫, 높이의 시작과 끝, 앞뒤의 시작과 끝]), press([높이, 등 쪽으로 들이는 거리] 목록, m. 옆모습의 뒤쪽 선을 맞춘다), inner(안쪽 면을 이 높이까지만 남긴다), match(색을 맞추는 띠의 [아래, 위] 높이), low(판의 아랫단을 이 높이까지 늘인다), cards(옆모습의 두께를 내는 세로판: x(놓는 자리들), z(위, 아래), y(앞, 뒤), n(나누는 수), gap(등 쪽 판과의 틈), shade(밝기), rows(그림 자리로 비우는 판의 아랫줄 수)), tufts(이 높이보다 아래로 내려온 다발은 뺀다)
"""
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.dirname(HERE)]
from common import GL, nd  # noqa: E402
from score import lab  # noqa: E402
import cloth_texture as CT  # noqa: E402
import conf  # noqa: E402
import raster as R  # noqa: E402
from paint import texels  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE))); smooth = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


def cut(path, key):
    """사진에서 머리카락의 몫과, 옷의 색을 걷어 낸 머리카락의 색."""
    a = np.asarray(Image.open(path).convert("RGB")).astype("f4"); q = lab(a); k = q[..., 2] - np.maximum(q[..., 1] - 17, 0) * 1.5; raw = smooth(nd.gaussian_filter(k, .5), *key); al = np.maximum(raw, smooth(nd.gaussian_filter(raw, 3.5), .6, .85)); l, m = nd.label(al < .5); ring = np.bincount(l.ravel()) < 500; ring[0] = False; al = np.where(ring[l], 1, al)      # 어두운 가닥에 난 구멍: 작거나 머리카락에 완전히 둘러싸이면 메운다
    pure = nd.binary_erosion(k > key[1] + 2, iterations=1); F, s = 0, 0
    for r, w in ((1, 1), (3, .05), (9, .003)): g = nd.gaussian_filter(pure.astype("f4"), r); F = F + w * np.stack([nd.gaussian_filter(np.where(pure, a[..., j], 0), r) for j in range(3)], -1); s = s + w * g
    F = F / (s + 1e-9)[..., None]; odd = np.maximum(smooth(-q[..., 2], -9, -3), smooth(q[..., 1], 20, 26))[..., None]; hole = a * (1 - odd) + F * np.array([.5, .42, .34]) * odd; k = smooth(al - raw, .1, .5)[..., None]; return al, np.where((raw > .85)[..., None], a, F) * (1 - k) + hole * k      # 메운 구멍은 사진의 어두운 가닥을 그대로 쓰고, 옷의 색이 비친 자리만 그늘진 머리카락의 색으로 바꾼다


def cards(cfg, o, hz, tx, img, V, T, half, src, gain, A):
    """등 쪽 판의 안쪽에 앞뒤 방향으로 판을 세워서 옆에서 본 두께를 낸다. 세 판이 그림 하나를 함께 쓴다."""
    c = o["cards"]; n = img.shape[0]; al, col = src; uv = hz["fall.uv"][:half]; nu = 1 + int(np.argmax(np.abs(np.diff(uv[:, 1])) > 1e-6)); nr = half // nu; O = V[:half].reshape(nr, nu, 3); W, H = 2304, 1728
    q = tx["fall.uv"][T.max(1) < half]; x0, x1 = q[..., 0].min() * n, q[..., 0].max() * n; y0 = q[..., 1].max() * n + 8; y1 = n - 9; zz = np.linspace(*c["z"], c["n"][0]); yy = np.linspace(*c["y"], c["n"][1]); x1 = min(x1, x0 + 1100)
    yi, xi = np.mgrid[int(y0):int(y1) + 1, int(x0):int(x1) + 1]; z = c["z"][0] + (xi + .5 - x0 - 3) / (x1 - x0 - 6) * (c["z"][1] - c["z"][0]); y = c["y"][0] + (yi + .5 - y0 - 3) / (y1 - y0 - 6) * (c["y"][1] - c["y"][0]); X = np.stack([np.zeros(z.size), y.ravel(), z.ravel()], 1); p = R.project(CT.Views.persp(A, X, "left"), "left", W, H, cfg["height"]); look = lambda im: nd.map_coordinates(im, [p[:, 1], p[:, 0]], order=1, mode="nearest").reshape(z.shape)
    a = look(al) * smooth(-z, -c["z"][0], -c["z"][0] + .03); img[yi, xi, :3] = np.stack([look(col[..., k]) for k in range(3)], -1) * gain * c["shade"]; img[yi, xi, 3] = a * 255; print("세로판의 그림 %d×%d, 머리카락 %.0f%%" % (xi.shape[1], xi.shape[0], 100 * a.mean()))
    m = len(hz["fringe.v"]); PV, PT, PU = [hz["fringe.v"]], [hz["fringe.t"]], [tx["fringe.uv"]]; nz, ny = c["n"]; I = np.arange(nz * ny).reshape(nz, ny); t = np.concatenate([np.stack([I[:-1, :-1], I[1:, :-1], I[1:, 1:]], -1).reshape(-1, 3), np.stack([I[:-1, :-1], I[1:, 1:], I[:-1, 1:]], -1).reshape(-1, 3)])
    wing = c.get("wing", {}); m0 = c["z"]      # wing: 등 쪽 판의 바깥에 세워서 옆에서 어깨끈을 덮는 판. x, z, 등 쪽 판의 깊이를 읽는 자리(at)
    for x in c["x"] + [k * wing["x"] for k in ((1, -1) if wing else ())]:
        far = bool(wing) and abs(x) == wing["x"]; zz = np.linspace(*(wing["z"] if far else m0), nz)
        S = np.array([np.interp(np.sign(x) * wing["at"] if far else x, O[r][np.argsort(O[r][:, 0]), 0], O[r][np.argsort(O[r][:, 0]), 1]) for r in range(nr)]); Z = O[:, nu // 2, 2]; lim = np.interp(-zz, -Z, S) - c["gap"]; Y = np.minimum(yy[None], lim[:, None]); P = np.stack([np.full(Y.shape, x), Y, np.repeat(zz[:, None], ny, 1)], -1).reshape(-1, 3)      # 등 쪽 판보다 뒤로 나오는 부분은 판의 안쪽에 접어 붙인다
        u = np.stack([(x0 + 3 + (zz[:, None] - c["z"][0]) / (c["z"][1] - c["z"][0]) * (x1 - x0 - 6)) * np.ones(ny), y0 + 3 + (Y - c["y"][0]) / (c["y"][1] - c["y"][0]) * (y1 - y0 - 6)], -1).reshape(-1, 2) / n; PV.append(P.astype("f4")); PT.append(t + m); PU.append(u[t]); m += len(P)
    hz["fringe.v"], hz["fringe.t"], tx["fringe.uv"] = np.concatenate(PV), np.concatenate(PT).astype(hz["fringe.t"].dtype), np.concatenate(PU).astype(tx["fringe.uv"].dtype)


def main():
    cfg = conf.load(sys.argv[1]); work = sys.argv[2]; o = cfg["turn"]["tips"]; hz = dict(np.load(os.path.join(work, "hair.npz"), allow_pickle=True)); tx = dict(np.load(os.path.join(work, "tex.npz"))); f = os.path.join(work, "hair.png"); img = np.asarray(Image.open(f).convert("RGBA")).astype("f4"); n = img.shape[0]
    if "tips" in hz: sys.exit("이미 머리끝을 맞췄다. stand.py부터 다시 돌린다")
    V = hz["fall.v"].astype(float); T = hz["fall.t"]; grid = int(hz["fall.grid"]); half = grid // 2; inn = hz["fall.inner"][T].min(1) > .5; tuft = T.min(1) >= grid; W, H = 2304, 1728
    if "tufts" in o:                                         # 아래로 삐져나온 다발을 뺀다
        from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components
        E = np.concatenate([T[tuft][:, [0, 1]], T[tuft][:, [1, 2]]]); lb = connected_components(coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(len(V), len(V))), directed=False)[1]; low = np.full(lb.max() + 1, np.inf); np.minimum.at(low, lb, V[:, 2]); drop = tuft & (low[lb[T[:, 0]]] < o["tufts"]); print("뺀 다발 %d / %d" % (len(np.unique(lb[T[drop][:, 0]])), len(np.unique(lb[T[tuft][:, 0]])))); T = T[~drop]; tx["fall.uv"] = tx["fall.uv"][~drop]; inn, tuft = inn[~drop], tuft[~drop]; hz["fall.t"] = T
    low = (hz["fall.inner"][T].max(1) > .5) & (T.min(1) < grid) & (V[T][..., 2].max(1) < o["inner"]); T = T[~low]; tx["fall.uv"] = tx["fall.uv"][~low]; inn, tuft = inn[~low], tuft[~low]; hz["fall.t"] = T      # 오린 틈으로 비치는 안쪽 면의 아랫부분을 뺀다
    z0 = V[:half, 2].min(); top = o["from"][1]; k = (V[:, 2] < top) & (np.arange(len(V)) < grid); V[k, 2] = top - (top - V[k, 2]) * (top - o["low"]) / (top - z0); V[k, 1] -= np.interp(-V[k, 2], -np.array(o["press"])[:, 0], np.array(o["press"])[:, 1]) * smooth(V[k, 1], .125, .15); 
    if "slim" in o: a, z0, z1, y0, y1 = o["slim"]; V[:, 0] *= 1 - a * smooth(V[:, 2], z0, z1) * smooth(V[:, 1], y0, y1)      # 땋은 관이 뒤에서도 양옆으로 드러나게, 관 뒤의 머리카락을 좁힌다
    hz["fall.v"] = V.astype("f4")
    nu = 1 + int(np.argmax(np.abs(np.diff(hz["fall.uv"][:half, 1])) > 1e-6)); nr = half // nu; foot = (T.min(1) < half) & (T.max(1) >= (nr - o["cards"]["rows"]) * nu) & (T.max(1) < half); keep = ~foot; T, inn, tuft = T[keep], inn[keep], tuft[keep]; tx["fall.uv"] = tx["fall.uv"][keep]; hz["fall.t"] = T      # 판의 맨 아래 몇 줄은 비워서 세로판의 그림 자리로 쓴다
    out = ~inn & ~tuft; t = T[out]; N = R.vnormals(V, t); N = np.where(np.isfinite(N), N, 0); td, bc = texels(GL(n, n, 1), tx["fall.uv"][out], n); y, x = np.nonzero(td >= 0); q = t[td[y, x]]; w = bc[y, x][..., None]; X = (V[q] * w).sum(1); M = (N[q] * w).sum(1); ok = X[:, 2] < max(o["from"][0], o["match"][1]) + .01; y, x, X, M = y[ok], x[ok], X[ok], M[ok]; M /= np.linalg.norm(M, axis=1)[:, None] + 1e-9
    class A: cam = cfg["cloth"]["camera"]
    G, S_ = {}, {}
    for v in ("back", "left"):
        al, col = cut(os.path.join(ROOT, cfg["cloth"]["images"][v]), o["key"]); Y = np.column_stack([np.abs(X[:, 0]), X[:, 1:]]) if v == "left" else X; c = R.project(CT.Views.persp(A, Y, v), v, W, H, cfg["height"]); look = lambda im: nd.map_coordinates(im, [c[:, 1], c[:, 0]], order=1, mode="nearest"); G[v] = look(al), np.stack([look(col[..., j]) for j in range(3)], 1), look(smooth(nd.gaussian_filter(al, o["near"][0]), *o["near"][1:])); S_[v] = al, col
    b = smooth(M[:, 1], *o["back"]); old = img[y, x, :3]; band = (X[:, 2] > o["match"][0]) & (X[:, 2] < o["match"][1]); g = {}
    for v, k in (("back", b > .8), ("left", b < .2)):
        for s in (1, -1) if v == "left" else (0,):
            j = band & k & (G[v][0] > .9) & ((X[:, 0] * s > 0) | (s == 0)) & (old[:, 0] - old[:, 2] > 30); g[v, s] = np.median(old[j], 0) / np.median(G[v][1][j], 0) if j.sum() > 200 else np.ones(3); print(v, s, "색을 맞추는 비", g[v, s].round(2), "화소", int(j.sum()))
    gl = np.where((X[:, 0] > 0)[:, None], g["left", 1], g["left", -1]); C = G["back"][1] * g["back", 0] * b[:, None] + G["left"][1] * gl * (1 - b)[:, None]; e = smooth(1 - b, *o["side"]); al = G["back"][0] * (1 - e) + G["left"][0] * np.maximum(G["back"][2], smooth(X[:, 2], *o["over"])) * e      # 옆을 보는 면은 옆 사진을 따르되, 뒤의 사진에 머리카락이 없는 자리에서는 지운다. 그러지 않으면 뒤에서 가는 테두리가 보인다
    k = 1 - smooth(X[:, 2], *sorted(o["from"])); img[y, x, :3] = old + (C - old) * k[:, None]; img[y, x, 3] = np.where(k > .5, al * 255, img[y, x, 3]); print("사진으로 바꾼 화소 %d, 그 가운데 머리카락 %.0f%%" % ((k > .5).sum(), 100 * al[k > .5].mean()))
    cards(cfg, o, hz, tx, img, V, T, half, S_["left"], (g["left", 1] + g["left", -1]) / 2, A)
    hz["tips"] = np.array(1); np.savez(os.path.join(work, "hair.npz"), **hz); np.savez(os.path.join(work, "tex.npz"), **tx); Image.fromarray(img.round().clip(0, 255).astype("u1")).save(f)


if __name__ == "__main__":
    main()
