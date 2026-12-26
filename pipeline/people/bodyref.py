#!/usr/bin/env python3
"""체형을 참고하는 전신 그림을 다듬는다: 얼굴 사진의 머리를 옮겨 붙이고, 키를 머리 높이의 일곱 배 반으로 고친다.

    python3 pipeline/people/bodyref.py <전신 그림> <얼굴 사진> <나갈 그림> --task=<face_landmarker.task> [--heads=7.5] [--cut=0.16] [--smooth=1] [--narrow=1] [--steps=폴더]

- 생성 도구가 그린 전신 그림은 얼굴이 우리 인물과 다르고, 머리가 커서 키가 작아 보인다(머리 높이의 6.5배쯤).
- 머리: 두 그림에서 MediaPipe로 얼굴의 점(눈꼬리, 코끝, 입꼬리, 턱 끝)을 찾아, 얼굴 사진을 전신 그림의 얼굴에 맞게 줄이고 옮긴다.
  얼굴 사진의 회색 배경은 색의 거리로 걷어 내고, 턱 아래 --cut(눈에서 턱까지 거리의 몫)부터 부드럽게 전신 그림으로 넘긴다.
  붙인 머리의 아래 가장자리에서 목의 밝기와 색이 어긋나면, 그 차이를 경계에서 턱 끝까지 위로 갈수록 옅게 메운다. 얼굴은 건드리지 않는다.
- 키: 정수리(땋은 머리의 꼭대기)와 발끝은 움직이지 않는다. 머리를 가로세로 같은 배율로 줄이고, 줄어든 높이만큼 턱 아래를 고르게 늘인다.
  팔이 지나는 줄은 가로로 줄이지 않아서, T 자세의 팔이 휘지 않는다.
- 살결: 생성 도구의 그림은 몸의 살에 물결 같은 줄무늬와 얼룩이 있다. 목 아래의 살만 밝기는 가장자리를 지키며 흐리고, 색은 넓게 고른다(smooth).
  무릎 위에 그려진 가는 호 같은 짙은 줄은 둘레의 살로 메운다. 몸을 만드는 넓은 명암(빗장뼈, 갈비, 무릎, 배꼽)은 남는다.
  붙인 머리, 손(손목 바깥), 발(발목 아래)은 두고, --smooth=0이면 건너뛴다. 손과 발을 흐리면 손톱과 발톱, 발가락 사이가 뭉개진다.
- 몸의 폭: 머리만 줄이면 머리에 비해 몸이 넓어 보인다(사용자: "머리에 비해서 몸이 너무 장대한데"). --narrow=0.86이면 목 아래를 가로로 0.86배 좁힌다.
  어깨 바깥의 팔은 길이를 두고 안으로 옮기며, 굵기만 세로로 같은 배율로 줄인다.
- --steps를 주면 머리만 붙인 그림과 쓴 점을 그 폴더에 남긴다.
"""
import os
import sys

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.interpolate import PchipInterpolator

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from align import figure  # noqa: E402

PTS = [33, 133, 362, 263, 1, 61, 291, 152, 10]       # 눈꼬리 넷, 코끝, 입꼬리 둘, 턱 끝, 이마 위


def marks(a, task, box=None):
    """얼굴의 점 478개(화소). box=(x0, y0, x1, y1)이면 그 안에서만 찾는다(작은 얼굴은 잘라야 찾는다)."""
    import mediapipe as mp
    from mediapipe.tasks import python as MP
    from mediapipe.tasks.python import vision as V
    x0, y0, x1, y1 = box or (0, 0, a.shape[1], a.shape[0]); c = np.ascontiguousarray(a[y0:y1, x0:x1])
    det = V.FaceLandmarker.create_from_options(V.FaceLandmarkerOptions(base_options=MP.BaseOptions(model_asset_path=task), num_faces=1))
    r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=c))
    if not r.face_landmarks: sys.exit("얼굴을 찾지 못했다")
    return np.array([[l.x * c.shape[1] + x0, l.y * c.shape[0] + y0] for l in r.face_landmarks[0]])


def matte(b):
    """얼굴 사진의 회색 배경을 걷어 낸 불투명도(0~1)와, 반투명한 가장자리의 회색을 뺀 색.
    배경은 자리마다 밝기가 조금씩 달라서, 배경으로 보이는 화소에 2차 곡면을 맞춰 자리마다의 배경색으로 잰다."""
    f = b.astype(float); h, w = f.shape[:2]; yy, xx = np.mgrid[0:h, 0:w] / max(h, w)
    bg0 = np.median(np.concatenate([f[:60, :60].reshape(-1, 3), f[:60, -60:].reshape(-1, 3)]), 0)
    sat = f.max(2) - f.min(2); first = (np.linalg.norm(f - bg0, axis=2) < 16) & (sat < 10)
    A = np.stack([np.ones_like(xx), xx, yy, xx * xx, xx * yy, yy * yy], -1); q = first[::4, ::4]
    coef = np.linalg.lstsq(A[::4, ::4][q], f[::4, ::4][q], rcond=None)[0]; bg = A @ coef
    d = np.linalg.norm(f - bg, axis=2); al = np.clip((d - 8) / 20, 0, 1)
    m = nd.binary_fill_holes(nd.binary_opening(al > .5, iterations=3)); lab, n = nd.label(m)
    keep = lab == 1 + int(np.argmax(nd.sum(m, lab, range(1, n + 1))))   # 사람만 남기고 떨어진 티끌은 버린다
    al = np.where(nd.binary_dilation(keep, iterations=6), al, 0) * 1.0
    solid = (al > .95).astype(float); g = lambda v: nd.gaussian_filter(v, 6)
    push = np.stack([g(f[..., c] * solid) for c in range(3)], -1) / np.maximum(g(solid), 1e-3)[..., None]   # 안쪽의 색을 바깥으로 밀어낸다
    col = np.where((al > .95)[..., None], f, push)
    return al, col.clip(0, 255).astype(np.uint8)


def paste(a, b, pa, pb, cut):
    """얼굴 사진(b)의 머리를 전신 그림(a)에 붙인다. 붙인 그림과 쓴 닮음 변환, 붙인 몫을 돌려준다."""
    M, _ = cv2.estimateAffinePartial2D(pb[PTS[:8]].astype(np.float32), pa[PTS[:8]].astype(np.float32), method=cv2.LMEDS)
    s = float(np.hypot(*M[:, 0]))
    al0, b = matte(b)
    small = cv2.resize(b, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)            # 먼저 줄여서 계단을 막는다
    Ms = M.copy(); Ms[:, :2] /= s
    h, w = a.shape[:2]; wb = cv2.warpAffine(small, Ms, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).astype(float)
    al = cv2.warpAffine(cv2.resize(al0, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), Ms, (w, h), flags=cv2.INTER_LINEAR)
    eye = pa[[33, 263]].mean(0); chin = pa[152]; L = chin[1] - eye[1]                     # 눈에서 턱까지(전신 그림의 화소)
    y = np.arange(h, dtype=float)[:, None]; y0 = chin[1] + cut * L; fade = np.clip((y0 + .12 * L - y) / (.12 * L), 0, 1)
    al = al * fade
    # 목의 경계: 붙인 머리 바로 위와 전신 그림 바로 아래의 살빛 차이를, 경계에서 턱 끝까지 위로 갈수록 옅게 메운다.
    # 살로 보이는 화소(노란 기가 머리카락보다 옅은 곳)에만, 가로로도 부드럽게 줄여서 건다
    from skimage.color import rgb2lab
    X = np.arange(w, dtype=float)[None]; near = np.clip((.5 * L - np.abs(X - chin[0])) / (.15 * L), 0, 1)
    skin = lambda img: np.clip((26 - rgb2lab(img / 255.)[..., 2]) / 6, 0, 1) * (img.mean(2) > 120)
    def band(img, t0, t1):
        sl = slice(int(t0), int(t1)); q = skin(img[sl]) * near[:, :] ; q = q / max(q.sum(), 1)
        return (img[sl] * q[..., None]).reshape(-1, 3).sum(0)
    dv = band(a.astype(float), y0 + .12 * L, y0 + .25 * L) - band(wb, y0 - .05 * L, y0 + .08 * L)
    ramp = np.clip((y - chin[1] - .05 * L) / (y0 + .12 * L - chin[1] - .05 * L), 0, 1)   # 턱 끝 아래에서만 메운다
    wb = wb + dv[None, None] * (ramp * near * skin(wb))[..., None]
    out = al[..., None] * wb + (1 - al[..., None]) * a.astype(float)
    return out.clip(0, 255), M, al, dv


def smooth(c, keep, fig, chroma=.75, passes=3):
    """목 아래 살의 물결 같은 줄무늬와 얼룩진 색을 고르게 한다. 몸의 형태를 만드는 넓은 명암(빗장뼈, 무릎, 배꼽)은 둔다.
    밝기는 가장자리를 지키는 흐림(bilateral)을 여러 번 걸고, 색(a, b)은 살끼리만 넓게 흐려 chroma만큼 섞는다.
    keep(0~1)이 1인 곳(붙인 머리)은 건드리지 않는다."""
    from skimage.color import lab2rgb, rgb2lab
    lab = rgb2lab(c / 255.); Lc, A, B = lab[..., 0], lab[..., 1], lab[..., 2]
    ys = np.nonzero(fig)[0]; t, b = ys.min(), ys.max(); H = b - t; row = np.arange(c.shape[0])[:, None]
    yellow = np.where(row < t + .35 * H, 26, 40)                                                # 머리카락은 어깨 위에만 있으므로, 그 아래에서는 노란 얼룩도 살로 본다
    skin = fig & (Lc > 35) & (B > 4) & (B < yellow) & (A > 2)                                  # 남색 옷, 흰 배경, 머리카락을 뺀다
    skin = nd.binary_opening(skin, iterations=2); hole = nd.binary_fill_holes(skin) & ~skin; lab_, n_ = nd.label(hole)
    small = np.isin(lab_, 1 + np.nonzero(nd.sum(hole, lab_, range(1, n_ + 1)) < 400)[0]); skin = skin | small   # 살 속의 작은 구멍(짙은 줄, 배꼽)도 살로 본다
    cx = np.median(np.nonzero(fig)[1]); X = np.arange(c.shape[1])[None]
    ends = np.clip(((row - t) - .93 * H) / (.02 * H), 0, 1) + np.clip((np.abs(X - cx) - .36 * H) / (.02 * H), 0, 1)   # 발(발목 아래)과 손(손목 바깥)은 둔다: 발톱과 손톱, 발가락 사이가 흐려진다
    m = nd.gaussian_filter(nd.binary_erosion(skin, iterations=1).astype(float), 1.5) * (1 - keep) * (1 - np.clip(ends, 0, 1))
    L2 = Lc.astype(np.float32)
    # 다리(가랑이 아래, 발목 위)에 그려진 가늘고 짙은 줄(무릎 위의 짧은 호)은 둘레의 살로 메운다. 발가락 사이와 배꼽은 이 구간 밖이다
    leg = np.zeros_like(fig); leg[int(t + .5 * H):int(t + .9 * H)] = True
    inner = nd.binary_erosion(skin, iterations=4) & leg; close = cv2.morphologyEx(L2, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    line = nd.gaussian_filter((((close - L2) > 4) & inner).astype(float), 1.2); L2 = (L2 + (close - L2) * np.clip(line * 2, 0, 1)).astype(np.float32)
    for _ in range(passes): L2 = cv2.bilateralFilter(L2, 9, 7.0, 4.0)
    g = lambda v: nd.gaussian_filter(v, 10); w = skin.astype(float)
    A2 = g(A * w) / np.maximum(g(w), 1e-3); B2 = g(B * w) / np.maximum(g(w), 1e-3)
    out = np.stack([L2, A + (A2 - A) * chroma, B + (B2 - B) * chroma], -1)
    res = lab2rgb(out) * 255.
    return res * m[..., None] + c * (1 - m[..., None]), m


def stretch(a, top, chin, neck, toe, heads, mid):
    """정수리와 발끝은 두고 머리를 k배로 줄인 뒤, 턱 아래를 고르게 늘인다. neck 줄부터는 가로로 줄이지 않는다."""
    h, w = a.shape[:2]; H = toe - top; k = H / heads / (chin - top)
    c1 = top + (chin - top) * k; n1 = c1 + (neck - chin) * (1 + k) / 2
    Y = np.r_[0, top, chin, neck, toe, h]; N = np.r_[0, top, c1, n1, toe, h]; y = np.arange(h, dtype=float)
    sy = PchipInterpolator(N, Y)(y); kx = np.interp(y, [c1, n1], [k, 1]); kx[y < c1] = k
    sx = mid + (np.arange(w) - mid)[None] / kx[:, None]; g = np.stack([np.broadcast_to(sy[:, None], (h, w)), sx])
    out = np.stack([nd.map_coordinates(a[..., c], g, order=3, mode="nearest") for c in range(3)], -1)
    return out.clip(0, 255), k, c1


def narrow(a, c1, n1, cx, hh, s):
    """목 아래의 몸을 가로로 s배 좁힌다. 머리는 두고, 턱에서 목까지 부드럽게 넘어간다.
    어깨(가슴 폭의 절반 + 머리 높이의 0.1) 안은 가로로 줄이고, 그 바깥의 팔은 길이를 두고 안으로 옮기며 굵기만 세로로 s배 줄인다.
    다리와 다리 사이, 발도 같은 배율로 좁아진다. 키는 바뀌지 않는다."""
    h, w = a.shape[:2]; f = figure(a.round().astype("u1")); wid = f.sum(1)
    arm = int(c1) + int(np.argmax(wid[int(c1):] > 3 * np.median(wid[int(c1):int(c1) + 30])))
    arm_end = arm + int(np.argmax(wid[arm:] < 2.2 * np.median(wid[int(c1):int(c1) + 30])))
    D = wid[arm_end + 8] / 2 + .1 * hh                                                  # 어깨의 끝
    y = np.arange(h, dtype=float)[:, None]; x = np.arange(w, dtype=float)[None]
    sr = 1 - (1 - s) * np.clip((y - c1) / max(n1 - c1, 1), 0, 1)                         # 줄마다의 가로 배율
    d1 = x - cx; ad = np.abs(d1); inner = ad <= sr * D
    d0 = np.where(inner, d1 / sr, np.sign(d1) * (ad + D * (1 - sr)))
    sx = cx + d0                                                                        # 원래 그림의 열
    band = f[max(arm - 40, 0):arm_end + 40]; rows = np.arange(band.shape[0])[:, None] + max(arm - 40, 0)
    cnt = band.sum(0); yc = np.where(cnt > 0, (band * rows).sum(0) / np.maximum(cnt, 1), (arm + arm_end) / 2)
    yc = nd.uniform_filter1d(yc, 31)                                                    # 열마다 팔의 가운데 줄
    ycs = np.interp(sx, np.arange(w), yc)
    sv = 1 - (1 - s) * np.clip((np.abs(sx - cx) - D) / (.3 * hh), 0, 1) * (y > c1)       # 어깨 바깥에서 팔의 굵기를 줄인다
    wy = np.clip(2 - np.abs(y - ycs) / (.5 * hh), 0, 1)                                 # 팔의 둘레(머리 높이의 0.5 안)만, 1.0 밖은 그대로 (바닥을 끌어오지 않게)
    sy = y + (y - ycs) * (1 / sv - 1) * wy
    out = np.stack([nd.map_coordinates(a[..., c], [sy, sx], order=3, mode="nearest") for c in range(3)], -1)
    return out.clip(0, 255), D


def main():
    opt = dict(x[2:].split("=", 1) for x in sys.argv[1:] if x.startswith("--")); src, face, out = [x for x in sys.argv[1:] if not x.startswith("--")]
    a = np.asarray(Image.open(src).convert("RGB")); b = np.asarray(Image.open(face).convert("RGB")); h, w = a.shape[:2]
    fig = figure(a); ys, xs = np.nonzero(fig); top0, toe = ys.min(), ys.max(); cx = int(np.median(xs))
    pa = marks(a, opt["task"], (max(cx - h // 6, 0), max(top0 - 20, 0), min(cx + h // 6, w), top0 + h // 3)); pb = marks(b, opt["task"])
    c, M, al, dv = paste(a, b, pa, pb, float(opt.get("cut", .16)))
    if opt.get("smooth", "1") != "0":                                                   # 살결을 고르게 (--smooth=0이면 건너뛴다)
        keep = np.clip(nd.gaussian_filter((al > .02).astype(float), 3) * 1.5, 0, 1); c, sm = smooth(c, keep, figure(c.round().astype("u1")))
    s = float(np.hypot(*M[:, 0])); chin = (M @ np.r_[pb[152], 1])[1]
    f2 = figure(c.round().astype("u1")); top = np.nonzero(f2)[0].min()
    wid = f2.sum(1); arm = top + np.argmax(wid[top:] > 3 * np.median(wid[int(chin):int(chin) + 40]))     # 팔이 시작하는 줄
    neck = min(arm - 8, chin + .5 * (arm - chin) + 20)
    o, k, c1 = stretch(c, top, chin, neck, toe, float(opt.get("heads", 7.5)), cx)
    nw = float(opt.get("narrow", 1))
    if nw != 1:                                                                         # 몸의 폭을 머리에 맞게 좁힌다 (--narrow=0.86)
        n1 = c1 + (neck - chin) * (1 + k) / 2; o, D = narrow(o, c1, n1, cx, c1 - top, nw)
        print("목 아래의 몸을 가로로 %.2f배로 (어깨의 끝은 가운데에서 %d화소)" % (nw, D))
    Image.fromarray(o.round().astype("u1")).save(out)
    if "steps" in opt:
        os.makedirs(opt["steps"], exist_ok=True); Image.fromarray(c.round().astype("u1")).save(os.path.join(opt["steps"], "pasted.png"))
        np.savez(os.path.join(opt["steps"], "marks.npz"), body=pa, face=pb, M=M)
    print("얼굴 사진의 배율 %.4f, 돌림 %.2f도, 목의 살빛 보정(RGB) %s" % (s, np.degrees(np.arctan2(M[1, 0], M[0, 0])), np.round(dv, 1)))
    print("정수리 %d, 턱 %.0f, 목 %.0f, 팔 %d, 발끝 %d: 키는 머리 높이의 %.2f배에서 %.2f배로 (머리 %.3f배)" % (top, chin, neck, arm, toe, (toe - top) / (chin - top), (toe - top) / (c1 - top), k))


if __name__ == "__main__":
    main()
