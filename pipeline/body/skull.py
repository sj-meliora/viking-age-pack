"""skull.py: 다시 쓰는 0.1.102 머리의 두개골을 정상인 모양으로 손본다. 얼굴은 그대로 둔다.

사용자(12-28): "두상 손보기. 지금은 헤어스타일 때문에 왜곡이 있어보여. 이 캐릭터는 나중에 쉴드메이든으로 쓰면 투구도 씌워야해서 두개골도 정상화 되어야해."

잰 것(skull/measure, 게임 cm):
- 0.1.102의 두개골은 귀 위의 너비가 16.7 cm, 길이가 19.0 cm로 머리 지수가 88이었다(보통 여성은 너비 14.5 cm쯤, 머리 지수 76~80).
- 오른쪽 옆머리와 오른쪽 뒤통수가 1.5~2 cm 바깥으로 부풀었고, 정수리 뒤는 1 cm쯤 납작하고, 뒤통수 아래와 목덜미는 오목했다.
  모두 머리카락(땋은 머리, 흘러내린 머리)이 얹히는 곳이다.

방법:
- MakeHuman 바탕 메시(점의 번호가 0.1.102 머리와 같다)의 머리를 얼굴 가운데(눈에서 입까지)에 맞춘다. 배율, 위아래 기울기(pitch), 자리만 맞추고,
  좌우로 돌리거나 기울이지 않아서 두개골이 얼굴의 가운데 면에 대칭으로 놓이게 한다.
- 0.1.102의 살 아틀라스에서 머리카락을 칠한 곳을 두피로 본다. 두피의 점은 바탕 머리의 자리로 옮기고, 얼굴(눈, 코, 입, 볼, 이마의 맨살)은 그대로 둔다.
  두 곳 사이의 띠와 목은 옮기는 양을 메시 위에서 고르게 잇는다(라플라스 방정식을 두 번 겹친 것).
- 귀와 그 뒤, 위의 살은 바탕 머리의 같은 번호의 점을 그대로 쓴다. 0.1.102는 귀 위에 틈이 있고 귀 뒤의 살이 늘어나 있었다.
- 새 머리의 겉(Shell)을 하나의 매끈한 면으로 만들고, 귀를 뺀 살을 그 위에 눕힌다. 관자놀이에서 두 머리를 넓게 섞어서 골이 지지 않게 한다.
- 귀의 자리는 옆모습 사진의 귀에 맞춘다(0.1.102의 귀는 사진보다 1 cm쯤 앞에 있고 높았다).
- 0.1.102의 게임 파일 속 살(잘게 나눈 메시)은 head.py가 move_skin으로 같이 옮긴다. 머리카락은 두피가 들어간 만큼 함께 들이고, 새 두피 밑으로 들어가는 점만 바깥으로 민다(lift_hair).

설정(lady.json의 head.skull)이 없으면 아무것도 하지 않는다. 값은 모두 Claude가 정했다.
"""
import os
import sys
import numpy as np
from scipy import sparse
from scipy.sparse import csgraph  # noqa: F401
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C          # noqa: E402


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def vertex_colors(h, atlas):
    """머리 점마다 살 아틀라스의 색(0~255): 점이 쓰이는 삼각형 꼭짓점의 색을 평균한다"""
    from PIL import Image
    A = np.asarray(Image.open(atlas).convert("RGB")).astype(float); n = A.shape[0] - 1
    uv = h.face_uv; c = A[np.clip(((1 - uv[..., 1]) * n).astype(int), 0, n), np.clip((uv[..., 0] * n).astype(int), 0, n)]
    acc = np.zeros((len(h.v), 3)); cnt = np.zeros(len(h.v))
    for k in range(3): np.add.at(acc, h.face_t[:, k], c[:, k]); np.add.at(cnt, h.face_t[:, k], 1)
    return acc / np.maximum(cnt, 1)[:, None]


def align(A, B, core):
    """B를 A에 맞추는 변환(배율, x축 둘레의 기울기, 자리): 좌우로 돌리거나 옆으로 기울이지 않는다"""
    best = None
    for th in np.radians(np.arange(-12, 12.01, 0.1)):
        c, s = np.cos(th), np.sin(th); R = np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
        Bc = B[core] @ R.T; mb, ma = Bc.mean(0), A[core].mean(0)
        sc = ((Bc - mb) * (A[core] - ma)).sum() / ((Bc - mb) ** 2).sum()
        err = np.linalg.norm(sc * (Bc - mb) + ma - A[core], axis=1).mean()
        if best is None or err < best[0]: best = (err, R, sc, ma - sc * mb)
    err, R, sc, t = best
    return (lambda P: sc * P @ R.T + t), sc, np.degrees(np.arctan2(R[2, 1], R[1, 1])), err


def surface_target(A, idx, T3, Tgt, nrm, reach):
    """A의 점마다 바탕 머리의 겉(Tgt의 삼각형 T3)에서 법선 방향으로 가장 가까운 점. 같은 번호의 점으로 옮기면 0.1.102를 맞출 때 겉을 따라
    미끄러진 만큼(최대 4.5 cm)까지 옮겨서 두피의 무늬가 끌려갔다. 겉 위의 점을 촘촘히 뽑아, 법선에서 벗어난 거리에 벌점을 주고 고른다"""
    g = np.linspace(0, 1, 9); u, v = np.meshgrid(g, g); m = (u + v) <= 1; u, v = u[m], v[m]
    a, b, c = Tgt[T3[:, 0]], Tgt[T3[:, 1]], Tgt[T3[:, 2]]
    S = (a[:, None] * (1 - u - v)[None, :, None] + b[:, None] * u[None, :, None] + c[:, None] * v[None, :, None]).reshape(-1, 3)
    tr = cKDTree(S); out = A.copy()
    P = A[idx]; N = nrm[idx]; cand = tr.query_ball_point(P, reach)
    for i, (p, n, cs) in enumerate(zip(P, N, cand)):
        if not cs: continue
        q = S[cs] - p; along = q @ n; off = np.linalg.norm(q - along[:, None] * n, axis=1)
        j = np.argmin(off * 4 + np.abs(along)); out[idx[i]] = S[cs[j]]
    return out


def ring_dist(n, edges, seeds, steps):
    """seeds에서 메시의 변을 따라 몇 칸 떨어졌는지(steps까지, 넘으면 steps+1)"""
    nb = [[] for _ in range(n)]
    for a, b in edges: nb[a].append(b); nb[b].append(a)
    d = np.full(n, steps + 1); cur = list(np.nonzero(seeds)[0]); d[cur] = 0
    for k in range(1, steps + 1):
        nxt = []
        for v in cur:
            for u in nb[v]:
                if d[u] > k: d[u] = k; nxt.append(u)
        cur = nxt
    return d


def tri_samples(V, tri, n=7):
    """삼각형마다 겉의 점을 고르게 뽑는다"""
    g = np.linspace(0, 1, n); u, v = np.meshgrid(g, g); m = (u + v) <= 1; u, v = u[m], v[m]
    return (V[tri[:, 0]][:, None] * (1 - u - v)[None, :, None] + V[tri[:, 1]][:, None] * u[None, :, None] + V[tri[:, 2]][:, None] * v[None, :, None]).reshape(-1, 3)


class Shell:
    """머리의 겉을 (둘레 각도, 높이)의 함수인 반지름으로 나타낸다. 가운데 높이(zc) 아래는 원기둥, 위는 공처럼 잰다. 귀가 있던 구멍은 둘레의 겉으로 메워진다"""
    NT, DS, R0 = 180, 0.002, 0.095

    def __init__(self, x, y, zc, z0):
        self.o = np.array([x, y, zc]); self.z0 = z0; self.s1 = zc + self.R0 * np.pi / 2; self.ns = int(np.ceil((self.s1 - z0) / self.DS)) + 1

    def to(self, P):
        d = P - self.o; h = np.hypot(d[:, 0], d[:, 1]); up = d[:, 2] > 0
        r = np.where(up, np.linalg.norm(d, axis=1), h); s = self.o[2] + np.where(up, self.R0 * np.arctan2(np.maximum(d[:, 2], 0), h), d[:, 2])
        return np.arctan2(d[:, 0], d[:, 1]), s, r                                # 각도 0은 뒤(+y)

    def grid(self, P):
        """겉의 점들에서 칸마다 가장 바깥의 반지름을 잡고, 빈 칸은 이웃으로 잇는다"""
        from scipy.interpolate import LinearNDInterpolator
        t, s, r = self.to(P); m = (s >= self.z0) & (s <= self.s1); t, s, r = t[m], s[m], r[m]
        i = ((t + np.pi) / (2 * np.pi) * self.NT).astype(int) % self.NT; j = np.clip(np.round((s - self.z0) / self.DS).astype(int), 0, self.ns - 1)
        G = np.full((self.NT, self.ns), -1.0); np.maximum.at(G, (i, j), r)
        pole = r[s > self.s1 - 0.006]; G[:, -1] = pole.mean() if len(pole) else r[np.argmax(s)]
        a, b = np.nonzero(G > 0); W = self.NT
        pts = np.concatenate([np.c_[(a + k * W) * 3.3, b * 2.0] for k in (-1, 0, 1)]); val = np.tile(G[a, b], 3)     # 한 칸의 크기(mm)로 재서 잇는다
        gi, gj = np.meshgrid(np.arange(W), np.arange(self.ns), indexing="ij"); G2 = LinearNDInterpolator(pts, val)(gi * 3.3, gj * 2.0)
        bad = np.isnan(G2)
        if bad.any(): G2[bad] = val[cKDTree(pts).query(np.c_[gi[bad] * 3.3, gj[bad] * 2.0])[1]]
        return G2

    def smooth(self, G, st, ss):
        from scipy import ndimage as nd
        return nd.gaussian_filter1d(nd.gaussian_filter1d(G, st, axis=0, mode="wrap"), ss, axis=1, mode="nearest")

    def at(self, G, P):
        from scipy import ndimage as nd
        t, s, _ = self.to(P); i = (t + np.pi) / (2 * np.pi) * self.NT - 0.5; j = (s - self.z0) / self.DS
        return nd.map_coordinates(np.concatenate([G[-2:], G, G[:2]]), [i + 2, np.clip(j, 0, self.ns - 1)], order=1, mode="nearest")

    def put(self, P, r):
        """각도와 높이는 그대로 두고 반지름만 바꾼다"""
        d = P - self.o; up = d[:, 2] > 0; q = P.copy(); h = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9); n = np.maximum(np.linalg.norm(d, axis=1), 1e-9)
        q[up] = self.o + d[up] * (r / n)[up, None]; q[~up, :2] = self.o[:2] + d[~up, :2] * (r / h)[~up, None]
        return q


_CACHE = {}


def _field(cfg):
    from shape import Template
    K = cfg["head"]["skull"]; atlas = C.at(cfg["head_reuse"]["atlas"])
    h = C.Head(C.at(cfg["head"]["from"])); A = h.v; tp = Template.of(cfg)
    idx = h.idx[A[h.idx, 2] > K["z_min"]]                                       # 사타구니에 남은 머리 표시 점은 뺀다
    on = np.zeros(len(A), bool); on[idx] = True
    T3 = h.face_t[on[h.face_t].all(1)]
    top = A[idx, 2].max()
    # 얼굴 가운데(눈에서 입까지, 앞쪽 30%)로 바탕 머리를 맞춘다
    core = on & (A[:, 1] < np.percentile(A[idx, 1], 30)) & (A[:, 2] < top - K["core"][0]) & (A[:, 2] > top - K["core"][1])
    f, sc, pitch, err = align(A, tp.v, core)
    Tgt = f(tp.v)
    Tg_tri = h.face_t[on[h.face_t].all(1)]
    # 바탕 머리는 x=0에 대칭이다. 얼굴의 가운데 면(0.1.102의 좌우 짝 점의 가운데)에 대칭이 되게 x를 옮긴다
    Bm = tp.v * [-1, 1, 1]; d, pair = cKDTree(tp.v).query(Bm); mid = ((A[:, 0] + A[pair, 0]) / 2)[core].mean()
    Tgt[:, 0] += mid - ((Tgt[:, 0] + Tgt[pair, 0]) / 2)[core].mean()
    # 여성의 머리 치수로: 바탕 머리는 길이가 19.3 cm로 길다. 얼굴의 가운데 면과 머리 길이의 가운데(yc)를 중심으로 너비(sx)와 길이(sy)를 맞춘다
    sx, sy = K.get("scale", [1.0, 1.0]); yc = K.get("scale_y0", -0.03)
    Tgt[:, 0] = mid + (Tgt[:, 0] - mid) * sx; Tgt[:, 1] = yc + (Tgt[:, 1] - yc) * sy
    nrm = vertex_normals_tri(A, Tg_tri)
    # 두피: 아틀라스에서 머리카락을 칠한 곳(어두운 곳). 눈썹과 눈, 입은 얼굴의 아래쪽이라 높이로 뺀다
    col = vertex_colors(h, atlas); lum = col @ [0.3, 0.59, 0.11]
    hairy = smoothstep(K["lum"][1], K["lum"][0], lum)
    e = np.concatenate([T3[:, [0, 1]], T3[:, [1, 2]], T3[:, [2, 0]]]); e = np.unique(np.sort(e, 1), axis=0)
    e_uv = e
    Lu = sparse.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (len(A), len(A))).tocsr()
    deg = np.asarray(Lu.sum(1)).ravel()
    for _ in range(K["smooth_class"]): hairy = np.where(on, (Lu @ hairy + hairy) / (deg + 1), 0)
    high = A[:, 2] > top - K["scalp_below"]                                      # 이 높이 아래의 앞쪽(눈썹, 눈, 속눈썹 그림자)은 두피로 보지 않는다
    back = A[:, 1] > K["back_y"]
    side = (A[:, 1] > K["side"]["y"]) & (A[:, 2] > K["side"]["z"])              # 귀 위의 옆머리(관자놀이 뒤): 이마보다 낮게까지 두피다
    scalp = on & (((hairy > 0.5) & (high | side)) | (back & (A[:, 2] > K["neck_z"])))
    # 귀: 바탕 머리의 자리로 고른다. 0.1.102는 귀 둘레의 점이 제자리에서 벗어나 귀 위에 틈이 있고 귀 뒤의 살이 길게 늘어나 있어서, 그 자리로는 고를 수 없다
    Q = K["ear"]; qx = np.abs(Tgt[:, 0] - mid)
    ear = on & (qx > Q["x"]) & (Tgt[:, 1] > Q["y"][0]) & (Tgt[:, 1] < Q["y"][1]) & (Tgt[:, 2] > Q["z"][0]) & (Tgt[:, 2] < Q["z"][1])
    d_ear = np.full(len(A), 1.0); d_ear[on] = cKDTree(Tgt[ear]).query(Tgt[on])[0]   # 귀에서 떨어진 거리(m). 칸 수로 재면 귀 둘레의 칸이 촘촘해서 좁게 잡힌다
    front = Tgt[:, 1] < Q["front"]
    ws = np.where(on & ~front & (A[:, 2] > K["neck_z"]), 1 - smoothstep(Q["reach"][0], Q["reach"][1], d_ear), 0.0); ws[ear] = 1
    # 0.1.102의 귀를 지킬 때(keep): 귀 뒤와 위, 머리카락에 가려지는 곳(zone)만 다시 짠다. 그 앞의 볼과 구레나룻은 그림이 보이는 곳이라 옆에서 본 자리를 그대로 둔다
    zone = (ws > 0) & ~ear & (A[:, 1] > Q["visible"]) if Q.get("keep") else np.zeros(len(A), bool)
    core_e = ear.copy() if Q.get("keep") else ws > 0.5; d_core = np.full(len(A), 1.0); d_core[on] = cKDTree(Tgt[core_e]).query(Tgt[on])[0]
    scalp = scalp & ~ear
    neck = on & (A[:, 2] < K["neck_z"])
    face = on & ~scalp & ~ear
    # 두피와 얼굴 사이에 band칸의 띠를 비워서, 옮기는 양이 띠 안에서 고르게 바뀌게 한다
    dist_s = ring_dist(len(A), e, scalp, K["band"]); dist_f = ring_dist(len(A), e, face & ~neck, K["band"])
    fix_t = scalp & (dist_f > K["band"])
    fix_0 = (face & ~neck & (dist_s > K["band"])) | neck
    fix_t = fix_t | core_e; fix_0 = fix_0 & ~fix_t & (neck | (A[:, 1] < Q["visible"] if Q.get("keep") else d_core > Q["band"]))
    free = on & ~fix_t & ~fix_0
    # 이마 쪽 두피는 0.1.102의 이마를 지키도록 바탕 머리로 옮기는 몫을 앞으로 갈수록 줄인다(바탕 머리의 이마는 1.2 cm 앞에 있다)
    wy = smoothstep(K["front_fade"][0], K["front_fade"][1], A[:, 1])
    # 뒤통수 아래는 바탕 머리를 따르지 않는다: 바탕 머리의 아래 뒤통수가 0.1.102의 목보다 좁아서, 따르면 목 뒤에 V자 주름이 졌다
    wy = wy * np.where(back, smoothstep(K["occiput_fade"][0], K["occiput_fade"][1], A[:, 2]), 1.0)
    # 목덜미: 가운데 등선이 목표(몸의 목덜미 채우기와 같은 목표)보다 들어간 만큼, 뒤를 향한 살을 통째로 뒤로 민다(앞뒤로만).
    # 옆으로는 살이 뒤를 향하는 정도(법선)로 줄이고, 아래로는 몸에 묶이지 않는 높이까지 이어서 줄인다(끊으면 계단이 졌다)
    N = K["nape"]; tz, ty = np.array(N["target"]).T
    zs = np.arange(N["z"][0], N["z"][1], 0.004); prof = []
    for z in zs:
        m = on & back & (np.abs(A[:, 0] - mid) < 0.012) & (np.abs(A[:, 2] - z) < 0.004)
        prof.append(A[m, 1].max() if m.any() else np.nan)
    prof = np.array(prof); ok = ~np.isnan(prof); deficit = np.clip(np.interp(zs, tz, ty) - np.interp(zs, zs[ok], prof[ok]), 0, None)
    deficit = np.convolve(np.pad(deficit, 3, mode="edge"), np.ones(7) / 7, "valid")
    wn = smoothstep(N["normal"][0], N["normal"][1], nrm[:, 1]) * smoothstep(N["z"][0], N["z"][0] + N["ramp"], A[:, 2])
    Dn = np.zeros_like(A); Dn[:, 1] = np.interp(A[:, 2], zs, deficit, left=0, right=0) * wn * (on & back)
    nape = Dn[:, 1] > 1e-4
    fix_t = fix_t | nape; fix_0 = fix_0 & ~nape; free = free & ~nape
    Sur = surface_target(A, np.nonzero(fix_t)[0], Tg_tri, Tgt, nrm, K["reach"])
    D = Dn.copy(); pull = fix_t & scalp; D[pull] += (Sur[pull] - A[pull]) * wy[pull, None]
    # 귀의 자리: 앞뒤와 위아래(at)는 옆모습 사진의 귀에 맞추고, 옆으로는 귀가 붙는 살의 겉에 뿌리가 닿게 옮긴다. 귀 뒤와 위의 살은 같은 번호의 바탕 점을 쓴다.
    # 귓바퀴는 0.1.102의 모양 그대로 자리만 옮긴다(keep). 0.1.102의 귀는 영상에 맞춰 모양과 그림을 함께 만든 것이라, 바탕 머리의 귀로 바꾸면 그려진 주름이 어긋나서 깨져 보였다
    # 새 머리의 겉(귀를 뺀 것): 앞은 0.1.102, 뒤는 바탕 머리이고, 관자놀이에서 넓게 섞는다. 좁게 이으면 관자놀이에 세로 골이 졌다
    B = K["blend"]; sh = Shell(mid, B["center"][0], B["center"][1], B["z0"]); An = A + Dn; X = Q["cut"]
    hurt = (np.abs(A[:, 0] - mid) > X["x"]) & (A[:, 1] > X["y"][0]) & (A[:, 1] < X["y"][1]) & (A[:, 2] > X["z"][0]) & (A[:, 2] < X["z"][1])      # 0.1.102의 귀와 늘어난 살
    Ga = sh.grid(tri_samples(An, Tg_tri[~(hurt | ear)[Tg_tri].any(1)])); Gb = sh.grid(tri_samples(Tgt, Tg_tri[~ear[Tg_tri].any(1)]))
    ti, si = np.meshgrid((np.arange(sh.NT) + 0.5) / sh.NT * 2 * np.pi - np.pi, sh.z0 + np.arange(sh.ns) * sh.DS, indexing="ij")
    el = np.maximum(si - sh.o[2], 0) / sh.R0; gy = sh.o[1] + Ga * np.cos(el) * np.cos(ti); gz = np.minimum(si, sh.o[2]) + Ga * np.sin(el)
    gw = smoothstep(B["y"][0], B["y"][1], gy) * smoothstep(B["z"][0], B["z"][1], gz)
    Gs = sh.smooth(Ga * (1 - gw) + Gb * gw, *B["smooth"])
    shift = {}; torn = []; loose_e = np.zeros(len(A), bool); fade = 1 - smoothstep(Q["fade"][0], Q["fade"][1], d_ear); goal = Tgt.copy()
    at = np.array(Q["at"]) if Q.get("at") else (A - Tgt)[ear][:, 1:].mean(0)      # at이 없으면 귀의 앞뒤와 위아래를 0.1.102의 자리에 둔다
    goal[:, 1:] += fade[:, None] * at
    for s in (1, -1):
        on_s = on & (np.sign(Tgt[:, 0] - mid) == s); root = on_s & ~ear & (d_ear < Q["root"])          # 귀의 뿌리가 겉에 닿게 옆으로 옮긴다
        dx = np.median(sh.put(goal[root], sh.at(Gs, goal[root]))[:, 0] - goal[root, 0]); shift[s] = np.array([dx, *at]); goal[on_s & ear, 0] += dx
        if Q.get("keep"):
            place = (Q.get("place") or {}).get("left" if s > 0 else "right")        # 0.1.102의 자리에서 옮길 양(m). 원본 영상의 귀에 맞춘 값이다. 없으면 새 머리의 겉에 닿게 옮긴다
            m = on_s & ear; t = A[m] + (goal[m].mean(0) - A[m].mean(0) if place is None else np.array(place)); off = np.linalg.norm(A[m] - A[m].mean(0) + goal[m].mean(0) - goal[m], axis=1); goal[m] = t
            root_e = ring_dist(len(A), e_uv, on & ~ear, 3); drop = np.nonzero(m)[0][(off > Q["tol"]) & (root_e[m] <= 3) & (Tgt[m, 1] > Tgt[m, 1].mean() + 0.002)]      # 귓바퀴 뒤쪽 뿌리에서 늘어난 점은 놓아주고 둘레에서 고르게 잇는다
            torn.append((len(drop), np.round(np.percentile(off, [50, 90, 100]) * 1000, 1).tolist())); loose_e[drop] = True
    near = fix_t & (ws > 0)
    if Q.get("keep"):                                                           # 귓바퀴의 뿌리 둘레(gap)는 비워 두고 고르게 잇는다
        zone |= loose_e; near = ear & ~loose_e; fix_t &= ~zone; fix_0 &= ~zone; free |= zone
    D[near] = ws[near, None] * (goal - A)[near] + (1 - ws[near, None]) * D[near]
    # 라플라스 방정식: 자유로운 점은 이웃의 평균이 된다
    L = (sparse.diags(deg) - Lu).tocsr()
    if K.get("solve") == "biharmonic":                                          # 두 번 겹친 라플라스: 경계에서 기울기까지 이어져 접힌 곳이 생기지 않는다
        sub = on.astype(float); L = (L @ sparse.diags(sub / np.maximum(deg, 1)) @ L).tocsr()
    def solve(D, free):
        fi = np.nonzero(free)[0]; ci = np.nonzero(on & ~free)[0]
        Lff = L[fi][:, fi].tocsc(); Lfc = L[fi][:, ci]
        for k in range(3): D[fi, k] = spsolve(Lff, -Lfc @ D[ci, k])
        return D
    D = solve(D, free)
    if Q.get("keep"):
        # zone의 0.1.102 메시는 찢어지고 늘어나 있어서, 옮기는 양을 고르게 해도 찢어진 채로 남는다. 바탕 머리(찢어지지 않은 메시)에서 벗어난 양을 고르게 이어서 새로 짠다
        E = A + D - Tgt; E = solve(E, zone); D[zone] = (Tgt + E - A)[zone]
    # 귀를 뺀 살을 새 머리의 겉 위에 눕힌다. 얼굴 쪽과 목 쪽으로는 고르게 줄인다
    P1 = A + D; lay = smoothstep(B["lay_y"][0], B["lay_y"][1], P1[:, 1]) * smoothstep(B["lay_z"][0], B["lay_z"][1], P1[:, 2]) * (on & ~ear)
    P2 = sh.put(P1, sh.at(Gs, P1)); P2 = np.where((lay > 0)[:, None], P1 + (P2 - P1) * lay[:, None], P1)
    # 겹쳐서 뒤집히거나 바늘처럼 가는 삼각형의 둘레는 겉을 따라 고르게 편다
    mov = (lay > 0.5) & ~ear
    if Q.get("keep"): mov &= A[:, 1] > Q["visible"]                              # 펴면 점이 겉을 따라 미끄러져 그림이 뭉개진다. 보이는 앞쪽은 펴지 않는다
    tm = Tg_tri[mov[Tg_tri].any(1) & ~ear[Tg_tri].any(1)]; nflip = []
    for it in range(B["relax"]):
        n = np.cross(P2[tm[:, 1]] - P2[tm[:, 0]], P2[tm[:, 2]] - P2[tm[:, 0]]); out_n = P2[tm].mean(1) - [mid, B["center"][0], B["center"][1]]; out_n[:, 2] = np.maximum(out_n[:, 2], 0)
        cs = (n * out_n).sum(1) / np.maximum(np.linalg.norm(n, axis=1) * np.linalg.norm(out_n, axis=1), 1e-15); badt = cs < B["relax_cos"]; nflip.append(int(badt.sum()))
        if not badt.any(): break
        seed = np.zeros(len(A), bool); seed[np.unique(tm[badt])] = True; w = np.clip(1.25 - ring_dist(len(A), e_uv, seed, 3) / 4.0, 0, 1) * mov
        avg = (Lu @ P2) / np.maximum(deg, 1)[:, None]; P3 = P2 + (avg - P2) * 0.5 * w[:, None]; r3 = sh.at(Gs, P3); P4 = sh.put(P3, r3)
        P2 = np.where((w > 0)[:, None], P3 + (P4 - P3) * lay[:, None], P2)
    # 정수리를 낮춘다. 0.1.102의 두피는 머리카락의 꼭대기까지 부풀어 있어서, 삭발한 머리 사진 다섯 장에 같은 각도로 겹치면 정수리가 0~1.6 cm(가운데값 1.0) 높고,
    # 이마 위 모서리가 1 cm쯤 나와 있었다(사용자, 12-28: "윗통수가 너무 높지 않아?"). 돔 전체를 위아래로 눌러서 둥근 모양을 지키고, 보이는 이마(z[0] 아래)는 그대로 둔다
    R = K.get("crown")
    if R:
        d3 = P2 - sh.o; hd = np.maximum(np.hypot(d3[:, 0], d3[:, 1]), 1e-9); fr = smoothstep(0.2, 0.9, -d3[:, 1] / hd); z0 = R["z"][0] * fr + R["z"][1] * (1 - fr); top2 = P2[on & ~ear, 2].max()
        u = np.clip((P2[:, 2] - z0) / (top2 - z0), 0, 1) * (on & ~ear); ang = np.degrees(np.arctan2(d3[:, 2], hd)); c0, c1, c2 = R["corner"]["ang"]
        q = R["corner"]["pull"] * fr * smoothstep(c0, c1, ang) * (1 - smoothstep(c1, c2, ang)) * (on & ~ear)
        P2 = P2 - d3 * q[:, None]; P2[:, 2] -= R["drop"] * u ** R["power"]
    D = P2 - A
    D[~on] = 0
    if K.get("keep_seen"): D *= hidden(cfg, A, on)[:, None]
    info = dict(scale=sc, pitch=pitch, err_mm=err * 1000, mid_cm=mid * 100, scalp=int(scalp.sum()), face=int(face.sum()), ear=int(ear.sum()),
                fix_t=int(fix_t.sum()), fix_0=int(fix_0.sum()), free=int(free.sum()), ear_torn=torn, flipped=nflip[:1] + nflip[-1:], relax=len(nflip), ear_shift_cm=[np.round(shift[s] * 100, 2).tolist() for s in (1, -1)], max_cm=float(np.linalg.norm(D, axis=1).max() * 100))
    return D, info, Tgt, dict(scalp=scalp, face=face, ear=ear, fix_t=fix_t, fix_0=fix_0, free=free)


def hidden(cfg, A, on):
    """점마다 두개골을 손볼 몫(0~1): 위쪽에서 살이 보이는 곳은 0, 머리카락에 깊이 덮인 곳은 1.
    보이는 살(이마 위의 머리선, 머리띠 앞)은 원본 영상에 맞춘 0.1.102의 자리를 지켜야 얼굴이 원본과 같다(사용자, 12-28: "두상 고치고 등등을 해서인지 얼굴이 원본과 멀어졌어")"""
    import head as HD
    q = cfg["head"]["skull"]["keep_seen"]; h = HD.primitives(C.at(cfg["head_reuse"]["glb"]))["hair"]; H = tri_samples(np.asarray(h["pos"], float), np.asarray(h["tri"]).reshape(-1, 3), 9)
    B = cfg["head"]["skull"]["blend"]; o = np.array([0, *B["center"]]); ball = lambda P: (P - o) / np.linalg.norm(P - o, axis=1, keepdims=True) * Shell.R0; r = lambda P: np.linalg.norm(P - o, axis=1)
    H = H[H[:, 2] > q["z"][0] - 0.03]; i = np.nonzero(on & (A[:, 2] > q["z"][0] - 0.03))[0]; near = cKDTree(ball(H)).query_ball_point(ball(A[i]), 0.0025); rh = r(H); ra = r(A[i])
    bare = np.array([not len(n) or rh[n].max() < x - 0.001 for n, x in zip(near, ra)]); d = cKDTree(ball(A[i[bare]])).query(ball(A[i]))[0]
    w = np.ones(len(A)); k = smoothstep(q["z"][0], q["z"][1], A[i, 2]); w[i] = 1 - k * (1 - smoothstep(*q["reach"], d)); return w


def _all(cfg):
    import json
    key = json.dumps([cfg["head"], cfg["head_reuse"]["atlas"]], sort_keys=True, default=str)
    if key not in _CACHE: _CACHE[key] = _field(cfg)
    return _CACHE[key]


def field(cfg):
    """(D, info): 0.1.102 머리의 바탕 메시 점마다 옮길 양(m). 설정이 없으면 None"""
    K = cfg["head"].get("skull")
    if not K: return None
    return _all(cfg)[:2]


def reuse_head(cfg):
    """다시 쓰는 머리(C.Head). 설정에 head.skull이 있으면 두개골을 손본 자리(v)로 낸다. 그림에 맞추는 see.py는 손보지 않은 머리를 쓴다(축척이 바뀌지 않게)"""
    h = C.Head(C.at(cfg["head"]["from"])); F = field(cfg)
    if F is not None: h.v = h.v + F[0]
    return h


def move_skin(cfg, sk, body_of):
    """0.1.102의 게임 파일 속 살(잘게 나눈 메시)을 두개골의 옮긴 양만큼 옮긴다. 바탕 메시와 같은 점은 그대로 옮기고, 그 사이의 점은 이웃한 점의 평균만큼 옮긴다(라플라스 방정식).
    바탕 점과 이어지지 않은 조각(눈알, 입속)은 옮기지 않는다. 옮긴 점의 둘레만 법선을 다시 셈한다"""
    D = field(cfg)[0]; pos = sk["pos"].astype(np.float64); tri = sk["tri"]; n = len(pos)
    _, w = np.unique(np.round(pos / 1e-6).astype(np.int64), axis=0, return_inverse=True); w = w.ravel(); m = w.max() + 1
    known = np.zeros(m, bool); X = np.zeros((m, 3)); b = body_of >= 0; known[w[b]] = True; X[w[b]] = D[body_of[b]]
    e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]); e = np.unique(np.sort(w[e], 1), axis=0); e = e[e[:, 0] != e[:, 1]]
    Lu = sparse.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (m, m)).tocsr()
    _, comp = sparse.csgraph.connected_components(Lu, directed=False); has = np.zeros(comp.max() + 1, bool); has[comp[known]] = True
    free = np.nonzero(~known & has[comp])[0]; L = (sparse.diags(np.asarray(Lu.sum(1)).ravel()) - Lu).tocsr(); fix = np.nonzero(known)[0]
    A = L[free][:, free].tocsc(); B = L[free][:, fix]
    for k in range(3): X[free, k] = spsolve(A, -B @ X[fix, k])
    new = pos + X[w]; moved = np.linalg.norm(X[w], axis=1) > 1e-6
    N0 = vertex_normals_tri(pos, tri); N1 = vertex_normals_tri(new, tri); touch = np.zeros(m, bool); touch[w[np.unique(tri[moved[tri].any(1)])]] = True; touch = touch[w]
    nrm = sk["nrm"].astype(np.float64).copy(); nrm[touch] = N1[touch]
    sk["pos"] = new.astype(sk["pos"].dtype); sk["nrm"] = nrm.astype(sk["nrm"].dtype)
    return int(moved.sum())


def lift_hair(cfg, P):
    """머리카락, 땋은 머리, 머리띠를 새 두피에 맞춘다: 두피가 들어간 만큼 함께 들이고(follow), 그래도 새 두피 밑으로 들어가는 점은 바깥으로 민다.
    0.1.102는 두피뿐 아니라 머리카락도 우리 옆모습 사진의 바깥선보다 0.4~1.0 cm 높았고, 두피만 내리면 머리띠 밑이 벌어져서 가려져 있던 회색 살이 보였다.
    들이는 양은 머리 둘레의 자리(각도, 높이)만의 함수라서, 같은 자리에 겹친 땋은 머리와 머리카락이 똑같이 움직이고 앞뒤 차례가 바뀌지 않는다. 처음에는 가까운
    두피 점의 이동을 평균했는데, 땋은 머리와 바로 뒤의 머리카락이 다르게 움직여서 땋은 머리의 뒤쪽 가장자리가 덮였다"""
    K = cfg["head"]["skull"]; D, info, _, cls = _all(cfg); h = C.Head(C.at(cfg["head"]["from"])); A = h.v; B = K["blend"]; P0 = np.asarray(P, np.float64)
    on = np.zeros(len(A), bool); on[h.idx[A[h.idx, 2] > K["z_min"]]] = True; T = h.face_t[on[h.face_t].all(1)]; T = T[~cls["ear"][T].any(1)]
    sh = Shell(info["mid_cm"] / 100, *B["center"], B["z0"]); G0 = sh.smooth(sh.grid(tri_samples(A, T)), 1, 1); G1 = sh.smooth(sh.grid(tri_samples(A + D, T)), 1, 1)
    _, s0, r0 = sh.to(P0); g0 = sh.at(G0, P0); gap = K["hair_gap"]; P = P0; Q = K.get("follow") if not (K.get("follow") or {}).get("off") else None
    if Q:                                                                       # 머리에서 흘러내린 아래쪽(z)으로 갈수록 줄여서, 등에 닿는 머리카락은 그대로 둔다
        P = sh.put(P0, r0 + sh.at(sh.smooth(G1 - G0, *Q["smooth"]), P0) * smoothstep(Q["z"][0], Q["z"][1], P0[:, 2]))
    _, s, r = sh.to(P); g1 = sh.at(G1, P)
    inside = (s < sh.z0 + 0.01) | (r0 < g0 - 0.004)                              # 목 아래이거나, 처음부터 두피 밑에 묻힌 뿌리
    want = np.where(inside, r, np.maximum(r, g1 + np.clip(r0 - g0, 0, gap)))
    out = sh.put(P, want); out[want <= r + 1e-9] = P[want <= r + 1e-9]
    return out


def vertex_normals_tri(V, tri, weld=1e-6):
    """삼각형 메시의 점 법선. 자리가 같은 점(UV 이음매)은 하나로 묶어 셈한다"""
    key = np.round(V / weld).astype(np.int64); _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel()
    n = np.cross(V[tri[:, 1]] - V[tri[:, 0]], V[tri[:, 2]] - V[tri[:, 0]]); N = np.zeros((inv.max() + 1, 3))
    for k in range(3): np.add.at(N, inv[tri[:, k]], n)
    N = N[inv]; return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


if __name__ == "__main__":
    cfg = C.config(sys.argv[1]); F = field(cfg)
    print(F[1] if F else "설정에 head.skull이 없다")
