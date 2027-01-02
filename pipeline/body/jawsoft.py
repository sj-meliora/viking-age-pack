"""jawsoft.py: 귀 밑에서 턱으로 이어지는 자리에 남은 밝기와 색의 계단을, 게임에서 찍은 그림에서 몇 mm에 걸친 부드러운 그늘로 바꾼다 (사용자, 01-01: "귀밑에서 턱으로 이어지는 라인 확인해줘. 왼쪽도")

    python3 pipeline/body/jawsoft.py <설정.json> <모델 폴더> <그림 폴더,그림 폴더,...> <나갈 폴더>

그림마다 계단은 남기고 살결만 지운 밝기(양방향 필터)와, 계단까지 흐린 밝기(가우스)의 차이를 구한다. 그 차이를 더하면 계단은 그늘이 되고 살결은 그대로 남는다. 여러 각도의 차이를 평균 내서 얼굴과 목의 텍스처에 함께 곱한다. 계단이 없는 자리에서는 차이가 0이라서 바뀌지 않는다.
설정 jaw_soft: shots 쓸 그림(카메라 이름), zone [[높이의 범위], [앞뒤의 범위]](m), reach 두 면이 만나는 선에서 [다 고치는 거리, 그만두는 거리](mm), areas 선의 곁이 아니어도 계단을 펼 목의 자리 [{side 쪽, box 가로(바깥이 +)와 높이와 앞뒤의 범위(m), fade 옅어지는 폭(mm)}] (오른쪽 뒷목에 남은 옛 조각의 모서리), blur 계단을 흐리는 폭(mm), out 이보다 바깥에 있거나 높은 점만 귀로 본다 [가로, 높이](m. 귓불 밑의 얼굴 자락은 귀가 아니다), lobe 귀의 점에서 [손대지 않는 거리, 다 고치는 거리](mm), spread 텍스처에 쓸 때 흐리는 폭([살, 몸] 칸. 몸은 뒷목의 조각마다 촘촘함이 달라서, 넓으면 성긴 조각에서 번져 흰 줄이 된다), keep 이보다 작은 차이를 살결로 보는 한도(log2), most 한 번에 바꾸는 한도(log2), ear 텍스처에서 귀를 통째로 잠글 쪽(오른쪽 -1. 오른쪽 귀는 원본 영상에 맞춰 둔 것이라 가장자리도 바꾸지 않는다). 값은 Claude가 정했다
"""
import json, os, shutil, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
import bodyscore as B, closing as K, facelock as FL
from sideeye import step


def line(m, side, o):
    """얼굴의 면과 목의 면이 만나 보이는 선(화소)과, 두 면의 살"""
    who, at, mm = m["who"], m["at"], float(m["mm"]); flesh = (who == 1) | (who == 2); z = flesh & (at[..., 0] * side > 0) & (at[..., 1] > o["zone"][0][0]) & (at[..., 1] < o["zone"][0][1]) & (at[..., 2] > o["zone"][1][0]) & (at[..., 2] < o["zone"][1][1]); e = z & (who == 1) & nd.binary_dilation(who == 2); lab, n = nd.label(e, np.ones((3, 3)))
    return np.isin(lab, 1 + np.nonzero(nd.sum(e, lab, range(1, n + 1)) > 3 * mm)[0]) if n else e, flesh & (at[..., 0] * side > 0)


def area(m, side, o):
    """선의 곁이 아니어도 계단을 펼 목의 자리(상자)의 몫. 가장자리는 fade(mm)에 걸쳐 옅어진다"""
    w = np.zeros(m["who"].shape)
    for b in o.get("areas", []):
        if b["side"] != side: continue
        v = np.ones(w.shape)
        for i, (lo, hi) in enumerate(b["box"]): x = m["at"][..., i] * (side if i == 0 else 1); v *= step(lo - b["fade"] / 1000, lo, x) * (1 - step(hi, hi + b["fade"] / 1000, x))
        w = np.maximum(w, v * (m["who"] == 2))
    return w


def main(cfg, src, folders, dst):
    c = json.load(open(cfg)); o = c["jaw_soft"]; gl = K.model(src); img = {1: "lady-skin.png", 2: "lady-swim-limb.png"}; T = {k: np.asarray(Image.open(os.path.join(src, f))).copy() for k, f in img.items()}; S = {k: (np.zeros(a.shape[:2] + (3,)), np.zeros(a.shape[:2])) for k, a in T.items()}; skin = next(p for p in gl.prims if p["name"] == "skin"); P = skin["pos"].astype(float); ear = FL.ears(P, c) & ((np.abs(P[:, 0]) > o["out"][0]) | (P[:, 1] > o["out"][1])); near = cKDTree(P[ear]); n = T[1].shape[0]; ears = np.zeros((n, n), np.uint8); cv2.fillPoly(ears, list(np.round(gl.uv["skin"][skin["tri"][(ear & (P[:, 0] * o["ear"] > 0))[skin["tri"]].all(1)]] * n).astype(np.int32)), 1); ears = cv2.dilate(ears, np.ones((7, 7), np.uint8)) > 0; shut = {1: ears, 2: np.zeros(T[2].shape[:2], bool)}
    for name in o["shots"]:
        png = next((p for f in folders.split(",") for p in [os.path.join(f, "noon-%s.png" % name)] if os.path.exists(p)), None)
        if png is None: print("없음", name); continue
        m = K.maps(gl, png); mm = float(m["mm"]); side = 1 if "-" not in name else -1; e, flesh = line(m, side, o)
        if e.sum() < 5 * mm: print("선이 보이지 않음", name); continue
        L = np.log2(B.lin(np.asarray(Image.open(png).convert("RGB")) / 255.) + .002).astype(np.float32); d = nd.distance_transform_edt(~e) / mm; part = area(m, side, o); r, q = np.nonzero((d < o["reach"][1] + 4 * o["blur"]) | (part > 0)); box = (slice(r.min(), r.max() + 1), slice(q.min(), q.max() + 1)); L, part, d, flesh, who, at, uv, face = L[box], part[box], d[box], flesh[box], m["who"][box], m["at"][box], m["uv"][box], m["face"][box]
        lobe, free = np.zeros(flesh.shape, bool), np.ones(flesh.shape); k = flesh & (who == 1); x = np.clip((uv[k] * n).astype(int), 0, n - 1); lobe[k] = ears[x[:, 1], x[:, 0]]; k = flesh & (at[..., 1] > 1.47); free[k] = step(*o["lobe"], near.query(at[k])[0] * 1000); lobe |= free <= 0
        use = flesh & ~nd.binary_dilation(lobe, iterations=2); free *= step(0, 1.5, nd.distance_transform_edt(~lobe) / mm); s = o["blur"] * mm; g = lambda a: cv2.GaussianBlur(a.astype(np.float32), (0, 0), s); w = use.astype(np.float32); G = np.stack([g(np.where(use, L[..., i], 0)) for i in range(3)], -1) / np.maximum(g(w), 1e-3)[..., None]; fill = np.where(use[..., None], L, G).astype(np.float32); E = fill
        for _ in range(2): E = cv2.bilateralFilter(E, 0, o["keep"], s * .6)
        D = np.clip(G - E, -o["most"], o["most"]) * (np.maximum(1 - step(o["reach"][0], o["reach"][1], d), part) * use * free)[..., None]; on = use & ((d < o["reach"][1]) | (part > 0)) & (face > .2); print("%-5s 선 %3.0f mm, 바꿀 밝기의 크기 평균 %.3f단" % (name, e.sum() / mm, np.abs(D[on]).mean()))
        for j in (1, 2):
            k = on & (who == j); x = np.clip((uv[k] * n).astype(int), 0, n - 1); v = face[k] ** 2; np.add.at(S[j][0], (x[:, 1], x[:, 0]), D[k] * v[:, None]); np.add.at(S[j][1], (x[:, 1], x[:, 0]), v)
    os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src):
        if os.path.abspath(src) != os.path.abspath(dst): shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    for j, a in T.items():
        v, w = S[j]; r = o["spread"][j - 1]; q = nd.gaussian_filter(w, r); G = np.stack([nd.gaussian_filter(v[..., i], r) for i in range(3)], -1) / np.maximum(q, 1e-9)[..., None]; k = (q > .01) & ~shut[j]; a[k, :3] = np.clip(np.round(B.srgb(np.clip(B.lin(a[k][:, :3] / 255.) * 2 ** G[k], 0, 1)) * 255), 0, 255); Image.fromarray(a).save(os.path.join(dst, img[j])); print("%s: 고친 칸 %d, 밝기의 변화 크기 평균 %.3f단, 가장 큰 곳 %.2f단" % (img[j], k.sum(), np.abs(G[k]).mean(), np.abs(G[k]).max()))


if __name__ == "__main__": main(*sys.argv[1:5])
