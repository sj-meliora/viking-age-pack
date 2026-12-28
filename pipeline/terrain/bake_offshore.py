"""원해의 땅(offshore.py)을 게임이 읽는 메시와 그림으로 굽는다 (#75, #76).

쓰는 법: python3 bake_offshore.py <나올 폴더>
- offshore.bin, offshore.json: 조각마다의 점(x, y, z와 법선의 x, z)과 삼각형, 배가 읽는 깊이의 격자.
- offshore-calm.bin: 섬 가까이에서 큰 파도가 낮아지는 정도 (offshore_calm.py). 20 m마다 0~255.
- offshore-chart.png: 빠른 메뉴에 띄우는 어장의 작은 지도.
- offshore-map.png: 10 m마다의 땅의 기울기(R, G)와 우묵한 정도(B), 떨어진 물가까지의 거리(A).
좌표는 게임의 것이다: x = 동쪽, z = -북쪽, y = 물 높이에서 잰 높이.
땅은 실제 지형이다. 높이 자료는 © Kartverket, CC BY 4.0 (offshore.py의 머리말).

메시는 직각삼각형을 반으로 나누어 가는 방법(RTIN)으로 만든다. 다닐 범위에 가까운 곳은 촘촘하고 먼 산은 성기며, 이웃한 삼각형의
크기가 달라도 틈이 생기지 않는다. 물에 잠긴 땅은 버린다.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import offshore as O  # noqa: E402
import offshore_calm  # noqa: E402

N = 2048
DX, DY = 10.0, 10.0               # 그림(offshore-map.png)의 화소
X0, Y0 = -11500.0, -2600.0
FINE = 3.0                        # 어장 둘레의 메시 간격 (m). 밖으로 갈수록 넓어진다
FINE_X, FINE_Y = (-1140.0, 760.0), (-400.0, 1600.0)  # 촘촘한 곳: 섬이 있는 자리 (어장의 동쪽과 남쪽은 빈 바다다)
CLIP = -5.0                       # 이보다 깊은 물 밑은 메시에서 평평하게 본다
TOL = (0.22, 0.0030, 0.007)     # 허용하는 높이의 오차(m): 가까운 곳, 거리마다 더하는 몫, 높은 산에서 더하는 몫
CHUNK = 2400.0


def spread(lo, hi, a, b):
    """lo부터 hi까지 N칸. a와 b 사이는 FINE 간격이고, 밖으로 갈수록 고르게 넓어진다."""
    m = int(round((b - a) / FINE))
    left = int(round((N - m) * (a - lo) / ((a - lo) + (hi - b))))
    def side(n, length):
        # FINE에서 시작해 한 칸마다 같은 만큼 넓어지는 간격
        t = np.arange(1, n + 1, dtype=float)
        k = (length - FINE * n) / (t.sum())
        return np.cumsum(FINE + k * t)
    g = np.concatenate([(a - side(left, a - lo))[::-1], a + (b - a) * np.arange(m + 1) / m, b + side(N - m - left, hi - b)])
    assert len(g) == N + 1 and (np.diff(g) > 0).all()
    return g


def field(x=None, y=None):
    if x is None:
        x = spread(X0, X0 + DX * N, *FINE_X)
        y = spread(Y0, Y0 + DY * N, *FINE_Y)
    h = np.empty((len(y), len(x)), np.float32)
    for j in range(0, len(y), 128):
        X, Y = np.meshgrid(x, y[j:j + 128])
        h[j:j + 128] = O.heights(X, Y)
    return x, y, h


def rtin(h, tol):
    """높이의 오차가 tol 안에 드는 삼각형들. 돌려주는 값은 점의 번호(j, i)의 짝."""
    n = N
    a = np.array([[0, 0], [n, n]], np.int32)      # (j, i)
    b = np.array([[n, n], [0, 0]], np.int32)
    c = np.array([[0, n], [n, 0]], np.int32)
    levels = []
    while True:
        m = (a + b) >> 1
        levels.append(m)
        if np.abs(a[0] - b[0]).max() <= 1:
            levels.pop()
            break
        a, b, c = np.concatenate([c, b]), np.concatenate([a, c]), np.concatenate([m, m])
    # 밑에서부터: 나눈 자리의 오차는 그 아래 두 조각의 오차보다 작지 않다
    err = np.zeros_like(h)
    a = np.array([[0, 0], [n, n]], np.int32)
    b = np.array([[n, n], [0, 0]], np.int32)
    c = np.array([[0, n], [n, 0]], np.int32)
    tri = []
    for m in levels:
        tri.append((a, b, c, m))
        a, b, c = np.concatenate([c, b]), np.concatenate([a, c]), np.concatenate([m, m])
    for lv in range(len(tri) - 1, -1, -1):
        a, b, c, m = tri[lv]
        e = np.abs(h[m[:, 0], m[:, 1]] - 0.5 * (h[a[:, 0], a[:, 1]] + h[b[:, 0], b[:, 1]])) / tol[m[:, 0], m[:, 1]]
        if lv + 1 < len(tri):
            k = tri[lv + 1][3]
            q = len(m)
            e = np.maximum(e, np.maximum(err[k[:q, 0], k[:q, 1]], err[k[q:, 0], k[q:, 1]]))
        np.maximum.at(err, (m[:, 0], m[:, 1]), e)
    out = []
    a = np.array([[0, 0], [n, n]], np.int32)
    b = np.array([[n, n], [0, 0]], np.int32)
    c = np.array([[0, n], [n, 0]], np.int32)
    for lv in range(len(tri) + 1):
        if lv == len(tri):
            out.append(np.stack([a, b, c], 1))
            break
        m = (a + b) >> 1
        s = err[m[:, 0], m[:, 1]] > 1
        out.append(np.stack([a[~s], b[~s], c[~s]], 1))
        a, b, c, m = a[s], b[s], c[s], m[s]
        a, b, c = np.concatenate([c, b]), np.concatenate([a, c]), np.concatenate([m, m])
        if len(a) == 0:
            break
    return np.concatenate(out)


def main(out):
    t0 = time.time()
    x, y, h = field()
    print("높이 %.1f s, %.0f ~ %.0f m" % (time.time() - t0, h.min(), h.max()))
    X, Y = np.meshgrid(x, y)
    away = np.maximum(O.outside(X, Y), 0)
    tol = (TOL[0] + TOL[1] * away + TOL[2] * np.clip(h, 0, 900) * np.clip(away / 2500, 0, 1)).astype(np.float32)
    hm = np.maximum(h, CLIP)
    tri = rtin(hm, tol)
    hv = hm[tri[..., 0], tri[..., 1]]
    tri = tri[hv.max(1) > -0.4]
    print("삼각형 %d (%.1f s)" % (len(tri), time.time() - t0))
    gx = x.astype(np.float32)
    gz = (-y).astype(np.float32)
    sy, sx = np.gradient(h, y, x)
    sl = np.sqrt(sx ** 2 + sy ** 2 + 1)
    nx, nz = (-sx / sl).astype(np.float32), (sy / sl).astype(np.float32)
    P = np.stack([gx[tri[..., 1]], hm[tri[..., 0], tri[..., 1]], gz[tri[..., 0]]], -1)
    # 위를 보는 쪽이 앞이 되게 돌린다 (Godot은 시계 방향이 앞)
    nrm = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])[:, 1]
    flip = nrm > 0
    tri[flip] = tri[flip][:, [0, 2, 1]]
    cen = P.mean(1)
    key = np.floor(cen[:, 0] / CHUNK).astype(int) * 100 + np.floor(cen[:, 2] / CHUNK).astype(int)
    blob, parts, off = [], [], 0
    for k in np.unique(key):
        t = tri[key == k]
        ids, inv = np.unique(t[..., 0].astype(np.int64) * (N + 1) + t[..., 1], return_inverse=True)
        j, i = ids // (N + 1), ids % (N + 1)
        v = np.stack([gx[i], hm[j, i], gz[j], nx[j, i], nz[j, i]], -1).astype(np.float32)
        ix = inv.reshape(-1).astype(np.int32)
        parts.append(dict(verts=len(v), tris=len(t), off=off))
        blob += [v.tobytes(), ix.tobytes()]
        off += v.nbytes + ix.nbytes
    # 배가 읽는 땅의 높이: 어장을 7 m마다 (메시와 같은 함수)
    s = 7.0
    cx, cy, ax, ay = O.RANGE
    ex = np.arange(cx - ax - 400, cx + ax + 401, s)  # 어장 밖의 얕은 물도 바닥이 비쳐 보이므로 넉넉히 굽는다
    ny = np.arange(cy + ay + 400, cy - ay - 401, -s)
    g = np.empty((len(ny), len(ex)), np.float32)
    for j in range(0, len(ny), 128):
        A, B = np.meshgrid(ex, ny[j:j + 128])
        g[j:j + 128] = O.heights(A, B)
    grid = dict(x0=float(ex[0]), z0=float(-ny[0]), step=s, nx=len(ex), nz=len(ny), off=off)
    blob.append(g.tobytes())
    out = Path(out)
    m = 5.0
    chart = dict(x0=cx - 240 * m, z0=-(cy + 230 * m + 150), w=m * 480, h=m * 460)
    O.paint(chart["x0"], -chart["z0"], m, 480, 460).save(out / "offshore-chart.png", optimize=True)
    (out / "offshore.bin").write_bytes(b"".join(blob))
    json.dump(dict(parts=parts, depth=grid, enter=[O.ENTER[0], -O.ENTER[1], O.ENTER[2]], banks=[[b[0], -b[1], b[2]] for b in O.BANKS],
                   range=[cx, -cy, ax, ay], source="© Kartverket, CC BY 4.0 (AWS Terrain Tiles)", chart=chart,
                   map=dict(x0=float(gx[0]), z0=-(Y0 + DY * N), w=DX * N, h=DY * N),
                   stats=dict(tris=int(len(tri)), top=float(h.max()))), open(out / "offshore.json", "w"), ensure_ascii=False, indent=1)
    offshore_calm.bake(out)
    # 그림: 기울기와 우묵한 정도. 메시가 성긴 먼 산도 바위의 결이 보이게 한다
    H = field(X0 + DX * np.arange(N), Y0 + DY * np.arange(N))[2]
    dy, dx = np.gradient(H, DY, DX)
    ln = np.sqrt(dx ** 2 + dy ** 2 + 1)
    hollow = ndimage.gaussian_filter(H, 5) - H
    hollow2 = ndimage.gaussian_filter(H, 22) - H
    ao = np.clip(0.78 - hollow * 0.012 - hollow2 * 0.0030, 0, 1)
    dist = np.clip(ndimage.distance_transform_edt(H <= 0, sampling=(DY, DX)) / 60.0, 0, 1)
    im = np.stack([-dx / ln * 0.5 + 0.5, dy / ln * 0.5 + 0.5, ao, 1 - dist], -1)[::-1]  # 위쪽 줄이 북쪽(-z)
    Image.fromarray((im * 255 + 0.5).astype(np.uint8), "RGBA").save(out / "offshore-map.png", optimize=True)
    print("조각 %d개, %.2f MB, 그림 %.2f MB, 모두 %.1f s" % (len(parts), off / 1e6, (out / "offshore-map.png").stat().st_size / 1e6, time.time() - t0))


if __name__ == "__main__":
    main(sys.argv[1])
