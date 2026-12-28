"""facepart.py: 얼굴을 부위 하나씩만 다른 그림의 것으로 바꿔 끼워, 어느 부위가 원본과의 닮음을 떨어뜨리는지 찾는다.

    MODELS=<폴더> python3 pipeline/body/facepart.py <설정.json> <게임에서 찍은 폴더> <바꿔 끼울 폴더 | 원본> [각도들, 쉼표로]

게임의 그림에서 부위(눈썹, 눈, 코, 입 ...)만 다른 판의 것으로 바꾸고 "같은 사람" 거리(facescore.py의 얼굴 인식)가 얼마나 달라지는지 적는다. 음수면 바꾼 쪽이 원본에 더 가깝다.
  - 앞의 판을 넣으면: 새 판에서 무엇이 나빠졌는지 나온다(점수가 떨어진 까닭을 찾을 때).
  - "원본"을 넣으면: 고쳤을 때 가장 많이 가까워질 부위가 나온다. 넓은 빛(8 mm)은 게임의 것을 남긴다.
부위 하나의 값은 0.02쯤 흔들린다. 여러 각도의 평균으로 보고, 그림을 크게 놓고 확인한다. 부위의 경계와 폭은 Claude가 정했다.
"""
import sys, json, os, numpy as np, cv2; from PIL import Image; from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import facescore as F; from facedetail import warp

# 부위: (특징점의 묶음들, 넓히는 폭 mm)
PART = {"눈썹": ([[70, 63, 105, 66, 107, 55, 65, 52, 53, 46], [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]], 2),
        "눈": ([[33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7], [263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249]], 5),
        "눈동자": ([[468, 469, 470, 471, 472], [473, 474, 475, 476, 477]], 0),
        "코": ([[168, 6, 197, 195, 5, 4, 1, 2, 98, 327, 64, 294, 48, 278, 115, 344]], 4),
        "입": ([[61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146]], 4),
        "볼": ([[116, 117, 118, 119, 100, 126, 142, 203, 206, 205, 50, 123], [345, 346, 347, 348, 329, 355, 371, 423, 426, 425, 280, 352]], 3),
        "이마": ([[54, 103, 67, 109, 10, 338, 297, 332, 284, 334, 296, 9, 66, 105]], 0),
        "턱": ([[204, 424, 430, 434, 379, 152, 150, 210]], 3)}


def main(cfg, shots, other, views="y-40,y-20,y0,y20,y40"):
    cfg = json.load(open(cfg)); T = F.Tools(); V = F.Video(cfg, os.path.join(shots, "video")); cam = json.load(open(os.path.join(shots, "cams.json"))); tot = {}
    for k in views.split(","):
        q = cam[k]; p = V.P[q["video"]][q["frame"]]; o = V.image(q["video"], q["frame"]); mm = p[3]

        def game(d): g = np.asarray(Image.open(os.path.join(d, "noon-%s.png" % k)).convert("RGB")); return cv2.warpAffine(g, np.array([[1, 0, p[4] - g.shape[1] / 2], [0, 1, p[5] - g.shape[0] / 2]], float), (o.shape[1], o.shape[0]), borderMode=cv2.BORDER_REPLICATE)
        a = game(shots); po, pa = T.points(o), T.points(a)
        if po is None or pa is None: print(k, "얼굴을 못 찾음"); continue
        want = T.face(o, po); far = lambda x: float(np.linalg.norm(T.face(np.clip(x, 0, 255).astype(np.uint8), pa) - want))
        if other == "원본": f = nd.binary_erosion(F.head(T, a, pa)["face"], iterations=3); lo = lambda x: nd.gaussian_filter(x * f[..., None], (8 * mm, 8 * mm, 0)) / np.maximum(nd.gaussian_filter(f.astype(float), 8 * mm), .02)[..., None]; b = warp(o, po, pa).astype(float); b = b - lo(b) + lo(a.astype(float))
        else: b = game(other).astype(float)
        base = far(a); row = []
        for n, (sets, grow) in PART.items():
            h = np.zeros(a.shape[:2], np.uint8)
            for s in sets: cv2.fillConvexPoly(h, cv2.convexHull(pa[s][:, :2].astype(np.int32)), 1)
            w = np.clip(1 - (nd.distance_transform_edt(h == 0) - grow * mm) / (2 * mm), 0, 1)[..., None]; d = far(a * (1 - w) + b * w) - base; tot.setdefault(n, []).append(d); row.append("%s %+.3f" % (n, d))
        print("%-5s 거리 %.3f | %s | 모두 %+.3f" % (k, base, " | ".join(row), far(b) - base), flush=True)
    print("평균             | " + " | ".join("%s %+.3f" % (n, np.mean(v)) for n, v in tot.items()))


if __name__ == "__main__": main(*sys.argv[1:5])
