#!/usr/bin/env python3
"""영상의 장과 그 장을 그린 렌더에서 같은 도구로 얼굴의 특징점을 찾아, 이목구비가 몇 mm 어긋나는지 잰다.

실행: python3 pipeline/people/turn/landmarks.py <시험대 폴더> <이름> <face.task> [--max=50]
score.py가 <이름>/f/에 남긴 렌더를 읽는다. MediaPipe와 모델 파일은 repo에 넣지 않는다. 옆으로 많이 돈 장은 도구가 짐작으로 찍어서 --max(도)까지만 잰다.

두 그림에 같은 도구를 쓰므로 도구의 버릇은 서로 지워진다. 카메라가 같으므로 맞대어 옮기거나 돌리지 않고 그대로 뺀다.
결과: <이름>/landmarks.json (장마다 전체와 부위별 거리(mm), 부위의 크기와 자리)
"""
import json
import os
import sys

import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as MP
from mediapipe.tasks.python import vision as V
from PIL import Image

PART = {
    "왼눈": [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466], "오른눈": [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246],
    "왼눈동자": [473, 474, 475, 476, 477], "오른눈동자": [468, 469, 470, 471, 472],
    "왼눈썹": [276, 283, 282, 295, 285, 300, 293, 334, 296, 336], "오른눈썹": [46, 53, 52, 65, 55, 70, 63, 105, 66, 107],
    "코": [168, 6, 197, 195, 5, 4, 1, 19, 94, 2, 98, 97, 326, 327, 64, 294, 48, 278, 115, 344],
    "입": [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 185, 40, 39, 37, 0, 267, 269, 270, 409, 78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308, 191, 80, 81, 82, 13, 312, 311, 310, 415],
    "턱": [152, 148, 176, 149, 150, 136, 172, 377, 400, 378, 379, 365, 397],
}
ALL = sorted({i for v in PART.values() for i in v})


def finder(model):
    d = V.FaceLandmarker.create_from_options(V.FaceLandmarkerOptions(base_options=MP.BaseOptions(model_asset_path=model), num_faces=1, min_face_detection_confidence=.2, min_face_presence_confidence=.2))

    def find(path, box):
        im = Image.open(path).convert("RGB").crop(box); k = 1.6; c = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
        r = d.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(np.asarray(c)))).face_landmarks
        return np.array([[q.x * c.width / k + box[0], q.y * c.height / k + box[1]] for q in r[0]]) if r else None
    return find


def main():
    out, name, model = sys.argv[1:4]; opt = dict(x[2:].split("=") for x in sys.argv[4:]); lim = float(opt.get("max", 50)); cam = np.load(os.path.join(out, "settled.npz"))["P"]; find = finder(model); rows, D = [], []
    for f in sorted(os.listdir(os.path.join(out, name, "f"))):
        n = int(f[:3]); p = cam[n - 1]
        if abs(np.degrees(p[0])) > lim: continue
        x = int(p[4]); box = (max(0, x - 330), 20, x + 330, 700); a, b = find(os.path.join(out, "f", f), box), find(os.path.join(out, name, "f", f), box)
        if a is None or b is None: rows.append({"장": n - 1, "이목구비": None}); continue
        d = (b - a) / p[3]; e = np.linalg.norm(d, axis=1); D.append(d); w = lambda L, i, j: float(np.linalg.norm(L[i] - L[j]) / p[3])
        r = {"장": n - 1, "돌림": float(np.degrees(p[0])), "이목구비": float(e[ALL].mean())}; r.update({k: float(e[v].mean()) for k, v in PART.items()})
        for k, i, j in (("왼눈 너비", 263, 362), ("왼눈 높이", 386, 374), ("왼눈동자 지름", 474, 476), ("입 너비", 61, 291), ("윗입술 두께", 0, 13), ("아랫입술 두께", 14, 17), ("코 너비", 64, 294)): r[k] = [w(a, i, j), w(b, i, j)]
        rows.append(r)
    json.dump(rows, open(os.path.join(out, name, "landmarks.json"), "w"), ensure_ascii=False); g = [r for r in rows if r["이목구비"] is not None]; v = np.array([r["이목구비"] for r in g])
    print("이목구비 %d장: 중앙 %.2f, 90%% %.2f, 최악 %.2f mm, 1.0 mm 안 %d장" % (len(v), np.median(v), np.percentile(v, 90), v.max(), (v <= 1).sum()))
    print("부위별 중앙값 " + ", ".join("%s %.2f" % (k, np.median([r[k] for r in g])) for k in PART)); m = np.median(D, 0)
    print("한쪽으로 쏠린 어긋남(가로, 세로; 아래가 +) " + ", ".join("%s %+.2f %+.2f" % (k, *m[v].mean(0)) for k, v in PART.items()))
    for k in ("왼눈 너비", "왼눈 높이", "왼눈동자 지름", "입 너비", "윗입술 두께", "아랫입술 두께", "코 너비"): q = np.array([r[k] for r in g if abs(r["돌림"]) < 25]); print("  %-8s 영상 %.2f 모델 %.2f mm" % (k, *np.median(q, 0)))


if __name__ == "__main__":
    main()
