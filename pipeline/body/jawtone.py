"""jawtone.py: 턱선에서 얼굴 메시와 목(몸 메시)의 살빛을 이어지게 한다. 각도별 명암 지도 두 장(lady-turn-skin.png, lady-swim-turn-neck.png)만 고친다

    python3 pipeline/body/jawtone.py <설정.json> <모델 폴더> <나갈 폴더> [그 설정의 look이 든 json]

두 메시는 텍스처와 명암 지도가 따로라서, 맞닿은 자리에서 살의 밝기가 0.4배에서 3배까지 달랐다. 한낮의 빛에서는 그늘로 보이지만, 난로의 빛이나 낮은 해에서는 턱선과 턱 밑에 층이 진다(사용자, 12-31: "턱 아래 균일하게"). 셰이더(skin.gdshader)가 빛을 받기 전의 살에 곱하는 것(채도, soft, under_tint, fall, 명암 지도)을 각도마다 그대로 셈해서 비를 구하고, 맞닿은 선에서 멀어질수록 옅어지게 두 쪽에 나눠 곱한다
설정 jaw_tone: touch 맞닿았다고 보는 거리(mm), share [옆을 보는 턱선, 아래를 보는 턱 밑]에서 얼굴이 맡는 몫(나머지는 목), face와 neck [다 바꾸는, 원래로 돌아가는] 거리(mm), along 맞닿은 선을 따라 고르게 하는 폭(mm), most 가장 크게 바꾸는 정도(2의 거듭제곱), top과 rear 고치는 가장 높은 곳과 가장 뒤(m)
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "people")]
import common as C, judge as J
import bodypaint as BP
from chinseam import part, st

LUM = np.array([.2126, .7152, .0722])


def flesh(rgb, N, u, yaw, K, neck):
    """셰이더가 빛을 셈하기 전의 살의 색(명암 지도는 빼고). rgb 0~255, N 법선, u 그림의 가로 자리, yaw 카메라의 각도"""
    c = np.where(rgb / 255 <= .04045, rgb / 255 / 12.92, ((rgb / 255 + .055) / 1.055) ** 2.4); l = c @ LUM; a, b = K["satur_at"]; v = K["satur_dark"] + (K["satur"] - K["satur_dark"]) * st((l - a) / (b - a)); c = (l[:, None] + (c - l[:, None]) * v[:, None]) * np.clip(l / .4, .1, 1)[:, None] ** -K["soft"]
    j = lambda e, w: st((u - e) / w)[:, None]; c = c * (1 + (np.array(K["under_tint"]) - 1) * np.clip(-N[:, 1], 0, 1)[:, None] * (1 if neck else j(K["under_from"], .02))); y = np.radians(yaw); x = N @ np.array([np.cos(y), 0, -np.sin(y)]); f = K["fall_neck"]
    return np.maximum(c, 1e-5) * 2. ** (-K["fall"][0] * np.array(K["fall_tint"]) * np.maximum(K["fall"][1] - x, 0)[:, None] * (f[1] if neck else 1 + (f[1] - 1) * j(f[0], .05)))


def main(cfg, src, dst, day="pipeline/results/lady/lady-day.json"):
    o = C.config(cfg)["jaw_tone"]; K = json.load(open(day))["look"]; k2 = [K["turn_at"][2], K.get("neck_turn", 1.)]; yaws = [-K["turn_at"][1], -K["turn_at"][0], 0, K["turn_at"][0], K["turn_at"][1]]; gl = J.Glb(src + "/lady-swim.glb"); S = []
    for i, (name, tex, turn) in enumerate((("skin", "lady-skin.png", "lady-turn-skin.png"), ("limb", "lady-swim-limb.png", "lady-swim-turn-neck.png"))):
        q, s, T = part(gl, name); P, N, U = (s[a].astype(float) for a in ("POSITION", "NORMAL", "TEXCOORD_0")); T = T[(P[T][:, :, 1].max(1) > 1.36) & (P[T][:, :, 1].min(1) < o["top"] + .03) & (np.abs(P[T][:, :, 0]).max(1) < .10)]; n = 5; a, b = np.meshgrid(np.arange(n + 1), np.arange(n + 1)); m = a + b <= n; w = np.stack([a[m] + 1 / 3, b[m] + 1 / 3, n - a[m] - b[m] + 1 / 3], 1) / (n + 1); f = lambda A: np.einsum("wk,tkc->twc", w, A[T]).reshape(-1, A.shape[1])
        X, G, u = f(P) * 1000, f(N), f(U); G /= np.linalg.norm(G, axis=1, keepdims=True) + 1e-9; A = np.asarray(Image.open(src + "/" + tex)); im = np.asarray(Image.open(src + "/" + turn)); w_ = im.shape[1]; L = im.reshape(im.shape[0] // w_, w_, w_, -1)[..., :3].astype(float); at = lambda I: I[np.clip((u[:, 1] * I.shape[0]).astype(int), 0, I.shape[0] - 1), np.clip((u[:, 0] * I.shape[1]).astype(int), 0, I.shape[1] - 1)].astype(float); t = at(A)
        E = np.stack([np.log2(flesh(t[:, :3], G, u[:, 0], y, K, i == 1)) + (at(L[k]) - 128) / 127 * k2[i] for k, y in enumerate(yaws)], 1); ok = (t[:, 3] < 140) if i == 0 and A.shape[2] == 4 else np.ones(len(X), bool); S.append(dict(X=X[ok], G=G[ok], E=E[ok], P=P, U=U, T=T, L=L, im=im, turn=turn))
    F, B = S; tF, tB = cKDTree(F["X"]), cKDTree(B["X"]); d, i = tB.query(F["X"]); F["deep"] = ((F["X"] - B["X"][i]) * B["G"][i]).sum(1); e, j = tF.query(B["X"]); B["deep"] = ((B["X"] - F["X"][j]) * F["G"][j]).sum(1); z = F["X"]; near = (d < o["touch"]) & (z[:, 1] < o["top"] * 1000) & (z[:, 2] > o["rear"] * 1000); near &= (F["G"] * B["G"][i]).sum(1) > .3
    q = np.unique(np.round(z[near] / 2.5), axis=0, return_index=True)[1]; Q, down = z[near][q], np.clip(-B["G"][i][near][q][:, 1], 0, 1); R = []
    for s in (F, B):                                                                             # 맞닿은 자리마다, 겉으로 드러난 살만 모아 평균한다
        ok = np.flatnonzero((s["deep"] > -1) & (np.abs(s["X"][:, 1] - 1470) < 90)); g, a = cKDTree(s["X"][ok]).query(Q, k=400, distance_upper_bound=9); a = np.minimum(a, len(ok) - 1); w = np.where(np.isfinite(g), np.exp(-(g / 3.5) ** 2 / 2), 0); R.append(((s["E"][ok][a] * w[..., None, None]).sum(1) / np.maximum(w.sum(1), 1e-9)[:, None, None], w.sum(1)))
    good = (R[0][1] > 3) & (R[1][1] > 3); Q, down = Q[good], down[good]; D = np.clip(R[0][0] - R[1][0], -o["most"] * 2, o["most"] * 2)[good]; tree = cKDTree(Q); print("맞닿은 자리 %d곳, 밝기의 차이(2의 거듭제곱) 각도마다 가운데값 %s, 크기의 90%% %s" % (len(Q), np.median(D[..., 1], 0).round(2), np.percentile(np.abs(D[..., 1]), 90, axis=0).round(2)))
    os.makedirs(dst, exist_ok=True)
    for i, s in enumerate(S):
        n = s["L"].shape[1]; (r, c), t, w = BP.texels(s["U"], s["T"], n); X = (s["P"][s["T"][t]] * w[..., None]).sum(1) * 1000; lo, hi = o["face" if i == 0 else "neck"]; g, a = tree.query(X, k=60); h = st((hi - g[:, 0]) / (hi - lo)); m = h > 0; g, a, h = g[m], a[m], h[m]; v = np.exp(-(g ** 2 - g[:, :1] ** 2) / o["along"] ** 2 / 2); v /= v.sum(1, keepdims=True); share = o["share"][0] + (o["share"][1] - o["share"][0]) * st((v * down[a]).sum(1) / .6); mine = share if i == 0 else share - 1; add = -(D[a] * v[..., None, None]).sum(1) * (mine * h)[:, None, None]; add = np.clip(add, -o["most"], o["most"])
        new = s["im"].copy().reshape(-1, n, n, s["im"].shape[2] if s["im"].ndim == 3 else 1); put = np.zeros((n, n), bool); put[r[m], c[m]] = True; every = np.zeros((n, n), bool); (r0, c0), _, _ = BP.texels(s["U"], part(gl, "skin" if i == 0 else "limb")[2], n); every[r0, c0] = True; g_ = nd.distance_transform_edt(~every, return_indices=True); pad = ~every & (g_[0] < 5) & put[tuple(g_[1])]
        for k in range(len(yaws)): L = s["L"][k].copy(); L[r[m], c[m]] += add[:, k] * 127 / k2[i]; L[pad] = L[g_[1][0][pad], g_[1][1][pad]]; new[k][..., :3] = np.clip(np.round(L), 0, 255)
        Image.fromarray(new.reshape(s["im"].shape).astype(np.uint8)).save(dst + "/" + s["turn"]); print(s["turn"], "고친 화소 %d, 바꾼 크기 90%% %.2f, 가장 크게 %.2f" % (m.sum(), np.percentile(np.abs(add), 90), np.abs(add).max()))


if __name__ == "__main__": main(*sys.argv[1:5])
