"""evenskin.py: 몸의 텍스처에서 살빛의 얼룩을 메시 위에서 고르게 편다

    python3 pipeline/body/evenskin.py <설정.json> <glb> <텍스처.png> <나갈 텍스처.png>

T 자세 그림에서 칠한 팔에는 주황, 분홍, 노랑이 세로로 갈리는 얼룩이 있다. 그림마다 빛의 색이 달라서 생긴 것이고, 원본의 살은 한 색에 가깝다. 앞과 옆 그림에서 옮긴 명암(bodypaint.py)도 두 그림이 만나는 곳에 옅은 세로줄을 남긴다.
텍스처의 이웃은 조각의 경계에서 끊기므로, 메시의 점에 살의 색(밝기의 로그와 빛깔의 로그)을 모아 점 사이의 거리(mm)로 펴고, 펴기 전과의 차이만 텍스처에 더한다. 그래서 점 사이보다 가는 살결은 그대로 남는다.
수영복은 세지 않고 고치지도 않는다. 설정의 even_skin: 부위마다 [빛깔을 펴는 거리, 밝기를 펴는 거리, 남기는 결의 굵기](mm, 0이거나 없으면 그대로 둔다). 이름은 bodyscore.py의 부위다. neck은 목의 축에서 이 거리(m) 안은 고치지 않는다.
keep: {base 칠하기 전의 텍스처(저장소의 뿌리에서), 부위: [펴는 거리(mm), 밝기를 옮기는 몫, 빛깔을 옮기는 몫]} 이 부위는 칠하기 전의 결을 그대로 쓰고, 칠한 것에서는 넓은 명암과 색조만 옮긴다. bodypaint.py가 원본의 무릎 얼룩과 배의 굴곡을, 이미 같은 얼룩이 있던 텍스처 위에 겹쳐 칠해서 게임에서는 멍처럼 보였다(12-29, 걷는 장면에서 찾음).
hem: 수영복의 가장자리에서 이만큼(텍스처의 화소)의 살을 바로 바깥의 살로 메운다. 이 띠는 위의 두 단계가 건드리지 않아 밝은 테와 푸른 조각으로 남아 있었다.
trim: [넓은 천, 가는 끈]의 가장자리를 다듬는 반지름(텍스처의 화소).
first_only: 첫 차례(마지막 인자가 first)에만 쓰는 keep의 부위와 calm의 이름. 몸통은 첫 차례에 T 자세 그림의 굴곡을 지워 두고, 그다음 차례에 팔 내린 원본의 굴곡을 한 번만 옮긴다
end: 마지막 인자가 end일 때에만 고칠 자리(calm과 같은 꼴). 다른 부위와 수영복의 가장자리는 건드리지 않는다. 겨드랑이 밑은 팔 내린 그림에 가려 T 자세 그림 세 장이 만나는 얼룩이 있었고, 어깨 앞에는 원본의 조명이 만든 윤기가 칠해져 있어 위에서 보면 어깨 끝만 툭 튀어나와 보였다(12-29, 사용자가 0.1.213에서 찾음)
hue: calm과 end의 자리에 true로 두면 빛깔만 펴고 밝기는 건드리지 않으며, neck이 막은 목도 고친다. 목은 앞, 옆 그림의 살빛이 서로 달라 보랏빛과 주황빛 얼룩이 있었다(12-31). 밝기까지 폈더니 쇄골과 목 앞의 굴곡이 지워져서 버렸다.
calm: [{name, at 묶은 자세의 자리(m, 왼쪽), r [안, 밖](m), grain 남기는 결의 굵기(mm), wide 이 자리에서만 더 넓게 펴는 거리 [빛깔, 밝기](mm, 없어도 된다)}] 잔주름을 지울 자리.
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


def cloth(a, least=400):
    """텍스처에서 수영복인 화소. least 화소보다 작은 덩이(배꼽의 어두운 골)는 천이 아니다: 천으로 보고 둘레를 비워 두었더니 배꼽에 주황색 마름모가 남았다"""
    m = B.suit(a); lab, n = nd.label(m, np.ones((3, 3))); return m & (np.bincount(lab.ravel(), minlength=n + 1) >= least)[lab]


def calm(o, p, key, pos, A, v, w, F, skin, r, c, size, thin):
    """잔주름(T 자세 그림의 겨드랑이에서 온 가는 선)을 지운다: 정한 자리의 둘레에서 grain(mm)보다 굵은 결을 뺀다. 좌우 같은 자리를 함께 고친다"""
    g = np.zeros((len(r), 4)); P = np.einsum("nk,nkd->nd", w, pos[v]); rest = np.where(skin[:, None], F - np.einsum("nk,nkd->nd", w, A[v]), 0); on = np.zeros((size, size)); on[r, c] = skin
    m0 = np.einsum("nk,nk->n", w, thin[v]); spots = [{"name": "부위의 결", "m": np.clip(m0 / max(m0.max(), 1e-9), 0, 1), "grain": m0.max()}] if m0.max() > 0 else []
    used = np.zeros(len(r))
    for q in o.get("calm", []) + spots:
        if "m" in q: m = q["m"]
        else: d = np.linalg.norm(P * [1, 1, 1] - np.array(q["at"]) * np.stack([np.sign(P[:, 0]), np.ones(len(P)), np.ones(len(P))], 1), axis=1); m = np.clip((q["r"][1] - d) / (q["r"][1] - q["r"][0]), 0, 1); m = m * m * (3 - 2 * m) * (1 - (np.clip(m0 / max(m0.max(), 1e-9), 0, 1) if spots else 0))
        m = np.minimum(m, 1 - used); used = used + m                              # 자리가 겹치는 곳에서 두 번 빼면 자국의 명암이 뒤집혀 남는다(12-29)
        if not (m > 0).any(): continue
        n = m > 0; e = P[n]; px = np.median(np.linalg.norm(np.diff(e, axis=0), axis=1)[np.diff(c[n]) == 1]); sg = q["grain"] / 1000 / px; low = nd.gaussian_filter(on, sg)      # px: 화소 하나의 길이(m)
        for i in range(1 if q.get("hue") else 0, 4):
            a = np.zeros((size, size)); a[r, c] = rest[:, i]; g[:, i] -= m * (nd.gaussian_filter(a, sg) / np.maximum(low, .05))[r, c]
        print("잔주름을 지운 자리", q["name"], "화소 %d개, 화소 하나 %.2f mm" % (n.sum(), px * 1000))
    return np.where(skin[:, None], g[:, :1] + g[:, 1:], 0)


def keep(o, base, lin, r, c, part, near, deg, pos, v, w, skin, n):
    """정한 부위에서는 칠하기 전의 텍스처로 돌아가고, 칠한 것과의 차이는 메시 위에서 넓게 펴서 정한 몫만 옮긴다. 반환: 새 lin"""
    raw = np.asarray(Image.open(os.path.join(C.ROOT, base)))[..., :3]; skin = skin & ~nd.binary_dilation(cloth(raw), iterations=14)[r, c]; cw = np.bincount(v.ravel(), (w * skin[:, None]).ravel(), n)      # 칠하기 전의 텍스처에서 수영복이던 자리는 지금 살이어도 지금 것을 쓴다(cuppaint.py가 컵과 끈을 옮겼다)
    b = np.maximum(B.lin(raw[r, c] / 255.), 1e-3); d = np.log2(lin) - np.log2(b); dY = d @ [.2126, .7152, .0722]; d = np.c_[dY, d - dY[:, None]]; h = w * skin[:, None]
    A = np.stack([np.bincount(v.ravel(), (h * d[:, i:i + 1]).ravel(), n) for i in range(4)], 1) / np.maximum(cw, 1e-9)[:, None]; K = np.zeros((n, 4)); new = A.copy()
    for m, q in o.items(): K[part == list(B.PARTS).index(m) + 1] = [1, *q]
    has = K[:, 0] > 0; first = K.copy()
    for _ in range(30): K = .5 * K + .5 * (near @ K) / deg[:, None]
    vi = np.nonzero(cw > 2)[0]; tree = cKDTree(pos[vi]); on = np.nonzero((K[:, 0] > .02) & (cw > 2))[0]
    for i in on: s = max(K[i, 1] / max(K[i, 0], 1e-6), 5) / 1000; j = vi[tree.query_ball_point(pos[i], 2.2 * s)]; q = np.exp(-((pos[j] - pos[i]) ** 2).sum(1) / (2 * s * s)) * np.minimum(cw[j], 200); new[i] = q @ A[j] / max(q.sum(), 1e-9)
    k = np.clip(K[:, 0], 0, 1); share = K[:, 2:] / np.maximum(K[:, :1], 1e-6); new = new * np.c_[share[:, :1], np.repeat(share[:, 1:], 3, 1)]; g, t = np.einsum("nk,nkd->nd", w, new[v]), np.einsum("nk,nk->n", w, k[v]); t = np.where(skin, t, 0)[:, None]
    print("칠하기 전의 결을 지킨 살: 점 %d개, 넓게 옮긴 밝기 %.2f~%.2f" % (has.sum(), *np.percentile(new[has, 0], (5, 95)))); return 2 ** ((d[:, :1] + d[:, 1:]) * (1 - t) + (g[:, :1] + g[:, 1:]) * t) * b


def main(cfg_path, glb, tex, out, turn="last"):
    o = C.config(cfg_path)["even_skin"]
    if turn == "end": o = {"neck": o["neck"], "calm": o["end"]}                          # 맨 끝에는 정한 자리만 고친다. 굴곡을 옮기는 단계(reliefpaint.py)가 나중에 다시 칠한 자국을 지운다
    elif turn != "first":                                                             # 첫 차례에만 쓰는 설정을 뺀다(first_only)
        no = o.get("first_only", []); o["keep"] = {k: v for k, v in o.get("keep", {}).items() if k not in no}; o["calm"] = [q for q in o.get("calm", []) if q["name"] not in no]
    gl = J.Glb(glb); im = np.asarray(Image.open(tex)).copy(); size = im.shape[0]; p = next(p for p in gl.prims if p["name"] == "limb"); prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb")
    uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float); (r, c), k, w = BP.texels(uv, p["tri"], size); idx = {n: i for i, n in enumerate(gl.jname)}; at = lambda n: np.linalg.inv(gl.ibm[idx[n]])[:3, 3]
    key = np.unique(np.round(p["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); n = key.max() + 1; pos = np.zeros((n, 3)); pos[key] = p["pos"]; part = np.zeros(n, int); part[key] = B.Game.part(gl, p, p["pos"], at); v = key[p["tri"]][k]
    lin = np.maximum(B.lin(im[r, c, :3] / 255.), 1e-3); skin = ~nd.binary_dilation(cloth(im[..., :3]), iterations=6)[r, c]
    e = np.unique(np.sort(np.concatenate([key[p["tri"]][:, [0, 1]], key[p["tri"]][:, [1, 2]], key[p["tri"]][:, [2, 0]]]), 1), axis=0); e = e[e[:, 0] != e[:, 1]]; near = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)); near = near + near.T; deg = np.maximum(np.asarray(near.sum(1)).ravel(), 1)
    if "keep" in o: K = dict(o["keep"]); lin = np.maximum(keep(K, K.pop("base"), lin, r, c, part, near, deg, pos, v, w, skin, n), 1e-3)
    Y = np.log2(lin @ [.2126, .7152, .0722]); H = np.log2(lin) - Y[:, None]; F = np.c_[Y, H]
    h = w * skin[:, None]; cw = np.bincount(v.ravel(), h.ravel(), n); have = cw > 2; A = np.stack([np.bincount(v.ravel(), (h * F[:, i:i + 1]).ravel(), n) for i in range(4)], 1) / np.maximum(cw, 1e-9)[:, None]
    fold = {i + 1: (o.get(m, []) + [0, 0, 0])[:3] for i, m in enumerate(B.PARTS)}; ax, hd = at("neck"), at("head"); u = np.clip((pos - ax) @ (hd - ax) / ((hd - ax) @ (hd - ax)), 0, 1); d = np.linalg.norm(pos - ax - u[:, None] * (hd - ax), axis=1); free = np.clip((d - o["neck"][0]) / (o["neck"][1] - o["neck"][0]), 0, 1)
    nrm = np.zeros((n, 3)); fn = np.cross(*[p["pos"][p["tri"][:, i]] - p["pos"][p["tri"][:, 0]] for i in (1, 2)]); [np.add.at(nrm, key[p["tri"][:, i]], fn) for i in range(3)]; nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
    R = np.array([fold[i] if i in fold else [0, 0, 0] for i in part], float)
    for _ in range(12): R = .5 * R + .5 * (near @ R) / deg[:, None]                                             # 부위의 경계에서 펴는 거리가 갑자기 바뀌지 않게 한다
    for q in o.get("calm", []):
        if "wide" in q: d_ = np.linalg.norm(np.c_[np.abs(pos[:, 0]), pos[:, 1:]] - np.array(q["at"]), axis=1); m_ = np.clip((q["r"][1] - d_) / (q["r"][1] - q["r"][0]), 0, 1)[:, None]; R[:, :2] = R[:, :2] * (1 - m_) + np.array(q["wide"], float) * m_
        if q.get("hue"): free = np.maximum(free, m_[:, 0])                         # 목도 고친다. 밝기는 그대로여서 쇄골과 목의 굴곡이 남는다
    new = A.copy(); vi = np.nonzero(have)[0]; tree = cKDTree(pos[vi])
    for col, chans in ((0, [1, 2, 3]), (1, [0])):
        most = R[:, col].max() / 1000
        if most <= 0: continue
        for i in np.nonzero(have & (R[:, col] > .5))[0]:
            s = R[i, col] / 1000; j = vi[tree.query_ball_point(pos[i], 2.5 * s)]; q = np.exp(-((pos[j] - pos[i]) ** 2).sum(1) / (2 * s * s)) * np.clip(nrm[j] @ nrm[i] + (.6 if col == 0 else 0), 0, 1) * np.minimum(cw[j], 200); new[i, chans] = q @ A[j][:, chans] / max(q.sum(), 1e-9)       # 밝기는 마주 보는 살(팔 안쪽과 옆구리)과 섞지 않는다. 빛깔은 팔의 앞과 옆이 같아지게 더 넓게 섞는다
    D = np.where(have[:, None], new - A, 0) * free[:, None]; D = np.clip(D, -.8, .8); g = np.einsum("nk,nkd->nd", w, D[v]); g = np.where(skin[:, None], g[:, :1] + g[:, 1:], 0); g = g + calm(o, p, key, pos, A, v, w, F, skin, r, c, size, np.clip(R[:, 2] * free, 0, None)); px = im[..., :3].astype(float); px[r, c] = BP.to_srgb(np.clip(lin * 2 ** g, 0, 1)) * 255
    inside = np.zeros((size, size), bool); inside[r, c] = True; suit = cloth(im[..., :3]) & inside; hem = o.get("hem", 0)
    l_, k_ = nd.label(suit, np.ones((3, 3))); q = np.array([nd.mean(im[..., i], l_, np.arange(1, k_ + 1)) for i in (0, 2)]) if k_ else np.zeros((2, 0)); suit = np.r_[False, (q[1] > .75 * q[0]) & (np.bincount(l_.ravel(), minlength=k_ + 1)[1:] >= 20)][l_]       # 배꼽, 발톱 사이, 두피처럼 어두운 살은 수영복이 아니다
    if hem:                                                                        # 수영복 둘레의 살은 위에서 고치지 않아 밝은 테로 남는다. 바로 바깥의 살로 메운다
        near_ = lambda m, sg: np.stack([nd.gaussian_filter(L_[..., i] * m, sg) for i in range(3)], -1) / np.maximum(nd.gaussian_filter(m, sg), 1e-4)[..., None]; L_ = B.lin(px / 255.)
        whole = nd.binary_closing(np.pad(suit, 4), iterations=3)[4:-4, 4:-4] & inside; L_ = np.where((whole & ~suit)[..., None], near_(suit.astype(float), 2), L_); suit = whole      # 끈이 컵에 붙는 곳처럼 몇 화소 끊긴 곳을 잇는다
        band = nd.binary_dilation(suit, iterations=hem) & ~suit & inside; good = inside & ~suit & ~band; m = good.astype(float); fill = near_(m, hem * .7)
        ok = band & (nd.gaussian_filter(m, hem * .7) > .02); fine = nd.gaussian_filter(ok.astype(float), .8)[..., None] * ~suit[..., None]; px = BP.to_srgb(np.clip(L_ * (1 - fine) + fill * fine, 0, 1)) * 255; print("수영복 둘레를 메운 화소 %d개" % ok.sum())
    if hem and o.get("trim"):                                                      # 톱니처럼 거친 수영복의 가장자리를 매끈하게 다듬는다. 가는 끈은 가늘어지지 않게 덜 다듬는다
        L_ = B.lin(px / 255.); W_ = inside.astype(float); thick = nd.binary_opening(suit, np.ones((3, 3)), iterations=5); near = nd.gaussian_filter(nd.binary_dilation(thick, iterations=6).astype(float), 3)
        soft = lambda sg: nd.gaussian_filter(suit * W_, sg) / np.maximum(nd.gaussian_filter(W_, sg), 1e-4); g = soft(o["trim"][0]) * near + soft(o["trim"][1]) * (1 - near); q = nd.gaussian_gradient_magnitude(g, .7)
        cover = np.clip((g - .5) / np.maximum(q, .08) / 1.4 + .5, 0, 1)[..., None]; core = nd.binary_erosion(suit | ~inside, iterations=1) & suit; navy = np.where(core[..., None], L_, near_(core.astype(float), 2.5)); bare = inside & ~nd.binary_dilation(suit, iterations=1); flesh = np.where(bare[..., None], L_, near_(bare.astype(float), 2.5))
        edge = nd.binary_dilation(suit, iterations=6) & ~nd.binary_erosion(suit | ~inside, iterations=6) & inside; px = np.where(edge[..., None], BP.to_srgb(np.clip(flesh * (1 - cover) + navy * cover, 0, 1)) * 255, px); print("가장자리를 다듬은 화소 %d개" % (edge & (np.abs(cover[..., 0] - suit) > .5)).sum())
    # 고친 살의 둘레만 여백을 다시 메운다. 모두 메웠더니 footpaint.py가 칠한 발가락 둘레까지 바뀌었다(12-31)
    i = nd.distance_transform_edt(~inside, return_distances=True, return_indices=True); new_ = (np.abs(px - im[..., :3]) > .5).any(-1) & inside; pad = (i[0] > 0) & (i[0] < 9) & new_[tuple(i[1])]; px[pad] = px[tuple(i[1][:, pad])]; im[..., :3] = np.clip(np.round(px), 0, 255); Image.fromarray(im).save(out)
    print("고르게 편 정도(2의 거듭제곱) 밝기 p95 %.2f 빛깔 p95 %.2f, 나간 파일 %s" % (np.percentile(np.abs(D[have, 0]), 95), np.percentile(np.abs(D[have, 1:]).max(1), 95), out))


if __name__ == "__main__": main(*sys.argv[1:6])
