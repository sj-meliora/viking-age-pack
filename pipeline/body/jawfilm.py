"""jawfilm.py: 턱과 목이 만나는 선의 양쪽에 남은 색의 계단을, 게임에서 찍은 여러 각도의 그림으로 재서 목의 텍스처에서 지운다 (사용자, 01-01: "귀밑에서 턱으로 이어지는 라인 확인해줘. 왼쪽도")

    python3 pipeline/body/jawfilm.py <설정.json> <모델 폴더> <그림 폴더,그림 폴더,...> <나갈 폴더>

선을 따라 촘촘히 놓은 점마다, 얼굴 쪽과 목 쪽에서 선으로 다가가는 색을 각각 직선으로 이어서 선 위의 두 색을 구하고, 그 차이를 계단으로 본다. 여러 각도에서 잰 계단을 평균 내서 목의 텍스처에만 곱하고, 선에서 멀어질수록 줄인다. 얼굴의 텍스처는 바꾸지 않는다. 각도마다 다른 계단은 fallmeld.py가 맡는다.
설정 jaw_film: shots 쓸 그림(카메라 이름), bands [선에서 얼굴과 목의 색을 읽는 거리 [가까운 띠], [먼 띠]](mm), along 선을 따라 평균을 내는 폭(mm), reach 목에서 되돌리는 거리 [다, 그만](mm), most 한 번에 바꾸는 한도(log2), box 선을 쓸 높이와 앞뒤의 범위(m). 값은 Claude가 정했다
"""
import json, os, shutil, sys
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree
import bodyscore as B, closing as K, jawlines as JL
from sideeye import step, texels


def main(cfg, src, folders, dst):
    c = json.load(open(cfg)); o = c["jaw_film"]; gl = K.model(src); S = JL.seam(gl); b = o["box"]; S = S[(S[:, 1] > b[0][0]) & (S[:, 1] < b[0][1]) & (S[:, 2] > b[1][0]) & (S[:, 2] < b[1][1])]; S = np.unique(np.round(S / .001).astype(int), axis=0) * .001; tree = cKDTree(S); near = tree.query_ball_point(S, 3 * o["along"] / 1000); num, den, seen = np.zeros((len(S), 3)), np.zeros(len(S)), []
    for name in o["shots"]:
        png = next((p for f in folders.split(",") for p in [os.path.join(f, "noon-%s.png" % name)] if os.path.exists(p)), None)
        if png is None: print("없음", name); continue
        m = K.maps(gl, png); L = np.log2(B.lin(np.asarray(Image.open(png).convert("RGB")) / 255.) + .002); who, at = m["who"], m["at"]; ok = ((who == 1) | (who == 2)) & (m["face"] > .3) & (at[..., 1] > b[0][0] - .02) & (at[..., 1] < b[0][1] + .01); P, X, W_ = at[ok], L[ok], who[ok]; d, i = tree.query(P, distance_upper_bound=.006); k = np.isfinite(d); d, i, X, W_ = d[k] * 1000, i[k], X[k], W_[k]; n = len(S); V_ = {}
        for w in (1, 2):
            for q, (p, h) in enumerate(o["bands"]): z = (W_ == w) & (d > p) & (d < h); V_[w, q] = (np.stack([np.bincount(i[z], X[z][:, e], n) for e in range(3)], 1), np.bincount(i[z], minlength=n).astype(float), np.bincount(i[z], d[z], n))
        g = lambda v: np.array([(v[a] * np.exp(-.5 * ((S[a] - S[j]) ** 2).sum(1) / (o["along"] / 1000) ** 2)[(...,) + (None,) * (v.ndim - 1)]).sum(0) for j, a in enumerate(near)]); A = {k_: tuple(g(v) for v in t) for k_, t in V_.items()}; few = np.min([t[1] for t in A.values()], 0); good = few > 12; edge = {}
        for w in (1, 2): (a0, c0, d0), (a1, c1, d1) = A[w, 0], A[w, 1]; v0, v1, x0, x1 = a0 / np.maximum(c0, 1e-6)[:, None], a1 / np.maximum(c1, 1e-6)[:, None], d0 / np.maximum(c0, 1e-6), d1 / np.maximum(c1, 1e-6); edge[w] = v0 - (v1 - v0) * (x0 / np.maximum(x1 - x0, .3))[:, None]
        D = edge[1] - edge[2]; w = np.minimum(few, 60) * good; num += np.where(good[:, None], D, 0) * w[:, None]; den += w; y = D[good] @ [.2126, .7152, .0722]; print("%-5s 잰 점 %4d/%d, 계단(단) 평균 %+.3f, 크기 %.3f" % (name, good.sum(), n, y.mean() if len(y) else 0, np.abs(y).mean() if len(y) else 0)); seen.append((good, D))
    have = den > 0; D = np.where(have[:, None], num / np.maximum(den, 1e-6)[:, None], 0); rest = [np.abs((a[g_] - D[g_]) @ [.2126, .7152, .0722]).mean() for g_, a in seen if g_.any()]; print("함께 쓰는 계단 크기 %.3f단, 되돌린 뒤에 남는 크기 %.3f단" % (np.abs(D[have] @ [.2126, .7152, .0722]).mean(), np.mean(rest))); D = np.clip(D, -o["most"], o["most"]); S, D = S[have], D[have]; tree = cKDTree(S)
    p = next(p for p in gl.prims if p["name"] == "limb"); U = gl.uv["limb"]; P = p["pos"].astype(float); T = p["tri"]; img = np.asarray(Image.open(os.path.join(src, "lady-swim-limb.png"))).copy(); n = img.shape[0]; T = T[tree.query(P[T].mean(1))[0] < .03]; X = texels(P, P, U, T, n); pos = X[:, 2:5]; d, i = tree.query(pos, k=12); w = np.exp(-d / .002) + 1e-9; C_ = (D[i] * w[..., None]).sum(1) / w.sum(1)[:, None]; C_ *= (1 - step(o["reach"][0], o["reach"][1], d[:, 0] * 1000))[:, None]; sumv, sumw = np.zeros((n, n, 3)), np.zeros((n, n)); x, y = X[:, 0].astype(int) % n, X[:, 1].astype(int) % n; np.add.at(sumv, (y, x), C_); np.add.at(sumw, (y, x), 1); q = gaussian_filter(sumw, 1.); G = np.stack([gaussian_filter(sumv[..., e], 1.) for e in range(3)], -1) / np.maximum(q, 1e-6)[..., None]; k = q > .02; a = B.lin(img[k][:, :3] / 255.); img[k, :3] = np.clip(np.round(B.srgb(np.clip(a * 2 ** G[k], 0, 1)) * 255), 0, 255); os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src):
        if os.path.abspath(src) != os.path.abspath(dst): shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    Image.fromarray(img).save(os.path.join(dst, "lady-swim-limb.png")); print("고친 칸 %d, 밝기의 변화 크기 평균 %.3f단, 가장 큰 곳 %.2f단" % (k.sum(), np.abs(G[k]).mean(), np.abs(G[k]).max()))


if __name__ == "__main__": main(*sys.argv[1:5])
