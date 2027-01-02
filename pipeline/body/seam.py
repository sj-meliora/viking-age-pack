# 텍스처의 이음매에서 갈리는 살색을 잇는다.
#
# 몸의 텍스처는 여러 조각으로 잘려 있고, 다리 안쪽에서는 앞 조각과 뒤 조각이 사타구니에서 발목까지 한 선으로 만난다. 앞 그림이 칠한 조각은 분홍빛이고
# 뒤 그림이 칠한 조각은 노란빛이라서, 걷는 동안 다리가 벌어지면 그 선이 칼로 자른 듯이 보였다(12-28, 게임 안의 걷는 영상에서 찾음).
# 이음매의 두 쪽에서 같은 색이 되도록 조각마다 색의 배율을 구하고, 그 배율을 몸의 겉에서 reach(m)에 걸쳐 1로 풀어 준다. 잔결은 그대로 둔다.
import numpy as np
from scipy import ndimage as nd
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import splu


def level(S, col, skin, suit, tid, bary, T, Tt, V, uv_px):
    """S: 설정, col: 그림(N, N, 3), skin: 살 화소 모두(메운 살도), T/Tt: 삼각형의 점과 텍스처 점, V: 몸의 점(T 자세), uv_px: 텍스처 점의 화소 자리"""
    N = col.shape[0]; n = len(uv_px); has = tid >= 0; used = np.unique(Tt); v_of = np.full(n, -1); v_of[Tt.ravel()] = T.ravel()
    E = np.unique(np.sort(np.concatenate([Tt[:, [0, 1]], Tt[:, [1, 2]], Tt[:, [2, 0]]]), 1), axis=0)
    isl = connected_components(coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), (n, n)), False)[1]
    pi = np.where(has, isl[Tt[np.maximum(tid, 0), 0]], -1)                        # 화소가 속한 조각
    lg = np.log(np.maximum(col, 4.0)); c = np.zeros((n, 3)); w = np.zeros(n)
    x = np.clip(uv_px[:, 0], 0, N - 1); y = np.clip(uv_px[:, 1], 0, N - 1)
    for i in np.unique(isl[used]):                                               # 조각마다 따로 흐려서, 텍스처에서 이웃한 다른 조각의 색이 섞이지 않게 한다
        t = used[isl[used] == i]; m = (pi == i) & skin
        if m.sum() < 50: continue
        r = int(4 * S["sigma"]) + 2; x0, x1 = int(max(x[t].min() - r, 0)), int(min(x[t].max() + r, N)); y0, y1 = int(max(y[t].min() - r, 0)), int(min(y[t].max() + r, N))
        mb = m[y0:y1, x0:x1].astype(float); q = [y[t] - 0.5 - y0, x[t] - 0.5 - x0]; g0 = nd.gaussian_filter(mb, S["sigma"])
        w[t] = nd.map_coordinates(g0, q, order=1, mode="nearest")
        for k in range(3): c[t, k] = nd.map_coordinates(nd.gaussian_filter(lg[y0:y1, x0:x1, k] * mb, S["sigma"]) / np.maximum(g0, 1e-6), q, order=1, mode="nearest")
    o = used[np.argsort(v_of[used], kind="stable")]; same = v_of[o[1:]] == v_of[o[:-1]]; A, B = o[:-1][same], o[1:][same]      # 몸에서는 같은 점이고 텍스처에서는 다른 두 점
    ok = (w[A] > S["min_w"]) & (w[B] > S["min_w"]); A, B = A[ok], B[ok]; d = c[B] - c[A]
    L = np.linalg.norm(V[v_of[E[:, 0]]] - V[v_of[E[:, 1]]], axis=1); deg = np.zeros(n); ln = np.zeros(n)
    for k in (0, 1): np.add.at(deg, E[:, k], 1); np.add.at(ln, E[:, k], L)
    h = ln / np.maximum(deg, 1); eps = deg / 2 * (h / S["reach"]) ** 2 + 1e-9      # 이음매에서 reach만큼 떨어지면 배율이 1로 돌아간다
    pin = np.zeros(n); pin[used] = np.where(V[v_of[used], 2] > S["z_max"], 1e3, 0.0)     # 목은 머리의 그림과 이미 맞췄다
    K = S["hold"]; I = np.concatenate([E[:, 0], E[:, 1], E[:, 0], E[:, 1], A, B, A, B]); J = np.concatenate([E[:, 0], E[:, 1], E[:, 1], E[:, 0], A, B, B, A])
    one = np.ones(len(E)); k1 = np.full(len(A), K); D = np.concatenate([one, one, -one, -one, k1, k1, -k1, -k1])
    M = csr_matrix((np.concatenate([D, eps + pin]), (np.concatenate([I, np.arange(n)]), np.concatenate([J, np.arange(n)]))), (n, n)).tocsc()
    rhs = np.zeros((n, 3)); np.add.at(rhs, A, K * d); np.add.at(rhs, B, -K * d)    # g[A] - g[B] = c[B] - c[A]
    g = splu(M).solve(rhs); G = (bary[..., :, None] * g[Tt[np.maximum(tid, 0)]]).sum(2)
    near = nd.distance_transform_edt(~has, return_distances=False, return_indices=True); G = G[near[0], near[1]]      # 조각 밖의 여백에도 같은 배율을 준다: 게임이 칸 사이를 이을 때 선이 남지 않게
    out = np.where(suit[..., None], col, col * np.exp(G)); left = np.abs(c[A] + g[A] - c[B] - g[B]).max(1)
    print("이음매의 살색을 이음: 점 %d쌍, 두 쪽의 색 차이(가운데/95%%) %.1f%%/%.1f%% → %.1f%%/%.1f%%, 배율 %.2f~%.2f" % (len(A), *np.percentile(100 * np.abs(d).max(1), [50, 95]), *np.percentile(100 * left, [50, 95]), np.exp(g[used]).min(), np.exp(g[used]).max()))
    return out


def inner_leg(S, col, skin, seen, tid, bary, T, V, P, Nn, fill):
    """다리 안쪽: 앞 그림에서는 윤곽의 끝이라 붉은 띠가 구워져 있고, 옆 그림에서는 다른 다리에 가려 보이지 않는다. 넓은 명암과 색을 앞과 뒤에서 잘 보인 살 사이에서
    몸의 겉을 따라 고르게 잇고, 잔결만 남긴다. skin: 살 화소 모두(어느 그림에도 보이지 않아 메운 살도 넣는다. 처음에는 보인 살만 고쳐서 메운 살과의 경계가
    톱니로 남았다), seen: 그림에서 보인 살(색을 여기에서만 모은다), fill: paint.mesh_fill"""
    z0, z1, soft = S["z"][0], S["z"][1], S["soft"]
    leg = skin & (P[..., 2] > z0 - soft) & (P[..., 2] < z1 + soft); inw = -Nn[..., 0] * np.sign(P[..., 0])            # 다른 다리를 보는 몫
    x = np.clip((inw - S["from"]) / (S["to"] - S["from"]), 0, 1); y = np.clip(np.minimum(P[..., 2] - z0, z1 - P[..., 2]) / soft + 1, 0, 1)
    t = np.where(leg, x * x * (3 - 2 * x) * y, 0.0); src = seen & (t <= 0)
    lw = src.astype(float); low = np.stack([nd.gaussian_filter(col[..., c] * lw, S["sigma"]) for c in range(3)], -1) / np.maximum(nd.gaussian_filter(lw, S["sigma"]), 1e-3)[..., None]
    tgt = fill(V, T, tid, bary, low, lw)
    lk = skin.astype(float); own = np.stack([nd.gaussian_filter(col[..., c] * lk, S["sigma"]) for c in range(3)], -1) / np.maximum(nd.gaussian_filter(lk, S["sigma"]), 1e-3)[..., None]
    det = np.clip(col / np.maximum(own, 1), 1 - S["detail"], 1 + S["detail"])
    print("다리 안쪽의 넓은 색을 앞과 뒤의 살에서 고르게 이음: 화소 %d" % (t > 0.5).sum())
    return col * (1 - t[..., None]) + tgt * det * t[..., None]


def pad(col, old, has):
    """색을 바꾼 살의 바깥 여백을 가장 가까운 살의 색으로 채운다. 여백에 옛 색이 남으면 게임이 이웃한 칸을 섞을 때 이음매를 따라 점과 가는 선이 보인다"""
    near = nd.distance_transform_edt(~has, return_distances=False, return_indices=True); new = col[near[0], near[1]]
    ch = ~has & (np.abs(new - old[near[0], near[1]]).max(-1) > 0.5)
    return np.where(ch[..., None], new, col)


def suit_navy(S, col, suit):
    """수영복인데 붉은 화소(옆 그림에서 T 자세의 팔과 컵이 만나는 그늘이 칠해진 곳)를 둘레의 천 색으로 메운다. 팔을 그림의 자리로 옮기자 겨드랑이 아래에서 드러났다(12-28).
    S["red"]: 붉은 값이 푸른 값의 이 몫을 넘으면 천이 아닌 것으로 본다, S["grow"]: 그 둘레로 넓히는 화소, S["sigma"]: 메울 색을 모으는 폭"""
    bad = nd.binary_dilation(suit & (col[..., 0] > col[..., 2] * S["red"]), iterations=S["grow"]) & suit; good = (suit & ~bad).astype(float)
    if not bad.any(): return col
    fill, w = np.zeros_like(col), np.zeros(col.shape[:2])
    for sg in (S["sigma"], S["sigma"] * 4):                                       # 가까운 천의 색을 먼저 쓰고, 멀면 넓게 모은다
        g = nd.gaussian_filter(good, sg); f = np.stack([nd.gaussian_filter(col[..., c] * good, sg) for c in range(3)], -1) / np.maximum(g, 1e-4)[..., None]
        k = (w == 0) & (g > 0.03); fill[k] = f[k]; w[k] = 1
    bad &= w > 0; t = np.clip(nd.gaussian_filter(bad.astype(float), 1.0) * 1.8, 0, 1)[..., None] * (suit & (w > 0))[..., None]
    print("붉게 칠해진 수영복 화소 %d개를 둘레의 천 색으로 메움" % bad.sum())
    return col * (1 - t) + fill * t
