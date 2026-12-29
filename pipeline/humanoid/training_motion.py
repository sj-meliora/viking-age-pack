"""무술 훈련의 동작: 말뚝에서 하는 검과 방패, 손도끼와 방패, 그리고 활쏘기 (#68)

실행: python3 pipeline/humanoid/training_motion.py [<출력 폴더>]   (기본은 pipeline/results/hero/training)

training-motion.bin(뼈마다의 회전)과 training-motion.json(닿는 때, 서는 거리, 손에 쥐는 자리)을 쓴다. 게임은 이 동작을
주인공의 AnimationPlayer에 넣어 쓴다(game/godot/scripts/training.gd). 뼈대는 게임용 GLB에서 읽는다(train_rig.py).

- 검과 도끼, 방패의 동작은 fight_motion.py가 키 자세로 만든다. 활쏘기의 몸은 처음에 CMU의 모션 캡처 79_86이었지만,
  발을 모으고 서서 팔로만 당기는 기록이라 키 자세로 바꿨다: 옆으로 넓게 서서, 활을 높이 들었다가 내려앉으며 등으로 당긴다.
- 활을 쏘는 동안 두 발은 디딘 자리에 묶는다. 들어가고 나올 때에는 한 발씩 옮긴다.
- 바이킹 시대의 화살통은 허리에 찼으므로 화살을 허리에서 꺼낸다.
좌표: 원점은 서 있을 때의 두 발 사이, 인물은 +Z를 보고 과녁은 앞(+Z)에 있다. 왼쪽이 +X다. 수치는 Claude가 정한 결정이다.
"""
import json
import os
import sys

import numpy as np
from scipy.interpolate import PchipInterpolator

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import fight_motion as F  # noqa: E402
import train_rig as T  # noqa: E402
from train_rig import UP, mix, norm, rot, slerp  # noqa: E402

FPS = 60
RIG = T.Rig(os.path.join(ROOT, "pipeline/results/hero/outfit/hero-outfit.glb"))
IDLE = T.from_idle(RIG)
V = lambda *a: np.array(a, float)
TILT = F.TILT


def ease(t): t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)


FIGHT = F.Fight(RIG, IDLE)
boss = F.boss


def T_head(R, hips, k):
    return hips if k == "hips" else T_head(R, hips, RIG.par[k]) + R[RIG.par[k]] @ RIG.t[k]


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
DRAW = 0.665           # 다 당겼을 때 왼 주먹에서 시위를 건 손가락까지 (m)
AIM = norm(V(0, 0.035, 1))


def fingers(q): return q.wrist["R"] + q.palm["R"] @ V(0.105, 0.010, -0.030)


# 몸의 키(fight_motion.py의 것과 같다). 왼쪽 옆구리를 과녁에 두고 넓게 선다
ARCH = dict(L=(0.05, 0.30, -42), R=(-0.06, -0.33, -82), up=(0, 0), heel=(0, 0), roll=0, rw=(0, 0, 0.3), d=np.eye(3), re=(-0.5, 0, -0.85), lw=(0.0, 0.0, 0.4), ln=(0, 0, 1), le=(0.7, -0.6, 0))
WAIT = dict(ARCH, hip=(0.0, 0.775, 0.00), hy=-50, cy=-46, pitch=9, look=(2, 3))      # 메긴 채 웅크리고 과녁을 노려본다
RAISE = dict(ARCH, hip=(-0.01, 0.830, -0.06), hy=-62, cy=-60, pitch=-3, look=(1, 0))   # 몸무게를 뒷발에 두고 활을 높이 든다
FULL = dict(ARCH, hip=(0.0, 0.775, 0.04), hy=-70, cy=-82, pitch=3, look=(3, 1))       # 내려앉으며 가슴을 연다


def body(k):
    q = FIGHT.pose(k); q.fist = {"L": np.array(0.95), "R": np.array(0.85)}; q.hook = {"L": np.array(0.0), "R": np.array(1.0)}; q.clav = {"L": V(0, 0), "R": V(0, 0)}
    q.torso["head"] = rot(UP, float(k["look"][0])) @ rot([1, 0, 0], float(k["look"][1])); q.torso["neck"] = slerp(q.torso["upper_chest"], q.torso["head"], 0.5); return q


def drawn(k, pull, aim=AIM, lift=0.0):
    """시위에 손을 건 자세. pull은 다 당긴 것이 1이다. lift는 겨눈 줄보다 활과 손을 높이 든 만큼(m)."""
    q = body(k); q.torso["head"] = q.torso["head"] @ rot([0, 0, 1], 5 * pull); q.torso["neck"] = slerp(q.torso["upper_chest"], q.torso["head"], 0.55)
    R, _ = T.solve(RIG, q); chin = T_head(R, q.hips, "head") + q.torso["head"] @ V(-0.045, -0.035, 0.085) + V(0, lift, 0)   # 입꼬리 옆
    a = norm(aim); q.palm["L"] = boss(norm(a - V(0, 0.015, 0)), V(-0.10, 1, 0)); q.palm["R"] = hook_hand(a); nock = chin + a * DRAW * (1 - pull); fist = chin + a * DRAW - V(0.020, 0.040, 0)   # 화살은 주먹의 왼쪽 위에 얹힌다
    q.wrist["R"] = nock - q.palm["R"] @ V(0.105, 0.010, -0.030); q.wrist["L"] = fist - q.palm["L"] @ V(0.085, 0, 0.028)
    q.elbow["L"] = norm(V(0.75, -0.6, 0)); q.elbow["R"] = norm(V(-0.60, 0.30 + 0.15 * (1 - pull), -0.75)); q.clav["R"] = V(4, -16) * pull; q.clav["L"] = V(-3, 10); return q


def hook_hand(d, up=UP):
    """시위에 건 오른손: 손끝이 왼쪽 앞을, 손등이 오른쪽을 본다."""
    d = norm(d); f = norm(0.80 * d + V(0.42, 0, 0) + V(0, 0.02, 0)); l = norm(np.asarray(up, float) - (np.asarray(up, float) @ f) * f); return np.stack([f, l, np.cross(f, l)], 1)


def low(k, at, n, up, brace):
    """활을 몸 앞에 낮게 든 자세. at은 골반에서 잰 주먹의 자리. brace이면 오른손이 시위에 메긴 화살을 쥔다."""
    q = body(k); H = q.hips; q.palm["L"] = boss(norm(n), up); q.wrist["L"] = H + at - q.palm["L"] @ V(0.085, 0, 0.028); q.elbow["L"] = norm(V(0.75, -0.35, -0.3))
    if brace:
        l = q.palm["L"]; q.palm["R"] = hook_hand(l[:, 0], l[:, 1]); q.wrist["R"] = H + at - l[:, 0] * BRACE + l[:, 1] * 0.03 - q.palm["R"] @ V(0.105, 0.010, -0.030); q.elbow["R"] = norm(V(-0.75, -0.30, -0.5))
    else:
        q.wrist["R"] = H + V(-0.27, -0.04, 0.00); q.palm["R"] = IDLE.palm["R"].copy(); q.elbow["R"] = norm(V(-0.5, 0, -0.85)); q.fist["R"] = np.array(0.15); q.hook["R"] = np.array(0.0)
    return q


def bow_draw():
    """화살을 허리에서 꺼내(0.55초) 메긴다(1.22초). 메긴 채 과녁을 노려보다가, 누르면 높이 들고(0.30초) 내려앉으며 당긴다(1.10초). 돌려주는 것: 메기기, 메긴 자세, 당기기, 다 당긴 자세."""
    r = READY; H = r.hips; take = r.copy(); take.wrist["R"] = H + V(-0.25, 0.08, -0.12); f = norm(V(0.05, -0.9, -0.35)); l = V(0.75, 0.2, -0.4); l = norm(l - (l @ f) * f)
    take.palm["R"] = np.stack([f, l, np.cross(f, l)], 1); take.elbow["R"] = norm(V(-0.6, 0.1, -0.8)); take.fist["R"] = np.array(0.7)
    pull = take.copy(); pull.wrist["R"] = take.wrist["R"] + V(-0.05, 0.32, 0.14)   # 눈은 과녁에서 떼지 않는다
    nock = low(WAIT, V(0.02, 0.17, 0.44), V(-0.06, -0.10, 1), V(-0.42, 0.9, 0.05), True); look = nock.copy(); look.torso["head"] = rot(UP, -8) @ rot([1, 0, 0], 17); look.torso["neck"] = slerp(look.torso["upper_chest"], look.torso["head"], 0.5)
    up = drawn(RAISE, BRACE_PULL + 0.10, V(0, 0.16, 1), 0.05); half = drawn({**RAISE, "hip": (0.0, 0.800, 0.0), "hy": -66, "cy": -72, "pitch": 1}, 0.62, V(0, 0.08, 1), 0.02); full = drawn(FULL, 1.0)
    return smooth([(0, r), (0.42, take), (0.55, take), (0.78, pull), (1.12, look), (1.22, look), (1.35, nock)]), nock, smooth([(0, nock), (0.30, up), (0.72, half), (1.10, full)]), full


def smooth(ks):
    """자세들을 멈추지 않고 부드럽게 잇는다. 회전은 사원수로 잇는다."""
    t = [a for a, _ in ks]; n = int(round(t[-1] * FPS)); ts = np.arange(n + 1) / FPS

    def go(vs):
        if isinstance(vs[0], dict): return {k: go([v[k] for v in vs]) for k in vs[0]}
        a = [np.asarray(v, float) for v in vs]
        if a[0].shape == (3, 3): y = PchipInterpolator(t, F.quats(a), axis=0)(ts); return [T.q2m(q / np.linalg.norm(q)) for q in y]
        return list(PchipInterpolator(t, np.stack(a), axis=0)(ts))
    pick = lambda v, i: {k: pick(x, i) for k, x in v.items()} if isinstance(v, dict) else v[i]
    all_ = {k: go([getattr(q, k) for _, q in ks]) for k in ks[0][1].__dict__}; return [T.Pose(**{k: pick(v, i) for k, v in all_.items()}) for i in range(n + 1)]


BRACE = 0.17           # 당기지 않은 시위와 주먹 사이 (m)
BRACE_PULL = BRACE / DRAW
READY = low(dict(WAIT, hip=(0.0, 0.795, 0.0)), V(0.24, -0.02, 0.28), V(0.15, -0.35, 0.9), V(-0.55, 0.75, 0.25), False)


def loose(full):
    """놓는 순간 오른손이 귀 뒤로 튕겨 나가고 왼팔은 앞으로 밀린다. 화살을 잠깐 지켜보다가 활을 내린다."""
    fly = full.copy(); fly.wrist["R"] = full.wrist["R"] + V(-0.09, 0.0, -0.17); fly.fist["R"] = np.array(0.2); fly.hook["R"] = np.array(0.2); fly.wrist["L"] = full.wrist["L"] + V(0.03, -0.015, 0.015); fly.elbow["R"] = norm(V(-0.5, 0.1, -0.85))
    fly.hips = full.hips + V(0, 0.0, 0.015); fly.clav["R"] = V(2, -24)
    for k in ("spine", "chest", "upper_chest"): fly.torso[k] = rot(UP, -5) @ full.torso[k]
    return smooth([(0, full), (0.09, fly), (0.55, fly), (1.20, READY)])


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
