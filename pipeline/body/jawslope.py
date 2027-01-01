"""jawslope.py: 귀 밑에서 얼굴의 면이 목으로 벽처럼 떨어지는 자리를 비탈로 펴서, 옆에서 볼 때 귀 밑에서 턱으로 이어지는 선을 없앤다 (사용자, 01-01: "귀밑에서 턱으로 이어지는 라인 확인해줘. 왼쪽도")

    python3 pipeline/body/jawslope.py <설정.json> <모델 폴더> <나갈 폴더>

얼굴 메시의 가장자리는 목의 면 밑으로 들어가 있다. 목보다 아래에 있는 점은 그대로 두고, 그 위로 올라온 점만 이웃의 평균 쪽으로 조금씩 옮기기를 되풀이한다. 멀어질수록 적게 옮겨서 볼과 이어진다. 귀와 입은 이어진 면이 아니어서 바뀌지 않는다. 텍스처의 자리는 그대로다.
설정 jaw_slope: sides 고칠 쪽(왼쪽 1, 오른쪽 -1. 오른쪽은 원래 비탈이라 그대로 둔다), box [[가운데에서 잰 x의 작은 값, 큰 값], [y], [z]] 쓸 범위(m), edge 범위의 끝에서 줄이는 폭(m), under 목의 면에서 이 높이(mm)까지는 그대로 둔다, reach 가장자리에서 [다 옮기는 거리, 그만두는 거리](mm), turns 되풀이하는 수, most 옮기는 한도(mm). 값은 Claude가 정했다
"""
import json, os, shutil, struct, sys
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from lashes import read, put
from earseam import closest, part
from sideeye import step


def normals(U, W, n): g = np.cross(U[W[:, 1]] - U[W[:, 0]], U[W[:, 2]] - U[W[:, 0]]); v = np.zeros((n, 3)); [np.add.at(v, W[:, i], g) for i in range(3)]; return v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-15)


def slope(j, b, o):
    q, (P, N, _), T = part(j, b, "skin"); _, (Q, QN, _), R = part(j, b, "limb"); u, inv = np.unique(np.round(P * 1e6), axis=0, return_inverse=True); inv = inv.ravel(); n = len(u); U0 = np.zeros((n, 3)); U0[inv] = P; U = U0.copy(); W = inv[T]; W = W[(W[:, 0] != W[:, 1]) & (W[:, 1] != W[:, 2]) & (W[:, 2] != W[:, 0])]; e = np.unique(np.sort(np.concatenate([W[:, [0, 1]], W[:, [1, 2]], W[:, [2, 0]]]), 1), axis=0); ln = np.linalg.norm(U[e[:, 0]] - U[e[:, 1]], axis=1); G = coo_matrix((np.r_[ln, ln], (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (n, n)).tocsr(); A = coo_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (n, n)).tocsr(); deg = np.asarray(A.sum(1)).ravel(); comp = connected_components(A, directed=False)[1]; face = np.bincount(comp).argmax()
    for side in o["sides"]:
        B = np.array(o["box"]); X = U0 * [side, 1, 1]; f = o["edge"]; inside = np.prod([step(B[a, 0] - f, B[a, 0], X[:, a]) * (1 - step(B[a, 1], B[a, 1] + f, X[:, a])) for a in range(3)], 0) * (comp == face); k = np.nonzero(inside > 0)[0]
        c = Q[R].mean(1); F = R[(np.abs(c - U0[k].mean(0)) < .07).all(1)]; r, t = closest(U0[k], *(Q[F[:, i]] for i in range(3))); M = np.cross(Q[F[:, 1]] - Q[F[:, 0]], Q[F[:, 2]] - Q[F[:, 0]])[t]; M /= np.linalg.norm(M, axis=1, keepdims=True); up = ((U0[k] - r) * M).sum(1) * 1000; low = k[up < o["under"]]; d = dijkstra(G, indices=low, min_only=True, limit=.05) * 1000; w = np.zeros(n); w[k] = inside[k] * (1 - step(o["reach"][0], o["reach"][1], d[k])); w[low] = 0; h = w > 0
        for _ in range(o["turns"]): U[h] += (w[:, None] * .5 * ((A @ U) / np.maximum(deg, 1)[:, None] - U))[h]
        mv = U - U0; l = np.linalg.norm(mv, axis=1) * 1000; lim = np.minimum(1, o["most"] / np.maximum(l, 1e-9)); U = np.where(h[:, None], U0 + mv * lim[:, None], U); g = normals(U, W, n)
        for _ in range(2): g[h] = (g * 2 + (A @ g) / np.maximum(deg, 1)[:, None])[h]; g /= np.linalg.norm(g, axis=1, keepdims=True) + 1e-15
        v = np.minimum(w * 2, 1)[inv][:, None]; N = N * (1 - v) + g[inv] * v; N /= np.linalg.norm(N, axis=1, keepdims=True); print("쪽 %+d: 그대로 둔 밑의 점 %d, 옮긴 점 %d, 평균 %.2f mm, 가장 멀리 %.2f mm" % (side, len(low), h.sum(), np.minimum(l[h], o["most"]).mean(), np.minimum(l, o["most"])[h].max()))
    put(j, b, q["attributes"]["POSITION"], np.where(np.abs(U[inv] - U0[inv]) > 0, U[inv], P).astype(np.float32)); put(j, b, q["attributes"]["NORMAL"], N.astype(np.float32))


def main(cfg, src, dst):
    o = json.load(open(cfg))["jaw_slope"]; os.makedirs(dst, exist_ok=True); j, b = read(os.path.join(src, "lady-swim.glb"))
    for f in os.listdir(src):
        if os.path.abspath(src) != os.path.abspath(dst): shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    slope(j, b, o); j["buffers"][0]["byteLength"] = len(b); h = json.dumps(j, separators=(",", ":"), ensure_ascii=False).encode(); h += b" " * (-len(h) % 4); b += b"\0" * (-len(b) % 4); body = struct.pack("<II", len(h), 0x4E4F534A) + h + struct.pack("<II", len(b), 0x004E4942) + bytes(b); open(os.path.join(dst, "lady-swim.glb"), "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body); print("저장", dst)


if __name__ == "__main__": main(*sys.argv[1:4])
