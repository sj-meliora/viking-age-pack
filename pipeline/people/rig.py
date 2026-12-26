#!/usr/bin/env python3
"""인물에게 주인공과 이름이 같은 뼈대를 넣고, 팔을 내린 A 자세를 쉬는 자세로 굽는다.

실행: python3 pipeline/people/rig.py <설정.json> <출력 폴더>

fit.py, hair.py, cloth.py의 결과(T 자세)를 읽어서 다음을 만든다.
- rig.npz: 부품마다 A 자세의 정점, 주인공의 뼈에 대한 가중치(정점마다 넷까지), 뼈의 이름과 부모, T와 A 자세의 행렬
- <이름>.blend, analysis.json: humanoid/motion.py가 읽는 뼈대와 메시. 주인공의 동작을 만드는 스크립트를 그대로 쓴다.

가중치는 바탕 메시(MakeHuman)의 뼈 163개의 것을 주인공의 뼈 60개로 모은 것이다. 열 확산을 다시 하지 않는다.
치마와 흘러내린 머리의 뼈는 drape.py가 더한다. (Claude가 정한 결정)
"""
import json
import os
import sys

import numpy as np
from scipy.spatial.transform import Rotation
import scipy.sparse as sp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import conf  # noqa: E402
import pose  # noqa: E402

FINGERS = ("thumb", "index", "middle", "ring", "pinky")
unit = lambda a: np.asarray(a, float) / np.linalg.norm(a)
smooth = lambda t: (lambda c: c * c * (3 - 2 * c))(np.clip(t, 0, 1))


# ---------------------------------------------------------------- 뼈의 자리 (T 자세)
def bones(J, cfg):
    """(이름, 머리, 꼬리, 부모, Z축이 향할 방향)의 목록. 방향의 규칙은 humanoid/rig.py와 같다."""
    F, U = np.array([0, -1.0, 0]), np.array([0, 0, 1.0])
    mid = lambda a, b, t=0.5: a * (1 - t) + b * t
    hip = mid(J["hip.L"], J["hip.R"]) + [0, cfg.get("hips_y", 0.012), 0]
    spine, chest = J["spine04"], mid(J["spine03"], J["spine02"], 0.55)
    upper, neck, head = mid(J["spine02"], J["spine01"], 0.6), J["neck01"], J["head"]
    for q in (spine, chest, upper, neck, head):
        q[0] = 0.0
    B = [("root", np.zeros(3), np.array([0, -0.15 * cfg["height"], 0]), None, U), ("hips", hip, spine, "root", F),
         ("spine", spine, chest, "hips", F), ("chest", chest, upper, "spine", F), ("upper_chest", upper, neck, "chest", F),
         ("neck", neck, head, "upper_chest", F), ("head", head, np.array([0, head[1], cfg["height"]]), "neck", F)]
    for sd, m in (("L", 1.0), ("R", -1.0)):
        g = lambda k: J[k + "." + sd]
        sh, el, wr = g("shoulder"), g("elbow"), g("wrist")
        B += [("shoulder." + sd, g("clavicle"), sh, "upper_chest", U), ("upper_arm." + sd, sh, el, "shoulder." + sd, F),
              ("forearm." + sd, el, mid(el, wr), "upper_arm." + sd, F),
              ("forearm_twist." + sd, mid(el, wr), wr, "forearm." + sd, F),
              ("upper_arm_twist." + sd, mid(sh, el, 0.4), el, "upper_arm." + sd, F),
              ("hand." + sd, wr, g("finger3-1"), "forearm_twist." + sd, -U)]
        for i, f in enumerate(FINGERS, 1):
            p = [g("finger%d-1" % i), g("finger%d-2" % i), g("finger%d-3" % i), g("finger%d-3-tail" % i)]
            n = -U if i > 1 else unit([0, 0.6, -0.8])          # 엄지는 손바닥의 가운데 쪽으로 굽는다
            for k in range(3):
                B.append(("%s.0%d.%s" % (f, k + 1, sd), p[k], p[k + 1], "hand." + sd if k == 0 else "%s.0%d.%s" % (f, k, sd), n))
        hp, kn, an, ball, tip = g("hip"), g("knee"), g("ankle"), g("toe").copy(), g("toe-tip").copy()
        ball[2], tip[2] = 0.012 * cfg["height"], 0.010 * cfg["height"]
        B += [("thigh." + sd, hp, kn, "hips", F), ("shin." + sd, kn, an, "thigh." + sd, F),
              ("foot." + sd, an, ball, "shin." + sd, U), ("toe." + sd, ball, tip, "foot." + sd, U)]
        # 윗눈꺼풀: 눈알의 가운데를 축으로 내린다
        if "eye." + sd in J:
            B.append(("lid." + sd, J["eye." + sd], J["eye." + sd] + [0, -0.03, 0], "head", U))
    return B


def matrix(h, t, z):
    """머리, 꼬리, Z축의 방향에서 뼈의 행렬. Y가 뼈의 방향이다(Blender의 규칙)."""
    y = unit(t - h); z = unit(z - y * (z @ y))
    M = np.eye(4); M[:3, :3] = np.stack([np.cross(y, z), y, z], 1); M[:3, 3] = h
    return M


# ---------------------------------------------------------------- 가중치
def mapping(names):
    """MakeHuman의 뼈마다 주인공의 뼈와 몫."""
    M = {"root": {"hips": 1}, "spine05": {"hips": 1}, "spine04": {"spine": 1}, "spine03": {"spine": 0.5, "chest": 0.5},
         "spine02": {"chest": 0.55, "upper_chest": 0.45}, "spine01": {"upper_chest": 1}, "neck01": {"neck": 0.7, "upper_chest": 0.3},
         "neck02": {"neck": 1}, "neck03": {"neck": 0.6, "head": 0.4}, "head": {"head": 1}}
    for sd in "LR":
        e = "." + sd
        M.update({"breast" + e: {"upper_chest": 0.6, "chest": 0.4}, "pelvis" + e: {"hips": 1}, "clavicle" + e: {"shoulder" + e: 0.7, "upper_chest": 0.3},
                  "shoulder01" + e: {"shoulder" + e: 1}, "upperarm01" + e: {"upper_arm" + e: 1}, "upperarm02" + e: {"upper_arm" + e: 1},
                  "lowerarm01" + e: {"forearm" + e: 1}, "lowerarm02" + e: {"forearm" + e: 1}, "wrist" + e: {"hand" + e: 1},
                  "upperleg01" + e: {"thigh" + e: 1}, "upperleg02" + e: {"thigh" + e: 1}, "lowerleg01" + e: {"shin" + e: 1},
                  "lowerleg02" + e: {"shin" + e: 1}, "foot" + e: {"foot" + e: 1}})
        for i, f in enumerate(FINGERS, 1):
            for k in range(1, 4):
                M["finger%d-%d%s" % (i, k, e)] = {"%s.0%d%s" % (f, k, e): 1}
    for b in names:
        if b in M:
            continue
        sd = b[-2:]
        M[b] = {"hand" + sd: 1} if b.startswith("metacarpal") else {"toe" + sd: 1} if b.startswith("toe") else {"head": 1}
    return M


def weights(W, V, names, B):
    """(정점, MakeHuman의 뼈)의 가중치를 주인공의 뼈로 모으고, 위팔과 아래팔의 비틀림 뼈에 나눈다."""
    ix = {b[0]: i for i, b in enumerate(B)}
    G = np.zeros((len(names), len(B)))
    for b, d in mapping(names).items():
        for k, s in d.items():
            G[names.index(b), ix[k]] += s
    Q = W @ G
    for sd in "LR":
        a, b = B[ix["upper_arm." + sd]][1:3]
        for up, tw, p, q, t0, t1 in (("upper_arm.", "upper_arm_twist.", a, b, 0.15, 0.8),
                                     ("forearm.", "forearm_twist.", B[ix["forearm." + sd]][1], B[ix["forearm_twist." + sd]][2], 0.2, 0.9)):
            t = smooth((((V - p) @ (q - p)) / ((q - p) @ (q - p)) - t0) / (t1 - t0))
            Q[:, ix[tw + sd]] = Q[:, ix[up + sd]] * t
            Q[:, ix[up + sd]] *= 1 - t
    return Q


def top4(Q):
    o = np.argsort(-Q, 1)[:, :4]
    w = np.take_along_axis(Q, o, 1); w[w < 0.008] = 0
    return o, w / w.sum(1, keepdims=True)


# ---------------------------------------------------------------- 자세
def quat(R):
    from scipy.spatial.transform import Rotation
    return Rotation.from_matrix(R).as_quat()[..., [3, 0, 1, 2]]


def qmul(a, b):
    w, x, y, z = np.moveaxis(a, -1, 0); W, X, Y, Z = np.moveaxis(b, -1, 0)
    return np.stack([w * W - x * X - y * Y - z * Z, w * X + x * W + y * Z - z * Y, w * Y - x * Z + y * W + z * X, w * Z + x * Y - y * X + z * W], -1)


def dqs(V, o, w, M):
    """부피를 지키는 변형(dual quaternion). M은 뼈마다의 변환(4x4)."""
    q = quat(M[:, :3, :3]); q *= np.sign(q[:, :1] + 1e-12)
    d = 0.5 * qmul(np.concatenate([np.zeros((len(M), 1)), M[:, :3, 3]], 1), q)
    r, t = (q[o] * w[..., None]).sum(1), (d[o] * w[..., None]).sum(1)
    n = np.linalg.norm(r, axis=1, keepdims=True); r /= n; t /= n
    R = np.stack([1 - 2 * (r[:, 2] ** 2 + r[:, 3] ** 2), 2 * (r[:, 1] * r[:, 2] - r[:, 0] * r[:, 3]), 2 * (r[:, 1] * r[:, 3] + r[:, 0] * r[:, 2]),
                  2 * (r[:, 1] * r[:, 2] + r[:, 0] * r[:, 3]), 1 - 2 * (r[:, 1] ** 2 + r[:, 3] ** 2), 2 * (r[:, 2] * r[:, 3] - r[:, 0] * r[:, 1]),
                  2 * (r[:, 1] * r[:, 3] - r[:, 0] * r[:, 2]), 2 * (r[:, 2] * r[:, 3] + r[:, 0] * r[:, 1]), 1 - 2 * (r[:, 1] ** 2 + r[:, 2] ** 2)], 1).reshape(-1, 3, 3)
    c = r * [1, -1, -1, -1]
    return np.einsum("nij,nj->ni", R, V) + 2 * qmul(t, c)[:, 1:]


def rot_y(a):
    return np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])


def adjacency(T, n):
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    A = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)).tocsr()
    A = ((A + A.T) > 0).astype(float)
    return sp.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A


def weld(V, tol=1e-5):
    """같은 자리의 정점을 하나로 본다: (대표의 번호, 정점마다의 대표)."""
    _, i, inv = np.unique(np.round(V / tol).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    return i, inv.ravel()


def relax(V0, V1, T, m, it, normals):
    """접힌 곳을 편다(delta mush): 처음 모양과 굽힌 모양을 똑같이 다듬고, 처음의 잔굴곡을 굽힌 쪽의 결에 다시 얹는다."""
    i, inv = weld(V0)
    t = inv[T]; A = adjacency(t, len(i))
    a, b = V0[i].copy(), V1[i].copy(); n0 = normals(a, t); mm = m[i][:, None]
    for _ in range(it):
        a, b = 0.5 * a + 0.5 * (A @ a), 0.5 * b + 0.5 * (A @ b)
    def fr(p):
        n = normals(p, t); s = np.zeros_like(p); np.add.at(s, t.ravel(), p[np.roll(t, -1, 1)].reshape(-1, 3) - p[t].reshape(-1, 3))
        q = np.cross(n, [0, 0.3, 1.0]); q /= np.linalg.norm(q, axis=1, keepdims=True) + 1e-9
        return np.stack([q, np.cross(n, q), n], 2)
    d = np.einsum("nji,nj->ni", fr(a), V0[i] - a)
    c = b + np.einsum("nij,nj->ni", fr(b), d)
    return (V1[i] * (1 - mm) + c * mm)[inv]


def arm_axis(v, sh, el, wr):
    """팔의 축(어깨, 팔꿈치, 손목)에서 잰 자리: 축을 따라 잰 길이, 축에서 벗어난 거리, 둘레의 각도, 축 위의 점, 벗어난 방향."""
    a, b = el - sh, wr - el; la, lb = np.linalg.norm(a), np.linalg.norm(b); a, b = a / la, b / lb
    ta, tb = np.clip((v - sh) @ a, -0.2, la), np.clip((v - el) @ b, 0, 1.0)
    pa, pb = sh + ta[:, None] * a, el + tb[:, None] * b
    da, db = np.linalg.norm(v - pa, axis=1), np.linalg.norm(v - pb, axis=1); k = db < da
    t = np.where(k, la + tb, ta); q = np.where(k[:, None], pb, pa); s = smooth((t - la + 0.04) / 0.08)[:, None]; d = a * (1 - s) + b * s
    d /= np.linalg.norm(d, axis=1, keepdims=True); r = v - q; r -= (r * d).sum(1, keepdims=True) * d; l = np.linalg.norm(r, axis=1)
    e1 = np.array([0, -1.0, 0]) - d * -d[:, 1:2]; e1 /= np.linalg.norm(e1, axis=1, keepdims=True); e2 = np.cross(d, e1)
    return t, l, np.arctan2((r * e2).sum(1), (r * e1).sum(1)), r / np.maximum(l, 1e-9)[:, None], la + lb


def sleeves(save, P, MA, ix, c):
    """소매를 울퉁불퉁하지 않은, 손목으로 갈수록 좁아지는 통으로 고른다. T 자세의 그림에서 잰 소매는 팔을 든 근육과
    처진 천의 굴곡이 섞여 있어서, 팔을 내리면 근육처럼 보였다. 둘레의 각도와 길이의 낮은 차수로 반지름을 맞춘다."""
    v = save["shift.v"].astype(float); cu = save["cuffs.v"].astype(float)
    for sd, sg in (("L", 1), ("R", -1)):
        sh, el, wr = (MA[ix[n + sd]][:3, 3] for n in ("upper_arm.", "forearm.", "hand."))
        near = P["shift"][0][:, 0] * sg > c["from_x"]; far = smooth((P["shift"][0][:, 0] * sg - c["from_x"]) / c.get("from_blend", 1e-6))
        t, l, ph, u, LT = arm_axis(v, sh, el, wr)
        m = near & (t > 0.02)
        B = lambda t, ph: np.stack([(t / LT) ** a * f for a in range(3) for f in (np.ones_like(ph), np.cos(ph), np.sin(ph), np.cos(2 * ph), np.sin(2 * ph))], 1)
        w = 1.0 + 0 * t[m]
        for _ in range(4):
            k = np.linalg.lstsq(B(t[m], ph[m]) * w[:, None], l[m] * w, rcond=None)[0]; e = l[m] - B(t[m], ph[m]) @ k; w = 1 / (1 + (e / 0.006) ** 2) ** 0.5
        size = np.interp(t, np.array(c["size"][0]) * LT, c["size"][1])             # 평균 반지름
        fit = B(t, ph) @ k; tg = np.linspace(0, LT, 40); mean = np.interp(t, tg, [(B(np.full(36, q), np.linspace(-np.pi, np.pi, 36, False)) @ k).mean() for q in tg])
        new = np.clip(fit - mean, -0.35 * size, 0.35 * size) * c["shape"] + size
        s = smooth((t - c["blend"][0]) / (c["blend"][1] - c["blend"][0])) * near * far
        v += u * ((new - l) * s)[:, None]
        # 소맷부리의 안쪽은 겉면과 같은 만큼 옮긴다
        from scipy.spatial import cKDTree
        i = cKDTree(save["shift.v"][near]).query(cu)[1]; mv = (v - save["shift.v"])[near][i]; on = P["cuffs"][0][:, 0] * sg > 0
        cu[on] += mv[on]
        print("소매 %s: 반지름의 평균(cm) 위팔 %.1f -> %.1f, 팔꿈치 %.1f -> %.1f, 소맷부리 %.1f -> %.1f" % (sd, *(100 * q for a in (0.25, 0.52, 0.97) for q in
              (l[m & (np.abs(t / LT - a) < 0.03)].mean(), new[m & (np.abs(t / LT - a) < 0.03)].mean()))))
    save["shift.v"], save["cuffs.v"] = v.astype("f4"), cu.astype("f4")


def shrink(p, h):
    """목 위의 머리를 통째로 줄인다. 그림의 머리는 키의 6.8분의 1이라 커 보인다(사용자: "두상도 너무 크고"). 그림의 색은 이미 자리마다
    옮겨져 있으므로, 살과 눈알과 머리카락과 관절을 같은 함수로 함께 옮긴다. 턱 밑에서 뒷목으로 비스듬히 올라가는 면의 위쪽만 줄인다."""
    p = np.asarray(p, float)
    w = smooth((p[..., 2] - h["plane"][0] - h["plane"][1] * (p[..., 1] + 0.05) + h["blend"]) / (2 * h["blend"]))[..., None]
    return p + w * (h["scale"] - 1) * (p - np.array(h["pivot"]))


def even_rim(v, t, top, wide, sigma, reach, still=None):
    """깃처럼 터진 가장자리의 선을 고르게 편다. 뼈마다 다르게 움직인 정점들이 선을 꺾어 놓기 때문이다.
    top(m)보다 높고 가운데에서 wide(m) 안에 있는 고리만, 선을 따라 sigma(m)의 폭으로 번지게 하고, 옮긴 만큼을 reach(m) 안의 천에 나눠 준다.
    still: 팔을 내리기 전의 (천의 정점, 살의 정점, 내린 뒤의 살). 있으면 고리를 그 밑의 살이 움직인 만큼만 옮긴 자리로 되돌린다. 어깨뼈를 따라 깃만 벌어져서 사진보다 넓었다."""
    from scipy import ndimage as nd
    from scipy.spatial import cKDTree
    i, inv = weld(v); q = v[i].copy(); f = inv[t]; e = np.sort(np.concatenate([f[:, [k, (k + 1) % 3]] for k in range(3)]), 1); e = e[e[:, 0] != e[:, 1]]; e, n = np.unique(e, axis=0, return_counts=True); nb = {}
    for a, b in e[n == 1]: nb.setdefault(a, []).append(b); nb.setdefault(b, []).append(a)
    todo = set(nb); best = []
    while todo:
        a = todo.pop(); loop = [a]; last = None
        while True:
            x = [b for b in nb[loop[-1]] if b in todo]
            if not x: break
            loop.append(x[0]); todo.discard(x[0])
        p = q[loop]
        if (p[:, 2] > top).mean() > 0.9 and np.abs(p[:, 0]).max() < wide and len(loop) > len(best): best = loop
    if still is not None:
        vt, b0, b1 = still; d, j = cKDTree(b0).query(vt[i][best], 8); w = 1 / (d + 1e-3) ** 2; w /= w.sum(1, keepdims=True); home = vt[i][best] + ((b1 - b0)[j] * w[..., None]).sum(1); d, j = cKDTree(q[best]).query(q, 6); w = 1 / (d + 1e-4) ** 2; w /= w.sum(1, keepdims=True); back = home - q[best]
        print("깃을 살의 자리로 되돌림: 너비 %.1f → %.1f mm, 가장 많이 옮긴 거리 %.1f mm" % (1e3 * np.ptp(q[best][:, 0]), 1e3 * np.ptp(home[:, 0]), 1e3 * np.linalg.norm(back, axis=1).max())); q += (back[j] * w[..., None]).sum(1) * smooth(1 - d[:, :1] / (2 * reach)); q[best] = home
    p = q[best]; g = np.linalg.norm(np.diff(np.r_[p, p[:1]], axis=0), axis=1); s = np.r_[0, np.cumsum(g)]; m = int(round(s[-1] / 0.001)); u = np.arange(m) * s[-1] / m
    c = np.stack([np.interp(u, s, np.r_[p[:, k], p[:1, k]]) for k in range(3)], 1); c = nd.gaussian_filter1d(c, sigma / 0.001, axis=0, mode="wrap"); c += (np.stack([np.interp(u, s, np.r_[p[:, k], p[:1, k]]) for k in range(3)], 1) - c).mean(0)
    to = np.stack([np.interp(s[:-1], np.r_[u, s[-1]], np.r_[c[:, k], c[:1, k]]) for k in range(3)], 1) - p; d, j = cKDTree(p).query(q, 6); w = 1 / (d + 1e-4) ** 2; w /= w.sum(1, keepdims=True); q += (to[j] * w[..., None]).sum(1) * smooth(1 - d[:, :1] / reach); q[best] = p + to
    print("깃의 선을 고름: 고리의 정점 %d개, 가장 많이 옮긴 거리 %.1f mm" % (len(best), 1e3 * np.linalg.norm(to, axis=1).max())); return q[inv]


def main():
    cfg = conf.load(sys.argv[1]); out = sys.argv[2]; rc = cfg["rig"]
    import carve
    import raster as R
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"]))
    bz = np.load(os.path.join(out, "body_t.npz")); hz = np.load(os.path.join(out, "hair.npz"))
    cz = np.load(os.path.join(out, "cloth.npz")) if os.path.exists(os.path.join(out, "cloth.npz")) else {}       # 옷이 없는 차림(수영복)은 몸과 머리카락만
    J = {k[2:]: bz[k].astype(float).copy() for k in bz.files if k.startswith("j_")}
    V0 = bz["v"].astype(float); V = V0.copy(); b = np.unique(tp.f[tp.group == 0]); V[b] = hz["cap_v"][b]
    hd = cfg["head"]; V, V0 = shrink(V, hd), shrink(V0, hd)
    J = {k: shrink(v, hd) if v[2] > 1.38 and abs(v[0]) < 0.1 else v for k, v in J.items()}
    for sd, g in (("L", 1), ("R", 2)):                       # 눈알의 가운데
        c = carve.ball(V0[np.unique(tp.f[tp.group == g])])
        J["eye." + ("L" if c[0] > 0 else "R")] = c
    rc = dict(rc, height=cfg["height"])
    B = bones(J, rc); names = [q[0] for q in B]; ix = {n: i for i, n in enumerate(names)}; par = [ix[q[3]] if q[3] else -1 for q in B]
    MT = np.stack([matrix(q[1], q[2], np.asarray(q[4], float)) for q in B]); LEN = np.array([np.linalg.norm(q[2] - q[1]) for q in B])

    # 부품과 가중치
    P = {"body": (V, tp.tris, tp.w)}
    head = np.zeros((1, len(tp.bones)), "f4"); head[0, tp.bones.index("head")] = 1
    for k in [a for a in ("fall", "braid_l", "braid_r", "knot", "front", "fringe") if a + ".v" in hz.files]:
        P[k] = (shrink(hz[k + ".v"], hd), hz[k + ".t"], np.repeat(head, len(hz[k + ".v"]), 0))
    if "fall.grid" in hz.files: grid = hz["fall.grid"]          # 뒤에 붙인 가는 다발을 뺀, 원래의 머리카락의 정점 수(strands.py)
    if "lash.v" in hz.files: P["lash"] = (shrink(hz["lash.v"], hd), hz["lash.t"], tp.w[hz["lash.n"]])          # 속눈썹은 뿌리의 눈꺼풀을 따라간다
    for k in sorted({f[:-2] for f in (cz.files if cz else []) if f.endswith(".v")}):
        P[k] = (cz[k + ".v"].astype(float), cz[k + ".t"], cz[k + ".w"])

    # T에서 A로: 어깨 리듬에 따라 빗장뼈와 위팔이 나누어 내린다
    D = np.tile(np.eye(4), (len(B), 1, 1)); MA = MT.copy()
    drop, clav = np.radians(rc["arm_drop"]), rc["clavicle_share"]
    for i in range(len(B)):
        L = np.eye(4)
        n = names[i]
        a = {"shoulder": drop * clav, "upper_arm": drop * (1 - clav)}.get(n.split(".")[0], 0)
        if a and "twist" not in n:
            Ry = rot_y(a if n.endswith("L") else -a)
            h = MT[i][:3, 3]; L[:3, :3] = Ry; L[:3, 3] = h - Ry @ h
        D[i] = (D[par[i]] if par[i] >= 0 else np.eye(4)) @ L
        MA[i] = D[i] @ MT[i]
    # 부챗살처럼 벌어진 손가락을 가운뎃손가락 쪽으로 모은다. 3D 도구의 그림은 손가락을 벌리라고 했지만, 쉬는 손은 벌어지지 않는다
    for sd in "LR":
        k = [ix["%s.01.%s" % (f, sd)] for f in FINGERS]; dr = MA[k][:, :3, 1]; up = unit(np.cross(MA[k[4]][:3, 3] - MA[k[1]][:3, 3], dr[2]))
        for f in (0, 1, 3, 4):
            a, b = dr[f] - up * (dr[f] @ up), dr[2] - up * (dr[2] @ up); g = np.arctan2(np.cross(a, b) @ up, a @ b) * (rc["fingers"]["thumb"] if f == 0 else rc["fingers"]["close"])
            for q in range(3):
                i = ix["%s.0%d.%s" % (FINGERS[f], q + 1, sd)]; h = MA[k[f]][:3, 3].copy() if q == 0 else h; T_ = np.eye(4)
                T_[:3, :3] = Rotation.from_rotvec(up * g).as_matrix(); T_[:3, 3] = h - T_[:3, :3] @ h
                D[i] = T_ @ D[i]; MA[i] = T_ @ MA[i]
    save = dict(names=names, parent=par, rest_t=MT, rest=MA, length=LEN)
    if "fall.grid" in hz.files: save["fall.grid"] = grid
    gh = [J["shoulder.L"], J["shoulder.R"]]
    QS = None
    for k in (["shift"] if "collar" in rc and "shift" in P else []) + [a for a in P if a != "shift" or "collar" not in rc]:
        v, t, w = P[k]; Q = weights(w.astype(float), v, tp.bones, B)
        if k in ("body", "lash"):                            # 윗눈꺼풀의 몫
            for sd in "LR":
                for nm, s in (("orbicularis03." + sd, 1.0),):
                    m = w[:, tp.bones.index(nm)] * s; Q[:, ix["lid." + sd]] += m; Q[:, ix["head"]] -= m
            Q = np.clip(Q, 0, None)
        if k == "shift" or k == "body":
            # 어깨 둘레의 가중치를 고르게 편다. 천은 살보다 넓게 섞여야 겨드랑이가 덜 접힌다.
            i, inv = weld(v); A = adjacency(inv[t], len(i)); q = Q[i]
            near = np.max([np.exp(-(np.linalg.norm(v[i] - g, axis=1) / rc["spread_radius"]) ** 2) for g in gh], 0)[:, None]
            for _ in range(rc["spread"][0 if k == "body" else 1]):
                q = q * (1 - 0.5 * near) + (A @ q) * 0.5 * near
            Q = q[inv]
        QS = Q if k == "shift" else QS
        if k == "body" and "collar" in rc and "shift" in P:  # 깃 둘레의 살은 깃과 같은 뼈를 같은 몫으로 따른다. 다르게 움직이면 걸을 때 살이 깃을 뚫는다
            from scipy.spatial import cKDTree
            sv = P["shift"][0]; r0, r1, z0 = rc["collar"]; m = np.flatnonzero((np.abs(v[:, 0]) < 0.16) & (v[:, 2] > z0)); d, i = cKDTree(sv).query(v[m]); f = (1 - smooth((d - r0) / (r1 - r0)))[:, None]; Q[m] = Q[m] * (1 - f) + QS[i] * f
        o, w4 = top4(Q)
        va = dqs(v, o, w4, D)
        if k in ("shift", "body", "strap_l", "strap_r"):
            m = np.max([1.4 * (1 - np.linalg.norm(v - g, axis=1) / rc["relax_radius"]) for g in gh], 0)
            va = relax(v, va, t, smooth(m), rc["relax"], R.vnormals) if k in ("shift", "body") else va
        save.update({k + ".v": va.astype("f4"), k + ".vt": v.astype("f4"), k + ".t": t.astype("i4"), k + ".j": o.astype("i2"), k + ".w": w4.astype("f4")})
        print("%-9s 정점 %5d, 면 %5d, 가장 많이 옮긴 거리 %.1f cm" % (k, len(v), len(t), 100 * np.linalg.norm(va - v, axis=1).max()))
    if "shift" in P: sleeves(save, P, MA, ix, rc["sleeve"])
    if "trap" in rc:                                         # 같은 자리는 모두 같은 만큼 옮기므로 살, 깃, 끈, 머리카락이 서로 뚫지 않는다
        q = rc["trap"]; ss = lambda a, b, u: smooth(np.clip((u - a) / (b - a), 0, 1))
        for k in P:
            u = save[k + ".v"].astype(float); ax = np.abs(u[:, 0]); x0, x1, x2, x3 = q["x"]; z0, z1, z2, z3 = q["z"]; n, a0, a1, h0, h1, h2, h3 = q["neck"]
            dz = q["down"] * ss(x0, x1, ax) * (1 - ss(x2, x3, ax)) * ss(z0, z1, u[:, 2]) * (1 - ss(z2, z3, u[:, 2])); dx = n * u[:, 0] * ss(a0, a1, ax) * (1 - ss(x1, x2, ax)) * ss(h0, h1, u[:, 2]) * (1 - ss(h2, h3, u[:, 2]))
            u[:, 2] -= dz; u[:, 0] -= dx; save[k + ".v"] = u.astype("f4")
        print("목 옆의 어깨선을 %.0f mm 내리고 목을 %.1f%% 좁혔다" % (1000 * q["down"], 100 * q["neck"][0]))
    if "shift" in P:                                       # 옷의 손질: 옷이 없는 차림은 건너뛴다
        # 어깨 뒤의 모난 곳을 다듬는다: 이웃의 평균으로 고르고, 줄어든 만큼 겉으로 되돌린다
        from scipy.spatial import cKDTree
        c = rc["shoulder_round"]; v = save["shift.v"].astype(float); i, inv = weld(P["shift"][0]); t = inv[save["shift.t"]]; q = v[i]; A = adjacency(t, len(i)); n0 = R.vnormals(q, t)
        for sd, sg in (("L", 1), ("R", -1)):
            g = MA[ix["upper_arm." + sd]][:3, 3]
            w = smooth(1.6 * (1 - np.linalg.norm(q - g, axis=1) / c["radius"]))[:, None] * (smooth((P["shift"][0][i][:, 0:1] * sg - 0.09) / c["ramp"]) if "ramp" in c else P["shift"][0][i][:, 0:1] * sg > 0.09)
            a = q.copy()
            for _ in range(c["iterations"]):
                a = a + 0.5 * w * (A @ a - a)
            d = ((q - a) * n0).sum(1, keepdims=True) * w; m = (d * w).sum() / max(w.sum(), 1e-9); q = a + n0 * w * m * 0.8
            print("어깨 %s를 다듬음: 되돌린 두께 %.1f mm, 가장 많이 옮긴 거리 %.1f mm" % (sd, 1000 * m, 1000 * np.linalg.norm(a - v[i], axis=1).max()))
        save["shift.v"] = q[inv].astype("f4")
        if "rim" in rc: save["shift.v"] = even_rim(save["shift.v"].astype(float), save["shift.t"], *rc["rim"], (P["shift"][0], P["body"][0], save["body.v"].astype(float)) if rc.get("rim_still") else None).astype("f4")
        # 어깨끈을 속 드레스의 겉으로 낸다
        sv = save["shift.v"].astype(float); sn = R.vnormals(sv, save["shift.t"]); tree = cKDTree(sv)
        for k in [a for a in ("strap_l", "strap_r") if a in P]:
            q = save[k + ".v"].astype(float); vt = P[k][0]; d0, i0 = cKDTree(P["shift"][0]).query(vt, 3); n0 = R.vnormals(P["shift"][0], save["shift.t"])
            def off(p, base, nn, d, i):
                w = 1 / (d + 0.004); w /= w.sum(1, keepdims=True)
                return (((p[:, None] - base[i]) * nn[i]).sum(2) * w).sum(1), (nn[i] * w[..., None]).sum(1)
            want, _ = off(vt, P["shift"][0], n0, d0, i0)
            for _ in range(3):
                got, nn = off(q, sv, sn, *tree.query(q, 3)); q += nn * np.maximum(np.maximum(want, rc["strap_gap"]) - got, 0)[:, None]
            if "strap_most" in rc:                               # 팔을 내리면 어깨 위에서 끈이 뜬다. 천에서 이 거리보다 멀어지지 않게 붙인다
                A2 = adjacency(save[k + ".t"], len(q))
                for _ in range(8):
                    got, nn = off(q, sv, sn, *tree.query(q, 6)); q += nn * (np.clip(want, rc["strap_gap"], rc["strap_most"]) - got)[:, None]
                    q += 0.35 * nn * (((A2 @ q) - q) * nn).sum(1, keepdims=True)
                got, nn = off(q, sv, sn, *tree.query(q, 3)); q += nn * np.maximum(rc["strap_gap"] - got, 0)[:, None]
            save[k + ".v"] = q.astype("f4")
            d, i = tree.query(q, 4); w = 1 / (d + 0.004); w /= w.sum(1, keepdims=True); W = np.zeros((len(q), len(B)))   # 천을 그대로 따라가게 한다
            for a in range(4):
                for b in range(4):
                    np.add.at(W, (np.arange(len(q)), save["shift.j"][i[:, a], b]), w[:, a] * save["shift.w"][i[:, a], b])
            o, w4 = top4(W); save[k + ".j"], save[k + ".w"] = o.astype("i2"), w4.astype("f4")
        # 신발은 발가락의 몫을 발의 방향으로만 정한다. 발가락마다의 가중치는 앞코를 갈라지게 했다.
        for sd, k in (("L", "shoe_l"), ("R", "shoe_r")):
            v = P[k][0]; ball, tip, an = MT[ix["toe." + sd]][:3, 3], None, MT[ix["foot." + sd]][:3, 3]; d = unit(MT[ix["toe." + sd]][:3, 1] * [1, 1, 0])
            a = smooth(((v - ball) @ d + 0.022) / 0.05); b = smooth((v[:, 2] - an[2] - 0.004) / 0.05)
            W = np.zeros((len(v), len(B))); W[:, ix["toe." + sd]] = a * (1 - b); W[:, ix["foot." + sd]] = (1 - a) * (1 - b); W[:, ix["shin." + sd]] = b
            o, w4 = top4(W); save[k + ".j"], save[k + ".w"] = o.astype("i2"), w4.astype("f4")
        # 밤 옷처럼 몸통이 윗부분에 이어 붙은 옷은, 두 부품이 함께 쓰는 정점의 자리와 가중치를 같게 한다
        d, i = cKDTree(P["shift"][0]).query(P["dress"][0]); on = d < 1e-6
        for a in (".v", ".j", ".w"):
            save["dress" + a][on] = save["shift" + a][i[on]]
    np.savez_compressed(os.path.join(out, "rig.npz"), **save)

    # 발의 자리: 신발 바닥의 뒤 끝과 앞 끝. 맨발이면 발바닥의 정점에서 잰다
    feet = {}
    for sd, k in (("L", "shoe_l"), ("R", "shoe_r")):
        Vb = V[np.unique(tp.f[tp.group == 0])]; v = P[k][0] if k in P else Vb[(Vb[:, 0] * (1 if sd == "L" else -1) > 0.02) & (np.abs(Vb[:, 0]) < 0.3)]; s = v[v[:, 2] < 0.03]
        d = unit((J["toe." + sd] - J["ankle." + sd]) * [1, 1, 0]); u = s[:, :2] @ d[:2]
        c = s[:, :2].mean(0); e = np.array([-d[1], d[0]])
        at = lambda q: (np.array([*(d[:2] * q + e * (c @ e)), 0.0])).tolist()
        feet[sd] = {"heel": at(u.min()), "toe": at(u.max()), "ankle_y": float(J["ankle." + sd][1])}
    json.dump({"joints": {"feet": feet}}, open(os.path.join(out, "analysis.json"), "w"), indent=1)
    blend(cfg["name"], out, B, MT, MA, save, [k for k in ("body", "shift", "dress", "under", "shoe_l", "shoe_r") if k in P], P, cfg)


def blend(name, out, B, MT, MA, S, parts, P, cfg):
    """humanoid/motion.py가 읽는 뼈대와 메시. 메시는 팔이 몸을 뚫는지 재는 데에만 쓴다."""
    import bpy
    from mathutils import Matrix, Vector
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm = bpy.data.armatures.new("rig"); rig = bpy.data.objects.new("rig", arm)
    bpy.context.scene.collection.objects.link(rig); bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for (nm, h, t, p, z), M, L in zip(B, MA, S["length"]):
        e = arm.edit_bones.new(nm); e.head, e.tail = Vector(M[:3, 3]), Vector(M[:3, 3] + M[:3, 1] * L)
        e.align_roll(Vector(M[:3, 2]))
        if p:
            e.parent = arm.edit_bones[p]
    bpy.ops.object.mode_set(mode="OBJECT")
    rig["t_pose"] = json.dumps({b[0]: M.tolist() for b, M in zip(B, MT)}); rig["rest"] = "A"; rig["height"] = cfg["height"]
    err = max(np.abs(np.array(arm.bones[b[0]].matrix_local) - M).max() for b, M in zip(B, MA))
    vs, ts, js, ws, n = [], [], [], [], 0
    cuff = cfg["cloth"]["shift"]["cuff"] if "shift" in P else 0.0
    for k in parts:
        v, t = S[k + ".v"], S[k + ".t"]
        if k == "body":                                      # 옷 밖으로 나온 손만
            t = t[(np.abs(P[k][0][t][..., 0]) > cuff - 0.02).all(1)]
        j, w = S[k + ".j"].copy(), S[k + ".w"].copy()
        if k in ("dress", "under"):                          # 치마는 골반을 따르는 종 모양으로 본다
            low = v[:, 2] < 0.95; j[low], w[low] = 0, 0; j[low, 0], w[low, 0] = [b[0] for b in B].index("hips"), 1
        vs.append(v); ts.append(t + n); js.append(j); ws.append(w); n += len(v)
    v, t, j, w = (np.concatenate(a) for a in (vs, ts, js, ws))
    use = np.unique(t); mp = np.zeros(len(v), int); mp[use] = np.arange(len(use))
    me = bpy.data.meshes.new(name); me.from_pydata(v[use].tolist(), [], mp[t].tolist())
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    gs = [ob.vertex_groups.new(name=b[0]) for b in B]
    for i, q in enumerate(use):
        for a, c in zip(j[q], w[q]):
            if c > 0:
                gs[a].add([i], float(c), "REPLACE")
    ob.modifiers.new("Armature", "ARMATURE").object = rig; ob.parent = rig
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, name + ".blend"))
    print("뼈 %d개, 뼈대의 행렬의 차이 %.1e, 팔을 재는 메시의 정점 %d개" % (len(B), err, len(use)))


if __name__ == "__main__":
    main()
