"""gownmove.py: 걸을 때와 서 있을 때의 치마의 움직임을 천의 계산으로 만들어 뼈의 동작으로 넣는다 (Claude가 정한 방법)

    python3 pipeline/body/gownmove.py <설정.json> <gownglb.py가 만든 glb> <gowntex 폴더> <옷을 입히기 전의 몸 glb> <나갈 glb> [확인 자료.npz]

- 치마의 점을 이은 선의 길이를 지키는 천으로 보고, 동작의 한 주기를 여러 번 되풀이해 걷게 하면서 다리에 밀리고, 바람을 받고, 추처럼 흔들리게 계산한다. 마지막 주기를 처음과 이어지게 다듬어서 쓴다.
- 치마의 모양은 사용자가 정한 것이라, 가만히 있을 때 중력과 비기는 모양으로 둔다. 그래서 중력은 그 모양에서 벗어난 만큼을 되돌리는 힘(중력 ÷ 허리에서 내려온 길이)으로만 들어간다.
- 계산한 점의 자리를 치마를 두르는 뼈(columns x rows)의 움직임으로 옮긴다. numba(pip install numba)가 필요하다. 게임의 코드는 고치지 않는다. 두 동작의 클립에 뼈의 회전과 이동을 더하기만 한다.
설정: gown.move {columns, rows 뼈를 둘 높이(위에서 아래로, 맨 위는 골반과 이어지는 높이), steps 한 장을 나누는 수, solve 한 걸음에 선을 맞추는 횟수, cycles 되풀이할 주기, hang 이 높이(m)부터 아래는 골반의 기울기를 따르지 않고 곧게 드리운다, turn 골반이 좌우로 도는 것을 드리운 천이 따르는 몫, wind 바람에 끌리는 세기(1/초), drag 흔들림이 잦아드는 세기(1/초), bend 접히는 것에 버티는 몫, clear 다리와 띄울 거리(m) [발목, 무릎, 허벅지]. 게임은 발을 땅에 붙이느라 무릎을 동작보다 더 굽혀서 무릎에 여유를 둔다, slim 이 높이(m) 위의 다리는 허리띠 밑의 치마를 부풀리지 않는다, sew 속치마의 윗줄을 꿰매는 자리(겉치마의 밑단에서 안으로, 위로 몇 m), trail 뒤로 뻗은 발목에 더 두는 여유(m. 골반에서 0, 발목에서 모두), hand 손과 띄울 거리(m), speed 걷는 속도(m/초), breeze 서 있을 때의 바람(m/초^2), mend 비친 곳을 다시 미는 횟수, tie 이웃한 뼈를 묶는 세기}
"""
import copy, json, os, sys
import numpy as np
from numba import njit
from scipy.spatial.transform import Rotation as R

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge as J
from gownglb import add
from haircurtain import read, write


@njit(cache=True)
def ties(Y, Q, l, st):
    """선의 길이를 차례로 맞춘다"""
    for k in range(len(Q)):
        i, j = Q[k, 0], Q[k, 1]; x, y, z = Y[i, 0] - Y[j, 0], Y[i, 1] - Y[j, 1], Y[i, 2] - Y[j, 2]; d = np.sqrt(x * x + y * y + z * z) + 1e-9; g = .5 * st * (d - l[k]) / d; Y[i, 0] -= x * g; Y[i, 1] -= y * g; Y[i, 2] -= z * g; Y[j, 0] += x * g; Y[j, 1] += y * g; Y[j, 2] += z * g


@njit(cache=True)
def shove(Y, C, r):
    """공 안에 든 점을 가장 깊이 든 공의 밖으로 민다"""
    for i in range(len(Y)):
        best, w = 0., -1
        for k in range(len(C)):
            d = (Y[i, 0] - C[k, 0]) ** 2 + (Y[i, 1] - C[k, 1]) ** 2 + (Y[i, 2] - C[k, 2]) ** 2
            if d < r[k] * r[k]:
                g = r[k] - np.sqrt(d)
                if g > best: best, w = g, k
        if w >= 0:
            q = r[w] - best + 1e-9
            for a in range(3): Y[i, a] += (Y[i, a] - C[w, a]) / q * best


def cloth(V, T):
    """선과 접히는 짝"""
    e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); E = np.unique(e, axis=0); tri = np.tile(T, (3, 1)); far = np.concatenate([T[:, 2], T[:, 0], T[:, 1]]); o = np.lexsort((e[:, 1], e[:, 0])); e, far = e[o], far[o]; same = (e[1:] == e[:-1]).all(1); B = np.stack([far[:-1][same], far[1:][same]], 1); B = B[B[:, 0] != B[:, 1]]
    return E, np.unique(np.sort(B, 1), axis=0)


def longer(V, T, low):
    """겉치마의 밑단 아래로, 속치마의 밑단(low)까지 한 줄을 더 잇는다. 속치마는 이 줄을 따라 움직인다"""
    e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); e, c = np.unique(e, axis=0, return_counts=True); e = e[(c == 1) & (V[e][:, :, 1].max(1) < .2)]; rim = np.unique(e); new = np.full(len(V), -1); new[rim] = len(V) + np.arange(len(rim)); X = V[rim].copy(); X[:, 1] = low
    return np.r_[V, X], np.r_[T, np.c_[e[:, 0], e[:, 1], new[e[:, 0]]], np.c_[e[:, 1], new[e[:, 1]], new[e[:, 0]]]]


def legs(gl):
    """다리, 아래팔, 손을 뼈를 따라 놓은 공으로 줄인다: (뼈, 묶은 자세의 가운데, 반지름)"""
    p = next(p for p in gl.prims if p["name"] == "limb"); X, j = p["pos"].astype(float), p["j"][np.arange(len(p["j"])), p["w"].argmax(1)]; out = []; at = {n: np.linalg.inv(gl.ibm[i])[:3, 3] for i, n in enumerate(gl.jname)}
    for s in "LR":
        for a, b, m in (("thigh", "shin", 11), ("shin", "foot", 11), ("foot", "toe", 4), ("forearm", "hand", 8), ("hand", "middle.02", 5)):
            i = gl.jname.index(a + "." + s); A, B = at[a + "." + s], at[b + "." + s]; d = B - A; L = np.linalg.norm(d); d /= L; also = {"foot": ["toe"], "forearm": ["forearm_twist"], "hand": ["%s.0%d" % (f, k) for f in ("index", "middle", "ring", "pinky") for k in (1, 2)]}.get(a, []); q = X[np.isin(j, [i] + [gl.jname.index(n + "." + s) for n in also])]; t = (q - A) @ d; r = np.linalg.norm(q - A - t[:, None] * d, axis=1)
            for u in np.linspace(0, 1, m):
                k = np.abs(t - u * L) < .03
                if k.sum() > 4: c = q[k].mean(0); c = A + d * u * L + (c - A - d * ((c - A) @ d)); out.append((i, c, np.percentile(np.linalg.norm(q[k] - c - ((q[k] - c) @ d)[:, None] * d, axis=1), 60 if a == "hand" else 85)))
    return np.array([o[0] for o in out]), np.array([o[1] for o in out]), np.array([o[2] for o in out])


def run(O, V, E, B, top, balls, H, LEG, wind, breeze, cycles, fps=30.):
    """한 주기(장 수 n)를 cycles번 걷게 하고 마지막 주기의 점의 자리(골반의 자세를 뺀 묶은 자세)를 준다. H 골반, LEG 공의 가운데(장마다)"""
    n = len(H); m = O["steps"]; h = 1 / fps / m; rest = lambda q: np.linalg.norm(V[q[:, 0]] - V[q[:, 1]], axis=1); L, LB = rest(E), rest(B); down = np.maximum(top - V[:, 1], 0); hold = down < 1e-6; w2 = 9.81 / np.maximum(down, .06); r = balls; X = None; film = []
    lerp = lambda A, f: A[int(f) % n] * (1 - f % 1) + A[(int(f) + 1) % n] * (f % 1); k = np.clip((top - V[:, 1]) / (top - O["hang"]), 0, 1); k = (k * k * (3 - 2 * k))[:, None]; C0 = np.array([0, top, O["center"]])                          # 허리는 골반을 그대로 따르고, 그 아래는 골반이 기울어도 곧게 드리운다
    yaw = np.unwrap(np.arctan2(H[:, 0, 2], H[:, 2, 2])); yaw = yaw.mean() + O["turn"] * (yaw - yaw.mean())

    def pose(f):
        M = lerp(H, f); a = lerp(yaw, f); c, s = np.cos(a), np.sin(a); up = (V - C0) @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]).T + M[:3, :3] @ C0 + M[:3, 3]; return (V @ M[:3, :3].T + M[:3, 3]) * (1 - k) + up * k
    X = pose(0.); v = np.zeros_like(X); last = X.copy(); blow = np.array([.6, 0, 1.]) * breeze
    for c in range(cycles):
        for f in range(n):
            if c >= cycles - 2: M = np.linalg.inv(H[f]); film.append(X @ M[:3, :3].T + M[:3, 3])
            for s in range(m):
                t = f + (s + 1) / m; aim = pose(t); av = (aim - last) / h; last = aim
                v = v + h * (w2[:, None] * (aim - X) - O["drag"] * (v - av) + O["wind"] * (np.array([0, 0, -wind]) - v) + blow * np.sin(2 * np.pi * (t / n + .35 * V[:, :1]))); Y = X + h * v; C = lerp(LEG, t)
                for _ in range(O["solve"]): ties(Y, E, L, 1.); ties(Y, B, LB, O["bend"]); shove(Y, C, r); Y[hold] = aim[hold]
                v = (Y - X) / h; X = Y
    a, b = np.array(film[:n]), np.array(film[n:]); gap = np.linalg.norm(b[0] - a[0], axis=1).max(); u = (np.arange(n) / n)[:, None, None]; return b * (1 - u) + a * u, gap      # 마지막 두 주기를 섞어서 끝과 처음을 잇는다


def frame(O, V):
    """점마다 뼈의 무게. 맨 위 줄은 골반이다"""
    c, H = O["columns"], np.array(O["rows"]); th = np.arctan2(V[:, 0], V[:, 2] - O["center"]) / (2 * np.pi) * c % c; a = np.floor(th).astype(int); fa = th - a; fa = fa * fa * (3 - 2 * fa); y = np.clip(V[:, 1], H[-1], H[0]); r = np.clip(np.searchsorted(-H, -y, side="right") - 1, 0, len(H) - 2); fr = (H[r] - y) / (H[r] - H[r + 1]); W = np.zeros((len(V), 1 + c * (len(H) - 1))); z = np.arange(len(V))
    for da, wa in ((0, 1 - fa), (1, fa)):
        for dr, wr in ((0, 1 - fr), (1, fr)): k = r + dr; W[z, np.where(k == 0, 0, 1 + (k - 1) * c + (a + da) % c)] += wa * wr
    return W


def fit(W, V, F, piv, c, tie, loops=4, tight=1e-4):
    """장마다 뼈의 회전과 이동을 점의 자리에 맞춘다. 이웃한 뼈(한 줄에 c개)는 서로의 자리에서 tie의 세기로 어긋나지 않게 묶는다"""
    nb = W.shape[1]; n = len(V); out = []; M = [(np.eye(3), np.zeros(3)) for _ in range(nb)]; use = [np.nonzero(W[:, b] > 0)[0] for b in range(nb)]; near = [(1 + k * c + a, 1 + k * c + (a + 1) % c) for k in range((nb - 1) // c) for a in range(c)] + [(b, b + c) for b in range(1, nb - c)]; hold = np.diag(np.tile([tight * n * .01] * 3 + [tight * n] * 3, nb - 1))

    def place():
        o = W[:, :1] * V
        for b in range(1, nb): k = use[b]; o[k] += W[k, b, None] * ((V[k] - piv[b]) @ M[b][0].T + piv[b] + M[b][1])
        return o
    for X in F:
        for _ in range(loops if out else loops * 3):
            e = X - place(); A = np.zeros((6 * nb, 6 * nb)); g = np.zeros(6 * nb); J_ = {}
            for b in range(1, nb): k = use[b]; p = (V[k] - piv[b]) @ M[b][0].T; q = np.zeros((n, 3, 6)); z = np.zeros((len(k), 3, 3)); z[:, 0, 1], z[:, 0, 2], z[:, 1, 0], z[:, 1, 2], z[:, 2, 0], z[:, 2, 1] = p[:, 2], -p[:, 1], -p[:, 2], p[:, 0], p[:, 1], -p[:, 0]; q[k, :, :3] = W[k, b, None, None] * z; q[k, :, 3:] = W[k, b, None, None] * np.eye(3); J_[b] = q
            for a in range(1, nb):
                ka = use[a]; qa = J_[a][ka].reshape(-1, 6); g[6 * a:6 * a + 6] = qa.T @ e[ka].reshape(-1)
                for b in range(a, nb):
                    if W[ka, b].any(): A[6 * a:6 * a + 6, 6 * b:6 * b + 6] = qa.T @ J_[b][ka].reshape(-1, 6); A[6 * b:6 * b + 6, 6 * a:6 * a + 6] = A[6 * a:6 * a + 6, 6 * b:6 * b + 6].T
            for a, b in near:
                for m in (piv[a], piv[b]):
                    pa, pb = M[a][0] @ (m - piv[a]), M[b][0] @ (m - piv[b]); w = tie * n / nb; d = (pb + piv[b] + M[b][1]) - (pa + piv[a] + M[a][1]); K = lambda p: np.c_[np.array([[0, p[2], -p[1]], [-p[2], 0, p[0]], [p[1], -p[0], 0]]), np.eye(3)]; Ka, Kb = K(pa), K(pb); ia, ib = slice(6 * a, 6 * a + 6), slice(6 * b, 6 * b + 6)
                    A[ia, ia] += w * Ka.T @ Ka; A[ib, ib] += w * Kb.T @ Kb; A[ia, ib] -= w * Ka.T @ Kb; A[ib, ia] -= w * Kb.T @ Ka; g[ia] += w * Ka.T @ d; g[ib] -= w * Kb.T @ d
            x = np.r_[np.zeros(6), np.linalg.solve(A[6:, 6:] + hold, g[6:])].reshape(nb, 6); M = [(R.from_rotvec(x[b, :3]).as_matrix() @ M[b][0], M[b][1] + x[b, 3:]) for b in range(nb)]
        out.append((np.array([m[0] for m in M]), np.array([m[1] for m in M]), np.linalg.norm(X - place(), axis=1)))
    return np.array([o[0] for o in out]), np.array([o[1] for o in out]), np.array([o[2] for o in out])


def placed(W, V, q, x, piv): return np.array([sum(W[:, b, None] * ((V - piv[b]) @ q[f, b].T + piv[b] + x[f, b]) for b in range(W.shape[1])) for f in range(len(q))])


def poke(P, C, r):
    """뼈로 옮긴 천이 다리의 공 안으로 든 깊이(m)의 가장 큰 값과 든 점의 몫, 밖으로 밀 만큼"""
    o, push = [], np.zeros_like(P)
    for f in range(len(P)): d = P[f][:, None] - C[f][None]; l = np.linalg.norm(d, axis=2); g = r - l; k = g.argmax(1); z = np.arange(len(k)); o.append(g[z, k]); push[f] = d[z, k] / l[z, k][:, None] * np.maximum(g[z, k], 0)[:, None]
    o = np.array(o); return o.max(), (o > 0).mean(), push


def main(cfg, glb, folder, body, dst, check=None):
    G = json.load(open(cfg))["gown"]; O = G["move"]; O = {**O, "center": G["skirt"]["center"]}; gl = J.Glb(glb); M = np.load(folder + "/mesh.npz"); part, V0, T0 = M["part"], M["V"].astype(float), M["T"]; skirt = np.isin(part, (0, 4)) & (V0[:, 1] < O["rows"][0]); keep = (part == 0) & (V0[:, 1] < O["rows"][0] + .05)
    u, inv = np.unique(np.round(V0 * 1e5).astype(np.int64), axis=0, return_inverse=True); inv = inv.ravel(); first = np.zeros(len(u), int); first[inv[::-1]] = np.arange(len(V0))[::-1]; t = inv[T0[keep[T0].all(1)]]; use, t = np.unique(t, return_inverse=True); t = t.reshape(-1, 3); V, t = longer(V0[first[use]], t, V0[part == 4][:, 1].min()); E, B = cloth(V, t); print("치마 점 %d, 선 %d, 접히는 짝 %d" % (len(V), len(E), len(B)))
    bj, bc, br = legs(J.Glb(body)); arm = np.array([gl.jname[i].split(".")[0] in ("forearm", "hand") for i in bj]); hip = gl.jname.index("hips"); W = frame(O, V); c, rows = O["columns"], O["rows"]; piv = [np.zeros(3)]
    for y in rows[1:]:
        for k in range(c): a = 2 * np.pi * k / c; s = np.array([np.sin(a), np.cos(a)]); q = V[np.abs(V[:, 1] - y) < .06]; d = q[:, [0, 2]] - [0, O["center"]]; n = d / np.linalg.norm(d, axis=1, keepdims=True); rad = np.linalg.norm(d, axis=1)[n @ s > .95].mean(); piv.append(np.array([s[0] * rad, y, O["center"] + s[1] * rad]))
    piv = np.array(piv); g = copy.deepcopy(gl.g); gl.g, new = g, {}; clips = {}; save = {}
    for name in ("walk", "idle"):
        times, P = gl.sample(name); P = P[:, gl.joints]; n = len(times) - (1 if name == "walk" or np.abs(P[0, hip] - P[-1, hip]).max() < 1e-4 else 0); H = (P[:, hip] @ gl.ibm[hip])[:n]; LEG = np.stack([(P[:n, j] @ gl.ibm[j]) @ np.r_[x, 1] for j, x in zip(bj, bc)], 1)[..., :3]; size = br + np.where(arm, O["hand"], np.interp(bc[:, 1], [.2, .5, .8], O["clear"]))
        if name == "walk":                                                                                            # 허벅지의 공이 허리띠 밑의 치마를 정한 모양보다 부풀리지 않게, 서 있을 때 천에 닿지 않는 크기로 줄인다
            P0 = gl.sample("idle")[1][0][gl.joints]; X0 = V @ (P0[hip] @ gl.ibm[hip])[:3, :3].T + (P0[hip] @ gl.ibm[hip])[:3, 3]; C1 = np.stack([(P0[j] @ gl.ibm[j]) @ np.r_[x, 1] for j, x in zip(bj, bc)])[:, :3]; room = np.linalg.norm(X0[:, None] - C1[None], axis=2).min(0) - .002
            high = ~arm & (bc[:, 1] > O["slim"]); print("줄인 공 %d개, 가장 많이 %.1f cm" % ((high & (size > room)).sum(), (size - room)[high].max() * 100)); size = np.where(high, np.minimum(size, room), size)
        if name == "walk":                                                                                            # 게임은 디딘 발을 땅에 붙이느라 뒤로 뻗은 다리를 동작보다 더 뒤에 둔다. 그만큼(trail, m) 뒤에도 공을 둔다
            leg = np.nonzero(~arm)[0]; hy = LEG[:, leg, 1].max(); rel = LEG[:, leg, 2] - P[:n, hip, 2, 3][:, None]; back = np.clip((hy - LEG[:, leg, 1]) / (hy - .1), 0, 1) * np.clip((-rel - .04) / .16, 0, 1); far = LEG[:, leg][:, None].repeat(2, 1); far[:, 0, :, 2] -= .5 * O["trail"] * back; far[:, 1, :, 2] -= O["trail"] * back; LEG = np.concatenate([LEG, far.reshape(n, -1, 3)], 1); size = np.r_[size, size[leg], size[leg]]; rr = np.r_[br, br[leg], br[leg]]; lim = np.r_[arm, arm[leg], arm[leg]]
        else: rr, lim = br, arm
        if name == "idle": X = V @ H[0, :3, :3].T + H[0, :3, 3]; size = np.minimum(size, np.linalg.norm(X[:, None] - LEG[0][None], axis=2).min(0) - .002)          # 서 있을 때에는 정한 모양을 그대로 둔다. 공이 그 모양을 밀지 않게 줄인다
        bare = np.minimum(rr, size); F, gap = run(O, V, E, B, rows[0], size, H, LEG, O["speed"] if name == "walk" else 0., 0. if name == "walk" else O["breeze"], O["cycles"] if name == "walk" else 3)
        s = slice(None) if name == "walk" else slice(0, n, O["idle_skip"]); Hi = np.linalg.inv(H[s]); CC = np.einsum("fij,fkj->fki", Hi[:, :3, :3], LEG[s]) + Hi[:, None, :3, 3]; aim = F[s].copy(); q, x, e = fit(W, V, aim, piv, c, O["tie"])
        for _ in range(O["mend"]): aim += 1.5 * poke(placed(W, V, q, x, piv), CC, bare + (.004 if name == "walk" else 0))[2]; q, x, e = fit(W, V, aim, piv, c, O["tie"])          # 뼈로 옮기면서 다리가 비친 곳은 천을 더 밀고 다시 맞춘다
        clips[name] = (np.arange(n)[s] / 30., times[-1], q, x); save[name] = F; low = V[:, 1] < .3; [print("  %s 천을 뚫은 깊이 %.1f mm, 뚫린 점 %.2f%%" % ((nm,) + (lambda a: (a[0] * 1000, a[1] * 100))(poke(placed(W, V, q, x, piv), CC[:, u], bare[u])))) for nm, u in (("다리가", ~lim), ("손과 아래팔이", lim))]; print("%s: 밑단이 움직인 폭 %.1f cm(앞뒤), %.1f cm(옆), 주기 사이의 차이 %.1f mm, 뼈로 옮긴 오차 평균 %.1f mm, 95%% %.1f mm" % (name, np.ptp(F[:, low, 2], 0).mean() * 100, np.ptp(F[:, low, 0], 0).mean() * 100, gap * 1000, e.mean() * 1000, np.percentile(e, 95) * 1000))
    # 뼈를 더한다
    sk = g["skins"][0]; root = sk["joints"][hip]; base = len(sk["joints"]); I = gl.ibm[hip]
    for b in range(1, len(piv)):
        L = I @ np.r_[np.c_[np.eye(3), piv[b]], [[0, 0, 0, 1]]]; g["nodes"].append({"name": "skirt.%d.%02d" % ((b - 1) // c + 1, (b - 1) % c), "translation": L[:3, 3].tolist(), "rotation": R.from_matrix(L[:3, :3]).as_quat().tolist()}); k = len(g["nodes"]) - 1; g["nodes"][root].setdefault("children", []).append(k); sk["joints"].append(k)
    ib = np.array([np.r_[np.c_[np.eye(3), -p], [[0, 0, 0, 1]]] for p in piv[1:]]); old = read(g, gl.b, sk["inverseBindMatrices"]); new[sk["inverseBindMatrices"]] = np.r_[old.reshape(-1, 16), ib.transpose(0, 2, 1).reshape(-1, 16)].astype(np.float32)
    for a in g["animations"]:
        if a["name"] not in clips: continue
        t, end, q, x = clips[a["name"]]; t = np.r_[t, end]; ti = add(g, new, t.reshape(-1, 1).astype(np.float32), 5126, "SCALAR"); g["accessors"][ti].update(min=[0.0], max=[float(end)]); g["bufferViews"][g["accessors"][ti]["bufferView"]].pop("target", None)
        for b in range(1, len(piv)):
            L = np.array([I @ np.r_[np.c_[q[f, b], piv[b] + x[f, b]], [[0, 0, 0, 1]]] for f in list(range(len(q))) + [0]]); r = R.from_matrix(L[:, :3, :3]).as_quat()
            for f in range(1, len(r)): r[f] *= 1 if r[f] @ r[f - 1] >= 0 else -1
            for path, d, kind in (("rotation", r, "VEC4"), ("translation", L[:, :3, 3], "VEC3")):
                o = add(g, new, d.astype(np.float32), 5126, kind); g["bufferViews"][g["accessors"][o]["bufferView"]].pop("target", None); g["accessors"][o].pop("min", None); g["accessors"][o].pop("max", None); a["samplers"].append({"input": ti, "output": o, "interpolation": "LINEAR"}); a["channels"].append({"sampler": len(a["samplers"]) - 1, "target": {"node": sk["joints"][base + b - 1], "path": path}})
    # 천의 무게
    q = next(p for m in g["meshes"] for p in m["primitives"] if g["materials"][p["material"]]["name"] == "cloth"); at = q["attributes"]; pos = read(g, gl.b, at["POSITION"]).astype(float); j, w = read(g, gl.b, at["JOINTS_0"]).astype(int), read(g, gl.b, at["WEIGHTS_0"]).astype(float); assert np.abs(pos - V0).max() < 1e-4
    W2 = frame(O, V0[skirt]); o = np.argsort(-W2, 1)[:, :4]; ww = np.take_along_axis(W2, o, 1); ww /= ww.sum(1, keepdims=True); was = (w[skirt] * (j[skirt] == hip)).sum(1); print("골반만 따르던 치마의 점 %d / %d" % ((was > .99).sum(), len(was))); ok = np.nonzero(skirt)[0][was > .99]; o, ww = o[was > .99], ww[was > .99]; j[ok] = np.where(o == 0, hip, base + o - 1); w[ok] = ww; new[at["JOINTS_0"]] = j.astype(np.uint8); new[at["WEIGHTS_0"]] = w.astype(np.float32)
    # 겉치마 뒤에 겹친 속치마를 더 안으로 들인다. 주름이 접히면 1 cm 안쪽의 천이 겉으로 비친다
    # 속치마의 윗줄을 겉치마의 밑단 안쪽에 꿰맨다. 따로 겹쳐 두면 주름의 골에서 겉치마 밖으로 비어져 나오고, 짧게 자르면 밑단이 들릴 때 틈이 보인다. 꿰맨 줄의 위는 잘라 낸다
    out = pos[:, 1] - pos[part == 0][:, 1].min(); hem = np.nonzero((part == 0) & (out < .002))[0]; top = np.nonzero((part == 4) & (out > .002) & (out < .02))[0]; assert len(hem) == len(top) and np.linalg.norm(pos[hem][:, [0, 2]] - pos[top][:, [0, 2]], axis=1).max() < .03
    d = pos[hem][:, [0, 2]] - [0, O["center"]]; d /= np.linalg.norm(d, axis=1, keepdims=True); pos[top] = pos[hem] + np.c_[-d[:, 0] * O["sew"][0], np.full(len(hem), O["sew"][1]), -d[:, 1] * O["sew"][0]]; j[top], w[top] = j[hem], w[hem]
    tri = read(g, gl.b, q["indices"]).reshape(-1, 3).astype(int); cut = (part[tri] == 4).all(1) & (out[tri].max(1) > .02)
    new[q["indices"]] = tri[~cut].reshape(-1, 1).astype({5125: np.uint32, 5123: np.uint16}[g["accessors"][q["indices"]]["componentType"]]); new[at["POSITION"]], new[at["JOINTS_0"]], new[at["WEIGHTS_0"]] = pos.astype(np.float32), j.astype(np.uint8), w.astype(np.float32)
    print("밑단에 꿰맨 속치마의 점 %d개, 잘라 낸 삼각형 %d / %d" % (len(top), cut.sum(), (part[tri] == 4).all(1).sum()))
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True); write(g, gl.b, new, dst); print("저장", dst, "뼈 %d개 → %d개, %.1f MB" % (base, len(sk["joints"]), os.path.getsize(dst) / 1e6))
    if check: np.savez_compressed(check, V=V, T=t, balls=bc, r=br, j=bj, **save)


if __name__ == "__main__": main(*sys.argv[1:7])
