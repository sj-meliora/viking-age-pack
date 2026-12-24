#!/usr/bin/env python3
"""모델을 도는 영상의 장마다 같은 카메라로 그려서 점수를 매긴다. 모든 장이 합격선을 넘어야 끝이다.

실행: python3 pipeline/people/turn/score.py <설정.json> <모형 폴더> <시험대 폴더> <이름> [--video] [--step=1]

장마다 재는 것(작을수록 같다)
- 얼굴선: 이마에서 턱까지 배경과 만나는 선의 거리(mm)
- 머리선: 머리카락까지 넣은 전체 윤곽의 거리(mm)
- 목선: 목의 살이 옆머리로 바뀌는 자리의 거리(mm). 바깥 윤곽만 재면 목과 머리카락 사이의 빈틈을 놓친다
- 이목구비: 영상과 렌더에서 같은 도구로 찾은 특징점의 거리(mm). landmarks.py가 렌더에서 따로 찾는다
- 살의 색, 머리카락의 색: 2화소로 흐린 뒤의 색 차이(Lab의 ΔE). 두피에 그려진 머리카락은 머리카락으로 친다
- 결: 명암의 결이 같은 자리에 같은 모양으로 있는 정도(1 - 상관)
결과: <시험대 폴더>/<이름>/score.json, 그림과 영상
"""
import json
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from common import GL, H, W, cams, edge, frame, matte, nd, os, proj, signed
import conf
import front
import preview

LIMIT = {"얼굴선": 0.7, "머리선": 1.5, "목선": 2.0, "이목구비": 1.0, "살의 색": 4.0, "머리카락의 색": 6.0, "결": 0.5}
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"


def lab(a):
    c = (a / 255.0); c = np.where(c > .04045, ((c + .055) / 1.055) ** 2.4, c / 12.92) @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]]) / [.9505, 1, 1.089]
    f = np.where(c > .008856, np.cbrt(c), 7.787 * c + 16 / 116); return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def load(cfg, work):
    P, _, T, UV, K, _ = preview.load(cfg, work); k = (P[T][:, :, 2].min(1) > 1.27) & (np.abs(P[T][:, :, 0]).max(1) < .26); T, UV, K = T[k], UV[k], K[k].astype(float)
    a = cfg["atlas"]["skin"]; e = np.array(a["eye"], float) / a["size"]; q = (UV.mean(1) - e[:2]) / e[2]; ey = (K == 0) & (q > 0).all(1) & (q < 1).all(1); K[ey] = np.where(P[T[ey]][:, :, 0].mean(1) > 0, 3, 4)
    return P, T, UV, K, tuple(e)


def main():
    cfg = conf.load(sys.argv[1]); work, out, name = sys.argv[2:5]; opt = dict(x[2:].split("=") if "=" in x else (x[2:], "1") for x in sys.argv[5:]); dst = os.path.join(out, name); os.makedirs(os.path.join(dst, "f"), exist_ok=True)
    P, T, UV, K, e = load(cfg, work); cam = np.load(os.path.join(out, cams(out)))["P"]; gl = GL(); fd = os.path.join(out, "f")
    for n, f in (("skin", "skin.png"), ("hair", "hair.png"), ("cloth", "cloth.png")):
        a = np.asarray(Image.open(os.path.join(work, f)).convert("RGBA")).copy()
        if n == "skin": mark = a[..., 3] > 200      # 살의 그림 가운데 머리카락인 곳
        if n != "hair": a[..., 3] = 255
        gl.texture(n, a)
    rows = []; step = int(opt.get("step", 1)); vid = None
    if "video" in opt:
        vid = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1440x720", "-r", "24", "-i", "-", "-pix_fmt", "yuv420p", "-crf", "18", os.path.join(dst, "compare.mp4")], stdin=subprocess.PIPE)
    g = lambda a, y, x: nd.map_coordinates(a, [y, x], order=1, mode="nearest"); fnt = ImageFont.truetype(FONT, 24)
    for i in range(0, len(cam), step):
        p = cam[i]; Q = proj(P * 1e3, p); a = frame(fd, i); al, rb, m0 = matte(a); im, m1 = gl.shade(Q, T, UV, K, eye=e); tid, bc = gl.ids_of(Q, T); im = im.astype("f4")
        yb = int(p[5] - p[3] * (1436 - 1510)); s0, s1 = signed(m0), signed(m1)     # 턱보다 아래는 재지 않는다
        x, y, n = edge(tid); k = y < yb; x, y, n = x[k], y[k], n[k]; X = (P[T[tid[y, x]]] * bc[y, x][..., None]).sum(1); kd = K[tid[y, x]]; d = np.abs(g(s0, y, x)) / p[3]
        fc = (kd == 0) & (n[:, 0] < .3) & (x < p[4]) & (g(rb, y, np.clip(x + 6, 0, W - 1)) > 30) & (X[:, 2] < 1.6); y2, x2 = np.nonzero(m0 & ~nd.binary_erosion(m0)); k = y2 < yb; d2 = np.abs(g(s1, y2[k], x2[k])) / p[3]
        L0, L1 = lab(np.stack([nd.gaussian_filter(a[..., c], 2) for c in range(3)], -1)[::2, ::2]), lab(np.stack([nd.gaussian_filter(im[..., c], 2) for c in range(3)], -1)[::2, ::2]); de = np.linalg.norm(L0 - L1, axis=-1)
        kk = np.where(tid >= 0, K[np.maximum(tid, 0)], -1)[::2, ::2]; both = (m0 & m1)[::2, ::2]; both[yb // 2:] = False; uv = (UV[np.maximum(tid, 0)] * bc[..., None]).sum(2)[::2, ::2]; j = (np.clip(uv, 0, .9999) * mark.shape[0]).astype(int); sc = mark[j[..., 1], j[..., 0]] & (kk == 0); sk = both & ((kk == 0) | (kk > 2)) & ~sc; hr = both & ((kk == 1) | sc)
        ga, gb = a.mean(-1)[::2, ::2], im.mean(-1)[::2, ::2]; ga, gb = nd.gaussian_filter(ga, .7), nd.gaussian_filter(gb, .7); mu = lambda v: nd.uniform_filter(v, 15); ma, mb = mu(ga), mu(gb); cr = (mu(ga * gb) - ma * mb) / np.sqrt(np.maximum(mu(ga * ga) - ma * ma, 4) * np.maximum(mu(gb * gb) - mb * mb, 4))
        nk = np.abs(front.border(a, p)[:, 0] - front.border(None, p, hair=(tid >= 0) & (K[np.maximum(tid, 0)] == 1))[:, 0]) / p[3]
        rows.append({"장": i, "돌림": float(np.degrees(p[0])), "목선": float(np.nanmean(np.where(np.isnan(nk), np.where(np.isfinite(front.border(a, p)[:, 0]), 40, np.nan), nk))), "얼굴선": float(np.mean(d[fc])) if fc.sum() > 20 else None, "머리선": float((d.mean() + d2.mean()) / 2), "살의 색": float(de[sk].mean()), "머리카락의 색": float(de[hr].mean()) if hr.any() else None, "결": float(1 - cr[both].mean())})
        s = np.s_[:, max(0, int(p[4]) - 370):max(0, int(p[4]) - 370) + 720]
        if vid: vid.stdin.write(np.concatenate([a[s], im[s]], 1).astype("u1").tobytes())
        if i % 5 == 0: Image.fromarray(im.astype("u1")).save(os.path.join(dst, "f", "%03d.png" % (i + 1)))
    if vid: vid.stdin.close(); vid.wait()
    json.dump(rows, open(os.path.join(dst, "score.json"), "w"), ensure_ascii=False); q = [r["장"] for r in rows]
    print("%-8s %6s %6s %6s %6s  합격한 장" % ("", "중앙", "90%", "최악", "합격선"))
    for n, l in LIMIT.items():
        v = np.array([r[n] for r in rows if r.get(n) is not None])
        if len(v): print("%-8s %6.2f %6.2f %6.2f %6.2f  %d/%d" % (n, np.median(v), np.percentile(v, 90), v.max(), l, (v <= l).sum(), len(v)))
    sh = [min(q, key=lambda t: abs(cam[t, 0] - np.radians(b))) for b in (0, 20, 40, 60, 78)]; w, h = 380, 400; o = Image.new("RGB", (w * 5, h * 3 + 10), "white")
    for c, i in enumerate(sh):
        p = cam[i]; a = frame(fd, i); im, m1 = gl.shade(proj(P * 1e3, p), T, UV, K, eye=e); b = np.s_[0:700, int(p[4]) - 340:int(p[4]) + 325]; x, y, _ = edge(np.where(m1, 1, -1)); ov = a.copy(); ov[y, x] = [0, 255, 70]
        for r, v in enumerate((a, im, ov)): o.paste(Image.fromarray(v[b].astype("u1")).resize((w, h), Image.LANCZOS), (c * w, r * (h + 5)))
    o.save(os.path.join(dst, "sheet.jpg"), quality=92)


if __name__ == "__main__":
    main()
