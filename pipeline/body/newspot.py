"""newspot.py: 흠을 고치는 동안 새로 생긴 작은 점과 줄만 찾아서 지운다 (제가 정한 방법)

    python3 pipeline/body/newspot.py <설정.json> <모델 폴더> <새 그림 폴더,...> <게임에 있는 판의 그림 폴더,...> <나갈 폴더> [설정의 이름, 기본 new_spot]

새 그림과 게임에 있는 판의 그림에서 저마다 잔무늬(조금 흐린 밝기에서 많이 흐린 밝기를 뺀 것)를 구한다. 새 그림의 잔무늬가 그 곁(near mm)에 본래 있던 잔무늬보다 센 만큼만 새로 생긴 흠으로 보고, 그만큼을 텍스처에서 뺀다. 본래 있던 살결과 주름은 바뀌지 않는다.
설정 new_spot: shots 쓸 그림, band 잔무늬를 구할 때 흐리는 두 폭(mm), y 고칠 높이의 범위(m), near 본래의 잔무늬를 찾는 거리(mm), least 이보다 약한 것은 두는 한도(log2), deep 윤곽에서 떨어질 거리(mm), spread 텍스처에 쓸 때 흐리는 폭([살, 몸] 칸), most 한 번에 바꾸는 한도(log2), ear 텍스처를 건드리지 않을 귀(-1 오른쪽), lobe 그 귀에서도 고칠 자리 [[x, y, z, 반지름], ...](m), rim 머리카락과 맞닿은 목의 가장자리가 안쪽보다 밝으면 안쪽에 맞춰 어둡게 한다: shots, wide 가장자리의 폭(mm), look 견줄 안쪽의 폭(mm), y 높이의 범위(m), reach 머리카락 밑으로 이어 칠할 거리(칸), most 한도(단), doubt 다른 그림에서 가장자리가 아닌 살로 보인 칸을 덜 고치는 무게, flat 머리카락이 물러나 새로 드러난, 본래 그림이 거친 자리 [x, y, z, 반지름(m), 몫, 면(없으면 모든 살, 1 얼굴, 2 목)]: 그 자리의 살을 밝기가 몫째인 색으로 고르게 맞춘다(몫이 1보다 크면 그만큼(mm) 흐린 제 그늘에 맞춘다), dim 둘레보다 밝은 작은 자리를 그 차이의 몫(share)만큼만 어둡게 한다: at [x, y, z, 반지름](m), side 면, shots, wide 둘레로 볼 폭(mm), spread, lift가 참이면 거꾸로 둘레보다 어두운 자리를 밝게, tint 넓은 색 얼룩: 밝기는 두고, 둘레와의 색 차이가 게임에 있는 판에서 달라진 만큼만 되돌린다: at, shots, band 얼룩을 구할 때 흐리는 두 폭(mm), share, spread. 반지름을 얼룩보다 넓게 잡으면 머리카락의 색이 섞여 새 얼룩이 생기므로, 채점표가 짚은 자리에만 쓴다
고친 판을 다시 찍어서 남은 것을 한 번 더 지울 때에는 다른 이름의 설정(new_tone)을 쓴다.
"""
import json, os, shutil, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
import bodyscore as B, closing as K, facelock as FL


def grain(x, use, mm, lo, hi):
    """살 안에서만 흐려서 구한 잔무늬"""
    u = use.astype(np.float32); g = lambda a, w: cv2.GaussianBlur(a.astype(np.float32), (0, 0), max(w * mm, .3)); w1, w2 = (np.maximum(g(u, w), 1e-3) for w in (lo, hi)); return np.stack([g(np.where(use, x[..., i], 0), lo) / w1 - g(np.where(use, x[..., i], 0), hi) / w2 for i in range(3)], -1)


def rim(o, gl, find, new, t):
    """머리카락과 맞닿은 목의 가장자리(rim)에 남은 밝은 선을 지운다. 머리카락 밑의 살은 그늘을 칠한 적이 없어서, 그 경계가 밝은 선으로 비친다"""
    r = o["rim"]; n = t.shape[0]; S, W, V = np.zeros((n, n, 3)), np.zeros((n, n)), np.zeros((n, n))
    for name in r["shots"]:
        a = find(new, name)
        if a is None: continue
        m = K.maps(gl, a); mm = float(m["mm"]); who, y = m["who"], m["at"][..., 1]; d = nd.distance_transform_edt(~nd.binary_dilation(who == 3)) / mm; L = np.log2(B.lin(np.asarray(Image.open(a).convert("RGB")) / 255.) + .002); lum = L.mean(-1); neck = (who == 2) & (m["face"] > .15) & (lum > np.median(lum[(who == 2) & (y > r["y"][0]) & (y < r["y"][1])]) - 1.2); far = neck & (d > r["wide"]) & (d < r["wide"] + r["look"]); s = r["look"] / 2 * mm; w = nd.gaussian_filter(far.astype(float), s); goal = np.stack([nd.gaussian_filter(np.where(far, L[..., i], 0.), s) for i in range(3)], -1) / np.maximum(w, 1e-4)[..., None]; on = neck & (d <= r["wide"]) & (w > .01) & (y > r["y"][0]) & (y < r["y"][1]); D = np.where((L - goal).mean(-1, keepdims=True) > 0, goal - L, 0.); x = np.clip((m["uv"] * n).astype(int), 0, n - 1); k = neck & (d > r["wide"] + 1); np.add.at(V, (x[k][:, 1], x[k][:, 0]), r["doubt"]); np.add.at(S, (x[on][:, 1], x[on][:, 0]), D[on]); np.add.at(W, (x[on][:, 1], x[on][:, 0]), 1.); print("%-5s 머리카락 곁의 밝은 선 %4d칸, 평균 %+.2f단" % (name, (D[on].mean(-1) < -.03).sum(), -D[on].mean() if on.any() else 0))
    q = nd.gaussian_filter(W, 1.5); G = np.stack([nd.gaussian_filter(S[..., i], 1.5) for i in range(3)], -1) / np.maximum(q + nd.gaussian_filter(V, 1.5), 1e-9)[..., None]; G = np.maximum(G, -r["most"]); known = q > .02; far, (i, j) = nd.distance_transform_edt(~known, return_indices=True); G = G[i, j] * np.clip(1.5 - far / r["reach"], 0, 1)[..., None]; G = np.stack([nd.gaussian_filter(G[..., i], 2.) for i in range(3)], -1); k = np.abs(G).max(-1) > .01; t[k, :3] = np.clip(np.round(B.srgb(np.clip(B.lin(t[k][:, :3] / 255.) * 2 ** G[k], 0, 1)) * 255), 0, 255); print("목의 가장자리: 고친 칸 %d, 가장 많이 어두워진 곳 %.2f단" % (k.sum(), G.min()))


def main(cfg, src, new, base, dst, key="new_spot"):
    c = json.load(open(cfg)); o = c[key]; gl = K.model(src); img = {1: "lady-skin.png", 2: "lady-swim-limb.png"}; T = {k: np.asarray(Image.open(os.path.join(src, f))).copy() for k, f in img.items()}; S = {k: (np.zeros(a.shape[:2] + (3,)), np.zeros(a.shape[:2])) for k, a in T.items()}; lum = np.array([.2126, .7152, .0722]); find = lambda fs, n: next((p for f in fs.split(",") for p in [os.path.join(f, "noon-%s.png" % n)] if os.path.exists(p)), None)
    skin = next(p for p in gl.prims if p["name"] == "skin"); P = skin["pos"].astype(float); ear = FL.ears(P, c) & (P[:, 0] * o["ear"] > 0) & ((np.abs(P[:, 0]) > c["jaw_soft"]["out"][0]) | (P[:, 1] > c["jaw_soft"]["out"][1])); n = T[1].shape[0]; ear &= np.all([np.linalg.norm(P - np.array(q[:3]), axis=1) > q[3] for q in o.get("lobe", [])] or [True], axis=0); ears = np.zeros((n, n), np.uint8); cv2.fillPoly(ears, list(np.round(gl.uv["skin"][skin["tri"][ear[skin["tri"]].all(1)]] * n).astype(np.int32)), 1); shut = {1: cv2.dilate(ears, np.ones((7, 7), np.uint8)) > 0, 2: np.zeros(T[2].shape[:2], bool)}
    M = [(np.zeros(T[q["side"]].shape[:2]), np.zeros(T[q["side"]].shape[:2])) for q in o.get("dim", [])]; H = [{k: (np.zeros(a.shape[:2] + (3,)), np.zeros(a.shape[:2])) for k, a in T.items()} for _ in o.get("tint", [])]
    for name in o["shots"]:
        a, b = find(new, name), find(base, name)
        if a is None or b is None: print("없음", name); continue
        m = K.maps(gl, a); mm = float(m["mm"]); who, at, uv, face, z = m["who"], m["at"], m["uv"], m["face"], m["z"]; flesh = (who == 1) | (who == 2); edge = nd.maximum_filter(z, 3) - nd.minimum_filter(z, 3) > .012; use = flesh & ~edge; f = lambda p: np.log2(B.lin(np.asarray(Image.open(p).convert("RGB")) / 255.) + .002).astype(np.float32)
        gn, gb = grain(f(a), use, mm, *o["band"]), grain(f(b), use, mm, *o["band"]); ln, lb = gn @ lum, nd.maximum_filter(np.abs(gb @ lum), 2 * int(round(o["near"] * mm)) + 1); part = np.maximum(1 - (lb + o["least"]) / np.maximum(np.abs(ln), 1e-4), 0); D = np.clip(-gn * part[..., None], -o["most"], o["most"])
        on = use & (at[..., 1] > o["y"][0]) & (at[..., 1] < o["y"][1]) & (face > .2) & (nd.distance_transform_edt(np.pad(use, 1))[1:-1, 1:-1] / mm > o["deep"]); E = np.abs(D[on]).max()
        for q in o.get("flat", []):
            r = np.clip(2 - 2 * np.linalg.norm(at - np.array(q[:3]), axis=-1) / q[3], 0, 1) * (flesh if len(q) < 6 else who == q[5]) * (face > .1); k = r > .5
            if k.sum() < 12: continue
            L = cv2.GaussianBlur(f(a), (0, 0), .6); b_ = L @ lum; w_ = (flesh if len(q) < 6 else who == q[5]).astype(np.float32); t = np.quantile(b_[k], min(q[4], 1)); goal = cv2.GaussianBlur(L * w_[..., None], (0, 0), q[4] * mm) / np.maximum(cv2.GaussianBlur(w_, (0, 0), q[4] * mm), 1e-3)[..., None] if q[4] > 1 else L[k][np.abs(b_[k] - t) <= np.sort(np.abs(b_[k] - t))[k.sum() // 6]].mean(0); D = D * (1 - r[..., None]) + np.clip(goal - L, -1.5, 1.5) * r[..., None]; on = on | (r > .02); print("%-5s 고르게 맞추는 자리 %4d칸, 목표에서 벗어난 정도 %.3f단" % (name, k.sum(), np.abs(b_[k] - t).mean()))
        for i, q in enumerate(o.get("dim", [])):                                          # 여러 각도에서 밝기가 달리 보이는 자리: 적어 둔 그림에서 둘레보다 밝은 만큼의 몫만 어둡게 한다
            if name not in q["shots"]: continue
            r = np.clip(2 - 2 * np.linalg.norm(at - np.array(q["at"][:3]), axis=-1) / q["at"][3], 0, 1) * (who == q["side"]) * (face > .1); k = r > .02; L = cv2.GaussianBlur(f(a) @ lum, (0, 0), .6); w_ = ((who == q["side"]) & (r <= .5)).astype(np.float32); goal = cv2.GaussianBlur(L * w_, (0, 0), q["wide"] * mm) / np.maximum(cv2.GaussianBlur(w_, (0, 0), q["wide"] * mm), 1e-3); s = T[q["side"]].shape[0]; x = np.clip((uv[k] * s).astype(int), 0, s - 1); e = ((np.maximum if q.get("lift") else np.minimum)(goal - L, 0) * r)[k]; np.add.at(M[i][0], (x[:, 1], x[:, 0]), e); np.add.at(M[i][1], (x[:, 1], x[:, 0]), 1.); print("%-5s 둘레보다 %s 자리 %4d칸, 가장 큰 차이 %.2f단" % (name, "어두운" if q.get("lift") else "밝은", k.sum(), np.abs(e).max() if k.any() else 0))
        for i, q in enumerate(o.get("tint", [])):                                         # 넓은 색 얼룩: 밝기는 두고, 둘레와의 색 차이가 게임에 있는 판에서 달라진 만큼만 되돌린다
            if name not in q["shots"]: continue
            r = np.clip(2 - 2 * np.linalg.norm(at - np.array(q["at"][:3]), axis=-1) / q["at"][3], 0, 1) * (face > .15); h = lambda x: x - (x @ lum)[..., None]; A_, B_ = f(a), f(b); w = use & (np.abs((A_ - B_) @ lum) < .6); e = -(grain(h(A_), w, mm, *q["band"]) - grain(h(B_), w, mm, *q["band"])) * r[..., None]; k = w & (r > .02)
            for j in (1, 2): u = k & (who == j); g_ = T[j].shape[0]; x = np.clip((uv[u] * g_).astype(int), 0, g_ - 1); np.add.at(H[i][j][0], (x[:, 1], x[:, 0]), e[u]); np.add.at(H[i][j][1], (x[:, 1], x[:, 0]), 1.)
            print("%-5s 색을 되돌리는 자리 %5d칸, 가장 큰 차이 %.2f단" % (name, k.sum(), np.abs(e[k]).max() if k.any() else 0))
        print("%-5s 새로 생긴 잔무늬 %4d칸, 가장 센 곳 %.3f단" % (name, (part[on] > 0).sum(), E))
        for j in (1, 2):
            k = on & (who == j); s = T[j].shape[0]; x = np.clip((uv[k] * s).astype(int), 0, s - 1); v = face[k] ** 2; np.add.at(S[j][0], (x[:, 1], x[:, 0]), D[k] * v[:, None]); np.add.at(S[j][1], (x[:, 1], x[:, 0]), v)
    os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src):
        if os.path.abspath(src) != os.path.abspath(dst): shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    if "rim" in o: rim(o, gl, find, new, T[2])
    for j, a in T.items():
        v, w = S[j]; r = o["spread"][j - 1]; q = nd.gaussian_filter(w, r); G = np.stack([nd.gaussian_filter(v[..., i], r) for i in range(3)], -1) / np.maximum(q, 1e-9)[..., None] * (q > .01)[..., None]
        for c_, (e, n_) in zip(o.get("dim", []), M):
            if c_["side"] == j: y = nd.gaussian_filter(n_, c_["spread"]); G = G + (c_["share"] * nd.gaussian_filter(e, c_["spread"]) / np.maximum(y, 1e-9) * (y > .01))[..., None]
        for c_, h_ in zip(o.get("tint", []), H): e, n_ = h_[j]; y = nd.gaussian_filter(n_, c_["spread"]); G = G + c_["share"] * np.stack([nd.gaussian_filter(e[..., i], c_["spread"]) for i in range(3)], -1) / np.maximum(y, 1e-9)[..., None] * (y > .01)[..., None]
        k = ~shut[j] & (np.abs(G).max(-1) > .004); a[k, :3] = np.clip(np.round(B.srgb(np.clip(B.lin(a[k][:, :3] / 255.) * 2 ** G[k], 0, 1)) * 255), 0, 255); Image.fromarray(a).save(os.path.join(dst, img[j])); print("%s: 고친 칸 %d, 가장 큰 변화 %.2f단" % (img[j], k.sum(), np.abs(G[k]).max() if k.any() else 0))


if __name__ == "__main__": main(*sys.argv[1:7])
