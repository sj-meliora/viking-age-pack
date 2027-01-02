"""napeglow.py: 옆모습에서 목덜미에 뜨는 띠(빛번짐)를 없앤다 (Claude가 정한 방법. 사용자, 01-02: "오른쪽 목덜미 약간의 빛번짐이 있는데 그건 수정해주고")

    python3 pipeline/body/napeglow.py <설정.json> <모델 폴더> <그 모델을 찍은 폴더,...> <나갈 폴더> [미리 볼 그림]

- 까닭: 목의 명암은 살의 그림에 각도마다 다른 빛의 그림(lady-swim-turn-neck.png, 층마다 한 각도)을 곱해서 만든다. 살의 그림에서 어두워지는 경계와 빛의 그림에서 밝아지는 경계가 3~6 mm 어긋나서,
  78도부터는 밝은 띠로, 60~72도에서는 짙은 띠로 보였다.
- 고치는 법: 찍은 각도마다 목덜미의 밝기에서 완만한 면을 뺀 나머지(띠)를 같은 살의 자리에 모은다. 두 층(42도, 78도)의 값을 얼마나 바꾸면 모든 각도의 띠가 함께 작아지는지 최소 제곱으로 푼다.
  살의 그림, 살결, 모양은 건드리지 않는다. 넣지 않은 각도에는 새 경계가 생길 수 있어서, 목덜미가 보이는 각도(45~90도)를 모두 넣는다(처음에 만든 세 판이 그래서 버려졌다).
설정 nape_glow: side(-1 오른쪽, 1 왼쪽), views [[그림 이름, 각도], ...], high, deep [시작, 다 고치는 처음, 다 고치는 끝, 끝](m), strength 층을 곱하는 세기(look.neck_turn), keep 조금만 바꾸려는 정도, wide 완만한 면을 맞추는 둘레(mm), soft 띠를 고르는 폭(mm), dark 이만큼(log2) 어두우면 머리카락으로 보고 뺀다, step 한 번에 고치는 몫
"""
import json, multiprocessing as mp, os, shutil, sys
import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates
import bodyscore as B, closing as K
from bodypaint import texels
from sideeye import step

FILE = "lady-swim-turn-neck.png"; AT = (42.4, 78.0); CELL = .001; BOX = (1.43, 1.525, -.045, .05)
IN = {}


def ramp(v, r): return step(r[0], r[1], v) * (1 - step(r[2], r[3], v))


def field(a):
    """한 그림에서 목덜미의 밝기(log2)를 (높이, 앞뒤) 1 mm 눈금에 모은다"""
    png = a; o = IN["o"]; m = K.maps(IN["gl"], png); im = np.asarray(Image.open(png).convert("RGB")).astype(float); at = m["at"]; y0, y1, z0, z1 = BOX
    L = np.log2(B.lin(im / 255.) @ [.2126, .7152, .0722] + 1e-4); near = np.ones(L.shape, bool); skin = m["who"] == 2; near = distance_transform_edt(np.pad(skin, 1, constant_values=False))[1:-1, 1:-1] > 3                     # 머리카락의 가장자리는 뺀다
    k = near & (at[..., 0] * o["side"] > .004) & (at[..., 1] > y0) & (at[..., 1] < y1) & (at[..., 2] > z0) & (at[..., 2] < z1) & (m["face"] > .15); n = (round((y1 - y0) / CELL), round((z1 - z0) / CELL)); i = ((at[k][:, 1] - y0) / CELL).astype(int).clip(0, n[0] - 1); j = ((at[k][:, 2] - z0) / CELL).astype(int).clip(0, n[1] - 1)
    H = np.zeros(n); W = np.zeros(n); np.add.at(H, (i, j), L[k]); np.add.at(W, (i, j), 1); return np.where(W > 2, H / np.maximum(W, 1), np.nan)


def blur(a, w, s): return gaussian_filter(np.where(w > 0, np.nan_to_num(a), 0) * w, s) / np.maximum(gaussian_filter(w, s), 1e-3)


def plane(H, w, s):
    """자리마다 둘레(폭 s mm)의 밝기에 기운 면을 맞춘 값. 그냥 흐리면 머리카락 곁의 끝에서 기울기가 눌린다"""
    n = H.shape; y, z = np.mgrid[:n[0], :n[1]].astype(float); g = lambda a: gaussian_filter(a * w, s, truncate=3.); h = np.nan_to_num(H); X = (np.ones(n), y, z); A = np.empty(n + (3, 3)); b = np.empty(n + (3,))
    for i in range(3):
        b[..., i] = g(h * X[i])
        for j in range(3): A[..., i, j] = g(X[i] * X[j])
    C = np.zeros(n + (3, 3)); C[..., 0, 0] = 1; C[..., 1, 0], C[..., 2, 0] = y, z; C[..., 1, 1] = C[..., 2, 2] = 1                                                                       # 원점을 그 자리로 옮겨 푼다
    Q = np.linalg.inv(C); A = Q @ A @ Q.swapaxes(-1, -2); b = (Q @ b[..., None])[..., 0]; A[..., 0, 0] += 1e-6; A[..., 1, 1] += 1e-3; A[..., 2, 2] += 1e-3; return np.linalg.solve(A, b[..., None])[..., 0, 0]


def band(H, o, M):
    """완만한 면에서 벗어난 만큼. 띠에 끌리지 않게 여러 번 가볍게 맞춘다. 머리카락처럼 훨씬 어두운 자리는 뺀다"""
    ok = np.isfinite(H) & (M > .02); ok &= np.nan_to_num(H, nan=-99) > np.nanmedian(H[ok]) - o.get("dark", .7); w = ok.astype(float); q = w.copy()
    for _ in range(5): r = H - plane(H, q, o["wide"]); s = 1.2 * np.median(np.abs(r[ok])) + 1e-3; q = np.where(ok, 1 / (1 + (np.nan_to_num(r) / s) ** 2), 0)
    return np.where(ok, blur(r, w, o["soft"]), np.nan), ok


def weights(yaw):
    """[42도 층, 78도 층]이 그 각도에서 섞이는 몫"""
    a = abs(yaw)
    if a <= AT[0]: return [a / AT[0], 0]
    if a <= AT[1]: f = (a - AT[0]) / (AT[1] - AT[0]); return [1 - f, f]
    return [0, 1 - (a - AT[1]) / (180 - AT[1])]


def main(cfg, src, film, dst, look=""):
    o = json.load(open(cfg))["nape_glow"]; gl = K.model(src); IN.update(o=o, gl=gl); os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src):
        if f != FILE and not os.path.exists(os.path.join(dst, f)): shutil.copy(os.path.join(src, f), dst)
    find = lambda v: next((d + "/%s.png" % v for d in film.split(",") if os.path.exists(d + "/%s.png" % v)), None); V = [(v, y) for v, y in o["views"] if find(v)]
    with mp.get_context("fork").Pool(3) as p: F = p.map(field, [find(v) for v, _ in V], 1)
    y0, y1, z0, z1 = BOX; n = F[0].shape; gy, gz = np.meshgrid(np.arange(n[0]) * CELL + y0, np.arange(n[1]) * CELL + z0, indexing="ij"); M = ramp(gy, o["high"]) * ramp(gz, o["deep"])
    R = [band(H, o, M) for H in F]; r = np.stack([a for a, _ in R]); w = np.stack([k for _, k in R]).astype(float); C = np.array([weights(y) for _, y in V]) * o["strength"]
    N = np.einsum("vij,va,vb->ijab", w, C, C) + np.eye(2) * o["keep"]; b = np.einsum("vij,va,vij->ija", w, C, -np.nan_to_num(r)); d = np.linalg.solve(N, b[..., None])[..., 0]; seen = gaussian_filter(w.max(0), 2); d = np.stack([gaussian_filter(d[..., i], 1.) for i in (0, 1)], -1) * M[..., None] * seen[..., None] * o["step"]
    S = (M > .5)
    for (v, y), a, k, c in zip(V, r, w, C): q = S & (k > 0); print("  %-26s 띠의 세기 %.4f → %.4f (풀어 본 값)" % (v, a[q].std() if q.any() else 0, (a + d @ c)[q].std() if q.any() else 0))
    # 빛의 층에 옮긴다
    im = np.asarray(Image.open(os.path.join(src, FILE)).convert("RGB")).astype(float); t = im.shape[1]; m = next(a for a in gl.prims if a["name"] == "limb"); P, T = m["pos"].astype(float), m["tri"]; c = P[T].mean(1); near = (c[:, 0] * o["side"] > -.002) & (c[:, 1] > y0 - .01) & (c[:, 1] < y1 + .01) & (c[:, 2] > z0 - .01) & (c[:, 2] < z1 + .01)
    (i, j), k, e = texels(gl.uv["limb"], T[near], t); at = np.einsum("nk,nkc->nc", e, P[T[near][k]]); on = at[:, 0] * o["side"] > 0; D = np.zeros((t, t, 2))
    for q in (0, 1): D[i, j, q] = map_coordinates(d[..., q], [(at[:, 1] - y0) / CELL - .5, (at[:, 2] - z0) / CELL - .5], order=1, mode="constant") * on
    own = np.zeros((t, t), bool); own[i, j] = True; (a, b2), _, _ = texels(gl.uv["limb"], T, t); full = np.zeros((t, t), bool); full[a, b2] = True; h, g = distance_transform_edt(~own, return_indices=True); edge = (h > 0) & (h < 3) & ~full; D[edge] = D[g[0][edge], g[1][edge]]
    for q, layer in ((0, 1 if o["side"] < 0 else 3), (1, 0 if o["side"] < 0 else 4)): im[layer * t:(layer + 1) * t] += D[..., q:q + 1] * 127
    Image.fromarray(im.round().clip(0, 255).astype(np.uint8)).save(os.path.join(dst, FILE)); print("바꾼 층의 크기(255 가운데): 42도 가장 큰 값 %.0f, 78도 가장 큰 값 %.0f" % (np.abs(D[..., 0]).max() * 127, np.abs(D[..., 1]).max() * 127))
    if look:
        g = lambda a, s: np.stack([np.clip(np.nan_to_num(a, nan=0) * s + 128, 0, 255)] * 3, -1).astype(np.uint8)[::-1]; rows = [np.concatenate([g(np.where(np.isfinite(H), H - np.nanmedian(H), np.nan) + k_ * 0, 130) for H, k_ in zip(F, w)], 1), np.concatenate([g(np.where(np.isfinite(H), H - np.nanmedian(H) + d @ c_, np.nan), 130) for H, c_ in zip(F, C)], 1), np.concatenate([g(d @ c_, 500) for c_ in C], 1)]
        q = Image.fromarray(np.concatenate(rows, 0)); q.resize((q.width * 3, q.height * 3), 0).save(look)


if __name__ == "__main__": main(*sys.argv[1:6])
