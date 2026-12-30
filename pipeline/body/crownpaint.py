"""crownpaint.py: 정수리의 머리카락에 묻은 이마의 살색을 지우고, 바로 뒤의 가닥을 이어서 칠한다.

    python3 pipeline/body/crownpaint.py <설정.json> <hair.png> <나갈 hair.png>

땋은 머리 바로 뒤의 정수리는 원본의 어느 그림에도 보이지 않는다. 앞 그림을 투영할 때 이마의 살이 그 자리에 묻어서, 위에서 보면 살빛 조각이 비쳤다.
  1. 고칠 자리(box) 바로 뒤의 가닥을 위아래로 뒤집어 이어 붙인다. 텍스처에서 이 자리의 가닥은 위아래로 흐르므로 방향이 이어진다.
  2. 넓은 명암과 색은 가닥에서 빼고, 고칠 자리의 둘레에서 매끄럽게 이어 온 값을 쓴다.
설정(crown_paint): box [왼, 위, 오른, 아래](화소), feather 경계를 섞는 폭(화소), broad 넓은 명암으로 보는 폭(화소), detail 가닥의 세기.
"""
import json, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd


def fill(A, m, rounds=600):
    """m의 안을 둘레의 값으로 매끄럽게 메운다(큰 칸에서 작은 칸으로 되풀이)."""
    k = 8; h, w = [v // k * k for v in m.shape]; w0 = (~m[:h, :w]).astype(float); d = lambda a: a.reshape(h // k, k, w // k, k).mean((1, 3)); W = d(w0); B = np.stack([d(A[:h, :w, c] * w0) for c in range(3)], -1); ok = W > .5; B = np.where(ok[..., None], B / np.maximum(W, 1e-6)[..., None], 0); i = nd.distance_transform_edt(~ok, return_distances=False, return_indices=True); B = B[tuple(i)]
    for _ in range(rounds): B = np.where(ok[..., None], B, nd.uniform_filter(B, (3, 3, 0), mode="nearest"))
    return np.stack([nd.zoom(B[..., c], k, order=1, mode="nearest", grid_mode=True) for c in range(3)], -1)


def main():
    D = json.load(open(sys.argv[1]))["crown_paint"]; im = Image.open(sys.argv[2]); X = np.asarray(im).astype(float); A = X[..., :3]; x0, y0, x1, y1 = D["box"]; f, b = D["feather"], D["broad"]; H, W = A.shape[:2]
    pad = 3 * b; X0, X1, Y1 = max(x0 - pad, 0), min(x1 + pad, W), y1 + (y1 - y0) + pad; P = A[y0:Y1, X0:X1]; h, w = P.shape[:2]; yy, xx = np.mgrid[:h, :w]
    m = np.clip(np.minimum(np.minimum(xx - (x0 - X0), (x1 - X0) - xx), (y1 - y0) - yy) / f + .5, 0, 1); m = m * m * (3 - 2 * m)
    low = lambda a: nd.gaussian_filter(a, (b, b, 0), mode="nearest"); L = np.log(P + 4); hi = L - low(L)                                   # 가닥
    r = y1 - y0; src = np.where(yy < r, np.minimum(2 * r - yy, h - 1), yy); hi = hi[src, xx]
    q = low(np.where((m > 0)[..., None], fill(L, m > 0)[:h, :w] if h % 8 == 0 and w % 8 == 0 else np.pad(fill(L, m > 0), ((0, h - h // 8 * 8), (0, w - w // 8 * 8), (0, 0)), mode="edge"), L))
    N = np.exp(q + D.get("detail", 1.0) * hi) - 4; P2 = P * (1 - m[..., None]) + N * m[..., None]; X[y0:Y1, X0:X1, :3] = np.clip(P2, 0, 255)
    Image.fromarray(X.round().astype(np.uint8), im.mode).save(sys.argv[3]); print("고친 화소 %d개" % (m > .5).sum())


if __name__ == "__main__": main()
