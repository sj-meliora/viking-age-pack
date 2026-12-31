"""jawblend.py: 게임에서 찍은 그림을 보고, 턱선과 목이 만나는 자리의 색을 넓게 풀어서 경계가 보이지 않게 한다. 각도별 명암 지도 두 장(lady-turn-skin.png, lady-swim-turn-neck.png)만 고친다

    python3 pipeline/body/jawblend.py <설정.json> <모델 폴더> <나갈 폴더> <그 모델을 한낮에 찍은 폴더>[,<폴더>...] [몇 번째인가(0부터)]

jawtone.py는 맞닿은 선에서 빛을 받기 전의 살을 잇는다. 그래도 게임의 화면에서는 턱선 바로 밑의 좁은 띠만 어둡고 그 아래의 목이 밝고 누렇게 바뀌어서 경계로 보였다(사용자, 12-31: "턱과 목 경계가 고르지 않고 경계져 보이는 색 문제를 해결해야해").
원본 영상은 같은 자리에서 그늘이 6 cm에 걸쳐 풀리고, 누런 정도(Lab의 b)는 얼굴과 목이 거의 같다. 그래서 찍은 그림을 살의 겉면에 되돌려 놓고, 겉면을 따라 넓게 고른 색을 목표로 삼아 차이만큼 명암 지도를 고친다.
설정 jaw_blend: hue 색조를 고르게 하는 폭(mm), light 밝기를 고르게 하는 폭(mm), share 밝기의 차이 가운데 고칠 몫(첫째, 둘째...), along [턱선을 따라, 그 가로로 밝기를 고르게 하는 폭, 다 쓰는, 쓰지 않는 턱선에서의 거리](mm. 턱선 밑의 그늘은 남기고 들쭉날쭉한 것만 지운다), below 그보다 먼 목에서 share 대신 쓰는 몫(첫째, 둘째), lift 두 번째에서 각도(다섯 층)마다 턱선에서 6~42 mm 아래의 목을 밝히는 정도(Lab의 L. 원본은 턱선 밑의 그늘이 더 짧게 끝난다), lobe [밝기를 고치지 않는, 다 고치는] 귀에서의 거리(mm. 귓불과 턱 모서리 밑의 그늘은 남긴다), face와 neck [다 고치는, 원래로 돌아가는] 맞닿은 선에서의 거리(mm), front 얼굴에서 고치는 면의 방향 [법선의 y, 이보다 위를 보면 고치지 않는다, 다 고친다], rear [고치지 않는, 다 고치는] 앞뒤(m), gain 화면의 차이를 지도에 옮길 때의 배수, calm 고치는 양을 고르게 하는 폭 [밝기 [맞닿은 선, 선에서 18 mm 넘게 떨어진 자리], 색조 [같은 두 자리]](mm), most 가장 크게 바꾸는 정도(2의 거듭제곱), top 고치는 가장 높은 곳(m)
"""
import glob, json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "people")]
import common as C, judge as J, bodyscore as S, bodypaint as BP
from chinseam import part, st

LUM = np.array([.2126, .7152, .0722])
FILES = (("skin", "lady-turn-skin.png"), ("limb", "lady-swim-turn-neck.png"))


def unlab(L):
    """Lab → 빛의 세기에 비례하는 RGB (bodyscore.lab의 반대)"""
    y = (L[..., 0] + 16) / 116; f = np.stack([y + L[..., 1] / 500, y, y - L[..., 2] / 200], -1); x = np.where(f > 6 / 29, f ** 3, (f - 16 / 116) / 7.787) * [.9505, 1, 1.089]
    return np.maximum(x @ np.linalg.inv(np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]])), 1e-4)


def spread(P, N, w, L, Q, M, width):
    """겉면의 점 P(법선 N, 믿음 w, 색 L)를 자리 Q(법선 M)에서 폭 width(mm)로 고르게 한 색"""
    out = np.zeros((len(Q), L.shape[1])); tot = np.zeros(len(Q))
    for a in range(0, len(Q), 2000):
        d = ((Q[a:a + 2000, None] - P[None]) ** 2).sum(-1); k = np.exp(-d / width ** 2 / 2) * np.clip(.5 + .5 * M[a:a + 2000] @ N.T, 0, 1) * w; s = k.sum(1); out[a:a + 2000] = k @ L / np.maximum(s, 1e-9)[:, None]; tot[a:a + 2000] = s
    return out, tot


def jaw(X):
    """맞닿은 점들 X(mm)에서 턱선을 하나의 매끈한 선으로 잇고, 선의 점과 그 자리의 방향을 준다"""
    a = np.degrees(np.arctan2(X[:, 0], X[:, 2] + 20)); b = np.arange(-100, 101, 5.); c = np.array([np.median(X[np.abs(a - t) < 4], 0) if (np.abs(a - t) < 4).sum() > 20 else [np.nan] * 3 for t in b]); ok = np.isfinite(c[:, 0]); b, c = b[ok], nd.gaussian_filter1d(c[ok], 1.5, axis=0, mode="nearest"); t = np.linspace(b[0], b[-1], 160); L = np.stack([np.interp(t, b, c[:, j]) for j in range(3)], 1); d = np.gradient(L, axis=0); return cKDTree(L), d / np.linalg.norm(d, axis=1, keepdims=True)


def lean(line, way, X, wide=14):
    """자리 X에서 턱선의 방향. 가까운 선의 점들을 넓게 평균한다. 가장 가까운 한 점만 보면 목의 앞 가운데에서 왼쪽 턱과 오른쪽 턱이 갑자기 바뀌어, 거기에 세로로 갈라진 명암이 생긴다"""
    d, a = line.query(X, k=line.n); q = np.exp(-((d - d[:, :1]) / wide) ** 2 / 2); t = np.einsum("nk,nkj->nj", q, way[a]); return t / (np.linalg.norm(t, axis=1, keepdims=True) + 1e-9)


def along(P, N, L, Q, M, t, wide, thin):
    """겉면의 점 P(법선 N, 색 L)를 자리 Q(법선 M)에서 턱선의 방향 t로는 wide, 그 가로로는 thin(mm)만큼 고르게 한 색. 턱선 밑의 그늘은 남기고, 턱선을 따라 들쭉날쭉한 것만 지운다"""
    out = np.zeros((len(Q), L.shape[1]))
    for a in range(0, len(Q), 2000):
        d = P[None] - Q[a:a + 2000, None]; u = (d * t[a:a + 2000, None]).sum(-1); e = np.maximum((d ** 2).sum(-1) - u ** 2, 0); k = np.exp(-(u / wide) ** 2 / 2 - e / thin ** 2 / 2) * np.clip(M[a:a + 2000] @ N.T, 0, 1) + 1e-12; out[a:a + 2000] = k @ L / k.sum(1)[:, None]
    return out


def main(cfg, src, dst, shots, turn=0, day="pipeline/results/lady/lady-day.json"):
    c = C.config(cfg); o = c["jaw_blend"]; K = json.load(open(day))["look"]; t1, t2 = K["turn_at"][:2]; yaws = np.array([-t2, -t1, 0, t1, t2]); scale = [K["turn_at"][2], K.get("neck_turn", 1.)]; gl = J.Glb(src + "/lady-swim.glb"); M = []
    for name, f in FILES:
        q, s, T = part(gl, name); P, N, U = (s[a].astype(float) for a in ("POSITION", "NORMAL", "TEXCOORD_0")); im = np.asarray(Image.open(src + "/" + f)); n = im.shape[1]; T = T[(P[T][:, :, 1].max(1) > 1.33) & (P[T][:, :, 1].min(1) < 1.60) & (np.abs(P[T][:, :, 0]).max(1) < .13)]; (r, k), t, w = BP.texels(U, T, n)
        g = lambda A: (A[T[t]] * w[..., None]).sum(1); G = g(N); M.append(dict(f=f, im=im, n=n, r=r, c=k, T=T[t], w=w, X=g(P) * 1000, G=G / (np.linalg.norm(G, axis=1, keepdims=True) + 1e-9), name=name, P=P, N=N, U=U))
    A, B = M; e = cKDTree(B["X"]).query(A["X"])[0]; near = (e < 1.5) & (A["X"][:, 1] < o["top"] * 1000) & (A["X"][:, 2] > -10); con = cKDTree(A["X"][near]); print("맞닿은 화소", near.sum())
    seen = [dict(s=np.zeros((5, len(m["X"]), 3)), w=np.zeros((5, len(m["X"])))) for m in M]; shot = []
    for d in shots.split(","):
        for png in sorted(glob.glob(d + "/noon-*.png")):
            meta = json.load(open(png[:-4] + ".json")); view = os.path.basename(png)[5:-4]
            if view in ("warm", "l180", "w180") or not meta.get("bones"): continue
            G = S.Game(gl, png); head = np.array(meta["bones"]["head"]).reshape(3, 4)[:, :3]; eye = head.T @ (G.c[:, 3] - np.array(meta["bones"]["head"]).reshape(3, 4)[:, 3]); rest = np.linalg.inv(gl.ibm[gl.jname.index("head")])[:3, :3]; eye = rest @ eye; yaw = np.degrees(np.arctan2(eye[0], eye[2])); px = G.f / np.linalg.norm(G.c[:, 3] - G.X["skin"].mean(0)) / 1000
            if abs(yaw) > 95: continue
            lam = np.array([np.interp(np.clip(yaw, -t2, t2), yaws, np.eye(5)[k]) for k in range(5)]); I = np.stack([nd.gaussian_filter(S.lin(G.im[..., j] / 255.), max(.8 * px, .6)) for j in range(3)], -1); one = []; hair = nd.distance_transform_edt(~G.hair) < max(1.5 * px, 2)
            for m in M:
                X = (G.X[m["name"]][m["T"]] * m["w"][..., None]).sum(1); uv, z = G.project(X); u = np.round(uv).astype(int); ok = (u >= 1).all(1) & (u[:, 0] < G.w - 1) & (u[:, 1] < G.h - 1); j = np.flatnonzero(ok); y, x = u[j, 1], u[j, 0]; f = G.n[y, x, 2]; mine = G.real[y, x] == 99 if m["name"] == "skin" else (G.real[y, x] > 0) & (G.real[y, x] < 99); good = mine & (np.abs(G.z[y, x] - z[j]) < .0015) & ~hair[y, x] & (f > .2); j, y, x, f = j[good], y[good], x[good], f[good]
                v = np.stack([nd.map_coordinates(I[..., k], [uv[j, 1], uv[j, 0]], order=1) for k in range(3)], 1); w = f ** 2 * min(px / 3, 2); one.append((j, np.log2(np.maximum(v, 1e-4)), w))
            shot.append((lam, one))
    off = np.zeros((len(shot), 1))                                                                                                        # 그림마다 노출이 조금씩 달라서(집 안을 찍은 바로 뒤에는 더 밝다), 같은 살을 찍은 다른 그림에 밝기를 맞춘다
    for _ in range(6):
        mean = [np.zeros((len(m["X"]), 2)) for m in M]
        for (lam, one), a in zip(shot, off):
            for q, (j, v, w) in zip(mean, one): q[j, 0] += w * (v[:, 1] - a); q[j, 1] += w
        off = np.array([[np.median(np.concatenate([v[:, 1] - q[j, 0] / q[j, 1] for q, (j, v, w) in zip(mean, one)]))] for lam, one in shot])
    for (lam, one), a in zip(shot, off):
        for s, (j, v, w) in zip(seen, one): s["s"][:, j] += lam[:, None, None] * w[:, None] * (v - a); s["w"][:, j] += lam[:, None] * w
    off -= np.median(off); print("그림 %d장, 1 mm는 화소로 %.1f, 노출의 차이(2의 거듭제곱) %.2f~%.2f" % (len(shot), px, off.min(), off.max()))
    for s in seen: s["any"] = s["w"].sum(0) > .05; s["L"] = S.lab(2. ** (s["s"] / np.maximum(s["w"], 1e-6)[..., None]))
    reach = [con.query(m["X"])[0] for m in M]; pts = []                                                                # 고르게 할 때 읽는 점: 2.5 mm마다 하나
    for m, s, g in zip(M, seen, reach): ear = (np.abs(m["X"][:, 0]) > 66) & (m["X"][:, 1] > 1500) if m["name"] == "skin" else np.zeros(len(g), bool); m["use"] = s["any"] & (g < 95) & ~ear
    for k in range(5):
        P, N, L, w = [np.concatenate(a) for a in zip(*[(m["X"][m["use"] & (s["w"][k] > .03)], m["G"][m["use"] & (s["w"][k] > .03)], s["L"][k][m["use"] & (s["w"][k] > .03)], np.full((m["use"] & (s["w"][k] > .03)).sum(), 1.)) for m, s in zip(M, seen)])]
        ok = (L[:, 2] > 6) & (L[:, 0] > 12); P, N, L = P[ok], N[ok], L[ok]; key = np.unique(np.round(P / 2.5).astype(int), axis=0, return_inverse=True)[1].ravel(); n = np.bincount(key).astype(float); mean = lambda A: np.stack([np.bincount(key, A[:, j]) / n for j in range(3)], 1); P, N, L = mean(P), mean(N), mean(L); N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9; pts.append((P, N, L))
    os.makedirs(dst, exist_ok=True); Y = A["P"] * 1000; ear = cKDTree(Y[np.any([(Y[:, 0] * np.sign(a[0]) > abs(a[0]) - 4.5) & (np.abs(Y[:, 1] - a[1]) < 30) for a in c["ear_rim"]["at"]], 0)])
    navy = np.concatenate([m["X"][((s["L"][..., 2] < 4) & (s["L"][..., 0] < 40) & (s["w"] > .2)).any(0) & (g < 130) & (g > 30)] for m, s, g in zip(M, seen, reach)][1:]); navy = cKDTree(navy) if len(navy) else None; field, tint = [], []; line, way = jaw(A["X"][near])
    for m, s, g in zip(M, seen, reach):                                                                                                   # 목표(goal)는 두 메시가 함께 쓰는 하나의 색이고, 거기까지의 차이는 메시마다 잰다
        for k in range(5):
            q = (s["w"][k] > .15) & (g < o["neck"][1] + 6); far = g[q]; key = np.unique(np.round(m["X"][q] / 1.2).astype(int), axis=0, return_inverse=True)[1].ravel(); n = np.bincount(key); mean = lambda A: np.stack([np.bincount(key, a) / n for a in np.atleast_2d(A.T)], 1)      # 1.2 mm 안의 화소는 묶어서 한 번만 셈한다
            X, L, w, far = mean(m["X"][q]), mean(s["L"][k][q]), mean(np.minimum(s["w"][k][q], 1))[:, 0], mean(far)[:, 0]; P, N, Z = pts[k]; d, a = cKDTree(P).query(X, k=8); q = np.exp(-(d / 5) ** 2 / 2) + 1e-9; G_ = (N[a] * q[..., None]).sum(1); G_ /= np.linalg.norm(G_, axis=1, keepdims=True) + 1e-9
            one = np.ones(len(P)); goal = spread(P, N, one, Z, X, G_, o["hue"])[0]; base = along(P, N, Z[:, :1], X, G_, lean(line, way, X), *o["along"][:2])[:, 0] if "along" in o else L[:, 0]; n_ = st((o["along"][3] - far) / (o["along"][3] - o["along"][2])) if "along" in o else 1; base = L[:, 0] + (base - L[:, 0]) * n_; share = o["share"][int(turn)] * n_ + o.get("below", o["share"])[int(turn)] * (1 - n_); goal[:, 0] = L[:, 0] + (base + (spread(P, N, one, Z, X, G_, o["light"])[0][:, 0] - base) * share - L[:, 0]) * st((ear.query(X)[0] - o["lobe"][0]) / (o["lobe"][1] - o["lobe"][0])); goal[:, 0] += o["lift"][k] * st((ear.query(X)[0] - o["lobe"][0]) / (o["lobe"][1] - o["lobe"][0])) * st((far - 6) / 10) * st((42 - far) / 22) * st((L[:, 0] - 35) / 20) * (st((navy.query(X)[0] - 6) / 10) if navy is not None else 1) if m["name"] == "limb" and int(turn) and "lift" in o else 0; field.append((cKDTree(X), np.clip(np.log2(unlab(goal) / unlab(L)) * o["gain"], -o["most"], o["most"]), w))
    for k in range(5):                                                                                                                    # 두 메시의 점을 한데 모아 하나의 값으로 고친다. 메시마다 따로 고치면 맞닿은 선에서 붉은 기가 갈리고 모서리에 짙은 점이 생긴다
        X, v, w = [np.concatenate([np.asarray(a) for a in b]) for b in zip(*[(field[5 * i + k][0].data, field[5 * i + k][1], field[5 * i + k][2]) for i in range(2)])]; key = np.unique(np.round(X / 1.8).astype(int), axis=0, return_inverse=True)[1].ravel(); n = np.bincount(key, w); mean = lambda A: np.stack([np.bincount(key, A[:, j] * w) / n for j in range(3)], 1); tint.append((cKDTree(mean(X)), mean(v), n))
    for i, (m, s, g) in enumerate(zip(M, seen, reach)):
        lo, hi = o["face" if i == 0 else "neck"]; h = st((hi - g) / (hi - lo)); a, b = o["neck"]; back = st((4 - m["X"][:, 2]) / 8) * st((1502 - m["X"][:, 1]) / 6); h = np.maximum(h, st((b - g) / (b - a)) * back)                 # 귀 뒤에서 목으로 내려온 머리 메시의 살은 목과 같이 고친다
        h *= st((m["X"][:, 2] / 1000 - o["rear"][0]) / (o["rear"][1] - o["rear"][0])); h *= st((o["top"] * 1000 + 6 - m["X"][:, 1]) / 12) * st((ear.query(m["X"])[0] - 1) / 4)      # 귀는 고치지 않는다
        if navy is not None: h *= st((navy.query(m["X"])[0] - 2) / 6)                                                                      # 어깨끈도 고치지 않는다
        if i == 0: h = h * st((o["front"][0] - m["G"][:, 1]) / (o["front"][0] - o["front"][1]))
        on = np.flatnonzero(h > 0); D = np.zeros((5, len(on), 3)); W = np.zeros((5, len(on)))
        for k, (tree_, v, w) in enumerate(field[5 * i:5 * i + 5]):
            Q = m["X"][on]; W[k] = st((16 - tree_.query(Q)[0]) / 12) + 1e-6; X, v, w = tint[k]; d, a = X.query(Q, k=60); y = (v @ LUM)[:, None]
            for u, (lo_, hi_) in ((y, o["calm"][0]), (v - y, o["calm"][1])): wide = lo_ + (hi_ - lo_) * st((g[on] - 6) / 12); q = np.exp(-(d / np.maximum(wide[:, None], d[:, :1])) ** 2 / 2) * w[a]; D[k] += (u[a] * q[..., None]).sum(1) / q.sum(1)[:, None]
        near_ = 1 / (1 + np.abs(yaws[:, None] - yaws[None]) / 10); E = np.einsum("kj,jn,jnc->knc", near_, W, D) / np.einsum("kj,jn->kn", near_, W)[..., None]; D = D * W[..., None] + E * (1 - W[..., None])                       # 이 각도에서 찍히지 않은 살은 다른 각도의 값으로 메운다
        n = m["n"]; layers = m["im"].reshape(-1, n, n, m["im"].shape[2]).copy(); put = np.zeros((n, n), bool); put[m["r"][on], m["c"][on]] = True; every = np.zeros((n, n), bool); every[m["r"], m["c"]] = True; far, at = nd.distance_transform_edt(~every, return_indices=True); pad = ~every & (far < 5) & put[tuple(at)]
        for k in range(5): L = layers[k][..., :3].astype(float); L[m["r"][on], m["c"][on]] += D[k] * h[on][:, None] * 127 / scale[i]; L[pad] = L[at[0][pad], at[1][pad]]; layers[k][..., :3] = np.clip(np.round(L), 0, 255)
        Image.fromarray(layers.reshape(m["im"].shape).astype(np.uint8)).save(dst + "/" + m["f"]); a = np.abs(D * h[on][None, :, None]); print(m["f"], "고친 화소 %d, 바꾼 크기 가운데값 %.2f, 90%% %.2f, 가장 크게 %.2f" % (len(on), np.median(a), np.percentile(a, 90), a.max()))


if __name__ == "__main__": main(*sys.argv[1:7])
