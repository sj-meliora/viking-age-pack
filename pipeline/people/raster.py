"""정점과 삼각형을 정사영으로 그리는 작은 래스터라이저(numpy). 화소마다 가장 가까운 삼각형과 무게중심 좌표를 준다."""
import numpy as np

TOP, SPAN = 0.0666, 0.8854        # 입력 그림에서 정수리의 높이와, 정수리에서 발바닥까지의 비율


def project(P, view, W, H, height):
    s = SPAN * H / height
    if view == "front":
        sx, d = P[:, 0], P[:, 1]
    elif view == "left":           # 인물의 왼쪽에서 본다. 얼굴이 화면의 왼쪽
        sx, d = P[:, 1], -P[:, 0]
    elif view == "right":
        sx, d = -P[:, 1], P[:, 0]
    else:
        sx, d = -P[:, 0], -P[:, 1]
    return np.stack([W / 2 + sx * s, TOP * H + (height - P[:, 2]) * s, d], 1)


def raster(Q, T, W, H):
    """Q: (화면 x, 화면 y, 깊이). 돌려주는 것: 삼각형 번호(-1은 없음), 무게중심 좌표, 깊이."""
    zb = np.full((H, W), np.inf)
    tid = np.full((H, W), -1, "i4")
    bc = np.zeros((H, W, 3), "f4")
    X, Y, D = Q[T, 0], Q[T, 1], Q[T, 2]
    A = (X[:, 1] - X[:, 0]) * (Y[:, 2] - Y[:, 0]) - (X[:, 2] - X[:, 0]) * (Y[:, 1] - Y[:, 0])
    x0 = np.maximum(np.ceil(X.min(1)), 0).astype(int); x1 = np.minimum(np.floor(X.max(1)), W - 1).astype(int)
    y0 = np.maximum(np.ceil(Y.min(1)), 0).astype(int); y1 = np.minimum(np.floor(Y.max(1)), H - 1).astype(int)
    for k in np.flatnonzero((np.abs(A) > 1e-9) & (x1 >= x0) & (y1 >= y0)):
        gx, gy = np.meshgrid(np.arange(x0[k], x1[k] + 1), np.arange(y0[k], y1[k] + 1))
        w1 = ((gx - X[k, 0]) * (Y[k, 2] - Y[k, 0]) - (X[k, 2] - X[k, 0]) * (gy - Y[k, 0])) / A[k]
        w2 = ((X[k, 1] - X[k, 0]) * (gy - Y[k, 0]) - (gx - X[k, 0]) * (Y[k, 1] - Y[k, 0])) / A[k]
        w0 = 1 - w1 - w2
        m = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not m.any():
            continue
        z = w0 * D[k, 0] + w1 * D[k, 1] + w2 * D[k, 2]
        s = np.s_[y0[k]:y1[k] + 1, x0[k]:x1[k] + 1]
        u = m & (z < zb[s])
        zb[s][u] = z[u]
        tid[s][u] = k
        bc[s][u] = np.stack([w0, w1, w2], -1)[u]
    return tid, bc, zb


def vnormals(P, T):
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    out = np.zeros_like(P)
    for k in range(3):
        np.add.at(out, T[:, k], n)
    return out / (np.linalg.norm(out, axis=1)[:, None] + 1e-12)
