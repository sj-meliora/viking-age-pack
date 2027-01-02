"""napeplain.py: 목덜미의 살에서 폭 1~4 mm의 줄과 얼룩만 편다 (Claude가 정한 방법)

    python3 pipeline/body/napeplain.py <설정.json> <모델 폴더> <나갈 폴더> [설정의 이름=nape_plain]

머리카락 곁의 목덜미에는 앞선 손질들의 가장자리가 겹친 가는 물결 줄이 남아 있었다(사용자, 01-02: "오른쪽 목덜미 약간의 빛번짐"). 그 자리의 텍스처를 높이와 앞뒤로 펴서,
넓은 명암(wide mm보다 넓은 것)과 살결(fine mm보다 가는 것)은 그대로 두고 그 사이 크기의 무늬만 뺀다. 그래서 목의 밝기와 색, 살결은 바뀌지 않는다.
각도마다 다른 빛을 담은 그림(lady-swim-turn-neck.png)에도 같은 자리에 밝은 조각이 있어서, 먼저 그것을 편다(turn). 빛번짐의 가장 큰 까닭이 이것이었다. 머리카락에 가려 원본에서 읽지 못한 자리라서,
바로 앞에서 읽은 값(ref)을 같은 높이로 뒤까지 잇는다. 살결의 줄을 펴는 것은 그다음이다.
설정: turn {high, ref [시작, 끝], deep [다 먹는 깊이, 끝]}(없으면 건너뛴다), side(1 왼쪽, -1 오른쪽), high [시작, 다 먹는 높이, 다 먹는 끝, 끝](m), deep [다 먹는 깊이, 끝](m, 앞으로), wide, fine(mm), share 빼는 몫
"""
import json, os, shutil, sys
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
import bodyscore as B, closing as K
from bodypaint import texels
from sideeye import step


def turn(o, gl, src, dst):
    """각도별 빛의 그림에서 머리카락 곁의 조각을 바로 앞의 값으로 잇는다"""
    from scipy.ndimage import distance_transform_edt
    q = o["turn"]; f = "lady-swim-turn-neck.png"; im = np.asarray(Image.open(os.path.join(src, f))).astype(float).copy(); n = im.shape[1]; h, e, r = q["high"], q["deep"], q["ref"]; p = next(p for p in gl.prims if p["name"] == "limb"); P, T = p["pos"].astype(float), p["tri"]; b = P[T]; T = T[((b[..., 0] * o["side"]).min(1) > .01) & (b[..., 1].max(1) > h[0] - .02) & (b[..., 1].min(1) < h[3] + .02) & (b[..., 2].max(1) > q["back"]) & (b[..., 2].min(1) < r[1] + .02) & (np.abs(b[..., 0]).max(1) < .1)]
    (i, j), k, w = texels(gl.uv["limb"], T, n); at = np.einsum("nk,nkc->nc", w, P[T[k]]); own = np.zeros((n, n), bool); (a, c), _, _ = texels(gl.uv["limb"], p["tri"], n); own[a, c] = True; ys = np.arange(h[0] - .02, h[3] + .02, .001); m = ((step(h[0], h[1], at[:, 1]) * (1 - step(h[2], h[3], at[:, 1]))) * (1 - step(e[0], e[1], at[:, 2])))[:, None]; near = (at[:, 2] > r[0]) & (at[:, 2] < r[1]); G = np.exp(-.5 * ((ys[:, None] - at[near, 1][None]) / q.get("even", .006)) ** 2); G /= np.maximum(G.sum(1, keepdims=True), 1e-9)
    for l in range(im.shape[0] // n):
        L = im[l * n:(l + 1) * n]; line = G @ L[i[near], j[near]]; new = np.stack([np.interp(at[:, 1], ys, line[:, t]) for t in range(3)], 1); d = np.abs(new - L[i, j])[m[:, 0] > .5]; L[i, j] = L[i, j] * (1 - m) + new * m; M = np.zeros((n, n), bool); M[i, j] = True; dist, idx = distance_transform_edt(~M, return_indices=True); edge = (dist > 0) & (dist < 4) & ~own; L[edge] = L[idx[0][edge], idx[1][edge]]; print("  빛의 층 %d: 바꾼 크기 가운데값 %.0f, 가장 큰 곳 %.0f (255 가운데)" % (l, np.median(d), d.max()))
    Image.fromarray(im.round().clip(0, 255).astype(np.uint8)).save(os.path.join(dst, f))


def main(cfg, src, dst, key="nape_plain"):
    o = json.load(open(cfg))[key]; gl = K.model(src); os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src):
        if os.path.abspath(src) != os.path.abspath(dst) and os.path.isfile(os.path.join(src, f)): shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    if "turn" in o: turn(o, gl, src, dst)
    if "wide" not in o: return
    h, e = o["high"], o["deep"]; p = next(p for p in gl.prims if p["name"] == "limb"); P, T = p["pos"].astype(float), p["tri"]; b = P[T]; T = T[((b[..., 0] * o["side"]).min(1) > .01) & (b[..., 1].max(1) > h[0] - .02) & (b[..., 1].min(1) < h[3] + .02) & (b[..., 2].max(1) > o["back"] - .01) & (b[..., 2].min(1) < e[1] + .02) & (np.abs(b[..., 0]).max(1) < .1)]
    img = np.asarray(Image.open(os.path.join(src, "lady-swim-limb.png"))).copy(); n = img.shape[0]; (r, c), k, w = texels(gl.uv["limb"], T, n); at = np.einsum("nk,nkc->nc", w, P[T[k]]); X = np.log2(B.lin(img[r, c, :3] / 255.) + .002)
    s = .0005; y0, z0 = h[0] - .02, o["back"] - .01; ny, nz = int((h[3] + .02 - y0) / s) + 1, int((e[1] + .02 - z0) / s) + 1; i, j = (at[:, 1] - y0) / s, (at[:, 2] - z0) / s; q = (i >= 0) & (i < ny) & (j >= 0) & (j < nz); S, W = np.zeros((ny, nz, 3)), np.zeros((ny, nz)); np.add.at(S, (i[q].astype(int), j[q].astype(int)), X[q]); np.add.at(W, (i[q].astype(int), j[q].astype(int)), 1)
    good = W * (np.arange(nz)[None] * s + z0 > o["back"]); S *= (good > 0)[..., None]; low = lambda g: np.stack([gaussian_filter(S[..., m], g) for m in range(3)], -1) / np.maximum(gaussian_filter(good, g), 1e-6)[..., None]; D = low(o["wide"] / 1000 / s) - low(o["fine"] / 1000 / s)
    d = np.stack([map_coordinates(D[..., m], [i[q] - .5, j[q] - .5], order=1, mode="nearest") for m in range(3)], -1); m = (step(h[0], h[1], at[q, 1]) * (1 - step(h[2], h[3], at[q, 1])) * step(o["back"], o["back"] + .002, at[q, 2]) * (1 - step(e[0], e[1], at[q, 2])) * o.get("share", 1))[:, None]; new = np.clip(2 ** (X[q] + d * m) - .002, 0, 1)
    img[r[q], c[q], :3] = np.clip(np.round(B.srgb(new) * 255), 0, 255)
    Image.fromarray(img).save(os.path.join(dst, "lady-swim-limb.png")); z = m[:, 0] > .5; print("줄을 편 화소 %d, 뺀 무늬의 크기 %.3f단(가운데값), 가장 큰 곳 %.2f단" % (z.sum(), np.median(np.abs(d[z]).max(1)), np.abs(d[z]).max()))


if __name__ == "__main__": main(*sys.argv[1:5])
