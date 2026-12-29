"""hairshade.py: 흘러내린 머리카락이 어깨와 등에 드리우는 그늘을 몸의 텍스처에 칠한다

    python3 pipeline/body/hairshade.py <설정.json> <glb> <텍스처.png> <머리카락 그림.png> <나갈 텍스처.png>

게임의 빛에는 가까이 닿은 머리카락과 살 사이의 옅은 그늘이 없다. 그래서 위에서 비스듬히 보면 머리카락이 목에서 내려오는 비탈을 가리고 뚝 끊긴 자리에서 어깨만 밝게 떠서, 어깨가 툭 튀어나온 것처럼 보였다(12-29, 사용자가 0.1.213에서 찾음. 머리카락을 빼고 찍으면 비탈이 자연스러웠다).
서 있는 동작의 한 장면에서 몸의 점마다 머리카락이 하늘을 얼마나 가리는지(형태 계수: 머리카락 조각의 넓이, 불투명한 정도, 두 면의 기울기, 거리) 재고, 가린 만큼 살을 어둡고 조금 붉게 한다.
설정의 hair_shade: {amount 다 가렸을 때 어두워지는 정도 [빨강, 초록, 파랑](2의 거듭제곱), reach 머리카락에서 이만큼(m) 안의 살만 잰다, neck 목의 축에서 [안, 밖](m) 안쪽은 칠하지 않는다(얼굴 쪽의 빛 지도가 맞춘다), clip, frame 잴 장면, blur 메시 위에서 펴는 횟수}
"""
import os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
import scipy.sparse as sp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodypaint as BP
import bodyscore as B
import common as C
import evenskin as E
import judge as J


def normals(p, t, n, key):
    f = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]); o = np.zeros((n, 3)); [np.add.at(o, key[t[:, i]], f) for i in range(3)]; return o / np.maximum(np.linalg.norm(o, axis=1, keepdims=True), 1e-12)


def pieces(gl, W, alpha, parts=("hair", "strand"), cut=3):
    """머리카락의 삼각형을 잘게 나눈 조각: 자리, 법선, 넓이 x 불투명한 정도"""
    P, N, A = [], [], []; g = np.array([(i + 1 / 3, j + 1 / 3) for i in range(cut) for j in range(cut - i)] + [(i + 2 / 3, j + 2 / 3) for i in range(cut - 1) for j in range(cut - 1 - i)]) / cut; b = np.c_[1 - g.sum(1), g]
    for p in gl.prims:
        if p["name"] not in parts: continue
        q = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == p["name"]); uv = J.HD.accessor(gl.g, gl.b, q["attributes"]["TEXCOORD_0"]).astype(float); X = gl.skin(W, p)[0]; T = X[p["tri"]]
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); a = np.linalg.norm(n, axis=1) / 2; n = n / np.maximum(2 * a[:, None], 1e-12); u = np.einsum("bk,tkd->tbd", b, uv[p["tri"]]) % 1; h = alpha.shape[0]; w = alpha[(u[..., 1] * (h - 1)).astype(int), (u[..., 0] * (h - 1)).astype(int)]
        P.append(np.einsum("bk,tkd->tbd", b, T).reshape(-1, 3)); N.append(np.repeat(n, len(b), 0)); A.append((np.repeat(a[:, None] / len(b), len(b), 1) * w).ravel())
    P, N, A = map(np.concatenate, (P, N, A)); k = A > 1e-9; return P[k], N[k], A[k]


def main(cfg_path, glb, tex, hair, out):
    o = C.config(cfg_path)["hair_shade"]; gl = J.Glb(glb); im = np.asarray(Image.open(tex)).copy(); size = im.shape[0]; p = next(p for p in gl.prims if p["name"] == "limb"); prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float)
    W = gl.sample(o.get("clip", "idle"))[1]; W = W[[min(o.get("frame", 0), len(W) - 1)]]; X = gl.skin(W, p)[0]; alpha = np.asarray(Image.open(hair).convert("RGBA"))[..., 3] / 255.; hp, hn, ha = pieces(gl, W, alpha)
    key = np.unique(np.round(p["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); n = key.max() + 1; pos, rest = np.zeros((n, 3)), np.zeros((n, 3)); pos[key] = X; rest[key] = p["pos"]; nrm = normals(X, p["tri"], n, key); tree = cKDTree(hp); occ = np.zeros(n)
    for i, j in enumerate(tree.query_ball_point(pos, o["reach"])):
        if not j: continue
        d = hp[j] - pos[i]; r2 = (d ** 2).sum(1); d /= np.sqrt(np.maximum(r2, 1e-10))[:, None]; occ[i] = (ha[j] * np.clip(d @ nrm[i], 0, 1) * np.abs((d * hn[j]).sum(1)) / (np.pi * r2 + ha[j])).sum()
    occ = 1 - np.exp(-occ)                                                              # 겹친 가닥을 두 번 세지 않는다
    e = np.unique(np.sort(np.concatenate([key[p["tri"]][:, [0, 1]], key[p["tri"]][:, [1, 2]], key[p["tri"]][:, [2, 0]]]), 1), axis=0); e = e[e[:, 0] != e[:, 1]]; near = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)); near = near + near.T; deg = np.maximum(np.asarray(near.sum(1)).ravel(), 1)
    for _ in range(o.get("blur", 2)): occ = .5 * occ + .5 * (near @ occ) / deg
    idx = {m: i for i, m in enumerate(gl.jname)}; at = lambda m: np.linalg.inv(gl.ibm[idx[m]])[:3, 3]; ax, hd = at("neck"), at("head"); u = np.clip((rest - ax) @ (hd - ax) / ((hd - ax) @ (hd - ax)), 0, 1); d = np.linalg.norm(rest - ax - u[:, None] * (hd - ax), axis=1); occ *= np.clip((d - o["neck"][0]) / (o["neck"][1] - o["neck"][0]), 0, 1)
    (r, c), k, w = BP.texels(uv, p["tri"], size); g = np.einsum("nk,nk->n", w, occ[key[p["tri"]][k]]); g = np.where(E.cloth(im[..., :3])[r, c], 0, g)
    lin = B.lin(im[r, c, :3] / 255.) * 2 ** (-g[:, None] * np.array(o["amount"], float)); px = im[..., :3].astype(float); px[r, c] = np.where(g[:, None] > 1e-3, BP.to_srgb(np.clip(lin, 0, 1)) * 255, px[r, c]); on = np.zeros((size, size), bool); on[r, c] = True; far, near_ = nd.distance_transform_edt(~on, return_indices=True); m = np.zeros((size, size)); m[r, c] = g
    pad = (far > 0) & (far < 12); pad &= m[tuple(near_)] > 1e-3; px[pad] = px[tuple(near_[:, pad])]                    # 조각의 바깥 가장자리도 함께 칠한다. 안 그러면 어깨 위의 이음선이 밝게 비친다
    im[..., :3] = np.round(px); Image.fromarray(im).save(out)
    side = [occ[rest[:, 0] * s > .03].sum() for s in (1, -1)]; print("머리카락이 드리운 그늘: 가린 정도의 최대 %.2f, 0.1을 넘는 점 %d개, 왼쪽과 오른쪽의 합 %.1f / %.1f, 나간 파일 %s" % (occ.max(), (occ > .1).sum(), *side, out))


if __name__ == "__main__": main(*sys.argv[1:6])
