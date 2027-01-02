#!/usr/bin/env python3
"""rig.npz의 모델을 자세마다 굽혀서 그린다. 옷을 입은 모습만 그린다.

실행: python3 pipeline/people/posed.py <설정.json> <출력 폴더> <그림> [방향,...] [가운데 z] [보이는 높이] [칸의 너비] [--clip=이름:프레임,...]
--clip이 없으면 쉬는 자세(A)를 그린다.
"""
import os
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conf  # noqa: E402
import preview as PV  # noqa: E402
import raster as R  # noqa: E402
from cloth_texture import weld_normals  # noqa: E402
from texture import lin, srgb  # noqa: E402


def lbs(v, j, w, D):
    """게임과 같은 변형(linear blend skinning). D: 뼈마다의 변환."""
    p = np.einsum("nkij,nj->nki", D[j][..., :3, :3], v) + D[j][..., :3, 3]
    return (p * w[..., None]).sum(1)


class Model:
    """옷을 입은 모델의 면과 무늬 좌표. preview.load와 같은 면을 고른다."""
    def __init__(self, cfg, out, show="shod"):
        f = os.path.join(out, "skin.npz")
        self.r = np.load(f if os.path.exists(f) else os.path.join(out, "rig.npz"))
        z = self.r
        self.names = [str(n) for n in z["names"]]; self.rest = z["rest"]
        keys = []; P, N, TT, UV, K, C = PV.load(cfg, out, keys, show)      # preview가 이어 붙인 부품의 차례
        self.keys, self.T, self.UV, self.K, self.C = keys, TT, UV, K, C
        self.v = np.concatenate([z[k + ".v"] for k in keys]).astype(float)
        self.j = np.concatenate([z[k + ".j"] for k in keys]).astype(int); self.w = np.concatenate([z[k + ".w"] for k in keys]).astype(float)
        assert len(self.v) == len(P)
        # 입 안쪽처럼 preview가 빼는 면은 T에 이미 없다
        self.n0 = weld_normals(self.v, TT)

    def geometry(self, D=None):
        if D is None:
            return [self.v, self.n0, self.T, self.UV, self.K, self.C]
        v = lbs(self.v, self.j, self.w, D)
        n = np.einsum("nkij,nj->nki", D[self.j][..., :3, :3], self.n0); n = (n * self.w[..., None]).sum(1)
        return [v, n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-9), self.T, self.UV, self.K, self.C]


def textures(out):
    tex = []
    for f in ("skin.png", "hair.png", "cloth.png", "limb.png"):
        if not os.path.exists(os.path.join(out, f)):
            tex.append(np.zeros((2, 2, 4), np.float32)); continue       # 자리만 채운다: 재질의 번호와 그림의 차례가 어긋나지 않게
        a = np.asarray(Image.open(os.path.join(out, f)).convert("RGBA"), np.float32) / 255
        tex.append(np.dstack([lin(a[..., :3]), a[..., 3] if f == "hair.png" else np.ones(a.shape[:2])]))
    return tex


def one(a):
    return PV.shade((a[0], TEX) + a[1:])


def main():
    global TEX
    clip = next((a[7:] for a in sys.argv if a.startswith("--clip=")), "")
    av = [a for a in sys.argv if not a.startswith("--")]; show = next((a[7:] for a in sys.argv if a.startswith("--show=")), "shod")
    cfg = conf.load(av[1]); out = av[2]
    yaws = [float(a) for a in av[4].split(",")] if len(av) > 4 else [0, 90, 180]
    zc, hh, w = (float(a) for a in (av[5:8] if len(av) > 7 else (0.86, 1.80, 600)))
    M = Model(cfg, out, show); TEX = textures(out)
    poses = [None]
    if clip:
        nm, fr = clip.split(":")
        a = np.load(os.path.join(out, "motion.npz"))[nm]      # (프레임, 뼈, 4, 4): 쉬는 자세에서의 변환
        poses = [a[int(f) % len(a)] for f in fr.split(",")]
    W, H = int(w), int(w * 1.25)
    jobs = [(M.geometry(D), y, zc, hh, W, H) for D in poses for y in yaws]
    with Pool(4) as p:
        ims = p.map(one, jobs)
    n = len(yaws) if len(poses) > 1 or len(yaws) <= 4 else 3
    ims += [np.full_like(ims[0], 255)] * (-len(ims) % n)
    Image.fromarray(np.concatenate([np.concatenate(ims[i:i + n], 1) for i in range(0, len(ims), n)], 0)).save(av[3], quality=90)


if __name__ == "__main__":
    main()
