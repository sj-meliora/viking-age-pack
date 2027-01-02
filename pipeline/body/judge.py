"""judge.py: 게임 파일(glb) 두 개 이상을 같은 지표로 잰다. 어떤 스크립트로 만든 파일이든 glb만 읽는다.

쓰는 법: python3 pipeline/body/judge.py <그림의 축척을 담은 작업 폴더> <이름=파일.glb> [<이름=파일.glb> ...] [--picture=inputs/people/lady-body-down.png]
결과: 표(표준 출력)와 <작업 폴더>/judge.json

- 발끝: 서 있기의 평균과, 걷기에서 디딘 발(낮고 멈춘 발)의 평균. 앞(+Z)에서 바깥으로 돈 각(도)
- 두 발의 간격: 서 있기의 발목 사이(좌우), 걷기에서 가장 가까울 때(음수면 엇갈려 딛는다)
- 팔이 몸을 파고든 깊이: 아래팔과 손의 점이 몸통과 넓적다리의 면 안으로 들어간 깊이(mm). 동작의 모든 장면에서
- 앞모습의 윤곽: 서 있기의 가운데 장면을 앞에서 그린 윤곽과, 팔을 내린 그림의 윤곽이 겹친 비율(IoU)
- 고리의 이음매: 끝에서 처음으로 넘어갈 때 건너뛰는 거리를 한 장면 사이의 가장 큰 움직임으로 나눈 몫(1을 넘으면 튄다)
- 머리카락의 튐: 흘러내린 머리카락의 뼈가 가슴뼈 기준으로 움직이는 가속의 최대(m/s²)
- 무릎과 발끝: 무릎이 굽는 쪽이 발끝의 방향보다 바깥으로 돈 각(도). 크면 안짱다리로 보인다
- 겨드랑이의 틈: 앞에서 본 윤곽에서 어깨관절부터 팔과 몸통 사이로 배경이 처음 보이는 깊이(cm). 그림의 값과 견준다
- 목의 옆 기울기: 서 있기에서 목 관절에서 머리 관절로 가는 선이 옆으로 기운 평균 각(도)과, 머리 관절이 골반의 가운데에서 옆으로 벗어난 평균(mm)
- 굴곡의 울퉁불퉁함: 서 있기의 가운데 장면에서 몸(limb)의 점이 스스로를 고르게 편 면에서 법선 방향으로 벗어난 거리의 95%, 99% 값(mm).
  목 아래와 발목 위의 몸통, 팔, 다리만 재고 손은 뺀다. 같은 바탕에서 나온 파일끼리만 견준다
"""
import json, os, sys
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as R, Slerp
sys.path.insert(0, os.path.dirname(__file__))
import head as HD

ARM = ("forearm", "hand", "thumb", "index", "middle", "ring", "pinky")
TRUNK = ("hips", "spine", "chest", "upper_chest", "thigh")


class Glb:
    def __init__(self, path):
        g, b = HD.read_glb(path); self.g, self.b = g, b; nodes = g["nodes"]; self.nodes = nodes
        self.parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
        sk = g["skins"][0]; self.joints = sk["joints"]; self.jname = [nodes[j]["name"] for j in self.joints]
        self.ibm = HD.accessor(g, b, sk["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
        self.prims = []
        for mesh in g["meshes"]:
            for p in mesh["primitives"]:
                a = p["attributes"]; name = g["materials"][p["material"]]["name"]
                self.prims.append({"name": name, "pos": HD.accessor(g, b, a["POSITION"]).astype(np.float64), "tri": HD.accessor(g, b, p["indices"]).reshape(-1, 3).astype(np.int64),
                                   "j": HD.accessor(g, b, a["JOINTS_0"]).astype(np.int64), "w": HD.accessor(g, b, a["WEIGHTS_0"]).astype(np.float64)})
        self.anims = {a["name"]: a for a in g["animations"]}

    def trs(self, i):
        n = self.nodes[i]; t = np.array(n.get("translation", [0, 0, 0]), float); q = np.array(n.get("rotation", [0, 0, 0, 1]), float); s = np.array(n.get("scale", [1, 1, 1]), float)
        return t, q, s

    def sample(self, clip, fps=30):
        """장면마다 모든 노드의 월드 행렬 (F, nodes, 4, 4)"""
        a = self.anims[clip]; g, b = self.g, self.b; T = 0.0; ch = {}
        for c in a["channels"]:
            s = a["samplers"][c["sampler"]]; t = HD.accessor(g, b, s["input"]).reshape(-1); v = HD.accessor(g, b, s["output"]); T = max(T, t[-1]); ch[(c["target"]["node"], c["target"]["path"])] = (t, v)
        times = np.arange(0, T + 1e-6, 1 / fps); times = times[times < T - 1e-6] if len(times) > 1 else times
        F, N = len(times), len(self.nodes); W = np.zeros((F, N, 4, 4))
        loc = np.zeros((F, N, 4, 4))
        for i in range(N):
            t0, q0, s0 = self.trs(i); tt = np.repeat(t0[None], F, 0); qq = np.repeat(q0[None], F, 0); ss = np.repeat(s0[None], F, 0)
            if (i, "translation") in ch:
                t, v = ch[(i, "translation")]; tt = np.stack([np.interp(times, t, v[:, k]) for k in range(3)], -1)
            if (i, "rotation") in ch:
                t, v = ch[(i, "rotation")]; qq = Slerp(t, R.from_quat(v))(np.clip(times, t[0], t[-1])).as_quat()
            if (i, "scale") in ch:
                t, v = ch[(i, "scale")]; ss = np.stack([np.interp(times, t, v[:, k]) for k in range(3)], -1)
            M = np.zeros((F, 4, 4)); M[:, :3, :3] = R.from_quat(qq).as_matrix() * ss[:, None, :]; M[:, :3, 3] = tt; M[:, 3, 3] = 1; loc[:, i] = M
        order = []; seen = set()
        def visit(i):
            if i in seen: return
            if i in self.parent: visit(self.parent[i])
            seen.add(i); order.append(i)
        for i in range(N): visit(i)
        for i in order: W[:, i] = loc[:, i] if i not in self.parent else W[:, self.parent[i]] @ loc[:, i]
        return times, W

    def skin(self, W, prim):
        J = W[:, self.joints] @ self.ibm                                          # (F, joints, 4, 4)
        p = prim; ph = np.concatenate([p["pos"], np.ones((len(p["pos"]), 1))], 1)
        out = np.zeros((len(W), len(ph), 3))
        for k in range(4):
            out += p["w"][:, k][None, :, None] * np.einsum("fvij,vj->fvi", J[:, p["j"][:, k]], ph)[..., :3]
        return out

    def joint(self, W, name): return W[:, self.joints[self.jname.index(name)], :3, 3]

    def head_rise(self, W):
        """동작 속 머리뼈의 평균 높이가 묶은 자세보다 높은 만큼(m). 그림의 축척은 머리(0.1.102의 자리)에 맞춰 정했으므로, 그림과 견줄 때 모형을 이만큼 내린다.
        발바닥을 땅에 놓으려고 몸 전체를 올린 판(move.ground)과 그 전의 판을 같은 자리에서 견주려는 것이다"""
        bind = np.linalg.inv(self.ibm[self.jname.index("head")])[1, 3]
        return float(self.joint(W, "head")[:, 1].mean() - bind)

    def part_weight(self, prim, prefixes):
        m = np.array([any(n.startswith(x) for x in prefixes) for n in self.jname])
        return (prim["w"] * m[prim["j"]]).sum(1)


def toe_out(gl, W):
    """발목에서 발끝 뼈의 머리로 가는 방향이 앞(+Z)에서 바깥으로 돈 각(도), 장면마다 [L, R]"""
    out = []
    for s, sg in (("L", 1), ("R", -1)):
        d = gl.joint(W, "toe." + s) - gl.joint(W, "foot." + s); out.append(np.degrees(np.arctan2(sg * d[:, 0], d[:, 2])))
    return np.stack(out, 1)


def knee_vs_toe(gl, W, min_mm=5.0):
    """무릎이 굽는 쪽(무릎이 엉덩관절-발목 선에서 벗어난 쪽)이 발끝의 방향보다 바깥으로 돈 각(도, 위에서 본 수평각), [L, R]의 평균.
    무릎이 min_mm보다 덜 굽은 장면은 뺀다. 무릎이 바깥으로 굽고 발끝이 앞을 보면 무릎에 비해 발이 안으로 돌아 안짱다리로 보인다(12-27, 고치기 전 서 있기 31~54도)"""
    out = []
    for s, sg in (("L", 1), ("R", -1)):
        h, k, a, t = (gl.joint(W, n + "." + s) for n in ("thigh", "shin", "foot", "toe"))
        u = (a - h) / np.linalg.norm(a - h, axis=1, keepdims=True); o = (k - h) - ((k - h) * u).sum(1, keepdims=True) * u
        ok = np.linalg.norm(o, axis=1) * 1000 > min_mm
        f = t - a; yaw = lambda v: np.degrees(np.arctan2(sg * v[:, 0], v[:, 2]))                   # glTF: 앞이 +z, 왼쪽이 +x
        d = (yaw(o) - yaw(f) + 180) % 360 - 180
        out.append(round(float(d[ok].mean()), 1) if ok.any() else None)
    return out


def stance(gl, W, fps):
    """디딘 발: 발끝 뼈가 가장 낮은 높이에서 1.5 cm 안인 장면 (제자리 걸음이라 디딘 발은 땅과 함께 뒤로 흐른다)"""
    return np.stack([gl.joint(W, "toe." + s)[:, 1] < gl.joint(W, "toe." + s)[:, 1].min() + 0.015 for s in "LR"], 1)


def tri_normals(V, T):
    n = np.zeros_like(V); f = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    for k in range(3): np.add.at(n, T[:, k], f)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def penetration(gl, W, step=2):
    """아래팔과 손의 점이 몸통과 넓적다리의 면 안으로 들어간 깊이 (장면마다 최대, m)"""
    pr = [p for p in gl.prims if p["name"] in ("skin", "limb")]
    arm = [gl.part_weight(p, ARM) > 0.5 for p in pr]; trunk = [gl.part_weight(p, TRUNK) > 0.5 for p in pr]
    depth = []
    for f in range(0, len(W), step):
        Vs = [gl.skin(W[f:f + 1], p)[0] for p in pr]
        A = np.concatenate([V[a] for V, a in zip(Vs, arm)])
        Ns = [tri_normals(V, p["tri"]) for V, p in zip(Vs, pr)]
        B = np.concatenate([V[t] for V, t in zip(Vs, trunk)]); NB = np.concatenate([N[t] for N, t in zip(Ns, trunk)])
        d, k = cKDTree(B).query(A); inside = -((A - B[k]) * NB[k]).sum(1); ok = d < 0.03
        depth.append(max(0.0, inside[ok].max()) if ok.any() else 0.0)
    return np.array(depth)


def silhouette(gl, W, f, cal, shape, dz=0.0):
    """앞에서 본 윤곽 (그림의 화소 격자): glTF의 x가 그림의 오른쪽, y가 위. dz만큼 내려서 그린다"""
    from PIL import Image, ImageDraw
    s, u0, v0 = cal; im = Image.new("L", (shape[1], shape[0]), 0); dr = ImageDraw.Draw(im)
    for p in gl.prims:
        if p["name"] == "lash": continue
        V = gl.skin(W[f:f + 1], p)[0]; V[:, 1] -= dz; U = np.stack([u0 + V[:, 0] / s, v0 - V[:, 1] / s], -1)
        for t in p["tri"]: dr.polygon([tuple(U[i]) for i in t], fill=255)
    return np.asarray(im) > 0


def armpit_gap(mask, cal, zj, x0=0.08, x1=0.22, down=0.2):
    """앞에서 본 윤곽에서 어깨관절의 높이 zj(m)부터 내려가며, 팔과 몸통 사이로 배경이 처음 보이는 줄까지의 깊이(cm), [L, R].
    겨드랑이 바로 아래부터 틈이 보이면 구멍처럼 보인다. 고치기 전 2 cm, 팔을 내린 그림은 팔 안쪽이 몸통에 붙어 내려간다(12-27)"""
    s, u0, v0 = cal; out = []
    for sg in (1, -1):
        ua, ub = sorted((int(u0 + sg * x0 / s), int(u0 + sg * x1 / s))); vj = int(v0 - zj / s); found = None
        for v in range(vj, int(v0 - (zj - down) / s)):
            row = mask[v, ua:ub]; on = np.nonzero(row)[0]
            if len(on) and (~row[on.min():on.max() + 1]).any(): found = v; break
        out.append(round(float((found - vj) * s * 100), 1) if found is not None else None)
    return out


def loop_seam(gl, W):
    """고리의 이음매: 끝 장면에서 첫 장면으로 넘어갈 때 손, 발, 머리, 머리카락 끝이 가슴뼈 기준으로 건너뛰는 거리(mm)를,
    그 점이 장면 안에서 한 장면 사이에 가장 크게 움직인 거리(2 mm보다 작으면 2 mm)로 나눈 몫. 1을 크게 넘으면 고리를 돌 때 튄다.
    [몸의 가장 큰 몫, 그 점의 건너뛴 거리 mm, 머리카락의 가장 큰 몫, 그 점의 거리 mm]. 장면 안만 재던 지표가 이음매의 튐을 못 보았다(12-27)"""
    ch = W[:, gl.joints[gl.jname.index("upper_chest")]]
    rel = lambda n: np.einsum("fji,fj->fi", ch[:, :3, :3], gl.joint(W, n) - ch[:, :3, 3])
    def worst(names):
        best = (0.0, 0.0)
        for n in names:
            P = rel(n); seam = np.linalg.norm(P[0] - P[-1]); step = np.linalg.norm(np.diff(P, axis=0), axis=-1).max()
            r = seam / max(step, 0.002)                                          # 거의 움직이지 않는 점(머리)이 1~2 mm로 크게 나오지 않게 2 mm를 바닥으로
            if r > best[0]: best = (r, seam)
        return [round(float(best[0]), 2), round(float(best[1] * 1000), 1)]
    body = [n for n in ("hand.L", "hand.R", "foot.L", "foot.R", "head") if n in gl.jname]
    hair = [n for n in gl.jname if n.startswith("hair.") and n.endswith(".3")]
    return worst(body) + (worst(hair) if hair else [None, None])


def hair_accel(gl, W, fps=30):
    """흘러내린 머리카락의 뼈가 가슴뼈 기준으로 움직이는 가속의 최대(m/s², 고리의 이음매 포함). 몸에 부딪혀 튀면 커진다(12-27, 고치기 전 걷기 26 m/s², 옛 판 7.5)"""
    names = [n for n in gl.jname if n.startswith("hair.")]
    if not names: return None
    ch = W[:, gl.joints[gl.jname.index("upper_chest")]]
    best = 0.0
    for n in names:
        P = np.einsum("fji,fj->fi", ch[:, :3, :3], gl.joint(W, n) - ch[:, :3, 3]); P = np.concatenate([P, P[:2]])
        best = max(best, float((np.linalg.norm(np.diff(P, 2, axis=0), axis=-1) * fps * fps).max()))
    return round(best, 1)


def hair_fit(gl, W, step=3):
    """흘러내린 머리카락(뼈 hair.<줄>.<단>)의 아래 두 단에서 몸의 겉까지의 거리 중앙값(mm)과, 가슴뼈 기준으로 아래 끝이 흔들리는 폭(가장 큰 줄, mm)"""
    names = [n for n in gl.jname if n.startswith("hair.")]
    if not names: return None, None
    low = [n for n in names if n.endswith(".2") or n.endswith(".3")]; tip = [n for n in names if n.endswith(".3")]
    body = [p for p in gl.prims if p["name"] not in ("hair", "strand", "lash")]
    from scipy.spatial import cKDTree
    d = []
    for f in range(0, len(W), step):
        V = np.concatenate([gl.skin(W[f:f + 1], p)[0] for p in body]); tree = cKDTree(V)
        d += list(tree.query(np.stack([gl.joint(W[f:f + 1], n)[0] for n in low]))[0])
    ch = W[:, gl.joints[gl.jname.index("upper_chest")]]
    sway = max(np.ptp(np.einsum("fji,fj->fi", ch[:, :3, :3], gl.joint(W, n) - ch[:, :3, 3]), axis=0).max() for n in tip)
    return round(float(np.median(d) * 1000), 0), round(float(sway * 1000), 0)


def foot_lift(gl, W, step=5):
    """서 있기에서 발뒤꿈치와 발끝(앞뒤 3 cm) 가운데 더 뜬 쪽의 높이(발에서 가장 낮은 점 기준, mm). 두 발과 장면의 중앙값. glTF에서는 -z가 앞이다"""
    p = [q for q in gl.prims if q["name"] in ("limb", "skin") and any(n.startswith("foot.") for n in gl.jname)]
    out = []
    for prim in p:
        for s in "LR":
            m = gl.part_weight(prim, ["foot." + s, "toe." + s]) > 0.5
            if m.sum() < 20: continue
            V = gl.skin(W[::step], prim)[:, m]; up, fwd = V[..., 1], -V[..., 2]
            for k in range(len(V)):
                y0 = up[k].min(); lo, hi = fwd[k].min(), fwd[k].max()
                out.append(max(up[k][fwd[k] < lo + 0.03].min(), up[k][fwd[k] > hi - 0.03].min()) - y0)
    return round(float(np.median(out) * 1000), 1) if out else None


def head_motion(gl, W):
    """머리의 세계 회전이 평균에서 벗어나는 폭(도, [숙임, 돌림, 기울임]). glTF의 x는 옆, y는 위, z는 앞뒤다"""
    i = gl.jname.index("head"); D = R.from_matrix(np.einsum("fij,jk->fik", W[:, gl.joints[i], :3, :3], gl.ibm[i][:3, :3]))
    rv = (D * D.mean().inv()).as_rotvec()
    return [round(float(np.degrees(np.ptp(rv[:, a]))), 1) for a in (0, 1, 2)]


def picture_mask(pic):
    """그림의 사람 윤곽: 흰 배경과 바닥의 그림자(색이 없는 회색)를 뺀다. 구멍은 작은 것만 메운다(두 다리 사이는 메우지 않는다)"""
    from PIL import Image
    from scipy import ndimage as nd
    img = np.asarray(Image.open(pic).convert("RGB"), np.float32); mx, mn = img.max(-1), img.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1); fg = (mn < 235) & ~((sat < 0.10) & (mx > 120))
    fg = nd.binary_opening(fg, iterations=2); lab, n = nd.label(fg); fg = lab == (np.argmax(np.bincount(lab.ravel())[1:]) + 1)
    holes = nd.binary_fill_holes(fg) & ~fg; hl, hn = nd.label(holes); size = np.bincount(hl.ravel()); small = (size < 300); small[0] = False
    return fg | small[hl]


def bumpiness(gl, W, k=4):
    p = [q for q in gl.prims if q["name"] == "limb"][0]; f = len(W) // 2; V = gl.skin(W[f:f + 1], p)[0]
    _, inv = np.unique(np.round(V, 5), axis=0, return_inverse=True); inv = inv.ravel(); n = inv.max() + 1    # 이음매에서 나뉜 점을 합친다
    P = np.zeros((n, 3)); np.add.at(P, inv, V); P /= np.bincount(inv, minlength=n)[:, None]; T = inv[p["tri"]]
    from scipy import sparse
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); A = sparse.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (n, n)).tocsr(); A.data[:] = 1
    M = sparse.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A; Q = P.copy()
    for _ in range(k): Q = Q + 0.5 * (M @ Q - Q)
    N = np.zeros_like(P); fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    for c in range(3): np.add.at(N, T[:, c], fn)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12); b = np.abs(((P - Q) * N).sum(1))
    neck = gl.joint(W[f:f + 1], "neck")[0, 1]; ank = max(gl.joint(W[f:f + 1], "foot." + s)[0, 1] for s in "LR") + 0.04
    hands = np.min([np.linalg.norm(P - gl.joint(W[f:f + 1], "hand." + s)[0], axis=1) for s in "LR"], 0)
    keep = (P[:, 1] < neck - 0.03) & (P[:, 1] > ank) & (hands > 0.1)
    return [round(float(np.percentile(b[keep], q) * 1000), 2) for q in (95, 99)]


def main(args):
    work = args[0]; pic = "inputs/people/lady-body-down.png"; items = []
    for a in args[1:]:
        if a.startswith("--picture="): pic = a.split("=", 1)[1]
        else: nm, path = a.split("=", 1); items.append((nm, path))
    from PIL import Image
    fg = picture_mask(pic)
    cal = np.load(os.path.join(work, "down.npz"))["cal"]
    res = {}
    for nm, path in items:
        gl = Glb(path); r = {"file_mb": round(os.path.getsize(path) / 1e6, 2), "triangles": int(sum(len(p["tri"]) for p in gl.prims)), "bones": len(gl.joints)}
        t, W = gl.sample("idle"); to = toe_out(gl, W); r["idle_toe_out"] = [round(float(x), 1) for x in to.mean(0)]
        r["idle_feet_gap_cm"] = round(float(np.abs(gl.joint(W, "foot.L")[:, 0] - gl.joint(W, "foot.R")[:, 0]).mean() * 100), 1)
        r["idle_arm_in_mm"] = round(float(penetration(gl, W).max() * 1000), 1)
        dz = gl.head_rise(W); sil = silhouette(gl, W, len(W) // 2, cal, fg.shape, dz); r["front_iou"] = round(float((sil & fg).sum() / (sil | fg).sum()), 3)
        zj = float(np.mean([gl.joint(W[len(W) // 2:len(W) // 2 + 1], "upper_arm." + s)[0, 1] for s in "LR"])) - dz
        r["idle_armpit_gap_cm"] = armpit_gap(sil, cal, zj); r["picture_armpit_gap_cm"] = armpit_gap(fg, cal, zj)
        rows = np.nonzero(fg.any(1))[0]; crotch = rows[0] + int(0.52 * (rows[-1] - rows[0]))   # 가랑이 높이쯤(키의 52%)보다 위만: 다리의 길이는 사용자가 정한 것이라 빼고 잰다
        up = np.zeros_like(fg); up[:crotch] = True
        r["front_iou_upper"] = round(float((sil & fg & up).sum() / ((sil | fg) & up).sum()), 3)
        r["idle_hair_gap_mm"], r["idle_hair_sway_mm"] = hair_fit(gl, W)
        r["idle_foot_lift_mm"] = foot_lift(gl, W)
        r["idle_head_deg"] = head_motion(gl, W)
        r["idle_loop_seam"] = loop_seam(gl, W); r["idle_hair_acc"] = hair_accel(gl, W); r["idle_knee_vs_toe"] = knee_vs_toe(gl, W)
        r["idle_bump_mm"] = bumpiness(gl, W)
        d = gl.joint(W, "head") - gl.joint(W, "neck"); r["idle_neck_lean_deg"] = round(float(np.degrees(np.arctan2(d[:, 0], d[:, 1])).mean()), 1)
        r["idle_head_off_mm"] = round(float((gl.joint(W, "head")[:, 0] - gl.joint(W, "hips")[:, 0]).mean() * 1000), 1)
        allv = np.concatenate([gl.skin(W[:1], p)[0] for p in gl.prims]); r["height_m"] = round(float(allv[:, 1].max() - allv[:, 1].min()), 3)
        t, W = gl.sample("walk"); to = toe_out(gl, W); st = stance(gl, W, 30)
        r["walk_toe_out"] = [round(float(to[st[:, k], k].mean()), 1) if st[:, k].any() else None for k in range(2)]
        gap = (gl.joint(W, "foot.L")[:, 0] - gl.joint(W, "foot.R")[:, 0]); r["walk_feet_gap_min_cm"] = round(float(gap.min() * 100), 1)
        r["walk_arm_in_mm"] = round(float(penetration(gl, W).max() * 1000), 1)
        r["walk_hair_gap_mm"], r["walk_hair_sway_mm"] = hair_fit(gl, W)
        r["walk_head_deg"] = head_motion(gl, W)
        r["walk_loop_seam"] = loop_seam(gl, W); r["walk_hair_acc"] = hair_accel(gl, W); r["walk_knee_vs_toe"] = knee_vs_toe(gl, W)
        res[nm] = r; print(nm, r, flush=True)
    json.dump(res, open(os.path.join(work, "judge.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1:])
