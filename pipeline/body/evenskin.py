"""evenskin.py: 몸의 텍스처에서 살빛의 얼룩을 메시 위에서 고르게 편다

    python3 pipeline/body/evenskin.py <설정.json> <glb> <텍스처.png> <나갈 텍스처.png>

T 자세 그림에서 칠한 팔에는 주황, 분홍, 노랑이 세로로 갈리는 얼룩이 있다. 그림마다 빛의 색이 달라서 생긴 것이고, 원본의 살은 한 색에 가깝다. 앞과 옆 그림에서 옮긴 명암(bodypaint.py)도 두 그림이 만나는 곳에 옅은 세로줄을 남긴다.
텍스처의 이웃은 조각의 경계에서 끊기므로, 메시의 점에 살의 색(밝기의 로그와 빛깔의 로그)을 모아 점 사이의 거리(mm)로 펴고, 펴기 전과의 차이만 텍스처에 더한다. 그래서 점 사이보다 가는 살결은 그대로 남는다.
수영복은 세지 않고 고치지도 않는다. 설정의 even_skin: 부위마다 [빛깔을 펴는 거리, 밝기를 펴는 거리, 남기는 결의 굵기](mm, 0이거나 없으면 그대로 둔다). 이름은 bodyscore.py의 부위다. neck은 목의 축에서 이 거리(m) 안은 고치지 않는다.
keep: {base 칠하기 전의 텍스처(저장소의 뿌리에서), 부위: [펴는 거리(mm), 밝기를 옮기는 몫, 빛깔을 옮기는 몫]} 이 부위는 칠하기 전의 결을 그대로 쓰고, 칠한 것에서는 넓은 명암과 색조만 옮긴다. bodypaint.py가 원본의 무릎 얼룩과 배의 굴곡을, 이미 같은 얼룩이 있던 텍스처 위에 겹쳐 칠해서 게임에서는 멍처럼 보였다(12-29, 걷는 장면에서 찾음).
calm: [{name, at 묶은 자세의 자리(m, 왼쪽), r [안, 밖](m), grain 남기는 결의 굵기(mm)}] 잔주름을 지울 자리.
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
import judge as J


def calm(o, p, key, pos, A, v, w, F, skin, r, c, size, thin):
    """잔주름(T 자세 그림의 겨드랑이에서 온 가는 선)을 지운다: 정한 자리의 둘레에서 grain(mm)보다 굵은 결을 뺀다. 좌우 같은 자리를 함께 고친다"""
    g = np.zeros((len(r), 4)); P = np.einsum("nk,nkd->nd", w, pos[v]); rest = np.where(skin[:, None], F - np.einsum("nk,nkd->nd", w, A[v]), 0); on = np.zeros((size, size)); on[r, c] = skin
    m0 = np.einsum("nk,nk->n", w, thin[v]); spots = [{"name": "부위의 결", "m": np.clip(m0 / max(m0.max(), 1e-9), 0, 1), "grain": m0.max()}] if m0.max() > 0 else []
    for q in o.get("calm", []) + spots:
        if "m" in q: m = q["m"]
        else: d = np.linalg.norm(P * [1, 1, 1] - np.array(q["at"]) * np.stack([np.sign(P[:, 0]), np.ones(len(P)), np.ones(len(P))], 1), axis=1); m = np.clip((q["r"][1] - d) / (q["r"][1] - q["r"][0]), 0, 1); m = m * m * (3 - 2 * m) * (1 - (np.clip(m0 / max(m0.max(), 1e-9), 0, 1) if spots else 0))
        if not (m > 0).any(): continue
        n = m > 0; e = P[n]; px = np.median(np.linalg.norm(np.diff(e, axis=0), axis=1)[np.diff(c[n]) == 1]); sg = q["grain"] / 1000 / px; low = nd.gaussian_filter(on, sg)      # px: 화소 하나의 길이(m)
        for i in range(4):
            a = np.zeros((size, size)); a[r, c] = rest[:, i]; g[:, i] -= m * (nd.gaussian_filter(a, sg) / np.maximum(low, .05))[r, c]
        print("잔주름을 지운 자리", q["name"], "화소 %d개, 화소 하나 %.2f mm" % (n.sum(), px * 1000))
    return np.where(skin[:, None], g[:, :1] + g[:, 1:], 0)


def keep(o, base, lin, r, c, part, near, deg, pos, v, w, skin, cw, n):
    """정한 부위에서는 칠하기 전의 텍스처로 돌아가고, 칠한 것과의 차이는 메시 위에서 넓게 펴서 정한 몫만 옮긴다. 반환: 새 lin"""
    b = np.maximum(B.lin(np.asarray(Image.open(os.path.join(C.ROOT, base)))[r, c, :3] / 255.), 1e-3); d = np.log2(lin) - np.log2(b); dY = d @ [.2126, .7152, .0722]; d = np.c_[dY, d - dY[:, None]]; h = w * skin[:, None]
    A = np.stack([np.bincount(v.ravel(), (h * d[:, i:i + 1]).ravel(), n) for i in range(4)], 1) / np.maximum(cw, 1e-9)[:, None]; K = np.zeros((n, 4)); new = A.copy()
    for m, q in o.items(): K[part == list(B.PARTS).index(m) + 1] = [1, *q]
    has = K[:, 0] > 0; first = K.copy()
    for _ in range(30): K = .5 * K + .5 * (near @ K) / deg[:, None]
    vi = np.nonzero(cw > 2)[0]; tree = cKDTree(pos[vi]); on = np.nonzero((K[:, 0] > .02) & (cw > 2))[0]
    for i in on: s = max(K[i, 1] / max(K[i, 0], 1e-6), 5) / 1000; j = vi[tree.query_ball_point(pos[i], 2.2 * s)]; q = np.exp(-((pos[j] - pos[i]) ** 2).sum(1) / (2 * s * s)) * np.minimum(cw[j], 200); new[i] = q @ A[j] / max(q.sum(), 1e-9)
    k = np.clip(K[:, 0], 0, 1); share = K[:, 2:] / np.maximum(K[:, :1], 1e-6); new = new * np.c_[share[:, :1], np.repeat(share[:, 1:], 3, 1)]; g, t = np.einsum("nk,nkd->nd", w, new[v]), np.einsum("nk,nk->n", w, k[v]); t = np.where(skin, t, 0)[:, None]
    print("칠하기 전의 결을 지킨 살: 점 %d개, 넓게 옮긴 밝기 %.2f~%.2f" % (has.sum(), *np.percentile(new[has, 0], (5, 95)))); return 2 ** ((d[:, :1] + d[:, 1:]) * (1 - t) + (g[:, :1] + g[:, 1:]) * t) * b


def main(cfg_path, glb, tex, out):
    o = C.config(cfg_path)["even_skin"]; gl = J.Glb(glb); im = np.asarray(Image.open(tex)).copy(); size = im.shape[0]; p = next(p for p in gl.prims if p["name"] == "limb"); prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb")
    uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float); (r, c), k, w = BP.texels(uv, p["tri"], size); idx = {n: i for i, n in enumerate(gl.jname)}; at = lambda n: np.linalg.inv(gl.ibm[idx[n]])[:3, 3]
    key = np.unique(np.round(p["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); n = key.max() + 1; pos = np.zeros((n, 3)); pos[key] = p["pos"]; part = np.zeros(n, int); part[key] = B.Game.part(gl, p, p["pos"], at); v = key[p["tri"]][k]
    lin = np.maximum(B.lin(im[r, c, :3] / 255.), 1e-3); skin = ~nd.binary_dilation(B.suit(im[..., :3]), iterations=6)[r, c]
    e = np.unique(np.sort(np.concatenate([key[p["tri"]][:, [0, 1]], key[p["tri"]][:, [1, 2]], key[p["tri"]][:, [2, 0]]]), 1), axis=0); e = e[e[:, 0] != e[:, 1]]; near = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)); near = near + near.T; deg = np.maximum(np.asarray(near.sum(1)).ravel(), 1)
    if "keep" in o: K = dict(o["keep"]); lin = np.maximum(keep(K, K.pop("base"), lin, r, c, part, near, deg, pos, v, w, skin, np.bincount(v.ravel(), (w * skin[:, None]).ravel(), n), n), 1e-3)
    Y = np.log2(lin @ [.2126, .7152, .0722]); H = np.log2(lin) - Y[:, None]; F = np.c_[Y, H]
    h = w * skin[:, None]; cw = np.bincount(v.ravel(), h.ravel(), n); have = cw > 2; A = np.stack([np.bincount(v.ravel(), (h * F[:, i:i + 1]).ravel(), n) for i in range(4)], 1) / np.maximum(cw, 1e-9)[:, None]
    fold = {i + 1: (o.get(m, []) + [0, 0, 0])[:3] for i, m in enumerate(B.PARTS)}; ax, hd = at("neck"), at("head"); u = np.clip((pos - ax) @ (hd - ax) / ((hd - ax) @ (hd - ax)), 0, 1); d = np.linalg.norm(pos - ax - u[:, None] * (hd - ax), axis=1); free = np.clip((d - o["neck"][0]) / (o["neck"][1] - o["neck"][0]), 0, 1)
    nrm = np.zeros((n, 3)); fn = np.cross(*[p["pos"][p["tri"][:, i]] - p["pos"][p["tri"][:, 0]] for i in (1, 2)]); [np.add.at(nrm, key[p["tri"][:, i]], fn) for i in range(3)]; nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
    R = np.array([fold[i] if i in fold else [0, 0, 0] for i in part], float)
    for _ in range(12): R = .5 * R + .5 * (near @ R) / deg[:, None]                                             # 부위의 경계에서 펴는 거리가 갑자기 바뀌지 않게 한다
    new = A.copy(); vi = np.nonzero(have)[0]; tree = cKDTree(pos[vi])
    for col, chans in ((0, [1, 2, 3]), (1, [0])):
        most = R[:, col].max() / 1000
        if most <= 0: continue
        for i in np.nonzero(have & (R[:, col] > .5))[0]:
            s = R[i, col] / 1000; j = vi[tree.query_ball_point(pos[i], 2.5 * s)]; q = np.exp(-((pos[j] - pos[i]) ** 2).sum(1) / (2 * s * s)) * np.clip(nrm[j] @ nrm[i] + (.6 if col == 0 else 0), 0, 1) * np.minimum(cw[j], 200); new[i, chans] = q @ A[j][:, chans] / max(q.sum(), 1e-9)       # 밝기는 마주 보는 살(팔 안쪽과 옆구리)과 섞지 않는다. 빛깔은 팔의 앞과 옆이 같아지게 더 넓게 섞는다
    D = np.where(have[:, None], new - A, 0) * free[:, None]; D = np.clip(D, -.8, .8); g = np.einsum("nk,nkd->nd", w, D[v]); g = np.where(skin[:, None], g[:, :1] + g[:, 1:], 0); g = g + calm(o, p, key, pos, A, v, w, F, skin, r, c, size, np.clip(R[:, 2] * free, 0, None)); px = im[..., :3].astype(float); px[r, c] = BP.to_srgb(np.clip(lin * 2 ** g, 0, 1)) * 255
    inside = np.zeros((size, size), bool); inside[r, c] = True; i = nd.distance_transform_edt(~inside, return_distances=True, return_indices=True); pad = (i[0] > 0) & (i[0] < 9); px[pad] = px[tuple(i[1][:, pad])]; im[..., :3] = np.clip(np.round(px), 0, 255); Image.fromarray(im).save(out)
    print("고르게 편 정도(2의 거듭제곱) 밝기 p95 %.2f 빛깔 p95 %.2f, 나간 파일 %s" % (np.percentile(np.abs(D[have, 0]), 95), np.percentile(np.abs(D[have, 1:]).max(1), 95), out))


if __name__ == "__main__": main(*sys.argv[1:5])
