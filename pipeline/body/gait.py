"""gait.py: 한 사람의 걷기 기록에서 여러 주기를 겹쳐 평균 내고, 좌우를 대칭으로 만들어, 고리로 이어지는 걷기 한 주기를 만든다.
서 있기는 느린 흔들림만 옮기고 숨쉬기를 더한다(still).

move.py가 걷기의 설정에 "cycles"가, 서 있기의 설정에 "sway"가 있을 때 부른다. 따로 돌리면 기록의 걸음새를 숫자로 보여 준다:
    python3 pipeline/body/gait.py pipeline/mocap/accad/Female1_B03_Walk1.bvh

왜 이렇게 하나: 한 주기만 잘라 쓰면 그 걸음의 버릇(고개, 한쪽 팔, 기운 골반)과 이음매가 그대로 남는다. 여러 주기를 디딤의 때에 맞춰 겹치고
좌우를 뒤집은 것까지 함께 평균 내면, 그 사람의 걸음새는 남고 삐뚤어짐과 이음매는 없어진다.

1. 발목이 엉덩이보다 가장 앞에 있는 때를 찾아, 왼발의 그때에서 다음 왼발의 그때까지를 0~1로 편다. 사이의 오른발은 0.5에 둔다.
   발뒤꿈치가 땅에 닿는 때는 그보다 두 장면쯤 뒤라서 따로 찾는다(strike). 같은 때로 보면 발을 너무 앞에 디뎌 무릎이 40도 넘게 굽는다.
2. 주기마다 뼈의 세계 회전과 골반의 자리를 같은 때에서 뽑는다. 오른발에서 시작한 주기는 좌우를 뒤집어 함께 평균 낸다.
3. 자세(평균)는 팔을 내린 그림의 것으로 두고, 움직임(평균에서 벗어난 몫)만 옮긴다. 팔은 가슴에서 잰 흔들림의 각과 팔꿈치의 각만 옮긴다.
4. 디딘 발은 발바닥에서 가장 낮은 점이 땅에 붙은 채 굴러가게 하고(미끄러지지 않는다), 든 발은 기록의 길을 두 끝에 맞춰 잇는다.
   메시의 두 발이 조금 달라서(발바닥 4 mm) 두 발의 길을 좌우 대칭으로 평균 낸다.
5. 골반의 높이는 디딘 다리의 무릎이 사람의 보행 값(knee)을 따르게 정하고, 다리는 두 마디 IK로 푼다. 디디기 직전의 발이 다리보다 멀리 나가면
   골반을 내리지 않고 발을 덜 뻗는다. 디디는 때의 앞뒤 몇 장면은 무릎의 각을 고르게 편다(다리가 거의 펴져 있어서 발이 1 cm만 달라져도 무릎이 13도 튄다).
"""
import os, sys
import numpy as np
from scipy.spatial.transform import Rotation, Slerp
from scipy.ndimage import gaussian_filter1d
sys.path.insert(0, os.path.dirname(__file__))
from bvh import BVH, TO_B

SPINE = {"hips": "Hips", "spine": "ToSpine", "chest": "Spine", "upper_chest": "Spine1", "neck": "Neck", "head": "Head"}
FLIP = np.diag([-1.0, 1.0, 1.0])
unit = lambda v: v / np.linalg.norm(v, axis=-1, keepdims=True)
other = lambda n: n.replace("Left", "Right") if n.startswith("Left") else n.replace("Right", "Left")


def smoothstep(x):
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


class Cycle:
    """기록에서 만든 대칭인 한 주기. D: 관절마다 쉬는 자세에서 세계에서 돈 만큼 (N, J, 3, 3), hip: 골반의 자리(다리 길이의 비, 나아가는 몫은 뺌)"""
    def __init__(self, path, N):
        b = self.b = BVH(path); R, P = b.world(); self.N = N; ix = b.idx
        self.leg = np.linalg.norm(b.offset[ix["LeftLeg"]]) + np.linalg.norm(b.offset[ix["LeftFoot"]])
        P = P / self.leg; hip = P[:, ix["Hips"]]; d = hip[-1] - hip[0]; a = np.arctan2(d[0], -d[1])
        Rz = Rotation.from_rotvec([0, 0, -a]).as_matrix(); R = Rz @ R; P = P @ Rz.T; hip = P[:, ix["Hips"]]      # 나아가는 쪽을 앞(-y)으로
        st = {}
        for s, S in (("L", "Left"), ("R", "Right")):
            r = -(P[:, ix[S + "Foot"], 1] - hip[:, 1]); w = int(0.3 / b.dt)
            st[s] = [self.peak(r, f) for f in range(w // 2, len(r) - w // 2) if r[f] == r[max(0, f - w):f + w + 1].max()]
        self.runs = []
        for s, o in (("L", "R"), ("R", "L")):
            for i, j in zip(st[s][:-1], st[s][1:]):
                k = [x for x in st[o] if i < x < j]
                if len(k) == 1: self.runs.append((s, i, k[0], j))
        names = b.names; Q, H, T, V = [], [], [], []
        for s, i, k, j in self.runs:
            ph = np.arange(N) / N; t = np.where(ph < 0.5, i + (k - i) * ph * 2, k + (j - k) * (ph * 2 - 1))
            Rt = np.stack([Slerp(np.arange(len(R)), Rotation.from_matrix(R[:, q]))(t).as_matrix() for q in range(len(names))], 1)
            g = lambda x, tt: np.stack([np.interp(tt, np.arange(len(x)), x[:, c]) for c in range(3)], 1)
            h = g(hip, t); h0, h1 = g(hip, np.array([i, j])); v = (h1 - h0) / ((j - i) * b.dt)
            line = h0[None] + (t - i)[:, None] * b.dt * v[None]; h = np.c_[h[:, :2] - line[:, :2], h[:, 2]]; h[:, :2] -= h[:, :2].mean(0)
            if s == "R":
                Rt = np.stack([FLIP @ Rt[:, names.index(other(n))] @ FLIP for n in names], 1); h = h * np.array([-1.0, 1, 1])
            Q.append(Rt); H.append(h); T.append((j - i) * b.dt); V.append(abs(v[1]))
        Q = np.array(Q); self.D = np.stack([np.stack([Rotation.from_matrix(Q[:, f, q]).mean().as_matrix() for q in range(len(names))]) for f in range(N)])
        self.hip = np.mean(H, 0); self.period = float(np.mean(T)); self.speed = float(np.mean(V))
        self.spread = np.degrees([np.mean([(Rotation.from_matrix(Q[c, :, q]) * Rotation.from_matrix(self.D[:, q]).inv()).magnitude().mean() for c in range(len(Q))]) for q in range(len(names))])

    @staticmethod
    def peak(r, f):
        """가장 큰 프레임의 둘레를 포물선으로 맞춰 프레임 사이의 자리까지 찾는다"""
        a, b, c = r[f - 1], r[f], r[f + 1]; q = a - 2 * b + c
        return f + (0.5 * (a - c) / q if abs(q) > 1e-9 else 0.0)

    def fk(self):
        """평균 낸 회전으로 다시 놓은 관절의 자리 (다리 길이의 비)"""
        b = self.b; P = np.zeros((self.N, len(b.names), 3))
        for j, p in enumerate(b.parent):
            P[:, j] = self.hip if p < 0 else P[:, p] + self.D[:, p] @ (TO_B @ b.offset[j]) / self.leg
        return P

    def dev(self, name):
        """관절의 세계 회전이 주기의 평균에서 벗어난 몫"""
        D = Rotation.from_matrix(self.D[:, self.b.idx[name]]); return D * D.mean().inv()

    def curves(self):
        """왼쪽을 기준으로 한 각의 흐름(도): 발의 숙임(평평하게 디딘 때를 0으로), 가슴에서 잰 위팔의 앞뒤 각, 팔꿈치"""
        ix = self.b.idx; P = self.fk(); f = P[:, ix["LeftToeBase"]] - P[:, ix["LeftFoot"]]
        pitch = np.degrees(np.arctan2(f[:, 2], np.linalg.norm(f[:, :2], axis=1))); ph = np.arange(self.N) / self.N
        flat = np.median(pitch[(ph > 0.12) & (ph < 0.30)]); C = self.D[:, ix["Spine1"]]
        ua = np.einsum("fji,fj->fi", C, P[:, ix["LeftForeArm"]] - P[:, ix["LeftArm"]]); fa = P[:, ix["LeftHand"]] - P[:, ix["LeftForeArm"]]; w = P[:, ix["LeftForeArm"]] - P[:, ix["LeftArm"]]
        return dict(pitch=pitch - flat, arm=np.degrees(np.arctan2(-ua[:, 1], -ua[:, 2])), elbow=np.degrees(np.arccos(np.clip((unit(w) * unit(fa)).sum(1), -1, 1))),
                    knee=np.degrees(np.arccos(np.clip((unit(P[:, ix["LeftLeg"]] - P[:, ix["LeftUpLeg"]]) * unit(P[:, ix["LeftFoot"]] - P[:, ix["LeftLeg"]])).sum(1), -1, 1))))

    def toe_off(self):
        """발가락이 땅에서 떨어지는 때(0~1): 발볼이 땅에 대해 앞으로 움직이기 시작하는 프레임"""
        P = self.fk(); t = P[:, self.b.idx["LeftToeBase"], 1]; dt = self.period / self.N
        v = np.gradient(np.r_[t[-3:], t, t[:3]])[3:-3] / dt - self.speed                 # 땅은 뒤(+y)로 speed만큼 흐른다
        fr = [f for f in range(int(0.5 * self.N), int(0.8 * self.N)) if v[f] < -0.35 * self.speed]
        return fr[0] / self.N

    def strike(self):
        """발뒤꿈치가 땅에 닿는 때(0~1): 발목이 땅의 빠르기의 절반보다 빠르게 뒤로 흐르기 시작하는 때. 발목이 가장 앞에 있는 때(0)에는 발이 아직 떠서 앞으로 간다"""
        a = self.fk()[:, self.b.idx["LeftFoot"], 1]; v = np.diff(np.r_[a[-1:], a, a[:1]]); v = (v[:-1] + v[1:]) / 2 / (self.period / self.N)
        f = next(f for f in range(1, self.N) if v[f] > 0.5 * self.speed); return (f - (v[f] - 0.5 * self.speed) / max(v[f] - v[f - 1], 1e-9)) / self.N


def basis(d, f):
    d = unit(d); f = unit(f - (f * d).sum(-1, keepdims=True) * d)
    return np.stack([d, f, np.cross(d, f)], -1)


def rot(axis, deg):
    """축(세계)을 도는 회전 (프레임마다의 각)"""
    return Rotation.from_rotvec(np.asarray(axis, float)[None] * np.radians(np.atleast_1d(deg))[:, None])


def sole_near(rig, bn, dn, s, height=0.04):
    """발바닥과 그 둘레의 점(쉬는 자세에서 가장 낮은 점에서 height 안)을 발뼈나 발가락뼈의 좌표로"""
    ft, to = rig.idx["foot." + s], rig.idx["toe." + s]
    w = {i: sum(np.where(bn["j"][:, k] == i, bn["w"][:, k], 0) for k in range(4)) for i in (ft, to)}
    V = dn["v"]; near = np.nonzero(w[ft] + w[to] > 0.5)[0]; near = near[V[near, 2] < V[near, 2].min() + height]
    on_toe = w[to][near] > w[ft][near]
    loc = np.stack([(np.linalg.inv(rig.down[to if t else ft]) @ np.r_[V[v], 1.0])[:3] for v, t in zip(near, on_toe)])
    return on_toe, loc


def make(rig, bn, dn, m, path, fps, floor):
    """Cycle을 이 뼈대로 옮긴다. m(설정의 walk): cycles, toe_out(도), knee(디딘 다리의 무릎: [때 0~1, 도]의 목록), knee_min(도, 가장 펴질 때), arm(흔들림의 몫), pelvis(골반 움직임의 몫), stride(보폭의 몫), tempo(걸음의 빠르기의 몫),
    bob(골반이 오르내리는 몫), head(머리가 위가슴을 따라가는 몫), width(두 발목 사이의 옆 거리, m. 없으면 기록의 것), back(발을 뒤로 옮기는 거리, m), clear(든 발의 틈, m)
    반환: 뼈마다 세계 회전(F, n, 3, 3), 엉덩이의 자리(F, 3), 빠르기(m/s)"""
    from move import heel_pitch
    c0 = Cycle(path, 60); N = 2 * int(round(c0.period / m.get("tempo", 1.0) * fps / 2)); stride = m.get("stride", 1.0); c = Cycle(path, N); dt = 1.0 / fps; ix = c.b.idx; cur = c.curves(); half = N / 2
    n = len(rig.names); Rw = np.repeat(rig.down[None, :, :3, :3], N, 0); T = rig.T
    la, lb = np.linalg.norm(rig.off[rig.idx["shin.L"]]), np.linalg.norm(rig.off[rig.idx["foot.L"]]); k = la + lb; speed = c.speed * k * c.period * stride / (N * dt)
    lag = lambda x, q: np.stack([np.interp((np.arange(N) + q) % N, np.arange(N + 1), np.r_[x[:, a], x[:1, a]]) for a in range(x.shape[1])], 1) if x.ndim > 1 else np.interp((np.arange(N) + q) % N, np.arange(N + 1), np.r_[x, x[:1]])
    soft = lambda x, w=1.0: gaussian_filter1d(x, w, axis=0, mode="wrap")
    vec = {g: soft(c.dev(j).as_rotvec()) for g, j in SPINE.items()}
    # 골반과 몸통: 평균은 그림의 자세, 움직임만 기록에서. 허리의 관절 둘은 골반과 위가슴 사이를 고르게 나눈다
    # (기록의 뼈대는 허리 관절 하나가 옆으로 12도씩 꺾였다 되돌아와서, 그대로 옮기면 허리가 S자로 꺾인다)
    hv = vec["hips"] * m.get("pelvis", 1.0); uv = vec["upper_chest"] * m.get("chest", 1.0); hd = m.get("head", 0.35)
    move = {"hips": hv, "spine": hv * 0.67 + uv * 0.33, "chest": hv * 0.33 + uv * 0.67, "upper_chest": uv, "neck": uv * (1 + hd) / 2, "head": uv * hd}
    chest = Rotation.from_rotvec(uv).as_matrix()
    for i, nm in enumerate(rig.names):
        g = nm if nm in move else ("upper_chest" if nm[:-2] in ("shoulder", "upper_arm", "upper_arm_twist", "forearm", "forearm_twist", "hand") else None)
        if g: Rw[:, i] = Rotation.from_rotvec(move[g]).as_matrix() @ rig.down[i][:3, :3]
    # 팔: 그림의 늘어뜨린 자세에서, 가슴의 옆 축으로 흔들고 팔꿈치를 더 굽힌다
    amp = m.get("arm", 1.0); arm = soft(cur["arm"]); arm = (arm - arm.mean()) * amp + m.get("arm_mid", arm.mean()); el = soft(cur["elbow"]); el = (el - el.min()) * m.get("elbow", 1.0)
    if "elbow_swing" in m:                                                     # 기록의 사람은 팔꿈치를 11도만 움직였다. 위팔이 뒤끝에서 앞끝으로 갈 때 덜 굽은 각에서 더 굽은 각으로 가게 한다(쉬는 자세에 더하는 각)
        lo, hi, late, pw = m["elbow_swing"]; n01 = (arm - arm.min()) / np.ptp(arm); el = lo + (hi - lo) * soft(lag(n01, -late), 1.0) ** pw
    for s, q in (("L", 0.0), ("R", half)):
        a, e = lag(arm, q), lag(el, q); X = chest @ np.array([1.0, 0, 0])
        Rs = Rotation.from_rotvec(X * np.radians(-a)[:, None]).as_matrix(); Re = Rotation.from_rotvec(X * np.radians(-e)[:, None]).as_matrix()
        kc = m.get("clavicle", 0.0)                                            # 팔이 앞뒤로 가는 만큼 빗장뼈도 그 몫만큼 앞뒤로 돌아 어깨가 따라간다. 어깨가 가슴에 붙박이면 팔만 떼어 흔드는 것처럼 보인다
        if kc: i = rig.idx["shoulder." + s]; Z = chest @ np.array([0, 0, 1.0]); Rw[:, i] = Rotation.from_rotvec(Z * np.radians((a - a.mean()) * kc * (-1 if s == "L" else 1))[:, None]).as_matrix() @ Rw[:, i]
        for nm in ("upper_arm", "upper_arm_twist"): i = rig.idx[nm + "." + s]; Rw[:, i] = Rs @ Rw[:, i]
        for nm in ("forearm", "forearm_twist", "hand"): i = rig.idx[nm + "." + s]; Rw[:, i] = Re @ Rs @ Rw[:, i]
    # 발: 숙임만 기록에서. 발가락은 발뒤꿈치가 들릴 때 땅에 평평하게 남았다가(toe_bend도까지) 발이 떨어지면 돌아온다
    to_f = c0.toe_off() * N; f_to = int(np.ceil(to_f)); hs = int(round(c0.strike() * N)); pitch = soft(cur["pitch"], 0.6); pitch[int(0.12 * N):int(0.30 * N)] *= 0.0
    pitch = soft(pitch, 0.6); fr = np.arange(N); bend = np.clip(-pitch, 0, m.get("toe_bend", 32.0)) * (1 - smoothstep((fr - to_f) / (0.14 * N)))
    P = c.fk(); src = {"L": P[:, ix["LeftFoot"]] * k, "R": P[:, ix["RightFoot"]] * k}; hip_src = c.hip * k; target = {}
    for s in "LR": src[s][:, 1] = src[s][:, 1].mean() + (src[s][:, 1] - src[s][:, 1].mean()) * stride
    for s, sg, q in (("L", 1, 0.0), ("R", -1, half)):
        ft, to = rig.idx["foot." + s], rig.idx["toe." + s]; t = T[to][:3, 3] - T[ft][:3, 3]; rest = np.degrees(np.arctan2(sg * t[0], -t[1]))
        Rz = rot([0, 0, 1], (m["toe_out"] - rest) * sg).as_matrix()[0]; ax = Rotation.from_rotvec([0, 0, np.radians(m["toe_out"]) * sg]).as_matrix() @ np.array([1.0, 0, 0])
        # 쉬는 자세의 발바닥은 발끝이 1도쯤 들려 있고 좌우가 다르다(왼발 2.2, 오른발 1.4도). 평평하게 디딜 때 발뒤꿈치와 발볼이 함께 닿게 되돌린다
        W1 = np.repeat(rig.down[None], 1, 0)[0].copy(); lv = 0.0
        for _ in range(3):
            Rl = rot(ax, -lv).as_matrix()[0] @ Rz; W1[ft][:3, :3] = Rl @ T[ft][:3, :3]; W1[to][:3, :3] = Rl @ T[to][:3, :3]; W1[to][:3, 3] = W1[ft][:3, 3] + W1[ft][:3, :3] @ rig.off[to]
            lv += heel_pitch(bn, dn, rig, s, W1)
        pa, be = lag(pitch, q) + lv, lag(bend, q)
        Rf = rot(ax, -pa).as_matrix() @ Rz @ T[ft][:3, :3]; Rt = rot(ax, -(pa + be)).as_matrix() @ Rz @ T[to][:3, :3]; Rw[:, ft], Rw[:, to] = Rf, Rt
        # 발목에서 본 발바닥의 점
        on, loc = sole_near(rig, bn, dn, s); tp = Rf @ rig.off[to]
        Qs = np.where(on[None, :, None], np.einsum("fij,nj->fni", Rt, loc) + tp[:, None], np.einsum("fij,nj->fni", Rf, loc))
        low = Qs[:, :, 2].min(1); wt = np.exp(-(Qs[:, :, 2] - low[:, None]) / 0.0015); wt /= wt.sum(1, keepdims=True)
        # 디딤: 닿은 점이 땅과 함께 뒤로 speed만큼 흐르도록 발목을 한 장면씩 옮긴다 (구름, 미끄러짐 없음)
        f0 = int(q) + hs; st = [(f0 + j) % N for j in range(f_to - hs)]; A = np.zeros((len(st), 3))
        for j in range(1, len(st)):
            a, b = st[j - 1], st[j]; w = (wt[a] + wt[b]) / 2; A[j, :2] = A[j - 1, :2] + (w[:, None] * (Qs[a] - Qs[b]))[:, :2].sum(0) + [0, speed * dt]
        A[:, 2] = floor - low[st]; S = src[s][st]; A[:, 1] += (S[:, 1] - A[:, 1]).mean() + m.get("back", 0.0)
        A[:, 0] += (sg * m["width"] / 2 if "width" in m else S[:, 0].mean()) - A[:, 0].mean()
        tg = np.zeros((N, 3)); tg[st] = A; sw = [(f0 + j) % N for j in range(len(st), N)]; L = len(sw) + 1
        # 든 발: 기록의 길에, 두 끝에서 벗어난 만큼을 자리와 빠르기가 이어지게 더한다
        o0, o1 = A[-1] - S[-1], A[0] - S[0]; v0 = (A[-1] - A[-2]) - (S[-1] - S[-2]); v1 = (A[1] - A[0]) - (S[1] - S[0])
        for j, f in enumerate(sw):
            u = (j + 1) / L; h = [2 * u**3 - 3 * u**2 + 1, u**3 - 2 * u**2 + u, -2 * u**3 + 3 * u**2, u**3 - u**2]
            tg[f] = src[s][f] + h[0] * o0 + h[1] * L * v0 * 0.5 + h[2] * o1 + h[3] * L * v1 * 0.5
        gap = tg[:, 2] + low - floor; need = np.zeros(N)
        for j, f in enumerate(sw): need[f] = max(0.0, m["clear"] * np.sin(np.pi * (j + 1) / L) ** 0.5 - gap[f])
        env = np.maximum(gaussian_filter1d(need, 1.5, mode="wrap"), need); env[st] = 0; tg[:, 2] += env; target[s] = tg
        print("  %s발: 디딤 %d프레임, 평평하게 디딜 때 발끝을 내린 각 %.1f도, 발목 높이 %.1f cm, 든 발을 땅에서 더 올린 높이 최대 %.1f mm" % (s, len(st), -lv, np.median(A[:, 2] - floor) * 100, env.max() * 1000))
    # 두 발의 길을 좌우 대칭으로: 메시의 두 발이 조금 달라서(발바닥 4 mm) 그대로 두면 한쪽 무릎만 5도 더 굽는다
    M = np.array([-1.0, 1, 1]); hf = N // 2; sym = (target["L"] + np.roll(target["R"], -hf, 0) * M) / 2; target = {"L": sym, "R": np.roll(sym, hf, 0) * M}
    # 골반: 옆과 앞뒤의 흔들림은 기록에서. 높이는 디딘 다리의 무릎이 사람의 보행 값(knee: 때와 도의 짝)을 따르게 장면마다 정하고, 부드럽게 편다
    h = soft(hip_src.copy(), 0.7); h[:, 0] *= m.get("sway", 1.0); hi = {s: rig.idx["thigh." + s] for s in "LR"}; hp0 = T[rig.idx["hips"]][:3, 3]
    mid = np.mean([(T[hi[s]][:3, 3] - hp0) for s in "LR"], 0); base = h.copy(); base[:, :2] -= mid[:2]; Rh = Rw[:, rig.idx["hips"]]
    joint = {s: np.einsum("fij,j->fi", Rh, rig.off[hi[s]]) for s in "LR"}; kp = np.array(m["knee"], float); reach = lambda deg: np.sqrt(la * la + lb * lb + 2 * la * lb * np.cos(np.radians(deg)))
    ph = fr / N; Z, Wt = np.zeros((2, N)), np.zeros((2, N)); on0, off0 = hs / N, f_to / N; dbl = off0 - 0.5 - on0                        # 두 발이 함께 닿은 동안의 길이
    for q, s in enumerate("LR"):
        x = (ph - 0.5 * q) % 1.0; want = reach(np.interp(x, kp[:, 0], kp[:, 1])); d = target[s] - (base + joint[s]); flat = (d[:, :2] ** 2).sum(1)
        Z[q] = target[s][:, 2] - joint[s][:, 2] + np.sqrt(np.maximum(want**2 - flat, 0)); Wt[q] = smoothstep((x - on0) / dbl) * (1 - smoothstep((x - 0.5 - on0) / dbl)) + 1e-9
    zz = (Z * Wt).sum(0) / Wt.sum(0); zz = (zz + np.roll(zz, hf)) / 2; F = np.fft.rfft(zz); F[m.get("harmonics", 4) + 1:] = 0; zz = np.fft.irfft(F, N)
    zz = zz.mean() + (zz - zz.mean()) * m.get("bob", 1.0); lim = np.inf; stf = {"L": (ph >= on0 - 1e-9) & (ph < off0), "R": np.roll((ph >= on0 - 1e-9) & (ph < off0), hf)}
    for s in "LR":
        d = target[s] - (base + joint[s]); lim = min(lim, (target[s][:, 2] - joint[s][:, 2] + np.sqrt(np.maximum(reach(m.get("knee_min", 3.0))**2 - (d[:, :2] ** 2).sum(1), 0)) - zz)[stf[s]].min())
    base[:, 2] = zz + min(lim, 0.0)
    # 든 발이 디디기 직전에 다리보다 멀리 나가면(기록의 발은 땅에 닿기 두 장면 전에 가장 멀리 간다) 골반을 내리지 않고 발을 덜 뻗는다
    pull = 0.0
    for s in "LR":
        d = target[s] - (base + joint[s]); lim_y = np.sqrt(np.maximum(reach(m.get("knee_swing", 5.0))**2 - d[:, 0] ** 2 - d[:, 2] ** 2, 0)); over = np.maximum(-d[:, 1] - lim_y, 0); over[stf[s]] = 0
        e = np.maximum(gaussian_filter1d(over, 1.0, mode="wrap"), over); e[stf[s]] = 0; target[s] = target[s] + np.c_[np.zeros(N), e, np.zeros(N)]; pull = max(pull, e.max())
    print("  디디기 직전에 발을 덜 뻗은 거리 최대 %.1f cm" % (pull * 100))
    print("  골반의 높이가 오르내리는 폭 %.1f cm, 무릎이 다 펴지지 않게 내린 높이 %.1f mm" % (np.ptp(zz) * 100, -min(lim, 0) * 1000))
    # 다리: 두 마디 IK. 무릎은 발끝과 골반이 향한 쪽의 가운데로 굽는다
    yaw = hv[:, 2] * m.get("knee_follow", 0.5); slip = 0.0
    for s, sg in (("L", 1), ("R", -1)):
        th, sh, ft = rig.idx["thigh." + s], rig.idx["shin." + s], rig.idx["foot." + s]; H = base + joint[s]
        fw = Rotation.from_rotvec(np.c_[np.zeros((N, 2)), yaw + np.radians(m["toe_out"]) * sg]).apply(np.array([0, -1.0, 0]))
        v = target[s] - H; dist = np.minimum(np.linalg.norm(v, axis=1), (la + lb) * 0.99995); u = unit(v)
        # 다리가 거의 펴진 채 디디는 때에는 발이 1 cm만 달라져도 무릎이 13도씩 튄다. 그 둘레의 몇 장면만 무릎의 각을 고르게 편다(발은 몇 mm만 움직인다)
        kn = np.degrees(np.arccos(np.clip((dist**2 - la**2 - lb**2) / (2 * la * lb), -1, 1))); x = (ph - (0.5 if s == "R" else 0) - on0 + 0.5) % 1 - 0.5
        w = smoothstep((x + 0.13) / 0.05) * (1 - smoothstep((x - 0.08) / 0.06)); kn = kn * (1 - w) + gaussian_filter1d(kn, m.get("strike_soft", 1.3), mode="wrap") * w; d2 = reach(kn)
        slip = max(slip, np.abs(d2 - dist).max()); dist = d2
        x = (la**2 - lb**2 + dist**2) / (2 * dist); hgt = np.sqrt(np.maximum(la**2 - x**2, 0)); pole = unit(fw - (fw * u).sum(1, keepdims=True) * u)
        knee = H + x[:, None] * u + hgt[:, None] * pole; ank = H + dist[:, None] * u; f1 = np.array([[0, -1.0, 0]])
        Rw[:, th] = basis(knee - H, pole) @ basis((T[sh][:3, 3] - T[th][:3, 3])[None], f1)[0].T @ T[th][:3, :3]
        Rw[:, sh] = basis(ank - knee, pole) @ basis((T[ft][:3, 3] - T[sh][:3, 3])[None], f1)[0].T @ T[sh][:3, :3]
    print("  디딜 때 무릎을 고르게 하느라 발이 움직인 거리 최대 %.1f mm" % (slip * 1000))
    print("걷기: %s의 %d주기를 겹쳐 대칭으로 만듦(%d프레임, %.2f초), 빠르기 %.2f m/s, 디딤 %.0f%%" % (os.path.basename(path), len(c.runs), N, N * dt, speed, (f_to - hs) / N * 100))
    return Rw, base, speed


def still(rig, m, path, fps):
    """서 있기: 자세는 팔을 내린 그림의 것으로 두고, 기록의 사람이 서 있는 동안의 느린 흔들림만 옮긴다. 숨쉬기와 몸무게를 천천히 옮기는 움직임을 더한다.
    m(설정의 idle): sway(기록), from(초), seconds(고리의 길이), slow(프레임, 이보다 빠른 떨림은 뺀다), amount(기록의 몫), shift(m, 몸무게를 옆으로 옮기는 폭의 절반),
    breath(초, 숨 한 번), chest(도, 숨을 들이쉴 때 위가슴이 펴지는 각), shoulder(도, 어깨가 올라가는 각)
    모두 고리의 길이로 나누어떨어지는 물결이거나 처음과 끝을 겹쳐 이은 것이라, 이음매와 떨림이 없다"""
    b = BVH(path); R, P = b.world(); ix = b.idx; k = sum(np.linalg.norm(rig.off[rig.idx[n + ".L"]]) for n in ("shin", "foot")) / (np.linalg.norm(b.offset[ix["LeftLeg"]]) + np.linalg.norm(b.offset[ix["LeftFoot"]]))
    N = int(round(m["seconds"] * fps)); f0 = int(m["from"] / b.dt); lap = int(1.5 * fps); t = f0 + np.arange(N + lap) / fps / b.dt; amt = m.get("amount", 1.0); w = smoothstep(np.arange(lap) / lap)[:, None]
    def loop(x):                                                               # 끝의 1.5초를 처음과 겹쳐 잇고, 느린 흔들림만 남긴다
        x = np.stack([np.interp(t, np.arange(len(x)), x[:, a]) for a in range(3)], 1); y = x[:N].copy(); y[:lap] = x[:lap] * w + x[N:] * (1 - w)
        y = gaussian_filter1d(y, m["slow"], axis=0, mode="wrap"); return (y - y.mean(0)) * amt
    def dev(j):
        D = Rotation.from_matrix(R[:, ix[j]]); D0 = D[f0:f0 + N].mean(); return loop((D * D0.inv()).as_rotvec())
    d = {g: dev(j) for g, j in (("hips", "Hips"), ("upper_chest", "Spine1"), ("arm.L", "LeftArm"), ("arm.R", "RightArm"), ("fore.L", "LeftForeArm"), ("fore.R", "RightForeArm"))}
    ph = np.arange(N) / N * 2 * np.pi; hp = loop(P[:, ix["Hips"]] * k); side = m["shift"] * (np.sin(ph) + 0.25 * np.sin(2 * ph + 0.9)); hp[:, 0] = hp[:, 0] + side; hp[:, 2] = 0
    n = max(1, int(round(m["seconds"] / m["breath"]))); q = (np.arange(N) / N * n) % 1.0; br = np.where(q < 0.42, smoothstep(q / 0.42), 1 - smoothstep((q - 0.42) / 0.5)); br = gaussian_filter1d(br, 3, mode="wrap"); br -= br.mean()
    x1, y1 = np.array([1.0, 0, 0]), np.array([0, 1.0, 0]); r = np.radians; lean = side / m["shift"] * r(m.get("tilt", 0.5))                     # 몸무게가 실린 쪽의 골반이 조금 올라가고 어깨는 반대로 기운다
    hv = d["hips"] - lean[:, None] * y1; uv = d["upper_chest"] + 0.6 * lean[:, None] * y1 + (br * r(m["chest"]))[:, None] * x1                # x축으로 +면 가슴이 뒤로 펴진다
    mv = {"hips": hv, "spine": hv * 0.67 + uv * 0.33, "chest": hv * 0.33 + uv * 0.67, "upper_chest": uv, "neck": uv * 0.65, "head": uv * 0.3}
    Rw = np.repeat(rig.down[None, :, :3, :3], N, 0)
    for i, nm in enumerate(rig.names):
        g, s = nm[:-2], nm[-1]
        if nm in mv: v = mv[nm]
        elif g == "shoulder": v = uv + (br * r(m["shoulder"]) * (-1 if s == "L" else 1))[:, None] * y1                                       # 어깨가 숨과 함께 조금 오르내린다
        elif g in ("upper_arm", "upper_arm_twist"): v = (d["arm." + s] + uv) / 2
        elif g in ("forearm", "forearm_twist", "hand"): v = (d["fore." + s] + uv) / 2
        else: continue
        Rw[:, i] = Rotation.from_rotvec(v).as_matrix() @ rig.down[i][:3, :3]
    print("서 있기: %s의 %.1f초부터 %.1f초(%d프레임), 골반이 흔들리는 폭 옆 %.0f 앞뒤 %.0f mm, 숨 %d번" % (os.path.basename(path), m["from"], m["seconds"], N, np.ptp(hp[:, 0]) * 1000, np.ptp(hp[:, 1]) * 1000, n))
    return Rw, hp


if __name__ == "__main__":
    c = Cycle(sys.argv[1], 36); print("주기 %d개(왼발 시작 %d), 한 주기 %.2f초, 빠르기 %.2f 다리/초, 발끝이 떨어지는 때 %.2f" % (len(c.runs), sum(r[0] == "L" for r in c.runs), c.period, c.speed, c.toe_off()))
    show = lambda n, x: print("%-14s %6.1f~%6.1f | %s" % (n, x.min(), x.max(), " ".join("%.0f" % v for v in x)))
    for k, v in c.curves().items(): show(k, v)
    for nm, j in SPINE.items():
        rv = np.degrees(c.dev(j).as_rotvec())
        for a, t in ((0, "숙임"), (2, "돌림"), (1, "기울임")): show(nm + " " + t, rv[:, a])
    h = c.hip * 84.3
    for a, t in ((0, "골반 옆 cm"), (1, "골반 앞뒤 cm"), (2, "골반 높이 cm")): show(t, h[:, a])
    print("주기 사이의 흩어짐(도):", {n: round(float(s), 1) for n, s in zip(c.b.names, c.spread)})
