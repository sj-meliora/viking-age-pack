"""bareskin.py: 머리카락을 고치면서 새로 드러난 귀 뒤의 살(얼굴의 텍스처와 목의 텍스처)을, 바로 곁에 있는 목의 밝기와 색에 맞춘다 (Claude가 정한 방법)

    python3 pipeline/body/bareskin.py <설정.json> <모델 폴더> <새 그림 폴더,...> <게임에 있는 판의 모델 폴더> <게임에 있는 판의 그림 폴더,...> <나갈 폴더> [skin]

머리카락에 가려 있던 살에는 그늘을 칠한 적이 없어서, 머리카락이 물러나면 밝은 조각으로 보인다. 같은 각도에서 게임에 있는 판에는 머리카락이 있고 새 판에는 살이 있는 화소만 모은다.
설정 bare_skin: shots 쓸 그림, y 고칠 높이의 범위(m), near 곁의 목을 볼 거리(mm), deep 곁의 목에 견준 밝기(단. 틈 안쪽이라 조금 어둡게), spread 텍스처에 쓸 때 흐리는 폭(칸), most 한 번에 바꾸는 한도(단), 어두워지는 쪽으로만 바꾼다(머리카락과 섞인 어두운 화소를 밝히면 가장자리에 밝은 선이 생긴다), reach 본 칸에서 이만큼(칸) 떨어진 곳까지 같은 값으로 이어 칠한다. 게임에 있는 판에서 이미 보이던 살은 빼고 칠한다.
끝에 skin을 적으면 얼굴의 텍스처만 고친다.
neck 목의 텍스처에, face 얼굴의 텍스처에 따로 쓰는 값: ease 이미 보이던 살 쪽으로 이만큼(칸) 걸쳐 서서히 옅어진다(뚝 끊으면 귀 뒤에 어두운 틈과 조각이 생긴다), spread, most, hue 색이 달라지는 한도(단), doubt 몇 화소만 본 칸을 덜 고치는 정도(몇 화소의 값이 그대로 번져 목에 검붉은 점이 생겼다)
"""
import json, os, shutil, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
import bodyscore as B, closing as K


def main(cfg, src, new, old, base, dst, only=""):
    o = json.load(open(cfg))["bare_skin"]; g1, g0 = K.model(src), K.model(old); F = {1: "lady-skin.png", 2: "lady-swim-limb.png"}; T = {w: np.asarray(Image.open(os.path.join(src, f))).copy() for w, f in F.items()}; S, W, shown = ({w: np.zeros(t.shape[:2] + e, d) for w, t in T.items()} for e, d in (((3,), float), ((), float), ((), bool))); find = lambda fs, x: next((p for f in fs.split(",") for p in [os.path.join(f, "noon-%s.png" % x)] if os.path.exists(p)), None)
    for name in o["shots"]:
        a, b = find(new, name), find(base, name)
        if a is None or b is None: print("없음", name); continue
        m, m0 = K.maps(g1, a), K.maps(g0, b); mm = float(m["mm"]); y = m["at"][..., 1]; L = np.log2(B.lin(np.asarray(Image.open(a).convert("RGB")) / 255.) + .002); neck = (m["who"] == 2) & (m0["who"] == 2) & (y > o["y"][0] - .04) & (nd.distance_transform_edt(m["who"] != 3) > o["hair"] * mm); s = o["near"] * mm; w_ = nd.gaussian_filter(neck.astype(float), s); goal = np.stack([nd.gaussian_filter(np.where(neck, L[..., i], 0.), s) for i in range(3)], -1) / np.maximum(w_, 1e-4)[..., None]
        for w, t in T.items():
            n = t.shape[0]; f0 = m0["who"] == w; x = np.clip((m0["uv"][f0] * n).astype(int), 0, n - 1); shown[w][x[:, 1], x[:, 0]] = True; bare = (m["who"] == w) & (m0["who"] == 3) & (y > o["y"][0]) & (y < o["y"][1]); lab, k = nd.label(bare, np.ones((3, 3))); bare = np.isin(lab, 1 + np.nonzero(nd.sum(bare, lab, range(1, k + 1)) >= 6)[0]) if k else bare; D = np.maximum(goal + o["deep"] - L, -o["most"]); on = bare & (w_ > .002) & (D.mean(-1) < 0)
            if on.sum() < 6: continue
            print("%-5s %s 새로 드러난 살 %4d칸, 곁의 목보다 %+.2f단" % (name, F[w], on.sum(), -D[on].mean() + o["deep"])); x = np.clip((m["uv"][on] * n).astype(int), 0, n - 1); v = np.maximum(m["face"][on], .1); np.add.at(S[w], (x[:, 1], x[:, 0]), D[on] * v[:, None]); np.add.at(W[w], (x[:, 1], x[:, 0]), v)
    os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src):
        if os.path.abspath(src) != os.path.abspath(dst): shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    for w, t in T.items():
        if not W[w].any() or only and w != 1: continue
        n_ = o["neck"] if w == 2 else o["face"]; u = n_.get("spread", o["spread"]) * t.shape[0] / 2048; r = o["reach"] * t.shape[0] / 2048; q = nd.gaussian_filter(W[w], u); G = np.stack([nd.gaussian_filter(S[w][..., i], u) for i in range(3)], -1) / np.maximum(q + n_.get("doubt", 0) * q.max(), 1e-9)[..., None]; mid = G.mean(-1, keepdims=True); G = mid + np.clip(G - mid, -n_.get("hue", 9), n_.get("hue", 9)); known = q > .03 / (t.shape[0] / 2048) ** 2; far, (i, j) = nd.distance_transform_edt(~known, return_indices=True); hold = nd.binary_closing(shown[w], iterations=3); ease = n_.get("ease", 0) * t.shape[0] / 2048; G = G[i, j] * np.where(hold & ~known, np.clip(1 - far / ease, 0, 1) if ease else 0, np.clip(2 - 2 * far / r, 0, 1))[..., None]; G = np.maximum(np.stack([nd.gaussian_filter(G[..., i], u / 2) for i in range(3)], -1), -n_.get("most", o["most"])); k = np.abs(G).max(-1) > .01; t[k, :3] = np.clip(np.round(B.srgb(np.clip(B.lin(t[k][:, :3] / 255.) * 2 ** G[k], 0, 1)) * 255), 0, 255); Image.fromarray(t).save(os.path.join(dst, F[w])); print("%s: 고친 칸 %d, 가장 많이 어두워진 곳 %.2f단" % (F[w], k.sum(), G.min()))


if __name__ == "__main__": main(*sys.argv[1:8])
