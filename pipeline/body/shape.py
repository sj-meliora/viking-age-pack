"""shape.py: 바탕 메시(MakeHuman)를 그림의 자세로 놓고, 세 그림의 윤곽에 맞춰 휜다. 머리와 목은 0.1.102의 점으로 둔다.

쓰는 법: python3 pipeline/body/shape.py pipeline/body/lady.json <작업 폴더>   (see.py를 먼저 돌린다)
결과: <작업 폴더>/shape.npz (점, 면, 관절의 목표, 바탕 메시의 뼈 163개의 머리와 꼬리), shape.jpg (확인 그림), shape-posed.jpg (자세만 맞춘 것)

1. 높이: 발바닥, 무릎, 엉덩이, 목의 아래 끝, 정수리의 높이를 그림과 머리에 맞춰 몸통과 다리를 위아래로 늘이고 줄인다.
2. 자세: 팔과 다리를 그림의 관절(어깨, 팔꿈치, 손목, 엉덩이, 무릎, 발목)로 돌리고 길이를 맞춘다. 가중치는 MakeHuman의 것이다.
   왼쪽과 오른쪽은 같게 한다(두 쪽의 평균). 발끝은 그림에서 잰 방향으로 둔다.
3. 윤곽: 메시를 그림마다 투영해 윤곽의 점을 그림의 윤곽으로 당긴다. 옮긴 거리가 메시를 따라 매끄럽게 퍼지게 풀고(변위의 라플라시안),
   여러 번 되풀이한다. 머리카락, 수영복의 끈, 손과 발은 당기지 않는다.
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd, sparse
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(__file__))
import common as C
import skull as SK

SIDES = ("L", "R")


def rot(a, b):
    """a 방향을 b 방향으로 돌리는 가장 작은 회전"""
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b); v = np.cross(a, b); c = float(a @ b); s = np.linalg.norm(v)
    if s < 1e-9: return np.eye(3)
    k = v / s; K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]]); t = np.arctan2(s, c)
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K


def along(d, k):
    """d 방향으로만 k배 늘이는 행렬"""
    d = d / np.linalg.norm(d); return np.eye(3) + (k - 1) * np.outer(d, d)


class Template:
    @classmethod
    def of(cls, cfg):
        """설정의 바탕 메시에 shape.morph의 MakeHuman 변형(target)을 비율대로 더한 것. 모든 단계가 같은 바탕을 쓰도록 여기서만 만든다"""
        tp = cls(C.at(cfg["shape"]["template"])); m = cfg["shape"].get("morph")
        if m:
            fwd = m.get("forward", 1.0)   # 앞으로 나오는 몫만 줄이는 배율: 옆 그림의 윤곽이 나머지를 눌러 납작하게 만들지 않게 한다
            inv = np.full(int(tp.base.max()) + 1, -1); inv[tp.base] = np.arange(len(tp.base))
            for name, w in m["targets"].items():
                for line in open(C.at(os.path.join(m["dir"], name))):
                    if line.startswith("#") or not line.strip(): continue
                    t = line.split(); k = int(t[0]); i = inv[k] if k < len(inv) else -1
                    if i >= 0: x, y, z = map(float, t[1:4]); tp.v[i] += w * m["scale"] * np.array([x, -z * fwd, y])   # MakeHuman: dm, Y가 위, +Z가 앞
        return tp

    def moved(self, cfg, name, frac):
        """MakeHuman 변형 파일(name)이 가장 많이 옮기는 점의 frac배 넘게 옮기는 점 (가슴의 봉긋한 곳만 고른다: 파일은 빗장뼈까지 조금씩 옮긴다)"""
        m = cfg["shape"]["morph"]; inv = np.full(int(self.base.max()) + 1, -1); inv[self.base] = np.arange(len(self.base))
        rows = [l.split() for l in open(C.at(os.path.join(m["dir"], name))) if l.strip() and not l.startswith("#")]
        k = np.array([int(r[0]) for r in rows]); d = np.linalg.norm(np.array([[float(x) for x in r[1:4]] for r in rows]), axis=1)
        ok = (k < len(inv)); k, d = k[ok], d[ok]; i = inv[k]; ok = i >= 0
        sel = np.zeros(len(self.v), bool); sel[i[ok][d[ok] >= frac * d.max()]] = True
        return sel

    def listed(self, cfg, name, grow=0):
        """MakeHuman 변형 파일(name)이 옮기는 점 (바탕 메시의 번호로), grow 고리만큼 넓힌 것"""
        m = cfg["shape"]["morph"]; inv = np.full(int(self.base.max()) + 1, -1); inv[self.base] = np.arange(len(self.base))
        k = [int(l.split()[0]) for l in open(C.at(os.path.join(m["dir"], name))) if l.strip() and not l.startswith("#")]
        sel = np.zeros(len(self.v), bool); i = inv[[x for x in k if x < len(inv)]]; sel[i[i >= 0]] = True
        for _ in range(grow):
            nb = sel[self.tris].any(1); sel[np.unique(self.tris[nb])] = True
        return sel

    def __init__(self, path):
        z = np.load(path)
        self.base = z["base"]; self.v = z["v"].astype(np.float64); self.f = z["f"]; self.group = z["group"]; self.bones = [str(b) for b in z["bones"]]
        self.heads, self.tails = z["heads"].astype(np.float64), z["tails"].astype(np.float64)
        self.W = np.zeros((len(self.v), len(self.bones)), np.float32); np.add.at(self.W, (z["wi"], z["wb"]), z["wv"])
        self.W /= np.maximum(self.W.sum(1, keepdims=True), 1e-9)
        self.tris = np.concatenate([self.f[:, [0, 1, 2]], self.f[:, [0, 2, 3]]]); self.tris = self.tris[self.tris[:, 1] != self.tris[:, 2]]
        self.body = np.zeros(len(self.v), bool); self.body[np.unique(self.f[self.group == 0])] = True

    def head(self, b): return self.heads[self.bones.index(b)]

    def weight(self, prefixes, side=None):
        """이름이 prefixes로 시작하는 뼈의 가중치 합"""
        cols = [i for i, b in enumerate(self.bones) if any(b.startswith(p) for p in prefixes) and (side is None or b.endswith("." + side))]
        return self.W[:, cols].sum(1).astype(np.float64)


def targets(see, cfg):
    """그림에서 잰 관절을 3D로: x는 앞과 뒤 그림(두 쪽 평균), z는 세 그림의 평균, y는 옆 그림. 왼쪽과 오른쪽은 같게 한다"""
    J = {r[0]: np.array(r[1:], float) for r in see["joints"]}
    def get(nm, views=("front", "back")):
        p = [J[v + ":" + nm + "." + s] for v in views for s in SIDES if J[v + ":" + nm + "." + s][2] > 0.5]
        return np.mean([abs(q[0]) for q in p]), np.mean([q[1] for q in p])
    T = {}
    for nm in ("shoulder", "elbow", "wrist", "hip", "knee"):
        x, z = get(nm); T[nm] = np.array([x, np.nan, z])
    x, _ = get("ankle"); T["ankle"] = np.array([x, np.nan, get("ankle", ("back",))[1]])        # 앞 그림의 발목은 5 cm 높게 잡힌다
    sy = np.mean([J["left:shoulder." + s][0] for s in SIDES]); T["shoulder"][1] = T["elbow"][1] = T["wrist"][1] = sy  # 팔은 옆으로 곧게 (Claude가 정한 결정)
    T["hip"][1] = np.mean([J["left:hip." + s][0] for s in SIDES])
    return T


def side_center(see, z):
    """옆 그림에서 높이 z의 다리 윤곽의 가운데 y (무릎과 발목은 MediaPipe가 옆에서 못 찾는다)"""
    m = see["mask.left"]; s, u0, v0 = see["cal.left"]; r = int(round(v0 - z / s)); c = np.nonzero(m[r])[0]
    return C.to_model("left", (c.min() + c.max()) / 2, r, see["cal.left"])[0]


def vertical(tp, head, T, floor):
    """몸통과 다리를 위아래로: [발바닥, 무릎, 엉덩이, 목의 아래 끝, 정수리] 높이를 그림과 머리의 높이에 맞춘 조각 선형의 함수"""
    def same(p):                                              # 바탕 메시와 0.1.102는 점의 번호가 같다: 그 자리 가까운 점들이 0.1.102에서 있는 높이
        i = cKDTree(tp.v[tp.body]).query(p, 24)[1]; i = np.nonzero(tp.body)[0][i]; return p[2] + float(np.mean(head.v[i, 2] - tp.v[i, 2]))
    neck0 = tp.head("neck01"); top = tp.v[np.argmax(tp.v[:, 2])]
    src = [0.0, tp.head("lowerleg01.L")[2], tp.head("upperleg01.L")[2], neck0[2], top[2]]
    dst = [floor, T["knee"][2], T["hip"][2], same(neck0), same(top)]
    return lambda z: np.interp(z, src, dst), src, dst


def pose(tp, head, T, see, floor, toe_out):
    """높이를 맞추고 팔다리를 그림의 관절로 돌린다. 반환: 새 점, 쓴 관절"""
    fz, src, dst = vertical(tp, head, T, floor)
    V0 = tp.v; out = V0.copy(); out[:, 2] = fz(V0[:, 2])
    arm = {s: tp.weight(("upperarm", "lowerarm", "wrist", "metacarpal", "finger"), s) for s in SIDES}
    sh1 = {s: tp.weight(("shoulder01",), s) for s in SIDES}
    leg = {s: tp.weight(("upperleg", "lowerleg", "foot", "toe"), s) for s in SIDES}
    used = {}; seg = {}                                           # seg: 팔다리의 마디마다 쓴 변환 (뼈의 머리와 꼬리를 같은 변환으로 옮긴다)
    acc = np.zeros_like(V0); wsum = np.zeros(len(V0))
    for s in SIDES:
        sg = 1 if s == "L" else -1; M = lambda p: np.array([sg * p[0], p[1], p[2]])
        # 팔: 어깨는 높이만 맞춘 바탕의 자리, 팔꿈치와 손목은 그림
        s0, e0, w0 = tp.head("upperarm01." + s), tp.head("lowerarm01." + s), tp.head("wrist." + s)
        st = np.array([s0[0], s0[1], fz(s0[2])]); et, wt = M(T["elbow"]), M(T["wrist"])
        Ru = rot(e0 - s0, et - st); Su = along(e0 - s0, np.linalg.norm(et - st) / np.linalg.norm(e0 - s0))
        Rf = rot(Ru @ (w0 - e0), wt - et) @ Ru; Sf = along(w0 - e0, np.linalg.norm(wt - et) / np.linalg.norm(w0 - e0))
        up = tp.weight(("upperarm",), s); fo = tp.weight(("lowerarm",), s); ha = tp.weight(("wrist", "metacarpal", "finger"), s)
        half = Rotation.from_rotvec(Rotation.from_matrix(Ru).as_rotvec() * 0.5).as_matrix()      # 어깨 쪽 뼈(shoulder01)는 반만 돈다
        arm_seg = {"up": lambda x, st=st, s0=s0, M=Ru @ Su: st + (x - s0) @ M.T, "fo": lambda x, et=et, e0=e0, M=Rf @ Sf: et + (x - e0) @ M.T,
                   "ha": lambda x, wt=wt, w0=w0, M=Rf: wt + (x - w0) @ M.T, "sh": lambda x, st=st, s0=s0, M=half: st + (x - s0) @ M.T}
        for w, k in ((up, "up"), (fo, "fo"), (ha, "ha"), (sh1[s], "sh")):
            acc += w[:, None] * arm_seg[k](V0); wsum += w; seg[k + "." + s] = arm_seg[k]
        # 다리: 엉덩이, 무릎, 발목은 그림. 발은 발목에서 발끝의 방향을 돌린다
        h0, k0, a0 = tp.head("upperleg01." + s), tp.head("lowerleg01." + s), tp.head("foot." + s)
        ht, kt, at = M(T["hip"]), M(T["knee"]), M(T["ankle"])
        kt[1] = side_center(see, kt[2]); at[1] = side_center(see, at[2]); ht[1] = T["hip"][1]
        Rt = rot(k0 - h0, kt - ht); St = along(k0 - h0, np.linalg.norm(kt - ht) / np.linalg.norm(k0 - h0))
        Rs = rot(Rt @ (a0 - k0), at - kt) @ Rt; Ss = along(a0 - k0, np.linalg.norm(at - kt) / np.linalg.norm(a0 - k0))
        toe0 = tp.head("toe2-1." + s) - a0; f0 = np.array([toe0[0], toe0[1], 0.0]); f1 = np.array([sg * np.sin(np.radians(toe_out)), -np.cos(np.radians(toe_out)), 0.0])
        Rfoot = rot(Rs @ f0 * [1, 1, 0], f1) @ Rs
        th = tp.weight(("upperleg",), s); sn = tp.weight(("lowerleg",), s); ft = tp.weight(("foot", "toe"), s)
        leg_seg = {"th": lambda x, ht=ht, h0=h0, M=Rt @ St: ht + (x - h0) @ M.T, "sn": lambda x, kt=kt, k0=k0, M=Rs @ Ss: kt + (x - k0) @ M.T,
                   "ft": lambda x, at=at, a0=a0, M=Rfoot: at + (x - a0) @ M.T}
        for w, k in ((th, "th"), (sn, "sn"), (ft, "ft")):
            acc += w[:, None] * leg_seg[k](V0); wsum += w; seg[k + "." + s] = leg_seg[k]
        used.update({"shoulder." + s: st, "elbow." + s: et, "wrist." + s: wt, "hip." + s: ht, "knee." + s: kt, "ankle." + s: at})
        print("%s: 팔 %.1f도 올림, 아래팔 길이 %.3f배, 위팔 %.3f배 | 넓적다리 %.3f배, 정강이 %.3f배, 발끝을 %.1f도 돌림"
              % (s, np.degrees(np.arccos(np.clip(np.trace(Ru) / 2 - 0.5, -1, 1))), np.linalg.norm(wt - et) / np.linalg.norm(w0 - e0),
                 np.linalg.norm(et - st) / np.linalg.norm(e0 - s0), np.linalg.norm(kt - ht) / np.linalg.norm(k0 - h0),
                 np.linalg.norm(at - kt) / np.linalg.norm(a0 - k0), np.degrees(np.arctan2(np.cross(Rs @ f0 * [1, 1, 0], f1)[2], (Rs @ f0 * [1, 1, 0]) @ f1))))
    keep = 1 - np.clip(wsum, 0, 1)
    out = out * keep[:, None] + acc
    print("높이의 조각: 바탕", np.round(src, 3), "→ 그림과 머리", np.round(dst, 3))
    return out, used, bone_ends(tp, seg, fz), seg


SEGMENT = (("upperarm", "up"), ("lowerarm", "fo"), ("wrist", "ha"), ("metacarpal", "ha"), ("finger", "ha"), ("shoulder01", "sh"),
           ("upperleg", "th"), ("lowerleg", "sn"), ("foot", "ft"), ("toe", "ft"))


def bone_ends(tp, seg, fz):
    """바탕 메시의 뼈 163개의 머리와 꼬리를 메시와 같은 변환으로 옮긴다: 팔다리의 뼈는 그 마디의 변환, 나머지는 높이만 맞춘다"""
    H, T = tp.heads.copy(), tp.tails.copy()
    for i, b in enumerate(tp.bones):
        k = next((k for p, k in SEGMENT if b.startswith(p)), None)
        if k and b[-2:] in (".L", ".R"):
            f = seg[k + b[-2:]]; H[i], T[i] = f(tp.heads[i][None])[0], f(tp.tails[i][None])[0]
        else:
            H[i, 2], T[i, 2] = fz(tp.heads[i, 2]), fz(tp.tails[i, 2])
    return H, T


def laplacian(n, tris):
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]); e = np.unique(np.sort(e, 1), axis=0)
    A = sparse.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (n, n)).tocsr(); A.data[:] = 1
    d = np.asarray(A.sum(1)).ravel(); return sparse.diags(np.where(d > 0, 1, 0)) - sparse.diags(1 / np.maximum(d, 1)) @ A


def render(V, tris, view, cal, shape, scale=0.5):
    """메시를 그림의 화소로 투영해 칠한 윤곽 (반 배율)"""
    q = C.to_pixel(view, V, cal) * scale; im = Image.new("L", (int(shape[1] * scale), int(shape[0] * scale)), 0); d = ImageDraw.Draw(im)
    for t in tris: d.polygon([tuple(q[t[0]]), tuple(q[t[1]]), tuple(q[t[2]])], fill=255)
    return np.asarray(im) > 0


def normals(V, tris):
    n = np.zeros_like(V); fn = np.cross(V[tris[:, 1]] - V[tris[:, 0]], V[tris[:, 2]] - V[tris[:, 0]])
    for i in range(3): np.add.at(n, tris[:, i], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def rim_vertices(V, tris, N, view, cal, shape, skip):
    """메시를 그림에 투영했을 때 윤곽에 놓이는 점(시선과 거의 직각인 면의 점)"""
    dview = np.array([0, 1, 0]) if view in ("front", "back") else np.array([1, 0, 0])
    mk = render(V, tris, view, cal, shape); rim = mk & ~nd.binary_erosion(mk)
    dt = nd.distance_transform_edt(~rim); q = C.to_pixel(view, V, cal) * 0.5
    qi = np.clip(np.round(q).astype(int), 0, [mk.shape[1] - 1, mk.shape[0] - 1])
    return np.nonzero((np.abs(N @ dview) < 0.4) & (dt[qi[:, 1], qi[:, 0]] < 1.5) & ~skip)[0], q, mk


def march(V, N, idx, q, view, cal, pm, reach):
    """윤곽의 점에서 그 점의 법선을 따라 그림의 윤곽까지 걷는다 (반 배율 화소).
    그림의 몸 안에서 시작하면 바깥으로, 몸 밖에서 시작하면 안으로 걷는다. 반환: 법선 방향으로 옮길 거리(화소, 못 찾으면 nan), 화면의 법선"""
    n2 = C.to_pixel(view, V[idx] + 0.005 * N[idx], cal) - C.to_pixel(view, V[idx], cal)
    n2 /= np.maximum(np.linalg.norm(n2, axis=1, keepdims=True), 1e-12)
    h, w = pm.shape; t = np.arange(0.5, reach + 0.01, 0.5)
    def inside(p):
        x = np.clip(np.round(p[..., 0]).astype(int), 0, w - 1); y = np.clip(np.round(p[..., 1]).astype(int), 0, h - 1); return pm[y, x]
    q0 = q[idx]; in0 = inside(q0)
    out_t = inside(q0[:, None] + n2[:, None] * t[None, :, None]); in_t = inside(q0[:, None] - n2[:, None] * t[None, :, None])
    first_out = np.where((~out_t).any(1), t[np.argmax(~out_t, 1)] - 0.25, np.nan)       # 안에서 바깥으로 나가는 곳
    first_in = np.where(in_t.any(1), -(t[np.argmax(in_t, 1)] - 0.25), np.nan)          # 밖에서 안으로 들어가는 곳
    return np.where(in0, first_out, first_in), n2


def fit(V, tris, tp, head, see, imgs, cfg, out):
    F = cfg["shape"]["fit"]; n = len(V); L = laplacian(n, tris)
    pin_w = np.zeros(n); pin_to = V.copy(); z = head.v[:, 2]
    hk = neck_pin(head, F) > 0                                                          # 0.1.102에 묶는 머리와 목: 윤곽으로 당기지 않는다
    k0 = np.zeros(n, bool); k0[np.unique(head.face_t[head.face_kind == 0])] = True; k1 = hk & ~k0
    fixed = k0 | ~tp.body                                                               # 머리와 눈의 도우미는 0.1.102 그대로
    pin_w = neck_pin(head, F); pin_w[fixed] = 1.0
    pin_to[hk | ~tp.body] = head.v[hk | ~tp.body]
    LL = (L.T @ L).tocsc(); log = []; V_start = V.copy()
    # 팔과 손은 어느 그림도 앞뒤(y)를 정하지 않는다(옆 그림에서는 몸통과 겹친다). 그냥 두면 매끄럽게 펴는 항이 어깨의 움직임을 팔 끝까지 곧게 늘려서
    # 팔이 뼈보다 10 cm 뒤로 밀린다. 그래서 팔과 손의 앞뒤 움직임은 0에 묶는다 (12-27에 찾았다)
    stay_y = np.clip(tp.weight(("upperarm", "lowerarm", "wrist", "metacarpal", "finger")), 0, 1) * F["arm_y"]
    # 옆 그림에서 등의 윤곽을 머리카락과 수영복의 끈이 가리는 높이도 앞뒤를 정하는 그림이 없다: 같은 까닭으로 묶는다(아래 끝은 5 cm에 걸쳐 풀어 준다)
    N0 = normals(V, tris); z0 = F["hair"]["left"][0]
    stay_y = np.maximum(stay_y, F["arm_y"] * ((N0[:, 1] > 0.2) & tp.body) * np.clip((V[:, 2] - z0) / 0.05, 0, 1))
    for it in range(F["iterations"]):
        N = normals(V, tris); rows = {0: [], 1: [], 2: []}
        for view in ("front", "left", "back"):
            cal = see["cal." + view]; ax, sg = C.view_axis(view); pm = picture_mask(see, view)
            idx, q, _ = rim_vertices(V, tris, N, view, cal, see["mask." + view].shape, skips(V, N, tp, hk, view, F, "hair.front" in see))
            d, n2 = march(V, N, idx, q, view, cal, pm, F["reach"] * 0.5)
            ok = np.isfinite(d); idx, dd = idx[ok], d[ok, None] * n2[ok]; s = cal[0] / 0.5
            rows[ax].append((idx, sg * dd[:, 0] * s)); rows[2].append((idx, -dd[:, 1] * s))
            log.append((it, view, len(idx), float(np.median(np.abs(d[ok])) * s * 1000) if ok.any() else 0))
        Dn = np.zeros_like(V)
        for c in range(3):
            idx = np.concatenate([r[0] for r in rows[c]]) if rows[c] else np.zeros(0, int); b = np.concatenate([r[1] for r in rows[c]]) if rows[c] else np.zeros(0)
            A = sparse.coo_matrix((np.full(len(idx), F["pull"]), (idx, idx)), (n, n)).tocsr()
            rhs = np.bincount(idx, weights=b * F["pull"], minlength=n)
            P = sparse.diags(pin_w * F["pin"] + (stay_y if c == 1 else 0)); rhs = rhs + pin_w * F["pin"] * (pin_to[:, c] - V[:, c])
            M = (LL * F["smooth"] + A + P + sparse.identity(n) * 1e-6).tocsc()
            Dn[:, c] = splu(M).solve(rhs)
        V = V + Dn
        print("%d번째: 당긴 점 %s, 옮긴 거리 중앙 %.2f mm" % (it + 1, " ".join("%s %d(어긋남 %.1f mm)" % (l[1], l[2], l[3]) for l in log[-3:]), np.median(np.linalg.norm(Dn[tp.body], axis=1)) * 1000))
    # 목 뒤의 띠: 어깨 위를 앞 그림에 맞춰 올린 움직임이 등의 가운데로 번지는데, 바로 위의 목은 0.1.102에 묶여 있어 그 사이가 접힌다.
    # 띠 안의 움직임은 띠 밖(아래의 등, 옆의 승모근, 위의 0.1.102)에서 고르게 이어 받는다 (조화 보간, 12-27)
    a, b, xm = F["neck_relax"]
    band = (V_start[:, 2] > a) & (V_start[:, 2] < b) & (np.abs(V_start[:, 0]) < xm) & (N0[:, 1] > 0.2) & tp.body & ~fixed
    if band.any():
        D = V - V_start; B = np.nonzero(band)[0]; O = np.nonzero(~band)[0]; L = L.tocsr()
        LBB = L[B][:, B].tocsc(); LBO = L[B][:, O]
        for c in range(3): D[B, c] = splu(LBB).solve(-(LBO @ D[O, c]))
        V = V_start + D
        print("목 뒤의 띠 %d점의 움직임을 이어 받았다" % len(B))
    V[fixed] = head.v[fixed]
    return V, log


def smooth_base(V, tris, tp, head, F, B):
    """바탕 메시의 잔 굴곡을 고르게 편다 (타우빈 평활: 부피를 줄이지 않고 몇 cm보다 작은 혹과 주름만 지운다).
    MakeHuman 바탕은 무릎 뒤, 허리 뒤, 배에 잔 굴곡이 있고, 관절에 맞춰 돌리면 사타구니와 엉덩이에 접힌 자국이 더해진다.
    머리와 0.1.102에 묶인 목, 손, 발은 그대로 두고, 그 경계에서 몇 고리에 걸쳐 서서히 푼다. 윤곽은 이어지는 맞추기가 그림에 되돌린다 (12-27)"""
    n = len(V); e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]); e = np.unique(np.sort(e, 1), axis=0)
    A = sparse.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (n, n)).tocsr(); A.data[:] = 1
    M = sparse.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
    def grow(m, k):
        m = m.astype(float)
        for _ in range(k): m = np.maximum(m, M @ m)
        return m
    def taubin(V, hold):
        w = 1 - np.clip(grow(hold, B["ramp"]), 0, 1); w[hold] = 0; V = V.copy()
        for _ in range(B["iters"]):
            for f in (B["lam"], B["mu"]): V = V + (f * w)[:, None] * (M @ V - V)
        return V, w
    hold = (neck_pin(head, F) > 0) | ~tp.body | (tp.weight(("wrist", "metacarpal", "finger")) > 0.3) | (tp.weight(("foot", "toe")) > 0.3)
    # 오목하게 패인 곳은 펴면 벽이 상자처럼 서거나 가시가 돋는다: 배꼽과, 한 번 펴 보아 크게 움직이는 곳(사타구니)은 그대로 둔다
    tv = tp.v; Hb = tv[tp.body, 2].max(); c = np.nonzero(tp.body & (np.abs(tv[:, 0]) < 0.01) & (tv[:, 2] > 0.55 * Hb) & (tv[:, 2] < 0.65 * Hb) & (tv[:, 1] < 0))[0]          # 배꼽은 키의 0.6쯤(가슴 사이의 골은 0.7)
    near = lambda i: np.linalg.norm(tv - tv[i], axis=1)
    depth = np.array([tv[i, 1] - tv[(near(i) < 0.03) & (near(i) > 0.015) & tp.body, 1].mean() for i in c]); navel = c[np.argmax(depth)]
    trial, _ = taubin(V, hold); big = np.linalg.norm(trial - V, axis=1) > B["hold_mm"] / 1000
    hold = hold | (near(navel) < B["navel_r"]) | (grow(big, 2) > 0)
    V0 = V; V, w = taubin(V, hold); d = np.linalg.norm(V - V0, axis=1)
    print("바탕의 잔 굴곡을 폈다(%d번, 배꼽 높이 %.3f m, 그대로 둔 오목한 곳 %d점): 옮긴 거리 중앙 %.2f mm, 95%% %.1f mm, 최대 %.1f mm"
          % (B["iters"], V0[navel, 2], int((grow(big, 2) > 0).sum()), np.median(d[w > 0]) * 1000, np.percentile(d[w > 0], 95) * 1000, d.max() * 1000))
    return V


def leg_span(used):
    hip = np.mean([used["hip.L"][2], used["hip.R"][2]]); ank = np.mean([used["ankle.L"][2], used["ankle.R"][2]])
    return hip - ank


def stretch_legs(V, BH, BT, used, floor, top, L):
    """허벅지와 종아리를 위아래로 늘여서 파일 안의 키를 L["height"]로 만든다. 엉덩관절 위는 그대로 두고(머리는 0.1.102의 자리 그대로), 발은 그만큼 내린다.
    엉덩관절과 발목에서는 늘이는 몫을 band 폭 안에서 부드럽게 0으로 줄여서 꺾인 자국이 생기지 않게 한다. 사용자가 7.8등신을 골랐다(12-27).
    마지막에 낸 [늘이기 전의 높이, 늘인 뒤의 높이] 표는 views.py가 원본 그림의 다리를 모형처럼 늘여 그리는 데 쓴다."""
    hip = np.mean([used["hip.L"][2], used["hip.R"][2]]); ank = np.mean([used["ankle.L"][2], used["ankle.R"][2]]); b = L["band"]
    add = L["height"] - (top - floor); k = add / (hip - ank)
    zs = np.linspace(floor - 0.3, top + 0.3, 40001); dz = zs[1] - zs[0]
    ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
    w = ss((hip + b - zs) / (2 * b)) * ss((zs - ank + b) / (2 * b))         # 엉덩관절과 발목 사이에서 1
    cum = np.concatenate([[0], np.cumsum((w[1:] + w[:-1]) / 2 * dz)]); above = cum[-1] - cum
    f = zs - k * above                                                       # 위에서부터 늘인 만큼 아래로 내린다
    m = lambda z: np.interp(z, zs, f)
    V = V.copy(); V[:, 2] = m(V[:, 2]); BH = BH.copy(); BH[:, 2] = m(BH[:, 2]); BT = BT.copy(); BT[:, 2] = m(BT[:, 2])
    used = {n: np.array([p[0], p[1], m(p[2])]) for n, p in used.items()}
    return V, BH, BT, used, float(m(floor)), add, np.stack([zs[::10], f[::10]])


def stretch_arms(V, BH, BT, used, tp, k, band):
    """T 자세에서 위팔과 아래팔(어깨관절에서 손목까지)을 바깥으로 k배 늘이고, 손은 모양 그대로 바깥으로 옮긴다. 팔과 손에 묶인 점만 그 몫만큼 움직인다.
    다리만 늘이면 팔을 내렸을 때 손끝이 키의 0.43에 와서, 0.1.102(0.40)보다 팔이 짧아 보였다. 다리와 같은 배율이면 그림의 팔과 다리의 비가 돌아온다(12-27, 제안)."""
    pref = ("clavicle", "shoulder", "upperarm", "lowerarm", "wrist", "metacarpal", "finger")
    ss = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
    V = V.copy(); BH = BH.copy(); BT = BT.copy(); used = dict(used)
    for s, sg in (("L", 1), ("R", -1)):
        sh = abs(used["shoulder." + s][0]); wr = abs(used["wrist." + s][0])
        xs = np.linspace(0, 1.2, 24001); dx = xs[1] - xs[0]
        w = ss((xs - sh + band) / (2 * band)) * ss((wr + band - xs) / (2 * band))        # 어깨관절과 손목 사이에서 1
        cum = np.concatenate([[0], np.cumsum((w[1:] + w[:-1]) / 2 * dx)]); g = xs + (k - 1) * cum
        m = lambda a: np.interp(a, xs, g)
        wa = np.clip(tp.weight(pref, s), 0, 1); sel = np.sign(V[:, 0]) == sg
        V[:, 0] = np.where(sel, V[:, 0] + (sg * m(np.abs(V[:, 0])) - V[:, 0]) * wa, V[:, 0])
        for B in (BH, BT):
            for i, nm in enumerate(tp.bones):
                if nm.endswith("." + s) and nm.startswith(pref): B[i, 0] = sg * m(abs(B[i, 0]))
        for j in ("elbow", "wrist"): p = used["%s.%s" % (j, s)].copy(); p[0] = sg * m(abs(p[0])); used["%s.%s" % (j, s)] = p
        print("%s: 팔(어깨관절 %.3f에서 손목 %.3f까지)을 %.3f배, %.1f mm 늘임" % (s, sh, wr, k, (k - 1) * (wr - sh) * 1000))
    return V, BH, BT, used


def neck_pin(head, F):
    """0.1.102에 묶는 몫: 머리는 1, 목은 아래로, 옆으로 갈수록 0에 가깝게(승모근은 묶지 않는다: 0.1.102는 팔을 내린 자세라 T 자세의 어깨와 맞지 않는다)"""
    w = np.zeros(len(head.v)); k0 = np.unique(head.face_t[head.face_kind == 0]); k1 = np.setdiff1d(head.idx, k0)
    a, b, xm = F["neck_free"]; z = head.v[k1, 2]
    w[k1] = np.clip((z - a) / (b - a), 0, 1) * np.clip((xm - np.abs(head.v[k1, 0])) / 0.02, 0, 1); w[k0] = 1.0
    return w


def skin_back(see, img, sil, B):
    """옆 그림에서 맨몸의 등이 끝나는 곳: [(높이 z, 등의 가장 뒤 y)](m). 분할 모델의 '몸'에는 비키니 끈과 머리카락 물결이 섞여서
    그대로 쓰면 끈을 등으로 잡는다(12-27, 사용자: "끈이랑 등을 구분 못하면 어떻게 해?"). 그래서 줄마다 모형의 등보다 B["start"] m 안쪽(살)에서
    뒤로 걸으며 살빛이 끝나는 곳을 찾고, 살을 끝낸 것이 흰 배경이거나 끈(가로로 B["string_w"] m보다 좁은 수영복 색)의 안쪽 면인 줄만 쓴다.
    가로로 넓은 수영복 띠에 닿은 줄은 쓰지 않는다. 둘레(B["window"] m)의 중앙값에서 B["outlier"] m 넘게 벗어난 줄도 버린다.
    B["hair_to"]가 있으면 그 높이 아래에서 머리카락이 끝낸 줄도 쓴다: 살이 머리카락이 시작하는 곳까지는 보이므로 등은 적어도 거기까지 있어야 한다.
    머리카락 물결 때문에 줄마다 튀어서, B["hair_window"] m 창의 낮은 백분위(가장 앞쪽에 가까운 값)를 쓰고, 등을 그 앞에서 뒤로 미는 데만 쓴다.
    돌려주는 셋째 열: 0 = 그 자리에 맞춤(배경, 끈), 1 = 적어도 거기까지(머리카락)"""
    s, u0, v0 = see["cal.left"]; ax, sg = C.view_axis("left"); sg = int(np.sign(sg)); W = img.shape[1]
    lum = img.mean(-1); bg = lum > B["bg_lum"]; navy = (lum < B["suit_lum"]) & (img[..., 2] > img[..., 0] - B["suit_blue"])
    stop = bg | navy | see["hair.left"]; out = []; hr = []; told = {"배경": 0, "끈": 0, "머리카락": 0, "띠": 0}
    for v in range(int(round(v0 - B["to"] / s)), int(round(v0 - B["from"] / s)) + 1):
        k = np.nonzero(sil[v])[0]
        if not len(k): continue
        x = x0 = int(k.max() if sg > 0 else k.min()) - sg * int(round(B["start"] / s))
        if stop[v, x0]: continue
        while 0 < x < W - 1 and not stop[v, x]: x += sg
        if see["hair.left"][v, x] and not navy[v, x]:
            told["머리카락"] += 1
            if (v0 - v) * s <= B.get("hair_to", -1): hr.append(((v0 - v) * s, (x - sg * 0.5 - u0) * s * sg))
            continue
        if navy[v, x]:
            n = 0
            while 0 < x + sg * n < W - 1 and navy[v, x + sg * n]: n += 1
            if n * s > B["string_w"]: told["띠"] += 1; continue
            told["끈"] += 1
        else: told["배경"] += 1
        out.append(((v0 - v) * s, (x - sg * 0.5 - u0) * s * sg))
    P = np.array(out); med = np.array([np.median(P[np.abs(P[:, 0] - z) < B["window"] / 2, 1]) for z in P[:, 0]])
    ok = np.abs(P[:, 1] - med) < B["outlier"]; P = np.c_[P[ok], np.zeros(ok.sum())]
    if hr:
        H = np.array(hr); H = H[np.argsort(-H[:, 0])]; H = H[H[:, 0] > P[:, 0].max()]                          # 맞출 줄보다 위에서만
        if len(H):
            q = 10 if sg > 0 else 90; H[:, 1] = nd.percentile_filter(H[:, 1], q, size=max(3, int(round(B["hair_window"] / s)) | 1), mode="nearest")
            P = np.r_[P, np.c_[H, np.ones(len(H))]]
    print("옆 그림에서 살이 끝나는 곳: %d줄에 맞춤 (배경에 닿음 %d, 끈의 안쪽 %d, 벗어나서 버림 %d, 높이 %.2f~%.2f m), 적어도 거기까지: 머리카락에 닿은 %d줄 (%s), 쓰지 않음: 수영복 띠 %d"
          % ((P[:, 2] == 0).sum(), told["배경"], told["끈"], (~ok).sum(), P[P[:, 2] == 0, 0].min(), P[P[:, 2] == 0, 0].max(),
             (P[:, 2] == 1).sum(), "%.2f~%.2f m" % (P[P[:, 2] == 1, 0].min(), P[P[:, 2] == 1, 0].max()) if (P[:, 2] == 1).any() else "없음", told["띠"]))
    return P


def side_pictures(cfg, out, names):
    """옆 그림들: 이름("t" = T 자세, "down" = 팔을 내린 자세)마다 (그림(float), 실루엣, 머리카락, 축척, 그림의 이름).
    팔을 내린 옆 그림의 축척은 views.py와 같게 T 자세 옆 그림과 모습이 같은 정강이로 옮긴다(두 그림의 다리, 엉덩이, 배는 0.4 cm 안에서 겹친다)"""
    import views as VW
    res = {}
    for n in names:
        img, m, hair, cal, _, title = VW.pictures(cfg, out, n, only=("left",))["left"]
        if hair.shape != m.shape: hair = np.asarray(Image.fromarray(hair.astype(np.uint8) * 255).resize(m.shape[::-1], Image.NEAREST)) > 127
        res[n] = (img.astype(np.float32), m, hair, cal, title)
    return res


def skin_back_all(V, tris, pics, B):
    """그림마다 skin_back으로 등이 끝나는 곳을 재고, 높이(2 mm)마다 가장 뒤의 값을 고른다: 등은 어느 그림에서 보이는 살보다 앞에 있지 않다.
    T 자세 옆 그림과 팔을 내린 옆 그림은 허리와 등에서 0.4~1.1 cm 다르다(팔을 내린 쪽이 두껍다). 사용자가 게임 안의 팔 내린 옆모습을 보고
    "등은 좀 더 두꺼워져야해"라고 해서(12-27), 두꺼운 쪽을 따른다(Claude가 정한 결정)"""
    Ps = []
    for n in B.get("pictures", ["t"]):
        img, m, hair, cal, title = pics[n]; sil = render(V, tris, "left", cal, m.shape, scale=1.0)
        print("  [%s]" % title, end=" "); Ps.append(skin_back({"cal.left": cal, "hair.left": hair}, img, sil, B))
    if len(Ps) == 1: return Ps[0]
    A = np.concatenate(Ps); key = np.round(A[:, 0] / 0.002).astype(int)
    P = np.array([A[key == k][np.argmax(A[key == k][:, 1])] for k in np.unique(key)])
    print("  등: 그림 %d장에서 높이마다 가장 뒤의 살을 고름 (%d줄, 그중 적어도 거기까지 %d줄)" % (len(Ps), len(P), (P[:, 2] == 1).sum()))
    return P


def skin_front(pics, F):
    """옆 그림마다 몸의 앞선(머리카락을 뺀 실루엣의 가장 앞)을 F["from"]~F["to"] m에서 재고, 그림들의 평균을 낸다: [(z, y, 0)].
    사용자: "명치 아래의 복부 라인은 좀 더 들어가야" (12-27). 잰 값: 가슴 밑(1.17~1.22 m)에서 모형이 두 그림보다 0.4~0.8 cm 앞이었다.
    윤곽 맞추기는 넓은 면을 고르게 펴는 힘 때문에 가슴 밑의 오목한 곳을 다 따라가지 못한다"""
    ax, sg = C.view_axis("left"); sg = int(np.sign(sg)); g = np.arange(F["from"], F["to"] + 1e-9, 0.002); Y = []
    for n in F.get("pictures", ["t"]):
        img, m, hair, cal, title = pics[n]; s, u0, v0 = cal
        body = nd.binary_opening(m & ~nd.binary_opening(hair, iterations=2), iterations=2); zs, ys = [], []
        for v in range(int(round(v0 - F["to"] / s)) - 2, int(round(v0 - F["from"] / s)) + 3):
            c = np.nonzero(body[v])[0]
            if len(c): zs.append((v0 - v) * s); ys.append(((c.min() if sg > 0 else c.max()) - u0) * s * sg)
        o = np.argsort(zs); Y.append(np.interp(g, np.array(zs)[o], np.array(ys)[o]))
    P = np.c_[g, np.mean(Y, 0), np.zeros(len(g))]
    if F.get("inset"):   # 그림의 앞선보다 inset(m)만큼 더 들인다. inset_top(m) 위로 4 cm에 걸쳐 0으로 줄여 가슴 밑은 그대로 둔다 (사용자: "배는 좀 덜 들어간 것 같네", 12-27)
        P[:, 1] += F["inset"] * np.clip((F["inset_top"] + 0.04 - g) / 0.04, 0, 1)
    print("  배: 그림 %d장의 앞선을 평균함 (%.2f~%.2f m, 두 그림의 차이 가장 크게 %.1f mm)" % (len(Y), g[0], g[-1], (np.ptp(Y, 0).max() if len(Y) > 1 else 0) * 1000))
    return P


def move_back(V, tris, tp, hk, see, P, B, side="back"):
    """side가 "front"면 몸통의 앞쪽 반을 같은 방법으로 앞선(P)에 맞춘다.
    등(몸통의 뒤쪽 반)을 앞뒤로만 옮겨, 옆에서 본 윤곽이 그림의 살이 끝나는 곳(P)에 닿게 한다. P가 있는 높이에서만 옮기고,
    그 위아래 B["fade"] m에 걸쳐 0으로 줄인다. 줄 사이는 곧게 잇고, 차이는 B["smooth"] m로 편다. 몸통의 앞뒤 끝은 그림과 같게 옆에서 비춘
    윤곽으로 잰다(점의 높이 띠로 재면 메시의 가로 고리 때문에 고른 면도 2 cm씩 들쭉날쭉하다). 팔과 손, 머리와 목은 옮기지 않는다"""
    cal = see["cal.left"]; s, u0, v0 = cal; ax, sg = C.view_axis("left")
    arm = tp.weight(("upperarm", "lowerarm", "wrist", "metacarpal", "finger"))
    torso = tp.body & ~hk & (arm < 0.2) & (np.abs(V[:, 0]) < B["torso_x"])
    sil = render(V, tris[torso[tris].all(1)], "left", cal, see["mask.left"].shape, scale=1.0)
    z0, z1 = P[:, 0].min(), P[:, 0].max(); g = np.arange(z0 - B["fade"], z1 + B["fade"], s)
    yb = np.full(len(g), np.nan); yf = np.full(len(g), np.nan)
    for i, z in enumerate(g):
        c = np.nonzero(sil[int(round(v0 - z / s))])[0]
        if len(c): a, b = (c.max() - u0) * s * sg, (c.min() - u0) * s * sg; yb[i], yf[i] = max(a, b), min(a, b)
    ok = np.isfinite(yb); yb = np.interp(g, g[ok], yb[ok]); yf = np.interp(g, g[ok], yf[ok])
    edge = yb if side == "back" else yf
    o = np.argsort(P[:, 0]); need = P[o, 1] - np.interp(P[o, 0], g, edge)
    need = np.where(P[o, 2] == 1, np.maximum(need, 0), need); dy = np.interp(g, P[o, 0], need)                       # 머리카락에 닿은 줄은 뒤로 미는 데만
    dy = np.where(g < z0, dy[np.searchsorted(g, z0)], np.where(g > z1, dy[np.searchsorted(g, z1) - 1], dy))
    dy = nd.gaussian_filter1d(dy, B["smooth"] / s, mode="nearest")
    t = np.clip(np.minimum(g - (z0 - B["fade"]), (z1 + B["fade"]) - g) / B["fade"], 0, 1); dy *= t * t * (3 - 2 * t)
    ybs, yfs = nd.gaussian_filter1d(yb, B["smooth"] / s), nd.gaussian_filter1d(yf, B["smooth"] / s)
    ybv = np.interp(V[:, 2], g, ybs); yfv = np.interp(V[:, 2], g, yfs); ycv = (ybv + yfv) / 2
    if side == "back": w = np.clip((V[:, 1] - ycv) / np.maximum(ybv - ycv, 1e-3), 0, 1)
    else: w = np.clip((ycv - V[:, 1]) / np.maximum(ycv - yfv, 1e-3), 0, 1)
    w = w * w * (3 - 2 * w)
    out = V.copy(); move = tp.body & ~hk & (arm < 0.5); out[move, 1] += (w * np.interp(V[:, 2], g, dy))[move]
    e = P[P[:, 2] == 0]; over = np.interp(e[:, 0], g, edge + dy) - e[:, 1]
    print("%s: %.2f~%.2f m에서 %+.1f~%+.1f cm(+는 뒤로), 옮긴 뒤 그림보다 뒤에 있는 곳 가장 크게 %.1f mm, 앞에 있는 곳 가장 크게 %.1f mm"
          % ("등을 살이 끝나는 곳으로 옮김" if side == "back" else "배를 그림의 앞선으로 옮김", z0, z1, dy.min() * 100, dy.max() * 100, max(over.max(), 0) * 1000, max(-over.min(), 0) * 1000))
    return out


def picture_mask(see, view):
    """그림의 몸 (반 배율). 수영복의 끈과 매듭은 지운다. 앞 그림에서는 머리카락을 뺀다: 머리카락은 어깨 뒤에 있어서, 살과 머리카락의 경계가 목과 승모근의 윤곽이다"""
    m = see["mask." + view]
    if view == "front" and "hair.front" in see: m = m & ~see["hair.front"]
    return nd.binary_opening(m, structure=np.ones((11, 11)))[::2, ::2]


def follow_affine(V0, V, tris, core, blend):
    """core 점들의 움직임을 둘레 고리의 움직임에 맞춘 한 벌의 아핀 변환으로 바꾼다. 둘레 blend 고리에 걸쳐 원래 움직임으로 넘어간다.
    젖꼭지는 삼각형이 1 mm쯤으로 작아서, 점의 이웃 관계로 매끄럽게 퍼진 움직임도 그 크기에서는 기울기가 커서 면이 접혔다.
    아핀 변환은 거리(m)에서 매끄러워 작은 면도 접지 않는다 (12-27)"""
    n = len(V); D = V - V0; m = core.copy(); rings = []
    for _ in range(blend + 1):
        nb = np.unique(tris[m[tris].any(1)]); new = np.zeros(n, bool); new[nb] = True; new &= ~m; rings.append(new); m = m | new
    ring = rings[0]; X = np.c_[V0[ring], np.ones(ring.sum())]; A = np.linalg.lstsq(X, D[ring], rcond=None)[0]
    Da = np.c_[V0, np.ones(n)] @ A; w = core.astype(float)
    for k, r in enumerate(rings[:blend]): w[r] = 1 - (k + 1) / (blend + 1)
    sel = w > 0; D[sel] = w[sel, None] * Da[sel] + (1 - w[sel, None]) * D[sel]
    return V0 + D


def follow_smooth(V0, V, tris, core):
    """core 점들의 움직임을 둘레 움직임의 매끈한 이음(라플라시안이 0인 움직임)으로 바꾼다. 가슴의 모양은 그대로 두고, 가슴이 얹힌 몸통이 움직인 만큼만 함께 옮긴다.
    가슴을 옆 윤곽으로 당기면 앞만 4 cm 눌려 납작해지고 끝이 뾰족해졌다(12-27, 사용자). 둘레 고리의 아핀 변환을 따르게 하면 가슴의 위 가장자리에 턱이 졌다"""
    from scipy import sparse
    from scipy.sparse.linalg import spsolve
    n = len(V); D = V - V0
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]); e = np.concatenate([e, e[:, ::-1]])
    A = sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr(); A.data[:] = 1.0
    deg = np.asarray(A.sum(1)).ravel(); L = (sparse.identity(n) - sparse.diags(1 / np.maximum(deg, 1)) @ A).tocsr()
    U = np.nonzero(core)[0]; K = np.nonzero(~core)[0]; MU = L[U][:, U].tocsc(); rhs = -L[U][:, K] @ D[K]
    for c in range(3): D[U, c] = spsolve(MU, rhs[:, c])
    return V0 + D


def spread_cap(V, tris, core, grow):
    """젖꼭지 둘레를 덮는 면을, 점을 고르게 펼친 뒤 만든다. 바탕 메시는 젖꼭지 끝을 0.3 mm 크기의 작은 면으로 만들어 두어서,
    점을 법선으로만 옮기는 smooth_cap 뒤에도 작은 면들이 140도까지 접혀 가슴 끝에 검은 홈이 보였다(12-27).
    core를 grow 고리 넓힌 곳을 둘레 고리가 이루는 평면에 내려 놓고, 평면 위의 자리는 이웃의 가운데로 푼다(Tutte의 방법: 둘레가 볼록하면 면이 접히지 않는다).
    평면에서의 높이는 둘레 바깥 고리들에 맞춘 2차 곡면에 둘레에서 남는 차이를 고르게 이어 더해 정한다. 덮이는 곳은 수영복의 컵이라 텍스처의 자리가 바뀌어도 그림을 다시 비춰 칠한다"""
    from scipy import sparse
    from scipy.sparse.linalg import spsolve
    n = len(V); m = core.copy()
    for _ in range(grow): m[np.unique(tris[m[tris].any(1)])] = True
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]); e = np.concatenate([e, e[:, ::-1]])
    A = sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr(); A.data[:] = 1.0
    deg = np.asarray(A.sum(1)).ravel(); L = (sparse.identity(n) - sparse.diags(1 / np.maximum(deg, 1)) @ A).tocsr(); M = (L @ L).tocsr()
    X = V.copy(); lab, k = np.zeros(n, int), 0; rest = m.copy()
    while rest.any():
        k += 1; g = np.zeros(n, bool); g[np.nonzero(rest)[0][0]] = True
        while True:
            nb = np.zeros(n, bool); nb[np.unique(tris[g[tris].any(1)])] = True; nb &= m
            if (nb & ~g).sum() == 0: break
            g |= nb
        rest &= ~g; ring = np.zeros(n, bool); ring[np.unique(tris[g[tris].any(1)])] = True; ring &= ~m
        c = V[ring].mean(0); _, _, vt = np.linalg.svd(V[ring] - c, full_matrices=False); e1, e2, nrm = vt
        if (nrm * (V[g].mean(0) - c)).sum() < 0: nrm = -nrm
        Q = np.c_[(V - c) @ e1, (V - c) @ e2, (V - c) @ nrm]
        U = np.nonzero(g)[0]; Kx = np.nonzero(~g)[0]
        LU = L[U][:, U].tocsc(); MU = M[U][:, U].tocsc()
        Q2 = Q.copy()
        for j in range(2): Q2[U, j] = spsolve(LU, -L[U][:, Kx] @ Q[Kx, j])
        # 높이: 둘레 고리와 그 밖 두 고리의 높이에 맞춘 2차 곡면에, 둘레 고리에서 남는 차이만 고르게 이어 더한다.
        # 높이도 이웃 관계(겹라플라시안)로 풀면, 펼친 뒤에도 가운데에 몰린 작은 면들 때문에 끝이 뾰족하고 둘레에 고리 같은 턱이 졌다(12-27)
        outer = ring.copy()
        for _ in range(2): outer[np.unique(tris[outer[tris].any(1)])] = True
        outer &= ~g; u, v, h = Q[outer, 0], Q[outer, 1], Q[outer, 2]
        Aq = np.c_[np.ones_like(u), u, v, u * u, u * v, v * v]; cq = np.linalg.lstsq(Aq, h, rcond=None)[0]
        quad = lambda u, v: np.c_[np.ones_like(u), u, v, u * u, u * v, v * v] @ cq
        res = Q[:, 2] - quad(Q[:, 0], Q[:, 1]); rr = res.copy(); rr[U] = spsolve(LU, -L[U][:, Kx] @ res[Kx])
        Q2[U, 2] = quad(Q2[U, 0], Q2[U, 1]) + rr[U]
        X[U] = c + Q2[U, 0:1] * e1 + Q2[U, 1:2] * e2 + Q2[U, 2:3] * nrm
    return X, m


def smooth_cap(V, tris, core, grow):
    """core를 grow 고리 넓힌 곳의 점을 둘레의 곡률을 잇는 매끈한 면(겹라플라시안이 0인 면)으로 바꾼다. 둘레 밖의 점은 그대로다.
    수영복의 컵은 천이 젖꼭지를 덮어 매끈하다. 바탕의 젖꼭지가 남으면 컵의 끝이 뾰족하게 솟았다(12-27, 사용자).
    가슴을 옆 윤곽으로 누르던 때에는 둘레의 비탈이 가팔라서 이 면이 14 mm 더 솟았다. 가슴이 몸통을 따라가게 한 뒤(follow_smooth)에는 둥글게 잇는다.
    버린 방법: 팽팽한 면(라플라시안)은 앞이 평평하게 잘린 듯 보였고, 타우빈 평활 60번은 젖꼭지를 다 지우지 못했다"""
    from scipy import sparse
    from scipy.sparse.linalg import spsolve
    n = len(V); m = core.copy()
    for _ in range(grow): m[np.unique(tris[m[tris].any(1)])] = True
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]); e = np.concatenate([e, e[:, ::-1]])
    A = sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr(); A.data[:] = 1.0
    deg = np.asarray(A.sum(1)).ravel(); L = sparse.identity(n) - sparse.diags(1 / np.maximum(deg, 1)) @ A
    M = (L @ L).tocsr(); U = np.nonzero(m)[0]; K = np.nonzero(~m)[0]
    X = V.copy(); rhs = -M[U][:, K] @ V[K]; MU = M[U][:, U].tocsc()
    for c in range(3): X[U, c] = spsolve(MU, rhs[:, c])
    # 점을 면을 따라 옮기면 1 mm쯤인 작은 면이 접혀 줄이 생겼다: 둘레 고리가 이루는 면의 법선 방향으로만 옮긴다 (cap마다 따로)
    lab = np.zeros(n, int); lab[m] = 1; rest = m.copy(); k = 0
    while rest.any():
        k += 1; g = np.zeros(n, bool); g[np.nonzero(rest)[0][0]] = True
        while True:
            nb = np.zeros(n, bool); nb[np.unique(tris[g[tris].any(1)])] = True; nb &= m
            if (nb & ~g).sum() == 0: break
            g |= nb
        rest &= ~g; ring = np.zeros(n, bool); ring[np.unique(tris[g[tris].any(1)])] = True; ring &= ~m
        P = V[ring] - V[ring].mean(0); nrm = np.linalg.svd(P, full_matrices=False)[2][2]
        d = (X[g] - V[g]) @ nrm; X[g] = V[g] + d[:, None] * nrm
    return X, m


def skips(V, N, tp, hk, view, F, hair_known=False):
    """윤곽으로 당기지 않는 점: 머리와 목, 손과 발, 머리카락이 가리는 곳, 옆 그림의 팔, 젖꼭지(tp.no_pull).
    앞 그림은 머리카락의 자리를 알면(hair_known) 머리카락을 뺀 윤곽에 맞추므로, 어깨 위의 칸을 비우지 않는다"""
    sk = hk | ~tp.body | (tp.weight(("wrist", "metacarpal", "finger", "foot", "toe")) > 0.5)
    if getattr(tp, "no_pull", None) is not None: sk |= tp.no_pull
    hz = F["hair"]
    if view == "back" or (view == "front" and not hair_known): sk |= (V[:, 2] > hz["front_back"][0]) & (np.abs(V[:, 0]) < hz["front_back"][1])
    else:
        b0, b1 = F["bust_edge"]                                   # 수영복 윗도리의 아랫단이 옆 윤곽에 만드는 턱: 이 띠의 앞쪽은 당기지 않고 위아래에서 매끄럽게 잇는다
        sk |= ((V[:, 2] > hz["left"][0]) & (N[:, 1] > 0.2)) | (tp.weight(("upperarm", "lowerarm", "shoulder01")) > 0.5) | ((V[:, 2] > b0) & (V[:, 2] < b1) & (N[:, 1] < -0.2))
    return sk


def error(V, tris, tp, head, see, view, F):
    """윤곽의 어긋남(mm): 당기는 점마다 법선을 따라 그림의 윤곽까지 잰 거리. 못 찾은 점은 한계 거리로 센다"""
    cal = see["cal." + view]; N = normals(V, tris); hk = neck_pin(head, F) > 0
    idx, q, mk = rim_vertices(V, tris, N, view, cal, see["mask." + view].shape, skips(V, N, tp, hk, view, F, "hair.front" in see))
    d, _ = march(V, N, idx, q, view, cal, picture_mask(see, view), F["reach"] * 0.5)
    d = np.where(np.isfinite(d), np.abs(d), F["reach"] * 0.5) * cal[0] * 2000
    return mk, d


def check(V, tris, tp, head, see, imgs, F, out, name):
    tiles = []; stats = {}
    for view in ("front", "left", "back"):
        mk, d = error(V, tris, tp, head, see, view, F); stats[view] = (np.median(d), np.percentile(d, 95))
        im = Image.fromarray(imgs[view][::2, ::2][:mk.shape[0], :mk.shape[1]]).convert("RGB")
        ov = np.asarray(im).astype(float); e = mk & ~nd.binary_erosion(mk, iterations=2)
        ov[mk] = ov[mk] * 0.55 + np.array([60, 140, 255]) * 0.45; ov[e] = [20, 40, 200]
        tiles.append(Image.fromarray(ov.astype(np.uint8)))
    W = sum(t.width for t in tiles); o = Image.new("RGB", (W, tiles[0].height), "white"); x = 0
    for t in tiles: o.paste(t, (x, 0)); x += t.width
    o = o.resize((o.width * 2 // 3, o.height * 2 // 3)); o.save(os.path.join(out, name), quality=88)
    return stats


def section_front(V, tris, x0, z0, z1, step=0.001):
    """x = x0 평면으로 자른 단면에서 높이마다 가장 앞(가장 작은 y)의 자리를 낸다. 점을 골라 재면 가슴 밑의 굵은 면 때문에 높이가 비었다"""
    a = V[tris] - [x0, 0, 0]; s = np.sign(a[..., 0]); cut = (s.min(1) < 0) & (s.max(1) > 0); zs = np.arange(z0, z1, step); ys = np.full(len(zs), np.inf)
    for t in a[cut]:
        pts = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            if (t[i, 0] < 0) != (t[j, 0] < 0): f = t[i, 0] / (t[i, 0] - t[j, 0]); pts.append(t[i] + f * (t[j] - t[i]))
        if len(pts) < 2: continue
        p, q = pts[0], pts[1]; n = max(2, int(abs(q[2] - p[2]) / step * 2) + 2)
        for u in np.linspace(0, 1, n):
            r = p + u * (q - p); k = int((r[2] - z0) / step)
            if 0 <= k < len(zs) and r[1] < ys[k]: ys[k] = r[1]
    return zs, ys


def cup_bottom(img, cal, x0, z0, z1, lum, step=0.001):
    """앞 그림에서 x0 줄의 컵(짙은 남색)이 끝나는 가장 낮은 높이. 컵이 1 cm 넘게 이어지는 곳만 본다"""
    zs = np.arange(z0, z1, step); q = C.to_pixel("front", np.c_[np.full(len(zs), x0), np.zeros(len(zs)), zs], cal)
    u = np.clip(np.round(q[:, 0]).astype(int), 0, img.shape[1] - 1); v = np.clip(np.round(q[:, 1]).astype(int), 0, img.shape[0] - 1)
    c = img[v, u].astype(float); navy = (c.mean(-1) < lum) & (c[:, 2] > c[:, 0]); run = int(0.01 / step)
    for k in range(len(zs) - run):
        if navy[k:k + run].all(): return zs[k]
    return np.nan


def nape_fill(V, tris, tp, N, pinned):
    """목덜미를 채워 목을 보통 굵기로 만든다. 0.1.102 머리에 딸려 온 목은 가장 가는 곳(1.45 m쯤)에서 앞뒤 6.8 cm이고(보통 약 10 cm),
    목덜미가 뒤통수와 등보다 4 cm쯤 파여서 옆에서 보면 머리가 목의 앞 끝에 얹혀 있었다(사용자, 12-28: "머리를 목에 연결하는 방식 자체가
    근본적으로 잘못됐어"). 그림에서는 머리카락이 목덜미를 가려서 윤곽으로 맞출 수 없으므로, 가운데(x=0) 등선의 목표 N["target"]([높이, 등의 y])을
    해부학으로 어림해 두고(목뼈 C7에서 뒤통수까지 1.8 cm쯤 오목한 선), 가운데 등선이 목표보다 앞에 있는 만큼 뒤로 민다.
    0.1.102 머리에 묶인 점(pinned, 목덜미 가운데는 1.457 m 위)은 옮기지 않는다: 옮기면 그 사각형을 0.1.102의 살이 맡지 않게 되어(head.py의 head_parts)
    게임 파일의 살 삼각형이 17822개에서 16155개로 줄었다. 그 위의 목덜미는 0.1.102 머리를 손보는 단계가 맡는다
    민 양은 높이에만 따르고, 옆으로 N["x"]에서 0으로, 목의 가운데(y=N["center"])에서 등선 쪽으로 갈수록 커진다. 메시 위에서 펴서 턱이 생기지 않게 한다"""
    z0, z1 = N["z"]; tz, ty = np.array(N["target"]).T
    T = tris[tp.body[tris].all(1)] if N.get("body_only", False) else tris
    Vb = V * [1, -1, 1]; zs, yb = section_front(Vb, T, 0.0, z0, z1, 0.002); yb = -yb; ok = np.isfinite(yb)
    yb = np.interp(zs, zs[ok], yb[ok]); k = 5; yb = np.convolve(np.pad(yb, k, mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), mode="valid")
    want = np.interp(zs, tz, ty); add = np.clip(want - yb, 0, N.get("max", 0.03))
    yc = N.get("center", -0.01); x0, x1 = N["x"]
    sel = (V[:, 2] > z0) & (V[:, 2] < z1) & (np.abs(V[:, 0]) < x1) & (V[:, 1] > yc)
    dz = np.interp(V[:, 2], zs, add); back = np.interp(V[:, 2], zs, yb)
    fx = np.clip((x1 - np.abs(V[:, 0])) / (x1 - x0), 0, 1); fx = fx * fx * (3 - 2 * fx)
    near = np.clip((V[:, 1] - yc) / np.maximum(back - yc, 0.005), 0, 1); near = near * near * (3 - 2 * near)
    dy = np.where(sel & ~pinned, dz * fx * near, 0.0)
    Lp = laplacian(len(V), tris); free = (V[:, 2] > z0 - 0.02) & (V[:, 2] < z1 + 0.02) & (np.abs(V[:, 0]) < x1 + 0.02) & (V[:, 1] > yc - 0.02) & ~pinned
    for _ in range(N.get("soften", 0)): dy = np.where(free, dy - 0.5 * (Lp @ dy), 0.0)
    out = V.copy(); out[:, 1] += dy
    print("목덜미를 채움: " + ", ".join("%.2f m %+.1f cm" % (z, a * 100) for z, a in zip(zs[::10], add[::10])) + "; 옮긴 거리 최대 %.1f mm, 1 mm 넘게 옮긴 점 %d개" % (dy.max() * 1000, (dy > 0.001).sum()))
    return out


def lift_fold(V, tris, tp, see, img, L):
    """lift_once를 passes번 되풀이한다: 옮기는 양을 메시 위에서 펴면 한 번에 다 올라가지 않는다"""
    for k in range(L.get("passes", 1)): print("  [%d번째]" % (k + 1), end=" "); V = lift_once(V, tris, tp, see, img, L)
    return V


def lift_once(V, tris, tp, see, img, L):
    """가슴 밑 주름을 앞 그림의 컵 아래 끝으로 올린다. 앞 그림과 옆 그림은 가슴 밑이 컵 아래 끝(1.18 m쯤)에서 3 cm 만에 봉우리로 올라가는데,
    모형은 주름이 2 cm 아래(1.16 m쯤)에 있고 봉우리까지 6 cm에 걸쳐 내려와서, 띠 밑으로 가슴이 삐져나온 것처럼 보였다(사용자, 12-27).
    x마다 단면의 앞선에서 봉우리와 그 아래의 가슴벽(컵 아래 끝보다 below 아래의 앞선)을 재고, 컵 아래 끝보다 margin 위에서 봉우리까지의 앞선을
    사인 곡선(주름에서 45도쯤으로 올라가 봉우리에서 곧게 서는 둥근 선, 옆 그림의 가슴 밑과 같은 꼴)으로 바꾼다. 그 아래는 가슴벽의 깊이로 민다.
    점은 앞뒤(y)로만 옮긴다. 높이를 줄여 올리면 가슴 밑이 선반처럼 평평하게 꺾였다. 가슴의 가운데 골과 옆구리, 단면의 앞선에서 먼 점으로 갈수록 0으로 줄인다"""
    cal = see["cal.front"]; xs = np.arange(L["x"][0], L["x"][3] + 1e-9, 0.005); out = V.copy(); dyall = np.zeros(len(V))
    arm = tp.weight(("upperarm", "lowerarm", "wrist", "finger", "metacarpal")) > 0.05; keep = tp.body & ~arm
    T = tris[tp.body[tris].all(1)]                                                     # 단면은 몸 전체로 잰다: 팔이 섞인 면을 빼면 겨드랑이 둘레의 단면에 구멍이 나서 뒤쪽 면이 앞선으로 잡혔다
    z0, z1, st = 1.08, 1.32, 0.001; k = max(1, int(L["smooth"] / st)); box = np.ones(2 * k + 1) / (2 * k + 1)
    for sg in (1, -1):
        prof, targ, info = [], [], []
        for x in xs:
            zs, ys = section_front(V, T, sg * x, z0, z1, st); ok = np.isfinite(ys)
            if ok.sum() < 50: prof.append(None); targ.append(None); continue
            y = np.interp(zs, zs[ok], ys[ok]); ys_ = np.convolve(np.pad(y, k, mode="edge"), box, mode="valid")
            ia = np.argmin(np.where((zs > 1.17) & (zs < 1.30), ys_, np.inf)); za, ya = zs[ia], ys_[ia]
            zf = cup_bottom(img, cal, sg * x, 1.10, 1.30, L["lum"]) + L["margin"]
            if not (L["min_rise"] <= za - zf <= L["max_rise"]) or ya > -0.08: prof.append(None); targ.append(None); continue   # 가운데 골 둘레(봉우리가 컵 아래 끝에 붙음)와 단면이 어긋난 줄은 손대지 않는다
            zw = zf - L["below"]; yw = np.interp(zw, zs, ys_); t = np.clip((zs - zf) / (za - zf), 0, 1)
            span = (zs >= zw) & (zs <= za)
            if ok[span].mean() < 0.95 or yw > L["wall_y"]: prof.append(None); targ.append(None); continue   # 옆구리 바깥: 이 높이에서 몸통이 이 x까지 오지 않아 단면이 비거나 옆면이 잡힌다
            yt = np.where(zs < zf, yw + (ys_ - yw) * np.clip((zw + L["blend"] - zs) / L["blend"], 0, 1), yw + (ya - yw) * np.sin(np.pi / 2 * t))
            yt = np.where((zs >= zw) & (zs <= za), yt, ys_)                                     # 주름 아래 below는 가슴벽의 깊이로, 맨 아래 blend에서 원래 선으로 잇는다
            yt = np.convolve(np.pad(yt, k, mode="edge"), box, mode="valid")
            prof.append(ys_); targ.append(yt); info.append((x, zf, za, yw, ya))
        fx = np.interp(xs, L["x"], [0, 1, 1, 0])
        sel = keep & (V[:, 0] * sg > L["x"][0]) & (V[:, 0] * sg < L["x"][3]) & (V[:, 2] > z0) & (V[:, 2] < z1 - st) & (V[:, 1] < -0.03)
        idx = np.nonzero(sel)[0]; ax = np.abs(V[idx, 0]); kz = ((V[idx, 2] - z0) / st).astype(int)
        D = np.zeros((len(xs), len(np.arange(z0, z1, st)))); Pf = np.full_like(D, np.nan)
        for i in range(len(xs)):
            if prof[i] is not None: D[i] = (targ[i] - prof[i]) * fx[i]; Pf[i] = prof[i]
        fi = np.clip((ax - xs[0]) / 0.005, 0, len(xs) - 1.001); i0 = fi.astype(int); w1 = fi - i0
        dy = D[i0, kz] * (1 - w1) + D[i0 + 1, kz] * w1; pf = Pf[i0, kz] * (1 - w1) + Pf[i0 + 1, kz] * w1
        near = np.nan_to_num(np.clip(1 - (V[idx, 1] - pf) / L["depth"], 0, 1))        # 단면의 앞선에 있는 점만 다 옮긴다(단면이 없는 줄은 옮기지 않는다)
        dyall[idx] = np.clip(dy, -L["max"], L["max"]) * near * near * (3 - 2 * near)
        print("가슴 밑 주름을 컵 아래 끝으로(%s): " % ("LR"[sg < 0]) + ", ".join("x %.0f cm 주름 %.3f 봉우리 %.3f 벽 %.0f mm" % (a * 100, b, c, d * 1000) for a, b, c, d, e in info[1::3]))
    Lp = laplacian(len(V), tris); free = keep & (V[:, 1] < -0.03) & (V[:, 2] > z0) & (V[:, 2] < z1)
    for _ in range(L["soften"]): dyall = np.where(free, dyall - 0.5 * (Lp @ dyall), 0.0)      # 옮기는 양을 메시 위에서 편다: 점마다 따로 옮기면 가슴 가운데 높이에 가로 주름이 졌다
    out[:, 1] = V[:, 1] + dyall
    print("  옮긴 거리 최대 %.1f mm, 1 mm 넘게 옮긴 점 %d개" % (np.abs(dyall).max() * 1000, (np.abs(dyall) > 0.001).sum()))
    return out


def keep_hands(V, posed, tp, H):
    """손을 윤곽에 맞추기 전의 모양(바탕 메시)으로 되돌리고, 손목이 옮겨진 만큼만 함께 옮긴다. T 자세의 앞 그림에서 손은 옆으로 누워 작게 보이고 엄지는 손에 가려서,
    윤곽으로 당기면 엄지가 3~5 cm 끌려가 길어지고(6.1 → 7.5, 8.4 cm) 손바닥이 두꺼워졌다(3.9 → 4.8, 5.3 cm). 관절은 바탕의 자리에 남아서 뼈와 살의 방향도 어긋났다"""
    V = V.copy(); D = V - posed
    for s in ("L", "R"):
        g = np.clip(tp.weight(("wrist", "metacarpal", "finger"), s), 0, 1); w = np.clip((g - H["from"]) / (H["to"] - H["from"]), 0, 1); w = w * w * (3 - 2 * w)
        ring = (g > 0.2) & (g < 0.8) & tp.body; d = D[ring].mean(0); V += w[:, None] * (posed + d - V)
        print("손을 바탕의 모양으로 되돌렸다(%s): 손목의 이동 %s mm, 되돌린 거리 최대 %.1f mm" % (s, np.round(d * 1000, 1).tolist(), np.linalg.norm(w[:, None] * (D - d), axis=1)[tp.body].max() * 1000))
    return V


def bust_sets(cfg, tp):
    """젖꼭지(no_pull.targets를 grow 고리 넓힌 곳)와, 그것에 가슴 변형이 많이 옮기는 점(moved)을 더한 곳"""
    npl = cfg["shape"]["fit"]["no_pull"]; nip = np.zeros(len(tp.v), bool)
    for name in npl["targets"]: nip |= tp.listed(cfg, name, npl["grow"])
    allp = nip.copy()
    for name, frac in npl.get("moved", {}).items(): allp |= tp.moved(cfg, name, frac)
    return nip, allp


def round_bust(V, tris, nip, allp, npl):
    """젖꼭지 둘레를 매끈한 면으로 덮는다(cap_mode, cap). shape.py의 T 자세와 down.py의 팔을 내린 몸에 똑같이 쓴다.
    가슴 전체를 법선 방향으로 고르게 펴는 방법(겹라플라시안)도 시험했지만, 두 번 펴면 아래쪽이 납작해지고 팔 내린 앞 선이 0.7~1.4 cm 들어가서 버렸다(12-27)"""
    capf = spread_cap if npl.get("cap_mode") == "spread" else smooth_cap
    front0 = V[nip, 1].min(); V, capm = capf(V, tris, nip, npl["cap"])
    print("젖꼭지 둘레 %d점을 매끈한 면으로 바꿈: 가장 앞의 점이 %.1f mm 들어감" % (capm.sum(), (V[nip, 1].min() - front0) * 1000))
    return V


def main(cfg_path, out):
    cfg = C.config(cfg_path); see = np.load(os.path.join(out, "see.npz"))
    head = SK.reuse_head(cfg); tp = Template.of(cfg)
    if "no_pull" in cfg["shape"]["fit"]: tp.nipple, tp.no_pull = bust_sets(cfg, tp)      # 옆 윤곽의 앞 끝에 놓이는 젖꼭지만 뒤로 당기면 둘레의 면이 접힌다: 주변을 따라가게 둔다 (12-27)
    imgs = {v: np.asarray(Image.open(C.at(cfg["pictures"][v])).convert("RGB")) for v in ("front", "left", "back")}
    T = targets(see, cfg); floor = float(see["floor"])
    V, used, (BH, BT), _ = pose(tp, head, T, see, floor, cfg["shape"]["toe_out"])
    w = neck_pin(head, cfg["shape"]["fit"])                        # 머리는 0.1.102 그대로, 목은 위로 갈수록 0.1.102에 가깝게
    V = V * (1 - w[:, None]) + head.v * w[:, None]; V[~tp.body] = head.v[~tp.body]; posed = V.copy()
    if "smooth_base" in cfg["shape"]: V = smooth_base(V, tp.tris, tp, head, cfg["shape"]["fit"], cfg["shape"]["smooth_base"])    # posed는 돌린 바탕 그대로 두어, 편 차이도 맞춘 차이(fitted - posed)에 들어가 down.py가 함께 돌린다
    s0 = check(V, tp.tris, tp, head, see, imgs, cfg["shape"]["fit"], out, "shape-posed.jpg")
    print("자세만 맞춘 뒤 윤곽의 어긋남(mm, 중앙/95%):", {k: tuple(round(float(x), 1) for x in v) for k, v in s0.items()})
    V_before = V.copy(); V, log = fit(V, tp.tris, tp, head, see, imgs, cfg, out)
    if getattr(tp, "no_pull", None) is not None:
        if cfg["shape"]["fit"]["no_pull"].get("follow") == "smooth":
            V = follow_smooth(V_before, V, tp.tris, tp.no_pull); print("가슴 %d점의 움직임을 둘레 움직임의 매끈한 이음으로 바꿈" % tp.no_pull.sum())
        else:
            V = follow_affine(V_before, V, tp.tris, tp.no_pull, cfg["shape"]["fit"]["no_pull"]["blend"]); print("젖꼭지 %d점의 움직임을 둘레의 아핀 변환으로 바꿈" % tp.no_pull.sum())
        if "cap" in cfg["shape"]["fit"]["no_pull"]: V = round_bust(V, tp.tris, tp.nipple, tp.no_pull, cfg["shape"]["fit"]["no_pull"])
    if "lift_fold" in cfg["shape"]["fit"]: V = lift_fold(V, tp.tris, tp, see, imgs["front"], cfg["shape"]["fit"]["lift_fold"])
    if "skin_back" in cfg["shape"]["fit"]:                                             # 윤곽 맞추기가 비워 둔 옆 그림의 등(머리카락 높이)을 살이 끝나는 곳으로
        B = cfg["shape"]["fit"]["skin_back"]; hk = neck_pin(head, cfg["shape"]["fit"]) > 0
        Fr = cfg["shape"]["fit"].get("skin_front"); names = sorted(set(B.get("pictures", ["t"])) | set(Fr.get("pictures", ["t"]) if Fr else []))
        pics = side_pictures(cfg, out, names)
        V = move_back(V, tp.tris, tp, hk, see, skin_back_all(V, tp.tris, pics, B), B)
        if Fr: V = move_back(V, tp.tris, tp, hk, see, skin_front(pics, Fr), dict(B, **Fr), side="front")
    if "hands" in cfg["shape"]["fit"]: V = keep_hands(V, posed, tp, cfg["shape"]["fit"]["hands"])
    if "nape" in cfg["shape"]["fit"]: V = nape_fill(V, tp.tris, tp, cfg["shape"]["fit"]["nape"], neck_pin(head, cfg["shape"]["fit"]) >= 1)   # 등을 살에 맞춘 뒤에: 그 전에 채우면 아직 얇은 등까지 밀었다
    s1 = check(V, tp.tris, tp, head, see, imgs, cfg["shape"]["fit"], out, "shape.jpg")
    print("윤곽에 맞춘 뒤 윤곽의 어긋남(mm, 중앙/95%):", {k: tuple(round(float(x), 1) for x in v) for k, v in s1.items()})
    span = leg_span(used); A = cfg.get("arms", {}); ka = A.get("scale", 1.0)
    if ka == "legs": ka = 1 + (cfg["legs"]["height"] - (float(see["top"]) - floor)) / span          # 다리와 같은 배율
    if ka != 1.0: V, BH, BT, used = stretch_arms(V, BH, BT, used, tp, float(ka), A["band"])         # 팔을 내린 몸(down.py)이 팔의 회전으로 돌려 더하도록 fitted에 넣는다
    fitted = V.copy(); V, BH, BT, used, floor2, add, legs_map = stretch_legs(V, BH, BT, used, floor, float(see["top"]), cfg["legs"])
    tiles = [C.shade(V, tp.tris, v, 900, light=C.view_light(v)) for v in ("front", "left", "back")]
    o = Image.new("RGB", (sum(t.width for t in tiles), 900), "white"); x = 0
    for t in tiles: o.paste(t, (x, 0)); x += t.width
    o.save(os.path.join(out, "shape-legs.jpg"), quality=88)
    print("다리 늘이기: 허벅지와 종아리를 %.3f배(%.1f mm), 키 %.3f m, 머리 높이로 %.2f개" % (1 + add / span, add * 1000, float(see["top"]) - floor2, (float(see["top"]) - floor2) / (float(see["height"]) / 7.5)))
    np.savez_compressed(os.path.join(out, "shape.npz"), v=V, posed=posed, fitted=fitted, tris=tp.tris, floor=floor2, floor_picture=floor, legs_add=add, legs_map=legs_map, bone_heads=BH, bone_tails=BT, **{"j." + k: v for k, v in used.items()})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
