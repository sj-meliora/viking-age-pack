#!/usr/bin/env python3
"""귀, 땋은 머리, 머리띠의 색을 밝기의 단계마다 맞춘다.

python3 rankcurve.py <설정> <머리 폴더> <영상의 장 폴더> <glb 폴더> <게임 그림 폴더> <gain.npz> [--zones=ear,braid,band] [--measure] [--reset <angle.npz>]

귀와 땋은 머리는 접힌 곳이 많아서 게임과 영상의 자리가 1~2 mm만 어긋나도 그늘과 밝은 곳이 뒤바뀐다. 자리마다 되먹이면 그 어긋남이 얼룩으로 찍힌다.
그래서 자리를 견주지 않고, 두 그림에서 밝기의 순위가 같은 화소끼리 견주어 "이 밝기에는 이 색을 곱한다"는 곡선 하나를 조각마다 얻는다.
gain.npz의 <조각>.knot(텍스처의 밝기, 2의 거듭제곱)와 <조각>.curve(단계마다 세 색에 곱할 2의 거듭제곱)에 쌓고, export.tone이 그 조각에만 곱한다.
--reset: 귀 자리에 쌓인 자리마다의 배율을 고르게 펴고, 각도의 지도에서 귀를 비운다. 처음 한 번만 한다.
설정: turn.rankcurve.<조각> = {tex skin이나 hair, box 텍스처의 네모(1024 기준. 귀는 look.ear의 자리), shots 견줄 게임 그림과 몫, scene, bins, step, limit, level이 all이면 전체의 밝기도 모든 그림의 평균에 맞춘다(없으면 첫 그림. 머리띠는 정면에만 맞추면 옆에서 밝은 파랑이 되었다)}
"""
import os
import sys

import numpy as np
import scipy.ndimage as nd
from PIL import Image

import common
import conf
import ingame
import preview
from paint import texels


def around(cfg, uv):
    """텍스처의 자리(0~1)가 귀의 가운데에서 떨어진 정도. 1이 가장자리."""
    e, o = cfg["look"]["ear"], cfg["look"].get("ear_other", 0); low = uv[..., 1] > .5
    return np.hypot((uv[..., 0] - e[0] - np.where(low, o, 0)) / e[2], (np.minimum(uv[..., 1], 1 - uv[..., 1]) - e[1]) / e[3])


def main():
    a = sys.argv[1:]; cfg = conf.load(a[0]); zones = next((q[8:].split(",") for q in a if q.startswith("--zones=")), list(cfg["turn"]["rankcurve"]))
    for zone in zones: one(cfg, zone, cfg["turn"]["rankcurve"][zone], a)


def one(cfg, zone, o, a):
    head, vid, gdir, shots, gpath = a[1:6]; name = cfg["name"]; ear, box = zone == "ear", np.array(o.get("box", [0, 0, 1, 1])) / 1024; tex = o["tex"]
    where = around if ear else lambda cfg, uv: np.maximum(np.abs(uv[..., 0] * 2 - box[0] - box[2]) / (box[2] - box[0]), np.abs(uv[..., 1] * 2 - box[1] - box[3]) / (box[3] - box[1]))
    W = np.array([.2126, .7152, .0722]); lin, lab = ingame.lin, ingame.lab
    stored = dict(np.load(gpath)); n = stored[tex].shape[0]; g = np.stack(np.meshgrid((np.arange(n) + .5) / n, (np.arange(n) + .5) / n), -1); r = where(cfg, g)
    pr, names, inv = ingame.read_glb(os.path.join(gdir, "%s-day.glb" % name)); cams = np.load(os.environ["CAM"])["P"]; P, _, T, UV, K, _ = preview.load(cfg, head); P = P * 1e3; tools = common.GL(n, n, 1)
    s0 = np.nonzero((K == (0 if tex == "skin" else 1)) & (where(cfg, UV).max(1) < 1.05) & (P[T].mean(1)[:, 2] > 1370))[0]; order = ("skin", "hair", "cloth", "lash", "strand"); base, F0, U0, K0 = 0, [], [], []
    for i, k in enumerate(order): q = pr[k]; F0.append(q["t"] + base); U0.append(q["uv"][q["t"]] if q["uv"] is not None else np.zeros((len(q["t"]), 3, 2))); K0.append(np.full(len(q["t"]), i)); base += len(q["v"])
    F0, U0, K0 = np.concatenate(F0), np.concatenate(U0), np.concatenate(K0); s1 = np.nonzero((K0 == order.index(tex)) & (where(cfg, U0).max(1) < 1.05))[0]; kind = np.isin(K0, (1, 4)).astype(int); tB, tG = texels(tools, UV[s0], n), texels(tools, U0[s1], n)
    raw = lin(np.asarray(Image.open(os.path.join(head, tex + ".png")).convert("RGB")).astype("f4") / 255) @ W; f = raw.shape[0] // n; raw = np.log2(raw.reshape(n, f, n, f).mean((1, 3)) + 1e-3)
    hair = lambda p: np.asarray(Image.open(p).convert("RGBA")); bins = o["bins"]; q = np.linspace(0, 1, bins + 1); G, Kn, w_ = np.zeros((bins, 3)), np.zeros(bins), 0; first = None          # 전체의 밝기는 첫 그림에서만 맞춘다. 각도마다 다른 밝기는 각도의 지도(angle.py)가 맡는다
    for sh, share in o["shots"].items():
        fr = cfg["turn"]["ingame"]["shots"][sh]; gl = common.GL(); gl.texture("hair", hair(os.path.join(head, "hair.png"))); rc, rw = ingame.view(gl, common.proj(P, cams[fr]), T, UV, K, s0, tB, lin(common.frame(vid, fr) / 255), 1 / cams[fr][3])
        z = ingame.Shot(os.path.join(shots, "%s-%s.png" % (o["scene"], sh))); gl = common.GL(z.w, z.h); gl.texture("hair", hair(os.path.join(gdir, "%s-hair.png" % name))); Q = z.project(np.concatenate([z.pose(names, inv, pr[k]) for k in order])); mm = np.median(Q[:, 2]) / (z.h / 2 / np.tan(np.radians(z.d["fov"]) / 2)); gc, gw = ingame.view(gl, Q, F0, U0, kind, s1, tG, z.im, mm)
        on = (rw * gw > .3) & (r < .95); v, t, b = rc[on], gc[on], raw[on]
        if len(v) < 200: print(sh, zone, "거의 안 보임"); continue
        i, j = np.argsort(v @ W), np.argsort(t @ W); m = len(i); e = [np.s_[int(q[k] * m):int(q[k + 1] * m)] for k in range(bins)]; A, B = np.array([v[i[k]].mean(0) for k in e]), np.array([t[j[k]].mean(0) for k in e])
        print("%-5s %-8s %d점, 밝기마다의 색 차이(ΔE) 평균 %.1f\n   영상 %s\n   게임 %s" % (zone, sh, m, np.linalg.norm(lab(A) - lab(B), axis=1).mean(), lab(A)[::2].round(0).astype(int).tolist(), lab(B)[::2].round(0).astype(int).tolist()))
        d = np.log2((A + 3e-3) / (B + 3e-3)); first = d.mean() if first is None else first; G += share * (d if o.get("level") == "all" else d - d.mean() + first); Kn += share * np.quantile(b, (q[1:] + q[:-1]) / 2); w_ += share
    if "--measure" in a: return
    G = nd.gaussian_filter1d(G / w_, .7, axis=0, mode="nearest") * o["step"]; Kn /= w_
    if zone + ".knot" in stored: G = G + np.stack([np.interp(Kn, stored[zone + ".knot"], stored[zone + ".curve"][:, c]) for c in range(3)], 1)
    G = np.clip(G, -o["limit"], o["limit"]); stored[zone + ".knot"], stored[zone + ".curve"] = Kn.astype("f4"), G.astype("f4"); print(zone, "에 곱할 값", (2 ** G).round(2).tolist())
    if ear and "--reset" in a:
        m = np.clip((1.15 - r) / .3, 0, 1)[..., None]; s = stored["skin"].astype("f4"); on = r < 1; s = s * (1 - m) + np.median(s[on], 0) * m; stored["skin"] = s.round().astype("i1")
        p = a[a.index("--reset") + 1]; A = dict(np.load(p)); k = A["skin"].shape[1]; g = np.stack(np.meshgrid((np.arange(k) + .5) / k, (np.arange(k) + .5) / k), -1); A["skin"] = A["skin"] * (1 - np.clip((1.15 - where(cfg, g)) / .3, 0, 1)[None, ..., None]).astype("f4"); np.savez_compressed(p, **A)
    np.savez_compressed(gpath, **stored)


if __name__ == "__main__":
    main()
