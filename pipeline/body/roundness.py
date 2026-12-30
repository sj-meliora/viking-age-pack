"""roundness.py: 어깨와 윗등의 잔굴곡을 없애서 둥근 어깨로 만든다. glb.py가 몸의 형태를 다 만든 뒤, 머리카락을 얹기 전에 부른다

사용자가 0.1.223을 폰에서 보고 "어깨와 등 부분의 굴곡, 툭 튀어나온 부분이 아직도 있어. … 앞쪽은 쇄골이 마치 어깨까지 연장된거같아", "이번에는 어께쪽 굴곡을 완전히 없애서 동글동글한 여성형 몸이 되도록 하자.
쇄골은 남기되 적당히"라고 했다(12-30). 빗장뼈의 능선이 어깨 끝까지 이어지고, 어깨를 만든 단계들(승모, 삼각근, 팔, 윗등)이 저마다 남긴 턱이 겹쳐 있었다.
방법: 면이 휘는 정도의 변화를 가장 작게 하는 면을 푼다(∫(크기⁴ |ΔX|² + |X − 처음|²)). 크기(size, m)보다 작은 굴곡은 사라지고, 어깨와 팔의 큰 둥근 꼴과 부피는 남는다.
설정 shoulder_round: size 없앨 굴곡의 크기(m), z [0이 되는 아래, 다 펴는 아래](m), rim 머리와 만나는 경계에서 [0, 다 펴는 거리](m),
  front 가슴 쪽에서 펴지 않는 자리 [[높이 아래, 높이 위], [가운데에서의 거리 안쪽, 바깥쪽], [앞, 뒤]](m), keep [{at [x, y, z], r [덜 펴는 반지름, 다 펴는 반지름], least 가운데에서 곱하는 몫}],
  top {line [[가운데에서의 거리, 높이], …] 목 옆에서 어깨로 내려오는 윗선(원본에서 잼), depth 이 깊이까지 함께 옮긴다(m)}: 펴면 목과 어깨 사이의 오목한 곳이 메워져 승모가 두꺼워지므로 윗선을 되돌린다,
  corner {at [x, z] 어깨 속의 중심, line [[각도(도, 0 = 바깥, 90 = 위), 반지름], …] 원본에서 잰 둥근 모서리(좌우 평균), depth 안으로 이 깊이까지 함께 민다(m), fair 채운 뒤 없앨 잔굴곡의 크기(m), rounds 채우고 펴기를 되풀이하는 횟수, ends [아래 끝, 위 끝에서 서서히 0이 되는 각도]},
  chest {line [[높이, 앞으로 나온 거리], …] 원본의 옆모습에서 잰 앞 윤곽, x [다 옮기는 너비, 0이 되는 너비], depth, ends}, even 왼쪽과 오른쪽을 같게 하는 횟수,
  clavicle {line [[x, y, z], …], height, sigma, ends, groove {off 능선에서 위로 떨어진 거리, depth, sigma}}: 다 편 살에 빗장뼈의 능선 하나만 새로 얹는다. 바탕의 잔주름까지 남지 않는다 inner는 목에 가까운 안쪽을 낮추고 가늘게 하는 몫이다. 안쪽이 높으면 옆에서 볼 때 목 밑에 턱이 진다.
"""
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree
from fine import curve, smoothstep


def cotan(V, T):
    """코탄젠트 라플라시안과 점의 넓이"""
    n = len(V); L = sp.csr_matrix((n, n)); a = np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1); A = np.bincount(T.ravel(), np.repeat(a / 6, 3), n)
    for k in range(3):
        i, j, o = T[:, k], T[:, (k + 1) % 3], T[:, (k + 2) % 3]; u, v = V[i] - V[o], V[j] - V[o]; c = np.clip((u * v).sum(1) / np.maximum(a, 1e-12), 0, 20) / 2; L = L + sp.csr_matrix((c, (i, j)), (n, n))
    L = L + L.T; return sp.diags(np.asarray(L.sum(1)).ravel()) - L, np.maximum(A, 1e-10)


def size_at(V, rim, R):
    """점마다 없앨 굴곡의 크기(m). 0이면 그대로 둔다"""
    q = V.copy(); q[:, 0] = np.abs(q[:, 0]); s = smoothstep((q[:, 2] - R["z"][0]) / (R["z"][1] - R["z"][0]))
    if len(rim): s *= smoothstep((cKDTree(rim).query(V)[0] - R["rim"][0]) / (R["rim"][1] - R["rim"][0]))
    (z0, z1), (x0, x1), (y0, y1) = R["front"]; s *= 1 - smoothstep((z1 - q[:, 2]) / (z1 - z0)) * smoothstep((x1 - q[:, 0]) / (x1 - x0)) * smoothstep((y1 - q[:, 1]) / (y1 - y0))
    for k in R.get("keep", []): s *= smoothstep((np.linalg.norm(q - k["at"], axis=1) - k["r"][0]) / (k["r"][1] - k["r"][0])) * (1 - k.get("least", 0)) + k.get("least", 0)
    return R["size"] * s


def normal(P, T):
    f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); N = np.zeros_like(P); [np.add.at(N, T[:, k], f) for k in range(3)]; return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def fit(X, T, on, sigma, to=None):
    """점마다 둘레(sigma, m)의 살에 이차 곡면을 맞춘다. 반환: 곡면까지의 거리만큼 옮긴 점, 곡면의 법선. on(0~1)만큼만 바꾼다
    어깨 끝의 삼각형은 3 cm 길이로 가늘게 늘어나 있어서, 메시의 이웃끼리 고르면 늘어난 방향으로 옅은 줄이 남는다. 곡면은 거리로만 맞추므로 줄이 남지 않고, 둥근 꼴도 줄지 않는다. to(점, 삼각형)를 주면 자기 살이 아니라 그 살의 곡면으로 옮긴다"""
    N0, X0 = normal(X, T), X; X, T = (X, T) if to is None else to; N = normal(X, T); a = np.linalg.norm(np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]]), axis=1); A = np.bincount(T.ravel(), np.repeat(a / 6, 3), len(X)); E = np.unique(np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1), axis=0); p, q = E.T; d = X[q] - X[p]
    mid = (X[p] + X[q]) / 2 - ((d * N[p]).sum(1, keepdims=True) * N[p] - (d * N[q]).sum(1, keepdims=True) * N[q]) / 8; deg = np.bincount(E.ravel(), minlength=len(X)); m = N[p] + N[q]      # 모서리의 가운데는 곧은 선이 아니라 두 끝의 법선이 만드는 곡선 위에서 고른다. 곧은 선 위의 점은 안쪽에 있어서, 삼각형이 큰 곳의 점이 1 mm쯤 꺼진다
    Q = np.concatenate([X, mid]); m = np.concatenate([N, m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-12)]); w0 = np.concatenate([A, A[p] / deg[p] + A[q] / deg[q]]); tree = cKDTree(Q); X, N = X0, N0; Y, M = X.copy(), N.copy(); use = np.nonzero(on > .01)[0]
    for i, k in zip(use, tree.query_ball_point(X[use], 2.6 * sigma)):
        k = np.array(k); n = N[i]; k = k[m[k] @ n > .25]
        if len(k) < 14: continue
        u = np.cross(n, [0, 0, 1.] if abs(n[2]) < .8 else [1., 0, 0]); u /= np.linalg.norm(u); v = np.cross(n, u); d = Q[k] - X[i]; x, y, z = d @ u / sigma, d @ v / sigma, d @ n; w = np.sqrt(w0[k] * np.exp(-.5 * (d * d).sum(1) / sigma ** 2)); B = np.c_[np.ones(len(k)), x, y, x * x, x * y, y * y] * w[:, None]
        h = np.linalg.lstsq(B, z * w, rcond=1e-6)[0]; r = np.abs(z - B @ h / np.maximum(w, 1e-12)); lim = max(3 * np.median(r), .0006)
        if (r > lim).any(): c = np.minimum(1, lim / np.maximum(r, 1e-9)); h = np.linalg.lstsq(B * c[:, None], z * w * c, rcond=1e-6)[0]      # 겨드랑이에서는 팔과 몸통의 살이 가까이 있어서, 다른 쪽의 살이 섞이면 뾰족하게 솟는다. 곡면에서 먼 점의 몫을 줄여 한 번 더 맞춘다
        Y[i] = X[i] + n * h[0] * on[i]; g = n - (u * h[1] + v * h[2]) / sigma; g = g / np.linalg.norm(g) * on[i] + N[i] * (1 - on[i]); M[i] = g / np.linalg.norm(g)
    return Y, M


def top_line(P, T, xs):
    """가운데에서의 거리마다 어깨 윗선의 높이(좌우 평균)"""
    H = []
    for g in (1, -1):
        a, b = np.concatenate([P[T[:, k]] for k in range(3)]), np.concatenate([P[T[:, (k + 1) % 3]] for k in range(3)]); xa, xb = a[:, 0] * g, b[:, 0] * g; row = []
        for x in xs: m = (xa - x) * (xb - x) <= 0; m &= np.abs(xa - xb) > 1e-9; u = (x - xa[m]) / (xb[m] - xa[m]); row.append((a[m, 2] + u * (b[m, 2] - a[m, 2])).max())
        H.append(row)
    return np.mean(H, 0)


def top(P, T, B):
    """어깨의 윗선을 line의 높이로 옮기는 거리. 윗선에서 depth만큼 내려가면 0이 된다"""
    L = np.array(B["line"], float); xs = np.arange(L[0, 0], L[-1, 0] + 1e-6, .005); h = top_line(P, T, xs); d = np.interp(xs, L[:, 0], L[:, 1]) - h; d = np.convolve(np.pad(d, 2, "edge"), [.1, .2, .4, .2, .1], "valid"); e = B.get("ends", [.015, .02])
    d *= smoothstep((xs - xs[0]) / e[0]) * smoothstep((xs[-1] - xs) / e[1]); a = np.abs(P[:, 0]); D = np.zeros_like(P); w = smoothstep(1 - (np.interp(a, xs, h) - P[:, 2]) / B["depth"]); D[:, 2] = np.interp(a, xs, d, 0, 0) * w; return D


def corner(P, T, B, log=print):
    """어깨선이 팔로 꺾여 내려가는 둥근 모서리를 원본의 윤곽까지 채우는 거리. 앞에서 본 평면에서, 어깨 속의 한 점(at)을 중심으로 각도마다 윤곽을 바깥으로 민다. 왼쪽과 오른쪽을 같은 윤곽에 맞춘다"""
    L = np.array(B["line"], float); A = np.radians(np.arange(L[0, 0], L[-1, 0] + .1, 2.5)); want = np.interp(A, np.radians(L[:, 0]), L[:, 1]); D = np.zeros_like(P); E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    for g in (1, -1):
        q = np.c_[P[:, 0] * g - B["at"][0], P[:, 2] - B["at"][1]]; a, b = q[E[:, 0]], q[E[:, 1]]; have = []
        for t in A:
            c, s = np.cos(t), np.sin(t); u, v = a[:, 1] * c - a[:, 0] * s, b[:, 1] * c - b[:, 0] * s; m = (u * v <= 0) & (np.abs(u - v) > 1e-9); k = u[m] / (u[m] - v[m]); r = (a[m] + k[:, None] * (b[m] - a[m])) @ [c, s]; have.append(r[r < B.get("far", .11)].max())
        have = np.array(have); d = np.maximum(want - have, 0); d = np.convolve(np.pad(d, 2, "edge"), [.1, .2, .4, .2, .1], "valid"); e = np.radians(B["ends"]); d *= smoothstep((A - A[0]) / e[0]) * smoothstep((A[-1] - A) / e[1])
        t = np.arctan2(q[:, 1], q[:, 0]); r = np.linalg.norm(q, axis=1); on = (P[:, 0] * g > 0) & (r < B.get("far", .11)); w = np.interp(t, A, d, 0, 0) * smoothstep(1 - (np.interp(t, A, have) - r) / B["depth"]) * on
        D[:, 0] += g * w * np.cos(t); D[:, 2] += w * np.sin(t); log("어깨 모서리를 채움(%s): 가장 많이 %.1f mm" % ("왼쪽" if g > 0 else "오른쪽", w.max() * 1000))
    return D


def chest(P, T, B, log=print):
    """목 앞에서 가슴 위까지의 앞 윤곽을 line의 자리로 옮기는 거리. 원본의 옆모습에서 잰 선이다"""
    L = np.array(B["line"], float); zs = np.arange(L[0, 0], L[-1, 0] + 1e-6, .004); E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); a, b = P[E[:, 0]], P[E[:, 1]]; have = []
    for z in zs: m = ((a[:, 2] - z) * (b[:, 2] - z) <= 0) & (np.abs(a[:, 2] - b[:, 2]) > 1e-9); u = ((z - a[m, 2]) / (b[m, 2] - a[m, 2]))[:, None]; q = a[m] + u * (b[m] - a[m]); have.append(-q[np.abs(q[:, 0]) < B["x"][0], 1].min())
    have = np.array(have); d = np.interp(zs, L[:, 0], L[:, 1]) - have; d = np.convolve(np.pad(d, 3, "edge"), np.array([1, 2, 3, 4, 3, 2, 1]) / 16, "valid"); d *= smoothstep((zs - zs[0]) / B["ends"][0]) * smoothstep((zs[-1] - zs) / B["ends"][1]); x = np.abs(P[:, 0]); D = np.zeros_like(P)
    w = smoothstep(1 - (np.interp(P[:, 2], zs, have) + P[:, 1]) / B["depth"]) * smoothstep((B["x"][1] - x) / (B["x"][1] - B["x"][0])); D[:, 1] = -np.interp(P[:, 2], zs, d, 0, 0) * w; log("가슴 위의 앞 윤곽을 옮김: %.1f~%.1f mm" % (d.min() * 1000, d.max() * 1000)); return D


def smooth(limb, R, log=print, rest=None):
    """rest: 자리를 정할 때 쓰는 쉬는 자세의 점(없으면 limb의 점). limb에 서 있는 자세를 주면, 펴는 일은 서 있는 자세에서 한다"""
    P = limb["pos"]; one, back = np.unique(np.round(P * 1e5).astype(np.int64), axis=0, return_index=True, return_inverse=True)[1:]; back = back.ravel(); V = P[one].astype(float); V_ = V if rest is None else rest[one].astype(float); T = back[limb["tri"]]
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 2] != T[:, 0])]; e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); u, c = np.unique(e, axis=0, return_counts=True); edge = np.unique(u[c == 1]); rim = V_[edge][V_[edge][:, 2] > R["z"][0]]
    s = size_at(V_, rim, R); s[edge] = 0; use = V_[:, 2] > R["z"][0] - .06; idx = np.nonzero(use)[0]; at = -np.ones(len(V), int); at[idx] = np.arange(len(idx)); t = at[T[use[T].all(1)]]; X = V[idx]; s = s[idx]
    L, A = cotan(X, t); k = np.maximum(s, 1e-4) / R["size"]; w = np.minimum(k ** -4, 1e8); solve = splu((R["size"] ** 4 * (L.T @ sp.diags(1 / A) @ L) + sp.diags(w * A)).tocsc()).solve; V0 = X; X = np.zeros_like(X)
    for _ in range(R.get("times", 3)): X = X + solve((w * A)[:, None] * (V0 - X))          # 한 번만 풀면 어깨의 큰 둥근 꼴까지 낮아진다. 줄어든 몫을 되돌리며 풀어서 잔굴곡만 없앤다(사용자: "어깨를 아예 죽여버리면 안돼")
    if "top" in R: X = X + top(X, t, R["top"])
    on = np.clip(s / R["size"], 0, 1); near_c = np.full(len(X), 9.)
    if "corner" in R:                                                              # 채우고 펴기를 번갈아 한다. 한 번에 채우면 채운 살의 안쪽 가장자리가 접힌 줄로 남는다
        for k in range(R["corner"].get("rounds", 2)): X = fit(X + corner(X, t, R["corner"], (lambda *a: None) if k else log), t, on, R["corner"]["fair"])[0]
    if "chest" in R: X = fit(X + chest(X, t, R["chest"], log), t, on, .01)[0]
    for _ in range(R.get("even", 0)):                                              # 한쪽을 뒤집은 살과의 차이를 반씩 나누어 왼쪽과 오른쪽을 같게 한다
        Y = fit(X, t, on, .009, (X * [-1, 1, 1], t[:, ::-1]))[0]; far = np.linalg.norm(Y - X, axis=1); far[far > .008] = 0; X = X + .5 * (Y - X) * (far > 0)[:, None]; log("좌우의 차이: 95%% %.2f mm, 최대 %.2f mm" % (np.quantile(far[on > .5], .95) * 1000, far.max() * 1000))
    if "clavicle" in R:
        c = R["clavicle"]; e = c["ends"]; n = fit(X, t, on, .007)[1]; push = np.zeros(len(X))
        lines = []
        for g in (1, -1):                                                          # 쉬는 자세의 선을 서 있는 자세로 옮긴다. 둘레의 점이 옮겨 간 거리만 쓴다. 점의 자리를 평균하면 메시가 촘촘한 쪽으로 치우친다
            L = np.array(c["line"], float) * [g, 1, 1]; dd, near = cKDTree(V_[idx]).query(L, 8); ww = 1 / (dd + .002); lines.append((L + ((X - V_[idx])[near] * ww[..., None]).sum(1) / ww.sum(1, keepdims=True)) * [g, 1, 1])
        for g in (1, -1):
            line = curve(np.mean(lines, 0) * [g, 1, 1])                            # 왼쪽과 오른쪽의 평균을 쓴다. 따로 쓰면 자리가 4 mm쯤 어긋난다
            d, i = cKDTree(line).query(X); near_c = np.minimum(near_c, d); u = i / (len(line) - 1); thin = 1 - c.get("inner", 0) * (1 - smoothstep(u / .5)); push += c["height"] * thin * np.exp(-.5 * (d / (c["sigma"] * (1 + thin) / 2)) ** 2) * smoothstep(u / e[0]) * smoothstep((1 - u) / e[1])
            if "groove" in c:                                                      # 쇄골 바로 위의 얕은 골. 원본에서 쇄골이 어깨선까지 이어져 보이는 것은 이 골의 가는 그늘 때문이다
                q = c["groove"]; tan = np.gradient(line, axis=0); m = n[cKDTree(X).query(line)[1]]; up = np.cross(tan, m); up *= np.sign(up @ [0, .5, 1])[:, None]; up /= np.linalg.norm(up, axis=1, keepdims=True)
                d, i = cKDTree(line + up * q["off"]).query(X); u = i / (len(line) - 1); push -= q["depth"] * np.exp(-.5 * (d / q["sigma"]) ** 2) * smoothstep(u / e[0]) * smoothstep((1 - u) / e[1])
        W = sp.csr_matrix((np.ones(6 * len(t)), (np.concatenate([t[:, k] for k in (0, 1, 2, 1, 2, 0)]), np.concatenate([t[:, k] for k in (1, 2, 0, 0, 1, 2)]))), (len(X), len(X))); W.data[:] = 1; W = sp.diags(1 / np.maximum(np.asarray(W.sum(1)).ravel(), 1)) @ W
        for _ in range(c.get("soft", 4)): push = .5 * push + .5 * (W @ push)       # 메시의 결을 따라 자잘하게 접히지 않게 능선의 높이를 이웃과 고른다
        X = X + n * push[:, None]
    D = np.zeros_like(V); D[idx] = X - V[idx]; far = np.linalg.norm(D, axis=1); Q = V + D
    N = normal(Q, T); on = np.clip(size_at(V_, rim, {**R, "keep": []}) / R["size"], 0, 1)[idx]; k = smoothstep((near_c - .014) / .014)[:, None]      # 법선도 둘레의 곡면에서 얻는다. 쇄골의 둘레는 능선이 흐려지지 않게 좁은 곡면(.0035)을 쓴다
    N[idx] = fit(X, t, on * (k[:, 0] > 0), .007)[1] * k + fit(X, t, on * (k[:, 0] < 1), .0035)[1] * (1 - k); N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    # 편 자리에서는 우연히 거의 옮기지 않은 점도 새 법선을 쓴다. 옮긴 거리로만 섞으면 그런 점에 옛 굴곡의 법선이 남아 가는 줄로 보인다
    out = dict(limb); out["pos"] = Q[back].astype(P.dtype); m = np.clip(far / .0004, 0, 1); m[idx] = np.maximum(m[idx], np.clip(on / .15, 0, 1)); out["blend"] = m[back]; m = m[back][:, None]; n = limb["nrm"] * (1 - m) + N[back] * m; out["nrm"] = (n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)).astype(limb["nrm"].dtype)
    log("어깨를 둥글게 폄: 가장 많이 %.1f mm, 1 mm 넘게 옮긴 점 %d개" % (far.max() * 1000, (far > .001).sum())); return out


def fair(src, dst, R):
    """다 쓴 GLB에서, 서 있기의 평균 자세로 몸을 편 뒤 쉬는 자세로 되돌려 적는다. 쉬는 자세에서 펴면 팔을 내리고 어깨관절을 옮길 때 생기는 주름이 남는다"""
    import json, struct; import judge as J; from shoulderfit import view
    gl = J.Glb(src); b = bytearray(gl.b); W = gl.sample("idle")[1]; B = (W[np.linspace(0, len(W) - 1, 9).astype(int)[:-1]][:, gl.joints] @ gl.ibm).mean(0); p = next(p for p in gl.prims if p["name"] == "limb")
    A = np.einsum("nk,nkij->nij", p["w"] / p["w"].sum(1, keepdims=True), B[p["j"]]); P = p["pos"].astype(float); V = np.einsum("nij,nj->ni", A[:, :3], np.c_[P, np.ones(len(P))]); work = lambda X: np.c_[X[:, 0], -X[:, 2], X[:, 1]]; game = lambda X: np.c_[X[:, 0], X[:, 2], -X[:, 1]]
    out = smooth({"pos": work(V), "nrm": work(p["nrm"] if "nrm" in p else P * 0), "tri": p["tri"]}, R, rest=work(P)); d = game(out["pos"]) - V; far = np.linalg.norm(d, axis=1); inv = np.linalg.inv(A[:, :3, :3]); new = P + np.einsum("nij,nj->ni", inv, d)
    N = np.einsum("nji,nj->ni", A[:, :3, :3], game(out["nrm"])); N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)      # 서 있는 자세의 법선을 쉬는 자세로(역행렬의 전치의 역 = 전치)
    for me in gl.g["meshes"]:
        for q in me["primitives"]:
            if gl.g["materials"][q["material"]]["name"] != "limb": continue
            i = q["attributes"]["POSITION"]; v = view(gl, b, i); v[:] = new; a = gl.g["accessors"][i]; n = view(gl, b, q["attributes"]["NORMAL"]); k = out["blend"][:, None]; m = n * (1 - k) + N * k; n[:] = m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-12)
            if "min" in a: a["min"], a["max"] = v.min(0).tolist(), v.max(0).tolist()
    j = json.dumps(gl.g, ensure_ascii=False, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4); b += b"\0" * (-len(b) % 4)
    open(dst, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(b)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(b), 0x004E4942) + bytes(b))
