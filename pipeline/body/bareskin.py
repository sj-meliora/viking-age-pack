"""bareskin.py: 머리카락을 고치면서 새로 드러난 귀 뒤의 살을, 바로 곁에 있는 목의 밝기와 색에 맞춘다 (제가 정한 방법)

    python3 pipeline/body/bareskin.py <설정.json> <모델 폴더> <새 그림 폴더,...> <게임에 있는 판의 모델 폴더> <게임에 있는 판의 그림 폴더,...> <나갈 폴더>

머리카락에 가려 있던 살에는 그늘을 칠한 적이 없어서, 머리카락이 물러나면 밝은 조각으로 보인다. 같은 각도에서 게임에 있는 판에는 머리카락이 있고 새 판에는 얼굴의 살이 있는 화소만 모은다.
설정 bare_skin: shots 쓸 그림, y 고칠 높이의 범위(m), near 곁의 목을 볼 거리(mm), deep 곁의 목에 견준 밝기(단. 틈 안쪽이라 조금 어둡게), spread 텍스처에 쓸 때 흐리는 폭(칸), most 한 번에 바꾸는 한도(단)
"""
import json, os, shutil, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
import bodyscore as B, closing as K


def main(cfg, src, new, old, base, dst):
    o = json.load(open(cfg))["bare_skin"]; g1, g0 = K.model(src), K.model(old); T = np.asarray(Image.open(os.path.join(src, "lady-skin.png"))).copy(); n = T.shape[0]; S, W = np.zeros(T.shape[:2] + (3,)), np.zeros(T.shape[:2]); find = lambda fs, x: next((p for f in fs.split(",") for p in [os.path.join(f, "noon-%s.png" % x)] if os.path.exists(p)), None)
    for name in o["shots"]:
        a, b = find(new, name), find(base, name)
        if a is None or b is None: print("없음", name); continue
        m, m0 = K.maps(g1, a), K.maps(g0, b); mm = float(m["mm"]); flesh = (m["who"] == 1) | (m["who"] == 2); y = m["at"][..., 1]; bare = (m["who"] == 1) & (m0["who"] == 3) & (y > o["y"][0]) & (y < o["y"][1]); lab, k = nd.label(bare, np.ones((3, 3))); bare = np.isin(lab, 1 + np.nonzero(nd.sum(bare, lab, range(1, k + 1)) >= 6)[0]) if k else bare
        neck = (m["who"] == 2) & (m0["who"] != 3) & (y > o["y"][0] - .03); L = np.log2(B.lin(np.asarray(Image.open(a).convert("RGB")) / 255.) + .002)
        if not bare.any() or not neck.any(): print("%-5s 새로 드러난 살 없음" % name); continue
        s = o["near"] * mm; w = nd.gaussian_filter(neck.astype(float), s); goal = np.stack([nd.gaussian_filter(np.where(neck, L[..., i], 0.), s) for i in range(3)], -1) / np.maximum(w, 1e-4)[..., None]; on = bare & (w > .002); D = np.clip(goal + o["deep"] - L, -o["most"], o["most"]); print("%-5s 새로 드러난 살 %4d칸, 곁의 목보다 %+.2f단" % (name, on.sum(), -(D[on].mean() - o["deep"]) if on.any() else 0))
        x = np.clip((m["uv"][on] * n).astype(int), 0, n - 1); v = np.maximum(m["face"][on], .1); np.add.at(S, (x[:, 1], x[:, 0]), D[on] * v[:, None]); np.add.at(W, (x[:, 1], x[:, 0]), v)
    os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src):
        if os.path.abspath(src) != os.path.abspath(dst): shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    q = nd.gaussian_filter(W, o["spread"]); G = np.stack([nd.gaussian_filter(S[..., i], o["spread"]) for i in range(3)], -1) / np.maximum(q, 1e-9)[..., None]; k = q > .01; part = np.clip(q / .03, 0, 1); T[k, :3] = np.clip(np.round(B.srgb(np.clip(B.lin(T[k][:, :3] / 255.) * 2 ** (G[k] * part[k][:, None]), 0, 1)) * 255), 0, 255); Image.fromarray(T).save(os.path.join(dst, "lady-skin.png")); print("lady-skin.png: 고친 칸 %d, 밝기의 변화 평균 %+.2f단" % (k.sum(), G[k].mean() if k.any() else 0))


if __name__ == "__main__": main(*sys.argv[1:7])
