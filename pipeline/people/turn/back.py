#!/usr/bin/env python3
"""머리의 뒤와 정수리를 칠한다. 도는 영상은 정면에서 왼쪽 옆까지라서 뒤가 없고, 그대로 두면 정수리가 녹은 듯 뭉개지고 매듭이 납작한 조각으로 보인다.

실행: python3 pipeline/people/turn/back.py <설정.json> <모형 폴더> <영상 폴더>      (paint.py 다음)

1. 옷 입은 뒷모습의 그림을 뒤에서 비춘다: 뒤통수, 땋은 머리의 끝, 매듭, 흘러내린 머리. 줄마다 그림과 모형의 머리카락의 폭을 맞춰서 배경이
   묻지 않게 한다. 그림은 한 화소가 1.1 mm라서, 가닥의 방향을 따라 흐르는 잔결을 얹는다.
2. 흘러내린 머리의 옆은 뒤에서 비추면 가닥이 눌린다. 겉면을 따라 잰 길이로 옮기고, 그림의 가장자리에 닿으면 거울처럼 되돌아온다.
3. 정수리는 어느 그림에도 바로 보이지 않는다. 가르마에서 땋은 머리로, 가마에서 둘레로 흐르는 가닥을 새로 그리고, 색과 명암의 폭은 잘
   보이는 둘레에 맞춘다. 둘레의 색을 접어 올리면 땋은 머리까지 접혀 들어가 검은 구멍과 소용돌이가 생겼다.
색은 옆머리에서 영상과 겹치는 곳의 평균에 맞춘다. 영상의 어느 장에서든 똑바로 보이는 곳은 다시 칠하지 않는다(watched).
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import GL, ROOT, cams, proj, rot  # noqa: E402
import conf  # noqa: E402
import raster as R  # noqa: E402
from paint import REG, fill, texels  # noqa: E402

IM = (2304, 1728)
smooth = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a + 1e-9), 0, 1))


def grain(I, o):
    """가닥의 방향을 따라 흐르는 잔결: 밝기의 기울기로 방향을 찾고, 그 방향으로 노이즈를 끈다."""
    L = I.mean(-1); gy, gx = np.gradient(nd.gaussian_filter(L, 1.5)); f = lambda v: nd.gaussian_filter(v, o["orient"]); a = 0.5 * np.arctan2(2 * f(gx * gy), f(gx * gx) - f(gy * gy)) + np.pi / 2
    n = np.random.default_rng(5).standard_normal(L.shape); yy, xx = np.mgrid[:L.shape[0], :L.shape[1]].astype("f4"); dx, dy = np.cos(a), np.sin(a); s = np.where(dy < 0, -1, 1); dx, dy = dx * s, dy * s; out = n.copy()
    for d in (1, -1):
        x, y = xx.copy(), yy.copy()
        for _ in range(o["steps"]):
            i, j = np.clip(y.round().astype(int), 0, L.shape[0] - 1), np.clip(x.round().astype(int), 0, L.shape[1] - 1); x += d * dx[i, j]; y += d * dy[i, j]; i, j = np.clip(y.round().astype(int), 0, L.shape[0] - 1), np.clip(x.round().astype(int), 0, L.shape[1] - 1); out += n[i, j]
    out = nd.gaussian_filter(out, .6); out -= nd.gaussian_filter(out, 5); return out / out.std()


def texels_of(Q, T, n):
    return GL(n, n, 1).ids_of(Q, T)


def watched(X, N, P, TT, cam):
    """영상의 어느 장에서든 이 자리를 얼마나 똑바로 보는지(0..1). 오른쪽은 왼쪽을 뒤집어 본다."""
    gl = GL(); best = np.zeros(len(X), "f4")
    for p in cam:
        R_ = rot(*p[:3]); q = proj(P * 1e3, p); tid, bc = gl.ids_of(q, TT); z = np.where(tid >= 0, (q[TT[np.maximum(tid, 0)], 2] * bc).sum(-1), 1e9); z = nd.maximum_filter(np.where(z > 1e8, -1e3, z), 3)
        for f in (1, -1):
            m = np.array([f, 1, 1]); c = -(N * m) @ R_[1]; k = np.flatnonzero(c > best); a = proj(X[k] * m * 1e3, p); v = a[:, 2] < nd.map_coordinates(z, [a[:, 1], a[:, 0]], order=0, mode="constant", cval=-1e3) + 3; best[k[v]] = c[k[v]]
    return best


def soft(y, x, v, size, s):
    """텍스처 위에서 흐리게 한다. 칠하지 않는 곳은 섞지 않는다."""
    A, M = np.zeros((size, size), "f4"), np.zeros((size, size), "f4"); A[y, x] = v; M[y, x] = 1; return (nd.gaussian_filter(A, s) / (nd.gaussian_filter(M, s) + 1e-4))[y, x]


def main():
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["back"]; h = cfg["height"]; J = conf.joined(cfg); crown = "crown" in cfg["hair"]; import pose
    hz = np.load(os.path.join(work, "hair.npz")); tx = np.load(os.path.join(work, "tex.npz")); b = np.load(os.path.join(work, "body_t.npz")); tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"]))
    V = b["v"].copy(); u = np.unique(tp.f[tp.group == 0]); V[u] = hz["cap_v"][u]; T0 = tp.tris[tp.tri_group == 0]; T0 = T0[(V[T0][:, :, 2].min(1) > 1.0) & (np.abs(V[T0][:, :, 0]).max(1) < .2)]
    P, TT, own, n = [V], [T0], [np.zeros(len(T0), int)], len(V)
    for i, g in enumerate(("fall", "braid_l", "braid_r", "knot")): P.append(hz[g + ".v"]); TT.append(hz[g + ".t"] + n); own.append(np.full(len(hz[g + ".t"]), i + 1)); n += len(P[-1])
    P, TT, own = np.concatenate(P), np.concatenate(TT), np.concatenate(own); cam = np.load(os.path.join(out, cams(out)))["P"][::15]; new_ = lambda X, N: 1 - smooth(watched(X, N, P, TT, cam), *o["watched"])
    # 그림: 머리 둘레를 잘라 키우고 잔결을 얹는다. 머리카락은 아마(잿빛)와 어깨끈(붉음)보다 노랗다
    U = o["up"]; x0, y0, x1, y1 = o["crop"]; im = Image.open(os.path.join(ROOT, cfg["turn"]["back"]["image"])).convert("RGB").crop((x0, y0, x1, y1)); a = np.asarray(im, "f4"); f = nd.gaussian_filter(a, (1.5, 1.5, 0)); d1, d2 = f[..., 0] - f[..., 1], f[..., 1] - f[..., 2]
    raw = (d2 > o["yellow"]) & (d1 < d2 * 1.6 + 6); m = nd.binary_opening(raw, iterations=2); l, k = nd.label(m); m = nd.binary_fill_holes(l == 1 + np.argmax(np.bincount(l.ravel())[1:]))
    # 가닥 사이로 보이는 옷은 둘레 머리카락의 어두운 색으로 메운다
    lo = smooth(np.arange(len(a)) / len(a), .5, .68)[:, None]; ok = nd.binary_erosion(raw & (d2 > o["yellow"] + (o["pure"][0] - o["yellow"]) * lo) & (f.mean(-1) > o["pure"][1] * lo), iterations=1); c = None
    for s_ in (24, 9, 4): w = nd.gaussian_filter(ok.astype("f4"), s_); v = np.stack([nd.gaussian_filter(np.where(ok, a[..., q], 0), s_) for q in range(3)], -1) / (w[..., None] + 1e-5); e = np.clip(w / .2, 0, 1)[..., None]; c = v if c is None else c * (1 - e) + v * e
    w = nd.gaussian_filter((~nd.binary_dilation(ok, iterations=1)).astype("f4"), 1)[..., None]; dk = o["gap"] + (.97 - o["gap"]) * smooth(np.arange(len(a)) / len(a), .50, .64)[:, None, None]; a = a * (1 - w) + c * dk * w; im = Image.fromarray(a.clip(0, 255).astype("u1"))
    I = np.asarray(im.resize(((x1 - x0) * U, (y1 - y0) * U), Image.LANCZOS), "f4"); g_ = grain(I, o["grain"]); I = (I * (1 + o["grain"]["amount"] * np.clip(g_, -2.5, 2.5))[..., None]).clip(0, 255)
    scr = lambda X: (lambda q: np.stack([(q[:, 0] - x0) * U, (q[:, 1] - y0) * U, q[:, 2] * 1e3], 1))(R.project(J(X), "back", *IM, h)); Q = scr(P); gl = GL((x1 - x0) * U, (y1 - y0) * U, 1); tid, bc = gl.ids_of(Q, TT); z = np.where(tid >= 0, (Q[TT[np.maximum(tid, 0)], 2] * bc).sum(-1), 1e9); hv = np.zeros(len(P)); hv[:len(V)] = hz["hairy"]
    hairpx = (tid >= 0) & ((own[np.maximum(tid, 0)] > 0) | ((hv[TT[np.maximum(tid, 0)]] * bc).sum(-1) > .5)); mu = np.asarray(Image.fromarray(m).resize(hairpx.shape[::-1])) > 0
    def span(M):
        r = np.flatnonzero(M.sum(1) > 12); l_ = np.array([np.flatnonzero(M[i])[0] for i in r], float); r_ = np.array([np.flatnonzero(M[i])[-1] for i in r], float); i = np.arange(M.shape[0]); return r[0], nd.gaussian_filter1d(np.interp(i, r, l_), 5 * U), nd.gaussian_filter1d(np.interp(i, r, r_), 5 * U)
    ta, la, ra = span(hairpx); tb, lb, rb = span(mu); print("정수리의 줄: 모형 %d, 그림 %d (한 줄 %.2f mm), 폭의 비 중앙값 %.2f" % (ta, tb, 1e3 * h / (R.SPAN * IM[1] * U), np.median(((rb - lb) / (ra - la))[ta + 20:])))
    # 길이 맞추기: 그림의 머리끝(가닥이 성기어지는 줄)을 모형의 머리끝에 놓는다
    cov = nd.gaussian_filter1d((raw & m).sum(1).astype(float), 4); full = np.median(cov[int(.45 * len(cov)):int(.62 * len(cov))]); bb = U * (len(cov) - 1 - int(np.argmax(cov[::-1] > o["ends"] * full))); ba = int(np.flatnonzero(hairpx.sum(1) > 12)[-1]); r0 = scr(np.array([[0, .1, o["below"]]]))[0, 1]; print("머리끝의 줄: 모형 %d, 그림 %d (%.0f mm)" % (ba, bb, (ba - bb) * 1e3 * h / (R.SPAN * IM[1] * U)))
    def look(X, px=None):
        """겉면의 자리에서 그림의 색. px를 주면 가로 자리는 그 값(화소)을 쓴다."""
        q = scr(X); x = q[:, 0] if px is None else px; r = np.clip(q[:, 1], 0, I.shape[0] - 1); i = r.astype(int); c, hw = (la[i] + ra[i]) / 2, (ra[i] - la[i]) / 2; t = np.clip((x - c) / hw, -1, 1) * o["inset"]; ri = np.clip(np.where(r > r0, r0 + (r - r0) * (bb - r0) / (ba - r0), r + (tb - ta + 3 * U) * smooth(-r, -(ta + 60 * U), -ta)), 0, I.shape[0] - 1); i = ri.astype(int); xi = (lb[i] + rb[i]) / 2 + t * (rb[i] - lb[i]) / 2
        return np.stack([nd.map_coordinates(I[..., k], [ri, xi], order=1, mode="nearest") for k in range(3)], 1), q
    def at(uv, size, X, N):
        t_, w = texels(GL(size, size, 1), uv, size); y, x = np.nonzero(t_ >= 0); t = t_[y, x]; w = w[y, x][..., None]; p, n_ = (X[t] * w).sum(1), (N[t] * w).sum(1); return y, x, p, n_ / (np.linalg.norm(n_, axis=1)[:, None] + 1e-9), t
    seen = lambda q: q[:, 2] < nd.map_coordinates(nd.maximum_filter(np.where(z > 1e8, -1e3, z), 3), [q[:, 1], q[:, 0]], order=0, mode="nearest") + 3
    skin = np.asarray(Image.open(os.path.join(work, "skin.png")).convert("RGBA")).copy(); hair = np.asarray(Image.open(os.path.join(work, "hair.png")).convert("RGBA")).copy(); S, HS = skin.shape[0], hair.shape[0]
    st, su = tx["skin_t"], tx["skin_uv"]; k = (hz["hairy"][st].min(1) > .5) & (V[st][:, :, 2].min(1) > 1.45); st, su = st[k], su[k]; Nc = R.vnormals(V, tp.tris[tp.tri_group == 0]); Nc = np.where(np.isfinite(Nc), Nc, 0); y, x, p, nn, _ = at(su, S, V[st], Nc[st])
    # 색 맞추기: 영상과 그림이 함께 보는 뒤통수의 옆
    c, q = look(p); k = (nn[:, 1] > .25) & (nn[:, 1] < .6) & (np.abs(nn[:, 0]) > .6) & seen(q) & (p[:, 2] > o.get("match_z", [1.60])[0]) & (p[:, 2] < o.get("match_z", [0, 9])[1]); old = skin[y, x, :3].astype("f4"); gain = np.median(old[k], 0) / np.median(c[k], 0) if k.sum() > 50 else np.ones(3)
    if k.sum() <= 50:                                        # 두피가 긴 머리에 가린 인물은 흘러내린 머리에서 견준다
        t_ = hz["fall.t"]; e_ = hz["fall.inner"][t_].min(1) > .5; v_ = hz["fall.v"]; N_ = R.vnormals(v_, t_[~e_]); y_, x_, p_, n_, _ = at(tx["fall.uv"][~e_], HS, v_[t_[~e_]], np.where(np.isfinite(N_), N_, 0)[t_[~e_]]); j_ = slice(None, None, 37); c_ = look(p_[j_])[0]; k = (watched(p_[j_], n_[j_], P, TT, cam) > .4) & (n_[j_][:, 1] > .1); gain = np.median(hair[y_[j_], x_[j_], :3][k], 0) / np.median(c_[k], 0) if k.sum() > 50 else gain
    gain = 1 + (gain - 1) * o["match"]; print("그림의 색에 곱한 값", gain.round(3).tolist(), "화소", int(k.sum())); I *= gain; I[:] = I.clip(0, 255)
    # 뒤통수
    c, q = look(p); w = smooth(nn[:, 1], *o["cap"]) * smooth(p[:, 1], 0.0, .03); nw = soft(y, x, new_(p, nn), S, o["soft"]); w = (w * nw)[:, None]; skin[y, x, :3] = (old * (1 - w) + c * w).clip(0, 255)
    # 정수리: 위에서 본 평면에 가닥을 그린다. 앞쪽은 가르마에서 땋은 머리로, 뒤쪽은 가마에서 둘레로 흐른다
    ya = o["apex"]; pm = o["px"]; n = int(.26e3 * pm); tq = lambda X: np.stack([(X[:, 0] + .13) * 1e3 * pm, (X[:, 1] - ya + .13) * 1e3 * pm, (1.8 - X[:, 2]) * 1e3], 1); ti, w_ = texels_of(tq(V), st, n); on = ti >= 0; r_ = np.maximum(ti, 0)
    uv = (su[r_] * w_[..., None]).sum(2) * S - .5; ns = (Nc[st][r_] * w_[..., None]).sum(2); ns /= np.linalg.norm(ns, axis=-1)[..., None] + 1e-9; hv_ = np.hypot(ns[..., 0], ns[..., 1]); top = np.stack([nd.map_coordinates(skin[..., k].astype("f4"), [uv[..., 1], uv[..., 0]], order=1) for k in range(3)], -1)
    yy, xx = ((np.mgrid[:n, :n] + .5) / pm - 130).astype("f4"); sg = np.tanh(xx / 1.5); k = smooth(yy, *o["turn_back"]); R0 = np.hypot(xx, yy) + 1e-3; dx = sg * o["flow"][0] * (1 - k) + xx / R0 * k; dy = o["flow"][1] * (1 - k) + yy / R0 * k; q = np.hypot(dx, dy) + 1e-6; dx, dy = dx / q, dy / q
    g = np.random.default_rng(11); nz = lambda s_: (lambda v: v / v.std())(nd.gaussian_filter(g.standard_normal((n, n)).astype("f4"), s_ * pm)); t_ = o["stray"] * nz(7) + .5 * o["stray"] * nz(2.5); dx, dy = dx * np.cos(t_) - dy * np.sin(t_), dx * np.sin(t_) + dy * np.cos(t_); pat = np.zeros((n, n)); L_ = int(o["strand"] * pm / 4)
    for mm, amt in o["scales"]:
        z_ = nd.gaussian_filter(g.standard_normal((n, n)).astype("f4"), mm * pm / 2); acc = z_.copy()
        for d in (4, -4):
            x_, y_ = xx * pm + 130 * pm - .5, yy * pm + 130 * pm - .5
            for _ in range(L_):
                i, j = np.clip(y_.round().astype(int), 0, n - 1), np.clip(x_.round().astype(int), 0, n - 1); x_ = x_ + d * dx[i, j]; y_ = y_ + d * dy[i, j]; acc += z_[np.clip(y_.round().astype(int), 0, n - 1), np.clip(x_.round().astype(int), 0, n - 1)]
        acc -= nd.gaussian_filter(acc, max(6, 3 * mm) * pm); pat += amt * acc / np.sqrt(nd.gaussian_filter(acc * acc, 7 * pm) + 1e-6)
    # 바탕의 색은 잘 보이는 둘레의 색을 안으로 번지게 한 것이고, 가닥의 명암의 폭은 그 둘레에서 잰다
    lim = smooth(-ns[..., 1] / (hv_ + 1e-6), .45, .8); lo_, hi_ = (o["steep"][q] * (1 - lim) + o["steep_front"][q] * lim for q in (0, 1)); hz_ = nd.gaussian_filter(np.where(on, hv_, 1), 1.5 * pm); good = on & (hz_ > hi_) & (hz_ < .97); base = None
    for s_ in (30, 14, 6):
        w = nd.gaussian_filter(good.astype("f4"), s_ * pm); v = np.stack([nd.gaussian_filter(np.where(good, top[..., q], 0), s_ * pm) for q in range(3)], -1) / (w[..., None] + 1e-5); k = np.clip(w / .15, 0, 1)[..., None]; base = v if base is None else base * (1 - k) + v * k
    lum = top.mean(-1); rel = lum / (base.mean(-1) + 1); sd = float(np.std(rel[good])); print("정수리: 둘레의 가닥 명암 %.2f, 새로 그린 몫 %.2f" % (sd, (on & (hz_ < hi_)).sum() / on.sum())); new = (base * o["lift"] * (1 + o["contrast"] * sd * np.clip(pat / pat.std(), -2.2, 2.4) * (1 + .35 * np.clip(nz(9), -1.5, 1.5)))[..., None]).clip(0, 255); lm = new.mean(-1, keepdims=True); new = lm + (new - lm) * o["satur"]
    part = np.exp(-(xx / o["part"][0]) ** 2) * (1 - smooth(yy, *o["part"][1:3])); pc = np.median(top[(np.abs(xx) < .6) & (yy < o["part"][3]) & (yy > o["part"][4]) & on], 0); new = new * (1 - part[..., None] * .75) + pc * part[..., None] * .75
    xy = tq(p); w3 = 1 - smooth(nd.map_coordinates(hz_, [xy[:, 1], xy[:, 0]], order=1), nd.map_coordinates(lo_, [xy[:, 1], xy[:, 0]], order=1), nd.map_coordinates(hi_, [xy[:, 1], xy[:, 0]], order=1)); w3 = (w3 * (p[:, 2] > 1.6) * nw)[:, None]; c = np.stack([nd.map_coordinates(new[..., q], [xy[:, 1] - .5, xy[:, 0] - .5], order=1) for q in range(3)], 1); skin[y, x, :3] = (skin[y, x, :3] * (1 - w3) + c * w3).clip(0, 255)
    # 흘러내린 머리의 겉
    t = hz["fall.t"]; inn = hz["fall.inner"][t].min(1) > .5; fv = hz["fall.v"]; half = len(fv) // 2; nu = len(np.unique(hz["fall.uv"][:half, 0])); O = fv[:half].reshape(-1, nu, 3); Nf = R.vnormals(fv, t[~inn]); Nf = np.where(np.isfinite(Nf), Nf, 0); arc = np.concatenate([np.zeros((len(O), 1)), np.cumsum(np.linalg.norm(np.diff(O[..., :2], axis=1), axis=2), 1)], 1); arc -= arc[:, nu // 2][:, None]; arc = np.concatenate([arc.ravel(), arc.ravel()]); y, x, p, nn, tt = at(tx["fall.uv"][~inn], HS, fv[t[~inn]], Nf[t[~inn]])
    ta_, w_ = texels(GL(HS, HS, 1), tx["fall.uv"][~inn], HS); s = (arc[t[~inn]][tt] * w_[y, x]).sum(1); xc = scr(p); pxm = R.SPAN * IM[1] / h * U; r = np.clip(xc[:, 1], 0, I.shape[0] - 1).astype(int); cen, hw = (la[r] + ra[r]) / 2, (ra[r] - la[r]) / 2; sg = np.where(p[:, 0] > 0, -1, 1); X0 = hw * o["turn_at"]; ox = np.abs(xc[:, 0] - cen)
    ro = scr(O.reshape(-1, 3))[:, 0].reshape(O.shape[:2]); rj = np.clip(scr(O[:, nu // 2])[:, 1], 0, I.shape[0] - 1).astype(int); xs = np.abs(ro - ((la + ra) / 2)[rj][:, None]); As = np.abs(arc[:half].reshape(O.shape[:2])); a0 = np.array([np.interp((ra - la)[k] / 2 * o["turn_at"], np.maximum.accumulate(xs[q][nu // 2:]), As[q][nu // 2:]) for q, k in enumerate(rj)]); q = np.argsort(O[:, nu // 2, 2]); a0 = np.interp(p[:, 2], O[q, nu // 2, 2], nd.gaussian_filter1d(a0, 2)[q])
    over = np.maximum(np.abs(s) - a0, 0) * pxm; d = np.mod(over, 2 * X0 * .8); d = np.where(d > X0 * .8, 2 * X0 * .8 - d, d); px = np.where(over > 0, cen + sg * (X0 - d), xc[:, 0]); c, _ = look(p, px); old = hair[y, x, :3].astype("f4"); v = smooth(np.abs(nn[:, 0]), *o["side"]) * smooth(p[:, 2], *o["side_z"]) * (1 - smooth(nn[:, 1], .35, .6)); w = ((1 - v) * soft(y, x, new_(p, nn), HS, o["soft"]))[:, None]; hair[y, x, :3] = (old * (1 - w) + c * w).clip(0, 255); done = np.zeros((HS, HS), bool); done[y, x] = True
    # 매듭과 땋은 머리의 끝
    for g in (("braid_l", "braid_r") if crown else ("knot", "braid_l")):      # 정수리를 두른 땋은 머리에서는 knot이 머리띠다. 뒤에서는 보이지 않는다
        t = hz[g + ".t"]; v = hz[g + ".v"]; nk = R.vnormals(v, t); y, x, p, nn, _ = at(tx[g + ".uv"], HS, v[t], nk[t]); c, q = look(p); old = hair[y, x, :3].astype("f4")
        if g == "knot": w = np.ones((len(y), 1))
        else: w = (smooth(nn[:, 1], *o["braid"]) * smooth(p[:, 1], *o["braid_y"]) * new_(p, nn))[:, None]
        hair[y, x, :3] = (old * (1 - w) + c * w).clip(0, 255); done[y, x] = True
    a_, b_, w_, h_ = (v * HS // 1024 for v in REG["knot"]); r = np.s_[b_:b_ + h_, a_:a_ + w_]; hair[r][..., :3] = hair[r][..., :3] if crown else fill(hair[r][..., :3], done[r], 40); a_, b_, w_, h_ = (v * HS // 1024 for v in REG["fall"]); r = np.s_[b_:b_ + h_, a_:a_ + w_]; hair[r][..., :3] = fill(hair[r][..., :3], done[r], 8)
    Image.fromarray(skin).save(os.path.join(work, "skin.png")); Image.fromarray(hair).save(os.path.join(work, "hair.png"))


if __name__ == "__main__":
    main()
