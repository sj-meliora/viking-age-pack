"""게임용 모델(GLB)의 뼈대에서 바로 동작을 만드는 바탕. (#68, 무술 훈련)

주인공의 blend는 저장소에 없고, 다시 만들려면 입력 그림부터 구워야 한다. 뼈대와 서 있는 자세는 게임용 GLB에 모두 있으므로 여기서
읽고, 동작만 든 파일을 써낸다. numpy만 쓴다. 좌표는 glTF의 것이다: +Y가 위, 인물은 +Z를 보고, 인물의 왼쪽이 +X다.

Pose는 한 때의 자세를 관절의 자리와 방향으로 적은 것이라, 두 자세의 사이를 그대로 이을 수 있다. solve가 이것을 뼈마다의 회전으로 푼다.
"""
import json
import struct

import numpy as np

TORSO = ["hips", "spine", "chest", "upper_chest", "neck", "head"]
FINGERS = ["thumb", "index", "middle", "ring", "pinky"]
FIST = {"thumb": (18, 30, 28), "index": (62, 78, 40), "middle": (66, 80, 42), "ring": (68, 80, 42), "pinky": (68, 78, 42)}
OPEN = {"thumb": (4, 8, 8), "index": (6, 8, 2), "middle": (10, 12, 4), "ring": (14, 15, 6), "pinky": (18, 18, 8)}
HOOK = {"thumb": (12, 24, 24), "index": (34, 66, 34), "middle": (36, 68, 36), "ring": (40, 68, 36), "pinky": (64, 74, 40)}  # 시위를 거는 세 손가락


def norm(v): return np.asarray(v, float) / max(np.linalg.norm(v), 1e-9)


def q2m(q):
    x, y, z, w = np.asarray(q, float)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def m2q(m):
    t = np.trace(m)
    if t > 0:
        s = np.sqrt(t + 1) * 2; q = [(m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, s / 4]
    else:
        i = int(np.argmax(np.diag(m))); j, k = (i + 1) % 3, (i + 2) % 3
        s = np.sqrt(max(m[i, i] - m[j, j] - m[k, k] + 1, 1e-12)) * 2; q = [0, 0, 0, 0]
        q[i] = s / 4; q[j] = (m[j, i] + m[i, j]) / s; q[k] = (m[k, i] + m[i, k]) / s; q[3] = (m[k, j] - m[j, k]) / s
    q = np.array(q); return q / np.linalg.norm(q)


def slerp(a, b, t):
    qa, qb = m2q(a), m2q(b); d = qa @ qb
    if d < 0: qb, d = -qb, -d
    if d > 0.9995: q = qa + (qb - qa) * t
    else:
        th = np.arccos(d); q = (np.sin((1 - t) * th) * qa + np.sin(t * th) * qb) / np.sin(th)
    return q2m(q / np.linalg.norm(q))


def rot(axis, deg):
    a = norm(axis); t = np.radians(deg); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K


def frame(d, p):
    """d를 Y축으로, p에 가까운 쪽을 Z축으로 하는 회전."""
    d = norm(d); p = norm(np.asarray(p, float) - (np.asarray(p, float) @ d) * d); return np.stack([np.cross(d, p), d, p], 1)


class Glb:
    def __init__(s, path):
        d = open(path, "rb").read(); n = struct.unpack("<I", d[12:16])[0]
        s.j = json.loads(d[20:20 + n]); s.b = d[28 + n:]

    def acc(s, i):
        a = s.j["accessors"][i]; v = s.j["bufferViews"][a["bufferView"]]; c = {"SCALAR": 1, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
        return np.frombuffer(s.b, "<f4", a["count"] * c, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(a["count"], c)


class Rig:
    def __init__(s, path):
        g = Glb(path); N = g.j["nodes"]; root = next(i for i, n in enumerate(N) if n.get("name") == "root")
        s.order, s.par, s.t, s.q = [], {}, {}, {}

        def walk(i, p):
            n = N[i]; k = n["name"]; s.order.append(k); s.par[k] = p
            s.t[k] = np.array(n.get("translation", [0, 0, 0]), float); s.q[k] = np.array(n.get("rotation", [0, 0, 0, 1]), float)
            for c in n.get("children", []): walk(c, k)
        walk(root, None)
        s.R, s.H = s.fk({k: q2m(s.q[k]) for k in s.order}, s.t["hips"])
        a = next(a for a in g.j["animations"] if a["name"] == "idle"); L = {k: q2m(s.q[k]) for k in s.order}; hips = s.t["hips"]
        for c in a["channels"]:
            k = N[c["target"]["node"]].get("name")
            if k in L:
                v = g.acc(a["samplers"][c["sampler"]]["output"])[0]
                if c["target"]["path"] == "rotation": L[k] = q2m(v)
                elif c["target"]["path"] == "translation" and k == "hips": hips = np.array(v, float)
        s.idle_local = L; s.IR, s.IH = s.fk(L, hips)
        s.len = {(a_, b_, sd): np.linalg.norm(s.H[f"{b_}.{sd}"] - s.H[f"{a_}.{sd}"]) for a_, b_ in (("upper_arm", "forearm"), ("forearm", "hand"), ("thigh", "shin"), ("shin", "foot")) for sd in "LR"}
        # 손의 축: f는 손목에서 가운뎃손가락으로, l은 새끼에서 검지로(엄지 쪽), 셋째는 둘에 수직인 축
        s.hand = {}
        for sd in "LR":
            f = norm(s.H[f"middle.01.{sd}"] - s.H[f"hand.{sd}"]); l = s.H[f"index.01.{sd}"] - s.H[f"pinky.01.{sd}"]; l = norm(l - (l @ f) * f)
            s.hand[sd] = np.stack([f, l, np.cross(f, l)], 1)   # 쉬는 자세에서의 세 축 (세계). 손바닥은 왼손이면 셋째 축, 오른손이면 그 반대쪽을 본다

    def fk(s, L, hips):
        R, H = {}, {}
        for k in s.order:
            p = s.par[k]; t = hips if k == "hips" else s.t[k]
            R[k] = L[k] if p is None else R[p] @ L[k]; H[k] = t.copy() if p is None else H[p] + R[p] @ t
        return R, H

    def local(s, R, hips):
        """세계의 회전과 골반의 자리 → 부모에 대한 회전과, root의 좌표로 적은 골반의 자리 (파일에 적는 값)."""
        return s._local(R), R["root"].T @ (np.asarray(hips) - s.t["root"])

    def _local(s, R):
        return {k: R[k] if s.par[k] is None else R[s.par[k]].T @ R[k] for k in s.order}


class Pose:
    """torso: 몸통과 머리의 회전(쉬는 자세에서 돈 만큼, 세계), hips: 골반의 자리, wrist, elbow: 손목의 자리와 팔꿈치가 향하는 쪽,
    palm: 손의 세 축(손끝, 엄지 쪽, 둘에 수직인 쪽)을 열로 하는 행렬, ankle, foot, knee, fist: 손을 쥔 정도, clav: 빗장뼈를 드는 각도."""
    def __init__(s, **k): s.__dict__.update(k)

    def copy(s, **k):
        c = lambda v: {a: c(b) for a, b in v.items()} if isinstance(v, dict) else np.array(v, float)
        q = Pose(**{a: c(b) for a, b in s.__dict__.items()}); q.__dict__.update(k); return q


def mix(a, b, t):
    def m(x, y, k=None):
        if isinstance(x, dict): return {i: m(x[i], y[i]) for i in x}
        x, y = np.asarray(x, float), np.asarray(y, float)
        return slerp(x, y, t) if x.shape == (3, 3) else x + (y - x) * t
    return Pose(**{k: m(getattr(a, k), getattr(b, k)) for k in a.__dict__})


def bend(o, e, l1, l2, pole):
    d = e - o; n = min(np.linalg.norm(d), 0.9985 * (l1 + l2)); u = norm(d); p = norm(np.asarray(pole, float) - (pole @ u) * u)
    c = np.clip((l1 * l1 + n * n - l2 * l2) / (2 * l1 * n), -1, 1); return o + l1 * (c * u + np.sqrt(1 - c * c) * p), o + u * n


def aim(rig, bn, tip, d, p, p0):
    return frame(d, p) @ frame(rig.H[tip] - rig.H[bn], p0).T @ rig.R[bn]


FWD = np.array([0.0, 0, 1]); UP = np.array([0.0, 1, 0])


def solve(rig, p):
    R = {"root": rig.IR["root"].copy()}; H = {}
    for k in TORSO: R[k] = p.torso[k] @ rig.R[k]

    def head(k):
        if k == "hips": return p.hips
        q = rig.par[k]
        return head(q) + R[q] @ rig.t[k]
    follow = lambda k: R.__setitem__(k, R[rig.par[k]] @ q2m(rig.q[k]))
    for s, sg in (("L", 1.0), ("R", -1.0)):
        th, sh, ft, to = (f"{b}.{s}" for b in ("thigh", "shin", "foot", "toe"))
        o = head(th); kn, an = bend(o, p.ankle[s], rig.len["thigh", "shin", s], rig.len["shin", "foot", s], p.knee[s])
        R[th] = aim(rig, th, sh, kn - o, p.knee[s], FWD); R[sh] = aim(rig, sh, ft, an - kn, p.knee[s], FWD); R[ft] = p.foot[s] @ rig.R[ft]
        R[to] = R[ft] @ q2m(rig.q[to]) if not hasattr(p, "toe") else rot(p.foot[s] @ np.array([1.0, 0, 0]), -float(p.toe[s])) @ R[ft] @ q2m(rig.q[to])
        sd, ua, fa, hd, uat, fat = (f"{b}.{s}" for b in ("shoulder", "upper_arm", "forearm", "hand", "upper_arm_twist", "forearm_twist"))
        cd = p.torso["upper_chest"]; R[sd] = cd @ rot([0, 0, 1], sg * float(p.clav[s][0])) @ rot([0, 1, 0], -sg * float(p.clav[s][1])) @ rig.R[sd]
        o = head(ua); el, wr = bend(o, p.wrist[s], rig.len["upper_arm", "forearm", s], rig.len["forearm", "hand", s], p.elbow[s])
        R[ua] = aim(rig, ua, fa, el - o, p.elbow[s], -FWD); R[fa] = aim(rig, fa, hd, wr - el, -p.elbow[s], FWD)
        R[hd] = p.palm[s] @ rig.hand[s].T @ rig.R[hd]
        nt = R[fa] @ q2m(rig.q[fat]) if rig.par[fat] == fa else R[fa] @ rig.R[fa].T @ rig.R[fat]
        # 손이 아래팔의 축으로 돈 만큼의 절반을 비틀림 뼈에 나눈다
        ax = norm(wr - el); Rw = R[hd] @ (nt @ (rig.R[fat].T @ rig.R[hd])).T; q = m2q(Rw); a = 2 * np.degrees(np.arctan2(q[:3] @ ax, q[3])); a = (a + 180) % 360 - 180
        R[fat] = rot(ax, 0.5 * a) @ nt; R[uat] = R[ua] @ rig.R[ua].T @ rig.R[uat]
        g = float(p.fist[s]); hook = float(p.hook[s]) if hasattr(p, "hook") else 0.0
        for fn in FINGERS:
            for i in range(3):
                bn = f"{fn}.0{i + 1}.{s}"; follow(bn); c = (1 - g) * OPEN[fn][i] + g * ((1 - hook) * FIST[fn][i] + hook * HOOK[fn][i])
                R[bn] = R[bn] @ rot([1, 0, 0], c)
    for k in rig.order:
        if k not in R: follow(k)
    return R, {k: head(k) for k in ("hips",)}


def from_idle(rig):
    R, H = rig.IR, rig.IH; T = {k: R[k] @ rig.R[k].T for k in TORSO}; w, e, pl, an, ft, kn, cl = {}, {}, {}, {}, {}, {}, {}
    for s in "LR":
        w[s] = H[f"hand.{s}"].copy(); m = 0.5 * (H[f"upper_arm.{s}"] + w[s]); e[s] = norm(H[f"forearm.{s}"] - m) if np.linalg.norm(H[f"forearm.{s}"] - m) > 0.01 else -FWD
        pl[s] = R[f"hand.{s}"] @ rig.R[f"hand.{s}"].T @ rig.hand[s]; an[s] = H[f"foot.{s}"].copy(); ft[s] = R[f"foot.{s}"] @ rig.R[f"foot.{s}"].T
        kn[s] = norm(H[f"shin.{s}"] - 0.5 * (H[f"thigh.{s}"] + an[s])); cl[s] = np.zeros(2)
    return Pose(torso=T, hips=H["hips"].copy(), wrist=w, elbow=e, palm=pl, ankle=an, foot=ft, knee=kn, fist={s: np.array(0.0) for s in "LR"}, hook={s: np.array(0.0) for s in "LR"},
                toe={s: np.array(0.0) for s in "LR"}, clav=cl)


def write_bin(rig, clips, path):
    """clips: {이름: [(뼈마다의 자리 회전, 골반의 자리), ...]}. 프레임마다 골반의 자리(실수 셋)와 뼈마다의 회전(두 바이트 정수 넷)을 적는다.
    GLB로 두면 Godot이 불러들일 때 초당 서른 장으로 다시 굽고, 뼈의 이름도 바뀐다. 게임이 이 파일을 읽어 Animation을 만든다."""
    with open(path, "wb") as f:
        for fr in clips.values():
            q = np.array([[m2q(L[k]) for k in rig.order] for L, _ in fr])
            for i in range(1, len(q)):
                d = (q[i] * q[i - 1]).sum(-1) < 0; q[i][d] *= -1
            f.write(np.asarray([h for _, h in fr], "<f4").tobytes()); f.write(np.round(q * 32767).astype("<i2").tobytes())
