"""pipeline/body의 스크립트가 함께 쓰는 것: 설정을 읽고, 다시 쓰는 머리(0.1.102)를 불러오고, 그림의 화소와 모형의 좌표를 오간다.

좌표는 Blender와 같다: x는 인물의 왼쪽, -y는 앞, z는 위(m). 발바닥은 z = 0이 되게 맞춘다.
"""
import json, os
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HAIR_PARTS = ("fall", "braid_l", "braid_r", "knot", "front", "fringe")


def config(path):
    with open(path) as f:
        return json.load(f)


def at(rel):
    return os.path.join(ROOT, rel)


class Head:
    """다시 쓰는 머리. 0.1.102의 작업 폴더(work/rig)에서 머리와 목의 점, 살 아틀라스의 좌표, 머리카락과 속눈썹을 읽는다.
    몸은 MakeHuman의 기본 메시와 같은 점의 번호를 쓰므로, 머리의 점은 같은 번호로 새 몸에 들어간다."""

    def __init__(self, folder):
        self.folder = folder
        s = np.load(os.path.join(folder, "skin.npz")); t = np.load(os.path.join(folder, "tex.npz"))
        self.names = [str(n) for n in s["names"]]
        self.v = s["body.v"].astype(np.float64)                    # 0.1.102의 몸(점의 번호는 바탕 메시와 같다). export.py가 게임에 넣은 점이다. 머리와 목만 쓴다
        self.t = s["body.t"]
        self.skin_t, self.skin_uv, self.kind = t["skin_t"], t["skin_uv"], t["skin_kind"]
        keep = (self.kind <= 1) & (self.v[self.skin_t].mean(1)[:, 2] > 1.2)   # 0: 머리, 1: 목 (사타구니에 남은 머리 표시 9개는 뺀다)
        self.face_t = self.skin_t[keep]; self.face_uv = self.skin_uv[keep]; self.face_kind = self.kind[keep]
        self.idx = np.unique(self.face_t)                           # 머리와 목의 점 번호
        self.parts = {p: {k: s[p + "." + k] for k in ("v", "t", "j", "w")} for p in HAIR_PARTS + ("lash",)}
        for p in self.parts: self.parts[p]["uv"] = t[p + ".uv"] if p + ".uv" in t.files else None
        self.rest = s["rest"]; self.parent = s["parent"]

    def hair_points(self):
        return np.concatenate([self.parts[p]["v"] for p in HAIR_PARTS])

    def top(self):
        """정수리의 땋은 머리까지 포함한 머리의 꼭대기 (그림의 윤곽의 꼭대기와 같은 자리)"""
        return max(float(self.hair_points()[:, 2].max()), float(self.v[self.idx, 2].max()))


def view_axis(view):
    """그림의 가로(화면의 오른쪽)가 모형의 어느 축의 어느 방향인지: 앞은 +x(인물의 왼쪽이 화면의 오른쪽), 왼쪽 옆은 +y(뒤), 뒤는 -x"""
    return {"front": (0, 1.0), "left": (1, 1.0), "back": (0, -1.0)}[view]


def to_model(view, u, v, cal):
    """그림의 화소(u, v)를 모형의 (가로 축의 값, z)로. cal은 see.py가 잰 [축척 m/px, 가로 0의 u, 바닥의 v]"""
    s, u0, v0 = cal; ax, sg = view_axis(view)
    return sg * (np.asarray(u) - u0) * s, (v0 - np.asarray(v)) * s


def to_pixel(view, P, cal):
    """모형의 점(N, 3)을 그림의 화소(N, 2)로"""
    s, u0, v0 = cal; ax, sg = view_axis(view); P = np.asarray(P)
    return np.stack([u0 + sg * P[:, ax] / s, v0 - P[:, 2] / s], -1)


# 확인 그림: 정사영으로 면을 먼 것부터 칠한다(화가의 방법). 키 1.8 m가 그림의 높이에 맞는다
VIEW_DIR = {"front": np.array([0, 1.0, 0]), "left": np.array([-1.0, 0, 0]), "back": np.array([0, -1.0, 0])}   # 카메라가 보는 방향


def shade_px(P, view, h):
    """모형의 점(3,) 또는 (N, 3)을 확인 그림의 화소로"""
    P = np.asarray(P, float); one = P.ndim == 1; P = np.atleast_2d(P); s = h / 1.8; ax, sg = view_axis(view)
    w = h if view != "left" else int(h * 0.6)
    q = np.stack([w / 2 + sg * P[:, ax] * s, h - 0.02 * h - P[:, 2] * s], -1)
    return q[0] if one else q


def shade(V, tris, view, h, color=(205, 185, 170), light=(-0.4, -0.7, 0.6), colors=None):
    """메시를 회색 조로 칠한 그림(PIL). colors가 있으면 면마다의 색"""
    from PIL import Image, ImageDraw
    w = h if view != "left" else int(h * 0.6); im = Image.new("RGB", (w, h), "white"); d = ImageDraw.Draw(im)
    a, b, c = V[tris[:, 0]], V[tris[:, 1]], V[tris[:, 2]]; n = np.cross(b - a, c - a); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    vd = VIEW_DIR[view]; vis = n @ vd < 0; depth = ((a + b + c) / 3) @ vd
    L = np.array(light, float); L /= np.linalg.norm(L); lit = 0.35 + 0.65 * np.clip(n @ L, 0, 1)
    q = shade_px(V, view, h); base = np.array(color, float)
    for i in np.nonzero(vis)[0][np.argsort(-depth[vis])]:
        col = (colors[i] if colors is not None else base) * lit[i]
        d.polygon([tuple(q[tris[i, 0]]), tuple(q[tris[i, 1]]), tuple(q[tris[i, 2]])], fill=tuple(int(x) for x in np.clip(col, 0, 255)))
    return im


def view_light(view):
    """확인 그림의 빛: 카메라 쪽의 왼쪽 위에서"""
    vd = VIEW_DIR[view]; left = {"front": np.array([-1.0, 0, 0]), "left": np.array([0, -1.0, 0]), "back": np.array([1.0, 0, 0])}[view]
    return tuple(-vd * 0.7 + left * 0.35 + np.array([0, 0, 0.6]))
