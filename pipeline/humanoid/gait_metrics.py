"""관절의 자리에서 걸음과 자세의 지표를 셈한다. 모델(motion_eval.py)과 모션 캡처의 사람들(run_reference.py)을 같은 함수로 잰다.

Blender가 없어도 불러올 수 있게 motion_eval.py에서 떼어 냈다. 지표의 뜻은 motion_eval.py의 머리말에 있다.
"""
import numpy as np

FPS = 30  # 프레임 수로 잰 가속도를 m/s²로 바꾸는 값. 부르는 쪽에서 바꾼다 (gait_metrics.FPS = ...)

UP = np.array([0.0, 0.0, 1.0])


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def ang(a, b):
    return np.degrees(np.arccos(np.clip((_unit(a) * _unit(b)).sum(-1), -1, 1)))


def metrics(J, kind, head_fwd=None, com=None, rest=None, wrap=True):
    """J: 관절마다 (n, 3)의 자리(m). 같은 함수로 모델과 모션 캡처를 잰다.
    rest: 쉬는 자세(모델은 사진의 자세, 모션 캡처는 첫 프레임의 T 자세)를 idle로 잰 값. 주면 몸통의 기울기와
    다림줄을 그 자세에 대한 차이(_rel)로도 낸다. 척추의 관절은 몸의 뒤쪽에 있어서, 바로 선 사진의 자세에서도
    골반에서 일곱째 목뼈로 가는 선은 뒤로 5도쯤 기운다."""
    lat = (J["hipL"] - J["hipR"]).mean(0)
    lat[2] = 0
    lat = _unit(lat)
    fwd = np.cross(lat, UP)
    mid_hip = (J["hipL"] + J["hipR"]) / 2
    trunk = J["c7"] - mid_hip
    lean = np.degrees(np.arctan2(trunk @ fwd, trunk @ UP))
    lean_lat = np.degrees(np.arctan2(trunk @ lat, trunk @ UP))
    tu = _unit(trunk)

    def sag(v):
        """몸통의 축에 대해 앞으로 흔들린 각도 (아래를 향한 마디, 앞이 +)."""
        return np.degrees(np.arctan2(v @ fwd, -(v * tu).sum(1)))

    # 목의 기울기: 일곱째 목뼈에서 고리뼈와 뒤통수뼈의 관절로 가는 선이 수직에서 앞으로 기운 각도.
    neck = J["skull"] - J["c7"]
    neck_lean = np.degrees(np.arctan2(neck @ fwd, neck @ UP))
    # 허리의 굽힘: 골반의 가운데에서 등뼈의 가운데(가슴 아래)까지와 그 위에서 일곱째 목뼈까지의 앞뒤 각도의 차이.
    # 클수록 허리가 앞으로 꺾여(젖혀져) 배가 나오고 엉덩이가 뒤로 빠진다.
    out = {"trunk_lean_mean": float(lean.mean()), "trunk_lean_range": float(np.ptp(lean)),
           "neck_lean_mean": float(neck_lean.mean()),
           "trunk_lean_lat_mean": float(lean_lat.mean()), "trunk_lean_lat_range": float(np.ptp(lean_lat))}
    if "mid" in J:
        low, up_ = J["mid"] - mid_hip, J["c7"] - J["mid"]
        out["lumbar_mean"] = float((np.degrees(np.arctan2(up_ @ fwd, up_ @ UP))
                                    - np.degrees(np.arctan2(low @ fwd, low @ UP))).mean())
    if "pelvis_fwd" in J:
        pf = J["pelvis_fwd"]
        out["pelvis_tilt_mean"] = float(np.degrees(np.arcsin(np.clip(-pf[:, 2], -1, 1))).mean())  # 앞이 내려가면 +
    if head_fwd is not None:
        hp = np.degrees(np.arcsin(np.clip(-head_fwd[:, 2], -1, 1)))  # 아래를 보면 +
        hy = np.degrees(np.arctan2(head_fwd @ lat, head_fwd @ fwd))
        out.update(head_pitch_mean=float(hp.mean()), head_pitch_range=float(np.ptp(hp)),
                   head_yaw_mean=float(hy.mean()), head_yaw_range=float(np.ptp(hy)))
    per = {}
    for sd, sg in (("L", 1), ("R", -1)):
        th, sh = J["knee" + sd] - J["hip" + sd], J["ankle" + sd] - J["knee" + sd]
        ua, fa = J["el" + sd] - J["sh" + sd], J["wr" + sd] - J["el" + sd]
        knee = ang(th, sh)
        elbow = ang(ua, fa)
        hs = sag(th)
        ss = sag(ua)
        # 위팔이 몸통의 옆면에서 바깥으로 벌어진 각도: 몸통의 축과 앞뒤 축이 이루는 면에서 잰다.
        side = np.degrees(np.arctan2(sg * (ua @ lat), -(ua * tu).sum(1)))
        foot_z = np.minimum(J["ankle" + sd][:, 2] - 0.0, J["ball" + sd][:, 2])
        contact = foot_z < foot_z.min() + 0.02
        per[sd] = dict(knee=knee, elbow=elbow, hs=hs, ss=ss, side=side, contact=contact,
                       ax=J["ankle" + sd] @ lat, kx=J["knee" + sd] @ lat)
    L, R = per["L"], per["R"]
    out.update(knee_max=float(max(L["knee"].max(), R["knee"].max())),
               knee_min=float(min(L["knee"].min(), R["knee"].min())),
               knee_mean=float((L["knee"].mean() + R["knee"].mean()) / 2),
               elbow_min=float(min(L["elbow"].min(), R["elbow"].min())),
               elbow_max=float(max(L["elbow"].max(), R["elbow"].max())),
               elbow_mean=float((L["elbow"].mean() + R["elbow"].mean()) / 2),
               arm_abduction_mean=float((L["side"].mean() + R["side"].mean()) / 2),
               arm_abduction_max=float(max(L["side"].max(), R["side"].max())))
    # 튐: 관절의 가속도(m/s²)의 가장 큰 값. 고리 동작은 이음매를 넘어서 잰다. 원본보다 크게 튀면 손질이 만든 것이다.
    def acc(p):
        q = np.vstack([p[-1:], p, p[:1]]) if (kind == "cycle" and wrap) else p
        return np.linalg.norm(q[2:] - 2 * q[1:-1] + q[:-2], axis=1) * FPS ** 2
    if len(J["pelvis"]) > 3:
        jk = {nm: float(np.percentile(acc(J[nm]), 98))
              for nm in ("kneeL", "kneeR", "ankleL", "ankleR", "wrL", "wrR", "skull", "pelvis")}
        out["accel_p98_max"] = max(jk.values())
        out["accel_p98_worst"] = max(jk, key=jk.get)
    # 어깨관절(위팔뼈 머리)이 목의 뿌리(일곱째 목뼈)에서 몸통의 축을 따라 얼마나 아래에 있는지. 쉬는 자세(A 자세의
    # 사진)에 대한 차이(shoulder_height_rel)가 +이면 어깨를 으쓱한 것이다.
    shr = (((J["shL"] - J["c7"]) * tu).sum(1) + ((J["shR"] - J["c7"]) * tu).sum(1)) / 2
    out["shoulder_height_cm"] = float(100 * shr.mean())
    if kind == "cycle":
        kc = [p["knee"][p["contact"]] for p in (L, R) if p["contact"].any()]
        out.update(knee_contact=float(np.mean([k.mean() for k in kc])) if kc else None,
                   hip_sag_range=float((np.ptp(L["hs"]) + np.ptp(R["hs"])) / 2),
                   shoulder_sag_range=float((np.ptp(L["ss"]) + np.ptp(R["ss"])) / 2),
                   arm_leg_corr=float((np.corrcoef(L["ss"], L["hs"])[0, 1] + np.corrcoef(R["ss"], R["hs"])[0, 1]) / 2),
                   step_width_cm=float(100 * (L["ax"][L["contact"]].mean() - R["ax"][R["contact"]].mean())),
                   ankle_gap_min_cm=float(100 * (L["ax"] - R["ax"]).min()),
                   knee_gap_min_cm=float(100 * (L["kx"] - R["kx"]).min()),
                   pelvis_bob_cm=float(100 * np.ptp(mid_hip[:, 2])),
                   pelvis_sway_cm=float(100 * np.ptp(mid_hip @ lat)))
        # 걸음새의 성별 신호: 앞에서 본 옆 흔들림이 골반보다 어깨에서 크면 남성의 걸음으로, 골반이 디딘 다리 쪽으로 크게
        # 기울고 돌면 여성의 걸음으로 읽힌다(Mather & Murdoch 1994, Johnson & Tassinary 2005, Smith 2002).
        hv = J["hipL"] - J["hipR"]
        hz = hv @ UP
        out.update(shoulder_sway_cm=float(100 * np.ptp(((J["shL"] + J["shR"]) / 2) @ lat)),
                   pelvis_list_range=float(np.ptp(np.degrees(np.arctan2(hz, np.linalg.norm(hv - hz[:, None] * UP, axis=1))))),
                   pelvis_rot_range=float(np.ptp(np.degrees(np.unwrap(np.arctan2(hv @ fwd, hv @ lat))))))
        out["sway_ratio"] = out["shoulder_sway_cm"] / max(out["pelvis_sway_cm"], 1e-6)
        # 손목이 어깨관절보다 앞뒤로 간 거리(팔 길이에 대한 비). 앞끝과 뒤끝은 가장 앞, 가장 뒤의 5%의 프레임의 중앙값.
        fr_, bk_ = [], []
        for sd in "LR":
            arm = np.median(np.linalg.norm(J["el" + sd] - J["sh" + sd], axis=1)
                            + np.linalg.norm(J["wr" + sd] - J["el" + sd], axis=1))
            w = (J["wr" + sd] - J["sh" + sd]) @ fwd / arm
            lo, hi = np.percentile(w, 5), np.percentile(w, 95)
            fr_.append(float(np.median(w[w >= hi])))
            bk_.append(float(np.median(w[w <= lo])))
        f_, b_ = np.mean(fr_), np.mean(bk_)
        out.update(wrist_front_rel=float(f_), wrist_back_rel=float(b_), wrist_swing_rel=float(f_ - b_),
                   wrist_back_share=float(-b_ / max(f_ - b_, 1e-6)))
    if kind == "idle":
        mid_ank = (J["ankleL"] + J["ankleR"]) / 2
        f = lambda p: float(100 * ((p - mid_ank) @ fwd).mean())
        sup = (L["knee"] <= R["knee"])[:, None]
        out.update(knee_support_mean=float(np.minimum(L["knee"], R["knee"]).mean()),
                   knee_free_max=float(np.maximum(L["knee"], R["knee"]).max()),
                   plumb_knee_support_cm=f(np.where(sup, J["kneeL"], J["kneeR"])))
        out.update(plumb_head_cm=f(J["skull"]), plumb_c7_cm=f(J["c7"]), plumb_shoulder_cm=f((J["shL"] + J["shR"]) / 2),
                   plumb_hip_cm=f(mid_hip), plumb_knee_cm=f((J["kneeL"] + J["kneeR"]) / 2),
                   stance_width_cm=float(100 * ((J["ankleL"] - J["ankleR"]) @ lat).mean()))
        if com is not None:
            out["com_ahead_cm"] = f(com)
    if rest is not None:
        for kk in ("shoulder_height_cm", "trunk_lean_mean", "neck_lean_mean", "pelvis_tilt_mean", "lumbar_mean", "plumb_head_cm", "plumb_hip_cm", "plumb_knee_cm", "plumb_knee_support_cm", "plumb_c7_cm", "com_ahead_cm"):
            if kk in out and kk in rest:
                out[kk.replace("_mean", "").replace("_cm", "") + "_rel"] = out[kk] - rest[kk]
    return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in out.items()}
