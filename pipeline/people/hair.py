#!/usr/bin/env python3
"""머리카락의 모양을 만든다: 머리를 덮는 겉면, 흘러내리는 머리, 양옆의 땋은 머리, 뒤의 매듭.

실행: python3 pipeline/people/hair.py <설정.json> <출력 폴더>

- 머리를 덮는 겉면은 따로 만들지 않고, 머리의 메시에서 머리카락이 난 곳을 머리카락의 두께만큼 밖으로 민다.
  이마의 경계에서 두께가 0이라서 이음매가 없다.
- 흘러내리는 머리는 목과 등을 감싸는 두께가 있는 판이다. 높이마다 폭, 앞 끝, 뒤 끝, 두께를 설정에 적는다.
- 땋은 머리는 세 가닥의 관을 8자로 꼬아 길을 따라 놓는다.
좌우는 같다. 결과: hair.npz (묶음마다 정점, 삼각형, 무늬의 좌표 uv, 옷의 종류를 가르는 이름)
"""
import os
import sys

import numpy as np
import scipy.sparse as sp
from scipy import ndimage as nd
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import conf  # noqa: E402
import fit  # noqa: E402
import pose  # noqa: E402
import raster as R  # noqa: E402


def hair_depth(P, line, headw):
    """머리카락의 경계에서 안쪽(머리카락 쪽)으로 들어간 거리. 옆에서 본 선으로 가른다. 밖이면 음수."""
    q = np.array(line, float)
    k = np.linspace(0, 1, 30)[:, None]
    pts = np.concatenate([a * (1 - k) + b * k for a, b in zip(q[:-1], q[1:])])
    d, _ = cKDTree(pts).query(P[:, 1:3])
    y, z = P[:, 1], P[:, 2]
    # 선의 뒤쪽(y가 큰 쪽)은 모두 머리카락이다
    zl = np.interp(y, q[:, 0], q[:, 1])
    inside = np.where(y < q[-1, 0], z > zl, True)
    d = np.where(inside, d, -d)
    return np.where(headw > 0.3, d, -1.0)


def cap(F, V, aim, cfg):
    """머리의 겉면을 머리카락의 윤곽까지 민다."""
    hc = cfg["hair"]
    tp = F.tp
    headw = np.asarray(sum(tp.w[:, i] for i, b in enumerate(tp.bones) if pose.is_face(b)))
    neckw = np.asarray(sum(tp.w[:, i] for i, b in enumerate(tp.bones) if b.startswith("neck")))
    ear = np.zeros(F.n, bool)
    e = cfg["fit"]["face"]["ear"]
    v0 = F.tp_v0
    ear[(np.abs(v0[:, 0]) > e["inner"] - 0.003) & (v0[:, 1:] > np.array(e["lo"]) - 0.003).all(1) & (v0[:, 1:] < np.array(e["hi"]) + 0.002).all(1)] = True
    d = hair_depth(aim, hc["hairline_side"], np.where(aim[:, 2] > 1.47, headw + neckw, 0))      # 난 선은 그림에서 읽었다
    body = np.zeros(F.n, bool)
    body[F.body] = True
    hairy = body & (d > 0) & ~ear
    # 머리카락의 두께를 살의 결을 따라 얹는다. 그림의 윤곽에 바로 맞추면 머리카락이 난 선에서 벽처럼 솟아서 두상이 상자처럼 각졌다
    # (사용자: "두상도 너무 크고 각진데다"). 두께는 앞모습과 옆모습의 윤곽에서 쟀고, 난 선에서 비스듬히 올라간다
    N = R.vnormals(V, F.T); A = F.A.tocsr(); A = sp.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
    N = np.where(np.isfinite(N), N, 0)
    for _ in range(30):
        N = 0.4 * N + 0.6 * (A @ N)
    N /= np.linalg.norm(N, axis=1)[:, None] + 1e-9
    q = np.abs(N) ** 1.5; q /= q.sum(1, keepdims=True) + 1e-9
    c = hc["cap"]; thick = q @ np.array([c["side"], 0.0, c["top"]]) + q[:, 1] * np.where(N[:, 1] > 0, c["back"], c["front"])
    rise = np.where(hairy, 1 - np.exp(-np.clip(d, 0, None) / c["ramp"]), 0)
    D = N * (thick * rise)[:, None]; S0 = V.copy(); V = V + D
    w = np.where(hairy, np.clip(d / 0.03, 0, 1), 0)[:, None]                 # 귀와 얼굴의 살은 그대로 둔다
    for _ in range(c["calm"]):
        V = V + 0.5 * w * (A @ V - V)
    # 다듬으며 줄어든 두께를 되돌린다
    lost = ((S0 + D - V) * N).sum(1)
    for _ in range(20):
        lost = 0.5 * lost + 0.5 * (A @ lost)
    V = V + N * (lost * w[:, 0])[:, None]
    print("머리카락의 두께: 가장 두꺼운 곳 %.1f mm" % (1e3 * np.linalg.norm(V - S0, axis=1)[hairy].max()))
    # 가르마: 이마에서 정수리까지 가운데를 얕게 판다
    N = R.vnormals(V, F.T)
    g = np.exp(-(V[:, 0] / 0.004) ** 2) * rise * (V[:, 1] < 0.03) * (V[:, 2] > 1.6)
    V -= N * (g * hc["cap"]["part"])[:, None]
    return V, hairy, d


def grid_tris(nu, nv, closed_u=False):
    i = np.arange(nu * nv).reshape(nv, nu)
    a = i[:-1, :-1].ravel(); b = i[:-1, 1:].ravel(); c = i[1:, 1:].ravel(); e = i[1:, :-1].ravel()
    return np.concatenate([np.stack([a, c, b], 1), np.stack([a, e, c], 1)])


def locks(cfg):
    """그림에서 머리 다발의 밝기를 읽어 -1..1의 굴곡으로 바꾼다. 밝은 곳이 솟은 다발이다. 뒤와 왼쪽의 그림을 읽는다."""
    from PIL import Image
    out = {}
    for v in ("back", "left"):
        im = Image.open(os.path.join(ROOT, cfg["images"][v])).convert("L").resize((1152, 864), 1)
        g = np.asarray(im, np.float32)
        g = nd.gaussian_filter(g, (6, 1.6)) - nd.gaussian_filter(g, (16, 9))
        out[v] = np.clip(g / 18, -1, 1)
    return out


NU, NV = 81, 52


def fall(cfg, body_v, body_t, seat, nu=NU, nv=NV, raw=False):
    """흘러내리는 머리. 바깥 면과 안쪽 면을 앞 끝에서 이어 붙인 판이다. u는 왼쪽 앞 끝(-1)에서 뒤(0)를 지나 오른쪽 앞 끝(1).
    맨 윗줄은 땋은 머리 밑에서 머리의 겉면에 묻히고, 거기서 아래로 갈수록 설정에 적은 단면으로 바뀐다.
    raw: 윗줄을 묻기 전의 두 면만 돌려준다(crown.py가 정수리에서 내려오는 줄을 따로 잇는다)."""
    f = cfg["hair"]["fall"]
    z = np.array(f["z"])
    zz = np.linspace(z[0], z[-1], nv)
    g = {k: PchipInterpolator(z[::-1], np.array(f[k])[::-1])(zz) for k in ("half", "back", "front", "thick")}
    u = np.linspace(-1, 1, nu)
    out = np.zeros((nv, nu, 3)); inn = np.zeros((nv, nu, 3))
    # 몸의 겉면: 등에서 살을 파고들지 않게
    q = R.project(body_v, "back", 1152, 864, cfg["height"])
    tid, bc, _ = R.raster(q, body_t, 1152, 864)
    s = R.SPAN * 864 / cfg["height"]
    skin = np.full(tid.shape, -1.0)
    m = tid >= 0
    skin[m] = (body_v[body_t[tid[m]], 1] * bc[m]).sum(1)
    for j in range(nv):
        a, yb, yf, th = g["half"][j], g["back"][j], g["front"][j], g["thick"][j]
        yc = yf + min(0.03, (yb - yf) * 0.45)             # 여기서 가장 넓다
        t1 = np.pi / 2 + np.arcsin(np.clip((yc - yf) / max(yb - yf, 1e-3), 0, 0.95)) * 0.8
        t = np.abs(u) * t1
        k = 0.82                                             # 초타원: 뒤가 조금 더 평평하다
        x = a * np.sign(np.sin(t)) * np.abs(np.sin(t)) ** k * np.sign(-u + 1e-12)
        y = np.where(t < np.pi / 2, yc + (yb - yc) * np.abs(np.cos(t)) ** k, yc - (yc - yf) * np.abs(np.cos(t)) ** 0.8 / max(np.abs(np.cos(t1)) ** 0.8, 1e-6))
        # 등보다 안쪽으로 들어가지 않게
        ix = np.clip(np.round(1152 / 2 - x * s).astype(int), 0, 1151); iz = int(np.clip(round(R.TOP * 864 + (cfg["height"] - zz[j]) * s), 0, 863))
        sk = np.where((zz[j] < f.get("skin", 1.40)) & (skin[iz, ix] > -0.5), skin[iz, ix], -1)
        y = np.maximum(y, sk + 0.008)
        out[j] = np.stack([x, y, np.full(nu, zz[j])], 1)
        # 안쪽 면: 바깥 면에서 두께만큼 가운데 쪽으로
        cx, cy = 0.0, yc
        d = np.stack([cx - x, np.minimum(cy - y, -0.0) - 0.01], 1)
        d /= np.linalg.norm(d, axis=1)[:, None]
        taper = np.clip((1 - np.abs(u)) / 0.12, 0.12, 1)
        inn[j] = out[j] + np.c_[d * (th * taper)[:, None], np.zeros(nu)]
        inn[j, :, 1] = np.maximum(inn[j, :, 1], np.where(sk > -0.5, sk + 0.002, inn[j, :, 1]))
        inn[j, :, 1] = np.minimum(inn[j, :, 1], out[j, :, 1] + 0.004)
    # 다발의 굴곡
    lk = locks(cfg) if f["relief"] else {v: np.zeros((864, 1152)) for v in ("back", "left")}
    ix = np.clip(576 - out[..., 0] * s, 0, 1151); iz = np.clip(R.TOP * 864 + (cfg["height"] - out[..., 2]) * s, 0, 863)
    rb = nd.map_coordinates(lk["back"], [iz, ix], order=1)
    iy = np.clip(576 + out[..., 1] * s, 0, 1151)
    rs = nd.map_coordinates(lk["left"], [iz, iy], order=1)
    N = np.cross(np.gradient(out, axis=1), np.gradient(out, axis=0))
    N /= np.linalg.norm(N, axis=2)[..., None] + 1e-9
    N *= np.sign((N * (out - [0, 0.05, 0]))[..., :2].sum(2))[..., None]
    wb = np.clip((N[..., 1] - 0.35) / 0.3, 0, 1)
    rel = rb * wb + rs * (1 - wb)
    amp = f["relief"] * np.interp(zz, [1.10, 1.30, 1.50, 1.56], [1.2, 1.0, 0.6, 0.2])[:, None] * np.clip((1 - np.abs(u)) / 0.1, 0.2, 1)
    out += N * (rel * amp)[..., None]
    if raw:
        return out, inn, u
    # 윗줄을 머리의 겉면에 묻는다
    top = np.array(f["root"], float)
    top = np.concatenate([top, (top * [-1, 1, 1])[::-1][1:]])
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(top, axis=0), axis=1))]
    root = CubicSpline(L, top)((u + 1) / 2 * L[-1])
    root = seat(root, -0.002)
    z1 = f["blend"]
    for j in range(nv):
        k = np.clip((z[0] - zz[j]) / (z[0] - z1), 0, 1)
        if k >= 1:
            break
        e = k * k * (3 - 2 * k)
        for a, dz in ((out, 0.0), (inn, 0.004)):
            q = a[j].copy()
            zt = root[:, 2] + (z1 - root[:, 2]) * k
            r0 = root.copy(); r0[:, :2] += (a[j][:, :2] - root[:, :2]) * (1 - (1 - k) ** 2.2)
            q[:, :2] = r0[:, :2]; q[:, 2] = zt
            if dz:                                            # 안쪽 면은 머리 속에 묻힌다
                q[:, :2] *= 1 - 0.08 * (1 - e)
            a[j] = q
    return sheet(out, inn, u)


def sheet(out, inn, u, v=None):
    """바깥 면과 안쪽 면의 격자를 네 가장자리에서 이어 붙인 판."""
    nv, nu = out.shape[:2]; v = np.linspace(0, 1, nv) if v is None else v
    P = np.concatenate([out.reshape(-1, 3), inn.reshape(-1, 3)])
    T0 = grid_tris(nu, nv)
    n = nu * nv
    T = [T0, T0[:, ::-1] + n]
    i = np.arange(n).reshape(nv, nu)
    for a, flip in ((i[:, 0], False), (i[:, -1], True), (i[0], True), (i[-1], False)):
        q0, q1 = a[:-1], a[1:]
        t = np.concatenate([np.stack([q0, q1, q1 + n], 1), np.stack([q0, q1 + n, q0 + n], 1)])
        T.append(t if flip else t[:, ::-1])
    uv = np.stack(np.meshgrid((u + 1) / 2, v), -1).reshape(-1, 2)
    return dict(v=P, t=np.concatenate(T), uv=np.concatenate([uv, uv]), inner=np.r_[np.zeros(n), np.ones(n)])


def frames(p, up):
    """길의 점마다 방향과, up에 가까운 겉쪽 방향, 옆 방향."""
    t = np.gradient(p, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    n = up - t * (up * t).sum(1)[:, None]
    n /= np.linalg.norm(n, axis=1)[:, None]
    return t, n, np.cross(t, n)


def braid(path, normals, width, turns, seg, sides=8, closed=False, tip=0.0):
    """세 가닥을 8자로 꼰 땋은 머리. 가닥마다 관 하나. width는 (처음, 끝)."""
    P, T, UV = [], [], []
    s = np.linspace(0, 1, seg, endpoint=not closed)
    t, n, b = frames(path, normals)
    if closed:
        t = np.roll(path, -1, 0) - np.roll(path, 1, 0); t /= np.linalg.norm(t, axis=1)[:, None]
        n = normals - t * (normals * t).sum(1)[:, None]; n /= np.linalg.norm(n, axis=1)[:, None]; b = np.cross(t, n)
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    w = width[0] + (width[1] - width[0]) * np.clip(s * 3.0, 0, 1)
    if tip:                                                  # 처음은 머리카락 속에서 가늘게 나온다
        w = w * (tip + (1 - tip) * np.clip(s / 0.16, 0, 1) ** 0.8)
    off = 0
    for k in range(3):
        ph = 2 * np.pi * (turns * s + k / 3)
        c = path + b * (np.sin(ph) * w * 0.27)[:, None] + n * (np.sin(2 * ph) * w * 0.13)[:, None]
        ct = np.gradient(c, axis=0) if not closed else np.roll(c, -1, 0) - np.roll(c, 1, 0)
        ct /= np.linalg.norm(ct, axis=1)[:, None]
        cn = n - ct * (n * ct).sum(1)[:, None]; cn /= np.linalg.norm(cn, axis=1)[:, None]
        cb = np.cross(ct, cn)
        r = w * 0.27
        a = np.arange(sides) / sides * 2 * np.pi
        ring = c[:, None] + (cn[:, None] * np.cos(a)[None, :, None] * 0.85 + cb[:, None] * np.sin(a)[None, :, None] * 1.1) * r[:, None, None]
        P.append(ring.reshape(-1, 3))
        m = seg if closed else seg - 1
        j = np.arange(m)[:, None]; i = np.arange(sides)[None]
        A = (j * sides + i); B = (j * sides + (i + 1) % sides)
        C = (((j + 1) % seg) * sides + (i + 1) % sides); D = (((j + 1) % seg) * sides + i)
        T.append(np.concatenate([np.stack([A, C, D], -1).reshape(-1, 3), np.stack([A, B, C], -1).reshape(-1, 3)]) + off)
        UV.append(np.stack([np.tile(a / 2 / np.pi, seg), np.repeat(L / 0.10 + k * 0.37, sides)], 1))
        off += len(P[-1])
    return np.concatenate(P), np.concatenate(T), np.concatenate(UV)


def rope(path, normals, width, height, lobes, seg, sides=12, amp=0.16, ends=(0.35, 0.6)):
    """머리 위에 얹힌 납작한 땋은 머리. 마디마다 좌우로 번갈아 불룩하다. uv는 (둘레, 길이)라서 영상의 결을 그대로 입힐 수 있다."""
    s = np.linspace(0, 1, seg); t, n, b = frames(path, normals)
    w = np.interp(s, np.linspace(0, 1, len(width)), width); k = np.interp(s, [0, 0.14, 0.86, 1], [ends[0], 1, 1, ends[1]]); w = w * k; h = height * k
    a = np.arange(sides) / sides * 2 * np.pi; ph = 2 * np.pi * lobes * s[:, None]
    side = 1 + amp * (np.sin(ph) * np.cos(a)[None]); top = 1 + amp * 0.8 * np.cos(2 * ph)
    P = path[:, None] + b[:, None] * (np.cos(a)[None, :, None] * (w / 2)[:, None, None] * side[..., None]) + n[:, None] * (np.sin(a)[None, :, None] * h[:, None, None] * top[..., None])
    j = np.arange(seg - 1)[:, None]; i = np.arange(sides)[None]; A, B, C, D = j * sides + i, j * sides + (i + 1) % sides, (j + 1) * sides + (i + 1) % sides, (j + 1) * sides + i
    T = np.concatenate([np.stack([A, C, D], -1).reshape(-1, 3), np.stack([A, B, C], -1).reshape(-1, 3)]); P = P.reshape(-1, 3)
    c = np.repeat(path, sides, 0); q = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    if ((P[T].mean(1) - c[T].mean(1)) * q).sum() < 0: T = T[:, ::-1]
    cap0 = np.stack([np.zeros(sides - 2, int), np.arange(1, sides - 1), np.arange(2, sides)], 1); T = np.concatenate([T, cap0, cap0[:, ::-1] + (seg - 1) * sides])
    return P, T, np.stack([np.tile(a / 2 / np.pi, seg), np.repeat(s, sides)], 1)


def warp(X, w):
    """영상의 윤곽에 맞춘 매끄러운 옮김(turn/hairfit.py가 푼다). 왼쪽 반의 값을 거울로 두 쪽에 쓴다."""
    w = dict(np.load(os.path.join(ROOT, "pipeline", "characters", w))) if isinstance(w, str) else w; c, d, s = np.array(w["at"], float), np.array(w["move"], float), float(w["radius"]); a = np.abs(X * [1, 0, 0]) + X * [0, 1, 1]
    D = np.zeros_like(X)
    for i in range(0, len(X), 4000):
        D[i:i + 4000] = np.exp(-((a[i:i + 4000, None] - c[None]) ** 2).sum(-1) / (2 * s * s)) @ d
    return D * np.stack([np.clip(X[:, 0] / 0.010, -1, 1), np.ones(len(X)), np.ones(len(X))], 1)


def mirror(g):
    return dict(v=g["v"] * [-1, 1, 1], t=g["t"][:, ::-1], uv=g["uv"] + [0, 0.5])


def main():
    cfg = conf.load(sys.argv[1])
    out = sys.argv[2]
    hc = cfg["hair"]
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"]))
    z = np.load(os.path.join(out, "body_t.npz"))
    F = fit.Fitter(tp, z["v"], cfg["height"])
    F.tp_v0 = z["v0"]
    V, hairy, depth = cap(F, z["v"].astype(float), z["aim"].astype(float), cfg)
    # 땋은 머리: 길을 매끄럽게 잇고, 머리의 겉면에 얹는다
    N = R.vnormals(V, F.T)
    head = F.body[V[F.body, 2] > 1.5]
    tree = cKDTree(V[head])
    def seat(p, off):
        """점을 머리의 겉면에서 off만큼 떨어진 곳에 놓는다. 그 자리의 법선도 돌려준다."""
        d, i = tree.query(p, k=8)
        k = 1 / (d + 2e-3); k /= k.sum(1, keepdims=True)
        n = (N[head[i]] * k[..., None]).sum(1); n /= np.linalg.norm(n, axis=1)[:, None]
        c = (V[head[i]] * k[..., None]).sum(1)
        h = ((p - c) * n).sum(1)
        q = p + n * (off - h)[:, None]
        seat.n = n
        return q

    if "crown" in hc:                                        # 머리띠와, 정수리를 넘어 두른 땋은 머리
        import crown
        V, G = crown.build(cfg, V, F.T, F.body, hairy, depth); finish(out, hc, V, hairy, depth, G); return
    G = {"fall": fall(cfg, V, F.T, seat)}
    PP, TT, UU, off = [], [], [], 0
    for m, b in enumerate(hc["braids"]):
        q = np.array(b["path"], float); l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]; seg = b["seg"]
        p = CubicSpline(l, q)(np.linspace(0, l[-1], seg))
        for _ in range(3):
            p = seat(p, b["lift"]); n = seat.n; p[1:-1] = p[1:-1] * 0.5 + (p[:-2] + p[2:]) * 0.25
        n = nd.gaussian_filter1d(n, 2, axis=0, mode="nearest"); n /= np.linalg.norm(n, axis=1)[:, None]
        v, t, uv = rope(p, n, b["width"], b["height"], b["lobes"], seg)
        PP.append(v); TT.append(t + off); UU.append(uv * [1.0 / len(hc["braids"]), 1] + [m / len(hc["braids"]), 0]); off += len(v)
    G["braid_l"] = dict(v=np.concatenate(PP), t=np.concatenate(TT), uv=np.concatenate(UU))
    G["braid_r"] = dict(v=G["braid_l"]["v"] * [-1, 1, 1], t=G["braid_l"]["t"][:, ::-1], uv=G["braid_l"]["uv"])
    # 매듭: 땋은 고리와 가운데를 가로지르는 짧은 땋은 머리
    k = hc["knot"]
    c = np.array(k["center"], float)
    a = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    ring = c + np.stack([np.cos(a) * k["radius"], np.zeros(48), np.sin(a) * k["radius"] * 0.92], 1)
    nn = np.tile([0, 1.0, 0], (48, 1)) + (ring - c) * 12
    nn /= np.linalg.norm(nn, axis=1)[:, None]
    v, t, uv = braid(ring, nn, (k["width"], k["width"]), k["turns"], 48, closed=True)
    a = np.linspace(-1, 1, 24)
    mid = c + np.stack([a * k["radius"] * 0.9, 0.004 + 0.004 * (1 - a * a), a * k["radius"] * 0.35], 1)
    v2, t2, uv2 = braid(mid, np.tile([0, 1.0, 0], (24, 1)), (k["width"] * 0.9, k["width"] * 0.9), 1.6, 24)
    G["knot"] = dict(v=np.concatenate([v, v2]), t=np.concatenate([t, t2 + len(v)]), uv=np.concatenate([uv, uv2]))
    finish(out, hc, V, hairy, depth, G)


def finish(out, hc, V, hairy, depth, G):
    """영상의 윤곽에 맞춘 옮김을 더하고 저장한다."""
    if "warp" in hc and "crown" not in hc:                      # 정수리를 두른 머리 모양은 crown.py가 옮김까지 더한다
        k = np.where(hairy, np.clip(depth / 0.02, 0, 1), 0)[:, None]; V = V + warp(V, hc["warp"]) * k
        for g in G.values(): g["v"] = g["v"] + warp(g["v"], hc["warp"])
    save = {"cap_v": V, "hairy": hairy, "depth": depth}
    for n_, g in G.items():
        for kk, vv in g.items():
            save[n_ + "." + kk] = vv
        print(n_, "정점", len(g["v"]), "삼각형", len(g["t"]))
    np.savez(os.path.join(out, "hair.npz"), **save)


if __name__ == "__main__":
    main()
