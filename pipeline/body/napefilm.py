"""napefilm.py: 오른쪽 귀 밑의 뒷목에 남은 어두운 얼룩과 세로 경계를, 같은 높이의 앞쪽 살빛에 맞춰 지운다 (사용자, 01-01: "오른쪽 얼굴에서는 뒷목이랑 귀밑에서 턱으로 이어지는 라인 확인해줘")

    python3 pipeline/body/napefilm.py <설정.json> <모델 폴더> <그림 폴더,그림 폴더,...> <나갈 폴더> [설정의 이름=nape_film]

jawmeld.py가 누런 자국을 둘레의 살로 메웠지만, 메운 자리가 귀 밑의 그늘에서 이어져서 어둡고, 앞쪽의 살과 만나는 곳이 세로줄로 보였다. 원본의 도는 영상에서는 이 자리가 앞쪽의 목과 거의 같은 밝기다.
게임에서 찍은 여러 각도의 그림을 뒷목의 자리(높이와 앞뒤)에 모아 평균을 내고, 높이마다 앞쪽의 살빛을 목표로 삼는다. 머리카락 쪽으로는 아주 옅게 어두워지게 둔다. 고운 살결은 남기고, 목의 텍스처만 바꾼다.
설정 nape_film: shots 쓸 그림, side 쪽(-1이면 오른쪽), high [아래, 아래에서 다 쓰는 높이, 위에서 다 쓰는 높이, 위](m), deep [앞뒤로 다 쓰는 자리, 그만두는 자리](m), ref 목표로 삼을 앞쪽의 앞뒤 범위(m), shade [머리카락 쪽의 그늘(단), 시작하는 자리(m), 끝나는 자리(m)], tone 그늘이 빨강, 초록, 파랑에 드는 몫(살의 그늘은 붉은 기가 남는다), fine 남길 살결의 폭(mm), hair 머리카락에서 이만큼(mm) 안은 재지 않는다(머리카락의 그늘과 섞인 화소라서, 재면 가장자리가 밝아진다), most 한도(단), scenes {장면: 몫}을 적으면 여러 빛에서 잰 값을 그 몫으로 섞는다(없으면 여름 한낮만). 값은 Claude가 정했다
여름 한낮만 보고 맞추면 해가 머리카락에 가린 만큼 살을 밝게 칠하게 되어, 해가 들지 않는 겨울에는 그 자리가 옅은 띠로 떴다(사용자, 01-02: "오른쪽 목덜미 약간의 빛번짐"). 그래서 nape_glow는 겨울의 빛을 함께 본다
"""
import json, os, shutil, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.ndimage import gaussian_filter
import bodyscore as B, closing as K
from sideeye import step, texels


def main(cfg, src, folders, dst, key="nape_film"):
    o = json.load(open(cfg))[key]; gl = K.model(src); h, e, r = o["high"], o["deep"], o["ref"]; y0, z0, c_ = h[0] - .02, -.035, .001; ny, nz = int((h[3] + .02 - y0) / c_), int((max(r) + .01 - z0) / c_)
    def want(scene):
        S, W = np.zeros((ny, nz, 3)), np.zeros((ny, nz))
        for name in o["shots"]:
            png = next((p for f in folders.split(",") for p in [os.path.join(f, "%s-%s.png" % (scene, name))] if os.path.exists(p)), None)
            if png is None: print("없음", name); continue
            m = K.maps(gl, png); who, at, z = m["who"], m["at"], m["z"]; flesh = ((who == 1) | (who == 2)) & ~(nd.maximum_filter(z, 5) - nd.minimum_filter(z, 5) > .006); ok = nd.binary_erosion(flesh, iterations=2) & (nd.distance_transform_edt(who != 3) > o.get("hair", 0) * float(m["mm"])) & (who == 2) & (at[..., 0] * o["side"] > 0) & (m["face"] > .2); P, X = at[ok], np.log2(B.lin(np.asarray(Image.open(png).convert("RGB")) / 255.)[ok] + .002); i, j = ((P[:, 1] - y0) / c_).astype(int), ((P[:, 2] - z0) / c_).astype(int); k = (i >= 0) & (i < ny) & (j >= 0) & (j < nz); s, w = np.zeros((ny, nz, 3)), np.zeros((ny, nz)); np.add.at(s, (i[k], j[k]), X[k]); np.add.at(w, (i[k], j[k]), 1); q = w > 0; S[q] += s[q] / w[q][:, None]; W[q] += 1; print("%-5s 본 칸 %d" % (name, q.sum()))
        use = (W > 0).astype(float); M = np.where(use[..., None] > 0, S / np.maximum(W, 1)[..., None], 0); blur = lambda a, s: np.stack([gaussian_filter(a[..., n] * use, s) for n in range(3)], -1) / np.maximum(gaussian_filter(use, s), 1e-6)[..., None]; Y, Z = y0 + (np.arange(ny) + .5) * c_, z0 + (np.arange(nz) + .5) * c_; a = (Z > r[0]) & (Z < r[1]); line = (M[:, a] * use[:, a, None]).sum(1); n_ = use[:, a].sum(1); line = np.stack([gaussian_filter(line[:, n], o.get("even", 6)) for n in range(3)], -1) / np.maximum(gaussian_filter(n_, o.get("even", 6)), 1e-6)[:, None]
        goal = line[:, None] - (o["shade"][0] * step(-o["shade"][1], -o["shade"][2], -Z))[None, :, None] * np.array(o.get("tone", [1, 1, 1])); C = goal - blur(M, o["fine"]); known = gaussian_filter(use, o["fine"]) > .25; u_ = known.astype(float); wide = gaussian_filter(u_, 5); soft = np.stack([gaussian_filter(np.where(known, C[..., n], 0.), 5) for n in range(3)], -1) / np.maximum(wide, 1e-9)[..., None]; C = np.where(known[..., None], C, soft); far = nd.distance_transform_edt(wide < .02, return_indices=True)[1]; C = C[far[0], far[1]]; C = np.stack([gaussian_filter(C[..., n], o["fine"] * .6) for n in range(3)], -1); w = step(h[0], h[1], Y) * (1 - step(h[2], h[3], Y)); C = np.clip(C, -o["most"], o["most"]) * (w[:, None] * (1 - step(e[0], e[1], Z))[None])[..., None]
        t = C[(Y > h[1]) & (Y < h[2])] @ [.2126, .7152, .0722]; print(scene, "밝기를 바꾼 크기: 평균 %+.2f단, 가장 큰 곳 %+.2f단" % (t[known[(Y > h[1]) & (Y < h[2])]].mean(), t.flat[np.abs(t).argmax()]))
        return C
    mix = o.get("scenes", {"noon": 1.0}); C = sum(want(n) * k for n, k in mix.items())
    p = next(p for p in gl.prims if p["name"] == "limb"); U = gl.uv["limb"]; P = p["pos"].astype(float); T = p["tri"]; b = P[T]; T = T[((b[..., 0] * o["side"]).max(1) > 0) & (b[..., 1].max(1) > h[0] - .01) & (b[..., 1].min(1) < h[3] + .01) & (b[..., 2].max(1) > z0) & (b[..., 2].min(1) < e[1] + .01) & (np.abs(b[..., 0]).min(1) < .09)]; img = np.asarray(Image.open(os.path.join(src, "lady-swim-limb.png"))).copy(); n = img.shape[0]; X = texels(P, P, U, T, n); pos = X[:, 2:5]; v = np.stack([nd.map_coordinates(C[..., i], [(pos[:, 1] - y0) / c_ - .5, (pos[:, 2] - z0) / c_ - .5], order=1, mode="nearest") for i in range(3)], -1)
    sv, sw = np.zeros((n, n, 3)), np.zeros((n, n)); x, y = X[:, 0].astype(int) % n, X[:, 1].astype(int) % n; np.add.at(sv, (y, x), v); np.add.at(sw, (y, x), 1); q = gaussian_filter(sw, 1.); G = np.stack([gaussian_filter(sv[..., i], 1.) for i in range(3)], -1) / np.maximum(q, 1e-6)[..., None]; k = q > .02; a = B.lin(img[k][:, :3] / 255.); img[k, :3] = np.clip(np.round(B.srgb(np.clip(a * 2 ** G[k], 0, 1)) * 255), 0, 255); os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src):
        if os.path.abspath(src) != os.path.abspath(dst) and os.path.isfile(os.path.join(src, f)): shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    Image.fromarray(img).save(os.path.join(dst, "lady-swim-limb.png")); print("고친 칸 %d" % (np.abs(G[k]).max(1) > .01).sum())


if __name__ == "__main__": main(*sys.argv[1:6])
