#!/usr/bin/env python3
"""목 옆으로 내려오는 머리의 앞면을 만든다. 귀 뒤와 목에 붙은 자리에서 흘러내린 머리의 바깥 가장자리까지 잇는 면이다.

실행: python3 pipeline/people/turn/front.py <설정.json> <모형 폴더> <시험대 폴더>   (ear.py와 lips.py 뒤, paint.py 앞)

흘러내린 머리(hair.py의 fall)는 바깥 윤곽에만 맞춘 판이라, 앞 가장자리가 목에서 5 cm 바깥에 떠 있었다. 비스듬히 보면 목과 머리카락
사이로 어두운 속이 들여다보였다. 영상에서는 머리카락이 목 옆에 붙어서 내려온다. 장마다 목의 살이 머리카락으로 바뀌는 자리를 찾아, 높이마다
3차원의 자리 하나를 푼다(40장이 1 mm 안팎으로 같은 자리를 가리킨다). 결과: hair.npz의 front.v, front.t, front.uv. 목의 옆도 그 선에 맞춰 조금 부풀린다(body_t.npz의 v와 hair.npz의 cap_v)
"""
import sys

import numpy as np

from common import C0, H, ROOT, cams, frame, nd, os, proj, rot
import conf
import pose

ZS = np.arange(1418, 1487, 4.0)
BY = None        # "strand"이면 색이 아니라 가닥의 잔무늬로 머리카락을 찾는다. 목의 그늘이 짙은 인물에서는 색으로 찾은 선이 그늘의 시작이었다


def border(a, p, zs=ZS, hair=None):
    """목의 살에서 뒤로 가다가 처음으로 머리카락이 되는 자리의 x(화소). hair: 렌더에서 머리카락인 화소. 없으면 색으로 찾는다."""
    from score import lab
    if hair is None:
        L = lab(np.stack([nd.gaussian_filter(a[..., c], 1.2) for c in range(3)], -1))
        if BY == "strand": g = L[..., 0]; sm = nd.gaussian_filter(np.abs(g - nd.gaussian_filter(g, (6, 2.5))), (5, 1.5)); fine = (sm > 1.5) | (nd.gaussian_filter(g, 1.5) < 14)
    out = np.full((len(zs), 2), np.nan)
    for j, z in enumerate(zs):
        c = proj(np.array([[30., -20., z], [45, 20, z]]), p); y = int(round(c[1][1])); x0 = int(c[0][0])
        if y > H - 5:
            continue
        if hair is None:
            r = np.median(L[y - 2:y + 3, x0 - 12:x0 + 12].reshape(-1, 3), 0); f = fine[y] if BY == "strand" else np.linalg.norm(L[y] - r, axis=-1) > 17
        else:
            f = hair[y]
        k = np.flatnonzero(nd.uniform_filter1d(f[x0:x0 + 420].astype(float), 9) > .8)
        if len(k):
            out[j] = x0 + k[0] - 4, y
    return out


def line(out, step=6):
    """높이(mm)마다 목과 머리카락이 만나는 자리 (z, x, y)와 장마다의 어긋남의 중앙."""
    P = np.load(os.path.join(out, cams(out)))["P"]; F = range(0, len(P), step); B = np.stack([border(frame(os.path.join(out, "f"), i), P[i]) for i in F]); R = np.stack([rot(*P[i][:3])[0] for i in F]); rows, err = [], []
    for j, z in enumerate(ZS):
        k = np.isfinite(B[:, j, 0]); b = np.array([(B[n, j, 0] - P[i][4]) / P[i][3] - R[n] @ (np.array([0, 0, z]) - C0) for n, i in enumerate(F)])[k]; A = R[k][:, :2]; w = np.ones(k.sum())
        if k.sum() < 12:
            continue
        for _ in range(12):
            q = np.linalg.lstsq(A * w[:, None], b * w, rcond=None)[0]; e = np.abs(A @ q - b); w = 1 / np.maximum(1, e / 3)
        rows.append([z, *q]); err.append(np.median(e))
    return np.array(rows), np.array(err)


def neck(V, body, L, f):
    """목의 옆을 그 선까지 조금 부풀린다. 모델의 목이 영상보다 3 mm쯤 가늘어서, 그만큼 머리카락이 목 앞으로 나와 보였다."""
    from scipy.interpolate import LinearNDInterpolator
    D = np.zeros_like(V); sm = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1)); q = V[body]; k = (q[:, 0] > .025) & (q[:, 2] > 1.39) & (q[:, 2] < 1.52) & (q[:, 0] < .075); g = LinearNDInterpolator(np.c_[q[k, 1], q[k, 2]], q[k, 0])
    d = L[:, 1] / 1e3 - g(L[:, 2] / 1e3, L[:, 0] / 1e3); ok = np.isfinite(d); z = q[:, 2]; m = np.clip(np.interp(z, L[ok, 0] / 1e3, d[ok]), 0, f["most"]) * np.exp(-((q[:, 1] - np.interp(z, L[:, 0] / 1e3, L[:, 2] / 1e3)) / f["wide"]) ** 2) * sm((z - f["z"][0]) / f["fade"]) * sm((f["z"][1] - z) / f["fade"]) * sm(np.abs(q[:, 0]) / .03)
    D[body, 0] = m * np.sign(q[:, 0]); print("목의 옆: 선까지 모자란 폭 중앙 %.1f mm, 가장 많이 옮긴 정점 %.1f mm" % (1e3 * np.median(d[ok]), 1e3 * m.max())); return D


def tuck(hz, f, work):
    """귀 뒤에서 수평으로 잘린 윗단을 안쪽 뒤로 넣고 그늘지게 한다. 넣지 않으면 귀 뒤로 납작한 조각이 삐져나와 보인다."""
    from common import GL
    from paint import texels
    from PIL import Image
    v = hz["front.v"].astype(float); m = len(v) // 2; p = os.path.join(work, "hair.png"); img = np.asarray(Image.open(p).convert("RGBA")).astype("f4"); n = img.shape[0]; tx = np.load(os.path.join(work, "tex.npz")); gl = GL(n, n, 1); td, bc = texels(gl, tx["front.uv"], n); y, x = np.nonzero(td >= 0)
    z = (v[hz["front.t"][td[y, x]]][..., 2] * bc[y, x]).sum(1); s = np.clip((z - f["shade"][0]) / (f["shade"][1] - f["shade"][0]), 0, 1); img[y, x, :3] *= (1 - (1 - f["dark"]) * s * s * (3 - 2 * s))[:, None]
    nv, nu = f["grid"]; w, t, uv = hz["fall.v"], hz["fall.t"], tx["fall.uv"]; k = ((t >= nv * nu) & (t < 2 * nv * nu)).all(1); td, _ = texels(gl, uv[k], n); y, x = np.nonzero(td >= 0); l = img[y, x, :3].mean(1).clip(*f["under"]); img[y, x, :3] = l[:, None] * np.array(f["tint"])      # 안쪽 면에 묻은 귀의 살색을 어두운 머리카락의 색으로
    k = (t < nv * nu).all(1); td, bc = texels(gl, uv[k], n); y, x = np.nonzero(td >= 0); c = t[k][td[y, x]] % nu; c = (np.minimum(c, nu - 1 - c) * bc[y, x]).sum(1); a, b = f["rim"]; s = np.clip((b - c) / (b - a), 0, 1); knee, keep = f["glow"]; l = img[y, x, :3].mean(1); img[y, x, :3] *= (1 - s + s * np.where(l > knee, (knee + (l - knee) * keep) / np.maximum(l, 1), 1))[:, None]      # 옆에서 찍힌 반짝임이 앞 가장자리에 굳어서, 정면에서 흰 조각으로 보이던 것을 누른다
    Image.fromarray(img.round().astype("u1")).save(p)
    for q in (v[:m], v[m:]): s = np.clip((q[:, 2] - (q[:, 2].max() - f["over"])) / f["over"], 0, 1) ** 1.5; q[:, 1] += f["back"] * s; q[:, 0] -= np.sign(q[:, 0]) * f["in"] * s
    hz["front.v"] = v.astype(hz["front.v"].dtype); k = np.arange(nv) * nu
    for c in (0, nu - 1): w[nv * nu + k + c] = w[k + c]      # 흘러내린 머리의 앞 가장자리에서 두께를 0으로 모은다. 두께면은 겉의 색을 늘려 써서 납작한 갈색 조각으로 보였다


def inner(hz, f, work):
    """흘러내린 머리의 안쪽 면을 귀 뒤에서 어둡게 한다. 정면에서 귀와 옆머리 사이로 안쪽 면이 밝은 줄로 보였다. 영상에서는 그 자리가 짙은 그늘이다. 밝기를 범위에 넣는 방식이라 여러 번 돌려도 같다."""
    from common import GL
    from paint import texels
    from PIL import Image
    p = os.path.join(work, "hair.png"); img = np.asarray(Image.open(p).convert("RGBA")).astype("f4"); n = img.shape[0]; nv, nu = f["grid"]; t, uv = hz["fall.t"], np.load(os.path.join(work, "tex.npz"))["fall.uv"]; k = ((t >= nv * nu) & (t < 2 * nv * nu)).all(1); td, bc = texels(GL(n, n, 1), uv[k], n); y, x = np.nonzero(td >= 0); q = f["inner"]
    X = (hz["fall.v"].astype(float)[t[k][td[y, x]]] * bc[y, x][..., None]).sum(1); sm = lambda a: np.clip(a, 0, 1) ** 2 * (3 - 2 * np.clip(a, 0, 1)); s = sm((X[:, 2] - q["z"][0]) / q["fade"]) * sm((q["z"][1] - X[:, 2]) / q["fade"]) * sm((q["y"] - X[:, 1]) / q["soft"])
    c = img[y, x, :3]; l = c.mean(1); lo, hi = q["to"]; g = lo + (hi - lo) * np.clip((l - 50) / 110, 0, 1); to = g[:, None] * np.array(f["tuck"]["tint"]); to = np.where((l < lo)[:, None], c, to); img[y, x, :3] = c + (to - c) * s[:, None]; Image.fromarray(img.round().clip(0, 255).astype("u1")).save(p); print("안쪽 면을 어둡게: 화소 %d개, 밝기의 중앙 %.0f → %.0f" % ((s > .5).sum(), np.median(l[s > .5]), np.median(img[y, x, :3].mean(1)[s > .5])))


def main():
    global BY
    cfg = conf.load(sys.argv[1]); BY = cfg["turn"]["front"].get("by"); work, out = sys.argv[2:4]; f = cfg["turn"]["front"]; p = os.path.join(work, "hair.npz"); hz = dict(np.load(p, allow_pickle=True)); nv, nu = f["grid"]
    if "--tuck" in sys.argv: tuck(hz, dict(f["tuck"], grid=f["grid"]), work); np.savez(p, **hz); return      # 다 칠한 모형에서 윗단만 넣는다
    if "--inner" in sys.argv: inner(hz, f, work); return
    L, e = line(out); print("목과 머리카락이 만나는 선: 높이 %d곳, 어긋남 중앙 %.1f mm, 가장 큰 곳 %.1f mm" % (len(L), np.median(e), e.max()))
    bp = os.path.join(work, "body_t.npz"); bz = dict(np.load(bp)); tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); D = neck(hz["cap_v"], np.unique(tp.f[tp.group == 0]), L, f["neck"])
    bz["v"] = (bz["v"] + D).astype(bz["v"].dtype); hz["cap_v"] = (hz["cap_v"] + D).astype(hz["cap_v"].dtype); np.savez(bp, **bz)
    if "top" in f: L = L[L[:, 0] < f["top"]]      # 이 위에서 잰 선은 귓불과 턱의 경계라서 쓰지 않는다
    L = np.concatenate([L, np.array(f["ends"], float)]); L = L[np.argsort(L[:, 0])]; zz = np.linspace(L[0, 0], L[-1, 0], 80); at = [nd.gaussian_filter1d(np.interp(zz, L[:, 0], L[:, i]), 2.0, mode="nearest") for i in (1, 2)]
    G = hz["fall.v"][:nv * nu].reshape(nv, nu, 3); j0, j1 = f["rows"]; t = np.linspace(0, 1, f["cols"])[None, :, None]; V, T, UV, n = [], [], [], 0
    for sg, col in ((1, 0), (-1, nu - 1)):
        E = G[j0:j1 + 1, col].astype(float); z = E[:, 2] * 1e3; C = np.stack([np.interp(z, zz, at[0]) * sg, np.interp(z, zz, at[1]), z], 1) / 1e3; d = E - C; C = C - d / np.linalg.norm(d, axis=1)[:, None] * f["root"]; d = E - C; N = np.stack([d[:, 1] * sg, -d[:, 0] * sg, np.zeros(len(d))], 1); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-9
        X = C[:, None] + d[:, None] * t + N[:, None] * (np.sin(np.pi * t) * f["bulge"]); X[:, -1] = G[j0:j1 + 1, col]; m, c = X.shape[:2]
        i = np.arange(m * c).reshape(m, c) + n; a, b, q, r = (i[s].ravel() for s in (np.s_[:-1, :-1], np.s_[:-1, 1:], np.s_[1:, 1:], np.s_[1:, :-1])); tr = np.concatenate([np.stack([a, r, q], 1), np.stack([a, q, b], 1)])
        V.append(X.reshape(-1, 3)); T.append(tr if sg > 0 else tr[:, ::-1]); UV.append(np.stack(np.meshgrid(t.ravel(), np.linspace(0, 1, m)), -1).reshape(-1, 2)); n += m * c
    hz["front.v"], hz["front.t"], hz["front.uv"] = np.concatenate(V).astype(hz["fall.v"].dtype), np.concatenate(T), np.concatenate(UV); np.savez(p, **hz)
    print("목 옆의 머리: 정점 %d, 삼각형 %d, 높이 %.3f~%.3f m, 폭의 중앙 %.0f mm" % (n, len(hz["front.t"]), V[0][:, 2].min(), V[0][:, 2].max(), 1e3 * np.median(np.linalg.norm(d, axis=1))))


if __name__ == "__main__":
    main()
