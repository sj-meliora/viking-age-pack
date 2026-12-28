"""무술 훈련의 동작: 말뚝에서 하는 검과 방패, 손도끼와 방패, 그리고 활쏘기 (#68)

실행: python3 pipeline/humanoid/training_motion.py [<출력 폴더>]   (기본은 pipeline/results/hero/training)

training-motion.bin(뼈마다의 회전)과 training-motion.json(닿는 때, 서는 거리, 손에 쥐는 자리)을 쓴다. 게임은 이 동작을
주인공의 AnimationPlayer에 넣어 쓴다(game/godot/scripts/training.gd). 뼈대는 게임용 GLB에서 읽는다(train_rig.py).

- 검과 도끼, 방패의 동작은 fight_motion.py가 키 자세로 만든다. 활쏘기의 몸통, 골반, 팔은 CMU의 모션 캡처 79_86이다.
- 활을 쏘는 동안 두 발은 디딘 자리에 묶는다. 들어가고 나올 때에는 한 발씩 옮긴다.
- 활쏘기의 기록은 어깨 너머의 화살통에서 화살을 꺼낸다. 바이킹 시대의 화살통은 허리에 찼으므로 손을 허리로 돌린다.
좌표: 원점은 서 있을 때의 두 발 사이, 인물은 +Z를 보고 과녁은 앞(+Z)에 있다. 왼쪽이 +X다. 수치는 Claude가 정한 결정이다.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import bvh  # noqa: E402
import fight_motion as F  # noqa: E402
import train_rig as T  # noqa: E402
from train_rig import FWD, UP, mix, norm, rot, slerp  # noqa: E402

FPS = 60
RIG = T.Rig(os.path.join(ROOT, "pipeline/results/hero/outfit/hero-outfit.glb"))
C = np.array([[1.0, 0, 0], [0, 0, 1], [0, -1, 0]])
IDLE = T.from_idle(RIG)
V = lambda *a: np.array(a, float)
TILT = F.TILT


def ease(t): t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)


class Cap:
    """모션 캡처 하나. at(t)는 그때의 몸통의 회전, 골반의 자리, 두 손목의 자리(이 인물의 크기로)를 돌려준다."""
    def __init__(s, name, sig=3):
        b = bvh.parse_bvh(os.path.join(ROOT, "pipeline/mocap/cmu", name)); G, P = bvh.forward(b); s.I = b["names"].index; s.fps = 1 / b["dt"]
        s.G = C @ G @ C.T; P = P @ C.T; ln = lambda p, x, y: np.linalg.norm(p[s.I(x)] - p[s.I(y)])
        k = sum(RIG.len[a, b_, "L"] for a, b_ in (("thigh", "shin"), ("shin", "foot"))) / (ln(P[0], "LeftUpLeg", "LeftLeg") + ln(P[0], "LeftLeg", "LeftFoot"))
        w = np.exp(-0.5 * (np.arange(-9, 10) / sig) ** 2); w /= w.sum(); P[1:] = np.apply_along_axis(lambda v: np.convolve(np.pad(v, 9, mode="edge"), w, "valid"), 0, P[1:])
        s.P = P * k; s.D = s.G @ np.swapaxes(s.G[0], 1, 2)

    def at(s, t):
        f = np.clip(t * s.fps, 1, len(s.P) - 2); i = int(f); u = f - i
        d = lambda j: slerp(s.D[i, s.I(j)], s.D[i + 1, s.I(j)], u); p = lambda j: s.P[i, s.I(j)] * (1 - u) + s.P[i + 1, s.I(j)] * u
        tor = {"hips": d("Hips"), "spine": d("LowerBack"), "chest": d("Spine"), "upper_chest": d("Spine1"), "neck": d("Neck1"), "head": d("Head")}
        return tor, p


BO = Cap("79_86.bvh")
FIGHT = F.Fight(RIG, IDLE)


boss = F.boss


def stance(cap, t, feet, base=None, sink=0.0):
    """기록의 그때의 몸통과 팔을 이 몸에 옮긴다. 두 손목은 어깨에서의 방향과 거리(팔의 길이에 대한 비)를 지킨다."""
    tor, p = cap.at(t); q = (base or IDLE).copy(); q.torso = tor
    mid = 0.5 * (p("LeftFoot") + p("RightFoot")); h = p("Hips") - mid; ref = 0.5 * (feet["L"] + feet["R"])
    q.hips = V(ref[0] + h[0], 0.965 * h[1] + ref[1] - sink, ref[2] + h[2])
    for s, S_ in (("L", "Left"), ("R", "Right")):
        a, e, w = p(S_ + "Arm"), p(S_ + "ForeArm"), p(S_ + "Hand"); L = np.linalg.norm(e - a) + np.linalg.norm(w - e); k = (RIG.len["upper_arm", "forearm", s] + RIG.len["forearm", "hand", s]) / L
        q.__dict__.setdefault("rel", {}); q.rel[s] = (w - a) * k; m = e - 0.5 * (a + w); q.elbow[s] = norm(m) if np.linalg.norm(m) > 0.03 else V(0, -1, 0)
    R, _ = T.solve(RIG, q)
    for s in "LR":
        o = T_head(R, q.hips, f"upper_arm.{s}"); q.wrist[s] = o + q.rel[s]
        q.ankle[s] = feet[s].copy(); q.foot[s] = feet["Q" + s].copy(); q.knee[s] = norm(feet["Q" + s] @ V(0, 0, 1) + V(0.12 if s == "L" else -0.12, 0, 0))
    del q.rel; return q


def T_head(R, hips, k):
    return hips if k == "hips" else T_head(R, hips, RIG.par[k]) + R[RIG.par[k]] @ RIG.t[k]


AY = 0.5 * (RIG.IH["foot.L"][1] + RIG.IH["foot.R"][1]); FQ = {s: IDLE.foot[s] for s in "LR"}


def feet(L, yl, R, yr):
    """두 발목의 자리 (x, z)와 발끝이 향하는 각도(도, 왼쪽이 +)."""
    return {"L": V(L[0], AY, L[1]), "R": V(R[0], AY, R[1]), "QL": rot(UP, yl) @ FQ["L"], "QR": rot(UP, yr) @ FQ["R"]}


ARCH = feet((0.13, 0.05), -22, (-0.15, -0.13), -58)      # 왼쪽 옆구리를 과녁에 둔다


def keys(ks):
    out = []; 
    for i in range(int(round(ks[-1][0] * FPS)) + 1):
        t = i / FPS; j = max(k for k in range(len(ks)) if ks[k][0] <= t + 1e-9); j = min(j, len(ks) - 2); a, b = ks[j], ks[j + 1]; out.append(mix(a[1], b[1], ease((t - a[0]) / (b[0] - a[0]))))
    return out


def step_in(to, F, T1=1.15, first="L"):
    """서 있기에서 준비 자세로. 몸은 고르게 옮기고 발은 한 발씩 들어서 옮긴다."""
    out = []; second = "R" if first == "L" else "L"; span = {first: (0.10, 0.52), second: (0.50, 0.92)}
    for i in range(int(round(T1 * FPS)) + 1):
        t = i / FPS; q = mix(IDLE, to, ease(t / T1)); arms = mix(IDLE, to, ease(t / 0.62))   # 손을 먼저 들어, 물건이 나타날 때에는 이미 쥔 자세다
        for k in ("wrist", "elbow", "palm", "fist", "hook", "clav"): setattr(q, k, getattr(arms, k))
        for s in "LR": q.wrist[s] = q.wrist[s] + q.hips - arms.hips
        for s in "LR":
            a, b = span[s]; u = ease((t - a) / (b - a)); arc = np.sin(np.pi * np.clip((t - a) / (b - a), 0, 1))
            q.ankle[s] = IDLE.ankle[s] * (1 - u) + to.ankle[s] * u + V(0, 0.055 * arc, 0); q.foot[s] = slerp(IDLE.foot[s], to.foot[s], u) @ rot([1, 0, 0], 10 * arc)
        # 드는 발의 반대쪽으로 몸무게를 싣는다
        lean = np.sin(np.pi * np.clip((t - 0.05) / 0.45, 0, 1)) - np.sin(np.pi * np.clip((t - 0.5) / 0.45, 0, 1)); q.hips = q.hips + V((-0.022 if first == "L" else 0.022) * lean, 0, 0)
        out.append(q)
    return out


def loop(base, T1, sway=1.0):
    """준비 자세로 숨 쉬며 조금씩 흔들린다. 처음과 끝이 같다."""
    out = []
    for i in range(int(round(T1 * FPS)) + 1):
        a = 2 * np.pi * i / (T1 * FPS); q = base.copy(); b = 0.5 - 0.5 * np.cos(a); d = V(0.008 * np.sin(a), -0.006 * b, 0.007 * np.sin(a + 0.6)) * sway; q.hips = q.hips + d
        for k in ("upper_chest",): q.torso[k] = rot([1, 0, 0], -1.0 * b) @ q.torso[k]
        for s in "LR": q.wrist[s] = q.wrist[s] + d * 1.2 + V(0, 0.010 * np.sin(a - 0.7), 0.004 * np.sin(a)) * sway; q.clav[s] = q.clav[s] + V(1.2 * b, 0)
        out.append(q)
    return out


# ------------------------------------------------ 활
DRAW = 0.70            # 다 당겼을 때 왼 주먹에서 시위를 건 손가락까지 (m)
AIM = norm(V(0, 0.035, 1))


def fingers(q): return q.wrist["R"] + q.palm["R"] @ V(0.105, 0.010, -0.030)


def bow_pose(t, w_line=0.0, pull=1.0):
    q = stance(BO, t, ARCH, None, 0.0); q.fist = {"L": np.array(0.95), "R": np.array(0.85)}; q.hook = {"L": np.array(0.0), "R": np.array(1.0)}
    q.palm["L"] = boss(norm(V(0, 0.02, 1)), V(-0.10, 1, 0)); a = norm(V(0, 0.05, 1)); q.palm["R"] = hook_hand(AIM); q.elbow["L"] = norm(V(0.75, -0.6, 0))
    if w_line > 0:
        q.torso["head"] = slerp(q.torso["head"], rot(UP, 2) @ rot([0, 0, 1], 5), 0.85 * w_line); q.torso["neck"] = slerp(q.torso["upper_chest"], q.torso["head"], 0.55)
        R, _ = T.solve(RIG, q); hd = T_head(R, q.hips, "head"); chin = hd + q.torso["head"] @ V(-0.045, -0.035, 0.085)   # 입꼬리 옆
        nock = chin + AIM * (DRAW * (1 - pull)); fist = chin + AIM * DRAW - V(0.020, 0.040, 0)   # 화살은 주먹의 왼쪽 위에 얹힌다
        q.wrist["R"] = q.wrist["R"] + (nock - fingers(q)) * w_line; q.wrist["L"] = q.wrist["L"] + (fist - q.palm["L"] @ V(0.085, 0, 0.028) - q.wrist["L"]) * w_line
        q.elbow["R"] = norm(q.elbow["R"] * (1 - w_line) + V(-0.35, 0.35, -0.9) * w_line); q.clav["R"] = V(6, -14) * w_line; q.clav["L"] = V(-2, 8) * w_line
    return q


def hook_hand(d, up=UP):
    """시위에 건 오른손: 손끝이 왼쪽 앞을, 손등이 오른쪽을 본다."""
    d = norm(d); f = norm(0.80 * d + V(0.42, 0, 0) + V(0, 0.02, 0)); l = norm(np.asarray(up, float) - (np.asarray(up, float) @ f) * f); return np.stack([f, l, np.cross(f, l)], 1)


def bow_ready():
    q = mix(bow_pose(2.15), bow_pose(4.55), 0.4); H = q.hips; q.wrist["L"] = H + V(0.26, -0.02, 0.26); q.palm["L"] = boss(norm(V(0.15, -0.35, 0.9)), V(-0.55, 0.75, 0.25)); q.elbow["L"] = norm(V(0.7, -0.2, -0.7))
    q.wrist["R"] = H + V(-0.27, -0.04, 0.06); q.palm["R"] = IDLE.palm["R"].copy(); q.elbow["R"] = norm(V(-0.5, 0, -0.85)); q.fist["R"] = np.array(0.15); q.hook["R"] = np.array(0.0)
    q.torso["head"] = rot(UP, -4); q.torso["neck"] = slerp(q.torso["upper_chest"], q.torso["head"], 0.5); return q


def bow_draw():
    """화살을 꺼내(0.55초) 메긴다(1.22초). 메긴 채 기다리다가, 누르면 들어서 당긴다(1.10초). 돌려주는 것: 메기기, 메긴 자세, 당기기, 다 당긴 자세."""
    r = READY; H = r.hips; take = r.copy(); take.wrist["R"] = H + V(-0.27, 0.10, -0.10); take.palm["R"] = np.stack([norm(V(0.05, -0.9, -0.35)), norm(V(0.75, 0.2, -0.4)), norm(V(0.6, -0.1, 0.5))], 1)
    f, l = take.palm["R"][:, 0], take.palm["R"][:, 1]; l = norm(l - (l @ f) * f); take.palm["R"] = np.stack([f, l, np.cross(f, l)], 1); take.elbow["R"] = norm(V(-0.6, 0.1, -0.8)); take.fist["R"] = np.array(0.7)
    take.torso["upper_chest"] = rot(UP, -8) @ r.torso["upper_chest"]; take.torso["head"] = rot(UP, -28) @ rot([1, 0, 0], 16); take.torso["neck"] = slerp(take.torso["upper_chest"], take.torso["head"], 0.5)
    pull = take.copy(); pull.wrist["R"] = take.wrist["R"] + V(-0.05, 0.34, 0.10)
    nock = bow_pose(2.2); nock.wrist["L"] = H + V(0.05, 0.13, 0.40); nock.palm["L"] = boss(norm(V(-0.1, -0.25, 1)), V(-0.35, 0.9, 0.1)); nock.palm["R"] = hook_hand(norm(V(0.0, -0.25, 1)), nock.palm["L"][:, 1])
    n0 = nock.wrist["L"] + nock.palm["L"] @ V(0.085, 0, 0.028) - nock.palm["L"][:, 0] * BRACE; nock.wrist["R"] = nock.wrist["R"] + n0 - fingers(nock); nock.elbow["R"] = norm(V(-0.75, -0.3, -0.5))
    nock.torso["head"] = rot(UP, -6) @ rot([1, 0, 0], 22); nock.torso["neck"] = slerp(nock.torso["upper_chest"], nock.torso["head"], 0.5)
    up = bow_pose(2.85, 1.0, BRACE_PULL); full = bow_pose(3.62, 1.0, 1.0)
    return keys([(0, r), (0.42, take), (0.55, take), (0.78, pull), (1.22, nock), (1.35, nock)]), nock, keys([(0, nock), (0.30, up), (1.10, full)]), full


BRACE = 0.17           # 당기지 않은 시위와 주먹 사이 (m)
BRACE_PULL = BRACE / DRAW
READY = bow_ready()


def loose(full):
    """놓는 순간 오른손이 뒤로 빠지고, 활을 잠깐 들고 있다가 내린다."""
    fly = full.copy(); fly.wrist["R"] = full.wrist["R"] + V(-0.05, -0.01, -0.13); fly.fist["R"] = np.array(0.2); fly.wrist["L"] = full.wrist["L"] + V(0.015, -0.01, 0.02); fly.elbow["R"] = norm(V(-0.4, 0.1, -0.9))
    out = keys([(0, full), (0.10, fly), (0.60, fly), (1.20, READY)]); return out


# ------------------------------------------------ 모으기
def build():
    clips, info = {}, dict(fps=FPS, post=F.POST, clips={}, hit={}); f = FIGHT; guard = f.pose(f.rest(F.READY))
    enter = step_in(guard, None); clips["train_in"] = enter; clips["train_guard"] = f.loop(F.READY, 3.2); clips["train_out"] = enter[::-1]
    for g in F.GEAR:
        for m in [*F.MOVES, *F.LINK]: clips[f"{g}_{m}"], info["hit"][f"{g}_{m}"] = f.attack(m, g)
    up = f.between(F.READY, F.SHIELD, 12); clips["train_raise"] = up; clips["train_shield"] = f.loop(F.SHIELD, 2.8, 0.6); clips["train_lower"] = up[::-1]
    enter = step_in(READY, ARCH); clips["bow_in"] = enter; clips["bow_out"] = enter[::-1]; nock, wait, pull, full = bow_draw()
    clips["bow_nock"] = nock; clips["bow_ready"] = loop(wait, 3.4, 0.6); clips["bow_pull"] = pull; clips["bow_lower"] = pull[::-1]; clips["bow_hold"] = loop(full, 2.6, 0.35); clips["bow_loose"] = loose(full)
    return clips, info


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "pipeline/results/hero/training"); os.makedirs(out, exist_ok=True)
    clips, info = build(); solved = {}
    for k, ps in clips.items():
        solved[k] = []
        for p in ps:
            R, _ = T.solve(RIG, p); solved[k].append(RIG.local(R, p.hips))
        info["clips"][k] = round((len(ps) - 1) / FPS, 4)
    for k, ps in clips.items():
        if k[:2] in ("tr", "sw", "ax"):
            ps = ps[36:] if k == "train_in" else ps[:-36] if k == "train_out" else ps; n, m, bend, slide, low = F.check(FIGHT, ps, "axe" if k.startswith("axe") else "sword")
            print(f"{k}: 무기가 방패나 몸을 뚫는 프레임 {n}, 방패까지 {m * 100:.1f} cm, 손목 {bend:.0f}도, 디딘 발이 밀림 {slide:.1f} mm, 가장 낮은 골반 {low:.2f} m")
    print(f"다리를 편 정도의 가장 큰 값 {FIGHT.stretch:.3f}")
    # 손의 뼈에 대한 쥔 자리와 방향 [가운데, 자루의 쪽, 날의 쪽]. 왼손은 [주먹의 가운데, 방패의 앞(활의 앞), 위]
    B = {s: RIG.R[f"hand.{s}"].T @ RIG.hand[s] for s in "LR"}; c, k = np.cos(np.radians(TILT)), np.sin(np.radians(TILT)); r3 = lambda v: [round(float(x), 5) for x in v]
    info["grip"] = {"R": [r3(B["R"] @ V(0.085, 0, -0.028)), r3(B["R"] @ V(k, c, 0)), r3(B["R"] @ V(c, -k, 0))], "L": [r3(B["L"] @ V(0.085, 0, 0.028)), r3(B["L"] @ V(1, 0, 0)), r3(B["L"] @ V(0, 1, 0))],
                    "nock": r3(B["R"] @ V(0.105, 0.010, -0.030))}
    info["draw"], info["brace"] = DRAW, BRACE
    info["bones"] = RIG.order; T.write_bin(RIG, solved, os.path.join(out, "training-motion.bin")); json.dump(info, open(os.path.join(out, "training-motion.json"), "w"), indent=1, ensure_ascii=False)
    print({k: v for k, v in info["clips"].items()}, os.path.getsize(os.path.join(out, "training-motion.bin")) // 1024, "KB")
