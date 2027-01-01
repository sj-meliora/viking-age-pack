"""newspot.py: 흠을 고치는 동안 새로 생긴 작은 점과 줄만 찾아서 지운다 (제가 정한 방법)

    python3 pipeline/body/newspot.py <설정.json> <모델 폴더> <새 그림 폴더,...> <게임에 있는 판의 그림 폴더,...> <나갈 폴더>

새 그림과 게임에 있는 판의 그림에서 저마다 잔무늬(조금 흐린 밝기에서 많이 흐린 밝기를 뺀 것)를 구한다. 새 그림의 잔무늬가 그 곁(near mm)에 본래 있던 잔무늬보다 센 만큼만 새로 생긴 흠으로 보고, 그만큼을 텍스처에서 뺀다. 본래 있던 살결과 주름은 바뀌지 않는다.
설정 new_spot: shots 쓸 그림, band 잔무늬를 구할 때 흐리는 두 폭(mm), y 고칠 높이의 범위(m), near 본래의 잔무늬를 찾는 거리(mm), least 이보다 약한 것은 두는 한도(log2), deep 윤곽에서 떨어질 거리(mm), spread 텍스처에 쓸 때 흐리는 폭([살, 몸] 칸), most 한 번에 바꾸는 한도(log2), ear 텍스처를 건드리지 않을 귀(-1 오른쪽)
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


def main(cfg, src, new, base, dst):
    c = json.load(open(cfg)); o = c["new_spot"]; gl = K.model(src); img = {1: "lady-skin.png", 2: "lady-swim-limb.png"}; T = {k: np.asarray(Image.open(os.path.join(src, f))).copy() for k, f in img.items()}; S = {k: (np.zeros(a.shape[:2] + (3,)), np.zeros(a.shape[:2])) for k, a in T.items()}; lum = np.array([.2126, .7152, .0722]); find = lambda fs, n: next((p for f in fs.split(",") for p in [os.path.join(f, "noon-%s.png" % n)] if os.path.exists(p)), None)
    skin = next(p for p in gl.prims if p["name"] == "skin"); P = skin["pos"].astype(float); ear = FL.ears(P, c) & (P[:, 0] * o["ear"] > 0) & ((np.abs(P[:, 0]) > c["jaw_soft"]["out"][0]) | (P[:, 1] > c["jaw_soft"]["out"][1])); n = T[1].shape[0]; ears = np.zeros((n, n), np.uint8); cv2.fillPoly(ears, list(np.round(gl.uv["skin"][skin["tri"][ear[skin["tri"]].all(1)]] * n).astype(np.int32)), 1); shut = {1: cv2.dilate(ears, np.ones((7, 7), np.uint8)) > 0, 2: np.zeros(T[2].shape[:2], bool)}
    for name in o["shots"]:
        a, b = find(new, name), find(base, name)
        if a is None or b is None: print("없음", name); continue
        m = K.maps(gl, a); mm = float(m["mm"]); who, at, uv, face, z = m["who"], m["at"], m["uv"], m["face"], m["z"]; flesh = (who == 1) | (who == 2); edge = nd.maximum_filter(z, 3) - nd.minimum_filter(z, 3) > .012; use = flesh & ~edge; f = lambda p: np.log2(B.lin(np.asarray(Image.open(p).convert("RGB")) / 255.) + .002).astype(np.float32)
        gn, gb = grain(f(a), use, mm, *o["band"]), grain(f(b), use, mm, *o["band"]); ln, lb = gn @ lum, nd.maximum_filter(np.abs(gb @ lum), 2 * int(round(o["near"] * mm)) + 1); part = np.maximum(1 - (lb + o["least"]) / np.maximum(np.abs(ln), 1e-4), 0); on = use & (at[..., 1] > o["y"][0]) & (at[..., 1] < o["y"][1]) & (face > .2) & (nd.distance_transform_edt(np.pad(use, 1))[1:-1, 1:-1] / mm > o["deep"]); D = np.clip(-gn * part[..., None], -o["most"], o["most"]); print("%-5s 새로 생긴 잔무늬 %4d칸, 가장 센 곳 %.3f단" % (name, (part[on] > 0).sum(), np.abs(D[on]).max()))
        for j in (1, 2):
            k = on & (who == j); s = T[j].shape[0]; x = np.clip((uv[k] * s).astype(int), 0, s - 1); v = face[k] ** 2; np.add.at(S[j][0], (x[:, 1], x[:, 0]), D[k] * v[:, None]); np.add.at(S[j][1], (x[:, 1], x[:, 0]), v)
    os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src):
        if os.path.abspath(src) != os.path.abspath(dst): shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    for j, a in T.items():
        v, w = S[j]; r = o["spread"][j - 1]; q = nd.gaussian_filter(w, r); G = np.stack([nd.gaussian_filter(v[..., i], r) for i in range(3)], -1) / np.maximum(q, 1e-9)[..., None]; k = (q > .01) & ~shut[j] & (np.abs(G).max(-1) > .004); a[k, :3] = np.clip(np.round(B.srgb(np.clip(B.lin(a[k][:, :3] / 255.) * 2 ** G[k], 0, 1)) * 255), 0, 255); Image.fromarray(a).save(os.path.join(dst, img[j])); print("%s: 고친 칸 %d, 가장 큰 변화 %.2f단" % (img[j], k.sum(), np.abs(G[k]).max() if k.any() else 0))


if __name__ == "__main__": main(*sys.argv[1:6])
