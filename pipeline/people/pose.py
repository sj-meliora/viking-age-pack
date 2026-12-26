"""바탕 메시(A에 가까운 자세)를 그림의 T 자세로 옮긴다. fit.py가 부른다.

MakeHuman의 뼈 163개를 큰 마디로 묶고, 마디마다 "처음 마디의 머리와 꼬리를 목표의 머리와 꼬리로 옮기는" 변환을 정한 뒤
원래의 가중치로 섞는다. 마디의 길이가 다르면 마디의 방향으로만 늘인다. 몸통은 높이의 대응표로 옮긴다.
"""
import numpy as np


def nrm(a):
    return a / np.linalg.norm(a)


def frame(axis, ref):
    """axis를 첫째 축으로, ref를 둘째 축 쪽으로 두는 직교 좌표."""
    a = nrm(np.asarray(axis, float))
    b = nrm(np.asarray(ref, float) - a * np.dot(a, ref))
    return np.stack([a, b, np.cross(a, b)], 1)


def rot_mix(r0, r1, t):
    """두 회전 사이."""
    d = r1 @ r0.T
    c = np.clip((np.trace(d) - 1) / 2, -1, 1)
    th = np.arccos(c)
    if th < 1e-6:
        return r0
    k = np.array([d[2, 1] - d[1, 2], d[0, 2] - d[2, 0], d[1, 0] - d[0, 1]]) / (2 * np.sin(th))
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    a = th * t
    return (np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K) @ r0


FACE = ("head", "jaw", "levator", "oculi", "orbicularis", "oris", "risorius", "special", "temporalis", "tongue", "eye")


def is_face(b):
    return b.split(".")[0].rstrip("0123456789") in FACE


class Tpl:
    def __init__(self, path):
        z = np.load(path)
        self.v = z["v"].astype(float)
        self.uv, self.f, self.ft, self.group = z["uv"], z["f"], z["ft"], z["group"]
        self.base = z["base"]                  # 정점마다 base.obj의 번호
        self.of = np.full(20000, -1)
        self.of[self.base] = np.arange(len(self.base))
        self.bones = [str(b) for b in z["bones"]]
        self.h = dict(zip(self.bones, z["heads"].astype(float)))
        self.t = dict(zip(self.bones, z["tails"].astype(float)))
        self.w = np.zeros((len(self.v), len(self.bones)), "f4")
        self.w[z["wi"], z["wb"]] = z["wv"]
        body = np.unique(self.f[self.group == 0])
        s = self.w.sum(1)
        # 눈알과 속눈썹은 머리에 붙인다
        no = s < 1e-6
        self.w[no, self.bones.index("head")] = 1
        self.w /= self.w.sum(1, keepdims=True)
        self.body = body
        self.tris = np.concatenate([self.f[:, [0, 1, 2]], self.f[:, [0, 2, 3]]])
        self.tris_uv = np.concatenate([self.ft[:, [0, 1, 2]], self.ft[:, [0, 2, 3]]])
        self.tri_group = np.concatenate([self.group, self.group])
        ok = (self.tris[:, 0] != self.tris[:, 2]) & (self.tris[:, 1] != self.tris[:, 2])
        self.tris, self.tris_uv, self.tri_group = self.tris[ok], self.tris_uv[ok], self.tri_group[ok]

    def group_verts(self, g):
        return np.unique(self.f[self.group == g])


def to_t(tp, cfg):
    """T 자세의 정점과, 큰 관절의 새 자리를 돌려준다."""
    T = cfg["t_pose"]
    zmap = np.array(T["z_map"], float)        # [원래 높이, 그림의 높이]
    dy = T["torso_dy"]
    P = tp.v
    out = np.zeros_like(P)
    idx = {b: i for i, b in enumerate(tp.bones)}

    def torso(p):
        q = p.copy()
        q[:, 2] = np.interp(p[:, 2], zmap[:, 0], zmap[:, 1])
        q[:, 1] = p[:, 1] + dy
        return q

    hd = T["head"]                            # 머리: 비율과 자리
    hc = tp.h["head"]

    def head(p):
        q = (p - hc) * hd["scale"] + np.array(hd["pivot"])
        z0, k = hd["crown"]                   # 이 높이 위의 머리뼈를 낮춘다(머리카락의 두께만큼)
        q[:, 2] = np.where(q[:, 2] > z0, z0 + (q[:, 2] - z0) * k, q[:, 2])
        return q

    maps = {}
    for b in tp.bones:
        maps[b] = torso
    # 목은 몸통과 머리 사이를 잇는다
    def neck(k):
        return lambda p: torso(p) * (1 - k) + head(p) * k
    maps["neck01"], maps["neck02"], maps["neck03"] = neck(0.25), neck(0.6), neck(0.9)
    for b in tp.bones:
        if is_face(b):
            maps[b] = head
    joints = {}
    for sd, m in (("L", 1.0), ("R", -1.0)):
        S = np.array([m, 1, 1])
        J = {k: np.array(v, float) * S for k, v in T["joints"].items()}
        h, t = (lambda b: tp.h[b + "." + sd]), (lambda b: tp.t[b + "." + sd])

        def seg(a0, b0, a1, b1, R0, R1, sc=1.0):
            """a0-b0 마디를 a1-b1로. R0, R1은 처음과 목표의 좌표(첫째 축이 마디의 방향)."""
            k = np.linalg.norm(b1 - a1) / np.linalg.norm(b0 - a0)
            M = R1 @ np.diag([k, sc, sc]) @ R0.T
            return lambda p: (p - a0) @ M.T + a1
        # 팔
        sh0, el0, wr0 = h("upperarm01"), h("lowerarm01"), h("wrist")
        sh1, el1, wr1 = J["shoulder"], J["elbow"], J["wrist"]
        hinge0 = nrm(np.cross(el0 - sh0, wr0 - el0))
        hinge1 = nrm(np.array([0, 0, -1.0 * m]))        # 팔꿈치는 앞으로 굽는다
        ua = seg(sh0, el0, sh1, el1, frame(el0 - sh0, hinge0), frame(el1 - sh1, hinge1))
        # 손: 가운데손가락의 뿌리까지를 손의 방향으로, 손바닥은 아래로
        k3, k2, k5 = h("finger3-1"), h("finger2-1"), h("finger5-1")
        hf0 = frame(k3 - wr0, k2 - k5)
        hf1 = frame(J["hand_dir"], np.array([0, -1.0, 0]))
        sc = T.get("hand_scale", 1.0)
        MH = hf1 @ hf0.T * sc
        hand = lambda p, a=wr0, b=wr1, M=MH: (p - a) @ M.T + b
        fa0h, fa1h = frame(wr0 - el0, hinge0), frame(wr1 - el1, hinge1)
        fa0w = frame(wr0 - el0, k2 - k5)
        fa1w = frame(wr1 - el1, np.array([0, -1.0, 0]))
        Rh, Rw = fa1h @ fa0h.T, fa1w @ fa0w.T
        for b, tt in (("lowerarm01", 0.15), ("lowerarm02", 0.7)):
            R = rot_mix(Rh, Rw, tt)
            maps[b + "." + sd] = seg(el0, wr0, el1, wr1, fa0h, R @ fa0h)
        maps["upperarm01." + sd] = maps["upperarm02." + sd] = ua
        # 어깨뼈와 빗장뼈: 몸통과 위팔 사이를 잇는다
        maps["shoulder01." + sd] = lambda p, u=ua: torso(p) * 0.6 + u(p) * 0.4
        maps["clavicle." + sd] = lambda p, u=ua: torso(p) * 0.92 + u(p) * 0.08
        for b in tp.bones:
            if b.endswith("." + sd) and (b.startswith("finger") or b.startswith("metacarpal") or b.startswith("wrist")):
                maps[b] = hand
        # 다리
        hp0, kn0, an0 = h("upperleg01"), h("lowerleg01"), h("foot")
        hp1, kn1, an1 = J["hip"], J["knee"], J["ankle"]
        fwd0 = nrm((t("foot") - an0) * [1, 1, 0])
        a = np.radians(T["toe_out"]) * m
        fwd1 = np.array([np.sin(a), -np.cos(a), 0])
        ul = seg(hp0, kn0, hp1, kn1, frame(kn0 - hp0, fwd0), frame(kn1 - hp1, fwd1 * [0.5, 1, 1]))
        ll = seg(kn0, an0, kn1, an1, frame(an0 - kn0, fwd0), frame(an1 - kn1, fwd1))
        F0, F1 = frame([0, 0, 1], fwd0), frame([0, 0, 1], fwd1)
        kz = an1[2] / an0[2]
        MF = F1 @ np.diag([kz, T.get("foot_scale", 1.0), T.get("foot_scale", 1.0)]) @ F0.T
        foot = lambda p, a=an0, b=an1, M=MF: (p - a) @ M.T + b
        maps["pelvis." + sd] = lambda p, u=ul: torso(p) * 0.8 + u(p) * 0.2
        maps["upperleg01." + sd] = maps["upperleg02." + sd] = ul
        maps["lowerleg01." + sd] = maps["lowerleg02." + sd] = ll
        for b in tp.bones:
            if b.endswith("." + sd) and (b.startswith("foot") or b.startswith("toe")):
                maps[b] = foot
        joints.update({k + "." + sd: v for k, v in J.items() if k != "hand_dir"})
        for b in ("finger1-1", "finger1-2", "finger1-3", "finger2-1", "finger2-2", "finger2-3", "finger3-1", "finger3-2",
                  "finger3-3", "finger4-1", "finger4-2", "finger4-3", "finger5-1", "finger5-2", "finger5-3"):
            joints[b + "." + sd] = hand(h(b)[None])[0]
            joints[b + "-tail." + sd] = hand(t(b)[None])[0]
        joints["toe." + sd] = foot(t("foot")[None])[0]
        joints["toe-tip." + sd] = foot(t("toe2-3")[None])[0]
        joints["clavicle." + sd] = torso(h("clavicle")[None])[0]
    done = {}
    for b in tp.bones:
        w = tp.w[:, idx[b]]
        i = np.flatnonzero(w > 1e-5)
        if len(i):
            out[i] += maps[b](P[i]) * w[i, None]
    for b in ("spine05", "spine04", "spine03", "spine02", "spine01", "neck01", "neck02", "neck03"):
        joints[b] = maps[b](tp.h[b][None])[0]
    joints["head"] = head(tp.h["head"][None])[0]
    joints["head-top"] = head(tp.t["head"][None])[0]
    return out, joints
