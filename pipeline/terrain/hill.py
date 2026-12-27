"""농장을 둘러싼 비탈의 높이를, 게임이 그리는 삼각형에서 4 m 간격으로 잰다 (#30, Claude가 정한 결정).

    python3 pipeline/terrain/hill.py    # 이미 구운 결과(pipeline/results/terrain)에 덧붙인다

게임은 걸을 수 있는 땅 밖의 높이를 32 m 격자에서 찾았다. 그려지는 메시와 몇 m씩 달라서, 게임이 비탈에 심는 나무와 덤불이 땅에
묻히거나 떠 있었다. 집 쪽 벽의 아래쪽만 고운 격자를 하나 더 둔다. 그려지는 땅은 바꾸지 않는다.
"""
import json
import os

import numpy as np

X0, X1, Z0, Z1, STEP = -300.0, 540.0, -500.0, -60.0, 4.0


def grid(chunks):
    """chunks: (꼭짓점, 삼각형)의 목록. 돌려주는 값은 (높이 [nz, nx], 삼각형이 없는 칸의 수)"""
    nx, nz = int((X1 - X0) / STEP) + 1, int((Z1 - Z0) / STEP) + 1
    out = np.full((nz, nx), -np.inf)
    for pos, tris in chunks:
        P = np.asarray(pos, float)[np.asarray(tris).reshape(-1, 3)]
        lo, hi = P.min(1), P.max(1)
        P = P[(hi[:, 0] >= X0) & (lo[:, 0] <= X1) & (hi[:, 2] >= Z0) & (lo[:, 2] <= Z1)]
        for t in P:
            i0, i1 = max(int(np.ceil((t[:, 0].min() - X0) / STEP)), 0), min(int((t[:, 0].max() - X0) / STEP), nx - 1)
            j0, j1 = max(int(np.ceil((t[:, 2].min() - Z0) / STEP)), 0), min(int((t[:, 2].max() - Z0) / STEP), nz - 1)
            if i1 < i0 or j1 < j0:
                continue
            x, z = np.meshgrid(X0 + STEP * np.arange(i0, i1 + 1), Z0 + STEP * np.arange(j0, j1 + 1))
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = t
            d = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz)
            if abs(d) < 1e-9:
                continue
            u = ((bz - cz) * (x - cx) + (cx - bx) * (z - cz)) / d
            v = ((cz - az) * (x - cx) + (ax - cx) * (z - cz)) / d
            k = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
            y = u * ay + v * by + (1 - u - v) * cy
            s = out[j0:j1 + 1, i0:i1 + 1]
            s[k] = np.maximum(s[k], y[k])
    return out.astype(np.float32), int((~np.isfinite(out)).sum())


def meta(off, shape):
    return {"x0": X0, "z0": Z0, "step": STEP, "nx": shape[1], "nz": shape[0], "off": off}


if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "terrain")
    m = json.load(open(os.path.join(here, "terrain.json")))
    b = open(os.path.join(here, "terrain.bin"), "rb").read()
    if "hill" in m:
        b = b[:m["hill"]["off"]]  # 언제나 맨 끝에 붙는다
    g, miss = grid([(np.frombuffer(b, np.float32, c["verts"] * 3, c["pos"][0]).reshape(-1, 3),
                     np.frombuffer(b, np.int32, c["tris"] * 3, c["idx"][0])) for c in m["chunks"]])
    assert miss == 0, miss
    m["hill"] = meta(len(b), g.shape)
    open(os.path.join(here, "terrain.bin"), "wb").write(b + g.tobytes())
    json.dump(m, open(os.path.join(here, "terrain.json"), "w"), ensure_ascii=False, indent=1)
    # 32 m 격자와 얼마나 다른가
    f = m["far"]
    F = np.frombuffer(b, np.float32, f["nx"] * f["nz"], f["off"]).reshape(f["nz"], f["nx"])
    x, z = np.meshgrid(X0 + STEP * np.arange(g.shape[1]), Z0 + STEP * np.arange(g.shape[0]))
    a, c = (x - f["x0"]) / f["step"], (z - f["z0"]) / f["step"]
    i, j = a.astype(int), c.astype(int)
    a, c = a - i, c - j
    q = (F[j, i] * (1 - a) + F[j, i + 1] * a) * (1 - c) + (F[j + 1, i] * (1 - a) + F[j + 1, i + 1] * a) * c
    e = np.abs(q - g)[g < 200]
    print("격자", g.shape, len(g.tobytes()), "바이트. 32 m 격자와의 차이(높이 200 m 아래): 가운데 %.1f m, 90%% %.1f m, 가장 큰 %.1f m" % (np.median(e), np.percentile(e, 90), e.max()))
