"""neckedge.py: 턱 밑의 좁은 띠에서 몸 메시의 밝기를 얼굴 메시와 원본에 잇는다. neckturn.py가 만든 각도별 빛의 지도를 그 자리만 고친다.

    MODELS=<폴더> python3 pipeline/body/neckedge.py <설정.json> <모델.glb> <낮에 찍은 폴더> <지금 지도.png> <나갈 지도.png> [--jaw|--face]

턱 밑에서는 얼굴 메시와 몸 메시가 1 mm 안팎으로 겹쳐 있다. 두 메시의 밝기가 다르면 만나는 선이 톱니로 보인다. neckturn.py는 목으로 갈린 화소만 견주는데, 턱선 바로 밑의 띠는 폭이 몇 mm뿐이라 그 셈에서 빠지고 둘레의 값으로 메워졌다.
여기서는 몸 메시가 실제로 보이는 화소를 깊이로 골라, 그 자리에서 가장 가까운 원본의 목의 색과 견준다. 그 차이를 3차원의 거리로 번지게 해서 지도에 더한다.
설정: neck_edge = {z 고칠 높이의 범위 [밑, 옅어지는 폭](m, 묶인 자세), reach 원본의 목에서 이보다 먼 화소(mm)는 쓰지 않는다, soft 번지는 폭(mm), out 보인 자리의 밖으로 값을 이어서 옅어지게 하는 폭(mm), tint 색조를 바꾸는 한도(2의 거듭제곱), skip 턱선에서 원본을 읽지 않는 폭(mm), step, limit}. 값은 Claude가 정했다
--jaw를 붙이면 반대로 얼굴 메시의 턱 가장자리를 고친다. faceturn.py는 윤곽에서 rim(mm)을 빼고 재서, 턱선의 가는 띠가 잿빛과 주황빛으로 메워졌다. 설정: jaw_edge = {near 몸 메시에서 이만큼 안쪽까지 [다 고치는 폭, 옅어지는 폭](mm), high 이 높이부터 [위, 옅어지는 폭](m) 위는 두고, 나머지는 neck_edge와 같다}
--face를 붙이면 얼굴 메시 전체를 윤곽의 가장자리까지 한 번 더 맞춘다(옆에서 볼 때 이마, 콧등, 입술의 앞쪽). 설정: face_edge
keep은 고치지 않을 자리(텍스처의 너비와 높이를 1로 본 [왼쪽, 위, 오른쪽, 아래])이고, 눈알에 쓴다. up은 턱끝에서 이만큼(mm) 위까지 원본을 읽는 폭이다. 귀 밑의 목까지 맞추려면 45쯤이 필요하다
필요한 파일: facescore.py와 같다(MODELS)
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F


def look(gl, q, tri, uv, kind, sel, tx, mm):
    """텍스처의 자리마다 그림의 어느 화소에 보이는지와 보이는 몫. ingame.view와 달리 비스듬한 면도 쓰고, 다른 메시에 조금이라도 가린 자리는 뺀다"""
    q = q.copy(); q[:, 2] -= np.median(q[tri[sel]][..., 2]); tid, bc = gl.ids_of(q, tri, uv, kind); depth = np.where(tid >= 0, (q[tri[np.maximum(tid, 0)]][..., 2] * bc).sum(-1), 1e6); mine = np.isin(tid, sel)
    t, w = tx; y, x = np.nonzero(t >= 0); f = tri[sel][t[y, x]]; P = (q[f] * w[y, x][..., None]).sum(1); e = [(q[f[:, i]] - q[f[:, 0]]) * [1 / mm, 1 / mm, 1] for i in (1, 2)]; n = np.cross(*e); face = np.abs(n[:, 2]) / np.maximum(np.linalg.norm(n, axis=1), 1e-9)
    ix, iy = np.round(P[:, 0] - .5).astype(int), np.round(P[:, 1] - .5).astype(int); i = (ix > 1) & (iy > 1) & (ix < gl.w - 2) & (iy < gl.h - 2); see = np.zeros(len(P)); see[i] = mine[iy[i], ix[i]] & (np.abs(P[i, 2] - depth[iy[i], ix[i]]) < 1.0 + .7 / np.maximum(face[i], .1) / mm)
    W = np.zeros(t.shape); W[y, x] = see * np.clip(face / .25, .1, 1); at = np.zeros(t.shape + (2,)); at[y, x] = P[:, :2] - .5; return at, W


def main(cfg, glb, shots, old, dest, mode="neck"):
    jaw = mode != "neck"; cfg = json.load(open(cfg)); Q, E = ({"range": 1.0, **cfg["face_turn"]}, cfg[mode + "_edge"]) if jaw else (cfg["neck_turn"], cfg["neck_edge"]); mine = "skin" if jaw else "limb"; T = F.Tools(); V = F.Video(cfg, os.path.join(os.path.dirname(os.path.abspath(dest)), "video")); import common, ingame; from paint import texels
    pr, names, inv = ingame.read_glb(glb); cam = json.load(open(os.path.join(shots, "cams.json"))); order = [k for k in pr if pr[k]["v"] is not None]; off = np.cumsum([0] + [len(pr[k]["v"]) for k in order]); tri = np.concatenate([pr[k]["t"] + o for k, o in zip(order, off)])
    uv = np.concatenate([pr[k]["uv"][pr[k]["t"]] if pr[k]["uv"] is not None else np.zeros((len(pr[k]["t"]), 3, 2)) for k in order]); part = np.concatenate([np.full(len(pr[k]["t"]), i) for i, k in enumerate(order)]); X = np.concatenate([pr[k]["v"] for k in order]) * 1000; s = Q["size"]; kind = np.zeros(len(tri), int)
    top = X[tri][..., 1].max(1) / 1000 > E["z"][0]; sel = np.nonzero((part == order.index(mine)) & top)[0]; n = 1024; gl = common.GL(n, n, 1); t, w = texels(gl, uv[sel], n); at = t >= 0; P = np.zeros(t.shape + (3,)); P[at] = (X[tri[sel][t[at]]] * w[at][..., None]).sum(1)
    was = (np.asarray(Image.open(old).convert("RGB"), float).reshape(5, s, s, 3) - 128) / 127 * Q["range"]; out = was.copy()
    t0, w0 = texels(common.GL(s, s, 1), uv[sel], s); a0 = t0 >= 0; P0 = (X[tri[sel][t0[a0]]] * w0[a0][..., None]).sum(1); fade = np.clip((P0[:, 1] / 1000 - E["z"][0]) / E["z"][1], 0, 1)
    if jaw:                                                                          # 턱 가장자리의 띠(몸 메시와 맞닿는 곳)는 --jaw가 맡고, --face는 나머지를 맡는다. 그래서 같은 그림으로 둘을 이어서 돌려도 두 번 고쳐지지 않는다
        J = cfg["jaw_edge"]; L = np.nonzero((part == order.index("limb")) & top)[0]; b = np.random.default_rng(0).dirichlet((1, 1, 1), (len(L), 12)); body = cKDTree(np.einsum("nkv,nvd->nkd", b, X[tri[L]]).reshape(-1, 3)); edge = lambda Y: np.clip((J["near"][0] + J["near"][1] - body.query(Y)[0]) / J["near"][1], 0, 1) * np.clip((J["high"][0] - Y[:, 1] / 1000) / J["high"][1], 0, 1)
        if mode == "jaw": fade = fade * edge(P0); on = np.zeros(at.shape, bool); on[at] = edge(P[at]) > 0; at = on
        else: fade = fade * np.clip((E["high"][0] - P0[:, 1] / 1000) / E["high"][1], 0, 1) * (1 - edge(P0))
    for i, k in enumerate(Q["shots"]):
        c = cam[k]; p = V.P[c["video"]][c["frame"]]; a = V.image(c["video"], c["frame"]); png = os.path.join(shots, "noon-%s.png" % k); g = np.asarray(Image.open(png).convert("RGB")); H, W_ = g.shape[:2]; mm = p[3]; pa = T.points(a)
        HA, HB = F.head(T, a, pa), F.head(T, g, T.points(g, pa + (W_ / 2 - p[4], H / 2 - p[5]))); la, lb = F.lin(a), F.lin(g); K = np.median(la[HA["face"]], 0) / np.median(lb[HB["face"]], 0); low = np.arange(a.shape[0])[:, None] > pa[152][1] - E.get("up", 25) * mm
        m = HA["skin"] & ~HA["face"] & low; m = m & (nd.distance_transform_edt(~HA["face"]) > E["skip"] * mm) if not jaw else (HA["skin"] | HA["face"]) & low; m = nd.binary_erosion(m, iterations=2); far, near = nd.distance_transform_edt(~m, return_indices=True); fill = la[near[0], near[1]]; fill = np.stack([nd.gaussian_filter(fill[..., j], mm) for j in range(3)], -1)
        yy, xx = np.mgrid[:H, :W_]; u = [yy - H / 2 + p[5], xx - W_ / 2 + p[4]]; A = np.stack([nd.map_coordinates(fill[..., j], u, order=1, mode="nearest") for j in range(3)], -1); D = nd.map_coordinates(far / mm, u, order=1, mode="nearest")
        sh = ingame.Shot(png); q = np.concatenate([sh.project(sh.pose(names, inv, pr[o])) for o in order]); G = common.GL(W_, H); px, We = look(G, q, tri, uv, kind, sel, (t, w), mm); see = lambda x: np.stack([nd.map_coordinates(x[..., j], [px[..., 1], px[..., 0]], order=1, mode="nearest") for j in range(x.shape[-1])], -1)
        CA, CB, Df = see(A), see(lb * K), see(D[..., None]); good = at & (We > .02) & (Df[..., 0] < E["reach"]); r = np.clip(np.log2((CA + 2e-3) / (CB + 2e-3)), -1.5, 1.5)
        r = r.mean(-1, keepdims=True) + np.clip(r - r.mean(-1, keepdims=True), -E["tint"], E["tint"])
        cell, inv_ = np.unique(np.round(P[good] / .6).astype(int), axis=0, return_inverse=True); inv_ = inv_.ravel(); ww = np.clip(We[good], 0, .5); add = lambda v: np.bincount(inv_, v, len(cell)); C = add(ww); at3 = np.stack([add(ww * P[good][:, j]) for j in range(3)], -1) / C[:, None]; R = np.stack([add(ww * r[good][:, j]) for j in range(3)], -1) / C[:, None]      # 촘촘한 점을 0.6 mm마다 하나로 모은다
        d, j = cKDTree(at3).query(P0, k=min(200, len(C))); h = np.exp(-(d / E["soft"]) ** 2 / 2) * np.minimum(C[j], 2) + 1e-6 * np.exp(-d / 2); val = (R[j] * h[..., None]).sum(1) / h.sum(1)[:, None] * np.exp(-(np.maximum(d[:, 0] - 1, 0) / E["out"]) ** 2 / 2)[:, None]
        out[i][a0] = np.clip(was[i][a0] + E["step"] * val * fade[:, None], -E["limit"], E["limit"]); v = r[good & (P[..., 1] / 1000 > E["z"][0] + E["z"][1])].mean(1)
        print("%s: 보인 자리 %d개, 남은 차이(2의 거듭제곱) 가운데 %.2f, %.2f~%.2f, 더한 값 %.2f~%.2f" % (k, good.sum(), np.median(v), *np.percentile(v, [5, 95]), *np.percentile((out[i] - was[i])[a0][fade > .5].mean(1), [1, 99])))
    for x0, y0, x1, y1 in E.get("keep", []): b = np.s_[:, round(y0 * s):round(y1 * s), round(x0 * s):round(x1 * s)]; out[b] = was[b]
    e = nd.distance_transform_edt(~a0, return_indices=True); ring = (e[0] > 0) & (e[0] < 4); out[:, ring] = out[:, e[1][0][ring], e[1][1][ring]]
    Image.fromarray((128 + 127 * np.clip(out / Q["range"], -1, 1)).round().astype(np.uint8).reshape(5 * s, s, 3)).save(dest); print("저장", dest)


if __name__ == "__main__": main(*sys.argv[1:6], mode="jaw" if "--jaw" in sys.argv else "face" if "--face" in sys.argv else "neck")
