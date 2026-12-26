#!/usr/bin/env python3
"""고개를 돌릴 때 얼굴과 머리카락의 명암이 영상처럼 바뀌게 하는 작은 지도를 만든다.

실행: python3 pipeline/people/turn/angle.py <설정.json> <머리의 폴더> <영상을 푼 폴더> <glb 폴더> <게임 그림의 폴더> <angle.npz> [--measure]
오른쪽: 같은 줄에 --right를 붙이고, 영상을 푼 폴더와 CAM을 오른쪽으로 도는 영상의 것으로 준다. 오른쪽에서 본 두 층만 고친다
내보내기: python3 pipeline/people/turn/angle.py <설정.json> --write <angle.npz> <glb 폴더>      (<이름>-turn-skin.png, <이름>-turn-hair.png)

영상에서는 빛이 카메라 쪽에 붙어 있어서, 고개를 돌리면 같은 살의 밝기가 달라진다. 텍스처 한 장(ingame.py)으로는 정면과 옆을 한꺼번에 맞출 수 없고, 둘의 가운데로 어긋난 채 남는다.
그래서 정면, 44도, 80도에서 남은 차이를 넓게 번지게 해서 텍스처의 자리마다 적고, 셰이더(turn.gdshaderinc)가 카메라가 있는 각도로 그 사이를 이어서 곱한다. 인물의 오른쪽에서 볼 때에는 좌우를 뒤집은 값을 쓴다.
오른쪽으로 도는 영상이 있으면(--right) 그 값 대신 오른쪽에서 잰 값을 쓴다. 원본의 빛은 인물의 왼쪽 앞에서 들어서, 오른쪽에서 보면 코와 이마가 밝고 가까운 볼이 어둡다. 뒤집은 값은 그 반대가 된다.
넓은 명암만 담으므로 점이나 잔결은 옮겨지지 않는다. 텍스처(gain.npz, fine.npz)를 먼저 맞춘 뒤에 쌓는다. 지도를 넣고 찍은 그림으로 한두 번 되풀이한다.

설정: turn.angle = {shots [정면부터 차례로], scenes [장면들], size 지도의 한 변, soft [살, 머리카락] 번지는 폭(1024 텍스처의 화소), pattern 머리띠와 땋은 머리에서 번지는 폭, step, limit [밝기, 색조] 한계(2의 거듭제곱, 1 이하), strength 게임에서 쓰는 세기,
right {shots: 오른쪽에서 찍은 게임 그림의 이름과 견줄 장. 정면부터 차례로 셋}}
"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.dirname(HERE)]
import common  # noqa: E402
import conf  # noqa: E402
import ingame  # noqa: E402
import preview  # noqa: E402
from paint import texels  # noqa: E402

N = 1024


def yaw(z, names, inv):
    """셰이더와 같은 셈으로 본 카메라의 각도(도). 인물의 왼쪽이 +."""
    i = names.index("head"); full = np.vstack([np.array(z.d["bones"]["head"]).reshape(3, 4), [0, 0, 0, 1]]) @ inv[i]; R = full[:3, :3] / np.linalg.norm(full[:3, :3], axis=0); v = R.T @ np.array(z.d["camera"]).reshape(3, 4)[:, 2]; return float(np.degrees(np.arctan2(v[0], v[2])))


def space(X, v, w, sizes, step=1.5):
    """점마다의 값을 공간에서 번지게 한다. 텍스처에서는 얼굴과 목이 떨어져 있어서, 그림 위에서 번지게 하면 두 조각이 만나는 턱선에 경계가 선다.
    X: 점의 자리(mm), v: 값, w: 몫, sizes: 번지는 폭(mm). 좁은 폭부터 쓰고, 잰 값이 가까이에 없는 점은 넓은 폭의 값으로 잇는다."""
    lo = X.min(0) - 3 * step; n = np.ceil((X.max(0) - lo) / step).astype(int) + 4; q = (X - lo) / step; i = np.floor(q).astype(int); f = q - i; G = np.zeros((4, *n)); val = np.c_[v * w[:, None], w]
    for c in np.ndindex(2, 2, 2):
        k = np.prod(np.where(np.array(c) == 1, f, 1 - f), 1); at = tuple((i + c).T)
        for j in range(4): np.add.at(G[j], at, val[:, j] * k)
    out, left = np.zeros_like(v), np.ones(len(X))
    for s in sizes:
        B = np.stack([nd.map_coordinates(nd.gaussian_filter(g, s / step), q.T, order=1) for g in G], 1); dense = B[:, 3] * (s / step) ** 2; a = left * np.clip(dense / o_near, 0, 1); out += a[:, None] * B[:, :3] / np.maximum(B[:, 3:], 1e-6); left = left - a
    return out


o_near = 0.6                                                 # 가까이에 잰 점이 이만큼 있으면 그 폭의 값을 다 믿는다


def write(cfg, src, gdir):
    d = np.load(src); o = cfg["turn"]["angle"]; tw = os.path.join(HERE, "..", "..", "..", cfg["export"]["tone"].get("twin", "-")); lin = lambda a: np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
    for nm in ("skin", "hair"):
        m = d[nm]; s = o["size"]; f = N // s; m = m.reshape(5, s, f, s, f, 3).mean((2, 4)) if m.shape[1] == N else m.copy()
        if nm + ".hid" in d.files: h = d[nm + ".hid"][..., None]; m[2] = m[2] * (1 - h) + m[1] * h
        if os.path.exists(tw) and "right" not in d.files:      # 오른쪽은 왼쪽을 뒤집은 모습이 되게 한다. 완성된 텍스처를 읽으므로 색을 쓴 다음에 돌린다
            import twin
            m = twin.other_side(m, lin(np.asarray(Image.open(os.path.join(gdir, "%s-%s.png" % (cfg["name"], nm))).convert("RGB")) / 255.), np.load(tw), nm, o.get("pair_soft", 2.0))
        Image.fromarray((128 + 127 * np.clip(m, -1, 1)).round().astype("u1").reshape(5 * s, s, 3)).save(os.path.join(gdir, "%s-turn-%s.png" % (cfg["name"], nm)))
    p = os.path.join(gdir, "%s-day.json" % cfg["name"]); q = json.load(open(p)); q["look"]["turn_at"] = [*d["at"].round(1).tolist(), o["strength"]]; json.dump(q, open(p, "w"), ensure_ascii=False); print("각도의 지도", d["at"].round(1).tolist())


def main():
    a = [q for q in sys.argv[1:] if not q.startswith("--")]; cfg = conf.load(a[0])
    if "--write" in sys.argv: return write(cfg, a[1], a[2])
    head, vid, gdir, shots, dst = a[1:6]; o = cfg["turn"]["angle"]; A = cfg["atlas"]["skin"]; name = cfg["name"]; pr, names, inv = ingame.read_glb(os.path.join(gdir, "%s-day.glb" % name)); cams = np.load(os.environ["CAM"])["P"]; frames = cfg["turn"]["ingame"]["shots"]; side = "--right" in sys.argv; order_ = o["right"]["shots"] if side else {k: frames[k] for k in o["shots"]}
    P, _, T, UV, K, _ = preview.load(cfg, head); P = P * 1e3; tools = common.GL(N, N, 1); order = ("skin", "hair", "cloth", "lash", "strand"); F0, U0, base = [], [], 0
    for k in order: q = pr[k]; F0.append(q["t"] + base); U0.append(q["uv"][q["t"]] if q["uv"] is not None else np.zeros((len(q["t"]), 3, 2))); base += len(q["v"])
    K0m = np.repeat([0, 1, 2, 3, 1], [len(f) for f in F0]); K0 = np.repeat([0, 1, 0, 0, 1], [len(f) for f in F0]); F0, U0 = np.concatenate(F0), np.concatenate(U0); tile = lambda uv: (uv.mean(1) * A["size"] > np.array(A["eye"][:2])).all(1)
    jobs = [("skin", (K == 0) & ~tile(UV), (K0m == 0) & ~tile(U0)), ("hair", K == 1, K0m == 1)]; texB = [texels(tools, UV[q[1]], N) for q in jobs]; texG = [texels(tools, U0[q[2]], N) for q in jobs]; pic = lambda f: np.asarray(Image.open(f).convert("RGBA"))
    glb = common.GL(); glb.texture("hair", pic(os.path.join(head, "hair.png"))); old = np.load(dst) if os.path.exists(dst) else {}; at = []; res = {q[0]: [] for q in jobs}; seen = {q[0]: [] for q in jobs}
    for sh, f in order_.items():
        im = ingame.lin(common.frame(vid, f) / 255); Q = common.proj(P, cams[f]); ref = [ingame.view(glb, Q, T, UV, K, np.nonzero(q[1])[0], t, im, 1 / cams[f][3]) for q, t in zip(jobs, texB)]; S = {q[0]: [0, 0] for q in jobs}; angles = []
        for sc in o["scenes"]:
            png = os.path.join(shots, "%s-%s.png" % (sc, sh))
            if not os.path.exists(png): continue
            z = ingame.Shot(png); gls = common.GL(z.w, z.h); gls.texture("hair", pic(os.path.join(gdir, "%s-hair.png" % name))); Q = z.project(np.concatenate([z.pose(names, inv, pr[k]) for k in order])); mm = np.median(Q[:, 2]) / (z.h / 2 / np.tan(np.radians(z.d["fov"]) / 2)); angles.append(yaw(z, names, inv))
            for q, t, (rc, rw), s in zip(jobs, texG, ref, o["right"].get("soft", o["soft"]) if side else o["soft"]):
                gc, gw = ingame.view(gls, Q, F0, U0, K0, np.nonzero(q[2])[0], t, z.im, mm); w = rw * gw; b = nd.gaussian_filter(w, s); B = lambda x: nd.gaussian_filter(x * w[..., None], (s, s, 0)) / np.maximum(b, 1e-4)[..., None]; r, g = B(rc), B(gc)
                if q[0] == "hair":                          # 머리띠와 땋은 머리는 무늬가 자리에서 조금만 어긋나도 지도에 찍힌다. 네모마다 따로, 무늬보다 넓게 번지게 한다
                    for x0, y0, x1, y1, _ in ingame.apart(cfg["turn"]["ingame"]):
                        k = np.s_[y0:y1, x0:x1]; wide = o.get("pattern", 30); u = nd.gaussian_filter(w[k], wide); b[k] = np.where(w[k] > 0, np.maximum(u, .25 * (u > .02)), 0)
                        for a_, c_ in ((r, rc), (g, gc)): a_[k] = nd.gaussian_filter(c_[k] * w[k][..., None], (wide, wide, 0)) / np.maximum(u, 1e-4)[..., None]
                L = np.log2((r + 3e-3) / (g + 3e-3)); on = np.clip(b * 4, 0, 1) * (t[0] >= 0); S[q[0]][0] = S[q[0]][0] + L * on[..., None]; S[q[0]][1] = S[q[0]][1] + on
                f_ = w > .3; e = np.linalg.norm(ingame.lab(r[f_]) - ingame.lab(g[f_]), axis=1); print("%-5s %-6s %-8s 넓은 색의 차이(ΔE) 중앙 %.1f, 90%% %.1f" % (q[0], sc, sh, np.median(e), np.percentile(e, 90)))
        at.append(float(np.mean(angles)))
        for q in jobs: s, c = S[q[0]]; res[q[0]].append(s / np.maximum(c, 1e-6)[..., None]); seen[q[0]].append(np.clip(c / max(len(angles), 1), 0, 1))
    print("카메라의 각도", np.round(at, 1).tolist())
    if "--measure" in sys.argv: return
    out = {"at": old["at"] if side else np.array(at[1:]), **({"right": np.ones(1)} if side or "right" in old else {})}
    for (nm, sel, _), t in zip(jobs, texB):
        L, W = np.array(res[nm]), np.array(seen[nm]); fill = []
        for i in range(3):                                   # 이 각도에서 안 보인 자리는 가까운 각도의 값을 쓴다
            near = [k for k in sorted(range(3), key=lambda k: abs(k - i)) if k != i]; v, h = L[i] * W[i][..., None], W[i].copy()
            for k in near: u = W[k] * (1 - h); v = v + L[k] * u[..., None]; h = h + u
            s = nd.gaussian_filter(h, 10); v = v + (1 - h)[..., None] * np.clip(s * 3, 0, 1)[..., None] * nd.gaussian_filter(v, (10, 10, 0)) / np.maximum(s, 1e-4)[..., None]; fill.append(v)
        fill = np.array(fill); tid, bc = t; y, x = np.nonzero(tid >= 0); X = (P[T[sel][tid[y, x]]] * bc[y, x][..., None]).sum(1); j = cKDTree(X).query(X * [-1, 1, 1] + [2 * float(cfg["turn"]["ingame"].get("mid", 4.4)), 0, 0])[1]; five = []
        for i, flip in ((2, 0), (1, 0)) if side else ((2, 1), (1, 1), (0, 0), (1, 0), (2, 0)):
            v = fill[i]
            if nm == "skin": u = np.zeros_like(v); up = X[:, 2] > float(cfg["turn"]["ingame"].get("from", 1370)) - 40; u[y[up], x[up]] = space(X[up], L[i][y[up], x[up]], W[i][y[up], x[up]], o.get("near", [3.5, 8, 18])); v = u      # 팔과 손까지 넣으면 공간의 격자가 열 배로 커진다
            if flip: u = np.zeros_like(v); u[y, x] = v[y[j], x[j]]; v = u
            on = np.zeros((N, N)); on[y, x] = 1; v = nd.gaussian_filter(v * on[..., None], (3, 3, 0)) / np.maximum(nd.gaussian_filter(on, 3), 1e-3)[..., None]; five.append(v)
        if side: five += [np.zeros_like(five[0])] * 3
        elif "right" in old: five[:2] = [np.zeros_like(five[0])] * 2
        k = (old[nm].repeat(N // old[nm].shape[1], 1).repeat(N // old[nm].shape[2], 2) if nm in old else 0) + o["step"] * np.array(five); m = k.mean(-1, keepdims=True); k = np.clip(m, -o["limit"][0], o["limit"][0]) + np.clip(k - m, -o["limit"][1], o["limit"][1]); s, f = o["size"], N // o["size"]; on = (tid >= 0).astype(float); n_ = nd.uniform_filter(on, f)[f // 2::f, f // 2::f]
        if side:                                             # 정면에서 안 보이는 오른쪽 자리. 내보낼 때 정면의 층을 옆의 층으로 잇는다
            v = np.zeros((N, N)); v[y, x] = (1 - np.clip(nd.gaussian_filter(W[0], 4)[y, x] * 1.4, 0, 1)) * (X[:, 0] < float(cfg["turn"]["ingame"].get("mid", 4.4))) * (X[:, 2] > float(cfg["turn"]["ingame"].get("from", 1370)) - 40); out[nm + ".hid"] = v.reshape(s, f, s, f).max((1, 3)).astype("f4")
        elif nm + ".hid" in old: out[nm + ".hid"] = old[nm + ".hid"]
        out[nm] = k.reshape(5, s, f, s, f, 3).mean((2, 4)).astype("f4"); print(nm, "배율의 크기(2의 거듭제곱) 평균", np.abs(out[nm]).mean((1, 2, 3)).round(3).tolist())
    np.savez_compressed(dst, **out); print("저장", dst, os.path.getsize(dst) // 1024, "KB")


if __name__ == "__main__":
    main()
