#!/usr/bin/env python3
"""도는 영상의 색을 얼굴과 머리카락에 입힌다. 텍스처의 화소마다, 그 자리를 가장 정면으로 본 장의 색을 가져온다.

실행: python3 pipeline/people/turn/paint.py <설정.json> <모형 폴더> <시험대 폴더>

영상은 왼쪽 옆까지만 돌므로 오른쪽은 왼쪽을 거울로 쓴다. 첫 장은 정면의 큰 그림(6.2 화소/mm)과 같은 그림이라 그것을 읽는다. 영상에서
보이지 않는 곳(뒤통수, 정수리 뒤)은 전의 텍스처를 두고, 이어지는 곳의 색에 맞춘다. 결과: skin.png, hair.png, tex.npz를 고쳐 쓴다
"""
import sys

import numpy as np
from PIL import Image

from common import GL, H, ROOT, W, cams, frame, matte, nd, os, proj, rot, signed
import conf
import raster as R

REG = {"fall": (4, 4, 760, 1016), "inner": (772, 4, 248, 236), "knot": (772, 248, 248, 236), "braid": (772, 492, 248, 528)}


def texels(gl, uv, size):
    """텍스처의 화소마다 (삼각형, 무게중심). uv: (삼각형, 3, 2)."""
    q = np.concatenate([uv.reshape(-1, 2) * size, np.zeros((uv.size // 2, 1))], 1); return gl.ids_of(q, np.arange(len(q)).reshape(-1, 3))


def fill(a, ok, n=6):
    """칠한 곳의 둘레로 색을 번지게 해서 이음매를 막는다."""
    i = nd.distance_transform_edt(~ok, return_distances=True, return_indices=True); d, i = i; k = (d > 0) & (d < n); a = a.copy(); a[k] = a[tuple(i[:, k])]; return a


def blur(a, m, s):
    """배경을 섞지 않고 흐린 색."""
    w = nd.gaussian_filter(m.astype("f4"), s) + 1e-4; return np.stack([nd.gaussian_filter(np.where(m, a[..., q], 0), s) / w for q in range(3)], -1).astype("f4")


def fold(img, seen, need):
    """텍스처의 가로줄마다, 보이지 않는 화소를 가장 가까운 보이는 구간에서 거울처럼 접어 가져온다. 가닥이 끊기거나 번지지 않는다."""
    out = img.copy(); s = nd.binary_opening(seen, np.ones((3, 9)))
    for y in np.flatnonzero(need.any(1)):
        yy = y if s[y].sum() > 24 else None
        if yy is None:
            r = np.flatnonzero(s.sum(1) > 24)
            if not len(r): continue
            yy = r[np.abs(r - y).argmin()]
        l, n = nd.label(s[yy]); x = np.flatnonzero(need[y]); on = np.flatnonzero(s[yy]); j = np.clip(np.searchsorted(on, x), 0, len(on) - 1); j2 = np.maximum(j - 1, 0); b = np.where(np.abs(on[j] - x) < np.abs(on[j2] - x), on[j], on[j2]); lab_ = l[b]
        first = np.array([0] + [np.flatnonzero(l == k)[0] for k in range(1, n + 1)]); last = np.array([0] + [np.flatnonzero(l == k)[-1] for k in range(1, n + 1)]); a, z = first[lab_], last[lab_]; w = np.maximum(z - a, 1); d = np.abs(x - b) % (2 * w); d = np.where(d > w, 2 * w - d, d); out[y, x] = img[yy, np.where(x < b, a + d, z - d)]
    return out


def clean(skin, cfg):
    """앞선 텍스처에 밴 배경의 회색을 둘레의 살빛으로 메운다."""
    n = skin.shape[0]; e = np.array(cfg["atlas"]["skin"]["eye"], float) / cfg["atlas"]["skin"]["size"] * n; c = skin[..., :3].astype("f4"); bad = (c[..., 0] - c[..., 2] < 24) & (c.sum(-1) > 210) & (skin[..., 3] < 200); bad[int(e[1]) - 4:int(e[1] + e[2]) + 4, int(e[0]) - 4:int(e[0] + e[2]) + 4] = False
    bad = nd.binary_dilation(nd.binary_opening(bad, iterations=1), iterations=4); g = ~bad & (c.sum(-1) > 60); w = nd.gaussian_filter(g.astype("f4"), 14) + 1e-4
    for q in range(3): f = nd.gaussian_filter(np.where(g, c[..., q], 0), 14) / w; skin[..., q] = np.where(bad, np.clip(f, 0, 255), c[..., q]).astype("u1")


def ear_decal(cfg, b, V, tp, tx, skin, f, f0, Nv):
    """귀는 굴곡이 깊어서 여러 장을 섞으면 겹쳐 보인다. 옆에서 본 한 장을 그대로 비추고, 뒤쪽과 머리카락이 비친 곳은 살빛으로 잇는다."""
    bx = cfg["fit"]["face"]["ear"]; v0 = b["v0"]; body = np.unique(tp.f[tp.group == 0]); core = np.zeros(len(V), bool); i, p, a, sd, z, low, sk = f; n = skin.shape[0]; g = GL(n, n, 1); st, su = tx["skin_t"], tx["skin_uv"]
    for sg in (1, -1):
        X0 = v0 * [sg, 1, 1]; core[:] = False; core[body] = (X0[body, 0] > bx["inner"] - .004) & (X0[body, 1:] > np.array(bx["lo"]) - .003).all(1) & (X0[body, 1:] < np.array(bx["hi"]) + .004).all(1); k = core[st].all(1); tid, bc = texels(g, su[k], n); y, x = np.nonzero(tid >= 0); t = st[k][tid[y, x]]; w = bc[y, x][..., None]; X = (V[t] * w).sum(1) * [sg, 1, 1]; N = (Nv[t] * w).sum(1) * [sg, 1, 1]; m = rot(*p[:3]); q = proj(X * 1e3, p); cs = -(N @ m.T)[:, 1] / (np.linalg.norm(N, axis=1) + 1e-9)
        s = lambda v, o=1: nd.map_coordinates(v, [q[:, 1], q[:, 0]], order=o, mode="nearest"); col = np.stack([s(a[..., c]) for c in range(3)], 1); good = (cs > .05) & (s(sk) > 1.35) & (s(sd) < -3); M = np.zeros((n, n)); M[y[good], x[good]] = 1; w_ = nd.gaussian_filter(M, 10); f_ = np.stack([nd.gaussian_filter(np.where(M > 0, 1, 0) * np.bincount(y[good] * n + x[good], col[good, c], n * n).reshape(n, n), 10) for c in range(3)], -1) / (w_[..., None] + 1e-4); base = np.median(col[good], 0) * .93; h = np.clip(w_ / .08, 0, 1)[..., None]; f_ = f_ * h + base * (1 - h)
        p0, a0, sd0, z0, sk0 = f0[1], f0[2], f0[3], f0[4], f0[6]; q0 = proj(X * 1e3, p0); s0 = lambda v, o=1: nd.map_coordinates(v, [q0[:, 1], q0[:, 0]], order=o, mode="nearest"); c1 = -(N @ rot(*p0[:3]).T)[:, 1] / (np.linalg.norm(N, axis=1) + 1e-9); g0 = (q0[:, 2] < s0(z0, 0) + 1.5) & (s0(sk0) > 1.35) & (s0(sd0) < -2.5); w0 = np.clip((c1 - .45) / .25, 0, 1) * g0; col = col * (1 - w0[:, None]) + np.stack([s0(a0[..., c]) for c in range(3)], 1) * w0[:, None]; good = good | (w0 > .5)
        u = np.maximum(np.clip((cs - .05) / .2, 0, 1) * good, w0); d = np.min([(X[:, 0] - (bx["inner"] - .004)) / .004, np.full(len(X), 1.0)], 0).clip(0, 1) * (skin[y, x, 3] < 200); r = col * u[:, None] + f_[y, x] * (1 - u[:, None]); skin[y, x, :3] = (r * d[:, None] + skin[y, x, :3] * (1 - d[:, None])).clip(0, 255)


def eye_tone(cfg, work, out, skin):
    """눈알의 텍스처를, 가운데에서의 거리마다 영상의 색에 맞춘다(눈꺼풀의 그늘은 셰이더가 따로 그린다)."""
    import score
    P, T, UV, K, e = score.load(cfg, work); cam = np.load(os.path.join(out, cams(out)))["P"]; gl = GL(); a_ = skin.copy(); a_[..., 3] = 255; gl.texture("skin", a_); bins = np.linspace(0, 1.3, 27); num = np.zeros((2, 26, 3)); cnt = np.zeros(26)
    for i in range(0, 90, 6):
        a = frame(os.path.join(out, "f"), i); Q = proj(P * 1e3, cam[i]); im, _ = gl.shade(Q, T, UV, K, eye=e); tid, bc = gl.ids_of(Q, T); m = nd.binary_erosion((tid >= 0) & (K[np.maximum(tid, 0)] > 2), iterations=1); y, x = np.nonzero(m); q = ((UV[tid[y, x]] * bc[y, x][..., None]).sum(1) - e[:2]) / e[2] * 2 - 1; k = (q[:, 1] > -.12) & (q[:, 1] < .42); r = np.linalg.norm(q[k], axis=1); j = np.clip(np.digitize(r, bins) - 1, 0, 25)
        for z, v in enumerate((a, im.astype("f4"))): np.add.at(num[z], j, (v[y[k], x[k]] / 255) ** 2.2)
        np.add.at(cnt, j, 1)
    ok = cnt > 30; g = np.ones((26, 3)); g[ok] = num[0][ok] / num[1][ok]; g = np.stack([np.interp(np.arange(26), np.flatnonzero(ok), g[ok, c]) for c in range(3)], 1); g = nd.gaussian_filter1d(np.clip(g, .4, 2.5), 1, axis=0, mode="nearest"); print("눈의 색: 가운데에서 거리마다 곱할 값", g[::4].mean(1).round(2).tolist())
    n = skin.shape[0]; x0, y0, w = (int(round(v * n)) for v in e); s = np.s_[y0:y0 + w, x0:x0 + w]; yy, xx = np.mgrid[0:w, 0:w]; r = np.hypot((xx + .5) / w * 2 - 1, (yy + .5) / w * 2 - 1); G = np.stack([np.interp(r, (bins[1:] + bins[:-1]) / 2, g[:, c]) for c in range(3)], -1); skin[s][..., :3] = (((skin[s][..., :3] / 255.0) ** 2.2 * G).clip(0, 1) ** (1 / 2.2) * 255).astype("u1"); return skin


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; b = np.load(os.path.join(work, "body_t.npz")); hz = np.load(os.path.join(work, "hair.npz")); tx = dict(np.load(os.path.join(work, "tex.npz")))
    import pose
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); V = b["v"].copy(); u = np.unique(tp.f[tp.group == 0]); V[u] = hz["cap_v"][u]
    # 머리카락 텍스처의 자리: 흘러내린 머리의 겉과 안, 매듭(뒤에서 본 평면), 땋은 머리(둘레, 길이)
    hs = 1024; at = lambda n, q: (np.array(REG[n][:2]) + np.clip(q, 0, 1) * (np.array(REG[n][2:]) - 1) + .5) / hs
    t = hz["fall.t"]; q = hz["fall.uv"][t]; inn = hz["fall.inner"][t].min(1) > .5; tx["fall.uv"] = np.where(inn[:, None, None], at("inner", q), at("fall", q))
    c = np.array([0, .121, 1.58]); kv = hz["knot.v"]; q = np.stack([.5 - (kv[:, 0] - c[0]) / .07, .5 - (kv[:, 2] - kv[:, 2].mean()) / .07], 1); tx["knot.uv"] = at("knot", q[hz["knot.t"]])
    for s in ("braid_l", "braid_r"):
        q = hz[s + ".uv"][hz[s + ".t"]].copy(); m = np.ptp(q[..., 0], axis=1) > .25; lo = q[..., 0] < q[..., 0].max(1, keepdims=True) - .25; q[..., 0] = np.where(m[:, None] & lo, q[..., 0] + 1 / len(cfg["hair"]["braids"]), q[..., 0]); tx[s + ".uv"] = at("braid", q)
    np.savez(os.path.join(work, "tex.npz"), **tx)
    # 가리는 것까지 모두 넣은 모형
    eyes = tp.tris[np.isin(tp.tri_group, (1, 2))]; T0 = tp.tris[tp.tri_group == 0]; T0 = T0[(V[T0][:, :, 2].min(1) > 1.30) & (np.abs(V[T0][:, :, 0]).max(1) < .2)]; P, TT, n = [V], [T0, eyes], len(V)
    for g in ("braid_l", "braid_r", "knot", "fall"): P.append(hz[g + ".v"]); TT.append(hz[g + ".t"] + n); n += len(P[-1])
    P, TT = np.concatenate(P), np.concatenate(TT); cam = np.load(os.path.join(out, cams(out)))["P"]; gl = GL(); F = [i for i in range(0, len(cam), 6)] + [len(cam) - 1]
    big = np.asarray(Image.open(os.path.join(ROOT, cfg["close"]["front"])).convert("RGB"), np.float32); bigl = blur(big, big[..., 0] - big[..., 2] > 12, 15.0); fr = []
    base = None
    for i in F:
        p = cam[i]; a = frame(os.path.join(out, "f"), i); _, _, m = matte(a); Q = proj(P * 1e3, p); tid, bc = gl.ids_of(Q, TT); z = np.where(tid >= 0, (Q[TT[np.maximum(tid, 0)], 2] * bc).sum(-1), 1e9); b_ = [nd.gaussian_filter(a[..., q], 2.0) for q in range(3)]; low = blur(a, m, 6.0); fr.append((i, p, a, signed(m), nd.maximum_filter(z, 3), low, ((b_[0] - b_[1]) / np.maximum(b_[1] - b_[2], 4)).astype("f4")))
    def paint(X, N, kind):
        """자리와 법선마다 [넓게 섞은 색, 가장 정면인 장의 색]과 믿음."""
        num = np.zeros((2, len(X), 3)); den = np.full((2, len(X)), 1e-300); top = np.zeros(len(X)); see = []
        for mir in (False, True):
            f = np.array([-1, 1, 1]) if mir else 1; X_, N_ = X * f, N * f; ok0 = np.ones(len(X), bool) if not mir else X[:, 0] < .004
            for i, p, a, sd, z, low, sk in fr:
                m = rot(*p[:3]); cs = -(N_ @ m.T)[:, 1]; k = np.flatnonzero((cs > .22) & ok0); q = proj(X_[k] * 1e3, p); s = lambda v, o=1: nd.map_coordinates(v, [q[:, 1], q[:, 0]], order=o, mode="nearest")
                g = (q[:, 2] < s(z, 0) + 2.0) & (s(sd) < -np.where(cs[k] < .6, 6.0, 2.6)) & (q[:, 1] < H - 2); k, q = k[g], q[g]; c0 = cs[k] - (.25 if mir else 0) + (.006 if i == 0 and not mir else 0)
                if i == 0 and not mir: xy = [q[:, 1] * 2.5 + 90 + .75, q[:, 0] * 2.5 - 576 + .75]; col = np.stack([nd.map_coordinates(big[..., c] - bigl[..., c], xy, order=1, mode="nearest") for c in range(3)], 1)
                else: col = np.stack([nd.map_coordinates(a[..., c] - low[..., c], [q[:, 1], q[:, 0]], order=1, mode="nearest") for c in range(3)], 1)
                lw = np.stack([nd.map_coordinates(low[..., c], [q[:, 1], q[:, 0]], order=1, mode="nearest") for c in range(3)], 1); full = col + lw
                t_ = nd.map_coordinates(sk, [q[:, 1], q[:, 0]], order=1, mode="nearest"); g = (full[:, 0] - full[:, 2] > 14) & ((kind[k] != 1) | (t_ < 1.75)); k, col, lw, c0 = k[g], col[g], lw[g], c0[g]; see.append((k, lw, col, c0)); top[k] = np.maximum(top[k], c0)      # 배경이 비친 화소는 버린다
        for k, lw, col, c0 in see:
            for e, (v, sh) in enumerate(((lw, 9.0), (col, 400.0))): w = np.exp((c0 - top[k]) * sh) * np.clip((c0 + .05) / .3, .01, 1); num[e, k] += v * w[:, None]; den[e, k] += w
        return num[0] / den[0][:, None], num[1] / den[1][:, None], top
    def apply(img, size, uv, X, N, tone, near=False, mark=False):
        g = GL(size, size, 1); tid, bc = texels(g, uv, size); y, x = np.nonzero(tid >= 0); t, w = tid[y, x], bc[y, x][..., None]; Xt, Nt = (X[t] * w).sum(1), (N[t] * w).sum(1); Nt /= np.linalg.norm(Nt, axis=1)[:, None] + 1e-9
        k = Xt[:, 2] > 1.33; y, x, Xt, Nt = y[k], x[k], Xt[k], Nt[k]; kd = (img[y, x, 3] > 235).astype(int) if mark else np.ones(len(y), int); lo, hi, top = paint(Xt, Nt, kd); c = np.clip((top - .20) / .20, 0, 1); c = c * c * (3 - 2 * c)
        col = np.where((top > .1)[:, None], lo + hi, 0)      # 낮은 결은 여러 장을 넓게 섞고, 잔결은 가장 정면인 장에서 가져온다
        old = img[y, x, :3].astype(float); seen = c > .95
        if near and seen.any():
            m_ = np.zeros((size, size), bool); m_[y[seen], x[seen]] = True; f = np.zeros((size, size, 3)); f[y[seen], x[seen]] = col[seen]; nd_ = np.zeros((size, size), bool); nd_[y[c < 1], x[c < 1]] = True; old = fold(f, m_, nd_)[y, x]
        elif seen.sum() > 100 and tone:                       # 보이지 않는 곳은 전의 색의 평균과 폭을 보이는 곳에 맞춘다
            m0, s0, m1, s1 = old[seen].mean(0), old[seen].std(0), col[seen].mean(0), col[seen].std(0); old = np.clip((old - m0) / s0 * s1 + m1, 0, 255)
            A = np.zeros((4, size, size)); A[3, y[seen], x[seen]] = 1; B = np.zeros((4, size, size)); B[3] = A[3]
            for q in range(3): A[q, y[seen], x[seen]] = col[seen, q]; B[q, y[seen], x[seen]] = old[seen, q]
            f, h = (np.stack([nd.gaussian_filter(v, 40) for v in Z]) for Z in (A, B)); w = f[3][y, x]; g = np.stack([(f[q] - h[q])[y, x] / (w + 1e-3) for q in range(3)], 1); old = np.clip(old + g * np.clip(w / .05, 0, 1)[:, None], 0, 255)
        img[y, x, :3] = (col * c[:, None] + old * (1 - c[:, None])).clip(0, 255); print("칠한 화소 %d, 영상에서 보인 몫 %.2f" % (len(y), seen.mean()), flush=True); return tid >= 0
    skin = np.asarray(Image.open(os.path.join(work, "skin.png")).convert("RGBA")).copy(); st, su = tx["skin_t"], tx["skin_uv"]; Nv = R.vnormals(V, tp.tris[tp.tri_group == 0]); k = V[st][:, :, 2].min(1) > 1.33; clean(skin, cfg); ok = apply(skin, skin.shape[0], su[k], V[st[k]], Nv[st[k]], True, mark=True)
    ear_decal(cfg, b, V, tp, tx, skin, fr[-3], fr[0], Nv)
    hair = np.asarray(Image.open(os.path.join(work, "hair.png")).convert("RGBA").resize((hs, hs))).copy(); ha = hair[..., 3].copy(); hair[REG["inner"][1]:, REG["inner"][0]:, 3] = 255; done = np.zeros((hs, hs), bool)
    tr = lambda g: (hz[g + ".v"][hz[g + ".t"]], R.vnormals(hz[g + ".v"], hz[g + ".t"])[hz[g + ".t"]])
    x, n_ = tr("fall"); done |= apply(hair, hs, tx["fall.uv"][~inn], x[~inn], n_[~inn], True); q = hair[4:1020, 300:548, :3]; a_, b_, w_, h_ = REG["inner"]; hair[b_:b_ + h_, a_:a_ + w_, :3] = np.asarray(Image.fromarray(q).crop((0, 100, 248, 100 + 2 * h_)).resize((w_, h_)), float) * .72      # 안쪽: 겉의 가닥을 어둡게
    done |= apply(hair, hs, tx["fall.uv"][inn], x[inn], n_[inn], False); x, n_ = tr("braid_l"); done |= apply(hair, hs, tx["braid_l.uv"], x, n_, True, True)
    skin = eye_tone(cfg, work, out, skin)
    rgb = fill(hair[..., :3], done); hair[..., :3] = rgb; Image.fromarray(skin).save(os.path.join(work, "skin.png")); Image.fromarray(hair).save(os.path.join(work, "hair.png"))


if __name__ == "__main__":
    main()
