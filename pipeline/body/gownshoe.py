"""gownshoe.py: 드레스와 함께 신는 갈색 가죽신을 발의 모양에서 만든다 (Claude가 정한 방법)

    python3 pipeline/body/gownshoe.py <설정.json> <몸 glb> <gowntex 폴더>

- 왼발의 살을 부피로 바꿔서 발가락 사이를 메우고(close), 둘레로 조금 부풀리고(off), 앞코를 늘리고(toe), 바닥을 평평하게 해서 신의 겉면을 얻는다. 오른쪽은 그것을 뒤집는다.
- 발등이 열리는 높이(top) 위는 잘라 낸다. 원본의 신은 드레스에 가려 거의 보이지 않으므로, 앞코와 밑창과 발등의 금빛 장식만 그린다.
- 드레스의 mesh.npz와 그림 세 장에 더해 쓴다(부위 7). 이미 더한 신이 있으면 바꿔 넣는다.
설정: gown.shoe {cell 부피의 칸(m), close, off, toe [앞뒤로 늘리기 시작하는 자리, 늘리는 길이], top [뒤꿈치, 발등에서 여는 높이], sole 밑창의 두께, count 한 짝의 삼각형, color, at 그림에서 놓을 자리 [x, y, 1 m의 화소], star 금빛 장식 [앞뒤 자리, 크기]}
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge as J
from bodypaint import texels
from gown import dense, normals, step
from gowntex import bump, lin, srgb

PART = 7


def shell(O, P, T):
    """왼발의 살에서 신의 겉면을 얻는다. 반환: 점, 삼각형, 바닥의 높이"""
    import bpy
    from skimage.measure import marching_cubes
    b = P[T]; k = (b[..., 0].min(1) > 0) & (b[..., 1].min(1) < P[:, 1].min() + .16); X = dense(P, np.ones_like(P), T[k], .002)[0]; low = X[:, 1].min(); a, l = O["toe"]; w = step((X[:, 2] - a) / (X[:, 2].max() - a)); X = np.concatenate([X, X + np.stack([0 * w, 0 * w, w * l], 1), X + np.stack([0 * w, 0 * w, w * l * .5], 1)]); c = O["cell"]; pad = .03; lo = X.min(0) - pad; n = np.ceil((X.max(0) + pad - lo) / c).astype(int); G = np.zeros(n, bool); i = ((X - lo) / c).astype(int); G[tuple(i.T)] = True
    for j in range(n[1]): G[:, j] = nd.binary_fill_holes(nd.binary_closing(np.pad(G[:, j], 6), iterations=3)[6:-6, 6:-6])
    far = nd.distance_transform_edt(~G) * c; grown = far < O["close"]; f = nd.distance_transform_edt(grown) * c - (O["close"] - O["off"]); f = np.where(grown, f, -far + O["close"] - (O["close"] - O["off"])); f = nd.gaussian_filter(f, 1.6); y = lo[1] + (np.arange(n[1]) + .5) * c; f = np.minimum(f, (y - low + .001)[None, :, None]); V, F, _, _ = marching_cubes(f, 0); V = lo + (V + .5) * c; z0, z1 = X[:, 2].min(), a; cut = low + O["top"][0] + (O["top"][1] - O["top"][0]) * step((V[:, 2] - z0) / (z1 - z0)); keep = (V[:, 1] < cut)[F].all(1); u, F = np.unique(F[keep], return_inverse=True); V, F = V[u], F.reshape(-1, 3)
    m = bpy.data.meshes.new("shoe"); m.from_pydata(V.tolist(), [], F.tolist()); ob = bpy.data.objects.new("shoe", m); bpy.context.scene.collection.objects.link(ob); d = ob.modifiers.new("d", "DECIMATE"); d.ratio = O["count"] / len(F); d.use_collapse_triangulate = True; e = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh(); V, F = np.array([v.co for v in e.vertices]), np.array([p.vertices for p in e.polygons]); bpy.data.objects.remove(ob)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); out = (fn * (V[F].mean(1) - V.mean(0))).sum(); return V, (F if out > 0 else F[:, ::-1]), low


def paint(O, P, low, G):
    """자리(m)마다의 색(선형), 높이, 거칠기, 쇠붙이"""
    h = P[:, 1] - low; rng = np.random.default_rng(5); c = np.tile(lin(np.array(O["color"]) / 255), (len(P), 1)); hgt = np.zeros(len(P)); sole = h < O["sole"]; c *= (.55 + .6 * step((h - .004) / .05))[:, None]; c *= 1 + .35 * np.exp(-((h - .028) / .012) ** 2)[:, None] * step((P[:, 2] - .08) / .05)[:, None]; c[sole] = c[sole] * .42; line = np.exp(-((h - O["sole"]) / .0009) ** 2); c *= (1 - .7 * line)[:, None]; hgt -= line * .0008; mid = (P[h < .05, 0].min() + P[h < .05, 0].max()) / 2; z, s = O["star"]; x, y = P[:, 0] - mid - O.get("side", 0), P[:, 2] - z; r = np.hypot(x, y); a = np.arctan2(y, x); leaf = np.exp(-((np.abs(((a / (np.pi / 4) + .5) % 1) - .5) * r * np.pi / 4) / (.0011 + .0011 * np.sin(np.clip(r / s, 0, 1) * np.pi))) ** 2) * (r < s) * (h > .03); g = np.clip(leaf * 1.4, 0, 1)
    c = c * (1 - g[:, None]) + lin(np.array(G["gold"]["color"]) / 255) * g[:, None]; return c, hgt + g * .0008, np.where(g > .5, G["gold"]["rough"], O["rough"]), g * G["gold"]["metal"]


def main(cfg, glb, folder):
    G = json.load(open(cfg))["gown"]; O = G["shoe"]; D = G["cloth"]; gl = J.Glb(glb); p = next(p for p in gl.prims if p["name"] == "limb"); P = p["pos"].astype(float); T = p["tri"]; V, F, low = shell(O, P, T); N = normals(V, F); M = dict(np.load(folder + "/mesh.npz"))
    if (M["part"] == PART).any(): k = M["part"] != PART; M["T"] = M["T"][k[M["T"]].all(1)]; M = {n: (v if n == "T" else v[k]) for n, v in M.items()}
    # 그림의 자리: 옆에서 본 것 둘(바깥, 안)과 위에서 본 것 하나
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12); kind = np.where(fn[:, 1] > .62, 2, np.where(fn[:, 0] > 0, 0, 1)); kind[fn[:, 1] < -.8] = 0; x0, y0, px = O["at"]; lo, hi = V.min(0), V.max(0); tall, wide = (hi[1] - lo[1]) * px + 12, (hi[0] - lo[0]) * px + 12; A = []; B = []; n = 0; F2 = []
    for k in range(3):
        t = F[kind == k]; u, i = np.unique(t, return_inverse=True); q = (V[u] - lo) * px; uv = np.stack([q[:, 2], tall - 6 - q[:, 1] + k * tall], 1) if k < 2 else np.stack([q[:, 2], 2 * tall + 6 + q[:, 0]], 1); A.append(u); B.append(uv + [x0 + 6, y0]); F2.append(i.reshape(-1, 3) + n); n += len(u)
    A, uv, F2 = np.concatenate(A), np.concatenate(B) / D["size"], np.concatenate(F2); V, N = V[A], N[A]; box = (x0, y0, int((hi[2] - lo[2]) * px) + 14, int(2 * tall + wide) + 4); S = D["size"]; img = {k: np.asarray(Image.open(folder + "/lady-cloth%s.png" % k)).copy() for k in ("", "-n", "-orm")}; (r, c), t, w = texels(uv, F2, S); at = np.einsum("nk,nkc->nc", w, V[F2[t]]); col, hgt, rough, metal = paint(O, at, low, D); big = np.zeros((S, S)); big[r, c] = hgt; nm = bump(big, px)[r, c]; has = np.zeros((S, S), bool); has[r, c] = True
    for k, v in (("", srgb(np.clip(col, 0, 1))), ("-n", nm * .5 + .5), ("-orm", np.stack([np.ones(len(r)), rough, metal], 1))): img[k][r, c, :3] = np.round(np.clip(v, 0, 1) * 255)
    X, Y, W, H = box; s = (slice(Y, Y + H), slice(X, X + W)); far = nd.distance_transform_edt(~has[s], return_indices=True)[1]
    for k in img: img[k][s] = img[k][s][far[0], far[1]]; Image.fromarray(img[k]).save(folder + "/lady-cloth%s.png" % k)
    right = P[P[:, 0] < 0]; left = P[P[:, 0] > 0]; f = lambda Q: Q[Q[:, 1] < low + .04]; a, b = f(left), f(right); move = np.array([b[:, 0].min() + a[:, 0].max(), 0, b[:, 2].max() - a[:, 2].max()])
    for sd in (1, -1):
        v = V if sd > 0 else V * [-1, 1, 1] + move; nn = N if sd > 0 else N * [-1, 1, 1]; base = len(M["V"]); e = {"V": v, "P": v, "N": nn, "UV": uv, "part": np.full(len(v), PART), "al": np.full(len(v), -1.), "wv": np.zeros((len(v), 2)), "ao": np.ones(len(v))}; M["T"] = np.concatenate([M["T"], (F2 if sd > 0 else F2[:, ::-1]) + base]); M.update({k: np.concatenate([M[k], e[k]]) for k in e})
    np.savez(folder + "/mesh.npz", **M); print("신: 한 짝의 삼각형 %d, 점 %d, 길이 %.1f cm, 폭 %.1f cm, 그림의 자리 %s" % (len(F2), len(V), np.ptp(V[:, 2]) * 100, np.ptp(V[:, 0]) * 100, box))


if __name__ == "__main__": main(*sys.argv[1:4])
