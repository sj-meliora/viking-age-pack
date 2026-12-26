"""down.py: 팔을 내린 쉬는 자세로 몸을 묶는다. 서 있기와 걷기는 팔을 내린 채 움직이므로, 그 자세에서 묶으면 어깨가 덜 찌그러진다.

쓰는 법: python3 pipeline/body/down.py pipeline/body/lady.json <작업 폴더>   (bones.py를 먼저 돌린다)
결과: <작업 폴더>/down.npz (팔을 내린 점, 그 자세의 뼈(세계 좌표의 4x4)), down.jpg (팔을 내린 그림과 겹친 것), down-views.jpg (앞, 옆, 뒤)

1. 팔을 내린 그림(pictures.down)에서 어깨, 팔꿈치, 손목을 잰다. 축척과 가로의 가운데는 앞 그림과 같은 방법(키와 목의 가운데)으로 잡는다.
2. 빗장뼈를 돌려 어깨관절을 그림의 어깨에, 위팔과 아래팔을 그림의 방향으로 돌린다. 앞뒤의 각도는 0으로 둔다(서 있기의 동작이 정한다).
3. 팔(위팔부터 손까지의 가중치가 0.9 넘는 점)은 뼈로 옮기고, 몸통(팔과 어깨의 가중치가 거의 없는 점)은 그대로 둔다. 그 사이(어깨, 겨드랑이)는
   가중치를 섞어 옮기면(선형 섞기) 85도나 돌아서 찌그러지므로, 모양을 되도록 지키며 휘게 푼다(as-rigid-as-possible).
   그다음 그림의 윤곽에 어깨와 팔의 바깥쪽을 맞춘다. 팔과 몸통 사이에는 그림에 틈이 없어서 안쪽은 맞추지 않는다.
4. 팔이 몸통을 파고든 곳은 팔을 바깥으로 밀어낸다.
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd, sparse
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(__file__))
import common as C
import see as SEE
from shape import rot, laplacian, normals, render, march, Template

SIDES = ("L", "R")


def calibrate(img, mask, height, floor):
    """앞 그림과 같은 방법: 정수리에서 발바닥까지가 키, 목의 가장 좁은 줄의 가운데가 가로 0"""
    rows = np.nonzero(mask.any(1))[0]; top, sole = rows.min(), rows.max()
    s = height / (sole - top); v0 = sole + floor / s
    z0, z1 = 1.38, 1.47                                      # 목의 높이(머리의 좌표, m)
    best = None
    for r in range(int(v0 - z1 / s), int(v0 - z0 / s)):
        c = np.nonzero(mask[r])[0]
        if len(c) and (best is None or c.max() - c.min() < best[0]): best = (c.max() - c.min(), (c.min() + c.max()) / 2)
    return (s, best[1], v0)


def fk(names, parent, rest, local_rot):
    """쉬는 자세(세계 4x4)에 뼈마다 부모 기준의 회전을 더한 세계 4x4"""
    G = np.zeros_like(rest); L = {i: np.linalg.inv(rest[parent[i]]) @ rest[i] if parent[i] >= 0 else rest[i] for i in range(len(names))}
    for i in range(len(names)):                                # 부모가 늘 앞에 있다
        M = L[i].copy(); R = local_rot.get(i)
        if R is not None: M[:3, :3] = M[:3, :3] @ R
        G[i] = G[parent[i]] @ M if parent[i] >= 0 else M
    return G


def skin(V, j, w, rest, G):
    S = G @ np.linalg.inv(rest); out = np.zeros_like(V)
    for k in range(4):
        M = S[j[:, k]]; out += w[:, k, None] * (np.einsum("nij,nj->ni", M[:, :3, :3], V) + M[:, :3, 3])
    return out


def aim(names, parent, rest, G, i, target_dir):
    """뼈 i가 세계에서 target_dir을 향하게 하는 부모 기준의 회전 (G는 부모까지 이미 돈 세계 자세)"""
    cur = G[parent[i]] @ (np.linalg.inv(rest[parent[i]]) @ rest[i])
    R = rot(cur[:3, 1], target_dir)                            # 세계에서 돌릴 것
    return cur[:3, :3].T @ R @ cur[:3, :3]


def main(cfg_path, out):
    cfg = C.config(cfg_path); D = cfg["down"]
    sh = np.load(os.path.join(out, "shape.npz")); bn = np.load(os.path.join(out, "bones.npz")); see = np.load(os.path.join(out, "see.npz"))
    head = C.Head(C.at(cfg["head"]["from"])); tp = Template(C.at(cfg["shape"]["template"]))
    names = [str(n) for n in bn["names"]]; parent = bn["parent"]; rest = bn["rest"]; V = sh["v"]; tris = sh["tris"]
    img = np.asarray(Image.open(C.at(cfg["pictures"]["down"])).convert("RGB")); mask = SEE.silhouette(img, cfg["see"]["shadow"])
    cal = calibrate(img, mask, float(see["height"]), float(see["floor"]))
    pm = os.path.join(out, "models", "pose_landmarker_heavy.task"); J = SEE.pose(img, pm)
    P = {k: np.array([*C.to_model("front", u, v, cal)]) for k, (u, v, vis) in J.items()}       # (x, z)
    idx = {n: i for i, n in enumerate(names)}; Rl = {}
    T = {r[0]: float(r[2]) for r in see["joints"]}                # 앞 그림(T 자세)에서 MediaPipe의 어깨와 어깨관절(위팔의 머리)의 높이 차이를 그대로 쓴다
    off = np.mean([rest[idx["upper_arm." + s]][2, 3] - T["front:shoulder." + s] for s in SIDES])
    print("어깨관절은 MediaPipe의 어깨보다 %.1f mm 아래에 있다 (T 자세의 앞 그림)" % (-off * 1000))
    G = fk(names, parent, rest, Rl)
    for s in SIDES:
        sg = 1 if s == "L" else -1
        sh_p = np.array([P["shoulder." + s][0], 0, P["shoulder." + s][1]]); el = np.array([P["elbow." + s][0], 0, P["elbow." + s][1]]); wr = np.array([P["wrist." + s][0], 0, P["wrist." + s][1]])
        # 빗장뼈: 어깨관절(위팔의 머리)의 높이를 그림에 맞춘다. 앞뒤와 옆의 자리는 둔다
        c = idx["shoulder." + s]; ua = idx["upper_arm." + s]; h0 = rest[c][:3, 3]; t0 = rest[ua][:3, 3]
        t1 = t0.copy(); t1[2] = sh_p[2] + off
        Rl[c] = aim(names, parent, rest, G, c, t1 - h0); G = fk(names, parent, rest, Rl)
        up = (el - sh_p) * [1, 0, 1]; fo = (wr - el) * [1, 0, 1]
        Rl[ua] = aim(names, parent, rest, G, ua, up); G = fk(names, parent, rest, Rl)
        Rl[idx["forearm." + s]] = aim(names, parent, rest, G, idx["forearm." + s], fo); G = fk(names, parent, rest, Rl)
        a_up = np.degrees(np.arctan2(abs(up[0]), -up[2])); a_fo = np.degrees(np.arctan2(abs(fo[0]), -fo[2]))
        print("%s: 위팔이 아래에서 %.1f도 벌어짐, 아래팔 %.1f도, 어깨관절 높이 %.3f → %.3f m" % (s, a_up, a_fo, t0[2], G[ua][:3, 3][2]))
    Vd = skin(V, bn["j"], bn["w"], rest, G)
    a = arm_weight(bn, names, shoulder=False); s_all = arm_weight(bn, names)
    hk = np.zeros(len(V), bool); hk[np.unique(head.face_t[head.face_kind == 0])] = True
    fixed = (a >= D["arap"]["arm"]) | (s_all <= D["arap"]["torso"]) | hk | ~tp.body
    print("모양을 지키며 휘기: 옮기는 점 %d개 (팔과 몸통 사이)" % (~fixed).sum())
    Vd = arap(V, Vd, tris, fixed, D["arap"]["iterations"])
    Vd, info = fit_front(Vd, tris, tp, head, bn, names, mask, cal, D)
    Vd, pen = push_out(Vd, tris, tp, bn, names, D, min(G[idx["upper_arm." + s]][2, 3] for s in SIDES))
    np.savez_compressed(os.path.join(out, "down.npz"), v=Vd, rest=G, cal=np.array(cal))
    check(Vd, tris, img, mask, cal, out)
    return Vd, G


def arap(V0, V, tris, fixed, iters):
    """as-rigid-as-possible (Sorkine와 Alexa 2007, 고른 무게): fixed가 아닌 점을, 이웃과의 차이가 쉬는 모양을 돌린 것에 가깝게 푼다"""
    n = len(V0); e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]); e = np.unique(np.sort(e, 1), axis=0)
    i, j = np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]]
    A = sparse.coo_matrix((np.ones(len(i)), (i, j)), (n, n)).tocsr(); deg = np.asarray(A.sum(1)).ravel()
    Lm = (sparse.diags(deg) - A).tocsr(); free = np.nonzero(~fixed)[0]; fx = np.nonzero(fixed)[0]
    Lff = Lm[free][:, free].tocsc(); Lfx = Lm[free][:, fx]; lu = splu(Lff)
    E0 = V0[i] - V0[j]; V = V.copy()
    for it in range(iters):
        E1 = V[i] - V[j]; Cv = np.zeros((n, 3, 3)); np.add.at(Cv, i, E0[:, :, None] * E1[:, None, :])
        U, _, Wt = np.linalg.svd(Cv); R = np.einsum("nji,nkj->nik", Wt, U)
        bad = np.linalg.det(R) < 0
        if bad.any(): U[bad, :, -1] *= -1; R[bad] = np.einsum("nji,nkj->nik", Wt[bad], U[bad])
        b = np.zeros((n, 3)); np.add.at(b, i, 0.5 * np.einsum("nab,nb->na", R[i] + R[j], E0))
        rhs = b[free] - Lfx @ V[fx]
        for c in range(3): V[free, c] = lu.solve(rhs[:, c])
    return V


def arm_weight(bn, names, s=None, shoulder=True):
    parts = ("upper_arm", "forearm", "hand", "thumb", "index", "middle", "ring", "pinky") + (("shoulder",) if shoulder else ())
    cols = [i for i, n in enumerate(names) if any(n.startswith(p) for p in parts) and (s is None or n.endswith("." + s))]
    W = np.zeros(len(bn["j"]))
    for k in range(4): W += np.where(np.isin(bn["j"][:, k], cols), bn["w"][:, k], 0)
    return W


def fit_front(V, tris, tp, head, bn, names, mask, cal, D):
    """앞 그림의 윤곽에 어깨와 팔의 바깥쪽만 맞춘다 (shape.py의 방법)"""
    F = D["fit"]; n = len(V); L = laplacian(n, tris); LL = (L.T @ L).tocsc()
    pm = nd.binary_opening(mask, structure=np.ones((11, 11)))[::2, ::2]
    arm = arm_weight(bn, names); hand = np.zeros(n)
    for k in range(4): hand += np.where(np.isin(bn["j"][:, k], [i for i, m in enumerate(names) if m.split(".")[0] in ("hand", "thumb", "index", "middle", "ring", "pinky")]), bn["w"][:, k], 0)
    hk = np.zeros(n, bool); hk[head.idx] = True
    move = (arm > 0.3) & (hand < 0.3) & ~hk & tp.body                    # 옮겨도 되는 점: 어깨와 팔
    pin = ~move
    for it in range(F["iterations"]):
        N = normals(V, tris); mk = render(V, tris, "front", cal, mask.shape); rim = mk & ~nd.binary_erosion(mk)
        dt = nd.distance_transform_edt(~rim); q = C.to_pixel("front", V, cal) * 0.5
        qi = np.clip(np.round(q).astype(int), 0, [mk.shape[1] - 1, mk.shape[0] - 1])
        outer = N[:, 0] * np.sign(V[:, 0]) > 0.3                          # 바깥쪽을 보는 면
        idx = np.nonzero((np.abs(N[:, 1]) < 0.4) & (dt[qi[:, 1], qi[:, 0]] < 1.5) & move & outer & (V[:, 2] > F["above"]))[0]
        d, n2 = march(V, N, idx, q, "front", cal, pm, F["reach"] * 0.5)
        ok = np.isfinite(d); idx, dd = idx[ok], d[ok, None] * n2[ok]; s = cal[0] / 0.5
        tx, tz = dd[:, 0] * s, -dd[:, 1] * s
        Dn = np.zeros_like(V)
        for c, b in ((0, tx), (2, tz)):
            A = sparse.coo_matrix((np.full(len(idx), F["pull"]), (idx, idx)), (n, n)).tocsr(); rhs = np.bincount(idx, weights=b * F["pull"], minlength=n)
            Pm = sparse.diags(pin * F["pin"])
            Dn[:, c] = splu((LL * F["smooth"] + A + Pm + sparse.identity(n) * 1e-6).tocsc()).solve(rhs)
        V = V + Dn
        print("윤곽 %d번째: 당긴 점 %d, 어긋남 중앙 %.1f mm, 옮긴 거리 최대 %.1f mm" % (it + 1, len(idx), np.median(np.abs(d[ok])) * s * 1000 if ok.any() else 0, np.abs(Dn).max() * 1000))
    return V, None


def push_out(V, tris, tp, bn, names, D, shoulder_z):
    """겨드랑이 아래에서 팔의 점이 몸통 안에 들어가 있으면, 몸통의 가장 가까운 점의 바깥으로 margin만큼 밀어낸다. 반환: 점, 밀어내기 전의 가장 깊은 깊이(m)"""
    arm = arm_weight(bn, names, shoulder=False); torso = (arm_weight(bn, names) < 0.05) & tp.body & (V[:, 2] > 0.85) & (V[:, 2] < shoulder_z)
    N = normals(V, tris); ti = np.nonzero(torso)[0]; tree = cKDTree(V[ti]); a = np.nonzero((arm > 0.5) & tp.body & (V[:, 2] < shoulder_z - D["armpit"]))[0]
    d, k = tree.query(V[a]); nb = ti[k]; depth = ((V[nb] - V[a]) * N[nb]).sum(1)          # 양수면 몸통 안
    inside = depth > -D["margin"]
    print("팔이 몸통을 파고든 점 %d개, 가장 깊은 곳 %.1f mm" % ((depth > 0).sum(), max(depth.max(), 0) * 1000))
    V = V.copy(); V[a[inside]] += N[nb[inside]] * (depth[inside] + D["margin"])[:, None]
    return V, float(depth.max())


def check(V, tris, img, mask, cal, out):
    """팔을 내린 그림에 모형의 윤곽을 겹친 것과, 모형을 앞, 옆, 뒤에서 본 것"""
    mk = render(V, tris, "front", cal, mask.shape); e = mk & ~nd.binary_erosion(mk, iterations=2)
    im = img[::2, ::2][:mk.shape[0], :mk.shape[1]].copy(); im[e] = [220, 30, 30]
    rows = np.nonzero(mask.any(1))[0]; cols = np.nonzero(mask.any(0))[0]
    crop = Image.fromarray(im).crop((cols.min() // 2 - 30, rows.min() // 2 - 20, cols.max() // 2 + 30, rows.max() // 2 + 10))
    crop.save(os.path.join(out, "down.jpg"), quality=90)
    tiles = [C.shade(V, tris, v, 800, light=C.view_light(v)) for v in ("front", "left", "back")]
    o = Image.new("RGB", (sum(t.width for t in tiles), 800), "white"); x = 0
    for t in tiles: o.paste(t, (x, 0)); x += t.width
    o.save(os.path.join(out, "down-views.jpg"), quality=88)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
