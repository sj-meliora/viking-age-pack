"""earvideo.py: 귀를 도는 영상의 그 귀와 같게 만든다. 메시의 모양을 영상의 윤곽과 주름에 맞추고, 텍스처의 빈자리에 귀만을 위한 새 칸을 만들어 영상의 그림을 옮긴다

    python3 pipeline/body/earvideo.py make  <설정.json> <바탕 폴더> <나갈 폴더> <작업 폴더>
    python3 pipeline/body/earvideo.py match <설정.json> <바탕 폴더> <게임에서 찍은 폴더> <나갈 폴더> <작업 폴더> [가는 그림을 고치는 세기 1]

바탕 폴더와 나갈 폴더에는 lady-swim.glb, lady-skin.png, lady-turn-skin.png가 있다. 영상의 장은 FRAMES 폴더에서 읽는다(facescore.py와 같다). make를 한 번 하고, 게임에서 찍은 다음(cams/lady.json의 y-74, y-60, y-40, y-20, y0), match로 색과 빛 지도를 맞춘다. 찍고 맞추기를 두세 번 되풀이한다.

왜 새 칸인가: 얼굴 아틀라스에서 귀에 배정된 자리는 1 mm에 0.7~0.9화소뿐이었다. 영상은 1 mm에 2화소라서, 어떤 그림을 옮겨도 귀가 흐렸다(사용자, 12-31: "오른쪽 귀의 컬리티가 왼쪽보다 떨어짐", "원본하고 같아지도록"). 새 칸은 1 mm에 scale화소이다.
  1. fit: 네 각도의 영상에서 읽은 귀의 윤곽(outline)과 안쪽 주름의 자리(marks)에 메시를 맞춘다. 영상 속 귀는 카메라를 푼 자리의 오차 때문에 장마다 위아래로 몇 mm씩 흔들리므로, 장마다의 이동을 함께 풀어서 뺀다. 귀가 붙은 자리는 지금 자리를 지킨다.
  2. chart: 앞에서 보이는 귀의 면을 떼어 늘어남이 가장 적게 편다(대칭 디리클레 에너지). 이음매는 귀 뒤와 뺨 쪽에 놓인다.
  3. paint: 네 장의 그림을 펴진 칸에 옮긴다. 장마다 다른 넓은 밝기는 기준 장에 맞추고, 가는 그림은 가장 똑바로 본 장에서 가져온다. 귀걸이 구멍은 지운다(살에는 점을 넣지 않는다). 뺨 쪽 이음매에서는 3차원에서 가까운 바깥 살의 색을 읽어 잇고(seam), 비워진 옛 자리는 둘레의 살로 메운다(fill).
  4. match: 게임에서 찍은 귀와 영상의 차이를, 각도에 공통인 것은 그림에, 각도마다 다른 것은 빛 지도의 층에 넣는다. 정면의 층이 가장 어두운 값(-2단)에 닿으면, 모자란 만큼 그림을 어둡게 하고 모든 층을 그만큼 밝힌다(room).
옛 칸의 귀 뒤(hollow)는 원본처럼 어두운 그늘로 칠한다. 귀의 셰이더 규칙(v_ear: 가림 없음, 고른 법선)은 새 칸의 자리에서는 듣지 않으므로, 새 점의 법선과 가림의 값에 미리 넣는다.
설정 ear_video: outline {각도: [영상 화소]}, marks {이름: [네 각도의 영상 화소, -74에서 본 메시의 화소]}, front 정면 영상의 귀 안쪽(영상 화소), holes 지울 점, uv 옛 칸의 귀 중심, at 새 칸의 중심, scale 1 mm의 화소, sigma 모양을 옮기는 부드러움(mm), cheek [x, y] 귀의 가장자리에서 뺨과 이어지는 쪽(옛 칸의 화소. x보다 크고 y보다 작은 곳), hollow [[x0, x1, y0, y1], ...](옛 칸의 화소), models 귀를 바꿀 모델(첫째가 기준이고, 나머지는 같은 삼각형을 찾아 같은 모양과 칸을 넣는다), look 셰이더의 값이 있는 파일, swing 빛 지도의 층이 놓인 각도, soft 셰이더가 밝기를 누르는 지수, hue match가 한 번에 바꾸는 빛깔과 빛 지도에 남기는 빛깔의 한도(ln)
"""
import copy, json, os, shutil, sys
from collections import defaultdict
import cv2
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sl
from matplotlib.path import Path
from PIL import Image
from scipy import ndimage as nd
from scipy.interpolate import RBFInterpolator
from scipy.optimize import minimize
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); os.chdir(os.path.join(HERE, "../.."))
import facescore as F
N = 2048; YAW = (-74., -60., -40., -20.); SHOT = ("y-74", "y-60", "y-40", "y-20", "y0")
st = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))


class Ear:
    def __init__(s, path, folder, work, z=None):
        global J, BP, BS, write
        full = os.path.abspath(path); s.cfg = json.load(open(full)); s.o = s.cfg["ear_video"]; os.makedirs(work, exist_ok=True); s.work = work; link = os.path.join(work, "video")
        if not os.path.exists(link): os.symlink(os.path.abspath(os.environ["FRAMES"]), link)
        s.v = F.Video(s.cfg, link)
        for m in ("common", "conf"): sys.modules.pop(m, None)          # people/turn에도 common이 있다
        sys.path[:] = [p for p in sys.path if "/people" not in p]
        import judge as J, bodypaint as BP, bodyscore as BS; from haircurtain import write
        s.jn = json.load(open(s.cfg["face_score"]["character"]))["join"]
        if z is None: gl = J.Glb(folder + "/" + s.o["models"][0]); q = next(q for m in gl.g["meshes"] for q in m["primitives"] if gl.g["materials"][q["material"]]["name"] == "skin"); s.X0 = s.model(J.HD.accessor(gl.g, gl.b, q["attributes"]["POSITION"]).astype(float)); s.uv = J.HD.accessor(gl.g, gl.b, q["attributes"]["TEXCOORD_0"]).astype(float); s.T = J.HD.accessor(gl.g, gl.b, q["indices"]).reshape(-1, 3).astype(int); s.r = np.hypot(*(s.uv * N - s.o["uv"]).T); _, s.first, s.g = np.unique(np.round(s.X0, 3), axis=0, return_index=True, return_inverse=True); s.g = s.g.ravel()
        else: s.X0, s.T, s.uv, s.r, s.g, s.first = (z[k] for k in ("X0", "T", "uv", "r", "g", "first"))
        s.cam = {y: s.frame(y)[0] for y in YAW + (0.,)}; s.proj = s.v.C.proj
        s.out = {float(k): np.array(v, float) for k, v in s.o["outline"].items()}; s.names = list(s.o["marks"]); s.P2 = np.array([s.o["marks"][k][:4] for k in s.names], float)

    def model(s, v): return (((v @ F.UP) - np.r_[0, s.jn["to"]]) / s.jn["scale"] + np.r_[0, s.jn["from"]]) * 1000          # glb의 묶인 자세(m) → 영상을 푼 머리의 좌표(mm)
    def back(s, q): return ((q / 1000 - np.r_[0, s.jn["from"]]) * s.jn["scale"] + np.r_[0, s.jn["to"]]) @ F.UP.T

    def frame(s, yaw):
        P = s.v.P["right"]; i = int(np.argmin(abs(np.degrees(P[:, 0]) - yaw))); return P[i], s.v.image("right", i)

    def ear(s, q): return np.array(s.v.ears(q, -60)[0])

    def normals(s, X):
        T = s.T; f = np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]]); n = np.zeros((s.g.max() + 1, 3)); [np.add.at(n, s.g[T[:, j]], f) for j in range(3)]; n = n[s.g]; return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)

    def depth(s, X, q, h=75, W=1400):
        Q = s.proj(X, q); c = s.ear(q); near = (abs(Q[:, :2] - c) < h + 20).all(1); return raster(Q, s.T[near[s.T].any(1)], c, h, W, np.zeros((len(X), 1)))[0], c - h, W / (2 * h)


def raster(Q, T, at, h, W, attr):
    """화소 자리 Q(n,3: x, y, 깊이)의 삼각형을 at 둘레 h화소의 창에 W칸으로 그린다. 반환: 깊이, 값, 삼각형 번호"""
    k = W / (2 * h); q = Q.copy(); q[:, :2] = (Q[:, :2] - (np.array(at) - h)) * k; Z = np.full((W, W), 1e9); A = np.zeros((W, W, attr.shape[1])); I = np.full((W, W), -1)
    for n, t in enumerate(T):
        a, b, c = q[t]; x0, x1 = int(max(np.floor(min(a[0], b[0], c[0])), 0)), int(min(np.ceil(max(a[0], b[0], c[0])), W - 1)); y0, y1 = int(max(np.floor(min(a[1], b[1], c[1])), 0)), int(min(np.ceil(max(a[1], b[1], c[1])), W - 1)); dd = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if x1 < x0 or y1 < y0 or abs(dd) < 1e-9: continue
        yy, xx = np.mgrid[y0:y1 + 1, x0:x1 + 1] + .5; v = ((xx - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (yy - a[1])) / dd; w = ((b[0] - a[0]) * (yy - a[1]) - (xx - a[0]) * (b[1] - a[1])) / dd; u = 1 - v - w; m = (u >= -1e-6) & (v >= -1e-6) & (w >= -1e-6); z = u * a[2] + v * b[2] + w * c[2]; s = (slice(y0, y1 + 1), slice(x0, x1 + 1)); m &= z < Z[s]
        if m.any(): Z[s][m] = z[m]; I[s][m] = n; A[s][m] = (attr[t][None] * np.stack([u[m], v[m], w[m]], 1)[..., None]).sum(1)
    return Z, A, I


def fit(s, rounds=14, W=560, h=70):
    """귀의 메시를 네 각도의 윤곽과 주름에 맞춘다"""
    X0, r, T = s.X0, s.r, s.T; right = X0[:, 0] < 0; q = s.cam[-74.]; c = s.ear(q); Q = s.proj(X0, q); near = (abs(Q[:, :2] - c) < 130).all(1) & right; T = T[near[T].all(1)]; jac = lambda X, q: np.stack([(s.proj(X + e, q) - s.proj(X - e, q))[..., :2] / 2 for e in np.eye(3)], -1)
    _, A, _ = raster(Q, T, c, h, 1120, X0); g = ((np.array([s.o["marks"][k][4] for k in s.names]) - (c - h)) * 1120 / (2 * h)).astype(int); M0 = A[g[:, 1], g[:, 0]]; x = M0.copy(); sh = np.zeros((4, 2)); n = len(x)
    for _ in range(12):          # 주름의 3차원 자리와 장마다의 이동
        M = np.zeros((n * 8 + 3, n * 3 + 8)); e = np.zeros(n * 8 + 3)
        for i, y in enumerate(YAW):
            K = jac(x, s.cam[y]); d = s.P2[:, i] - s.proj(x, s.cam[y])[:, :2] - sh[i]
            for k in range(n): a = k * 8 + i * 2; M[a:a + 2, k * 3:k * 3 + 3] = K[k]; M[a:a + 2, n * 3 + i * 2:n * 3 + i * 2 + 2] = np.eye(2); e[a:a + 2] = d[k]
        for a in (0, 1): M[n * 8 + a, a:n * 3:3] = 10; e[n * 8 + a] = -10 * (x - M0)[:, a].sum()          # 귀가 붙은 자리(좌우, 앞뒤)는 지금 자리를 지키고, 높이만 네 장의 평균에 맞춘다
        M[n * 8 + 2, n * 3 + 1::2] = 10; e[n * 8 + 2] = -10 * sh[:, 1].sum(); g = np.linalg.lstsq(np.r_[M, np.eye(n * 3 + 8) * .05], np.r_[e, np.zeros(n * 3 + 8)], rcond=None)[0]; x += g[:n * 3].reshape(-1, 3); sh += g[n * 3:].reshape(4, 2)
    out = {y: s.out[y] - sh[i] for i, y in enumerate(YAW)}; P3 = s.P2 - sh[None]; pts = X0[(r < 112) & right]; j = [0]; [j.append(int(np.min(np.linalg.norm(pts[:, None] - pts[j][None], axis=2), 1).argmax())) for _ in range(89)]
    K = np.r_[pts[j], M0]; B = lambda P: np.exp(-((P[:, None] - K[None]) ** 2).sum(-1) / (2 * s.o["sigma"] ** 2)); hold = X0[(r > 150) & (r < 260) & right]; hold = hold[::max(1, len(hold) // 150)]; X = X0.copy(); co = np.zeros((len(K), 3)); fade = (np.clip((190 - r) / 40, 0, 1) * right)[:, None]
    for it in range(rounds):
        R, Y, stat = [], [], []

        def add(P0, q, cur, tgt, nrm, w):
            Jc = jac(cur, q); b = B(P0); e = tgt - s.proj(cur, q)[:, :2]
            for n in ([nrm] if nrm is not None else [np.tile(v, (len(P0), 1)) for v in np.eye(2)]): g = np.einsum("ni,nik->nk", n, Jc); R.append((w * np.einsum("nk,nm->nmk", g, b)).reshape(len(P0), -1)); Y.append(w * ((n * e).sum(1) + np.einsum("nk,nk->n", g, b @ co)))
        for i, y in enumerate(YAW):
            q = s.cam[y]; c = s.ear(q); k = W / (2 * h); Z, A, _ = raster(s.proj(X, q), T, c, h, W, np.c_[X, X0, r]); lo = nd.maximum_filter(np.where(Z < 1e8, Z, 400.), 3); yy, xx = np.nonzero((Z < 1e8) & (lo - Z > 2.5) & (A[..., 6] < 112)); E = np.stack([xx + .5, yy + .5], 1) / k + c - h
            O = along(out[y], 1.5); t = np.gradient(O, axis=0); nn = np.stack([t[:, 1], -t[:, 0]], 1); nn /= np.linalg.norm(nn, axis=1, keepdims=True); d, j = cKDTree(E).query(O); ok = d < (14 if it < 5 else 9); stat.append(np.abs(((E[j] - O) * nn).sum(1))[ok].mean() / 2.04); j = j[ok]; P0, cur = A[yy[j], xx[j], 3:6], A[yy[j], xx[j], :3]
            add(P0, q, cur, O[ok], nn[ok], 1.); add(P0, q, cur, O[ok], None, .25); add(M0, q, M0 + B(M0) @ co, P3[:, i], None, 1.5)
        for a in range(3): z = np.zeros((len(hold), len(K) * 3)); z[:, a::3] = B(hold) * 3; R.append(z); Y.append(np.zeros(len(z)))
        M, V = np.concatenate(R), np.concatenate(Y); co = np.linalg.solve(M.T @ M + np.kron(B(K), np.eye(3)) * 2.2 + 1e-3 * np.eye(len(K) * 3), M.T @ V).reshape(-1, 3); X = X0 + B(X0) @ co * fade
    print("귀의 모양: 윤곽의 차이(mm) %s, 주름의 차이 %.1f mm, 가장 크게 옮긴 양 %.1f mm" % (np.round(stat, 2), np.linalg.norm(M0 + B(M0) @ co - x, axis=1).mean(), np.linalg.norm(X - X0, axis=1).max())); return X, sh, M0 + B(M0) @ co


def along(o, step): t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(o, axis=0), axis=1))]; g = np.arange(0, t[-1], step); return np.stack([np.interp(g, t, o[:, j]) for j in (0, 1)], 1)


def chart(s, X):
    """앞에서 보이는 귀의 면을 떼어 편다"""
    T, g = s.T, s.g; Y = X[s.first]; Tw = g[T]; cen = (s.uv * N)[T].mean(1); r = np.hypot(*(cen - s.o["uv"]).T); right = s.X0[T].mean(1)[:, 0] < 0; seen = np.zeros(len(T), bool)
    for y in YAW + (0.,):
        q = s.cam[y]; Q = s.proj(X, q); c = s.ear(q) + [0, 4]; k = np.flatnonzero((abs(Q[:, :2] - c) < 86).all(1)[T].any(1)); I = raster(Q, T[k], c, 66, 700, np.zeros((len(X), 1)))[2]; seen[k[np.bincount(I[I >= 0], minlength=len(k)) > 3]] = True
    ed, nb = defaultdict(list), defaultdict(set); [ed[tuple(sorted((t[a], t[b])))].append(i) for i, t in enumerate(Tw) for a, b in ((0, 1), (1, 2), (2, 0))]; [nb[a].update(e) for e in ed.values() for a in e]

    def largest(E):
        left, best = set(np.flatnonzero(E)), set()
        while left:
            k = [left.pop()]; comp = set(k)
            while k:
                for j in nb[k.pop()] & left: left.discard(j); comp.add(j); k.append(j)
            if len(comp) > len(best): best = comp
        o = np.zeros(len(T), bool); o[list(best)] = True; return o

    def loops(E):
        he = {(t[a], t[b]) for t in Tw[E] for a, b in ((0, 1), (1, 2), (2, 0))}; nx = defaultdict(list); [nx[a].append(b) for a, b in he if (b, a) not in he]; L = []
        while nx:
            a = next(iter(nx)); l = [a]
            while True:
                b = nx[l[-1]].pop()
                if not nx[l[-1]]: del nx[l[-1]]
                if b == a: break
                l.append(b)
            L.append(l)
        return L
    E = largest(seen & right & (r < 100)); E = E | np.isin(np.arange(len(T)), [j for i in np.flatnonzero(E) for j in nb[i]]); wide = right & (r < 400)
    for _ in range(9):
        E = largest(E | (wide & ~E & ~largest(wide & ~E))); L = loops(E); bad = np.flatnonzero(np.bincount(np.concatenate(L), minlength=len(Y)) > 1)
        if len(L) == 1 and not len(bad): break
        E |= np.isin(Tw, bad).any(1) & right
    ids, ff = np.unique(Tw[E], return_inverse=True); ff = ff.reshape(-1, 3); P = Y[ids]; n = len(ids); re = -np.ones(len(Y), int); re[ids] = np.arange(n); bd = re[np.array(max(loops(E), key=len))]
    A = sp.lil_matrix((n, n))
    for t in ff:
        for a, b in ((0, 1), (1, 2), (2, 0)): A[t[a], t[b]] = A[t[b], t[a]] = 1
    A = A.tocsr(); Lp = (sp.diags(np.asarray(A.sum(1)).ravel()) - A).tocsr(); l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P[np.r_[bd, bd[0]]], axis=0), axis=1))]; ang = l[:-1] / l[-1] * 2 * np.pi; inn = np.setdiff1d(np.arange(n), bd); U = np.zeros((n, 2)); U[bd] = np.stack([np.cos(ang), np.sin(ang)], 1); U[inn] = sl.spsolve(Lp[inn][:, inn].tocsc(), -Lp[inn][:, bd] @ U[bd])
    e1, e2 = P[ff[:, 1]] - P[ff[:, 0]], P[ff[:, 2]] - P[ff[:, 0]]; l1 = np.linalg.norm(e1, axis=1); x = (e2 * e1).sum(1) / l1; hh = np.sqrt(np.maximum((e2 ** 2).sum(1) - x ** 2, 1e-6)); G = np.zeros((len(ff), 2, 2)); G[:, 0, 0], G[:, 0, 1], G[:, 1, 1] = 1 / l1, -x / (l1 * hh), 1 / hh; ar = np.maximum(l1 * hh / 2, .02); U *= np.sqrt(ar.sum() / np.pi); edge = lambda U: np.stack([U[ff[:, 1]] - U[ff[:, 0]], U[ff[:, 2]] - U[ff[:, 0]]], 2); U[:, 1] *= np.sign(np.linalg.det(edge(U)).mean())

    def energy(v):
        U = v.reshape(-1, 2); K = edge(U) @ G; det = np.linalg.det(K)
        if (det <= 1e-9).any(): return 1e12, np.zeros_like(v)
        fr = (K ** 2).sum((1, 2)); cof = np.stack([np.stack([K[:, 1, 1], -K[:, 1, 0]], 1), np.stack([-K[:, 0, 1], K[:, 0, 0]], 1)], 1); d = (2 * K * (1 + 1 / det ** 2)[:, None, None] - 2 * (fr / det ** 3)[:, None, None] * cof) * ar[:, None, None] @ G.transpose(0, 2, 1); g = np.zeros_like(U); np.add.at(g, ff[:, 1], d[:, :, 0]); np.add.at(g, ff[:, 2], d[:, :, 1]); np.add.at(g, ff[:, 0], -d.sum(2)); return (ar * (fr + fr / det ** 2)).sum(), g.ravel()
    v = U.ravel()
    for _ in range(4): m = minimize(energy, v, jac=True, method="L-BFGS-B", options=dict(maxiter=600, maxfun=900, maxcor=30)); v = m.x
    U = v.reshape(-1, 2); print("귀의 새 칸: 점 %d개, 면 %d개, 늘어난 정도 %.2f(4가 가장 좋음)" % (n, len(ff), m.fun / ar.sum()))
    a, _, b = np.linalg.svd((U - U.mean(0)).T @ (lambda p: p - p.mean(0))(s.proj(P, s.cam[-60.])[:, :2])); return E, ids, ff, (U - U.mean(0)) @ (a @ b) * s.o["scale"] + s.o["at"], bd          # 그림에서처럼 귀의 위가 위로 오게 세운다


class Cell:
    """새 칸의 화소마다의 자리"""
    def __init__(c, s, X, E, ids, ff, U, bd):
        c.sc = s.o["scale"]; (c.r, c.c), k, w = BP.texels(U / N, ff, N); t = ff[k]; P = X[s.first][ids]; mix = lambda v: (v[t] * w[..., None]).sum(1); c.P = mix(P); c.n = mix(s.normals(X)[s.first][ids]); c.n /= np.linalg.norm(c.n, axis=1, keepdims=True); c.old = ((s.uv[s.T[E]] * N)[k] * w[..., None]).sum(1); c.xy = np.stack([c.c + .5, c.r + .5], 1); c.b0, c.b1 = np.floor(U.min(0)).astype(int) - 30, np.ceil(U.max(0)).astype(int) + 30; c.H, c.W = c.b1[1] - c.b0[1], c.b1[0] - c.b0[0]; c.at = (c.r - c.b0[1], c.c - c.b0[0]); c.box = (slice(c.b0[1], c.b1[1]), slice(c.b0[0], c.b1[0]))
        c.bd = ids[bd]; bx = (s.uv[s.first][ids] * N)[bd]; ch = (bx[:, 1] < s.o["cheek"][1]) & (bx[:, 0] > s.o["cheek"][0]); c.cheek = c.bd[ch]; c.near = cKDTree(U[bd][ch]).query(c.xy)[0] / c.sc

    def img(c, v): a = np.zeros((c.H, c.W) + v.shape[1:]); a[c.at] = v; return a

    def spread(c, v, m, s0, floor=.02):          # 무게가 있는 값을 s0(화소)로 고르게 하고, 빈 자리는 더 넓은 값으로 이어 채운다
        G = c.img(np.c_[v * m[:, None], m]); out = np.zeros((c.H, c.W, v.shape[1])); done = np.zeros((c.H, c.W, 1))
        for q in s0 * 2. ** np.arange(7): b = np.stack([nd.gaussian_filter(G[..., i], q) for i in range(G.shape[2])], -1); a = np.clip(b[..., -1:] / floor, 0, 1) * (1 - done); out += b[..., :-1] / np.maximum(b[..., -1:], 1e-9) * a; done += a
        return out[c.at]

    def put(c, im, v, pad=14):          # 칸에 값을 넣고 둘레를 번지게 채운다
        on = c.img(np.ones(len(v))) > 0; e = nd.distance_transform_edt(~on, return_indices=True); m = e[0] < pad; w = im[c.box]; w[m] = c.img(v)[e[1][0][m], e[1][1][m]]


def save(src, dst, skin, turn, cell_alpha=None):
    A = np.asarray(Image.open(src + "/lady-skin.png")); a = A[..., 3].astype(float).copy() if A.shape[2] == 4 else None
    if a is not None and cell_alpha: cell_alpha[0].put(a, cell_alpha[1])
    o = np.clip(skin + .5, 0, 255).astype(np.uint8); Image.fromarray(o if a is None else np.dstack([o, np.clip(a + .5, 0, 255).astype(np.uint8)])).save(dst + "/lady-skin.png"); Image.fromarray(np.clip(np.round(turn), 0, 255).astype(np.uint8).reshape(-1, turn.shape[2], 3)).save(dst + "/lady-turn-skin.png")
    for f in os.listdir(src):
        if not os.path.exists(dst + "/" + f): shutil.copy(src + "/" + f, dst + "/" + f)


def layers(folder): B = np.asarray(Image.open(folder + "/lady-turn-skin.png").convert("RGB")).astype(float); return B.reshape(-1, B.shape[1], B.shape[1], 3).copy()


def fill(s, E, a):
    """새 칸으로 옮겨 간 귀의 옛 자리를 둘레의 살로 메운다. 그대로 두면 옛 귀의 밝은 가장자리가 이음매로 새어 나와 귀 앞에 가는 선이 생긴다"""
    n = len(a); q = n / N; cov = lambda T: (lambda m, rc: (m.__setitem__(rc, True), m)[1])(np.zeros((n, n), bool), BP.texels(s.uv, T, n)[0]); out = cov(s.T[~E & (s.r[s.T] < 420).any(1)]); hole = nd.binary_dilation(cov(s.T[E]), iterations=max(1, int(2 * q))) & ~nd.binary_erosion(out, iterations=max(1, int(2 * q))); src = (out & ~hole).astype(float); v, w = np.zeros_like(a), np.zeros((n, n, 1))
    for g in np.array([2, 4, 8, 16, 32, 64]) * q: b = nd.gaussian_filter(src, g)[..., None]; m = np.clip(b / .05, 0, 1) * (1 - w); v += np.stack([nd.gaussian_filter(a[..., i] * src, g) for i in range(3)], -1) / np.maximum(b, 1e-9) * m; w += m
    r = a.copy(); r[hole] = (v / np.maximum(w, 1e-6))[hole]; return r


def seam(s, X, E, c):
    """뺨 쪽 이음매의 바깥 살에서 값을 읽는 함수. 새 칸의 화소마다 3차원에서 가까운 바깥 살의 값을 고르게 섞는다"""
    P = X[s.T]; b = X[s.first][c.cheek]; t = s.T[~E & (cKDTree(b).query(P.mean(1))[0] < 14)]; (r, q), k, w = BP.texels(s.uv, t, N); Q = (X[t[k]] * w[..., None]).sum(1); i = np.flatnonzero(cKDTree(b).query(Q)[0] < 6); i = i[::max(1, len(i) // 20000)]; d, j = cKDTree(Q[i]).query(c.P, k=40); g = np.exp(-((d - d[:, :1]) / 1.) ** 2 / 2); g /= g.sum(1, keepdims=True); x, y = (q[i][j] + .5) / N, (r[i][j] + .5) / N

    def read(a): n = len(a); return np.stack([(nd.map_coordinates(a[..., v], [y.ravel() * n - .5, x.ravel() * n - .5], order=1, mode="nearest").reshape(g.shape) * g).sum(1) for v in range(3)], 1)
    return read


def make(cfg, src, dst, work):
    s = Ear(cfg, src, work); o = s.o; os.makedirs(dst, exist_ok=True); X, sh, Mm = fit(s); E, ids, ff, U, bd = chart(s, X); c = Cell(s, X, E, ids, ff, U, bd); old = np.asarray(Image.open(src + "/lady-skin.png").convert("RGB")).astype(float); look = lambda a, at: np.stack([nd.map_coordinates(a[..., b], [at[:, 1] - .5, at[:, 0] - .5], order=1, mode="nearest") for b in range(a.shape[-1])], 1); was = np.log(np.maximum(look(old, c.old), 2)); old = fill(s, E, old); rim = seam(s, X, E, c); oc = np.log(np.maximum(rim(old), 2)); C_, G, HV, OW = [], [], [], []
    front = (st((o["cheek"][1] - 2 - c.old[:, 1]) / 30) * st((c.old[:, 0] - o["cheek"][0]) / 15))[:, None]          # 뺨 쪽은 귀의 흔들림을 따라가지 않는다
    for j, y in enumerate(YAW):
        q = s.cam[y]; a = s.frame(y)[1].copy(); m = np.zeros(a.shape[:2], np.uint8); [cv2.circle(m, (int(round(v[0] * 8)), int(round(v[1] * 8))), 21, 255, -1, shift=3) for v in o["holes"].get("%g" % y, [])]; a = cv2.inpaint(a, m, 3, cv2.INPAINT_TELEA).astype(float); Z, c0, k = s.depth(X, q); pr = s.proj(c.P, q); p = (pr[:, :2] - c0) * k; W = len(Z); inn = ((p > 1) & (p < W - 2)).all(1); i = np.clip(p.astype(int), 0, W - 1); vis = inn & (pr[:, 2] < Z[i[:, 1], i[:, 0]] + .5); face = np.abs((c.n @ s.v.C.rot(*q[:3]).T)[:, 2])
        M2 = s.proj(Mm, q)[:, :2] + sh[j]; O = s.out[y]; ok = np.min(np.linalg.norm(M2[:, None] - O[None], axis=2), 1) > 4; f = RBFInterpolator(np.r_[M2[ok], O[::3]], np.r_[(s.P2[:, j] - M2)[ok], np.zeros_like(O[::3])], kernel="thin_plate_spline", smoothing=2.); e = pr[:, :2] + sh[j]; at = (e + f(e)) * (1 - front) + pr[:, :2] * front          # 주름의 자리에 맞춰 그림을 조금 당긴다. 윤곽 위에서는 당기지 않는다
        dist = cKDTree(along(O, .7)).query(at)[0]; ins = Path(np.r_[O, [[O[-1, 0] + 60, O[-1, 1] - 5], [O[-1, 0] + 90, O[0, 1] - 40], [O[0, 0] + 10, O[0, 1] - 6]]]).contains_points(at); col = np.stack([nd.map_coordinates(nd.gaussian_filter(a[..., b], .35), [at[:, 1], at[:, 0]], order=3, mode="nearest") for b in range(3)], 1)
        hv = vis * ins * st((dist - 1.2) / 1.6) * st((face - .05) / .2); C_.append(np.log(np.maximum(col, 2))); G.append(vis * ins * st((dist - 1.2) / 1.6) * face ** 2 * (.9, 1., .5, .1)[j] + hv * 1e-4); HV.append(hv); OW.append(vis * ~ins * st((dist - .5) / 1.5) * st((face - .05) / .2) * (j < 2))
    L = [C_[1] if j == 1 else C_[j] + c.spread(C_[1] - C_[j], np.minimum(G[j], G[1]), 3 * c.sc, .01) for j in range(4)]; G = np.stack(G); best = G.max(0); wt = (G / np.maximum(best, 1e-6)) ** 4 * G; L = (np.stack(L) * wt[..., None]).sum(0) / np.maximum(wt.sum(0), 1e-12)[:, None]; have = np.max(HV, 0); have = np.minimum(have, c.spread(have[:, None], np.ones(len(have)), 1.2)[:, 0] ** 2 * 1.3); keep = np.clip(np.max(OW, 0) - have, 0, 1)          # keep: 귀의 윤곽 밖으로 보이는 자리(위의 머리띠와 머리카락)는 옛 그림을 지킨다
    near = (c.near < 5) & (have > .5) & (c.old[:, 1] < o["cheek"][1]); K = np.median((oc - L)[near], 0); have2 = np.clip(have + keep, 0, 1); L = (L * have[:, None] + (was - K) * keep[:, None]) / np.maximum(have + keep, 1e-6)[:, None]; L = L * have2[:, None] + c.spread(L, have2, 1.5, .05) * (1 - have2[:, None]); hi = c.spread(L, have2 * np.clip(best / .2, .01, 1), 1.5 * c.sc, .02); L = L - np.maximum(L - hi, 0) * (st((.03 - G[:3].max(0)) / .025) * (1 - keep))[:, None] + K          # 거의 정면의 장에서만 비스듬히 보이는 자리(주름의 속)는 둘레보다 밝아지지 않게 한다
    v = c.spread(oc - L, near.astype(float), 2.5 * c.sc, 1e-4); L = L + v * st((7 - c.near) / 6)[:, None]; a = st((3.2 - c.near) / 2.6)[:, None]; L = L * (1 - a) + oc * a
    new = old.copy(); yy, xx = np.mgrid[:N, :N]
    for b in o["hollow"]: a = (st((xx - b[0]) / 6) * st((b[1] - xx) / 6) * st((yy - b[2]) / 6) * st((b[3] - yy) / 6))[..., None]; new = new * (1 - a) + np.array([46., 34, 25]) * (.75 + .25 * np.clip(old.mean(2, keepdims=True) / 90, 0, 2)) * a
    c.put(new, np.exp(L))
    A = np.asarray(Image.open(src + "/lady-skin.png")).astype(float); al = look(A[..., 3:], c.old)[:, 0] if A.shape[2] == 4 else None; flat = al is not None and np.median(al[(c.old[:, 0] > 690) & (c.old[:, 1] < o["cheek"][1])]); Bm = layers(src); n = Bm.shape[1]; q = N // n; cell = np.clip(c.old / q, 0, n - 1)
    for i in range(len(Bm)): Bm[i] = fill(s, E, Bm[i]); sm = np.stack([nd.gaussian_filter(Bm[i][..., b], 5) for b in range(3)], -1); a = st((4 - c.near) / 3)[:, None]; down(c, Bm[i], look(sm, cell) * (1 - a) + rim(Bm[i]) * a, n, False)
    save(src, dst, new, Bm, None if al is None else (c, np.where((c.near < 4) | (keep > .5), al, flat)))
    np.savez(work + "/ear.npz", X=X, X0=s.X0, T=s.T, uv=s.uv, r=s.r, g=s.g, first=s.first, E=E, ids=ids, ff=ff, U=U, bd=bd, C=np.stack(C_), HV=np.stack(HV), keep=keep); print("뺨과 이어지는 색(ln) %s" % K.round(2))
    for m in o["models"]: graft(s, X, E, ids, ff, U, src + "/" + m, dst + "/" + m)


def twin(s, gl, a, T):
    """다른 모델(옷 입은 모델)의 귀에서 같은 삼각형을 찾는다. 텍스처 자리가 같은 삼각형에서 시작해 이웃으로 넓힌다. 반환: 점의 짝(없으면 -1), 면의 짝(없으면 -1)"""
    uv = a["TEXCOORD_0"].astype(float); P = a["POSITION"].astype(float); g = np.unique(np.round(P, 6), axis=0, return_inverse=True)[1].ravel(); key = lambda u: np.round(u * N, 0).astype(int); mine = {}; V, D = np.full(len(s.X0), -1), np.full(len(s.T), -1); near = np.flatnonzero((s.r[s.T] < 230).any(1) & (s.X0[s.T].mean(1)[:, 0] < 0))
    ea, eb = defaultdict(list), defaultdict(list); [ea[tuple(sorted((s.g[t[i]], s.g[t[(i + 1) % 3]])))].append((n, i)) for n in near for t in [s.T[n]] for i in range(3)]; [eb[tuple(sorted((g[t[i]], g[t[(i + 1) % 3]])))].append((n, i)) for n, t in enumerate(T) for i in range(3)]
    for n, t in enumerate(T): mine[tuple(sorted(map(tuple, key(uv[t]))))] = n
    todo = []
    for n in near:
        k = key(s.uv[s.T[n]]); d = mine.get(tuple(sorted(map(tuple, k))))
        if d is None or len({tuple(v) for v in k}) < 3: continue
        q = key(uv[T[d]]); o = [int(np.flatnonzero((q == v).all(1))[0]) for v in k]
        if (o[1] - o[0]) % 3 == 1: D[n] = d; V[s.T[n]] = T[d][o]; todo.append((n, o[0]))
    while todo:
        n, r0 = todo.pop()
        for i in range(3):
            e = [x for x in ea[tuple(sorted((s.g[s.T[n][i]], s.g[s.T[n][(i + 1) % 3]])))] if x[0] != n]; td = T[D[n]]; f = [x for x in eb[tuple(sorted((g[td[(i + r0) % 3]], g[td[(i + 1 + r0) % 3]])))] if x[0] != D[n]]
            if len(e) == 1 and len(f) == 1 and D[e[0][0]] < 0: m, a0 = e[0]; d, b0 = f[0]; r1 = (b0 - a0) % 3; D[m] = d; V[s.T[m]] = np.where(V[s.T[m]] < 0, T[d][[(x + r1) % 3 for x in range(3)]], V[s.T[m]]); todo.append((m, r1))
    return V, D


def graft(s, X, E, ids, ff, U, src, dst):
    """맞춘 귀의 모양과 새 칸을 모델에 넣는다"""
    gl = J.Glb(src); q = next(q for m in gl.g["meshes"] for q in m["primitives"] if gl.g["materials"][q["material"]]["name"] == "skin"); a = {k: J.HD.accessor(gl.g, gl.b, v) for k, v in q["attributes"].items()}; T = J.HD.accessor(gl.g, gl.b, q["indices"]).reshape(-1, 3).astype(int); R = {k: v.astype(float).copy() for k, v in a.items()}; same = len(a["POSITION"]) == len(s.X0) and np.abs(s.model(R["POSITION"]) - s.X0).max() < .01
    if same: V, D = np.arange(len(s.X0)), np.arange(len(T)); new = X; at = s.X0
    else:
        V, D = twin(s, gl, a, T); at = s.model(R["POSITION"]); k = cKDTree(R["TEXCOORD_0"] * N).query(s.uv * N); ok = (k[0] < .3) & (s.r > 230) & (s.X0[:, 2] > np.median(s.X0[:, 2])); A, B = s.X0[ok], at[k[1][ok]]
        for _ in range(4): h = (A - A.mean(0)).T @ (B - B.mean(0)); u, _, w = np.linalg.svd(h); M = (u @ np.diag([1, 1, np.linalg.det(u @ w)]) @ w); e = np.linalg.norm((A - A.mean(0)) @ M + B.mean(0) - B, axis=1); c = (A.mean(0), M, B.mean(0)); keep_ = e < np.percentile(e, 70); A, B = A[keep_], B[keep_]
        new = (X - c[0]) @ c[1] + c[2]
    if (D[E] < 0).any(): raise SystemExit("%s: 짝을 찾지 못한 귀의 면 %d개" % (src, (D[E] < 0).sum()))
    fade = 1. if same else np.clip((190 - s.r) / 40, 0, 1)[:, None]; i = np.flatnonzero(V >= 0); g = np.unique(np.round(at, 3), axis=0, return_inverse=True)[1].ravel(); mv = np.zeros((g.max() + 1, 3)); mv[g[V[i]]] = ((new[i] - at[V[i]]) * (fade if same else fade[i])); Y = at + mv[g]; moved = np.linalg.norm(Y - at, axis=1) > 1e-6          # 같은 자리의 점은 함께 옮긴다

    def normals(Z): f = np.cross(Z[T[:, 1]] - Z[T[:, 0]], Z[T[:, 2]] - Z[T[:, 0]]); n = np.zeros((g.max() + 1, 3)); [np.add.at(n, g[T[:, j]], f) for j in range(3)]; n = n[g]; return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    R["POSITION"][moved] = s.back(Y[moved]); d = normals(Y) - normals(at); t = np.linalg.norm(d, axis=1) > 1e-4; n1 = R["NORMAL"] + d @ F.UP.T; R["NORMAL"][t] = (n1 / np.linalg.norm(n1, axis=1, keepdims=True))[t]
    f = np.zeros(len(ids), int); f[ff.ravel()] = V[s.T[E]].ravel(); ad = {k: R[k][f] for k in R}; k_ = json.load(open(s.o["look"]))["look"]; e, fl = k_["ear"], k_["ear_flat"]; ue = s.uv[s.first][ids]; ve = (1 - st((np.hypot((ue[:, 0] - e[0] - k_["ear_other"]) / e[2], (np.minimum(ue[:, 1], 1 - ue[:, 1]) - e[1]) / e[3]) - .8) / .4))[:, None]; side = np.array([-fl[1], fl[2], fl[3]]); side /= np.linalg.norm(side); v = ad["NORMAL"] * (1 - ve * fl[0]) + side * ve * fl[0]; ad["NORMAL"] = v / np.linalg.norm(v, axis=1, keepdims=True); ad["COLOR_0"] = ad["COLOR_0"] * (1 - ve) + 128 / 255 * ve; ad["TEXCOORD_0"] = U / N
    T2 = T.copy(); T2[D[E]] = len(at) + ff; j = copy.deepcopy(gl.g); at_ = q["attributes"]; put = {at_[k]: np.vstack([R[k], ad[k]]).astype(a[k].dtype) for k in at_}; put[q["indices"]] = T2.reshape(-1, 1).astype(np.uint32); j["accessors"][q["indices"]]["componentType"] = 5125; write(j, gl.b, put, dst); print("%s: 점 %d → %d개, 귀에서 옮긴 양 가운데값 %.1f mm, 가장 크게 %.1f mm" % (os.path.basename(dst), len(at), len(at) + len(f), np.median(np.linalg.norm(Y - at, axis=1)[moved]), np.linalg.norm(Y - at, axis=1).max()))


def down(c, layer, v, n, add=True):
    """칸의 화소 값을 빛 지도의 한 층(n x n)에 넣는다"""
    q = N // n; i = (c.r // q, c.c // q); cnt = np.zeros((n, n)); np.add.at(cnt, i, 1); w = np.zeros((n, n, 3)); np.add.at(w, i, v); w /= np.maximum(cnt, 1)[..., None]; e = nd.distance_transform_edt(cnt == 0, return_indices=True); m = e[0] < 4; w = w[e[1][0], e[1][1]]; layer[m] = layer[m] * add + w[m]


def room(c, B, L, src, lim=1.8):
    """정면의 층이 빛 지도의 가장 어두운 값(-2단)에 닿아 더 어두워지지 못하는 만큼을 잰다(ln). 그림을 이만큼 어둡게 하고 모든 층을 이만큼 밝히면, 옆에서 본 밝기는 그대로이고 정면만 더 어두워질 수 있다"""
    q = N / B.shape[1]; at = lambda l: np.stack([nd.map_coordinates(B[l, ..., k].astype(float), [(c.r + .5) / q - .5, (c.c + .5) / q - .5], order=1, mode="nearest") for k in range(3)], -1); v = [((at(l) - 128) / 127 * 2 * np.log(2) + L[l]).mean(-1) for l in range(3)]; up = lim * np.log(2) - np.maximum(v[0], v[1]); s = np.clip(np.minimum(-lim * np.log(2) - v[2], up), 0, None)
    return np.maximum(c.spread(s[:, None], np.ones(len(s)), 2 * c.sc), 0)


def tame(c, B, hue):
    """새 칸의 빛 지도에서 빛깔을 hue(ln)로 묶고 조금 고르게 한다. 윤곽 위의 점은 각도마다 머리카락이나 배경을 읽기 쉬워서, 한 각도에서는 붉고 다음 각도에서는 푸른 점이 생긴다"""
    n = B.shape[1]; q = N / n; y0, y1, x0, x1 = int(c.box[0].start / q), int(np.ceil(c.box[0].stop / q)), int(c.box[1].start / q), int(np.ceil(c.box[1].stop / q)); on = np.zeros((N, N), bool); on[c.r, c.c] = True; on = nd.binary_dilation(on, iterations=12)[int(q / 2)::int(q), int(q / 2)::int(q)][y0:y1, x0:x1]; k = np.log(2) * 2 / 127
    for l in range(len(B)): a = B[l, y0:y1, x0:x1]; v = (a - 128) * k; w = np.maximum(nd.gaussian_filter(on.astype(float), 1.), 1e-3); g = v.mean(-1, keepdims=True); t = np.stack([nd.gaussian_filter((v - g)[..., i] * on, 1.) / w for i in range(3)], -1); a[on] = (128 + (g + np.clip(t, -hue, hue)) / k)[on]


def match(cfg, src, shots, dst, work, detail=1.):
    z = np.load(work + "/ear.npz"); s = Ear(cfg, None, work, z); o = s.o; X, E, ids = z["X"], z["E"], z["ids"]; C_, HV, KO = z["C"], z["HV"], z["keep"]; os.makedirs(dst, exist_ok=True); c = Cell(s, X, E, ids, z["ff"], z["U"], z["bd"]); T = s.T; lin = lambda a: np.log(BS.lin(np.clip(a, 0, 255) / 255.) + 2e-3); cams = json.load(open(shots + "/cams.json")); smp = lambda im, y, x: np.stack([nd.map_coordinates(im[..., b], [y, x], order=1, mode="nearest") for b in range(3)], 1)
    out = np.flatnonzero(~E & np.isin(s.g[T], c.cheek).any(1) & (X[T].mean(1)[:, 0] < 0)); Qo = X[T[out]].mean(1); R, M = [], []; Y = YAW + (0.,)          # 뺨 쪽 이음매의 바깥 살
    for j, y in enumerate(Y):
        k = cams[SHOT[j]]; q = s.v.P[k["video"]][k["frame"]]; g = np.asarray(Image.open(shots + "/noon-%s.png" % SHOT[j]).convert("RGB")); v = s.v.image(k["video"], k["frame"]).astype(float); im = cv2.warpAffine(g, np.array([[1, 0, q[4] - g.shape[1] / 2], [0, 1, q[5] - g.shape[0] / 2]], float), (v.shape[1], v.shape[0]), borderMode=cv2.BORDER_REPLICATE).astype(float); im = lin(nd.gaussian_filter(im, (.4, .4, 0))); pr = s.proj(c.P, q); gv = smp(im, pr[:, 1] - .5, pr[:, 0] - .5); Z, c0, kk = s.depth(X, q); W = len(Z); xy = (pr[:, :2] - c0) * kk; inn = ((xy > 2) & (xy < W - 3)).all(1); i = np.clip(xy.astype(int), 0, W - 1); zz = Z[i[:, 1], i[:, 0]]; vis = inn & (pr[:, 2] < zz + .5); edge = st(1 - (nd.maximum_filter(np.where(Z < 1e8, Z, 1e3), 7)[i[:, 1], i[:, 0]] - zz - 2.) / 4); face = np.clip(np.abs((c.n @ s.v.C.rot(*q[:3]).T)[:, 2]), .05, 1)
        if y < 0: tv = lin(np.exp(C_[j])); m = vis * edge * HV[j] * face ** 2
        else:          # 정면에서는 귀의 안쪽이 거의 보이지 않아 넓은 밝기만 맞춘다
            yy, xx = np.mgrid[:v.shape[0], :v.shape[1]]; ins = nd.binary_erosion(Path(o["front"]).contains_points(np.c_[xx.ravel() + .5, yy.ravel() + .5]).reshape(yy.shape), iterations=2).astype(float); w = nd.gaussian_filter(ins, 5); b = np.stack([nd.gaussian_filter(lin(v)[..., a] * ins, 5) for a in range(3)], -1) / np.maximum(w, 1e-4)[..., None]; e = nd.distance_transform_edt(w < .02, return_distances=False, return_indices=True); tv = smp(b[e[0], e[1]], pr[:, 1] + 1., pr[:, 0] + 4.); m = vis * edge * face * .7; tv = tv + gv - c.spread(gv, m, 2.5 * c.sc)
        po = s.proj(Qo, q); xo = ((po[:, :2] - c0) * kk).astype(int); ok = ((xo > 2) & (xo < W - 3)).all(1); vo = np.zeros(len(po), bool); vo[ok] = po[ok, 2] < Z[xo[ok, 1], xo[ok, 0]] + .6
        if vo.sum() > 3: go = smp(np.stack([nd.gaussian_filter(im[..., b], 1.) for b in range(3)], -1), po[vo, 1] - .5, po[vo, 0] - .5); d, i = cKDTree(Qo[vo]).query(c.P, k=min(6, vo.sum())); w = np.exp(-(d / 4) ** 2 / 2) + 1e-9; a = st((7 - d[:, 0]) / 6)[:, None]; tv = tv * (1 - a) + (go[i] * w[..., None]).sum(1) / w.sum(1)[:, None] * a; m = np.maximum(m, vis * a[:, 0] * .5)          # 이음매 가까이에서는 바깥 살의 색으로 이어지게 한다
        R.append(tv - gv); M.append(m); d = (tv - gv)[m > .1]; print("%s: 원본과의 차이(ln) 평균 %s, 크기 %.2f" % (SHOT[j], d.mean(0).round(2), np.abs(d).mean()))
    R, M = np.stack(R), np.stack(M) * (1 - KO); best = M[:4].max(0); wt = (M[:4] / np.maximum(best, 1e-6)) ** 4 * M[:4] + 1e-9; A = np.zeros((5, 3)); x, x2 = o["swing"]          # 빛 지도의 층: 0 옆(-78°), 1 비스듬히(-42.4°), 2 정면
    for i, y in enumerate(Y): a = abs(y); q = min(a / x if a < x else 1 + (a - x) / (x2 - x), 2); f = int(min(q, 1)); A[i, 2 - f] += 1 - (q - f); A[i, 1 - f] += q - f
    low = np.stack([c.spread(R[i], M[i], 2.2 * c.sc) for i in range(5)]); mean = low[:3].mean(0); fine = (np.clip(R[:4] - low[:4], -.6, .6) * wt[..., None]).sum(0) / wt.sum(0)[:, None] * np.clip(best / .1, 0, 1)[:, None]; fine = fine * st((c.near - 1.5) / 2)[:, None]; base = mean + float(detail) * c.spread(fine, np.clip(best / .1, .02, 1), 1.6, .01); Lt = np.einsum("li,itb->ltb", np.linalg.solve(A.T @ A + .05 * np.eye(3), A.T), low - mean)
    old = np.asarray(Image.open(src + "/lady-skin.png").convert("RGB")).astype(float); new = old.copy(); g = (base @ np.array([.2126, .7152, .0722]))[:, None]; h = o.get("hue", .2); D = np.clip(g / o["soft"] + np.clip((base - g) / 1.05, -h, h), -1.6, 1.6) * (1 - KO)[:, None]; Bm = layers(src); n = Bm.shape[1]; S_ = room(c, Bm, Lt, src); D -= S_ / o["soft"]; Lt = Lt + S_; c.put(new, BS.srgb(np.clip(np.exp(np.log(BS.lin(old[c.r, c.c] / 255.) + 1e-4) + D) - 1e-4, 0, 1)) * 255)          # 셰이더가 밝기를 soft제곱으로 눌러서, 그만큼 더 고친다
    [down(c, Bm[l], Lt[l] / np.log(2) / 2 * 127, n) for l in range(3)]; [down(c, Bm[l], Lt[2] / np.log(2) / 2 * 127, n) for l in (3, 4)]; tame(c, Bm, h); save(src, dst, new, Bm); print("빛 지도의 층마다 고친 양(단)", [round(float(np.abs(Lt[l]).mean() / np.log(2)), 2) for l in range(3)], "저장", dst)


if __name__ == "__main__": {"make": make, "match": match}[sys.argv[1]](*sys.argv[2:])
