"""move.py: 서 있기(idle)와 걷기(walk)를 CMU 모션 캡처(실제 사람의 기록)에서 게임의 뼈대로 옮긴다.

쓰는 법: python3 pipeline/body/move.py pipeline/body/lady.json <작업 폴더>
읽는 것: <작업 폴더>/bones.npz, down.npz, shape.npz
결과: <작업 폴더>/move.npz (동작마다 뼈의 부모 기준 회전과 엉덩이의 자리, 빠르기), move-*.jpg (확인 그림)

1. 기록의 첫 프레임은 변환한 사람이 넣은 T 자세다. 뼈마다 그 프레임에서 지금까지 세계에서 돈 만큼을 이 뼈대의 T 자세에 더한다.
   두 뼈대의 T 자세가 조금 다르므로(기록의 팔은 수평에서 8도 아래), 먼저 이 뼈대의 뼈 방향을 기록의 첫 프레임의 방향으로 돌려 둔다.
2. 엉덩이의 자리는 다리의 길이의 비로 줄인다. 걷기는 끝과 처음이 가장 비슷한 한 주기를 잘라 제자리 걸음으로 만든다
   (앞으로 가는 몫을 빼고, 걷는 방향을 앞(-y)으로 돌린다). 게임의 코드가 이동을 하고, 빠르기는 json에 적는다.
3. 손가락, 눈꺼풀, 머리카락의 뼈는 팔을 내린 쉬는 자세(down.py)의 모양을 부모 기준으로 지킨다.
4. 디딘 발은 땅에 묶는다(plant): 넓적다리와 정강이를 두 마디의 IK로 풀어 발목을 묶은 자리에 두고, 발은 평평하게 디딘다.
"""
import os, sys
import numpy as np
from scipy.spatial.transform import Rotation, Slerp
from scipy.ndimage import gaussian_filter1d
sys.path.insert(0, os.path.dirname(__file__))
import common as C
from bvh import BVH

MAP = {"hips": "Hips", "spine": "LowerBack", "chest": "Spine", "upper_chest": "Spine1", "neck": "Neck", "head": "Head"}
for s, S in (("L", "Left"), ("R", "Right")):
    MAP.update({"shoulder." + s: S + "Shoulder", "upper_arm." + s: S + "Arm", "upper_arm_twist." + s: S + "Arm", "forearm." + s: S + "ForeArm",
                "forearm_twist." + s: S + "ForeArm", "hand." + s: S + "Hand", "thigh." + s: S + "UpLeg", "shin." + s: S + "Leg",
                "foot." + s: S + "Foot", "toe." + s: S + "ToeBase"})
CHILD = {"Hips": "Spine",            # 뼈의 방향을 재는 자식 관절 (같은 자리에 놓인 관절은 건너뛴다)
          "LowerBack": "Spine", "Spine": "Spine1", "Spine1": "Neck1", "Neck": "Neck1", "Neck1": "Head"}
for S in ("Left", "Right"):
    CHILD.update({S + "Shoulder": S + "Arm", S + "Arm": S + "ForeArm", S + "ForeArm": S + "Hand", S + "Hand": S + "HandIndex1",
                  S + "UpLeg": S + "Leg", S + "Leg": S + "Foot", S + "Foot": S + "ToeBase"})


def rot_between(a, b):
    """a를 b로 돌리는 가장 작은 회전"""
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b); v = np.cross(a, b); c = a @ b
    if np.linalg.norm(v) < 1e-9: return np.eye(3)
    return Rotation.from_rotvec(v / np.linalg.norm(v) * np.arctan2(np.linalg.norm(v), c)).as_matrix()


class Rig:
    def __init__(self, bn, dn):
        self.names = [str(x) for x in bn["names"]]; self.parent = bn["parent"]; self.T = bn["rest"]; self.down = dn["rest"]
        self.idx = {n: i for i, n in enumerate(self.names)}; n = len(self.names)
        self.off = np.zeros((n, 3))                                            # 부모 기준의 머리 자리 (T 자세의 부모 축)
        for i, p in enumerate(self.parent):
            if p >= 0: self.off[i] = self.down[p][:3, :3].T @ (self.down[i][:3, 3] - self.down[p][:3, 3])      # 묶은 자세(팔을 내린 몸)에서 잰다: down.py가 위팔 관절을 옮긴다
        self.keep_local = {}                                                   # 손가락, 눈꺼풀, 머리카락: 쉬는 자세의 부모 기준 회전
        for i, nm in enumerate(self.names):
            if nm not in MAP and self.parent[i] >= 0:
                p = self.parent[i]; self.keep_local[i] = self.down[p][:3, :3].T @ self.down[i][:3, :3]

    def fk(self, Rw, hips_pos):
        """뼈마다 세계 회전(F, n, 3, 3)과 엉덩이의 자리(F, 3)에서 세계 행렬(F, n, 4, 4). 짝이 없는 뼈는 부모 기준 회전을 지킨다"""
        F, n = len(hips_pos), len(self.names); W = np.zeros((F, n, 4, 4)); W[:, :, 3, 3] = 1
        for i, p in enumerate(self.parent):
            if p < 0: W[:, i, :3, :3] = self.T[i][:3, :3]; W[:, i, :3, 3] = self.T[i][:3, 3]; continue
            R = Rw[:, i] if i not in self.keep_local else W[:, p, :3, :3] @ self.keep_local[i]
            W[:, i, :3, :3] = R
            W[:, i, :3, 3] = hips_pos if self.names[i] == "hips" else W[:, p, :3, 3] + np.einsum("fij,j->fi", W[:, p, :3, :3], self.off[i])
        return W

    def local(self, W):
        """세계 행렬에서 부모 기준 회전(사원수 xyzw)과 자리"""
        F, n = W.shape[:2]; Q = np.zeros((F, n, 4)); Pl = np.zeros((F, n, 3))
        for i, p in enumerate(self.parent):
            M = W[:, i] if p < 0 else np.linalg.inv(W[:, p]) @ W[:, i]
            Q[:, i] = Rotation.from_matrix(M[:, :3, :3]).as_quat(); Pl[:, i] = M[:, :3, 3]
        return Q, Pl


def retarget(rig, b, frames, scale, floor):
    """기록의 프레임들을 이 뼈대의 세계 회전과 엉덩이의 자리로 옮긴다"""
    R, P = b.world(np.r_[0, frames]); R0, P0 = R[0], P[0]; R, P = R[1:], P[1:]
    F, n = len(frames), len(rig.names); Rw = np.repeat(np.eye(3)[None, None], F, 0).repeat(n, 1)
    As = {}
    for nm, j in MAP.items():
        i = rig.idx[nm]; jj = b.idx[j]
        d_game = rig.T[i][:3, 1]                                                 # 뼈의 방향: 게임의 뼈는 y축이 길이 방향이다
        if j in CHILD: A = rot_between(d_game, P0[b.idx[CHILD[j]]] - P0[jj])
        else: A = rot_between(d_game, b.end_dir(R0[None], jj)[0])               # 머리와 발가락은 끝 관절(End Site)로 방향을 잰다
        As[nm] = A
        Rw[:, i] = np.einsum("fij,jk,kl,lm->fim", R[:, jj], R0[jj].T, A, rig.T[i][:3, :3])
    hip = P[:, b.idx["Hips"]]; foot_floor = np.percentile(np.minimum(P[:, b.idx["LeftToeBase"], 2], P[:, b.idx["RightToeBase"], 2]), 5)
    hips_pos = np.c_[hip[:, :2] * scale, (hip[:, 2] - foot_floor) * scale + floor]
    return Rw, hips_pos


def leg_scale(rig, b):
    R, P = b.world([0]); P = P[0]
    L_b = np.linalg.norm(P[b.idx["LeftLeg"]] - P[b.idx["LeftUpLeg"]]) + np.linalg.norm(P[b.idx["LeftFoot"]] - P[b.idx["LeftLeg"]])
    t = lambda nm: rig.T[rig.idx[nm]][:3, 3]
    L_g = np.linalg.norm(t("shin.L") - t("thigh.L")) + np.linalg.norm(t("foot.L") - t("shin.L"))
    return L_g / L_b


def resample(Rw, hips_pos, src_dt, fps):
    """120 fps의 기록을 fps로 (회전은 구면 보간)"""
    F = len(hips_pos); t0 = np.arange(F) * src_dt; t1 = np.arange(0, t0[-1] + 1e-9, 1.0 / fps)
    out = np.zeros((len(t1),) + Rw.shape[1:])
    for i in range(Rw.shape[1]):
        out[:, i] = Slerp(t0, Rotation.from_matrix(Rw[:, i]))(t1).as_matrix()
    hp = np.stack([np.interp(t1, t0, hips_pos[:, c]) for c in range(3)], 1)
    return out, hp


def smooth_rot(Rw, sigma, mode="nearest"):
    """회전을 프레임 축으로 가우스 필터 (사원수의 부호를 맞춘 뒤). mode="wrap"이면 끝과 처음이 이어진 고리로 본다"""
    F, n = Rw.shape[:2]; out = Rw.copy()
    for i in range(n):
        q = Rotation.from_matrix(Rw[:, i]).as_quat()
        for f in range(1, F):
            if q[f] @ q[f - 1] < 0: q[f] = -q[f]
        q = gaussian_filter1d(q, sigma, axis=0, mode=mode); q /= np.linalg.norm(q, axis=1, keepdims=True)
        out[:, i] = Rotation.from_quat(q).as_matrix()
    return out


def best_cycle(Rw, hips_pos, fps, lo, hi):
    """끝과 처음의 자세와 빠르기가 가장 비슷한 한 주기 [i, j)"""
    F = len(hips_pos); q = Rw.reshape(F, -1); v = np.gradient(q, axis=0); best = (1e9, 0, 0)
    for i in range(F):
        for L in range(int(lo * fps), int(hi * fps) + 1):
            j = i + L
            if j >= F: break
            c = np.linalg.norm(q[i] - q[j]) + 2.0 * np.linalg.norm(v[i] - v[j])
            if c < best[0]: best = (c, i, j)
    return best[1], best[2]


def close_loop(Rw, hp, N):
    """처음과 끝이 이어지게 한다. 끝 다음 장면(N)과 처음(0)의 차이를 장면 t마다 t/N만큼 나눠 더해서 N번째가 처음과 같아지게 한다.
    회전은 뼈마다 세계 회전의 차이를 회전 벡터로 나누고, 엉덩이의 자리는 그대로 나눈다.
    서 있기는 모션 캡처의 한 구간을 잘라 써서, 고리로 돌릴 때 끝에서 처음으로 손이 16 mm, 가슴에서 잰 발이 76 mm 튀었다(12-27)"""
    t = np.arange(N) / N; out = Rw[:N].copy(); worst = 0.0
    for i in range(Rw.shape[1]):
        rv = Rotation.from_matrix(Rw[0, i] @ Rw[N, i].T).as_rotvec(); worst = max(worst, np.degrees(np.linalg.norm(rv)))
        out[:, i] = Rotation.from_rotvec(t[:, None] * rv[None]).as_matrix() @ Rw[:N, i]
    return out, hp[:N] + t[:, None] * (hp[0] - hp[N])[None], worst, float(np.linalg.norm(hp[0] - hp[N]))


def center_head(rig, Rw, share):
    """머리가 향한 쪽의 평균을 쉬는 자세(앞)로 되돌린다. 되돌리는 회전을 목과 머리에 share : 1 - share로 나눈다.
    모션 캡처의 사람은 고개를 들거나 옆으로 돌린 채 서 있곤 해서, 그대로 옮기면 하늘이나 옆을 본다"""
    h, n = rig.idx["head"], rig.idx["neck"]
    D = Rotation.from_matrix(Rw[:, h] @ rig.T[h][:3, :3].T)                    # 머리가 쉬는 자세에서 세계에서 돈 만큼
    C = D.mean().inv(); Cn = Rotation.from_rotvec(C.as_rotvec() * share)
    Rw[:, h] = C.as_matrix()[None] @ Rw[:, h]; Rw[:, n] = Cn.as_matrix()[None] @ Rw[:, n]
    return np.degrees(np.linalg.norm(C.as_rotvec()))


def still_head(rig, Rw):
    """목과 머리를 그림의 자세 그대로 위가슴에 붙인다: 부모 기준의 회전을 팔을 내린 쉬는 자세(그림)의 것으로 둔다.
    모션 캡처의 사람은 목을 오른쪽으로 9도 기울이고 고개를 돌린 채 서 있었다. 평균만 되돌려도 머리가 1.7 cm 옆으로 밀리고 고개가 돌아가서
    (사용자: "왜 모션캡처가 내 모델에 영향을 미치는건데? 고개도 회전되어서 비틀어지고"), 서 있기에서는 머리가 몸통의 작은 흔들림만 따라간다 (12-27)"""
    for nm in ("neck", "head"):
        i = rig.idx[nm]; p = rig.parent[i]; Rw[:, i] = Rw[:, p] @ (rig.down[p][:3, :3].T @ rig.down[i][:3, :3])[None]


def steady_bones(rig, Rw, names, rng):
    """뼈마다 세계 회전이 평균에서 벗어나는 폭을 축마다 rng(도, [숙임, 돌림, 기울임]) 안으로 줄인다. 평균(그림의 자세)은 그대로 둔다.
    서 있기의 모션 캡처 사람은 몸통을 ±2.4도 비틀어서, 목과 머리를 위가슴에 붙여도 고개가 돌아 보였다 (12-27). 반환: 뼈마다 돌림의 폭(전, 후)"""
    out = []
    for nm in names:
        i = rig.idx[nm]; D = Rotation.from_matrix(Rw[:, i] @ rig.down[i][:3, :3].T); M = D.mean(); rv = (D * M.inv()).as_rotvec()
        b = float(np.degrees(np.ptp(rv[:, 2])))
        for a, r in zip([0, 2, 1], rng):
            p = np.degrees(np.ptp(rv[:, a]))
            if p > r: rv[:, a] = (rv[:, a] - rv[:, a].mean()) * (r / p) + rv[:, a].mean()
        Rw[:, i] = (Rotation.from_rotvec(rv) * M).as_matrix() @ rig.down[i][:3, :3]; out.append((nm, b, float(np.degrees(np.ptp(rv[:, 2])))))
    return out


def steady_head(rig, Rw, rng):
    """머리의 세계 회전이 평균에서 벗어나는 폭을 축마다 rng(도, [숙임, 돌림, 기울임]) 안으로 줄인다. 목은 그대로 흔들리고 머리만 제자리를 지킨다.
    모션 캡처의 사람은 서서 두리번거려서(숙임 9.6, 돌림 17.8, 기울임 13.1도), 찍을 때마다 얼굴의 각도가 달라졌다. 반환: 줄이기 전과 뒤의 폭"""
    h = rig.idx["head"]; D = Rotation.from_matrix(Rw[:, h] @ rig.T[h][:3, :3].T); M = D.mean()
    rv = (D * M.inv()).as_rotvec()                                            # 세계 축: x 옆(숙임), y 앞뒤(기울임), z 위(돌림)
    axes = [0, 2, 1]; before = [float(np.degrees(np.ptp(rv[:, a]))) for a in axes]
    for a, r in zip(axes, rng):
        p = np.degrees(np.ptp(rv[:, a]))
        if p > r: rv[:, a] = (rv[:, a] - rv[:, a].mean()) * (r / p) + rv[:, a].mean()
    Rw[:, h] = (Rotation.from_rotvec(rv) * M).as_matrix() @ rig.T[h][:3, :3]
    return before, [float(np.degrees(np.ptp(rv[:, a]))) for a in axes]


def set_world(rig, Rw, i, Rnew):
    """뼈 i의 세계 회전을 Rnew (F, 3, 3)로 바꾸고, 그 아래의 뼈(손가락까지)는 부모 기준의 회전을 그대로 지켜 따라오게 한다"""
    old = Rw.copy(); Rw[:, i] = Rnew; below = {i}
    for j in range(i + 1, len(rig.names)):
        p = rig.parent[j]
        if p in below: below.add(j); Rw[:, j] = Rw[:, p] @ np.swapaxes(old[:, p], 1, 2) @ old[:, j]


def arm_swing(rig, Rw, hp, A):
    """걷기의 팔 흔들기를 반대쪽 다리의 움직임에서 만든다. 위팔은 그림의 자세(어깨에 붙은 채 아래로 늘어뜨림)에서 가슴의 옆 축으로 돌리고,
    팔꿈치는 팔이 앞으로 갈수록 더 굽힌다. 아래팔, 손목, 손은 그림의 자세대로 따라온다.
    모션 캡처(35_01)의 사람은 팔을 11도만 흔들고 왼팔이 늘 몸 뒤에 있었다(-13~-1도). 평균만 그림의 자세로 옮기면 흔드는 축이 같이 돌아서
    팔이 옆으로 흔들렸다(12-27). A: amp(도, 앞뒤 폭의 절반), offset(도, 흔들림의 가운데. +면 앞), lag(프레임, 다리보다 늦는 만큼), elbow(도, 팔이 가장 뒤일 때와 가장 앞일 때 더하는 굽힘)"""
    W = rig.fk(Rw, hp); out = {}
    for s, o in (("L", "R"), ("R", "L")):
        v = W[:, rig.idx["shin." + o], :3, 3] - W[:, rig.idx["thigh." + o], :3, 3]
        a = np.degrees(np.arctan2(-v[:, 1], -v[:, 2]))                           # 반대쪽 넓적다리가 앞으로 기운 각
        n = np.roll((a - (a.max() + a.min()) / 2) / ((a.max() - a.min()) / 2), int(A.get("lag", 0)))
        th = A.get("offset", 0.0) + A["amp"] * n; e = A["elbow"][0] + (A["elbow"][1] - A["elbow"][0]) * (n + 1) / 2
        ch, sh, ua, fa = rig.idx["upper_chest"], rig.idx["shoulder." + s], rig.idx["upper_arm." + s], rig.idx["forearm." + s]
        ax = (Rw[:, ch] @ rig.down[ch][:3, :3].T) @ np.array([1.0, 0, 0])            # 가슴의 옆 축 (앞으로 흔들면 이 축으로 -각)
        Rs = Rotation.from_rotvec(ax * np.radians(-th)[:, None]).as_matrix()
        set_world(rig, Rw, ua, Rs @ Rw[:, sh] @ (rig.down[sh][:3, :3].T @ rig.down[ua][:3, :3]))
        for nm in ("upper_arm_twist", "forearm", "forearm_twist", "hand"):
            i = rig.idx[nm + "." + s]; p = rig.parent[i]; set_world(rig, Rw, i, Rw[:, p] @ (rig.down[p][:3, :3].T @ rig.down[i][:3, :3]))
        ax = (Rw[:, ua] @ rig.down[ua][:3, :3].T) @ np.array([1.0, 0, 0])            # 위팔의 옆 축
        set_world(rig, Rw, fa, Rotation.from_rotvec(ax * np.radians(-e)[:, None]).as_matrix() @ Rw[:, fa])
        out[s] = (float(th.min()), float(th.max()))
    return out


def center_to_pose(rig, Rw, names):
    """뼈마다 세계 회전의 평균을 팔을 내린 쉬는 자세(그림의 자세)로 옮긴다. 움직임(평균에서 벗어난 몫)은 모션 캡처의 것을 지킨다"""
    out = []
    for nm in names:
        i = rig.idx[nm]; E = Rotation.from_matrix(Rw[:, i] @ rig.down[i][:3, :3].T); C = E.mean().inv()
        Rw[:, i] = C.as_matrix()[None] @ Rw[:, i]; out.append(np.degrees(np.linalg.norm(C.as_rotvec())))
    return out


def center_local(rig, Rw, names):
    """뼈마다 부모 기준 회전의 평균을 쉬는 자세(그림의 자세)의 것으로 옮긴다. 등뼈의 굽은 모양을 그림처럼 하고, 흔들림은 모션 캡처를 따른다.
    모션 캡처의 사람은 허리를 젖히고 서 있어서, 그대로 옮기면 배가 앞으로 나와 보였다"""
    old = Rw.copy(); out = []
    for nm in names:
        i = rig.idx[nm]; p = rig.parent[i]; Lt = rig.down[p][:3, :3].T @ rig.down[i][:3, :3]
        D = Rotation.from_matrix(Lt.T @ np.swapaxes(old[:, p], 1, 2) @ old[:, i]); M = D.mean()
        Rw[:, i] = Rw[:, p] @ Lt @ (M.inv() * D).as_matrix(); out.append(np.degrees(np.linalg.norm(M.as_rotvec())))
    return out


def legs(rig):
    return {s: [rig.idx[k + "." + s] for k in ("thigh", "shin", "foot", "toe")] for s in "LR"}


def twist_legs(rig, Rw, hp, deg):
    """다리를 엉덩관절에서 발목으로 가는 축으로 통째로 돌린다(엉덩관절의 안쪽, 바깥쪽 돌림). 발목의 자리는 그대로이고 무릎과 발끝이 돈다.
    deg[s] > 0이면 발끝이 안으로 돈다. 넓적다리의 축으로 돌리면 무릎이 굽은 프레임에서 발목이 안으로 옮겨져 보폭의 너비가 좁아졌다"""
    W = rig.fk(Rw, hp)
    for s, sg in (("L", 1), ("R", -1)):
        th, sh, ft, to = legs(rig)[s]; a = W[:, ft, :3, 3] - W[:, th, :3, 3]; a = a / np.linalg.norm(a, axis=1, keepdims=True)
        Rq = Rotation.from_rotvec(a * np.radians(np.asarray(deg[s], float)).reshape(-1, 1) * sg).as_matrix()   # deg[s]는 한 값이거나 프레임마다의 값
        for i in (th, sh, ft, to): Rw[:, i] = Rq @ Rw[:, i]


def ik_legs(rig, Rw, hp, target):
    """발목(발의 머리)을 target[s] (F, 3)에 두게 넓적다리와 정강이를 돌린다(두 마디의 IK). 무릎은 지금 굽은 쪽으로 굽힌다"""
    for s in "LR":
        W = rig.fk(Rw, hp); th, sh, ft, to = legs(rig)[s]
        hip, knee, ank = W[:, th, :3, 3], W[:, sh, :3, 3], W[:, ft, :3, 3]
        a = np.linalg.norm(rig.off[sh]); b = np.linalg.norm(rig.off[ft])
        for f in range(len(hp)):
            v = target[s][f] - hip[f]; d = min(np.linalg.norm(v), (a + b) * 0.99995); u = v / np.linalg.norm(v)
            x = (a * a - b * b + d * d) / (2 * d); hgt = np.sqrt(max(a * a - x * x, 0.0))
            pole = knee[f] - hip[f]; pole = pole - (pole @ u) * u
            pole = pole / np.linalg.norm(pole) if np.linalg.norm(pole) > 1e-6 else np.array([0, -1.0, 0])
            k2 = hip[f] + x * u + hgt * pole; t2 = hip[f] + d * u
            R1 = rot_between(knee[f] - hip[f], k2 - hip[f]); R2 = rot_between(ank[f] - knee[f], t2 - k2)
            Rw[f, th] = R1 @ Rw[f, th]; Rw[f, sh] = R2 @ Rw[f, sh]


def straight_knees(rig, Rw, hp, target, out_deg):
    """서 있기의 두 마디 IK: 발목을 target[s]에 두고, 무릎은 발끝보다 out_deg도 안쪽을 보는 쪽으로만 굽힌다.
    넓적다리와 정강이의 세계 회전을 쉬는 자세(T 자세)의 방향과 앞(-y)에서 다시 세우므로 무릎이 옆으로 굽거나 비틀리지 않는다. 발의 회전은 그대로다.
    모션 캡처의 무릎 자리를 기둥으로 쓰는 ik_legs로 풀었을 때는 무릎이 발끝보다 31~54도 바깥으로 굽어서(무릎이 엉덩관절-발목 선에서 바깥으로 18~22 mm),
    무릎에 비해 발이 안으로 돌아 안짱다리로 보였다(사용자, 12-27)."""
    def basis(d, f):
        d = d / np.linalg.norm(d, axis=-1, keepdims=True); f = f - (f * d).sum(-1, keepdims=True) * d; f = f / np.linalg.norm(f, axis=-1, keepdims=True)
        return np.stack([d, f, np.cross(d, f)], -1)                                                  # 열이 축인 (…, 3, 3)
    W = rig.fk(Rw, hp)
    for s, sg in (("L", 1), ("R", -1)):
        th, sh, ft, to = legs(rig)[s]; T = rig.T
        hip = W[:, th, :3, 3]; a = np.linalg.norm(rig.off[sh]); b = np.linalg.norm(rig.off[ft])
        fw = W[:, to, :3, 3] - W[:, ft, :3, 3]; fw[:, 2] = 0
        fw = Rotation.from_rotvec([0, 0, -np.radians(out_deg) * sg]).apply(fw)                     # 무릎이 볼 쪽
        v = target[s] - hip; dist = np.minimum(np.linalg.norm(v, axis=1), (a + b) * 0.99995); u = v / np.linalg.norm(v, axis=1, keepdims=True)
        x = (a * a - b * b + dist * dist) / (2 * dist); hgt = np.sqrt(np.maximum(a * a - x * x, 0.0))
        pole = fw - (fw * u).sum(1, keepdims=True) * u; pole /= np.linalg.norm(pole, axis=1, keepdims=True)
        knee = hip + x[:, None] * u + hgt[:, None] * pole; ank = hip + dist[:, None] * u
        f0 = np.array([0, -1.0, 0])
        B0 = basis((T[sh][:3, 3] - T[th][:3, 3])[None], f0[None])[0]; B1 = basis(knee - hip, pole)
        Rw[:, th] = B1 @ B0.T @ T[th][:3, :3]
        B0 = basis((T[ft][:3, 3] - T[sh][:3, 3])[None], f0[None])[0]; B1 = basis(ank - knee, pole)
        Rw[:, sh] = B1 @ B0.T @ T[sh][:3, :3]


def toe_out(rig, W, s):
    sg = 1 if s == "L" else -1; t = W[:, rig.idx["toe." + s], :3, 3] - W[:, rig.idx["foot." + s], :3, 3]
    return np.degrees(np.arctan2(sg * t[:, 0], -t[:, 1])), np.abs(t[:, 2]) / np.linalg.norm(t, axis=1)


def heel_pitch(bn, dn, rig, s, Wf):
    """움직인 발(한 장면의 세계 행렬 Wf)에서 발뒤꿈치가 발끝보다 높은 만큼의 각(도, 음수면 발끝이 높다). 앞뒤 3 cm 안에서 가장 낮은 점끼리 견준다.
    고치기 전 서 있기에서는 -2.0도로, 발뒤꿈치만 닿고 발끝이 7 mm 떠 있었다"""
    w = sum(np.where(np.isin(bn["j"][:, k], [rig.idx["foot." + s], rig.idx["toe." + s]]), bn["w"][:, k], 0) for k in range(bn["j"].shape[1]))
    V = skin(dn["v"], bn, rig.down, Wf)[w > 0.5]; fwd = -V[:, 1]; lo, hi = fwd.min(), fwd.max()
    zh = V[fwd < lo + 0.03, 2].min(); zt = V[fwd > hi - 0.03, 2].min()
    return float(np.degrees(np.arctan2(zh - zt, hi - lo - 0.03)))


def flat_feet(rig, Rw, out_deg, pitch=None):
    """발과 발가락을 쉬는 자세(바닥에 평평하게 선 자세)로 두고, 발끝을 바깥으로 out_deg만큼 돌린다.
    pitch[s](heel_pitch)만큼 발목에서 발을 되돌려 발뒤꿈치와 발끝이 함께 바닥에 닿게 한다"""
    for s, sg in (("L", 1), ("R", -1)):
        th, sh, ft, to = legs(rig)[s]; t = rig.T[to][:3, 3] - rig.T[ft][:3, 3]
        rest = np.degrees(np.arctan2(sg * t[0], -t[1])); Rz = Rotation.from_rotvec([0, 0, np.radians(out_deg - rest) * sg]).as_matrix()
        Rx = Rotation.from_rotvec([-np.radians(pitch[s]) if pitch else 0.0, 0, 0]).as_matrix()
        Rw[:, ft] = Rx @ Rz @ rig.T[ft][:3, :3]; Rw[:, to] = Rx @ Rz @ rig.T[to][:3, :3]


def sole_points(rig, bn, dn, floor, s, height=0.015):
    """발바닥의 점(쉬는 자세에서 가장 낮은 점에서 height 안)을 발과 발가락뼈의 좌표로: (뼈의 번호, 뼈의 좌표에서의 자리)"""
    w = {}
    for nm in ("foot." + s, "toe." + s):
        i = rig.idx[nm]; w[i] = sum(np.where(bn["j"][:, k] == i, bn["w"][:, k], 0) for k in range(4))
    V = dn["v"]; feet = np.nonzero(sum(w.values()) > 0.5)[0]; sole = feet[V[feet, 2] < V[feet, 2].min() + height]
    bone = np.where(w[rig.idx["toe." + s]][sole] > w[rig.idx["foot." + s]][sole], rig.idx["toe." + s], rig.idx["foot." + s])
    loc = np.stack([np.linalg.inv(rig.down[b]) @ np.r_[V[v], 1.0] for v, b in zip(sole, bone)])[:, :3]
    return bone, loc


def lowest(W, sole):
    bone, loc = sole; Wb = W[:, bone]; P = np.einsum("fnij,nj->fni", Wb[:, :, :3, :3], loc) + Wb[:, :, :3, 3]
    return P[:, :, 2].min(1)


def plant(rig, Rw, hp, speed, fps, floor, soles, m):
    """걷기에서 디딘 발을 땅에 묶는다. 제자리 걸음이라 땅은 뒤(+y)로 speed만큼 흐른다. 디딘 동안 발목은 땅에 붙은 한 점을 따라가고,
    발바닥의 가장 낮은 점이 바닥에 닿게 한다. 디딤의 앞뒤 m['blend']프레임에서 고친 몫을 서서히 줄인다. 다리가 닿지 않으면 엉덩이를 내린다"""
    F = len(hp); W = rig.fk(Rw, hp); t = np.arange(2 * F) / fps; target = {}; info = []
    for s in "LR":
        ft = rig.idx["foot." + s]; ank = W[:, ft, :3, 3]; lz = lowest(W, soles[s])
        y = np.r_[ank[-2:, 1], ank[:, 1], ank[:2, 1]]                              # 고리를 넘어 이은 앞뒤 자리 (제자리 걸음이라 끝과 처음이 이어진다)
        gv = np.abs(np.gradient(y, 1 / fps)[2:-2] - speed)                         # 땅에 대한 발목의 앞뒤 빠르기
        c = (lz < lz.min() + m["contact"]) & (gv < m["contact_speed"])           # 디딤: 발바닥이 낮고, 땅에 대해 거의 멈춘 프레임
        for f in range(F):                                                        # 2프레임 이하의 틈은 메운다
            if not c[f] and any(c[(f - k) % F] for k in (1, 2)) and any(c[(f + k) % F] for k in (1, 2)): c[f] = True
        c2 = np.r_[c, c]; start = [f for f in range(1, 2 * F) if c2[f] and not c2[f - 1] and f - 1 < F]
        off = np.zeros((F, 3)); wsum = np.zeros(F)
        for f0 in start:
            f1 = f0
            while f1 + 1 < 2 * F and c2[f1 + 1] and f1 + 1 - f0 < F: f1 += 1
            fr = np.arange(f0, f1 + 1); a = ank[fr % F]
            g = a[:, 1] - speed * t[fr]; anchor = np.array([np.median(a[:, 0]), np.median(g)])
            tgt = np.c_[np.full(len(fr), anchor[0]), anchor[1] + speed * t[fr], a[:, 2] + floor - lz[fr % F]]
            o = tgt - a
            for k in range(-m["blend"], len(fr) + m["blend"]):                  # 디딤 안은 1, 앞뒤로 서서히 0
                if 0 <= k < len(fr): wk, ok = 1.0, o[k]
                else:
                    d = -k if k < 0 else k - len(fr) + 1; x = 1 - d / (m["blend"] + 1); wk = x * x * (3 - 2 * x); ok = o[0] if k < 0 else o[-1]
                f = (f0 + k) % F
                if wk > wsum[f]: off[f] = ok * wk; wsum[f] = wk
            info.append("%s %d~%d프레임" % (s, f0 % F, f1 % F))
        tg = ank + off
        tg[:, 2] = np.maximum(tg[:, 2], ank[:, 2] + floor + m["clear"] - lz)    # 떠 있는 발은 바닥에서 clear(m) 위로
        tg[c, 2] = ank[c, 2] + off[c, 2]
        target[s] = tg
    a = np.linalg.norm(rig.off[rig.idx["shin.L"]]); b = np.linalg.norm(rig.off[rig.idx["foot.L"]]); reach = (a + b) * m["reach"]
    need = np.zeros(F)
    for s in "LR":
        d = target[s] - W[:, rig.idx["thigh." + s], :3, 3]; L = np.linalg.norm(d, axis=1)
        need = np.maximum(need, L - reach)                                        # 닿으려면 엉덩이를 내려야 하는 높이 (대략)
    need = np.maximum(need, 0); drop = np.maximum(gaussian_filter1d(need, 2, mode="wrap"), need); hp = hp.copy(); hp[:, 2] -= drop
    ik_legs(rig, Rw, hp, target)
    print("  디딤: " + ", ".join(info) + ", 엉덩이를 가장 많이 내린 높이 %.1f cm" % (drop.max() * 100))
    return Rw, hp


def clear_arms(rig, Rw, hp, bn, dn, tt, arm_pts, margin, iters=3, even=False):
    """프레임마다 아래팔과 손이 몸통이나 다리에 들어간 깊이를 재서, 그만큼 팔을 어깨에서 바깥으로 벌린다(앞에서 본 축). 벌리는 각은 프레임 사이에서 고른다.
    even: 서 있을 때에는 두 팔을 같은 각으로 내내 벌린다(한쪽만 벌리면 좌우가 달라진다)"""
    import down as DN
    F = len(hp); total = {s: np.zeros(F) for s in "LR"}
    for it in range(iters):
        W = rig.fk(Rw, hp); worst = 0.0; add = {s: np.zeros(F) for s in "LR"}
        for f in range(F):
            V = skin(dn["v"], bn, dn["rest"], W[f])
            for s in "LR":
                ins = DN.inside_points(V, tt, arm_pts[s], 0.01)
                if not ins: continue
                v, d = max(ins, key=lambda x: x[1]); L = np.linalg.norm(V[v] - W[f, rig.idx["upper_arm." + s], :3, 3])
                add[s][f] = np.arcsin(min(1.0, (d + margin) / L)); worst = max(worst, d)
        if worst == 0: break
        if even: add = {s: np.full(F, max(add["L"].max(), add["R"].max())) for s in "LR"}
        for s, sg in (("L", 1), ("R", -1)):
            a = np.maximum(gaussian_filter1d(add[s], 1.5, mode="wrap"), add[s]); total[s] += a
            Ra = Rotation.from_rotvec(np.c_[np.zeros(F), -sg * a, np.zeros(F)]).as_matrix()
            for k in ("upper_arm", "upper_arm_twist", "forearm", "forearm_twist", "hand"):
                i = rig.idx[k + "." + s]; Rw[:, i] = Ra @ Rw[:, i]
        print("    팔 벌리기 %d번째: 가장 깊이 들어간 곳 %.1f mm" % (it + 1, worst * 1000))
    return {s: np.degrees(total[s].max()) for s in "LR"}


def stand(rig, Rw, hp, m, pitch=None):
    """서 있기: 발은 그림의 자리(쉬는 자세)에 평평하게 디디고, 엉덩이의 흔들림은 모션 캡처를 따른다.
    엉덩이의 평균 자리는 그림의 자세(엉덩관절이 발목 위)로 두고, 높이는 가장 곧은 다리의 무릎이 m['knee']도가 되게 내린다"""
    hips = rig.idx["hips"]; F = len(hp); flat_feet(rig, Rw, m["toe_out"], pitch)
    hp = hp - hp.mean(0) + rig.T[hips][:3, 3]
    target = {s: np.repeat(rig.T[legs(rig)[s][2]][:3, 3][None], F, 0) for s in "LR"}
    a = np.linalg.norm(rig.off[rig.idx["shin.L"]]); b = np.linalg.norm(rig.off[rig.idx["foot.L"]])
    d_max = np.sqrt(a * a + b * b + 2 * a * b * np.cos(np.radians(m["knee"])))  # 무릎이 m['knee']도 굽었을 때 엉덩관절에서 발목까지
    for _ in range(3):
        W = rig.fk(Rw, hp); dist = np.stack([np.linalg.norm(W[:, legs(rig)[s][0], :3, 3] - target[s], axis=1) for s in "LR"])
        if m.get("lock_knee"):
            # 장면마다 더 곧은 다리의 무릎이 m['knee']도가 되게 엉덩이의 높이를 정한다. 한 번에 내리면 골반이 옆으로 기울고 오르내리는 장면마다
            # 무릎이 3~12도로 굽어서(평균 8~10도) 넓적다리가 앞으로 4~5도 기울고, 옆에서 다리가 구부러져 보였다(사용자, 12-27)
            far = gaussian_filter1d(dist.max(0), m["lock_knee"], mode="nearest")
        else: far = dist.max()
        hp[:, 2] -= far - d_max
    if "knee_out" in m: straight_knees(rig, Rw, hp, target, m["knee_out"])
    else: ik_legs(rig, Rw, hp, target)
    return Rw, hp


def finish(rig, Rw, hp, speed, clip, result, bn, dn, soles, torso_t, arm_pts, M, floor):
    """팔이 몸에 들어가지 않게 벌리고, 발바닥을 땅에 놓고, 결과에 담는다"""
    if "arm_in" in M:                                                        # 팔을 내린 원본보다 벌어진 만큼 위팔을 어깨에서 안쪽으로 내리고, 아래팔은 바깥으로 열어 손의 자리를 지킨다(손은 이미 넓적다리에 닿아 있다)
        for s, sg in (("L", 1), ("R", -1)):
            for k, a in (("upper_arm", 0), ("upper_arm_twist", 0), ("forearm", 1), ("forearm_twist", 1), ("hand", 1)):
                i = rig.idx[k + "." + s]; Rw[:, i] = Rotation.from_rotvec([0, sg * np.radians(M["arm_in"][a]), 0]).as_matrix() @ Rw[:, i]
        print("  위팔을 안쪽으로 %.1f도 내리고 아래팔을 바깥으로 %.1f도 엶" % (M["arm_in"][0], -M["arm_in"][1]))
    if clip in M.get("arm_bend", {}):                                        # 원본은 아래팔이 이만큼 더 앞으로 나오고, 손은 팔목에서 곧게 늘어진다. 전에는 손이 엄지 쪽으로 7도 꺾여서 넓적다리 앞으로 나왔고, 앞에서 볼 때 손끝이 7~10 mm 바깥으로 벌어졌다(몸의 앞은 -y)
        b = M["arm_bend"][clip]
        for s, sg in (("L", 1), ("R", -1)):
            for k, a, o in (("forearm", b[0], b[3]), ("forearm_twist", b[0], b[3]), ("hand", b[1], b[2])): i = rig.idx[k + "." + s]; Rw[:, i] = Rotation.from_rotvec([-np.radians(a), sg * np.radians(o), 0]).as_matrix() @ Rw[:, i]
        print("  아래팔을 앞으로 %.1f도, 안쪽으로 %.1f도, 손을 앞으로 %.1f도, 안쪽으로 %.1f도 돌림" % (b[0], b[3], b[1], b[2]))
    print("  팔을 벌린 각(가장 큰 것): L %.1f도, R %.1f도" % tuple(clear_arms(rig, Rw, hp, bn, dn, torso_t, arm_pts, M["arm_margin"][clip], even=clip == "idle").values()))
    if "ground" in M:                                                        # 게임은 모형의 원점을 땅에 놓는다: 발바닥이 그 높이에 닿게 몸 전체를 올리고 내린다
        W = rig.fk(Rw, hp); lz = np.minimum(lowest(W, soles["L"]), lowest(W, soles["R"]))
        dz = M["ground"] - (np.mean(lz) if clip == "idle" else floor); hp[:, 2] += dz
        print("  발바닥을 땅(%.3f m)에 놓음: 몸 전체를 %+.1f mm 옮김" % (M["ground"], dz * 1000))
    W = rig.fk(Rw, hp)
    Q, Pl = rig.local(W)
    result[clip] = dict(W=W, Q=Q, P=Pl, speed=speed); measure(rig, W, clip)


def main(cfg_path, out):
    cfg = C.config(cfg_path); M = cfg["move"]
    bn = np.load(os.path.join(out, "bones.npz")); dn = np.load(os.path.join(out, "down.npz")); sh = np.load(os.path.join(out, "shape.npz"))
    rig = Rig(bn, dn); floor = float(sh["floor"]); fps = M["fps"]; result = {}
    soles = {s: sole_points(rig, bn, dn, floor, s) for s in "LR"}
    import down as DN
    from shape import Template
    tp = Template.of(cfg); tris = sh["tris"][tp.body[sh["tris"]].all(1)]
    aw = DN.arm_weight(bn, rig.names, shoulder=False); torso_t = tris[np.isin(tris, np.nonzero(aw < 0.05)[0]).all(1)]
    zc = dn["v"][torso_t, 2].mean(1); torso_t = torso_t[(zc > 0.35) & (zc < 1.15)]                       # 손이 닿을 수 있는 높이만
    arm_pts = {s: np.nonzero(DN.arm_weight(bn, [n if n.startswith(("forearm", "hand", "thumb", "index", "middle", "ring", "pinky")) and n.endswith("." + s) else "-" for n in rig.names], shoulder=False) > 0.5)[0] for s in "LR"}
    for clip in ("idle", "walk"):
        m = M[clip]
        if "cycles" in m:                                                       # 여러 주기를 겹쳐 대칭으로 만든 걷기(gait.py). 발의 굴림과 다리까지 풀어서 온다
            import gait
            Rw, hp, speed = gait.make(rig, bn, dn, m, C.at(m["cycles"]), fps, floor)
            finish(rig, Rw, hp, speed, clip, result, bn, dn, soles, torso_t, arm_pts, M, floor); continue
        if "sway" in m:                                                         # 그림의 자세에 느린 흔들림과 숨쉬기만 더한 서 있기(gait.py)
            import gait
            Rw, hp = gait.still(rig, m, C.at(m["sway"]), fps); R0, h0 = stand(rig, Rw.copy(), hp.copy(), m); W0 = rig.fk(R0, h0)[0]
            Rw, hp = stand(rig, Rw, hp, m, {s: heel_pitch(bn, dn, rig, s, W0) for s in "LR"})
            finish(rig, Rw, hp, 0.0, clip, result, bn, dn, soles, torso_t, arm_pts, M, floor); continue
        b = BVH(C.at(m["file"])); s = leg_scale(rig, b)
        f0, f1 = int(m["from"] / b.dt), int(m["to"] / b.dt)
        more = int(round(0.25 / b.dt)) if clip == "idle" else 0                  # 서 있기: 끝 다음 장면을 얻으려고 조금 더 읽는다
        Rw, hp = retarget(rig, b, np.arange(f0, f1 + more), s, floor)
        Rw, hp = resample(Rw, hp, b.dt, fps)
        Rw = smooth_rot(Rw, m["smooth"])
        if clip == "idle":
            N = int(round((m["to"] - m["from"]) * fps)); Rw, hp, dr, dp = close_loop(Rw, hp, N)
            print("서 있기의 끝과 처음을 이음: 뼈의 회전 차이 최대 %.1f도, 엉덩이 %.1f mm를 %d프레임에 나눠 더함" % (dr, dp * 1000, N))
            if m.get("calm"):
                # 모션 캡처의 엉덩이 자리는 장면마다 1 mm쯤 떨린다. 서 있는 다리는 거의 다 펴져 있어서(무릎 1~8도), 엉덩관절과 발목의 거리가 1 mm만 바뀌어도
                # 무릎이 몇 도씩 굽었다 펴지고 무릎이 장면마다 평균 4.4 mm, 크게는 19 mm씩 튀었다(사용자, 12-27: "서 있을 때에는 두 다리가 부들부들 떨려").
                # 다리를 풀기 전에 엉덩이의 자리와 뼈의 회전을 고리로 이어서 편다: 서 있는 몸의 흔들림(1 Hz보다 느림)은 남고 떨림만 빠진다
                hp = gaussian_filter1d(hp, m["calm"], axis=0, mode="wrap"); Rw = smooth_rot(Rw, m["calm"], mode="wrap")
                print("  엉덩이의 자리와 뼈의 회전을 %.1f프레임 폭으로 폄(떨림을 뺌)" % m["calm"])
        if clip == "walk":
            i, j = best_cycle(Rw, hp, fps, *m["cycle"])
            Rw, hz, dr, _ = close_loop(Rw[i:j + 1], hp[i:j + 1], j - i)         # 가장 비슷한 두 장면도 차이가 남아 손이 이음매에서 28 mm 튀었다: 회전과 높이를 잇는다
            d = hp[j, :2] - hp[i, :2]                                            # 한 주기에 나아간 거리 (끝 다음 장면까지)
            hp = hp[i:j].copy(); hp[:, 2] = hz[:, 2]
            print("걷기의 끝과 처음을 이음: 뼈의 회전 차이 최대 %.1f도" % dr)
            speed = np.linalg.norm(d) * fps / len(hp); heading = np.arctan2(d[0], -d[1])   # 앞(-y)에서 돈 각
            Rz = Rotation.from_rotvec([0, 0, -heading]).as_matrix()
            t = np.arange(len(hp)) / len(hp); hp[:, :2] = hp[:, :2] - hp[0, :2] - t[:, None] * d       # 앞으로 가는 몫을 뺀다
            hp = hp @ Rz.T; Rw = np.einsum("ij,fnjk->fnik", Rz, Rw)
            hp[:, :2] -= hp[:, :2].mean(0)
            print("걷기: %s의 %.2f~%.2f초에서 한 주기 %d프레임(%.2f초), 빠르기 %.2f m/s, 걷는 방향을 %.1f도 돌림"
                  % (m["file"].split("/")[-1], m["from"] + i / fps, m["from"] + j / fps, len(hp), len(hp) / fps, speed, np.degrees(heading)))
        else:
            fwd = Rw[:, rig.idx["hips"]] @ np.linalg.inv(rig.T[rig.idx["hips"]][:3, :3])        # 엉덩이가 T 자세에서 돈 만큼
            ang = np.arctan2(fwd[:, 1, 0] - fwd[:, 0, 1], fwd[:, 0, 0] + fwd[:, 1, 1]).mean()       # 그 가운데 세로축으로 돈 각의 평균
            Rz = Rotation.from_rotvec([0, 0, -ang]).as_matrix(); Rw = np.einsum("ij,fnjk->fnik", Rz, Rw)
            hp[:, :2] = (hp[:, :2] - hp[:, :2].mean(0)) @ Rz[:2, :2].T
            speed = 0.0
            if m.get("hips_first"):
                # 골반의 방향을 다리의 IK를 풀기 전에 그림의 자세로 옮긴다. 풀고 나서 옮기면(아래의 같은 줄) IK를 푼 골반과 실제 골반이 달라서,
                # 엉덩관절이 한쪽은 낮게 잡혀 그 무릎이 더 굽고(왼쪽 평균 5.8도, 오른쪽 3.0도), 옮긴 뒤에는 그 다리가 0.9 mm 떠 있었다(12-27)
                print("  다리를 풀기 전에 골반이 향한 쪽의 평균을 그림의 자세로 옮김: %.1f도" % center_to_pose(rig, Rw, ["hips"])[0])
            if "hips_range" in m:
                # 골반이 옆으로 기울면(-0.7~0.9도) 엉덩관절의 높이가 -2.1~2.9 mm 달라져서, 발을 딛은 채로는 낮아진 쪽의 무릎이 10도까지 굽었다(12-27)
                D = Rotation.from_matrix(Rw[:, rig.idx["hips"]]); rv = (D * D.mean().inv()).as_rotvec(); b = np.degrees(np.ptp(rv, 0))
                steady_bones(rig, Rw, ("hips",), m["hips_range"])
                D = Rotation.from_matrix(Rw[:, rig.idx["hips"]]); rv = (D * D.mean().inv()).as_rotvec(); a = np.degrees(np.ptp(rv, 0))
                print("  골반이 흔들리는 폭(숙임, 기울임, 돌림): %.1f, %.1f, %.1f도 → %.1f, %.1f, %.1f도" % (b[0], b[1], b[2], a[0], a[1], a[2]))
            R0, h0 = stand(rig, Rw.copy(), hp.copy(), m); W0 = rig.fk(R0, h0)[0]
            pitch = {s: heel_pitch(bn, dn, rig, s, W0) for s in "LR"}
            Rw, hp = stand(rig, Rw, hp, m, pitch); W1 = rig.fk(Rw, hp)[0]
            print("  발뒤꿈치가 발끝보다 높은 각: L %.1f, R %.1f도 → 발목에서 되돌려 L %.1f, R %.1f도" % (pitch["L"], pitch["R"], *[heel_pitch(bn, dn, rig, s, W1) for s in "LR"]))
            print("서 있기: %s의 %.2f~%.2f초 (%d프레임), 몸이 향한 쪽을 %.1f도 돌림" % (m["file"].split("/")[-1], m["from"], m["to"], len(hp), np.degrees(-ang)))
        print("  골반이 향한 쪽의 평균을 그림의 자세로 옮김: %.1f도" % center_to_pose(rig, Rw, ["hips"])[0])
        print("  등뼈의 굽은 모양을 그림의 것으로 옮김: " + ", ".join("%s %.1f도" % x for x in zip(m["spine_to_picture"], center_local(rig, Rw, m["spine_to_picture"]))))
        if "spine_range" in m:
            print("  몸통이 비틀리는 폭: " + ", ".join("%s %.1f → %.1f도" % x for x in steady_bones(rig, Rw, ("spine", "chest", "upper_chest"), m["spine_range"])))
        if m.get("head_still"):
            still_head(rig, Rw); print("  목과 머리를 그림의 자세로 위가슴에 붙임(모션 캡처의 고개 움직임을 쓰지 않음)")
        else:
            print("  머리를 앞으로 %.1f도 되돌림" % center_head(rig, Rw, m["neck_share"]))
            if "head_range" in m:
                b, a = steady_head(rig, Rw, m["head_range"])
                print("  머리가 흔들리는 폭(숙임, 돌림, 기울임): %.1f, %.1f, %.1f도 → %.1f, %.1f, %.1f도" % (*b, *a))
        arm = [k + "." + s for s in "LR" for k in m["to_picture"]]
        print("  %s의 평균을 그림의 자세로 옮김: " % ", ".join(m["to_picture"]) + ", ".join("%s %.1f도" % (n, d) for n, d in zip(arm, center_to_pose(rig, Rw, arm))))
        if "arm_swing" in m:
            print("  팔 흔들기를 반대쪽 다리에서 만듦(앞으로 기운 각): " + ", ".join("%s %.1f~%.1f도" % (s, *v) for s, v in arm_swing(rig, Rw, hp, m["arm_swing"]).items()))
        if clip == "walk":
            W = rig.fk(Rw, hp); deg = {}
            for s in "LR":
                ang, steep = toe_out(rig, W, s); flat = (steep < 0.25) & (W[:, rig.idx["foot." + s], 2, 3] < np.percentile(W[:, rig.idx["foot." + s], 2, 3], 40))
                deg[s] = np.median(ang[flat]) - m["toe_out"]
            W = rig.fk(Rw, hp); lz = np.minimum(lowest(W, soles["L"]), lowest(W, soles["R"]))
            hp[:, 2] += floor - np.percentile(lz, 20)                              # 낮게 디딘 프레임에서 발바닥이 바닥에 오게 몸 전체를 올리고 내린다
            Rw, hp = plant(rig, Rw, hp, speed, fps, floor, soles, m)
            print("  디딘 발의 발끝이 바깥으로 L %.1f, R %.1f도" % (deg["L"] + m["toe_out"], deg["R"] + m["toe_out"]))
            for _ in range(4):                                                    # 엉덩관절에서 발목으로 가는 축으로 돌리므로 묶은 발목은 그대로다
                twist_legs(rig, Rw, hp, deg); W = rig.fk(Rw, hp)
                for s in "LR":
                    ang, steep = toe_out(rig, W, s); flat = (steep < 0.25) & (W[:, rig.idx["foot." + s], 2, 3] < np.percentile(W[:, rig.idx["foot." + s], 2, 3], 40))
                    deg[s] = np.median(ang[flat]) - m["toe_out"]
            print("  다리를 돌린 뒤 디딘 발의 발끝(가운데 값): L %.1f, R %.1f도" % (deg["L"] + m["toe_out"], deg["R"] + m["toe_out"]))
            # 가운데 값만 맞추면 디딘 발이 땅에 닿은 채로 돈다(왼발이 3도에서 14도로). 디딘 프레임마다 발끝을 맞추고, 든 발은 그 사이를 고르게 잇는다
            F = len(hp); fr = np.arange(F)
            for _ in range(3):
                W = rig.fk(Rw, hp); per = {}; span = {}
                for s in "LR":
                    ang, _ = toe_out(rig, W, s); c = lowest(W, soles[s]) < floor + m["flat_contact"]
                    span[s] = (ang[c].min(), ang[c].max()) if c.any() else (0, 0)
                    x = np.concatenate([fr[c] - F, fr[c], fr[c] + F]); y = np.tile(ang[c] - m["toe_out"], 3)
                    per[s] = np.interp(fr, x, y)
                twist_legs(rig, Rw, hp, per)
            W = rig.fk(Rw, hp)
            for s in "LR":
                ang, _ = toe_out(rig, W, s); c = lowest(W, soles[s]) < floor + m["flat_contact"]
                print("  디딘 프레임마다 맞춘 뒤 %s발의 발끝: %.1f~%.1f도 (맞추기 전 %.1f~%.1f도, 디딘 프레임 %d)" % (s, ang[c].min(), ang[c].max(), *span[s], c.sum()))
        finish(rig, Rw, hp, speed, clip, result, bn, dn, soles, torso_t, arm_pts, M, floor)
    np.savez_compressed(os.path.join(out, "move.npz"), names=np.array(rig.names), fps=fps,
                        **{c + "." + k: v for c, d in result.items() for k, v in d.items()})
    check(rig, bn, dn, sh, result, out, fps)


def measure(rig, W, clip):
    """동작을 사람의 범위와 견주는 수치. 각은 도, 길이는 cm"""
    g = lambda nm: W[:, rig.idx[nm], :3, 3]; ax = lambda nm, k=1: W[:, rig.idx[nm], :3, k]
    ang = lambda a, b: np.degrees(np.arccos(np.clip(np.einsum("fi,fi->f", a, b) / np.linalg.norm(a, axis=1) / np.linalg.norm(b, axis=1), -1, 1)))
    m = {}
    for s, sg in (("L", 1), ("R", -1)):
        m["knee." + s] = ang(g("shin." + s) - g("thigh." + s), g("foot." + s) - g("shin." + s))
        t = g("toe." + s) - g("foot." + s); m["toe_out." + s] = np.degrees(np.arctan2(sg * t[:, 0], -t[:, 1]))   # 발끝이 바깥으로 돈 각
        m["elbow." + s] = ang(g("forearm." + s) - g("upper_arm." + s), g("hand." + s) - g("forearm." + s))
    up = g("upper_chest") - g("hips"); m["lean"] = np.degrees(np.arctan2(-up[:, 1], up[:, 2]))               # 몸통이 앞으로 기운 각
    h = ax("head"); r = rig.T[rig.idx["head"]][:3, 1]
    m["head_pitch"] = np.degrees(np.arctan2(-h[:, 1], h[:, 2])) - np.degrees(np.arctan2(-r[1], r[2]))           # 머리가 쉬는 자세보다 앞으로 숙인 각
    hip = (g("thigh.L") + g("thigh.R")) / 2; ank = (g("foot.L") + g("foot.R")) / 2
    m["hip_fwd"] = (ank[:, 1] - hip[:, 1]) * 100                                                                # 엉덩관절이 발목보다 앞에 있는 거리
    m["feet_gap"] = (g("foot.L")[:, 0] - g("foot.R")[:, 0]) * 100                                                # 두 발목의 옆 간격
    print("  %s: " % clip + ", ".join("%s %.1f~%.1f (중앙 %.1f)" % (k, v.min(), v.max(), np.median(v)) for k, v in m.items()))
    return m


def skin(V, bn, bind, W):
    """선형 섞기: 점마다 뼈 4개의 (움직인 세계 행렬 × 쉬는 자세의 역행렬)을 가중치로 섞는다"""
    S = W @ np.linalg.inv(bind)                                                # (n, 4, 4)
    out = np.zeros_like(V)
    for k in range(bn["j"].shape[1]):
        M = S[bn["j"][:, k]]; out += bn["w"][:, k, None] * (np.einsum("nij,nj->ni", M[:, :3, :3], V) + M[:, :3, 3])
    return out


def check(rig, bn, dn, sh, result, out, fps):
    """확인 그림: 동작마다 고르게 6장을 앞과 옆에서"""
    import look
    from shape import Template
    from PIL import Image
    cfg = C.config(os.path.join(os.path.dirname(__file__), "lady.json")); body = Template.of(cfg).body
    tris = sh["tris"][body[sh["tris"]].all(1)]
    for clip, d in result.items():
        F = len(d["W"]); pick = np.linspace(0, F, 7)[:-1].astype(int); rows = []
        for view in ("front", "left"):
            tiles = []
            for f in pick:
                V = skin(dn["v"], bn, dn["rest"], d["W"][f]); p = os.path.join(out, "_f.png")
                tiles.append(look.render(V, tris, [view], p, (0.0, 1.75), 420)); os.remove(p)
            row = Image.new("RGB", (sum(t.width for t in tiles), tiles[0].height), "white"); x = 0
            for t in tiles: row.paste(t, (x, 0)); x += t.width
            rows.append(row)
        o = Image.new("RGB", (rows[0].width, sum(r.height for r in rows)), "white"); y = 0
        for r in rows: o.paste(r, (0, y)); y += r.height
        o.save(os.path.join(out, "move-%s.jpg" % clip), quality=88)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
