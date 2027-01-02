"""bodyscore.py: 게임이 그린 몸이 원본(팔을 내린 앞, 옆, 뒤 그림)과 얼마나 같은지 부위마다 100점으로 채점한다
(사용자, 12-29: "신체 부분도 얼굴에서 했던 것처럼 스코어링을 도입해봐")

    MODELS=<폴더> python3 pipeline/body/bodyscore.py <설정.json> <작업 폴더> <결과 폴더> 이름=<glb>:<고른 빛의 폴더>[,<낮의 폴더>] [...]

작업 폴더: make.py의 see.npz, shape.npz가 있는 곳. 찍은 폴더: shoot.py에 --cams=pipeline/body/cams/lady-body.json을 주고 찍은 곳(고른 빛은 --studio).
재는 순서
  1. 게임의 카메라를 9 m 떨어진 앞, 왼쪽 옆, 뒤에 놓고 찍는다. b0, b90, b180은 온몸, u0, u90, u180은 허리 위다. 원본을 같은 칸에 다시 그려서 화소끼리 겹친다(views.py와 같은 셈).
  2. 게임의 화소가 몸의 어느 부위인지는 찍을 때 적어 둔 뼈의 자리로 모델을 비춰서 안다. 원본에서도 같은 화소를 같은 부위로 본다.
  3. 부위마다 네 가지를 잰다. 윤곽: 두 몸의 가장자리 사이의 거리(mm). 명암: 노출을 맞춘 뒤의 밝기 차이(Lab의 L). 굴곡: 4~25 mm 굵기의 명암(쇄골, 근육의 골)이 닮은 정도(1 - 상관).
     색: 색조의 차이(Lab의 a, b). 머리카락과 수영복은 뺀다. 색은 낮의 그림에서, 나머지는 고른 빛의 그림에서 잰다(살빛은 낮의 햇빛에서 맞췄기 때문이다. facescore.py와 같다). 다리의 색은 낮에는 풀에 가려져서 고른 빛의 그림에서 잰다.
     우리가 원본에 없이 더한 굴곡(빗장뼈, 어깨뼈)과 일부러 키운 가슴은 감점하지 않는다(사용자, 12-29: "견갑골이나 쇄골 같이 우리가 추가한 개념들 때문에 점수가 떨어져서는 안돼").
     굴곡을 뺀 몸(plain.py)으로 윤곽을 재고, 굴곡이 바꾼 살의 방향으로 달라진 밝기를 셈해서 게임의 그림에서 뺀 뒤에 견준다.
  4. 차이를 점수로 바꾼다. 100점은 원본을 3 mm 옮기고 0.5% 키워 스스로와 견준 차이(맞추는 도구의 오차), 0점은 설정의 body_score.zero다.
결과 폴더: score.json, board.jpg(원본과 판을 나란히), diff-<이름>.jpg(밝기의 차이. 빨강은 게임이 밝고 파랑은 어둡다)
항목과 몫은 PARTS와 ITEMS에 있다(Claude가 정했다).
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as nd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import armfit as AF
import common as C
import judge as J
import views as VW

FONT = VW.FONT
PARTS = {"어깨와 삼각근": 25, "상완": 15, "가슴팍": 15, "등 위쪽": 10, "몸통": 15, "아래팔과 손": 10, "다리": 10}          # 다음 드레스가 드러내는 어깨 둘레에 몫을 더 둔다
ARM = [list(PARTS).index(n) + 1 for n in ("상완", "아래팔과 손")]; LEG = list(PARTS).index("다리") + 1
ITEMS = {"윤곽": 40, "명암": 25, "굴곡": 20, "색": 15}
VIEW = {"0": "front", "90": "left", "180": "back"}; NAME = {"front": "앞", "left": "왼쪽 옆", "back": "뒤"}
LIGHT = [float(v) for v in __import__("shoot").STUDIO.split("/")]                             # 고른 빛: 하늘빛, 앞빛, 노출, 앞빛의 방위와 높이(카메라에서 본 도)
srgb = lambda a: np.where(a <= .0031308, a * 12.92, 1.055 * np.clip(a, 1e-9, None) ** (1 / 2.4) - .055)
lin = lambda a: np.where(a <= .04045, a / 12.92, ((np.maximum(a, 0) + .055) / 1.055) ** 2.4)


def lab(c):
    x = (np.maximum(c, 0) @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]])) / [.9505, 1, 1.089]
    f = np.where(x > .008856, np.cbrt(np.maximum(x, 1e-9)), 7.787 * x + 16 / 116); return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


class Game:
    """찍은 그림 한 장: 부위의 지도, 몸의 실루엣, 머리카락. plain(plain.py의 결과)을 주면 우리가 더한 굴곡(빗장뼈, 어깨뼈 등)이 만든 명암과 윤곽을 뺀 것(flat, body, id)도 만든다"""

    def __init__(self, gl, png, plain=None):
        self.im = np.asarray(Image.open(png).convert("RGB")); self.h, self.w = self.im.shape[:2]; self.d = json.load(open(png[:-4] + ".json")); d = self.d
        full = lambda r: np.vstack([np.array(r).reshape(3, 4), [0, 0, 0, 1]]); name = lambda n: n.replace(".", "_") if n.replace(".", "_") in d["bones"] else n
        c = np.array(d["camera"]).reshape(3, 4); f = self.h / 2 / np.tan(np.radians(d["fov"]) / 2); M = {n: full(d["bones"][name(n)]) for n in gl.jname if name(n) in d["bones"]}
        J0 = lambda n: M[n][:3, 3]; tris = []; self.X = {}; self.c, self.f = c, f; self.light = getattr(gl, "light", None); k = os.path.basename(png)[6:-4]; self.yaw = float(k) if k.lstrip("-").isdigit() else 0.0
        for p in gl.prims:
            W = np.stack([M.get(gl.jname[k], np.eye(4)) for k in range(len(gl.jname))]) @ gl.ibm; X = np.einsum("nk,nkij,nj->ni", p["w"] / p["w"].sum(1, keepdims=True), W[p["j"]], np.c_[p["pos"], np.ones(len(p["pos"]))])[:, :3]
            self.X[p["name"]] = X; uv, z = self.project(X); t = p["tri"]
            k = self.part(gl, p, X, J0) if p["name"] == "limb" else np.full(len(X), {"hair": 100, "strand": 100, "lash": 101}.get(p["name"], 99))
            if plain is not None and p["name"] == "limb": k[len(plain["pos"]):] = 101                      # 어깨끈의 메시(strapmesh.py)는 옷이다. 몸의 윤곽과 살에서 뺀다
            key = np.unique(np.round(p["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); fn = np.cross(X[t[:, 1]] - X[t[:, 0]], X[t[:, 2]] - X[t[:, 0]]); vn = np.zeros((key.max() + 1, 3)); [np.add.at(vn, key[t[:, i]], fn) for i in range(3)]
            n = vn[key[t]] @ c[:, :3]; tris.append((z[t], uv[t], np.median(k[t], 1), n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-12), *self.without(p, X, plain, key, vn, uv, W)))
        z, uv, k, nn, uv0, gain = [np.concatenate([a[i] for a in tris]) for i in range(6)]; shape = (self.h, self.w); top, top0, body = np.full(shape, -1, np.int32), np.full(shape, -1, np.int32), np.zeros(shape, np.uint8)
        seen = ((uv[..., 0].max(1) > 0) & (uv[..., 0].min(1) < self.w) & (uv[..., 1].max(1) > 0) & (uv[..., 1].min(1) < self.h)); o = np.argsort(-z.mean(1)); o = o[seen[o]]; fix = lambda a: np.round(a * 16).astype(np.int32)
        for i in o:                                                                # 먼 삼각형부터 번호를 그린다
            cv2.fillConvexPoly(top, fix(uv[i]), int(i), cv2.LINE_8, 4); cv2.fillConvexPoly(top0, fix(uv0[i]), int(i), cv2.LINE_8, 4)
            if k[i] < 100: cv2.fillConvexPoly(body, fix(uv0[i]), 1, cv2.LINE_8, 4)
        r, q = np.nonzero(top >= 0); i = top[r, q]; A, B_, C_ = uv[i, 0], uv[i, 1], uv[i, 2]; x = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]; P = np.stack([q, r], 1).astype(float); area = x(B_ - A, C_ - A); area = np.where(np.abs(area) < 1e-6, 1e-6, area)
        w1, w2 = x(P - A, C_ - A) / area, x(B_ - A, P - A) / area; w = np.clip(np.stack([1 - w1 - w2, w1, w2], 1), 0, 1); w /= w.sum(1, keepdims=True)                 # 깊이와 법선은 삼각형 안에서 이어서 읽는다. 삼각형마다 한 값이면 이웃한 삼각형 사이가 몸의 경계로 보인다
        self.real = np.zeros(shape, np.uint8); self.real[r, q] = k[i]; self.z = np.full(shape, 1e6, np.float32); self.z[r, q] = (z[i] * w).sum(1); self.gain = np.ones(shape, np.float32); self.gain[r, q] = (gain[i] * w).sum(1)
        self.n = np.zeros(shape + (3,), np.float32); v = (nn[i] * w[..., None]).sum(1); self.n[r, q] = v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9); id0 = np.where(top0 >= 0, k[top0], 0).astype(np.uint8)
        self.id = id0; self.body = body > 0; self.hair = nd.binary_dilation(self.real == 100, iterations=2); g = nd.gaussian_filter(np.log2(self.gain), 1.5)[..., None]
        self.flat = np.clip(np.round(srgb(lin(self.im / 255.) * 2 ** -g) * 255), 0, 255).astype(np.uint8)

    def without(self, p, X, plain, key, vn, uv, W):
        """더한 굴곡이 없을 때의 화면의 자리와, 굴곡 때문에 밝아진 배율(삼각형의 꼭짓점마다). 고른 빛(shoot.py의 STUDIO)에서 살이 받는 빛을 법선으로 셈한다"""
        t = p["tri"]
        if plain is None or p["name"] != "limb": return uv[t], np.ones(t.shape)
        P0 = plain["pos"]; more = len(X) - len(P0)                               # 끝에 덧붙인 점(strapmesh.py의 어깨끈)에는 우리가 더한 굴곡이 없다
        moved = np.linalg.norm(p["pos"][:len(P0)] - P0, axis=1) > 0.05 if more >= 0 else np.ones(999, bool)       # undersuit.py가 몸속에서 꺼낸 점 몇 개(1% 아래)는 굴곡이 아니므로 지금 자리를 쓴다
        assert moved.mean() < .01, "plain.npz가 이 glb의 것이 아니다. plain.py를 다시 돌린다"
        P0 = np.where(moved[:, None], p["pos"][:len(P0)], P0)
        X0 = np.einsum("nk,nkij,nj->ni", p["w"] / p["w"].sum(1, keepdims=True), W[p["j"]], np.c_[np.vstack([P0, p["pos"][len(P0):]]), np.ones(len(X))])[:, :3]; fn = np.cross(X0[t[:, 1]] - X0[t[:, 0]], X0[t[:, 2]] - X0[t[:, 0]]); v0 = np.zeros_like(vn); [np.add.at(v0, key[t[:, i]], fn) for i in range(3)]
        amb, sun, _, az, el = LIGHT; az, el = np.radians(az), np.radians(el); l = self.c[:, :3] @ np.array([np.sin(az) * np.cos(el), np.sin(el), np.cos(az) * np.cos(el)]); e = lambda n: amb + sun * np.maximum((n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)) @ l, 0)
        g = e(vn) / e(v0)
        if self.light: import bodylight as LT; q = LT.at_yaw(self.light, self.yaw); g = g * 2 ** ((LT.field(vn @ self.c[:, :3], q, self.light["light"]) - LT.field(v0 @ self.c[:, :3], q, self.light["light"])) @ [.2126, .7152, .0722])            # 각도별 빛(bodylight.py)이 굴곡에 더한 명암
        return self.project(X0)[0][t], g[key[t]]

    def project(self, X):
        """세계의 점 → 화소와 카메라에서의 깊이(m)"""
        q = (X - self.c[:, 3]) @ self.c[:, :3]; z = -q[:, 2]; return np.stack([self.w / 2 + self.f * q[:, 0] / z, self.h / 2 - self.f * q[:, 1] / z], 1), z

    @staticmethod
    def part(gl, p, X, joint):
        """점마다의 부위(1부터, PARTS의 차례)"""
        idx = {n: i for i, n in enumerate(gl.jname)}; w = lambda *ns: sum((p["w"] * (p["j"] == idx[n])).sum(1) for n in ns if n in idx); k = np.full(len(X), 5); order = list(PARTS)
        up = joint("neck")[1] - joint("hips")[1]; top = joint("neck"); fw = np.cross(joint("upper_arm.L") - joint("upper_arm.R"), [0, 1, 0]); fw /= np.linalg.norm(fw)
        side = joint("upper_arm.L") - joint("upper_arm.R"); half = np.linalg.norm(side) / 2; mid = (joint("upper_arm.L") + joint("upper_arm.R")) / 2; x = np.abs((X - mid) @ (side / (2 * half))); y = X[:, 1]; deep = (X - mid) @ fw
        arm = sum(w(n) for n in gl.jname if n.startswith(("upper_arm", "forearm", "hand", "thumb", "index", "middle", "ring", "little", "pinky"))); leg = w(*[n for n in gl.jname if n.startswith(("thigh", "shin", "calf", "foot", "toe"))])
        k[(y > mid[1] - .30 * up)] = order.index("가슴팍") + 1; k[(y > mid[1] - .42 * up) & (deep < 0)] = order.index("등 위쪽") + 1
        k[(x > .62 * half) & (y > mid[1] - .02) | (arm > .5) & (y > mid[1] - .13)] = 1; k[(arm > .5) & (y <= mid[1] - .13)] = order.index("상완") + 1; elbow = (joint("forearm.L")[1] + joint("forearm.R")[1]) / 2
        k[(arm > .5) & (y < elbow)] = order.index("아래팔과 손") + 1; k[(leg > .5) & (arm < .3)] = order.index("다리") + 1; k[(y > top[1] + .045)] = 98
        return k


def original(cfg, pics, work, view, G, rise):
    """원본을 게임의 칸에 다시 그린다. 반환: 그림, 몸(머리카락과 배경을 뺀), 머리카락, 화소/mm"""
    V = cfg["views"]; size = V["size"]; img, mask, hair, cal, axis, _ = pics[view]; lm = np.load(os.path.join(work, "shape.npz"))["legs_map"]; dist = 9.0
    ppm = (G.h / 2) / (dist * np.tan(np.radians(G.d["fov"] / 2))); cy = np.array(G.d["camera"]).reshape(3, 4)[1, 3] - G.ground; cc, rr = np.meshgrid(np.arange(G.w), np.arange(G.h)); h = (cc + .5 - G.w / 2) / ppm / size
    z = np.interp((cy + (G.h / 2 - rr - .5) / ppm) / size - rise, lm[1], lm[0]); P = {"front": np.stack([h, 0 * h, z], -1), "back": np.stack([-h, 0 * h, z], -1), "left": np.stack([0 * h, h, z], -1)}[view].reshape(-1, 3)
    uv = C.to_pixel(axis, P, cal).reshape(G.h, G.w, 2).astype(np.float32); sc = lambda m: cv2.remap(m.astype(np.float32), uv[..., 0] * m.shape[1] / img.shape[1], uv[..., 1] * m.shape[0] / img.shape[0], cv2.INTER_LINEAR, borderValue=0) > .5
    pic = cv2.remap(img, uv[..., 0], uv[..., 1], cv2.INTER_AREA if ppm < 700 else cv2.INTER_LINEAR, borderValue=(255, 255, 255)); m, hk = sc(mask), sc(hair); hk = nd.binary_opening(hk & m, iterations=2); return pic, nd.binary_opening(m & ~hk, iterations=2), hk, ppm / 1000


def light_of(glb, gl):
    """glb와 같은 폴더의 목의 지도 옆에 bodylight.py의 계수가 있으면 읽는다"""
    f = glb[:-4] + "-turn-neck.json"; gl.light = json.load(open(f)) if os.path.exists(f) else None; return gl


def plain_of(work, gl):
    f = os.path.join(work, "plain.npz")
    if not os.path.exists(f): print("plain.npz가 없어서 더한 굴곡을 빼지 않는다. plain.py를 먼저 돌린다"); return None
    return np.load(f)


def holes_open(img, mask, s):
    """팔과 몸통 사이의 틈을 실루엣에서 뺀다. see.py의 실루엣은 둘러싸인 구멍을 메워서, 손이 허벅지에 닿은 그림에서는 그 틈이 몸으로 남는다. s: 그림의 m/화소"""
    f = img.astype(int); white = nd.binary_opening((f.min(-1) > 215) & (f.max(-1) - f.min(-1) < 22) & mask, iterations=2); lab_, k = nd.label(white)
    if not k: return mask
    size = np.bincount(lab_.ravel()); size[0] = 0; return mask & ~nd.binary_dilation(size[lab_] > 1.5e-4 / s ** 2, iterations=2)


def sway(bodyA, hairA, bodyB, hairB, mm, reach=30):
    """서 있는 동작이 몸을 옆으로 싣는 만큼 원본을 옮긴다. 두 실루엣이 가장 많이 겹치는 가로 이동(화소). 자세의 흔들림이 윤곽의 점수를 깎지 않게 한다. 반환한 값은 점수표에 함께 적는다"""
    skip = nd.binary_dilation(hairA | hairB, iterations=max(2, int(10 * mm))); r = int(reach * mm); best = [(np.mean((np.roll(bodyA, d, 1) ^ bodyB) & ~skip), abs(d), d) for d in range(-r, r + 1, max(1, int(mm)))]; return min(best)[2]


def suit(a):
    """수영복(남색)"""
    a = a.astype(float); return (a[..., 2] > a[..., 0] * 1.05) & (a.mean(-1) < 150) | (a.mean(-1) < 45)


def outline(m, mm):
    """가장자리의 화소와 바깥을 향한 방향(rad)"""
    e = m & ~nd.binary_erosion(m, border_value=1); g = nd.gaussian_filter(m.astype(float), max(1.5, 3 * mm)); return e, np.arctan2(-nd.sobel(g, 0), -nd.sobel(g, 1))


def gap(oa, ob, own, skip, reach):
    """판의 부위(own)의 가장자리에서 원본의 가장자리까지의 거리(화소). 바깥을 향한 방향이 비슷한(60도 안) 가장자리끼리만 짝짓는다. 팔의 안쪽 선과 몸통의 옆선이 가까이 있어도 서로 섞이지 않는다.
    큰 쪽 5%는 뺀다. reach보다 먼 것은 reach로 친다"""
    ea, ta = oa; eb, tb = ob; sel = eb & own & ~skip; d = []
    if sel.sum() < 15: return np.nan
    for c in np.arange(8) * np.pi / 4 - np.pi:
        near = lambda t, w: np.cos(t - c) > np.cos(w); s = sel & near(tb, np.pi / 8 + 1e-6); a = ea & near(ta, np.pi / 3)
        if s.any(): d.append(np.minimum(nd.distance_transform_edt(~a)[s], reach) if a.any() else np.full(int(s.sum()), reach))
    d = np.sort(np.concatenate(d)); return d[:max(1, int(len(d) * .95))].mean()


def compare(A, bodyA, hairA, B, bodyB, hairB, ids, normal, mm, day=None):
    """원본 A와 게임 B를 부위마다 견준다. 반환: 부위 → {항목: 차이}, 밝기의 차이 지도.
    빛이 온 방향(왼쪽이나 오른쪽, 위나 아래)의 차이는 온몸에서 한꺼번에 지운다: 밝기의 차이를 살의 방향(nx, ny)에 맞춘 평면을 뺀다. 가장자리로 갈수록 어두워지는 정도(nz)의 차이는 모양과 텍스처의 몫이라 남긴다"""
    oa, ob = outline(bodyA, mm), outline(bodyB, mm); hair = nd.binary_dilation(hairA | hairB, iterations=max(2, int(6 * mm))); cloth = nd.binary_dilation(suit(A) | suit(B), iterations=max(1, int(3 * mm)))
    inside = nd.binary_erosion(bodyA & bodyB, iterations=max(2, int(4 * mm))) & ~hair & ~cloth; F = [lin(x / 255.) for x in (A, B, B if day is None else np.where((ids == LEG)[..., None], B, day))]; every = inside & (ids > 0) & (ids < 98); out = {}
    if every.sum() < 500: return out, np.zeros(ids.shape)
    m = inside.astype(float); bl = lambda c, s: np.stack([nd.gaussian_filter(c[..., i] * m, s) for i in range(3)], -1) / np.maximum(nd.gaussian_filter(m, s), 1e-3)[..., None]
    k = [np.median(F[0][every], 0).mean() / np.median(f[every], 0).mean() for f in F]; L = [lab(bl(f * e, 3 * mm)) for f, e in zip(F, k)]; dL = np.where(inside, L[1][..., 0] - L[0][..., 0], 0)
    b = nd.gaussian_filter((ids > 0).astype(float), 8 * mm); N = np.stack([np.ones(ids.shape)] + [nd.gaussian_filter(normal[..., i] * (ids > 0), 8 * mm) / np.maximum(b, 1e-3) for i in (0, 1)], -1); w = np.linalg.lstsq(N[every], dL[every], rcond=None)[0]; dL = np.where(inside, dL - N @ w, 0)
    q = [lab(f * e)[..., 0] * m for f, e in zip(F, k)]; band = [(nd.gaussian_filter(c, 2 * mm) / np.maximum(nd.gaussian_filter(m, 2 * mm), 1e-3) - nd.gaussian_filter(c, 12 * mm) / np.maximum(nd.gaussian_filter(m, 12 * mm), 1e-3)) for c in q]
    for i, n in enumerate(PARTS):
        own = ids == i + 1
        if own.sum() < 400 * mm * mm: continue
        d = {"윤곽": gap(oa, ob, nd.binary_dilation(own, iterations=2), hair, 40 * mm) / mm}; s = own & inside
        if s.sum() > 900 * mm * mm:
            r = dL[s]; d["명암"] = float(np.abs(r).mean()); d["_기울기"] = float(r.mean()); d["색"] = float(np.linalg.norm(L[2][s][:, 1:] - L[0][s][:, 1:], axis=1).mean()); d["굴곡"] = float(1 - np.corrcoef(band[0][s], band[1][s])[0, 1]); d["_세기"] = float(band[1][s].std() / max(band[0][s].std(), 1e-6)); d["_칸"] = int(s.sum() / mm / mm)
        out[n] = d
    return out, dL


def points(D, scale):
    """차이 → 점수"""
    s = {k: float(np.clip(100 * (1 - (D[k] - scale[k][0]) / (scale[k][1] - scale[k][0])), 0, 100)) for k in ITEMS if np.isfinite(D.get(k, np.nan))}; w = sum(ITEMS[k] for k in s)
    return dict(s, 합=sum(ITEMS[k] * v for k, v in s.items()) / w if w else np.nan)


def main(cfg_path, work, dest, specs):
    cfg = C.config(cfg_path); S = cfg["body_score"]; os.makedirs(dest, exist_ok=True); pics = {k: (v[0], holes_open(v[0], v[1], v[3][0])) + v[2:] for k, v in VW.pictures(cfg, work, "down").items()}; rows, tiles, floor = {}, {}, None
    for spec in specs:
        name, rest = spec.split("=", 1); glb, shots = rest.split(":", 1); studio, _, noon = shots.partition(","); gl = light_of(glb, J.Glb(glb)); rise = VW.rise_of(glb); plain = plain_of(work, gl); acc = {n: {k: [] for k in ITEMS} for n in PARTS}; detail = {}
        for shot in ("b0", "b90", "b180", "u0", "u90", "u180"):
            G = Game(gl, os.path.join(studio, "noon-%s.png" % shot), plain); G.ground = G.d.get("ground", np.array(G.d["camera"]).reshape(3, 4)[1, 3] - json.load(open(os.path.join(studio, "cams.json")))[shot]["feet"][2]); view = VIEW[shot[1:]]
            A, bodyA, hairA, mm = original(cfg, pics, work, view, G, rise); dx = sway(bodyA, hairA, G.body, G.hair, mm); A, bodyA, hairA = [np.roll(a, dx, 1) for a in (A, bodyA, hairA)]; day = np.asarray(Image.open(os.path.join(noon, "noon-%s.png" % shot)).convert("RGB")) if noon else None
            d, dL = compare(A, bodyA, hairA, G.flat, G.body, G.hair, G.id, G.n, mm, day)
            if S.get("arm_fit"):                                                      # 팔의 자리가 다른 것은 윤곽에서 한 번만 센다. 명암, 굴곡, 색은 원본의 팔을 게임의 팔 자리로 옮겨 놓고 견준다
                Af, bf = AF.fit(A.astype(float), bodyA, G.real, G.z, mm, ARM, shot[1:] == "90")[:2]; e, dL = compare(np.clip(np.round(Af), 0, 255).astype(np.uint8), bf, hairA, G.flat, G.body, G.hair, G.id, G.n, mm, day)
                for n in set(e) & set(d): e[n]["윤곽"] = d[n]["윤곽"]
                d = dict(d, **e)
            detail[shot] = dict(d, _옮김=round(dx / mm, 1)); tiles.setdefault(shot, [("원본", A)]).append((name, G.im if day is None else day)); keep = ["몸통", "다리", "아래팔과 손"] if shot[0] == "b" else ["어깨와 삼각근", "상완", "가슴팍", "등 위쪽"]
            if floor is None or shot not in floor:                                    # 100점: 원본을 3 mm 옮기고 0.5% 키워 스스로와 견준 차이(맞추는 도구의 오차)
                M = np.array([[1.005, 0, 3 * mm - .0025 * G.w], [0, 1.005, 3 * mm - .0025 * G.h]]); mv = lambda a: cv2.warpAffine(a, M, (G.w, G.h), borderMode=cv2.BORDER_REPLICATE); f, _ = compare(A, bodyA, hairA, mv(A), mv(bodyA.astype(np.uint8)) > 0, mv(hairA.astype(np.uint8)) > 0, G.id, G.n, mm)
                floor = dict(floor or {}, **{shot: {k: [v[k] for n, v in f.items() if k in v and n in keep] for k in ITEMS}})
            for n in keep:
                for k in ITEMS:
                    if np.isfinite(d.get(n, {}).get(k, np.nan)): acc[n][k].append(d[n][k])
            c = np.clip(dL / 25, -1, 1); g = np.repeat(G.im.mean(-1, keepdims=True) * .35 + 150, 3, -1); g = g + np.stack([np.where(c > 0, 0, c), -np.abs(c), np.where(c < 0, 0, -c)], -1) * 170; e = lambda m: m & ~nd.binary_erosion(m); g[nd.binary_dilation(e(bodyA))] = (230, 30, 30); g[e(G.body)] = (0, 190, 240); tiles.setdefault("diff " + name, []).append((shot, np.clip(g, 0, 255).astype(np.uint8)))
        scale = {k: [float(np.nanmedian(sum((v[k] for v in floor.values()), []))), S["zero"][k]] for k in ITEMS}; D = {n: {k: float(np.mean(v)) if v else np.nan for k, v in a.items()} for n, a in acc.items()}; P = {n: points(d, scale) for n, d in D.items()}
        ok = [n for n in PARTS if np.isfinite(P[n]["합"])]; total = sum(PARTS[n] * P[n]["합"] for n in ok) / sum(PARTS[n] for n in ok); rows[name] = {"합": total, "점수": P, "차이": D, "장마다": detail}
        print("%s: %.1f점" % (name, total)); [print("  %-8s %5.1f점 | " % (n, P[n]["합"]) + "  ".join("%s %s(%.0f)" % (k, "%.2f" % D[n][k] if np.isfinite(D[n][k]) else "-", P[n].get(k, np.nan)) for k in ITEMS) + "  | 굴곡의 세기 원본의 %.0f%%" % (100 * np.nanmean([detail[s][n]["_세기"] for s in detail if "_세기" in detail[s].get(n, {}) and (s[0] == "b") == (n in ("몸통", "다리", "아래팔과 손"))] or [np.nan]))) for n in PARTS]      # 굴곡의 점수는 자리가 맞는 정도(상관)라서 세기가 약해도 높다. 세기는 점수에 넣지 않고 적기만 한다
    print("100점의 차이", {k: round(v[0], 2) for k, v in scale.items()}, "0점의 차이", S["zero"]); json.dump({"판": rows, "눈금": scale}, open(os.path.join(dest, "score.json"), "w"), ensure_ascii=False, indent=1)
    font = ImageFont.truetype(FONT, 22); W, H = 460, 500
    def sheet(cols, path, labels):
        o = Image.new("RGB", (len(cols[0]) * (W + 6), len(cols) * (H + 34)), "white"); d = ImageDraw.Draw(o)
        for r, line in enumerate(cols):
            for i, (t, a) in enumerate(line):
                h, w = a.shape[:2]; cw = int(h * W / H); im = Image.fromarray(a[:, max(0, w // 2 - cw // 2):w // 2 + cw // 2]).resize((W, H), Image.LANCZOS); o.paste(im, (i * (W + 6), r * (H + 34) + 32)); d.text((i * (W + 6) + 6, r * (H + 34) + 4), t, fill=(0, 0, 0), font=font)
        o.save(path, quality=91)
    lab_ = lambda n: n if n == "원본" else "%s  %.1f점" % (n, rows[n]["합"]); sheet([[("%s, %s" % (NAME[VIEW[s[1:]]], lab_(n)), a) for s in ("u0", "u90", "u180") for n, a in [tiles[s][i]]] for i in range(len(specs) + 1)], os.path.join(dest, "board.jpg"), None)
    for name in rows: t = tiles["diff " + name]; sheet([[("%s, %s" % (NAME[VIEW[s[1:]]], name), a) for s, a in t[3:]], [("%s, %s" % (NAME[VIEW[s[1:]]], name), a) for s, a in t[:3]]], os.path.join(dest, "diff-%s.jpg" % name.replace(" ", "_")), None)


if __name__ == "__main__": main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])
