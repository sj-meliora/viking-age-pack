"""strapmesh.py: 어깨끈(목 뒤로 묶는 비키니 끈)에 두께를 준다. 살 위에 얹은 얇은 끈의 메시를 몸(limb)에 더한다.

    python3 pipeline/body/strapmesh.py <설정.json> <지금.glb> <나갈.glb>

끈을 텍스처로만 그리면, 걸을 때 비스듬한 앞에서 먼 쪽의 끈이 가슴의 굴곡 뒤로 숨어 점선처럼 끊긴다(12-31, 여덟 장면 가운데 여섯 장면). 실제 끈은 살에서 2~3 mm 솟아 있어서 이어져 보인다.
- 가운데 선은 strappaint.py가 칠한 선과 같다(같은 설정 shoulder_strap, 게임에서 서 있는 자세).
- 끈의 색은 그 자리의 텍스처에서, 칠한 끈의 가운데만(core, 폭의 몫) 읽는다. 가장자리까지 읽으면 살과 섞인 색이 묻어 옅은 보라색 테두리가 생겼다. 그래서 재질과 텍스처를 늘리지 않는다. 텍스처의 이음매를 넘는 자리는 앞 칸의 색을 이어 쓴다.
- 뼈의 가중치는 바로 밑 살의 값이라서, 고개를 돌리거나 걸을 때 살과 함께 움직인다.
- 이 단계는 칠하기를 다 마친 뒤에 한다. 먼저 하면 칠하는 스크립트가 끈의 메시를 살로 여긴다. 점은 limb의 끝에 덧붙이므로 앞 점들의 번호는 그대로다.
설정: shoulder_strap.mesh = {width_mm 폭, high_mm 살에서 솟는 높이, sink_mm 가장자리를 살에 묻는 깊이, rings 마디의 수, ends_mm [컵 쪽 끝, 목 뒤 끝]에서 높이를 줄이는 거리(컵 쪽이 길면 컵과 만나는 자리가 걸을 때 다시 끊긴다), core 색을 읽는 폭의 몫, into_mm 컵의 꼭짓점 아래로 겹치는 길이}
"""
import os, sys
import numpy as np
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, strappaint as SP
from haircurtain import read, write

RING = np.array([-1.0, -0.72, -0.28, 0.28, 0.72, 1.0])


def closest(P, V, T, tree, k=24):
    """점마다 가장 가까운 겉면의 자리: (삼각형, 무게중심, 거리)"""
    c = tree.query(P, k=k)[1]; a, b, d = V[T[c][..., 0]], V[T[c][..., 1]], V[T[c][..., 2]]; p = P[:, None]
    ab, ad, ap = b - a, d - a, p - a; dot = lambda x, y: (x * y).sum(-1); d00, d01, d11, d20, d21 = dot(ab, ab), dot(ab, ad), dot(ad, ad), dot(ap, ab), dot(ap, ad); den = np.maximum(d00 * d11 - d01 ** 2, 1e-18)
    v, w = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den; B = np.clip(np.stack([1 - v - w, v, w], -1), 0, None); B /= B.sum(-1, keepdims=True)
    q = B[..., :1] * a + B[..., 1:2] * b + B[..., 2:] * d; r = np.linalg.norm(q - p, axis=-1); i = r.argmin(1); n = np.arange(len(P)); return c[n, i], B[n, i], r[n, i]


def main(cfg_path, src, dst):
    cfg = C.config(cfg_path); S = cfg["shoulder_strap"]; M = S["mesh"]; gl = J.Glb(src); g = gl.g
    q = next(q for m in g["meshes"] for q in m["primitives"] if g["materials"][q["material"]]["name"] == "limb"); at = q["attributes"]; O = {k: read(g, gl.b, i).copy() for k, i in at.items()}; T = read(g, gl.b, q["indices"]).reshape(-1, 3).astype(int)
    W = gl.sample("idle")[1]; W = W[::max(1, len(W) // 12)]; B = (W[:, gl.joints] @ gl.ibm).mean(0); w = O["WEIGHTS_0"].astype(float); w /= w.sum(1, keepdims=True); j = O["JOINTS_0"].astype(int); NB = B.shape[0]
    A = np.einsum("nk,nkij->nij", w, B[j]); X = np.einsum("nij,nj->ni", A[:, :3], np.c_[O["POSITION"], np.ones(len(w))]); N = np.einsum("nij,nj->ni", A[:, :3, :3], O["NORMAL"]); N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
    size = 2048; P, has = SP.standing(src, size); rise = gl.head_rise(W); toG = lambda p: np.stack([p[:, 0], p[:, 2] + rise, -p[:, 1]], 1); tree = cKDTree(X[T].mean(1)); uv = O["TEXCOORD_0"].astype(float)
    full = lambda t, b: np.stack([(b[:, k, None] * np.eye(NB)[j[T[t][:, k]]].transpose(1, 0, 2) * w[T[t][:, k]].T[..., None]).sum(0) for k in range(3)]).sum(0)
    a, b = np.array(S["at"][0], float), np.array(S["at"][1], float); S = dict(S, at=[(a - (b - a) / (b[0] - a[0]) * M.get("into_mm", 0) / 1000).tolist()] + S["at"])      # 컵의 천 위로 조금 더 내려서 잇는다
    new = {k: [] for k in at}; tris = []; base = len(X)
    for sg in (1, -1):
        L = toG(SP.path(P, has, S, sg)); L = SP.resample(L, 0.001); L = nd.gaussian_filter1d(L, 4, axis=0, mode="nearest"); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(L, axis=0), axis=1))]; n = M["rings"]; t = np.linspace(0, s[-1], n); L = np.stack([np.interp(t, s, L[:, k]) for k in range(3)], 1)
        f, b, _ = closest(L, X, T, tree); U = (b[..., None] * N[T[f]]).sum(1); foot = (b[..., None] * X[T[f]]).sum(1); mm = s[-1] / (n - 1) * 1000; U = nd.gaussian_filter1d(U, 8 / mm, axis=0, mode="nearest"); D = np.gradient(L, axis=0); D /= np.linalg.norm(D, axis=1, keepdims=True); U -= D * (U * D).sum(1, keepdims=True); U /= np.linalg.norm(U, axis=1, keepdims=True); side = np.cross(D, U)
        off = ((foot - L) * U).sum(1); lift = nd.gaussian_filter1d(nd.maximum_filter1d(off, max(3, int(6 / mm) | 1), mode="nearest"), 5 / mm, mode="nearest"); mid = L + U * lift[:, None]                                   # 팽팽한 끈: 패인 곳은 건너고 솟은 곳은 넘는다
        end = np.clip(np.minimum(t / M["ends_mm"][0], (s[-1] - t) / M["ends_mm"][1]) * 1000, 0, 1); end = end * end * (3 - 2 * end); h = M["high_mm"] / 1000 * (.1 + .9 * end); hw = M["width_mm"] / 2000
        V = mid[:, None] + side[:, None] * (RING[None, :, None] * hw) + U[:, None] * ((np.sqrt(1 - RING ** 2)[None] * (h[:, None] + M["sink_mm"] / 1000)) - M["sink_mm"] / 1000)[..., None]
        nn = side[:, None] * (RING[None, :, None] / hw) + U[:, None] * (np.sqrt(1 - RING ** 2)[None] / h[:, None])[..., None]; nn /= np.linalg.norm(nn, axis=-1, keepdims=True); V, nn = V.reshape(-1, 3), nn.reshape(-1, 3); K = len(RING)
        look = (mid[:, None] + side[:, None] * (RING[None, :, None] * hw * M.get("core", .3))).reshape(-1, 3); f, b, _ = closest(look, X, T, tree); tx = (b[..., None] * uv[T[f]]).sum(1).reshape(n, K, 2); fc, bc, dist = closest(np.repeat(mid, K, 0), X, T, tree); FW = full(fc, bc)      # 가중치는 마디마다 하나: 끈이 폭 방향으로 접히지 않는다
        seam = np.zeros(n, bool)
        for i in range(n):                                                      # 한 마디 안에서 텍스처의 이음매를 넘으면 가운데 칸의 색을 쓴다
            c = tx[i, K // 2]; far = np.linalg.norm(tx[i] - c, axis=1) > 0.012; tx[i][far] = c
        for i in range(1, n): seam[i] = np.linalg.norm(tx[i, K // 2] - tx[i - 1, K // 2]) > 0.02
        o = np.argsort(-FW, 1)[:, :4]; ww = np.take_along_axis(FW, o, 1); ww /= ww.sum(1, keepdims=True); AA = np.einsum("nk,nkij->nij", ww, B[o]); I = np.linalg.inv(AA); pos = np.einsum("nij,nj->ni", I[:, :3], np.c_[V, np.ones(len(V))]); nor = np.einsum("nij,nj->ni", I[:, :3, :3], nn); nor /= np.linalg.norm(nor, axis=1, keepdims=True)
        rows = {"POSITION": pos, "NORMAL": nor, "TEXCOORD_0": tx.reshape(-1, 2), "JOINTS_0": o, "WEIGHTS_0": ww}; idx = np.arange(n * K).reshape(n, K); cur = idx.copy(); extra = {k: [] for k in rows}; total = n * K; F = []
        for i in range(1, n):
            a = cur[i - 1] if not seam[i] else idx[i - 1]; c = idx[i]
            if seam[i]:                                                         # 이음매를 넘는 마디: 뒤 고리를 앞 고리의 색으로 한 벌 더 둔다
                for k in rows: extra[k].append(rows[k][idx[i]] if k != "TEXCOORD_0" else rows[k][idx[i - 1]])
                c = np.arange(total, total + K); total += K
            for e in range(K - 1): F += [[a[e], a[e + 1], c[e + 1]], [a[e], c[e + 1], c[e]]]
        F = np.array(F); vv = np.vstack([V] + [V[idx[i]] for i in range(1, n) if seam[i]]); fn = np.cross(vv[F[:, 1]] - vv[F[:, 0]], vv[F[:, 2]] - vv[F[:, 0]]); out = np.repeat(U, K, 0); out = np.vstack([out] + [out[idx[i]] for i in range(1, n) if seam[i]]); flip = (fn * out[F[:, 0]]).sum(1) < 0; F[flip] = F[flip][:, ::-1]
        for k in rows: new[k].append(np.vstack([rows[k]] + extra[k]))
        tris.append(F + base); base += total
        print("  %s 끈: 길이 %.1f cm, 마디 %d개(%.1f mm), 이음매 %d곳, 살에서 가운데 선까지 %.1f~%.1f mm" % ("왼쪽" if sg > 0 else "오른쪽", s[-1] * 100, n, mm, seam.sum(), dist.min() * 1000, dist.max() * 1000))
    put = {at[k]: np.vstack([O[k], np.vstack(new[k])]).astype(O[k].dtype) for k in at}; I = read(g, gl.b, q["indices"]); put[q["indices"]] = np.concatenate([T.reshape(-1), np.concatenate(tris).reshape(-1)]).astype(np.uint32).reshape(-1, 1); g["accessors"][q["indices"]]["componentType"] = 5125
    write(g, gl.b, put, dst); print("저장 %s: 더한 점 %d개, 삼각형 %d개" % (dst, base - len(X), sum(map(len, tris))))


if __name__ == "__main__": main(*sys.argv[1:4])
