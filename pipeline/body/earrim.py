"""earrim.py: 귓바퀴의 가장자리를 매끄러운 곡선으로 편다. 메시의 가장자리를 고르게 하고, 가장자리를 따라 얼룩진 색과 빛 지도를 고른다

    python3 pipeline/body/earrim.py <설정.json> <바탕 폴더> <나갈 폴더>

귀의 가장자리에서 메시의 점이 1 mm쯤 들쭉날쭉하면 옆에서 본 윤곽이 움푹 파여 보인다(사용자, 12-31: "귓바퀴는 좀 더 매끄럽게"). 귀를 비스듬히 본 화면에서 가장자리의 선을 3차원으로 찾고(rim), 각도에 따라 부드럽게 이은 선으로 옮긴다. 귀의 안쪽과 머리에 붙은 쪽은 거리에 따라 옅어지게 따라오므로 귀의 생김새는 그대로다.
설정 ear_rim: yaw 가장자리를 찾는 각도, at [왼쪽 귀의 가운데, 오른쪽 귀의 가운데](mm, 묶인 자세), arc [시작, 끝] 가장자리로 보는 각도의 범위(0은 얼굴 쪽, 90은 위, 180은 뒤, 270은 아래), smooth 선을 고르는 폭(도), near 점이 따라오는 거리(mm), most 가장 크게 옮기는 거리(mm), band 색을 고르는 가장자리의 폭(mm), along 색을 고르는 길이(mm), across 색을 섞는 두께(mm), clear 옆에서 볼 때 가장자리와 머리카락 사이에 두는 틈(mm), comb 머리카락을 가장 크게 물리는 거리(mm), fade 물린 만큼이 옅어지는 길이(mm), tint 테두리의 색조를 귀 안쪽의 살에 맞추는 정도(0~1), hide 귀 뒤의 밝은 조각을 덮는 값 {reach 가장자리에서 바깥으로(mm), arc 각도의 범위, over 이보다 밝은 것만, color}
"""
import copy, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "people")]
import common as C, judge as J
import raster as R
import bodypaint as BP
from chinseam import part
from haircurtain import write

st = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))


def rim(P, T, c, side, yaw, arc, size, K=10, W=760):
    """귀를 비스듬히 본 화면에서, 가운데 c로부터 각도마다 바깥으로 나가며 깊이가 뒤로 뚝 떨어지는 자리를 찾는다. size [앞뒤, 위아래] 귀의 반지름(mm)으로 안쪽의 주름은 건너뛴다. 돌려주는 것: 각도(도), 그 자리의 3차원 점(mm), 화면의 축"""
    y = np.radians(yaw) * side; eye = np.array([np.sin(y), 0, np.cos(y)]); r = np.array([np.cos(y), 0, -np.sin(y)]); up = np.array([0, 1., 0]); front = -r * side
    t = T[np.abs(P[T] - c).max(2).min(1) < 50]; Q = np.stack([((P - c) @ front) * K + W / 2, W / 2 - ((P - c) @ up) * K, -(P - c) @ eye * K], 1); tid, bc, zb = R.raster(Q, t, W, W)[:3]; z = np.where(tid >= 0, zb / K, 60.)
    A = np.arange(arc[0], arc[1] + 1e-6, 1.5); out = []
    for a in np.radians(A):
        h = 1 / K / 2; e = 1 / np.hypot(np.cos(a) / size[0], np.sin(a) / size[1]); s = np.arange(e * (.78 - .14 * np.exp(-((np.degrees(a) - 215) / 30) ** 2)), e * 1.3, h); X, Y = W / 2 + np.cos(a) * s * K, W / 2 - np.sin(a) * s * K; d = nd.map_coordinates(z, [Y, X], order=0, mode="nearest"); n = 6; k = np.flatnonzero(d[n:] - d[:-n] > 1.0)
        if not len(k): out.append([np.nan] * 3); continue
        k = k[0]
        while k + 1 < len(d) and d[k + 1] - d[k] < .45: k += 1
        out.append(c + front * np.cos(a) * s[k] + up * np.sin(a) * s[k] - eye * d[k])
    return A, np.array(out), (front, up, eye)


def even(A, X, w):
    """각도에 따라 고르게 잇는다. 튀는 점은 버린다. 둥근 선이 안으로 줄어드는 만큼은 되돌린다"""
    ok = np.isfinite(X[:, 0])
    def f(V, m, h):
        d = A[:, None] - A[None]; g = np.exp(-(d / h) ** 2 / 2) * m; out = np.zeros_like(V)
        for i in range(len(A)):                                                         # 자리마다 2차식을 맞춘다(가장자리에서도 치우치지 않는다)
            B = np.stack([np.ones(len(A)), d[i], d[i] ** 2], 1) / [1, h, h * h]; G = (B * g[i][:, None]).T; out[i] = np.linalg.lstsq(G @ B + 1e-9 * np.eye(3), G @ np.nan_to_num(V), rcond=None)[0][0]
        return out
    m = ok.astype(float)
    for _ in range(4): Y = f(X, m, w); e = np.linalg.norm(np.nan_to_num(X - Y), axis=1); s = np.median(e[ok]) * 1.48 + .05; m = ok / (1 + (e / (2.5 * s)) ** 2)
    return Y


class Ear:
    """한쪽 귀의 가장자리: A 각도, R 지금의 선, Y 고른 선, 화면의 축(front, up, eye)"""
    def __init__(e, o, P, T, side):
        e.side, e.c = side, np.array(o["at"][0 if side > 0 else 1], float); e.A, e.R, (e.f, e.u, e.e) = rim(P, T, e.c, side, o["yaw"], o["arc"], o["size"]); e.Y = even(e.A, e.R, o["smooth"]); ok = np.isfinite(e.R[:, 0]); e.R[~ok] = e.Y[~ok]; D = e.Y - e.R; n = np.linalg.norm(D, axis=1, keepdims=True); D *= np.minimum(1, o["most"] / np.maximum(n, 1e-9)); k = st((e.A - e.A[0]) / 12) * st((e.A[-1] - e.A) / 12); e.D = D * k[:, None]; e.Y = e.R + e.D
        e.len = np.r_[0, np.cumsum(np.linalg.norm(np.diff(e.Y, axis=0), axis=1))]
        print("왼쪽" if side > 0 else "오른쪽", "귀: 못 찾은 각도 %d/%d, 옮긴 거리 가운데값 %.2f mm, 가장 크게 %.2f mm" % ((~ok).sum(), len(ok), np.median(n), np.linalg.norm(e.D, axis=1).max()))

    def near(e, P, X):
        """점마다 선 X의 가장 가까운 자리: 거리, 번호"""
        return cKDTree(X).query(P)

    def flat(e, P):
        """화면에서 본 자리: 앞, 위, 카메라 쪽(가운데에서 잰 mm)"""
        q = P - e.c; return q @ e.f, q @ e.u, q @ e.e


def bend(o, P, ears):
    """가장자리의 움직임을 둘레의 점에 옅어지게 나눈다"""
    X = P.copy()
    for e in ears:
        m = np.flatnonzero(np.abs(P - e.c).max(1) < 45); d, i = e.near(P[m], e.R); w = np.exp(-(d / o["near"]) ** 2 / 2) * (d < 3.5 * o["near"]); g = np.exp(-((e.len[i][:, None] - e.len[None]) / 1.5) ** 2 / 2); X[m] += (g @ e.D / g.sum(1, keepdims=True)) * w[:, None]
    return X


def draw(P, U, T, tex, view, c, K, W, cut=110):
    """view(앞, 위, 카메라 쪽의 축)에서 본 깊이와, 그림의 투명한 곳을 뺀 가림. 돌려주는 것: 깊이(mm, 없으면 inf)"""
    f, u, y = view; t = T[np.abs(P[T] - c).max(2).min(1) < 60]; Q = np.stack([((P - c) @ f) * K + W / 2, W / 2 - ((P - c) @ u) * K, -(P - c) @ y * K], 1); tid, bc, zb = R.raster(Q, t, W, W)[:3]; z = np.full((W, W), np.inf); m = tid >= 0; uv = (U[t[tid[m]]] * bc[m][..., None]).sum(1); h, w = tex.shape; a = tex[np.clip((uv[:, 1] * h).astype(int), 0, h - 1), np.clip((uv[:, 0] * w).astype(int), 0, w - 1)] > cut; v = zb[m] / K; v[~a] = np.inf; z[m] = v; return z


def comb(o, e, H, alpha, K=8, W=720):
    """옆에서 볼 때 귀의 가장자리를 덮는 머리카락의 앞끝을 뒤로 물린다. H [(점, 텍스처 자리, 삼각형)]. 돌려주는 것: 높이마다 물리는 거리"""
    view = (np.array([0, 0, 1.]), np.array([0, 1., 0]), np.array([e.side, 0, 0.])); hit = np.zeros((W, W), bool)
    for P, U, T in H: hit |= np.isfinite(draw(P, U, T, alpha, view, e.c, K, W))
    lo, hi = e.Y[:, 1].min() + 3, e.Y[:, 1].max() - 15; ys = np.arange(e.c[1] - 40, e.c[1] + 40, .5); back = (e.A > 115) & (e.A < 262); need = np.zeros(len(ys)); front = np.full(len(ys), np.nan)
    for j, y in enumerate(ys):
        row = hit[int(W / 2 - (y - e.c[1]) * K)]; zr = np.interp(y, e.Y[back][::-1, 1], e.Y[back][::-1, 2]); x = np.flatnonzero(row[: int((zr + 9 - e.c[2]) * K + W / 2)])
        if len(x) and lo < y < hi: front[j] = (x.max() - W / 2) / K + e.c[2]; need[j] = max(0, front[j] - zr + o["clear"])
    n = nd.gaussian_filter1d(nd.maximum_filter1d(need, 9), 5); n = np.minimum(n, o["comb"]); print("   머리카락이 가장자리를 덮은 폭: 가장 크게 %.1f mm, 물린 거리 %.1f mm" % (max(0, np.nanmax(front - np.interp(ys, e.Y[back][::-1, 1], e.Y[back][::-1, 2])) if np.isfinite(front).any() else 0), n.max())); f = np.interp(ys, ys[np.isfinite(front)], front[np.isfinite(front)]) if np.isfinite(front).any() else np.full(len(ys), e.c[2])
    return ys, n, nd.gaussian_filter1d(f, 8)


def push(o, e, P, plan):
    ys, n, f = plan; X = P.copy(); m = (P[:, 0] * e.side > 50) & (P[:, 1] > ys[0]) & (P[:, 1] < ys[-1]) & (P[:, 2] < e.c[2] + 12); y, z = P[m, 1], P[m, 2]; a = np.interp(y, ys, n); b = np.interp(y, ys, f); X[m, 2] -= a * st((z - b + o["fade"]) / (o["fade"] - 6)); return X


def paint(o, ears, P, N, U, T, src, dst):
    """가장자리의 좁은 띠에서 색과 빛 지도를 가장자리를 따라 고르게 한다. 가장자리를 가로지르는 명암(둥근 귓바퀴의 음영)은 그대로 둔다. 귀 뒤의 머리에 남은 밝은 조각은 그늘의 색으로 덮는다"""
    for f in ("lady-skin.png", "lady-turn-skin.png"):
        im = np.asarray(Image.open(src + "/" + f)); n = im.shape[1]; k = im.shape[0] // n; L = im.reshape(k, n, n, -1)[..., :3].astype(float); out = L.copy(); (r, c), t, w = BP.texels(U, T, n); X = (P[T[t]] * w[..., None]).sum(1); G = (N[T[t]] * w[..., None]).sum(1); G /= np.linalg.norm(G, axis=1, keepdims=True) + 1e-9; put = np.zeros((n, n), bool); rgb = np.asarray(Image.open(src + "/lady-skin.png").convert("RGB").resize((n, n), Image.BOX)).astype(float); flesh = (rgb[..., 0] - rgb[..., 2] > 18) & (rgb.mean(-1) > 42) & (rgb[..., 0] > rgb[..., 1] + 6); flesh = nd.binary_erosion(flesh, iterations=max(1, n // 700))          # 머리띠와 머리카락이 번진 자리는 섞지 않는다
        for e in ears:
            m = np.flatnonzero(np.abs(X - e.c).max(1) < 40); d, i = e.near(X[m], e.Y); m, d, i = m[d < o["band"] * 1.6], d[d < o["band"] * 1.6], i[d < o["band"] * 1.6]; a, b, z = e.flat(X[m]); ra, rb, rz = e.flat(e.Y); ang = np.radians(e.A[i]); rho = np.hypot(a, b) - np.hypot(ra[i], rb[i]); deep = z - rz[i]
            q = np.stack([e.len[i] / o["along"], rho / o["across"], deep / (o["across"] * 3)], 1); v = L[:, r[m], c[m]]; f_ = flesh[r[m], c[m]]; pick = np.flatnonzero(f_)[::max(1, f_.sum() // 20000)]; tree = cKDTree(q[pick]); vs = v[:, pick]; g, j = tree.query(q, k=300, distance_upper_bound=2.6); g = np.where(np.isfinite(g), np.exp(-g ** 2 / 2), 0); j = np.minimum(j, vs.shape[1] - 1)
            y = np.stack([(vs[l][j] * g[..., None]).sum(1) / np.maximum(g.sum(1), 1e-9)[:, None] for l in range(k)])
            if o.get("tint"):                                                                     # 붉게 달아오른 테두리의 색조를 귀 안쪽의 살과 같게 한다. 밝기는 그대로 둔다
                w_ = np.flatnonzero(np.abs(X - e.c).max(1) < 30); d_, i_ = e.near(X[w_], e.Y); a_, b_, z_ = e.flat(X[w_]); w_ = w_[(d_ > 4) & (d_ < 11) & (np.hypot(a_, b_) < np.hypot(ra[i_], rb[i_])) & flesh[r[w_], c[w_]] & (G[w_] @ e.e > .3)]; q_ = L[:, r[w_], c[w_]]
                for l in range(k):
                    if f == "lady-skin.png": t_ = np.median(q_[l] / (q_[l].mean(1, keepdims=True) + 1e-6), axis=0); u_ = y[l].mean(1, keepdims=True); y[l] = y[l] * (1 - o["tint"]) + u_ * t_ * o["tint"]
                    else: t_ = np.median(q_[l] - q_[l].mean(1, keepdims=True), axis=0); u_ = y[l].mean(1, keepdims=True); y[l] = y[l] * (1 - o["tint"]) + (u_ + t_) * o["tint"]
            end = st((e.len[i] - 4) / 6) * st((e.len[-1] - e.len[i] - 4) / 6); h = (st((o["band"] * 1.5 - d) / (o["band"] * .7)) * end * (g.sum(1) > 1) * nd.gaussian_filter(flesh.astype(float), n / 1000)[r[m], c[m]])[None, :, None]; out[:, r[m], c[m]] = v * (1 - h) + y * h; put[r[m], c[m]] = True
            print(f, "왼쪽" if e.side > 0 else "오른쪽", "띠의 화소 %d, 바뀐 크기 평균 %.1f, 가장 크게 %.0f" % (len(m), np.abs((y - v) * h).mean(), np.abs((y - v) * h).max()))
            if f == "lady-skin.png" and "hide" in o:                                             # 귀 뒤에서 머리에 붙은 자리: 귀의 가장자리보다 바깥이고 카메라에서 멀다
                m = np.flatnonzero((np.abs(X - e.c).max(1) < 45)); a, b, z = e.flat(X[m]); an = np.degrees(np.arctan2(b, a)) % 360; ra_, rz_ = np.interp(an, e.A, np.hypot(ra, rb), left=99, right=99), np.interp(an, e.A, rz); ho = np.hypot(a, b) - ra_; x = st((ho - .5) / 1) * st((rz_ - z - .3) / 1.5) * st((o["hide"]["reach"] - ho) / 5) * st((an - o["hide"]["arc"][0]) / 8) * st((o["hide"]["arc"][1] - an) / 8); lum = L[0, r[m], c[m]].mean(-1); x *= st((lum - o["hide"]["over"]) / 15); col = np.array(o["hide"]["color"], float); out[0, r[m], c[m]] = out[0, r[m], c[m]] * (1 - x[:, None]) + col * x[:, None]; put[r[m][x > 0], c[m][x > 0]] = True; print("   귀 뒤의 밝은 조각 %d화소를 그늘로 덮음" % (x > .3).sum())
        on = np.zeros((n, n), bool); on[r, c] = True; g = nd.distance_transform_edt(~on, return_indices=True); pad = ~on & (g[0] < 5) & put[tuple(g[1])]; out[:, pad] = out[:, g[1][0][pad], g[1][1][pad]]; new = im.copy().reshape(k, n, n, -1); new[..., :3] = np.clip(np.round(out), 0, 255); Image.fromarray(new.reshape(im.shape).astype(np.uint8)).save(dst + "/" + f)


def main(cfg, src, dst, models=("lady-swim.glb", "lady-day.glb")):
    o = C.config(cfg)["ear_rim"]; os.makedirs(dst, exist_ok=True); alpha = np.asarray(Image.open(src + "/lady-hair.png").convert("RGBA"))[..., 3]; ears = plans = None
    for name in models:
        gl = J.Glb(src + "/" + name); q, s, T = part(gl, "skin"); P = s["POSITION"].astype(float) * 1000; new = {}
        if ears is None: ears = [Ear(o, P, T, 1), Ear(o, P, T, -1)]
        new[q["attributes"]["POSITION"]] = (bend(o, P, ears) / 1000).astype("f4"); hs = [(n,) + part(gl, n) for n in ("hair", "strand")]
        if plans is None: plans = [comb(o, e, [(h[2]["POSITION"].astype(float) * 1000, h[2]["TEXCOORD_0"].astype(float), h[3]) for h in hs], alpha) for e in ears]
        for n, hq, hs_, hT in hs:
            X = hs_["POSITION"].astype(float) * 1000
            for e, p in zip(ears, plans): X = push(o, e, X, p)
            new[hq["attributes"]["POSITION"]] = (X / 1000).astype("f4")
        if name == models[0]: paint(o, ears, new[q["attributes"]["POSITION"]].astype(float) * 1000, s["NORMAL"].astype(float), s["TEXCOORD_0"].astype(float), T, src, dst)
        write(copy.deepcopy(gl.g), gl.b, new, dst + "/" + name); print("저장", dst + "/" + name)


if __name__ == "__main__": main(*sys.argv[1:4])
