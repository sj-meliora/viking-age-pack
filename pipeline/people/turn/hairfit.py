#!/usr/bin/env python3
"""머리카락의 겉모양을 도는 영상의 모든 각도의 윤곽에 맞추는 매끄러운 옮김을 풀어 설정의 hair.warp에 적는다. hair.py가 그것을 쓴다.

실행: python3 pipeline/people/turn/hairfit.py <설정.json> <모형 폴더> <시험대 폴더>   (hair.py를 warp 없이 돌린 뒤에)
"""
import json
import sys

import numpy as np

from common import GL, ROOT, edge, frame, matte, nd, os, proj, rot, signed
import conf
import crown
import hair
import pose
from shape import spread


def main():
    path = sys.argv[1]; cfg = conf.load(path); work, out = sys.argv[2:4]; tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); hz = np.load(os.path.join(work, "hair.npz"))
    cam = np.load(os.path.join(out, "shape.npz"))["P"]; K = np.arange(0, len(cam), 8); sd = [signed(matte(frame(os.path.join(out, "f"), i))[2]) for i in K]; gl = GL()
    T = tp.tris[tp.tri_group == 0]; V = hz["cap_v"]; T = T[(V[T][:, :, 2].min(1) > 1.36) & (np.abs(V[T][:, :, 0]).max(1) < .2)]; P, TT, kd, n = [V], [T], [np.where(hz["hairy"], np.clip(hz["depth"] / .02, 0, 1), 0) * ("crown" not in cfg["hair"])], len(V)
    for g in ("braid_l", "braid_r", "knot", "fall"): P.append(hz[g + ".v"]); TT.append(hz[g + ".t"] + n); kd.append(np.ones(len(P[-1])) if "crown" not in cfg["hair"] else crown.loose(hz["fall.uv"]) if g == "fall" else np.zeros(len(P[-1]))); n += len(P[-1])
    P0, T, wt = np.concatenate(P), np.concatenate(TT), np.concatenate(kd); o = cfg["turn"].get("hairfit", {}); s = o.get("radius", .021); h = P0[wt > .5]; h = h[(h[:, 2] > 1.38) & (h[:, 0] > -.003)]; C = spread(h, o.get("step", .020)); nb = len(C); co = np.zeros((nb, 3))
    basis = lambda X: np.exp(-(((np.abs(X * [1, 0, 0]) + X * [0, 1, 1])[:, None] - C[None]) ** 2).sum(-1) / (2 * s * s)); hold = basis(h[(h[:, 2] < 1.41)][::9]); S0 = hold.T @ hold * .3
    for it in range(7):
        X = P0 + hair.warp(P0, {"at": C, "move": co, "radius": s}) * wt[:, None]; AA = np.zeros((3 * nb, 3 * nb)); bb = np.zeros(3 * nb); rs = []; ct = co.T.reshape(-1)
        for j, i in enumerate(K):
            p = cam[i]; tid, bc = gl.ids_of(proj(X * 1e3, p), T); x, y, n_ = edge(tid); t, b = T[tid[y, x]], bc[y, x]; w = (wt[t] * b).sum(1); Z = (X[t][:, :, 2] * b).sum(1); k = (w > .3) & (Z > 1.42)
            x, y, n_, t, b, w = x[k], y[k], n_[k], t[k], b[k], w[k]; r = -nd.map_coordinates(sd[j], [y, x], order=1) / p[3]; k = np.abs(r) < 22; x, y, n_, t, b, w, r = x[k], y[k], n_[k], t[k], b[k], w[k], r[k]; rs.append(r)
            q = (P0[t] * b[..., None]).sum(1); f = basis(q); m = rot(*p[:3]); d = n_[:, :1] * m[0] - n_[:, 1:] * m[2]; g = np.clip(q[:, 0] / .010, -1, 1); c = np.sqrt(1 / np.maximum(1, np.abs(r) / 4)) * .5
            J = np.concatenate([f * (d[:, 0] * g * w * c)[:, None], f * (d[:, 1] * w * c)[:, None], f * (d[:, 2] * w * c)[:, None]], 1); AA += J.T @ J; bb += J.T @ (r * c + J @ (ct * 1e3))
        for a in range(3): AA[a * nb:(a + 1) * nb, a * nb:(a + 1) * nb] += S0 * 4
        AA[np.arange(nb), np.arange(nb)] += np.where(C[:, 0] < .012, 1e4, 0)      # 가운데는 옆으로 움직이지 않는다
        co = (np.linalg.solve(AA + np.eye(3 * nb) * o.get("keep", 3), bb) / 1e3).reshape(3, nb).T; r = np.abs(np.concatenate(rs)); print("%d 머리카락의 윤곽 중앙 %.2f, 90%% %.2f mm, 가장 큰 옮김 %.1f mm" % (it, np.median(r), np.percentile(r, 90), 1e3 * np.linalg.norm(X - P0, axis=1).max()), flush=True)
    f = "%s-hair-warp.npz" % cfg["name"]; np.savez_compressed(os.path.join(ROOT, "pipeline", "characters", f), at=C.astype("f4"), move=co.astype("f4"), radius=s); c = json.load(open(path)); c["hair"]["warp"] = f; open(path, "w").write(json.dumps(c, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
