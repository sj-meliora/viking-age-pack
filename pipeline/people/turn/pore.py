#!/usr/bin/env python3
"""얼굴의 잔결(눈썹의 털, 살결, 입술의 주름, 이마의 잔머리)을 가까이서 찍은 사진에서 옮긴다.

실행: python3 pipeline/people/turn/pore.py <설정.json> <모형 폴더> <시험대 폴더>      (bib.py 다음, 여러 번 해도 된다)

영상은 얼굴 1 mm에 두 화소뿐이라, 영상에서 칠한 눈썹은 번진 얼룩이고 살은 밀랍처럼 매끈하다. 사진은 1 mm에 다섯 화소다. 사진을 그대로 덧칠하면 넓은 색이
영상과 조금씩 달라서 가장자리에 테가 선다. 그래서 사진과 모형을 같은 크기로 그려 놓고, 정한 폭보다 가는 무늬만 바꿔 넣는다. 넓은 색은 모형의 것이 그대로 남는다.
자리가 조금 어긋나면 눈썹이 겹쳐 보이므로, 두 그림의 어긋남을 먼저 매끄러운 흐름으로 재서 맞춘다.
설정: turn.pore = band 바꿔 넣는 무늬의 폭(mm), face [섞기 시작하는 정면의 정도, 다 쓰는 정도], shift 어긋남의 한계(mm), amount 세기, limit 밝기 비의 한계(2의 거듭제곱), eye 눈에서 비워 두는 거리(mm),
root 옆이마를 덮은 머리카락 {line 머리카락이 살을 다 덮기 시작하는 선(사진의 화소), in 그 안쪽으로 번지는 폭(mm), skin 사진의 그늘을 재는 살의 띠 [선에서 안쪽으로 시작, 끝](mm), wide 그늘을 번지게 하는 폭(mm), lay 머리카락의 자리라고 적는 [선에서 다 찰 때까지의 폭(mm), 몫], face 정면의 정도 [시작, 끝], ear 비워 둘 귀의 타원들 [x, y, 가로, 세로]},
rim 턱선의 둘레에서 튀는 밝기를 고르는 [폭(mm), 둘레의 평균을 내는 폭(mm), 이 높이(사진의 화소) 아래에서만]
"""
import os
import sys

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import conf  # noqa: E402
import score  # noqa: E402
from common import GL, proj, cams  # noqa: E402
from paint import texels  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["pore"]; P, T, UV, K, eye = score.load(cfg, work); P = P * (1e3 if np.abs(P).max() < 10 else 1)
    cam = np.load(os.path.join(out, cams(out)) if "CAM" not in os.environ else os.environ["CAM"])["P"][0]; M = np.array(cfg["ribbon"]["head"]["photo2frame"], float); Mi = np.linalg.inv(M[:, :2])
    photo = np.asarray(Image.open(os.path.join(ROOT, cfg["ribbon"]["photo"])).convert("RGB")).astype("f4"); h, w = photo.shape[:2]; mm = cam[3] / M[0, 0]      # 사진의 1 mm가 몇 화소인지
    f = os.path.join(work, "skin.png"); img = np.asarray(Image.open(f).convert("RGBA")).astype("f4"); n = img.shape[0]

    def at(X):
        q = proj(X, cam); return np.concatenate([(q[:, :2] - M[:, 2]) @ Mi.T, q[:, 2:] / M[0, 0]], 1)
    Q = at(P); gl = GL(w, h)
    for nm in ("skin", "hair"): a = np.asarray(Image.open(os.path.join(work, nm + ".png")).convert("RGBA")).copy(); a[..., 3] = 255 if nm == "skin" else a[..., 3]; gl.texture(nm, a)
    u_ = (K == 0) | (K >= 3); bare = np.array(gl.shade(Q, T[u_], UV[u_], K[u_], eye=eye)[0]).astype("f4")      # 덧댄 머리카락을 뺀 살만의 그림
    mine = np.asarray(gl.shade(Q, T, UV, K, eye=eye)[0]).astype("f4"); tid, bw = gl.ids_of(Q, T, UV, K); kind = np.where(tid >= 0, K[np.maximum(tid, 0)], -1); dep = np.where(tid >= 0, (Q[T[np.maximum(tid, 0)]][..., 2] * bw).sum(-1), -1e6); face = kind == 0

    # 어긋남: 살의 굴곡과 눈썹, 입술이 남도록 조금만 흐려서, 넓은 밝기를 뺀 두 그림의 흐름을 잰다
    def flat(a): g = np.log2(a @ np.array([.3, .59, .11], "f4") + 8); return nd.gaussian_filter(g, .35 * mm) - nd.gaussian_filter(g, 6 * mm)
    u8 = lambda a: np.clip(a * 160 + 128, 0, 255).astype("u1"); d = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM); d.setFinestScale(1); fl = d.calc(u8(flat(mine)), u8(flat(photo)), None); s = 4 * mm
    # 매끈한 살에서는 흐름을 믿을 수 없다. 눈썹, 눈, 콧날, 입술처럼 무늬가 또렷한 곳에서만 재고 그 사이를 잇는다
    g = flat(mine); e = nd.gaussian_filter(sum(nd.sobel(g, i) ** 2 for i in (0, 1)), 1.5 * mm); r = np.linalg.norm(fl, axis=-1); on = nd.binary_erosion(face, iterations=int(mm)) & (r < 3 * mm); wt = on * np.minimum(e / np.percentile(e[on], 90), 1) ** 2 + 1e-5 * on
    den = np.maximum(nd.gaussian_filter(wt, s), 1e-9); fl = np.stack([nd.gaussian_filter(fl[..., i] * wt, s) / den for i in range(2)], -1).astype("f4"); r = np.linalg.norm(fl, axis=-1, keepdims=True); fl *= np.minimum(1, o["shift"] * mm / np.maximum(r, 1e-6)); print("사진과의 어긋남(mm): 가운데 %.2f, 90%% %.2f" % tuple(np.percentile(r[on] / mm, [50, 90])))
    y, x = np.mgrid[:h, :w].astype("f4"); photo = cv2.remap(photo, x + fl[..., 0].astype("f4"), y + fl[..., 1].astype("f4"), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).clip(0, 255)
    A = cfg["atlas"]["skin"]; sk = np.flatnonzero(K == 0); td, bc = texels(GL(n, n, 1), UV[sk], n); ty, tx = np.nonzero(td >= 0); t = sk[td[ty, tx]]; b = bc[ty, tx][..., None]; X = (P[T[t]] * b).sum(1); q = at(X)
    N = np.zeros_like(P); g = np.cross(P[T[sk][:, 1]] - P[T[sk][:, 0]], P[T[sk][:, 2]] - P[T[sk][:, 0]]); [np.add.at(N, T[sk][:, i], g) for i in range(3)]; N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9; nn = (N[T[t]] * b).sum(1); to = -(nn[:, 1] / (np.linalg.norm(nn, axis=1) + 1e-9))
    D = np.zeros((n, n)); C = np.zeros((n, n, 2)); C[ty, tx] = q[:, :2]; step = np.hypot(*(C[ty, np.minimum(tx + 1, n - 1)] - C[ty, tx]).T); step = np.median(step[(to > .8) & (step > 0) & (step < 20)]); print("텍스처 1화소 = 사진 %.2f화소, 얼굴 1 mm = 텍스처 %.2f화소" % (step, mm / step))
    lg = lambda a, k: np.stack([nd.gaussian_filter(np.log2(a[..., i] + 6), k) for i in range(3)], -1); sg = o["band"] * mm; fine = max(.45 * step, .5)
    # 살이 아닌 곳(머리띠, 배경, 눈알)이 번져 들지 않게, 살의 화소끼리만 평균 낸다
    m = nd.binary_erosion(face, iterations=2).astype("f4"); W_ = np.maximum(nd.gaussian_filter(m, sg), 1e-3)[..., None]; low = lambda a: np.stack([nd.gaussian_filter(np.log2(a[..., i] + 6) * m, sg) for i in range(3)], -1) / W_
    dl = (lg(photo, fine) - low(photo)) - (lg(mine, .3) - low(mine)); dl = np.clip(dl, -o["limit"], o["limit"]) * o["amount"]
    ix, iy = np.clip(np.round(q[:, 0] - .5).astype(int), 0, w - 1), np.clip(np.round(q[:, 1] - .5).astype(int), 0, h - 1); near = nd.maximum_filter(dep, 5); seen = q[:, 2] < near[iy, ix] + 3 * mm
    hole = nd.distance_transform_edt(~(kind >= 3)) / mm; rim = nd.distance_transform_edt(m > 0) / mm; k = np.clip((to - o["face"][0]) / (o["face"][1] - o["face"][0]), 0, 1); k = k * k * (3 - 2 * k) * seen * np.clip((hole[iy, ix] - o["eye"]) / 1.5, 0, 1) * np.clip(rim[iy, ix] / 1.5, 0, 1)
    k *= np.clip((o.get("side", 62) - np.abs(X[:, 0] - 4.4)) / 8, 0, 1)      # 귀는 겹친 살이 많아서 조금만 어긋나도 흰 줄이 선다
    ne = A.get("neck"); k = np.where((tx >= ne[0] - 8) & (tx < ne[0] + ne[2] + 8) & (ty >= ne[1] - 8) & (ty < ne[1] + ne[3] + 8), 0, k) if ne else k
    e = np.stack([nd.map_coordinates(dl[..., i], [q[:, 1] - .5, q[:, 0] - .5], order=1) for i in range(3)], 1) * k[:, None]
    if "root" in o:                                          # 옆이마를 덮은 머리카락: 가는 무늬만이 아니라 색까지 사진의 것으로. 영상에서는 살빛과 섞여 얼굴이 넓어 보였다
        r_ = o["root"]; B_ = np.array(r_["line"], float); s_ = np.linspace(0, len(B_) - 1, 600); B_ = np.stack([np.interp(s_, np.arange(len(B_)), B_[:, i]) for i in (0, 1)], 1); c_ = B_.mean(0); dd, ii = cKDTree(B_).query(q[:, :2]); out_ = np.sign(((q[:, :2] - B_[ii]) * (B_[ii] - c_)).sum(1)) * dd / mm
        ear = np.minimum.reduce([np.hypot((q[:, 0] - x_) / a_, (q[:, 1] - y_) / b_) for x_, y_, a_, b_ in r_["ear"]]); w_ = np.clip((out_ + r_["in"]) / r_["in"], 0, 1); w_ = w_ * w_ * (3 - 2 * w_) * np.clip((to - r_["face"][0]) / (r_["face"][1] - r_["face"][0]), 0, 1) * seen * np.clip((ear - 1) / .25, 0, 1) * np.clip((B_[:, 1].max() + 3 * mm - q[:, 1]) / (4 * mm), 0, 1)
        on_ = nd.binary_erosion(face, iterations=3)
        # 사진은 한쪽이 그늘져 있고 모형은 좌우의 밝기를 고른 것이다. 선 안쪽의 살에서 둘의 비를 재어 이어 붙이면 그늘은 남고 머리카락의 짙기만 옮는다
        yy, xx = np.mgrid[:h:4, :w:4]; g4 = np.stack([xx.ravel(), yy.ravel()], 1).astype(float); d4, i4 = cKDTree(B_).query(g4); o4 = (np.sign(((g4 - B_[i4]) * (B_[i4] - c_)).sum(1)) * d4 / mm).reshape(yy.shape); lp, lb = lg(photo, 1.0 * mm)[::4, ::4], lg(bare, 1.0 * mm)[::4, ::4]; a_, b_ = r_["skin"]; mk = ((o4 < -a_) & (o4 > -b_) & on_[::4, ::4]).astype("f4"); z = r_["wide"] * mm / 4; sh_ = np.stack([nd.gaussian_filter((lb - lp)[..., i] * mk, z) for i in range(3)], -1) / np.maximum(nd.gaussian_filter(mk, z), 1e-6)[..., None]; sh_ = np.minimum(sh_.mean(-1, keepdims=True), r_.get("shade", .7)) * np.ones(3); sh_ = cv2.resize(sh_.astype("f4"), (w, h), interpolation=cv2.INTER_LINEAR)
        full = np.clip(lg(photo, fine) + sh_ - lg(bare, .3), -2, 2) * r_.get("amount", 1.0); v_ = np.stack([nd.map_coordinates(full[..., i], [q[:, 1] - .5, q[:, 0] - .5], order=1) for i in range(3)], 1); w_ = w_ * nd.gaussian_filter(nd.binary_erosion(on_, iterations=2).astype("f4"), 2)[iy, ix]; e = e * (1 - w_[:, None]) + v_ * w_[:, None]
        # 옆으로 누운 살(관자놀이)에는 색을 옮기지 않는다. 비스듬히 본 머리카락의 짙기라서 옆에서 보면 검은 덩어리가 된다. 머리카락의 자리라고만 적어 두면 셰이더(skin.gdshader의 dense)가 보는 각도에 따라 짙게 한다
        lay = np.clip(out_ / r_["lay"][0], 0, 1) * np.clip((ear - 1) / .25, 0, 1) * np.clip((B_[:, 1].max() + 3 * mm - q[:, 1]) / (4 * mm), 0, 1) * seen * (kind[iy, ix] == 0); img[ty, tx, 3] = np.maximum(img[ty, tx, 3], 128 + 127 * r_["lay"][1] * lay) if "lay" in r_ else img[ty, tx, 3]; print("머리뿌리: 바꾼 화소 %d, 밝기 비의 가운데 %.2f, 사진의 그늘 왼 %.2f 오른 %.2f" % ((w_ > .5).sum(), np.median(v_[w_ > .5].mean(1)), sh_[850, 660].mean(), sh_[850, 1400].mean()))
    if "rim" in o:                                           # 턱선의 둘레: 사진보다 밝거나 어둡게 튀는 자리만, 둘레의 평균으로 맞춘다. 턱 밑에 밝은 줄이 서 있었다
        J = np.array(cfg["turn"]["jaw"]["line"], float); s_ = np.linspace(0, len(J) - 1, 400); J = np.stack([np.interp(s_, np.arange(len(J)), J[:, i]) for i in (0, 1)], 1); mk = nd.binary_erosion(face & nd.binary_erosion(nd.gaussian_filter(photo @ [.3, .59, .11], .6 * mm) > 62, iterations=int(.6 * mm)), iterations=3).astype("f4"); nb = lambda a, z: np.stack([nd.gaussian_filter(a[..., i] * mk, z) for i in range(3)], -1) / np.maximum(nd.gaussian_filter(mk, z), 1e-3)[..., None]
        rho = nb(np.log2(mine + 6) - np.log2(photo + 6), 1.2 * mm); dv = -np.clip(rho - nb(rho, o["rim"][1] * mm), -.7, .7); near_j = np.exp(-(cKDTree(J).query(q[:, :2])[0] / mm / o["rim"][0]) ** 2); g_ = near_j * np.clip((to - .05) / .25, 0, 1) * seen * nd.gaussian_filter(mk, .8 * mm)[iy, ix] * np.clip((q[:, 1] - o["rim"][2]) / (8 * mm), 0, 1); e = e + np.stack([nd.map_coordinates(dv[..., i], [q[:, 1] - .5, q[:, 0] - .5], order=1) for i in range(3)], 1) * g_[:, None]
    img[ty, tx, :3] = (img[ty, tx, :3] + 6) * 2 ** e - 6
    if "mouth" in o:                                         # 입술 사이의 어두운 안쪽에 칠하지 못하고 남은 살색 조각을 메운다. 게임에서 윗입술 밑에 밝은 줄로 보였다. at: 그림에서 입의 자리[왼, 위, 오른, 아래], dark: 안쪽으로 보는 밝기
        x0, y0, x1, y1 = o["mouth"]["at"]; b_ = img[y0:y1, x0:x1, :3]; d_ = b_ @ [.3, .59, .11] < o["mouth"]["dark"]; lab, m_ = nd.label(nd.binary_closing(d_, iterations=1)); d_ = lab == 1 + np.argmax(nd.sum(d_, lab, range(1, m_ + 1))); h_ = nd.binary_fill_holes(d_); w_ = nd.gaussian_filter(h_.astype("f4"), .7)[..., None] * h_[..., None]; c_ = np.median(b_[d_], 0); fill = h_ & (b_ @ [.3, .59, .11] >= o["mouth"]["dark"]); b_[nd.binary_dilation(fill, iterations=2) & h_] = c_; print("입 안: 메운 화소 %d" % fill.sum())
    Image.fromarray(img.round().clip(0, 255).astype("u1")).save(f); print("바꾼 화소 %d, 결의 세기(가운데) %.3f" % ((k > .5).sum(), np.abs(e[k > .5]).mean()))


if __name__ == "__main__":
    main()
