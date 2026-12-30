"""down.py: 팔을 내린 쉬는 자세로 몸을 묶는다. 서 있기와 걷기는 팔을 내린 채 움직이므로, 그 자세에서 묶으면 어깨가 덜 찌그러진다.

쓰는 법: python3 pipeline/body/down.py pipeline/body/lady.json <작업 폴더>   (bones.py를 먼저 돌린다)
결과: <작업 폴더>/down.npz (팔을 내린 점, 그 자세의 뼈(세계 좌표의 4x4)), down.jpg (팔을 내린 그림과 겹친 것), down-views.jpg (앞, 옆, 뒤)

1. 팔을 내린 그림(pictures.down)에서 어깨, 팔꿈치, 손목을 잰다. 축척과 가로의 가운데는 앞 그림과 같은 방법(키와 목의 가운데)으로 잡는다.
2. 빗장뼈를 돌려 어깨관절을 그림의 어깨에, 위팔과 아래팔을 그림의 방향으로 돌린다. 앞뒤의 각도는 0으로 둔다(서 있기의 동작이 정한다).
   두 팔의 각은 평균한다(몸은 좌우가 같다). 아래팔은 축으로 돌려 손바닥이 넓적다리를 보게 한다.
3. 팔을 내린 몸은 바탕 메시에서 바로 만든다(from_template). 바탕 메시는 팔을 45도쯤 내린 자세라, T 자세를 거쳐 85도를 내리면
   어깨가 판처럼 찢어지지만, 바탕에서 35도만 내리면 덜 찌그러진다. T 자세에서 윤곽에 맞춘 차이와 다리를 늘인 차이는 그 위에 더한다.
4. 앞 그림의 윤곽에 어깨와 팔의 바깥쪽을 맞춘다. 팔과 몸통 사이에는 그림에 틈이 없어서 안쪽은 맞추지 않는다.
5. 손이 넓적다리에 들어가면 아래팔을 바깥으로 더 벌리고(clear), 남은 곳은 높이마다 단면을 잘라 안팎을 세어 바깥으로 밀어낸다(push).
6. 겨드랑이의 빈틈을 메운다(close). 바탕에서 팔을 내리면 겨드랑이 꼭대기는 얇은 막으로만 이어지고, 그 아래로 가슴 옆에서 다시 닿을 때까지
   팔과 몸통 사이에 1.5~1.8 cm의 틈이 남아 앞과 뒤에서 구멍처럼 보였다(사용자: "겨드랑이 찌그러졌고", 12-27). 팔을 내린 그림에서는 팔 안쪽이 겨드랑이 바로 아래부터 몸통에 붙어 있다.
"""
import os, sys, io, contextlib
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd, sparse
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(__file__))
import common as C
import skull as SK
import see as SEE
from shape import rot, laplacian, normals, render, march, Template
import shape as SH
from scipy.spatial.transform import Rotation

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
    head = SK.reuse_head(cfg); tp = Template.of(cfg)
    names = [str(n) for n in bn["names"]]; parent = bn["parent"]; rest = bn["rest"]; V = sh["v"]; tris = sh["tris"]
    img = np.asarray(Image.open(C.at(cfg["pictures"]["down"])).convert("RGB")); mask = SEE.silhouette(img, cfg["see"]["shadow"])
    body = mask & ~SEE.hair(img, SEE.model_file(os.path.join(out, "models"), "selfie_multiclass.tflite", SEE.SEG_URL))   # 머리카락을 뺀 몸: 어깨 위의 윤곽
    cal = calibrate(img, mask, float(see["height"]), float(see["floor"]))
    pm = os.path.join(out, "models", "pose_landmarker_heavy.task"); J = SEE.pose(img, pm)
    P = {k: np.array([*C.to_model("front", u, v, cal)]) for k, (u, v, vis) in J.items()}       # (x, z)
    idx = {n: i for i, n in enumerate(names)}; Rl = {}
    T = {r[0]: float(r[2]) for r in see["joints"]}                # 앞 그림(T 자세)에서 MediaPipe의 어깨와 어깨관절(위팔의 머리)의 높이 차이를 그대로 쓴다
    off = np.mean([rest[idx["upper_arm." + s]][2, 3] - T["front:shoulder." + s] for s in SIDES])
    print("어깨관절은 MediaPipe의 어깨보다 %.1f mm 아래에 있다 (T 자세의 앞 그림)" % (-off * 1000))
    ang = {}
    for s in SIDES:
        sh_p = np.array([P["shoulder." + s][0], 0, P["shoulder." + s][1]]); el = np.array([P["elbow." + s][0], 0, P["elbow." + s][1]]); wr = np.array([P["wrist." + s][0], 0, P["wrist." + s][1]])
        up = el - sh_p; fo = wr - el
        ang[s] = [np.degrees(np.arctan2(abs(up[0]), -up[2])), np.degrees(np.arctan2(abs(fo[0]), -fo[2])), sh_p[2] + off]
        print("%s: 그림에서 위팔이 아래에서 %.1f도 벌어짐, 아래팔 %.1f도" % (s, ang[s][0], ang[s][1]))
    if D["symmetric"]:                                              # 몸은 좌우가 같다: 두 팔의 평균 (Claude가 정한 결정)
        avg = list(np.mean([ang[s] for s in SIDES], 0)); ang = {s: list(avg) for s in SIDES}
    B = D.get("shoulder"); sy = B["joint"][1] if B else None
    s_all = arm_weight(bn, names); torso_t = tris[(s_all[tris] < 0.05).all(1) & tp.body[tris].all(1)]
    hand_w = np.zeros(len(V))
    for k in range(4): hand_w += np.where(np.isin(bn["j"][:, k], [i for i, m in enumerate(names) if m.split(".")[0] in ("hand", "thumb", "index", "middle", "ring", "pinky")]), bn["w"][:, k], 0)
    for s in SIDES:
        Rl, G, tw = set_arm(names, parent, rest, idx, Rl, s, *ang[s], D["elbow"], D["fingers"], sy)
        side = np.array([n.endswith("." + s) for n in names])
        hv = np.nonzero((hand_w > 0.5) & tp.body & (V[:, 0] * (1 if s == "L" else -1) > 0))[0]
        def depth(extra):
            R2, G2, _ = set_arm(names, parent, rest, idx, Rl, s, ang[s][0], ang[s][1] + extra, ang[s][2], D["elbow"], D["fingers"], sy)
            with contextlib.redirect_stdout(io.StringIO()): V2 = from_template(cfg, tp, head, see, sh, names, rest, G2)
            r = inside_points(V2, torso_t, hv, D["push"]["step"]); return max([d for _, d in r], default=-1.0)
        d0 = depth(0.0); lo, hi = 0.0, D["clear"]["max"]
        if d0 > 0:
            for _ in range(D["clear"]["steps"]):
                mid = (lo + hi) / 2; lo, hi = (lo, mid) if depth(mid) <= 0 else (mid, hi)
        extra = hi if d0 > 0 else 0.0
        ang[s][1] += extra; Rl, G, tw = set_arm(names, parent, rest, idx, Rl, s, *ang[s], D["elbow"], D["fingers"], sy)
        print("%s: 손이 넓적다리에 %.1f mm 들어가서 아래팔을 %.1f도 더 벌림 → 위팔 %.1f도, 아래팔 %.1f도, 손바닥이 넓적다리를 보게 아래팔을 %.1f도 돌림, 어깨관절 높이 %.3f → %.3f m"
              % (s, max(d0, 0) * 1000, extra, ang[s][0], ang[s][1], np.degrees(tw), rest[idx["upper_arm." + s]][2, 3], G[idx["upper_arm." + s]][2, 3]))
    Vd = from_template(cfg, tp, head, see, sh, names, rest, G); V_bind = Vd.copy()
    Vd, info = fit_front(Vd, tris, tp, head, bn, names, body, cal, D, SH.neck_pin(head, cfg["shape"]["fit"]))
    if B: Vd = side_arm(Vd, tris, tp, bn, names, B, SH.neck_pin(head, cfg["shape"]["fit"]))
    Vd, pen = push_out(Vd, tris, tp, bn, names, D, min(G[idx["upper_arm." + s]][2, 3] for s in SIDES))
    if "close" in D: Vd = close_pit(Vd, tris, tp, bn, names, D, G)          # 밀어내기 뒤에 둔다: 앞에 두면 밀어내기가 팔 전체를 옮겨 틈이 10~13 mm 다시 벌어졌다
    npl = cfg["shape"]["fit"].get("no_pull", {})
    if npl.get("down_again"):                  # 바탕의 젖꼭지는 작은 면이라 T 자세에서 덮은 면이 팔을 내리며 다시 접혔다(꺾인 각 85 → 125도, 12-27): 팔을 내린 몸에도 같은 덮개를 씌운다
        nip, allp = SH.bust_sets(cfg, tp); Vd = SH.round_bust(Vd, tris, nip, allp, npl)
    Lf = cfg["shape"]["fit"].get("lift_fold")
    if Lf:                                     # 덮개를 다시 씌우면 shape.py에서 올린 가슴 밑 주름이 도로 내려온다(12-27): 팔을 내린 몸에서도 다시 올린다.
        nip, allp = SH.bust_sets(cfg, tp); m = allp & (sh["fitted"][:, 1] < -0.10)   # 앞 그림의 컵 아래 끝은 T 자세의 높이라서, 가슴 앞면이 팔을 내리며 오르내린 만큼 옮겨 쓴다
        dz = float(np.median(Vd[m, 2] - sh["fitted"][m, 2])); front = np.asarray(Image.open(C.at(cfg["pictures"]["front"])).convert("RGB"))
        print("팔을 내린 몸의 가슴 앞면이 T 자세보다 %.1f mm 높다" % (dz * 1000))
        Vd = SH.lift_fold(Vd - [0, 0, dz], tris, tp, see, front, Lf) + [0, 0, dz]
    if D.get("arm_fit"): Vd, V_bind, G = arm_fit(Vd, V_bind, G, bn, names, parent, rest, Rl, D["arm_fit"], tris)
    if B: G = repivot(names, parent, G, idx, B)
    np.savez_compressed(os.path.join(out, "down.npz"), v=Vd, v_bind=V_bind, rest=G, cal=np.array(cal))
    check(Vd, tris, img, mask, cal, out)
    return Vd, G


def set_arm(names, parent, rest, idx, Rl, s, a_up, a_fo, shoulder_z, fwd=0.0, fingers=None, shoulder_y=None):
    """한쪽 팔의 쉬는 자세를 처음부터 놓는다: 빗장뼈로 어깨관절의 높이를, 위팔과 아래팔은 앞에서 본 각(아래에서 바깥으로 벌어진 도)으로,
    그다음 아래팔을 축으로 돌려 손바닥이 넓적다리를 보게 한다(반은 아래팔의 비틀림 뼈, 반은 손). 반환: 부모 기준의 회전들, 세계 자세, 돌린 각(라디안)"""
    mine = [idx[b + "." + s] for b in ("shoulder", "upper_arm", "forearm", "forearm_twist", "hand")]
    digits = [idx[n] for n in names if n.endswith("." + s) and n.split(".")[0] in ("thumb", "index", "middle", "ring", "pinky")]
    Rl = {k: v for k, v in Rl.items() if k not in mine and k not in digits}; G = fk(names, parent, rest, Rl); sg = 1 if s == "L" else -1
    c, ua, fa = mine[0], mine[1], mine[2]; t1 = rest[ua][:3, 3].copy(); t1[2] = shoulder_z
    if shoulder_y is not None: t1[1] = shoulder_y                                # 옆 그림에서 잰 어깨관절의 앞뒤 자리: 빗장뼈가 뒤로 돌며 어깨가 펴진다
    Rl[c] = aim(names, parent, rest, G, c, t1 - rest[c][:3, 3]); G = fk(names, parent, rest, Rl)
    for i, a, f in ((ua, a_up, 0.0), (fa, a_fo, fwd)):            # f: 앞으로 든 각(도). 아래팔만 든다(팔꿈치를 조금 굽힌다)
        r, q = np.radians(a), np.radians(f); d = np.array([sg * np.sin(r), 0, -np.cos(r)]) * np.cos(q) + np.array([0, -np.sin(q), 0])
        Rl[i] = aim(names, parent, rest, G, i, d); G = fk(names, parent, rest, Rl)
    tw = palm_angle(G, idx, s, fingers["pronate"] if fingers else 0.0)
    for i in mine[3:]:
        cur = G[parent[i]] @ (np.linalg.inv(rest[parent[i]]) @ rest[i])
        Rw = Rotation.from_rotvec(G[idx["hand." + s]][:3, 1] * palm_angle(G, idx, s, fingers["pronate"] if fingers else 0.0) * (0.5 if i == mine[3] else 1.0)).as_matrix()
        Rl[i] = cur[:3, :3].T @ Rw @ cur[:3, :3]; G = fk(names, parent, rest, Rl)
    if fingers: Rl, G = set_fingers(names, parent, rest, idx, Rl, G, s, fingers)
    return Rl, G, tw


def arm_fit(Vd, V_bind, G, bn, names, parent, rest, Rl, A, tris):
    """팔을 내린 몸에서 아래팔을 늘이고 손바닥을 줄인다(사용자, 12-30: "손목 위치는 훨신 위인데 손끝은 거의 비슷하니 손이 큰거같아").
    바탕의 손바닥은 손목 관절에서 가운뎃손가락의 첫 관절까지 10.0 cm로 길고(보통 8.5 cm), 아래팔은 23.1 cm로 짧았다(키 172 cm에서 보통 25 cm).
    forearm: 아래팔을 늘일 길이(m, 팔꿈치에서 0, 손목에서 전부), palm: 손바닥의 길이에 곱하는 몫, width: 손바닥의 너비에 곱하는 몫. 손가락은 크기를 두고 첫 관절과 함께 옮긴다.
    pose: 손의 새 자세(fingers와 같은 꼴: pronate, to). fingers를 바꾸면 겨드랑이와 몸통까지 다시 맞춰져서 점이 2 cm까지 움직였으므로, 다 맞춘 몸에서 손의 뼈만 돌린다.
    smooth: 손목 둘레를 펴는 횟수(times)와 손목에서 손의 축으로 잰 자리(from, m).
    점은 뼈의 가중치대로 섞어 옮겨서 손목과 손가락의 뿌리에 단이 지지 않는다"""
    idx = {n: i for i, n in enumerate(names)}; n = len(bn["j"]); out = []
    if A.get("pose"):
        G0 = fk(names, parent, rest, Rl); R2, G2 = dict(Rl), G0
        for s in SIDES:
            for b, f in (("forearm_twist", .5), ("hand", 1.0)): i = idx[b + "." + s]; G2 = rotate_bone(names, parent, rest, R2, G2, i, Rotation.from_rotvec(G2[idx["hand." + s]][:3, 1] * palm_angle(G2, idx, s, A["pose"]["pronate"]) * f).as_matrix())
            R2, G2 = set_fingers(names, parent, rest, idx, R2, G2, s, A["pose"])
        print("손의 자세를 바꾸기 전의 뼈 자리 차이 %.3f mm" % (np.abs(G - G0)[:, :3, 3].max() * 1000)); mine = np.isin(bn["j"], [i for i in range(len(names)) if np.abs(G2[i] - G0[i]).max() > 1e-9]) & (bn["w"] > 0); mine = mine.any(1)
        for V in (Vd, V_bind): q = skin(V[:n], bn["j"], bn["w"], G0, G2); V[:n][mine] = q[mine]
        G = G2
    G = G.copy()
    for V in (Vd, V_bind):
        V = V.copy(); base = V[:n].copy(); add = np.zeros((n, 3)); new = G.copy()
        for s in SIDES:
            E, W = G[idx["forearm." + s]][:3, 3], G[idx["hand." + s]][:3, 3]; a = W - E; L = np.linalg.norm(a); a /= L; h = G[idx["hand." + s]][:3, 1]
            b = G[idx["index.01." + s]][:3, 3] - G[idx["pinky.01." + s]][:3, 3]; b = b - (b @ h) * h; b /= np.linalg.norm(b); mid = (G[idx["middle.01." + s]][:3, 3] - W) @ b
            def palm(p): d = p - W; u = np.maximum(d @ h, 0); return A["forearm"] * a - (1 - A["palm"]) * u[..., None] * h - (1 - A["width"]) * np.clip(u / .03, 0, 1)[..., None] * ((d @ b) - mid)[..., None] * b
            for i, m in enumerate(names):
                if not m.endswith("." + s): continue
                k = m.split(".")[0]; w = np.where(bn["j"] == i, bn["w"], 0).sum(1)
                if k in ("forearm", "forearm_twist"): t = np.clip((base - E) @ a / L, 0, 1); add += (w * t)[:, None] * A["forearm"] * a; new[i][:3, 3] += np.clip((G[i][:3, 3] - E) @ a / L, 0, 1) * A["forearm"] * a
                elif k == "hand": add += w[:, None] * palm(base); new[i][:3, 3] += A["forearm"] * a
                elif k in ("thumb", "index", "middle", "ring", "pinky"): d = palm(G[idx[k + ".01." + s]][:3, 3][None])[0]; add += w[:, None] * d; new[i][:3, 3] += d
            if V_bind is not None and len(out) == 0: print("%s: 아래팔 %.1f → %.1f cm, 손목~가운뎃손가락 첫 관절 %.1f → %.1f cm (파일의 축척)" % (s, L * 100, np.linalg.norm(new[idx["hand." + s]][:3, 3] - new[idx["forearm." + s]][:3, 3]) * 100, np.linalg.norm(G[idx["middle.01." + s]][:3, 3] - W) * 100, np.linalg.norm(new[idx["middle.01." + s]][:3, 3] - new[idx["hand." + s]][:3, 3]) * 100))
        V[:n] = base + add
        if A.get("smooth"):                                                        # 손바닥을 줄이면 엄지 두덩의 모서리가 더 서므로, 손목 둘레만 매끈하게 편다
            lo, hi = A["smooth"]["from"]; e = np.vstack([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]); e = np.unique(np.sort(e[(e < n).all(1)], 1), axis=0); deg = np.maximum(np.bincount(e.ravel(), minlength=n), 1)[:, None]
            for s in SIDES:
                M = new[idx["hand." + s]]; arm = np.where(np.isin(bn["j"], [idx[b + "." + s] for b in ("forearm", "forearm_twist", "hand")]), bn["w"], 0).sum(1); u = (V[:n] - M[:3, 3]) @ M[:3, 1]; w = np.clip(np.minimum(u - lo, hi - u) / ((hi - lo) / 3), 0, 1) * np.clip(arm * 2 - 1, 0, 1)
                for k in range(A["smooth"]["times"]):
                    for f in (.5, -.52): m = np.zeros((n, 3)); np.add.at(m, e[:, 0], V[e[:, 1]]); np.add.at(m, e[:, 1], V[e[:, 0]]); V[:n] += f * (m / deg - V[:n]) * w[:, None]
        out.append(V)
    return out[0], out[1], new


def rotate_bone(names, parent, rest, Rl, G, i, Rw):
    """뼈 i를 세계 기준의 회전 Rw만큼 (자기 머리를 중심으로) 더 돌린다"""
    cur = G[i][:3, :3]; L0 = Rl.get(i, np.eye(3))
    Rl[i] = L0 @ (cur.T @ Rw @ cur); return fk(names, parent, rest, Rl)


def set_fingers(names, parent, rest, idx, Rl, G, s, Fg):
    """손가락을 쉬는 모양으로 굽히고 모은다 (팔을 내린 그림의 손: 손가락이 모여 가볍게 쥔 듯 굽고, 엄지는 검지 옆을 따라 내려온다).
    굽히는 축은 손가락과 손바닥의 법선에 직각이다. 손바닥은 넓적다리를 본다(palm_angle)"""
    sg = 1 if s == "L" else -1; P = lambda b: G[idx[b + "." + s]][:3, 3]
    ha = G[idx["hand." + s]][:3, 1]; knu = P("index.01") - P("pinky.01")
    npm = np.cross(ha, knu); npm /= np.linalg.norm(npm)
    if npm @ np.array([-sg, 0, 0]) < 0: npm = -npm                                  # 손바닥 쪽: 몸의 가운데
    if "to" in Fg:
        # 마디마다 방향을 손의 축에서 잰 각(도)으로 바로 정한다: [검지 쪽으로 벌어진 각, 손바닥 쪽으로 굽은 각(손의 축에서 잰 값, 마디마다 쌓은 값이 아니다)].
        # 바탕 메시의 손가락은 이미 굽고 벌어져 있어서, 거기에 각도를 더하는 방식(curl)으로는 뿌리에서 한꺼번에 꺾이고 엄지가 손끝에 닿았다
        rad = knu - (knu @ ha) * ha; rad /= np.linalg.norm(rad)
        for f, segs in Fg["to"].items():
            for j, (sp, fl) in enumerate(segs):
                i = idx["%s.0%d.%s" % (f, j + 1, s)]; d = G[i][:3, 1]; e, q = np.radians(sp), np.radians(fl)
                g = np.cos(q) * (np.cos(e) * ha + np.sin(e) * rad) + np.sin(q) * npm; k = np.cross(d, g); n = np.linalg.norm(k)
                if n > 1e-9: G = rotate_bone(names, parent, rest, Rl, G, i, Rotation.from_rotvec(k / n * np.arctan2(n, d @ g)).as_matrix())
        return Rl, G
    mid = G[idx["middle.01." + s]][:3, 1]
    for f in ("index", "middle", "ring", "pinky"):
        i1 = idx[f + ".01." + s]; d = G[i1][:3, 1]
        dp = d - (d @ npm) * npm; mp = mid - (mid @ npm) * npm                      # 손바닥 면에서 가운뎃손가락 쪽으로 모은다
        ang = np.arctan2(np.cross(dp, mp) @ npm, dp @ mp) * Fg["close"]
        G = rotate_bone(names, parent, rest, Rl, G, i1, Rotation.from_rotvec(npm * ang).as_matrix())
        for j, a in enumerate(Fg["curl"][f]):
            i = idx["%s.0%d.%s" % (f, j + 1, s)]; d = G[i][:3, 1]; k = np.cross(d, npm); k /= np.linalg.norm(k)
            G = rotate_bone(names, parent, rest, Rl, G, i, Rotation.from_rotvec(k * np.radians(a)).as_matrix())
    t1 = idx["thumb.01." + s]; d = G[t1][:3, 1]; goal = d * (1 - Fg["thumb_adduct"]) + ha * Fg["thumb_adduct"]; goal /= np.linalg.norm(goal)
    k = np.cross(d, goal); G = rotate_bone(names, parent, rest, Rl, G, t1, Rotation.from_rotvec(k / max(np.linalg.norm(k), 1e-9) * np.arccos(np.clip(d @ goal, -1, 1))).as_matrix())
    for j, a in enumerate(Fg["thumb_curl"]):
        i = idx["thumb.0%d.%s" % (j + 1, s)]; d = G[i][:3, 1]; to = P("index.02") - G[i][:3, 3]; to = to - (to @ d) * d
        k = np.cross(d, to / max(np.linalg.norm(to), 1e-9)); G = rotate_bone(names, parent, rest, Rl, G, i, Rotation.from_rotvec(k * np.radians(a)).as_matrix())
    return Rl, G


def inside_points(V, torso_t, a, step):
    """점 a 가운데 몸통이나 다리의 단면 안에 든 점과 그 깊이(m): [(점, 깊이)], 단면 위의 가장 가까운 점까지의 거리"""
    res = []
    for z in np.arange(V[a, 2].min(), V[a, 2].max() + step, step):
        m = a[np.abs(V[a, 2] - z) <= step / 2]
        if not len(m): continue
        ins, cp = slice_inside(V, torso_t, z, V[m, :2])
        res += [(v, float(np.linalg.norm(c - V[v, :2])), c) for v, i_, c in zip(m, ins, cp) if i_]
    return [(v, d) for v, d, _ in res] if False else [(v, d) for v, d, c in res]


def palm_angle(G, idx, s, pronate=0.0):
    """손의 축을 중심으로, 손가락 관절의 줄(검지 → 새끼손가락)이 뒤(+y)를 보려면 더 돌아야 하는 각(라디안). 그러면 손바닥이 넓적다리를 본다.
    pronate(도)만큼 더 돌리면 손바닥이 뒤쪽으로 비스듬히 돈다. 엄지는 바탕 메시에서 손바닥 앞으로 마주 보게 놓여 있어서 기준으로 쓰지 않는다"""
    sg = 1 if s == "L" else -1; a = G[idx["hand." + s]][:3, 1]; k = G[idx["pinky.01." + s]][:3, 3] - G[idx["index.01." + s]][:3, 3]
    kp = k - (k @ a) * a; e = np.radians(pronate); t = np.array([sg * np.sin(e), np.cos(e), 0.0]); t = t - (t @ a) * a
    return float(np.arctan2(np.cross(kp, t) @ a, kp @ t))


def repivot(names, parent, G, idx, B):
    """팔을 내린 몸은 그대로 두고 위팔 관절만 어깨뼈의 관절오목 자리(joint, m)로 옮긴다. 팔꿈치부터 아래의 자리는 그대로다.
    바탕의 관절은 T 자세에서 팔의 축보다 2.2 cm 아래에 있어서, 팔을 내리면 어깨 꼭대기에서 8 cm 아래(보통 5 cm)로 갔다. 그 자리에서 팔을 흔들면
    어깨의 둥근 살이 겨드랑이 높이를 축으로 앞뒤로 밀려서, 팔이 어깨에 매달린 것이 아니라 옆구리에 붙은 것처럼 보였다(사용자, 12-28)"""
    G = G.copy()
    for s, sg in (("L", 1), ("R", -1)):
        i = idx["upper_arm." + s]; old = G[i][:3, 3].copy(); G[i][:3, 3] = np.array(B["joint"]) * [sg, 1, 1]
        print("%s: 위팔 관절 (%.3f, %.3f, %.3f) → (%.3f, %.3f, %.3f) m" % (s, *old, *G[i][:3, 3]))
    return G


def side_arm(V, tris, tp, bn, names, B, neck):
    """옆 그림(팔을 내린 것)에서 읽은 팔의 앞선과 뒷선(edges: [높이, 앞 y, 뒤 y] m)에 팔의 앞뒤 자리와 두께를 맞춘다.
    앞 그림의 윤곽은 팔의 좌우만 정하므로, 옆에서 본 팔은 바탕 메시대로 3.5 cm 앞에 달려 있었다. 옮긴 거리는 메시 위에서 매끄럽게 편다"""
    E = np.array(B["edges"], float); E = E[np.argsort(E[:, 0])]; E[:, 1:] = np.stack([np.polyval(np.polyfit(E[:, 0] - E[0, 0], E[:, c], 4), E[:, 0] - E[0, 0]) for c in (1, 2)], 1); n = len(V); dy = np.zeros(n); wt = np.zeros(n); z = V[:, 2]
    arm = arm_weight(bn, names, shoulder=False); info = []
    for s, sg in (("L", 1), ("R", -1)):
        aw = arm_weight(bn, names, s, shoulder=False); at = tris[(aw[tris] > 0.5).all(1)]; cur = []
        for h in E[:, 0]:
            sec = section(V, at, h).reshape(-1, 2); cur.append((sec[:, 1].min(), sec[:, 1].max()))
        cur = np.array(cur); info.append(cur.copy()); fit = lambda y: np.polyval(np.polyfit(E[:, 0] - E[0, 0], y, 4), E[:, 0] - E[0, 0])      # 높이마다 읽은 값의 잔물결이 살에 가로 주름으로 남지 않게 한다
        cur = np.stack([fit(cur[:, 0]), fit(cur[:, 1])], 1)
        a, b = np.interp(z, E[:, 0], cur[:, 0]), np.interp(z, E[:, 0], cur[:, 1]); A, Bk = np.interp(z, E[:, 0], E[:, 1]), np.interp(z, E[:, 0], E[:, 2])
        k = np.where(z < E[0, 0], 1.0, (Bk - A) / np.maximum(b - a, 1e-6)); m = (aw > 0.02) & tp.body
        dy[m] = ((A + Bk) / 2 + (V[:, 1] - (a + b) / 2) * k - V[:, 1])[m]; wt[m] = np.clip((aw[m] - 0.3) / 0.4, 0, 1)
    L = laplacian(n, tris); LL = (L.T @ L).tocsc()
    far = tp.body & (np.abs(V[:, 0]) < B["fade_x"]) | ~tp.body | (neck > 0.02)
    A = sparse.diags(wt); rhs = wt * dy
    Dn = splu((LL * B["smooth"] + A + sparse.diags(far * 100.0) + sparse.identity(n) * 1e-6).tocsc()).solve(rhs)
    print("팔을 옆 그림의 앞선과 뒷선에 맞춤(왼팔, 높이: 앞/뒤 cm 전 → 그림): " + ", ".join("%.2f: %.1f/%.1f → %.1f/%.1f" % (e[0], c[0] * 100, c[1] * 100, e[1] * 100, e[2] * 100) for e, c in zip(E, info[0])))
    V = V.copy(); V[:, 1] += Dn; return V


def affine(f):
    """x → c + (x - x0) @ M.T 꼴의 함수에서 (M, b): f(x) = M x + b"""
    b = f(np.zeros((1, 3)))[0]; return (f(np.eye(3)) - b).T, b


def polar(M):
    U, _, Wt = np.linalg.svd(M); R = U @ Wt
    bad = np.linalg.det(R) < 0
    if np.any(bad): U = U.copy(); U[bad, :, -1] *= -1; R[bad] = U[bad] @ Wt[bad]
    return R


def from_template(cfg, tp, head, see, sh, names, rest, G):
    """팔을 내린 몸을 바탕 메시에서 바로 만든다. 바탕 메시는 팔을 45도쯤 내린 자세라, T 자세(shape.py)를 거쳐 85도를 내리지 않고
    바탕에서 35도만 내리면 어깨가 덜 찌그러진다. 마디마다 바탕 → T 자세의 변환(shape.pose)에 T 자세 → 팔을 내린 자세의 뼈의 변환을 이어 붙이고,
    shape.pose와 같은 가중치로 섞는다. 윤곽에 맞춘 차이(fitted - posed)는 점마다 섞은 회전으로 돌려서 더하고, 다리를 늘인 차이는 그대로 더한다."""
    idx = {n: i for i, n in enumerate(names)}; X = G @ np.linalg.inv(rest)        # 뼈마다 T 자세 → 팔을 내린 자세
    T = SH.targets(see, cfg); floor = float(see["floor"]); fz = SH.vertical(tp, head, T, floor)[0]
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()): _, used, _, seg = SH.pose(tp, head, T, see, floor, cfg["shape"]["toe_out"])
    V0 = tp.v; base = V0.copy(); base[:, 2] = fz(V0[:, 2]); n = len(V0)
    acc = np.zeros_like(V0); acc_T = np.zeros_like(V0); Racc = np.zeros((n, 3, 3)); wsum = np.zeros(n)
    app = lambda M4, x: x @ M4[:3, :3].T + M4[:3, 3]
    for s in SIDES:
        Xu, Xf, Xt, Xh, Xc = (X[idx[b + "." + s]] for b in ("upper_arm", "forearm", "forearm_twist", "hand", "shoulder"))
        Mu, _ = affine(seg["up." + s]); Ru_T = polar(Mu[None])[0]
        half_T = Rotation.from_rotvec(Rotation.from_matrix(Ru_T).as_rotvec() * 0.5).as_matrix()
        Ru_d = Xu[:3, :3] @ Ru_T; half_d = Rotation.from_rotvec(Rotation.from_matrix(Ru_d).as_rotvec() * 0.5).as_matrix()
        s0 = tp.head("upperarm01." + s); st_d = app(Xu, used["shoulder." + s][None])[0]
        parts = {"up": (tp.weight(("upperarm",), s), lambda x: app(Xu, seg["up." + s](x)), seg["up." + s], Xu[:3, :3]),
                 "fo": (tp.weight(("lowerarm01",), s), lambda x: app(Xf, seg["fo." + s](x)), seg["fo." + s], Xf[:3, :3]),
                 "fw": (tp.weight(("lowerarm02",), s), lambda x: app(Xt, seg["fo." + s](x)), seg["fo." + s], Xt[:3, :3]),
                 "ha": (tp.weight(("wrist", "metacarpal"), s), lambda x: app(Xh, seg["ha." + s](x)), seg["ha." + s], Xh[:3, :3]),
                 "sh": (tp.weight(("shoulder01",), s), lambda x: st_d + (x - s0) @ half_d.T, seg["sh." + s], half_d @ half_T.T),
                 "cl": (tp.weight(("clavicle",), s), lambda x: app(Xc, x), lambda x: x, Xc[:3, :3])}
        for k, f in enumerate(("thumb", "index", "middle", "ring", "pinky")):        # 손가락은 마디마다 그 뼈를 따른다
            for j in (1, 2, 3):
                Xg = X[idx["%s.0%d.%s" % (f, j, s)]]
                parts["f%d%d" % (k, j)] = (tp.weight(("finger%d-%d" % (k + 1, j),), s), (lambda Xg: lambda x: app(Xg, seg["ha." + s](x)))(Xg), seg["ha." + s], Xg[:3, :3])
        for k, g in (("th", ("upperleg",)), ("sn", ("lowerleg",)), ("ft", ("foot", "toe"))):       # 다리는 T 자세 그대로
            parts[k] = (tp.weight(g, s), seg[k + "." + s], seg[k + "." + s], np.eye(3))
        for k, (w, f_d, f_T, R) in parts.items():
            src = base if k == "cl" else V0
            acc += w[:, None] * f_d(src); acc_T += w[:, None] * f_T(src); Racc += w[:, None, None] * R; wsum += w
    keep = 1 - np.clip(wsum, 0, 1); Racc += keep[:, None, None] * np.eye(3)
    P_d = base * keep[:, None] + acc; P_T = base * keep[:, None] + acc_T
    w = SH.neck_pin(head, cfg["shape"]["fit"]); body = tp.body
    P_d = P_d * (1 - w[:, None]) + head.v * w[:, None]; P_T = P_T * (1 - w[:, None]) + head.v * w[:, None]
    P_d[~body] = head.v[~body]; P_T[~body] = head.v[~body]
    print("바탕에서 다시 만든 T 자세와 shape.py의 T 자세의 차이: 최대 %.3f mm" % (np.abs(P_T - sh["posed"]).max() * 1000))
    R = polar(Racc * (1 - w[:, None, None]) + np.eye(3) * w[:, None, None])
    Dfit = sh["fitted"] - sh["posed"]; Dleg = sh["v"] - sh["fitted"]
    L = cfg["down"].get("shoulder_lift"); drop = np.zeros_like(Dfit)
    if L:                                                          # T 자세 그림은 팔을 들어 어깨가 솟아 있다: 어깨 둘레가 통째로 올라간 몫은 자세이지 몸의 모양이 아니다 (12-27)
        P0 = sh["posed"]; ax = np.abs(P0[:, 0]); x0, x1, z0 = L["measure"]
        m = body & (ax > x0) & (ax < x1) & (P0[:, 2] > z0); lift = float(np.median(Dfit[m, 2]))
        a, b, c, d = L["fade_x"]; za, zb = L["fade_z"]
        wl = np.clip((ax - a) / (b - a), 0, 1) * np.clip((d - ax) / (d - c), 0, 1) * np.clip((P0[:, 2] - za) / (zb - za), 0, 1) * body * (1 - np.clip(w, 0, 1))   # 0.1.102의 목에 묶인 점은 옮기지 않는다: 옮기면 다시 쓰는 머리의 살이 3500개 줄었다
        drop = -wl[:, None] * np.array([0.0, 0.0, lift])          # 팔을 내린 자세에서 아래로 뺀다: T 자세의 방향으로 빼면 위팔에서는 "위"가 "바깥"이라 팔이 몸통으로 15 mm 밀려 들어갔다
        print("T 자세에서 어깨 둘레가 통째로 솟은 몫 %.1f mm를 팔을 내린 몸에서 아래로 뺐다 (점 %d개에서 잰 중앙값)" % (lift * 1000, m.sum()))
    return P_d + np.einsum("nij,nj->ni", R, Dfit) + drop + Dleg


def arm_weight(bn, names, s=None, shoulder=True):
    parts = ("upper_arm", "forearm", "hand", "thumb", "index", "middle", "ring", "pinky") + (("shoulder",) if shoulder else ())
    cols = [i for i, n in enumerate(names) if any(n.startswith(p) for p in parts) and (s is None or n.endswith("." + s))]
    W = np.zeros(len(bn["j"]))
    for k in range(4): W += np.where(np.isin(bn["j"][:, k], cols), bn["w"][:, k], 0)
    return W


def fit_front(V, tris, tp, head, bn, names, mask, cal, D, neck):
    """앞 그림의 윤곽에 어깨와 팔의 바깥쪽만 맞춘다 (shape.py의 방법)"""
    F = D["fit"]; n = len(V); L = laplacian(n, tris); LL = (L.T @ L).tocsc()
    pm = nd.binary_opening(mask, structure=np.ones((11, 11)))[::2, ::2]
    arm = arm_weight(bn, names); hand = np.zeros(n)
    for k in range(4): hand += np.where(np.isin(bn["j"][:, k], [i for i, m in enumerate(names) if m.split(".")[0] in ("hand", "thumb", "index", "middle", "ring", "pinky")]), bn["w"][:, k], 0)
    # 옮겨도 되는 몫(0~1): 팔과 어깨, 그리고 목에서 떨어진 승모근(팔을 내리면 어깨가 내려가며 기울기가 바뀐다).
    # 목에 가까운 승모근은 0.1.102의 목을 따른다: 팔을 내린 그림은 머리가 4% 크게 그려져서 목 둘레의 높이를 그대로 믿기 어렵다.
    # 묶인 점과의 경계가 칼로 자른 듯하면 승모근에 날카로운 면이 생겨서, 몫을 메시 위에서 부드럽게 편다
    t0, t1, x0, x1 = F["trapezius"]
    trap = np.clip((V[:, 2] - t0) / (t1 - t0), 0, 1) * np.clip((np.abs(V[:, 0]) - x0) / (x1 - x0), 0, 1)
    m = np.clip(np.maximum(arm / 0.3, trap), 0, 1) * (1 - np.clip(neck, 0, 1)) * (hand < 0.3) * tp.body
    for _ in range(F["soften"]): m = m - 0.5 * (L @ m)
    move = m > 0.5
    pin = (1 - m) ** 2
    for it in range(F["iterations"]):
        N = normals(V, tris); mk = render(V, tris, "front", cal, mask.shape); rim = mk & ~nd.binary_erosion(mk)
        dt = nd.distance_transform_edt(~rim); q = C.to_pixel("front", V, cal) * 0.5
        qi = np.clip(np.round(q).astype(int), 0, [mk.shape[1] - 1, mk.shape[0] - 1])
        outer = (N[:, 0] * np.sign(V[:, 0]) > 0.3) | (N[:, 2] > 0.5)      # 바깥쪽이나 위를 보는 면 (어깨 위는 머리카락을 뺀 윤곽에 맞춘다)
        idx = np.nonzero((np.abs(N[:, 1]) < 0.4) & (dt[qi[:, 1], qi[:, 0]] < 1.5) & move & outer & (V[:, 2] > F["above"]))[0]
        d, n2 = march(V, N, idx, q, "front", cal, pm, F["reach"] * 0.5)
        ok = np.isfinite(d); idx, dd = idx[ok], d[ok, None] * n2[ok]; s = cal[0] / 0.5
        tx, tz = dd[:, 0] * s, -dd[:, 1] * s
        Dn = np.zeros_like(V)
        for c, b in ((0, tx), (2, tz)):
            A = sparse.coo_matrix((np.full(len(idx), F["pull"]), (idx, idx)), (n, n)).tocsr(); rhs = np.bincount(idx, weights=b * F["pull"], minlength=n)
            Pm = sparse.diags(pin * F["pin"])                              # 옮겨도 되는 몫이 작을수록 세게 묶는다
            Dn[:, c] = splu((LL * F["smooth"] + A + Pm + sparse.identity(n) * 1e-6).tocsc()).solve(rhs)
        V = V + Dn
        print("윤곽 %d번째: 당긴 점 %d, 어긋남 중앙 %.1f mm, 옮긴 거리 최대 %.1f mm" % (it + 1, len(idx), np.median(np.abs(d[ok])) * s * 1000 if ok.any() else 0, np.abs(Dn).max() * 1000))
    return V, None


def slice_inside(V, tris, z, P):
    """높이 z에서 tris의 단면(선분들)을 구하고, 점 P(xy)가 그 안에 있는지와 가장 가까운 단면 위의 점을 낸다 (가로로 반직선을 쏘아 세는 방법)"""
    zt = V[tris, 2]; hit = (zt.min(1) < z) & (zt.max(1) > z); T = tris[hit]
    pts = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        za, zb = V[T[:, a], 2], V[T[:, b], 2]; cr = (za < z) != (zb < z); t = np.where(cr, (z - za) / np.where(cr, zb - za, 1), np.nan)
        pts.append(V[T[:, a], :2] + (V[T[:, b], :2] - V[T[:, a], :2]) * t[:, None])
    pts = np.stack(pts, 1); ok = np.isfinite(pts[:, :, 0]); keep = ok.sum(1) == 2
    seg = np.stack([pts[k][ok[k]] for k in np.nonzero(keep)[0]]) if keep.any() else np.zeros((0, 2, 2))
    if not len(seg): return np.zeros(len(P), bool), P.copy()
    a, b = seg[:, 0], seg[:, 1]
    cross = ((a[None, :, 1] > P[:, None, 1]) != (b[None, :, 1] > P[:, None, 1]))
    xi = a[None, :, 0] + (P[:, None, 1] - a[None, :, 1]) / np.where(b[None, :, 1] == a[None, :, 1], 1e-12, b[None, :, 1] - a[None, :, 1]) * (b[None, :, 0] - a[None, :, 0])
    inside = (cross & (xi > P[:, None, 0])).sum(1) % 2 == 1
    ab = b - a; t = np.clip(((P[:, None] - a[None]) * ab[None]).sum(2) / np.maximum((ab * ab).sum(1), 1e-12)[None], 0, 1)
    cp = a[None] + t[..., None] * ab[None]; d = np.linalg.norm(cp - P[:, None], axis=2); k = np.argmin(d, 1)
    return inside, cp[np.arange(len(P)), k]


def section(V, T, z):
    """높이 z에서 삼각형 T의 단면 선분 (k, 2, 2)"""
    zt = V[T, 2]; T = T[(zt.min(1) < z) & (zt.max(1) > z)]; out = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        za, zb = V[T[:, a], 2], V[T[:, b], 2]; cr = (za < z) != (zb < z); u = np.where(cr, (z - za) / np.where(cr, zb - za, 1), np.nan)
        out.append(V[T[:, a], :2] + (V[T[:, b], :2] - V[T[:, a], :2]) * u[:, None])
    P = np.stack(out, 1); ok = np.isfinite(P[:, :, 0]); keep = ok.sum(1) == 2
    return np.stack([P[k][ok[k]] for k in np.nonzero(keep)[0]]) if keep.any() else np.zeros((0, 2, 2))


def nearest_on(seg, P):
    """선분들 위에서 점 P(xy)마다 가장 가까운 점과 거리"""
    if not len(seg): return np.full(len(P), np.inf), P.copy()
    a, b = seg[:, 0], seg[:, 1]; ab = b - a
    t = np.clip(((P[:, None] - a[None]) * ab[None]).sum(2) / np.maximum((ab * ab).sum(1), 1e-12)[None], 0, 1)
    cp = a[None] + t[..., None] * ab[None]; d = np.linalg.norm(cp - P[:, None], axis=2); k = np.argmin(d, 1)
    return d[np.arange(len(P)), k], cp[np.arange(len(P)), k]


def close_pit(V, tris, tp, bn, names, D, G):
    """겨드랑이 꼭대기에서 가슴 옆의 닿는 곳까지, 높이마다 몸통 옆과 팔 안쪽 가운데 틈을 건너 마주 보는 점을 서로 당겨 틈을 margin으로 줄인다.
    몸통이 share, 팔이 나머지를 옮기고, 꼭대기와 닿는 곳에서는 taper(m)에 걸쳐 줄인다. 옮긴 거리는 겨드랑이 둘레(region) 안에서 매끄럽게 편다"""
    K = D["close"]; n = len(V); tgt = {}; near = np.zeros(n, bool); body = tp.body
    idx = {m: i for i, m in enumerate(names)}
    for s, sg in (("L", 1), ("R", -1)):
        aw = arm_weight(bn, names, s, shoulder=False); side = (V[:, 0] * sg > 0.03) & body; js = G[idx["upper_arm." + s]][:3, 3]
        arm_t = tris[(aw[tris] > 0.5).all(1)]; tor_t = tris[(aw[tris].mean(1) < 0.5) & side[tris].all(1)]
        av = np.nonzero(side & (aw > 0.5))[0]; tv = np.nonzero(side & (aw < 0.5))[0]
        z_top = js[2] - K["top"]; z = z_top; prof = []
        while z > js[2] - K["down_to"]:
            sa, st = section(V, arm_t, z), section(V, tor_t, z)
            if len(sa) and len(st):
                g = min(nearest_on(st, sa[:, 0])[0].min(), nearest_on(st, sa[:, 1])[0].min()); prof.append((z, g))
            z -= K["step"]
        # 가슴 옆에서 다시 닿은 곳: 그 아래 hold(m) 동안 계속 닿아 있는 첫 높이. 잠깐 닿았다 다시 벌어지면 지나간다
        # (어깨를 내린 뒤 가슴의 옆이 팔에 잠깐 닿는 곳에서 멈추어, 그 아래의 틈이 남았다 12-27)
        cut = len(prof) - 1
        for i, (zi, gi) in enumerate(prof):
            if gi < K["contact"] and zi < z_top - 0.02 and all(g2 < K["contact"] for z2, g2 in prof[i:] if z2 >= zi - K.get("hold", 0.0)): cut = i; break
        prof = prof[:cut + 1]
        z_low = prof[-1][0] if prof else z_top
        print("%s: 겨드랑이 %.3f m에서 가슴 옆의 닿는 곳 %.3f m까지, 가장 넓은 틈 %.1f mm" % (s, z_top, z_low, max([g for _, g in prof], default=0) * 1000))
        for z, g in prof:
            f = np.clip((z_top - z) / K["taper"], 0, 1) * np.clip((z - z_low) / K["taper"] + 0.5, 0, 1)
            if f <= 0: continue
            sa, st = section(V, arm_t, z), section(V, tor_t, z)
            for vs, other, share, want in ((tv, sa, K["share"], 1), (av, st, 1 - K["share"], -1)):
                m = vs[np.abs(V[vs, 2] - z) <= K["step"] / 2]
                if not len(m): continue
                d, cp = nearest_on(other, V[m, :2])
                for v, dd, c in zip(m, d, cp):
                    u = (c - V[v, :2]) / max(dd, 1e-9)
                    if K["margin"] < dd < K["reach"] and u[0] * sg * want > 0.3:      # 틈을 건너 마주 보는 점만 (몸통은 바깥으로, 팔은 안으로)
                        tgt[v] = u * (dd - K["margin"]) * share * f
        near |= (np.linalg.norm(V[:, [0, 2]] - np.array([js[0] - sg * 0.02, js[2] - 0.05]), axis=1) < K["region"]) & body
    if not tgt: return V
    vi = np.array(list(tgt)); b = np.array(list(tgt.values()))
    L = laplacian(n, tris); LL = (L.T @ L).tocsc(); Dn = np.zeros_like(V)
    for c in range(2):
        A = sparse.coo_matrix((np.ones(len(vi)), (vi, vi)), (n, n)).tocsr(); rhs = np.bincount(vi, weights=b[:, c], minlength=n)
        Dn[:, c] = splu((LL * K["smooth"] + A + sparse.diags((~near) * 100.0) + sparse.identity(n) * 1e-6).tocsc()).solve(rhs)
    print("겨드랑이의 틈을 메움: 당긴 점 %d개, 옮긴 거리 최대 %.1f mm" % (len(vi), np.abs(Dn).max() * 1000))
    return V + Dn


def push_out(V, tris, tp, bn, names, D, shoulder_z):
    """겨드랑이 아래에서 팔이 몸통이나 다리 안에 들어간 점을 찾아(높이마다 단면을 잘라 안팎을 센다), 단면의 바깥으로 margin만큼 밀어낸다.
    밀어낸 거리는 팔 전체에 매끄럽게 퍼뜨린다. 반환: 점, 밀어내기 전의 가장 깊은 깊이(m)"""
    arm = arm_weight(bn, names, shoulder=False); s_all = arm_weight(bn, names); n = len(V)
    torso_t = tris[(s_all[tris] < 0.05).all(1) & tp.body[tris].all(1)]
    a = np.nonzero((arm > 0.5) & tp.body & (V[:, 2] < shoulder_z - D["armpit"]))[0]
    L = laplacian(n, tris); LL = (L.T @ L).tocsc(); move = (arm > 0.3) & tp.body; first = None; lim = D["push"]["max"]
    for it in range(D["push"]["iterations"]):
        tgt = {}; deep = 0.0
        for z in np.arange(V[a, 2].min(), V[a, 2].max(), D["push"]["step"]):
            m = a[np.abs(V[a, 2] - z) <= D["push"]["step"] / 2]
            if not len(m): continue
            inside, cp = slice_inside(V, torso_t, z, V[m, :2])
            for v, ins, c in zip(m, inside, cp):
                if ins and np.linalg.norm(c - V[v, :2]) < lim:      # 이보다 깊으면 단면이 열려서 잘못 센 것으로 본다
                    d = c - V[v, :2]; L2 = np.linalg.norm(d); deep = max(deep, L2); tgt[v] = d / max(L2, 1e-9) * (L2 + D["margin"])
        if first is None: first = (len(tgt), deep); print("팔이 몸통이나 다리 안에 들어간 점 %d개, 가장 깊은 곳 %.1f mm" % first[0:1] + (first[1] * 1000,) if False else "팔이 몸통이나 다리 안에 들어간 점 %d개, 가장 깊은 곳 %.1f mm" % (first[0], first[1] * 1000))
        if not tgt: break
        idx = np.array(list(tgt)); b = np.array(list(tgt.values()))
        Dn = np.zeros_like(V)
        for c in range(2):
            A = sparse.coo_matrix((np.ones(len(idx)), (idx, idx)), (n, n)).tocsr(); rhs = np.bincount(idx, weights=b[:, c], minlength=n)
            Dn[:, c] = splu((LL * D["push"]["smooth"] + A + sparse.diags((~move) * 100.0) + sparse.identity(n) * 1e-6).tocsc()).solve(rhs)
        lim = min(lim, deep + 0.002)                                          # 민 뒤에 더 깊이 들어갈 수는 없다: 단면이 열린 겨드랑이에서 점 하나를 잘못 세면 팔이 통째로 5.8 cm 밀렸다(12-28)
        V = V + Dn; print("  밀어내기 %d번째: 들어간 점 %d개, 가장 깊은 곳 %.1f mm, 옮긴 거리 최대 %.1f mm" % (it + 1, len(tgt), deep * 1000, np.abs(Dn).max() * 1000))
    print("밀어낸 뒤: 들어간 점 %d개 (되풀이 %d번)" % (len(tgt), it + 1))
    return V, first[1]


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
