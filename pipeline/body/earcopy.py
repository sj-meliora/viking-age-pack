"""earcopy.py: 번져 있는 오른쪽 귀의 그림을, 또렷한 왼쪽 귀의 그림을 뒤집은 것으로 바꾼다.

    python3 pipeline/body/earcopy.py <설정.json> <살 텍스처.png> <나갈 png> [<살의 빛 지도.png> <나갈 빛 지도.png>]

두 귀의 메시는 이미 거울처럼 같고(head.py의 ear_twin), 살 텍스처의 자리도 위아래가 거울처럼 같다. 그래서 그림을 위아래로 뒤집으면 귀의 굴곡과 그림의 그늘이 그대로 맞는다.
오른쪽 귀의 그림은 접힌 옛 메시에 투영한 것이라서 귓바퀴와 귓구멍의 그늘이 번져 있었다.
- 각도별 빛 지도(lady-turn-skin.png)의 귀 자리도 함께 옮긴다. 오른쪽에서 본 층은 왼쪽에서 본 층을 뒤집어 쓴다. 옛 지도는 번진 그림을 메우느라 굴곡마다 밝기가 달라서, 그대로 두면 새 그림이 희게 뜬다.
  귀 전체의 넓은 밝기와 색(wide)은 (그림 × 빛 지도)가 옛 값과 같게 둔다. 그래서 정면에서 빛을 등진 오른쪽 귀의 어둠(eartone.py)도 남는다.
- 넓은 색과 밝기는 오른쪽 귀의 둘레에 맞춘다: 가장자리에서 잰 두 그림의 차이를 안쪽으로 매끄럽게 이어서 더한다.
설정(ear_copy): uv [x, y](오른쪽 귀의 가운데, 텍스처의 화소), r [온전히 바꾸는 거리, 옮김이 사라지는 거리], ring 둘레의 색을 재는 띠의 폭, broad 둘레의 차이를 고르게 하는 폭, wide 넓은 밝기로 보는 폭(모두 텍스처의 화소). 값은 Claude가 정했다(12-31).
"""
import json, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd


def keep(old, rgb, out):
    """옛 텍스처의 투명도 칸(살의 윤기)을 지켜서 저장한다"""
    a = Image.open(old); im = Image.fromarray(rgb)
    if a.mode == "RGBA": im.putalpha(a.getchannel("A"))
    im.save(out)


def main():
    D = json.load(open(sys.argv[1]))["ear_copy"]; A = np.asarray(Image.open(sys.argv[2]).convert("RGB")).astype(float); N = A.shape[0]; (cx, cy), (r0, r1) = D["uv"], D["r"]; p = r1 + 3 * D["broad"]
    x0, x1, y0, y1 = max(cx - p, 0), min(cx + p, A.shape[1]), max(cy - p, 0), min(cy + p, N); L = np.log(A + 4); R = L[y0:y1, x0:x1]; T = L[::-1][y0:y1, x0:x1]; yy, xx = np.mgrid[y0:y1, x0:x1]; d = np.hypot(xx - cx, yy - cy)
    k = np.clip((r1 - d) / (r1 - r0), 0, 1); k = (k * k * (3 - 2 * k))[..., None]; ring = (d > r1 - D["ring"]) & (d < r1 + D["ring"]); G = lambda a, s: nd.gaussian_filter(a, (s, s, 0) if a.ndim == 3 else s, mode="nearest")
    w = ring & (np.abs(R - T).max(2) < D.get("same", .5)); q = G((R - T) * w[..., None], D["broad"]) / np.maximum(G(w.astype(float), D["broad"]), 1e-6)[..., None]                                              # 둘레의 차이를 안으로 잇는다
    m = np.exp(q).mean((0, 1)); out = R * (1 - k) + (T + q) * k; B = A.copy(); B[y0:y1, x0:x1] = np.where(k > 0, np.exp(out) - 4, A[y0:y1, x0:x1]); keep(sys.argv[2], np.clip(B + .5, 0, 255).astype(np.uint8), sys.argv[3])
    print("오른쪽 귀의 그림을 왼쪽에서 옮김: 둘레의 색 차이 %s, 저장 %s" % (np.round(m, 2), sys.argv[3]))
    if len(sys.argv) < 6: return
    M = np.asarray(Image.open(sys.argv[4]).convert("RGB")).astype(float); n = M.shape[1]; q = N // n; m = len(M) // n; V = (M.reshape(m, n, n, 3) - 128) / 127 * 2; yy, xx = np.mgrid[:n, :n]; d = np.hypot(xx - cx / q, yy - cy / q) * q; k = np.clip((r1 - d) / (r1 - r0), 0, 1); k = (k * k * (3 - 2 * k))[..., None]
    small = lambda a: np.log2(np.maximum((np.where(a / 255 <= .04045, a / 255 / 12.92, ((a / 255 + .055) / 1.055) ** 2.4)).reshape(n, q, n, q, 3).mean((1, 3)), 1e-3)); old, now = small(A), small(np.clip(B, 0, 255)); on = (d < r1).astype(float); wide = lambda a: G(a * on[..., None], D["wide"] / q) / np.maximum(G(on, D["wide"] / q), 1e-4)[..., None]; W = V.copy()
    for i in range(5):
        t = V[4 - i][::-1]; W[i] = V[i] * (1 - k) + (t + wide(old + V[i]) - wide(now + t)) * k
        if i < 3: print("층 %d: 귀의 넓은 밝기 %.2f → %.2f단, 지도의 굴곡 %.2f → %.2f단" % (i, (old + V[i])[d < r0].mean(), (now + W[i])[d < r0].mean(), V[i][d < r0].std(), W[i][d < r0].std()))
    Image.fromarray(np.clip(np.round(W * 127 / 2 + 128), 0, 255).astype(np.uint8).reshape(m * n, n, 3)).save(sys.argv[5])


if __name__ == "__main__": main()
