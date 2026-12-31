"""jawclean.py: 턱선을 따라 난 가늘고 구불구불한 줄을 얼굴 살 텍스처(lady-skin.png)에서 지운다. 턱선의 그림은 원본 영상에서 비스듬히 읽힌 자리라 결이 옆으로 늘어나 있었고, 폰에서 가까이 보면 잔주름처럼 보였다(사용자, 12-31 밤: "턱과 목 경계가 약간 주름진 느낌")

    python3 pipeline/body/jawclean.py <설정.json> <모델 폴더> <나갈 텍스처.png>

살의 겉면을 따라 fine보다 굵고 wide보다 가는 무늬만 지운다. 그보다 고운 살결과 넓은 명암은 그대로 둔다. 목과 맞닿은 선에서 멀어지면 원래 그림으로 돌아간다.
설정 jaw_clean: fine, wide 지울 무늬의 굵기의 아래와 위(mm), reach [다 지우는, 원래로 돌아가는] 맞닿은 선에서의 거리(mm), top [다 지우는, 원래로 돌아가는] 높이(m), ear 귀에서 이만큼(mm) 안은 고치지 않는다, back [다 지우는, 원래로 돌아가는] 앞뒤의 자리(m, 머리카락에 가린 목덜미는 고치지 않는다). 값은 Claude가 정했다
"""
import os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "people")]
import common as C, judge as J, bodyscore as S, bodypaint as BP
from chinseam import part, st


def main(cfg, src, out):
    c = C.config(cfg); o = c["jaw_clean"]; gl = J.Glb(src + "/lady-swim.glb"); M = []
    for name in ("skin", "limb"):
        q, s, T = part(gl, name); P, N, U = (s[a].astype(float) for a in ("POSITION", "NORMAL", "TEXCOORD_0")); T = T[(P[T][:, :, 1].max(1) > 1.36) & (P[T][:, :, 1].min(1) < 1.56) & (np.abs(P[T][:, :, 0]).max(1) < .13)]; M.append((P, N, U, T))
    im = np.asarray(Image.open(src + "/lady-skin.png")).copy(); n = im.shape[1]; P, N, U, T = M[0]; (r, k), t, w = BP.texels(U, T, n); g = lambda A: (A[T[t]] * w[..., None]).sum(1); X = g(P) * 1000; G = g(N); G /= np.linalg.norm(G, axis=1, keepdims=True) + 1e-9
    P2, N2, U2, T2 = M[1]; (r2, k2), t2, w2 = BP.texels(U2, T2, 1024); X2 = (P2[T2[t2]] * w2[..., None]).sum(1) * 1000; e = cKDTree(X2).query(X)[0]; near = (e < 1.5) & (X[:, 1] < 1515) & (X[:, 2] > -10); d = cKDTree(X[near]).query(X)[0]
    Y = P * 1000; ear = cKDTree(Y[np.any([(Y[:, 0] * np.sign(a[0]) > abs(a[0]) - 4.5) & (np.abs(Y[:, 1] - a[1]) < 30) for a in c["ear_rim"]["at"]], 0)]); (a0, a1), (y0, y1) = o["reach"], np.array(o["top"]) * 1000
    h = st((a1 - d) / (a1 - a0)) * st((y1 - X[:, 1]) / (y1 - y0)) * st((ear.query(X)[0] - o["ear"]) / 5) * st((X[:, 2] / 1000 - o["back"][1]) / (o["back"][0] - o["back"][1])) * (im[r, k, 3] < 140 if im.shape[2] == 4 else 1); on = np.flatnonzero(h > 0); pool = np.flatnonzero((d < a1 + 3 * o["wide"]) & (im[r, k, 3] < 140 if im.shape[2] == 4 else True)); L = S.lin(im[r, k, :3] / 255.)
    def soft(sig, step):
        key = np.unique(np.round(X[pool] / step).astype(int), axis=0, return_inverse=True)[1].ravel(); m = np.bincount(key).astype(float); f = lambda A: np.stack([np.bincount(key, A[:, j]) / m for j in range(3)], 1); p, nn, v = f(X[pool]), f(G[pool]), f(np.log2(np.maximum(L[pool], 1e-4))); q, a = cKDTree(p).query(X[on], k=64, distance_upper_bound=3 * sig, workers=-1); ok = np.isfinite(q); a = np.minimum(a, len(p) - 1); z = np.where(ok, np.exp(-(q / sig) ** 2 / 2), 0) * np.clip((nn[a] * G[on][:, None]).sum(-1), 0, 1); return (v[a] * z[..., None]).sum(1) / np.maximum(z.sum(1), 1e-9)[:, None]
    fine, wide = soft(o["fine"], o["fine"] * .55), soft(o["wide"], o["wide"] * .55); new = np.log2(np.maximum(L[on], 1e-4)) + (wide - fine) * h[on][:, None]; res = im.copy(); res[r[on], k[on], :3] = np.clip(np.round(S.srgb(np.clip(2. ** new, 0, 1)) * 255), 0, 255)
    full = np.zeros((n, n), bool); full[r, k] = True; hit = np.zeros((n, n), bool); hit[r[on], k[on]] = True; far, at = nd.distance_transform_edt(~full, return_indices=True); pad = ~full & (far < 5) & hit[tuple(at)]; res[pad, :3] = res[at[0][pad], at[1][pad], :3]; Image.fromarray(res).save(out)
    a = np.abs(wide - fine)[h[on] > .5] @ np.array([.2126, .7152, .0722]); print("턱선의 줄: 고친 칸 %d, 지운 무늬의 크기(2의 거듭제곱) 가운데값 %.3f, 90%% %.3f, 저장 %s" % (len(on), np.median(a), np.percentile(a, 90), out))


if __name__ == "__main__": main(*sys.argv[1:4])
