#!/usr/bin/env python3
"""원본과 판들을 사용자가 0.1.102를 고를 때 본 그림(versions.jpg)과 같은 틀로 나란히 놓는다.

실행: side.py <출력.jpg> <장면> <폴더:제목[:부제]> ...      (폴더는 pair.sh가 찍은 <장면>-<찍기>.png가 있는 곳)
- 원본 칸은 versions.jpg의 첫 열을 그대로 쓰고, 게임의 칸은 frames.json의 자리(2340x1080 그림의 x, y, 폭, 높이)에서 잘라 같은 크기로 줄인다.
- frames.json은 versions.jpg의 0.1.102 칸을 다시 찍은 0.1.102의 그림에서 찾은 자리다. 그래서 0.1.102의 칸은 versions.jpg와 같다.
- 살의 색 차이를 함께 적지만 참고일 뿐이다. 판은 사용자가 그림을 보고 고른다 (wiki/world/lady.md).
"""
import json, os, sys
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as nd
from skimage.color import rgb2lab

HERE = os.path.dirname(os.path.abspath(__file__)); L = os.environ.get("L", HERE) + "/"
R = os.environ.get("REPO", "/home/user/viking-age-pack") + "/"
SHOTS = (("photo", "정면"), ("photo40", "왼쪽 44도"), ("photo78", "왼쪽 80도"), ("a-46", "오른쪽 44도"))


def font(s):
    try: return ImageFont.truetype("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", s)
    except OSError: return ImageFont.load_default()


def originals():
    """versions.jpg의 첫 열(원본)을 줄마다 자른다. 줄은 흰 띠로 나뉜다."""
    V = np.asarray(Image.open(R + "pipeline/results/lady/versions.jpg").convert("RGB")); white = V[:, :400].min(axis=(1, 2)) > 245; rows, y = [], 64
    while y < V.shape[0]:
        e = y
        while e < V.shape[0] and not white[e]: e += 1
        if e - y > 50: rows.append(V[y:e, :400])
        y = e + 1
    return rows


def main():
    out, scene = sys.argv[1:3]; V = [a.split(":") for a in sys.argv[3:]]
    fr = json.load(open(os.path.join(HERE, "frames.json"))); org = originals(); rows = []
    for (sh, _), o in zip(SHOTS, org):
        x, y, w, h = fr[sh]; row = [o]
        for d, *_ in V:
            im = cv2.cvtColor(cv2.imread(L + d + "/%s-%s.png" % (scene, sh)), cv2.COLOR_BGR2RGB)
            row.append(cv2.resize(im[y:y + h, x:x + w], (o.shape[1], o.shape[0]), interpolation=cv2.INTER_AREA))
        rows.append(row)
    W = 400; n = 1 + len(V); img = Image.new("RGB", ((W + 4) * n - 4, 64 + sum(r[0].shape[0] + 4 for r in rows)), "white"); dr = ImageDraw.Draw(img)
    for i, (a, b) in enumerate([("원본", "사진과 영상")] + [(t[1], t[2] if len(t) > 2 else "") for t in V]):
        dr.text((i * (W + 4) + 8, 4), a, fill=(20, 20, 20), font=font(26)); dr.text((i * (W + 4) + 8, 36), b, fill=(110, 110, 110), font=font(20))
    y = 64
    for r in rows:
        for i, q in enumerate(r): img.paste(Image.fromarray(q), (i * (W + 4), y))
        y += r[0].shape[0] + 4
    img.save(L + out, quality=92); print(out, img.size)
    print("살의 색 차이 (ΔE, 넓게 번지게 한 뒤 가운데값 / 큰 쪽 10%). 참고만 한다")
    for (sh, name), r in zip(SHOTS, rows):
        q = [rgb2lab(v) for v in r]; a = q[0]
        m = (a[..., 1] > 7) & (a[..., 2] > 6) & (a[..., 2] < 24) & (a[..., 0] > 45); m = nd.binary_erosion(nd.binary_opening(m, iterations=3), iterations=6); m[int(m.shape[0] * .9):] = False
        g = [nd.gaussian_filter(v, (5, 5, 0)) for v in q]
        print("  %-10s" % name, "  ".join("%s %.1f/%.1f" % (V[k - 1][1], np.median(e), np.percentile(e, 90)) for k, e in ((k, np.linalg.norm(g[k] - g[0], axis=-1)[m]) for k in range(1, n))))


if __name__ == "__main__":
    main()
