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
  두 곳 사이의 띠와 귀, 목은 옮기는 양을 메시 위에서 고르게 잇는다(라플라스 방정식). 귀는 둘레의 옆머리를 따라 함께 옮겨 간다.
- 0.1.102의 게임 파일 속 살(잘게 나눈 메시), 머리카락, 머리카락 가닥은 가까운 머리 점의 옮긴 양을 섞어서 같이 옮긴다.

설정(lady.json의 head.skull)이 없으면 아무것도 하지 않는다. 값은 모두 Claude가 정했다.
"""
import os
import sys
import numpy as np
from scipy import sparse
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
    import skull as _s                                                           # noqa: F401 (같은 모듈: 법선 함수)
    nrm = vertex_normals_tri(A, Tg_tri)
    # 두피: 아틀라스에서 머리카락을 칠한 곳(어두운 곳). 눈썹과 눈, 입은 얼굴의 아래쪽이라 높이로 뺀다
    col = vertex_colors(h, atlas); lum = col @ [0.3, 0.59, 0.11]
    hairy = smoothstep(K["lum"][1], K["lum"][0], lum)
    e = np.concatenate([T3[:, [0, 1]], T3[:, [1, 2]], T3[:, [2, 0]]]); e = np.unique(np.sort(e, 1), axis=0)
    Lu = sparse.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (len(A), len(A))).tocsr()
    deg = np.asarray(Lu.sum(1)).ravel()
    for _ in range(K["smooth_class"]): hairy = np.where(on, (Lu @ hairy + hairy) / (deg + 1), 0)
    high = A[:, 2] > top - K["scalp_below"]                                      # 이 높이 아래의 앞쪽(눈썹, 눈, 속눈썹 그림자)은 두피로 보지 않는다
    back = A[:, 1] > K["back_y"]
    side = (A[:, 1] > K["side"]["y"]) & (A[:, 2] > K["side"]["z"])              # 귀 위의 옆머리(관자놀이 뒤): 이마보다 낮게까지 두피다
    scalp = on & (((hairy > 0.5) & (high | side)) | (back & (A[:, 2] > K["neck_z"])))
    ear = on & (np.abs(A[:, 0]) > K["ear"]["x"]) & (A[:, 1] > K["ear"]["y"][0]) & (A[:, 1] < K["ear"]["y"][1]) & (A[:, 2] > K["ear"]["z"][0]) & (A[:, 2] < K["ear"]["z"][1]) & ~scalp
    neck = on & (A[:, 2] < K["neck_z"])
    face = on & ~scalp & ~ear
    # 두피와 얼굴 사이에 band칸의 띠를 비워서, 옮기는 양이 띠 안에서 고르게 바뀌게 한다
    dist_s = ring_dist(len(A), e, scalp, K["band"]); dist_f = ring_dist(len(A), e, face & ~neck, K["band"])
    fix_t = scalp & (dist_f > K["band"])
    fix_0 = (face & ~neck & (dist_s > K["band"])) | neck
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
    # 귀는 옆머리에 붙어 있으므로 둘레의 옆머리가 옮긴 만큼 통째로 옮긴다(풀어 두면 귀 뒤가 접혔다)
    for s in (1, -1):
        e = ear & (np.sign(A[:, 0]) == s)
        if not e.any(): continue
        lo, hi = A[e].min(0) - K["ear_ring"], A[e].max(0) + K["ear_ring"]
        ringp = on & ~ear & ~fix_0 & (A > lo).all(1) & (A < hi).all(1) & (A[:, 1] > A[e, 1].mean())
        if ringp.any(): D[e] = D[ringp].mean(0)
    D = solve(D, free & ~ear)
    D[~on] = 0
    info = dict(scale=sc, pitch=pitch, err_mm=err * 1000, mid_cm=mid * 100, scalp=int(scalp.sum()), face=int(face.sum()), ear=int(ear.sum()),
                fix_t=int(fix_t.sum()), fix_0=int(fix_0.sum()), free=int(free.sum()), max_cm=float(np.linalg.norm(D, axis=1).max() * 100))
    return D, info, Tgt, dict(scalp=scalp, face=face, ear=ear, fix_t=fix_t, fix_0=fix_0, free=free)


def field(cfg):
    """(D, info): 0.1.102 머리의 바탕 메시 점마다 옮길 양(m). 설정이 없으면 None"""
    K = cfg["head"].get("skull")
    if not K: return None
    import json
    key = json.dumps([cfg["head"], cfg["head_reuse"]["atlas"]], sort_keys=True)
    if key not in _CACHE: _CACHE[key] = _field(cfg)
    D, info, _, _ = _CACHE[key]
    return D, info


def move_points(cfg, P, Vbase=None, k=6):
    """아무 점(P, 0.1.102의 좌표)이나 가까운 머리 점 k개의 옮긴 양을 거리로 섞어 옮긴다. 설정이 없으면 그대로"""
    F = field(cfg)
    if F is None: return P
    D = F[0]; h = C.Head(C.at(cfg["head"]["from"])); V = h.v if Vbase is None else Vbase
    src = h.idx[V[h.idx, 2] > cfg["head"]["skull"]["z_min"]]
    d, j = cKDTree(V[src]).query(P, k=k); j = src[j]
    exact = d[:, 0] < 1e-7
    w = 1 / np.maximum(d, 1e-6) ** 2; w /= w.sum(1, keepdims=True)
    out = P + (w[..., None] * D[j]).sum(1)
    out[exact] = P[exact] + D[j[exact, 0]]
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
