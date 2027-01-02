"""흘러내린 머리카락을 프레임마다 풀어서 move.npz에 넣는다.

쓰는 법: python3 pipeline/body/hair.py pipeline/body/lady.json <작업 폴더>
(move.py 다음, glb.py 앞에 돌린다. 머리카락 뼈를 매번 머리에서 다시 셈하므로 두 번 돌려도 결과가 같다.)

0.1.102의 머리카락 뼈는 머리에 바로 붙은 3×3개다(hair.<줄>.<단>: 줄 0, 1, 2는 오른쪽, 가운데, 왼쪽, 단 1, 2, 3은 위에서 아래).
그 자리는 드레스를 입은 등에 맞춰져 있어서, 머리에 굳힌 채로 두면 새 몸에서는 등에서 떨어져 판처럼 뒤로 뻗었다.

방법:
- 줄마다 "뿌리"(머리 쪽 가중치에서 머리카락 뼈로 넘어가는 곳의 평균 자리)를 머리에 묶고, 뿌리와 세 점을 사슬로 잇는다.
- 점은 중력과 공기의 저항을 받으며 움직인다(Verlet). 사슬의 길이와 옆 줄과의 간격은 쉬는 자세의 길이로 지킨다.
- 몸(목에서 허리까지, 어깨와 위팔)의 겉에서 머리카락의 안쪽 두께만큼 밖으로 밀어낸다.
- 겉에서 cling_range 안에 있으면 겉으로 약하게 당긴다. 뿌리가 뒤통수의 머리카락 겉에 있어서 곧게 내려오면 등과 6~10 cm 떴다.
  실제로는 목덜미에서 난 머리가 목을 따라 안으로 휘고, 덮인 머리가 눌러서 등에 얹힌다.
- 몸에 닿은 점은 빠르기를 줄인다(마찰). 없으면 걷기에서 아래 끝이 옆으로 14 cm 쏠려 판이 비스듬히 틀어졌다.
- 쉬는 자세의 모양(머리 기준)으로 아주 약하게 당겨서 머리 모양이 흐트러지지 않게 한다.
- 동작을 여러 번 돌려 흔들림이 자리를 잡은 뒤 마지막 한 주기를 쓰고, 끝과 처음이 이어지게 남은 차이를 고르게 나눠 뺀다.
"""
import os
import sys
import json
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C          # noqa: E402
import head as HD           # noqa: E402
import skull as SK          # noqa: E402
from move import Rig, skin, rot_between   # noqa: E402


def vertex_normals(V, f):
    tri = np.concatenate([f[:, [0, 1, 2]], f[:, [0, 2, 3]]]); tri = tri[tri[:, 1] != tri[:, 2]]
    n = np.cross(V[tri[:, 1]] - V[tri[:, 0]], V[tri[:, 2]] - V[tri[:, 0]]); N = np.zeros_like(V)
    for k in range(3): np.add.at(N, tri[:, k], n)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def hair_rest(cfg, rig):
    """0.1.102의 머리카락 메시에서 줄마다 뿌리의 자리, 뼈마다 머리카락 안쪽의 두께"""
    p = HD.primitives(C.at(cfg["head_reuse"]["glb"]))["hair"]; pos, J, Wt = (p["pos"] if SK.field(cfg) is None else SK.lift_hair(cfg, p["pos"])), p["joints"].astype(str), p["weights"]
    head = np.where(J == "head", Wt, 0).sum(1); hairw = np.where(np.char.startswith(J, "hair."), Wt, 0).sum(1)
    cols = sorted({n.split(".")[1] for n in rig.names if n.startswith("hair.")}); rows = sorted({int(n.split(".")[2]) for n in rig.names if n.startswith("hair.")})
    root, thick = {}, {}
    for c in cols:
        x0 = rig.down[rig.idx["hair.%s.1" % c]][0, 3]
        near = np.abs(pos[:, 0] - x0) < 0.04
        m = near & (hairw > 0.25) & (hairw < 0.75) & (pos[:, 1] > 0.02)                # 머리에서 머리카락 뼈로 넘어가는 띠
        root[c] = np.median(pos[m], 0)
        for r in rows:
            nm = "hair.%s.%d" % (c, r); b = rig.down[rig.idx[nm]][:3, 3]; w = np.where(J == nm, Wt, 0).sum(1)
            mm = w > 0.3
            thick[nm] = float(np.percentile(b[1] - pos[mm, 1], 90)) if mm.sum() > 3 else 0.01   # 뼈에서 머리카락의 안쪽(몸 쪽) 끝까지
    return cols, rows, root, thick


def simulate(rig, W, fps, cols, rows, root_l, rest_l, thick, body, H):
    """W: (F, n, 4, 4) 한 주기. 점의 자리 (F, 줄, 단, 3)를 돌려준다"""
    F = len(W); hi = rig.idx["head"]; nc, nr = len(cols), len(rows)
    sub = H["substeps"]; dt = 1.0 / fps / sub; g = np.array([0, 0, -9.81])
    Vb, f, sel, bn, bind = body
    # 쉬는 자세의 길이: 사슬(뿌리-1-2-3)과 옆 줄 사이
    chain_len = np.linalg.norm(np.diff(np.concatenate([root_l[:, None], rest_l], 1), axis=1), axis=-1)   # (줄, 단)
    side_len = np.linalg.norm(np.diff(rest_l, axis=0), axis=-1)                                              # (줄-1, 단)
    rad = np.full((nc, nr), H["thickness"] + H["margin"])                     # 뼈에서 머리카락의 안쪽까지 (뼈마다 재면 어깨 앞으로 넘어온 머리까지 들어가 97 mm가 되었다)
    def head_at(t):
        """프레임 사이의 머리 행렬 (회전은 구면 보간)"""
        t = t % F; a = int(np.floor(t)); b = (a + 1) % F; u = t - a
        Ra, Rb = Rotation.from_matrix(W[a, hi, :3, :3]), Rotation.from_matrix(W[b, hi, :3, :3])
        M = np.eye(4); M[:3, :3] = (Ra * Rotation.from_rotvec(u * (Ra.inv() * Rb).as_rotvec())).as_matrix(); M[:3, 3] = (1 - u) * W[a, hi, :3, 3] + u * W[b, hi, :3, 3]
        return M
    bodies = []
    for k in range(F):                                                        # 프레임마다 몸의 겉 (선형 섞기)
        Vk = skin(Vb, bn, bind, W[k]); Nk = vertex_normals(Vk, f); bodies.append((cKDTree(Vk[sel]), Vk[sel], Nk[sel]))
    def collide(P, k):
        tree, Vs, Ns = bodies[k % F]
        q = P.reshape(-1, 3); nk = H.get("collide_k", 1)
        if nk == 1: d, j = tree.query(q); v, n = Vs[j], Ns[j]
        else:                                                                 # 가까운 점 nk개를 거리로 섞는다: 가장 가까운 점이 바뀌는 순간 미는 방향이 튀지 않게
            d, j = tree.query(q, k=nk); w = 1.0 / (d + 1e-3); w /= w.sum(1, keepdims=True)
            v = np.einsum("ik,ikj->ij", w, Vs[j]); n = np.einsum("ik,ikj->ij", w, Ns[j]); n /= np.linalg.norm(n, axis=1, keepdims=True)
        s = np.einsum("ij,ij->i", q - v, n); push = np.clip(rad.reshape(-1) - s, 0, None)
        pull = np.where((s > rad.reshape(-1)) & (s < H["cling_range"]), (s - rad.reshape(-1)) * cling, 0)   # 가까우면 겉으로 약하게 (덮인 머리가 눌러서 등에 얹힌다)
        contact[:] = (s < rad.reshape(-1) + H["contact"]).reshape(contact.shape)
        return (q + (push - pull)[:, None] * n).reshape(P.shape)
    cling = 0.0; contact = np.zeros((nc, nr), bool)
    M0 = head_at(0); P = np.einsum("ij,crj->cri", M0[:3, :3], rest_l) + M0[:3, 3]; Pp = P.copy()
    out = np.zeros((F, nc, nr, 3)); loops = H["warm_cycles"] + 1
    for cyc in range(loops):
        for k in range(F):
            if cyc == loops - 1: out[k] = P
            for s in range(sub):
                t = k + (s + 1) / sub; M = head_at(t); root = M[:3, :3] @ root_l.T + M[:3, 3:4]; root = root.T
                target = np.einsum("ij,crj->cri", M[:3, :3], rest_l) + M[:3, 3]
                V = (P - Pp) * H["keep"]; Pp = P.copy(); P = P + V + g * dt * dt
                P += (target - P) * H["shape"]                                 # 머리 모양으로 아주 약하게
                for _ in range(H["iterations"]):
                    for r in range(nr):                                        # 사슬의 길이
                        a = root if r == 0 else P[:, r - 1]; d = P[:, r] - a; L = np.linalg.norm(d, axis=-1, keepdims=True)
                        corr = d * (1 - chain_len[:, r:r + 1] / np.maximum(L, 1e-9))
                        if r == 0: P[:, 0] -= corr
                        else: P[:, r - 1] += 0.5 * corr; P[:, r] -= 0.5 * corr
                    d = P[1:] - P[:-1]; L = np.linalg.norm(d, axis=-1, keepdims=True)  # 옆 줄 사이 (늘어나지 않게만)
                    corr = d * np.clip(1 - side_len[..., None] / np.maximum(L, 1e-9), 0, None) * H["side"]
                    P[:-1] += 0.5 * corr; P[1:] -= 0.5 * corr
                    cling = H["cling"] / H["iterations"]
                    P = collide(P, k + 1 if s == sub - 1 else k)
                Pp = np.where(contact[..., None], P - (P - Pp) * H["friction_keep"], Pp)   # 몸에 닿은 점은 마찰로 덜 미끄러진다
    # 끝과 처음 잇기: 다음 주기의 첫 자리와 이 주기의 첫 자리의 차를 고르게 뺀다
    res = P - out[0]; out = out - (np.arange(F) / F)[:, None, None, None] * res
    cling = 0.0
    rounds = H.get("smooth_rounds", 1) if H.get("smooth", 0) else 0
    for _ in range(rounds):                                                   # 가슴에 붙은 좌표에서 시간 축으로 고르게: 몸에 부딪혀 밀려나는 순간의 튐(가속 10~26 m/s²)을 줄인다
        from scipy.ndimage import gaussian_filter1d
        Cw = W[:, rig.idx["upper_chest"]]; Ci = np.linalg.inv(Cw)
        Lc = np.einsum("fij,fcrj->fcri", Ci[:, :3, :3], out) + Ci[:, None, None, :3, 3]
        Lc = gaussian_filter1d(Lc, H["smooth"], axis=0, mode="wrap")
        out = np.einsum("fij,fcrj->fcri", Cw[:, :3, :3], Lc) + Cw[:, None, None, :3, 3]
        for k in range(F): out[k] = collide(out[k], k)                        # 고른 길이 몸에 들어간 장면만 밀어낸다. 한 번만 하면 이 밀어내기가 튐을 되살렸다(걷기 6.0 -> 12.9 m/s², 12-27)
    if not rounds:
        for k in range(F): out[k] = collide(out[k], k)
    return out


def bone_frames(rig, W, pts, cols, rows, root_l, rest_l):
    """점의 자리에서 머리카락 뼈의 세계 행렬: 쉬는 자세(머리 기준)의 방향에서 지금 방향으로 가장 작게 돌린다"""
    hi = rig.idx["head"]; F = len(W); Wn = W.copy()
    for ci, c in enumerate(cols):
        for ri, r in enumerate(rows):
            i = rig.idx["hair.%s.%d" % (c, r)]
            lo_rest = root_l[ci] if ri == 0 else rest_l[ci, ri - 1]; hi_rest = rest_l[ci, ri + 1] if ri + 1 < len(rows) else rest_l[ci, ri]
            keep = rig.down[hi][:3, :3].T @ rig.down[i][:3, :3]                      # 쉬는 자세에서 머리에 대한 방향. 뼈의 부모가 머리가 아니어도(joints.hair_parents) 셈은 머리에서 한다
            for k in range(F):
                Mh = W[k, hi]; Rh = Mh[:3, :3]
                lo = Mh[:3, :3] @ root_l[ci] + Mh[:3, 3] if ri == 0 else pts[k, ci, ri - 1]
                up = pts[k, ci, ri + 1] if ri + 1 < len(rows) else pts[k, ci, ri]
                R = rot_between(Rh @ (hi_rest - lo_rest), up - lo)
                Wn[k, i, :3, :3] = R @ Rh @ keep; Wn[k, i, :3, 3] = pts[k, ci, ri]
    return Wn


def gap_report(rig, W, sel_body, idx_list):
    """머리카락 뼈에서 몸의 겉까지의 거리(밖이 +)"""
    Vb, f, sel, bn, bind = sel_body; out = []
    for k in range(0, len(W), max(1, len(W) // 12)):
        Vk = skin(Vb, bn, bind, W[k]); Nk = vertex_normals(Vk, f); tree = cKDTree(Vk[sel])
        P = W[k, idx_list, :3, 3]; d, j = tree.query(P); out.append(np.einsum("ij,ij->i", P - Vk[sel][j], Nk[sel][j]))
    return np.array(out)


def main(cfg_path, out):
    cfg = C.config(cfg_path); H = cfg["hair"]
    bn = np.load(os.path.join(out, "bones.npz")); dn = np.load(os.path.join(out, "down.npz")); rig = Rig(bn, dn)
    mv = dict(np.load(os.path.join(out, "move.npz"))); fps = float(mv["fps"])
    tp = np.load(C.at(cfg["shape"]["template"]))
    f = tp["f"]; Vb = dn["v"]
    z = Vb[:, 2]; sel = np.nonzero((z > H["body_z"][0]) & (z < H["body_z"][1]))[0]
    body = (Vb, f, sel, bn, rig.down)
    cols, rows, root, thick = hair_rest(cfg, rig)
    hi = rig.idx["head"]; Hinv = np.linalg.inv(rig.down[hi])
    root_l = np.array([Hinv[:3, :3] @ root[c] + Hinv[:3, 3] for c in cols])
    rest_l = np.array([[Hinv[:3, :3] @ rig.down[rig.idx["hair.%s.%d" % (c, r)]][:3, 3] + Hinv[:3, 3] for r in rows] for c in cols])
    print("뿌리(머리 쪽에서 넘어가는 띠): " + ", ".join("%s %s" % (c, np.round(root[c], 3)) for c in cols))
    idx_list = [rig.idx["hair.%s.%d" % (c, r)] for c in cols for r in rows]
    for clip in cfg["export"]["clips"]:
        W = mv[clip + ".W"]
        W0 = rig.fk(np.repeat(W[:, :, :3, :3], 1, 0), W[:, rig.idx["hips"], :3, 3])  # 머리에 굳힌 머리카락 (비교용)
        before = gap_report(rig, W0, body, idx_list)
        pts = simulate(rig, W, fps, cols, rows, root_l, rest_l, thick, body, H)
        Wn = bone_frames(rig, W, pts, cols, rows, root_l, rest_l)
        after = gap_report(rig, Wn, body, idx_list)
        sway = np.ptp(pts[..., 0], axis=0).max() * 1000, np.ptp(pts[..., 1], axis=0).max() * 1000
        print("%s: 머리카락 뼈에서 몸의 겉까지(중앙값) 굳힌 판 %.0f mm → 푼 판 %.0f mm, 가장 깊이 들어간 곳 %.0f → %.0f mm, 흔들림(좌우, 앞뒤) %.0f, %.0f mm"
              % (clip, np.median(before) * 1000, np.median(after) * 1000, min(before.min(), 0) * 1000, min(after.min(), 0) * 1000, *sway))
        Q, Pl = rig.local(Wn); mv[clip + ".W"] = Wn; mv[clip + ".Q"] = Q; mv[clip + ".P"] = Pl
    np.savez_compressed(os.path.join(out, "move.npz"), **mv)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
