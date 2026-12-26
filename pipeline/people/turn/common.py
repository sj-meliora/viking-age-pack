"""도는 영상과 모델을 장마다 견주는 데 함께 쓰는 것들: 영상의 장, 카메라, 빠른 렌더러(OpenGL), 배경과의 경계.

좌표: 모형은 m, x는 인물의 왼쪽이 +, y는 뒤가 +, z는 위. 카메라는 [돌림, 숙임, 기울임(rad), 화소/mm, 가운데 x, 가운데 y]이고 원근이
없다(망원으로 찍은 영상이다). 돌림의 기준점은 C0(mm).
"""
import os
import subprocess
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd

HERE = os.path.dirname(os.path.abspath(__file__))
PEOPLE = os.path.dirname(HERE)
ROOT = os.path.normpath(os.path.join(PEOPLE, "..", ".."))
sys.path.insert(0, PEOPLE)
import conf  # noqa: E402
W, H = 1280, 720
C0 = np.array([0, -60.0, 1510.0])


def rot(y, x, r):
    cy, sy, cx, sx, cr, sr = np.cos(y), np.sin(y), np.cos(x), np.sin(x), np.cos(r), np.sin(r)
    return np.array([[cr, 0, -sr], [0, 1, 0], [sr, 0, cr]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]) @ np.array([[cy, sy, 0], [-sy, cy, 0], [0, 0, 1]])


def proj(X, p):
    """모형의 자리(mm)를 (화소 x, 화소 y, 깊이 mm)로. 깊이는 작을수록 앞."""
    q = (X - C0) @ rot(*p[:3]).T; k = p[3] if conf.LENS is None else p[3] * conf.LENS / (conf.LENS + q[..., 1])     # p[3]은 C0의 깊이에서의 화소/mm
    return np.stack([p[4] + k * q[..., 0], p[5] - k * q[..., 2], q[..., 1]], -1)


def extract(video, out):
    """영상을 장마다의 PNG로 푼다. 이미 풀었으면 그대로 쓴다."""
    os.makedirs(out, exist_ok=True)
    if not os.path.exists(os.path.join(out, "001.png")):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, os.path.join(out, "%03d.png")], check=True)
    return len([f for f in os.listdir(out) if f.endswith(".png")])


def cams(out):
    """장마다의 카메라가 든 파일: settle.py가 다듬은 것이 있으면 그것."""
    a, b = (os.path.join(out, n) for n in ("settled.npz", "shape.npz")); return "settled.npz" if os.path.exists(a) and os.path.getmtime(a) > os.path.getmtime(b) else "shape.npz"


def frame(d, i):
    return np.asarray(Image.open(os.path.join(d, "%03d.png" % (i + 1))).convert("RGB"), np.float32)


def matte(a):
    """배경이 아닌 몫(0..1)과, 배경보다 붉은 정도(살과 머리카락에서 크다)."""
    bg = np.median(a[5:400:9, 20:180:9].reshape(-1, 3), 0); d = a - bg
    rb = (a[..., 0] - a[..., 2]) - (bg[0] - bg[2])
    al = np.clip(np.maximum(rb / 45, np.abs(d).max(-1) / 70), 0, 1)
    al[655:, 1120:] = 0                                      # 구석의 표지
    m = nd.binary_fill_holes(nd.binary_opening(al > 0.5, iterations=2)); l, n = nd.label(m)
    if n > 1:
        m = l == 1 + np.argmax(np.bincount(l.ravel())[1:])
    return al, rb, m


def signed(m):
    """경계까지의 거리(화소). 바깥이 +."""
    return (nd.distance_transform_edt(~m) - nd.distance_transform_edt(m) + np.where(m, 0.5, -0.5)).astype("f4")


class GL:
    """소프트웨어 OpenGL로 장마다 몇 밀리초에 그린다. pip install moderngl, apt install libegl1 libegl-mesa0"""

    def __init__(self, w=W, h=H, samples=4):
        import moderngl
        os.environ.setdefault("EGL_PLATFORM", "surfaceless")
        self.g = moderngl; self.w, self.h = w, h
        c = self.c = moderngl.create_context(standalone=True, backend="egl", libgl="libGL.so.1", libegl="libEGL.so.1", require=330)
        c.enable(moderngl.DEPTH_TEST)
        vs = """#version 330
        in vec3 p; in vec3 b; in vec2 uv; in float k; out vec3 vb; out vec2 vuv; flat out float vk; uniform vec2 sz;
        void main(){ gl_Position=vec4(p.x/sz.x*2.0-1.0, 1.0-p.y/sz.y*2.0, clamp(p.z/400.0,-1.0,1.0), 1.0); vb=b; vuv=uv; vk=k; }"""
        self.ids = c.program(vertex_shader=vs, fragment_shader="""#version 330
        in vec3 vb; in vec2 vuv; flat in float vk; out vec4 o; uniform sampler2D t_hair; void main(){ if (vk > 0.5 && vk < 1.5 && texture(t_hair, vuv).a < 0.5) discard; o=vec4(float(gl_PrimitiveID)+1.0, vb.xy, 1.0); }""")
        self.col = c.program(vertex_shader=vs, fragment_shader=open(os.path.join(HERE, "flat.glsl")).read())
        self.f_id = c.framebuffer([c.texture((w, h), 4, dtype="f4")], c.depth_renderbuffer((w, h)))
        self.f_ms = c.framebuffer([c.renderbuffer((w, h), 4, samples=samples)], c.depth_renderbuffer((w, h), samples=samples))
        self.f_rs = c.framebuffer([c.texture((w, h), 4)])
        self.tex = {}

    def _vao(self, prog, Q, uv, kind):
        n = len(Q); d = np.zeros((n, 3, 9), "f4"); d[..., :3] = Q; d[..., 3:6] = np.eye(3); d[..., 6:8] = 0 if uv is None else uv; d[..., 8] = 0 if kind is None else kind[:, None]
        b = self.c.buffer(d.tobytes()); prog["sz"].value = (self.w, self.h)
        return b, self.c.vertex_array(prog, [(b, "3f 3f 2f 1f", "p", "b", "uv", "k")])

    def ids_of(self, Q, T, uv=None, kind=None):
        """화소마다 (삼각형 번호, 무게중심 좌표). 없는 곳은 -1. uv와 kind를 주면 머리카락의 투명한 자리는 뒤의 삼각형을 센다."""
        cut = uv is not None and "hair" in self.tex
        if cut: self.tex["hair"].use(1); self.ids["t_hair"].value = 1
        self.f_id.use(); self.f_id.clear(0, 0, 0, 0); b, v = self._vao(self.ids, Q[T], uv if cut else None, kind if cut else None); v.render()
        a = np.frombuffer(self.f_id.read(components=4, dtype="f4"), "f4").reshape(self.h, self.w, 4)[::-1]; b.release(); v.release()
        return a[..., 0].astype(int) - 1, np.stack([a[..., 1], a[..., 2], 1 - a[..., 1] - a[..., 2]], -1)

    def texture(self, name, a):
        t = self.c.texture((a.shape[1], a.shape[0]), 4, a.astype("u1").tobytes()); t.build_mipmaps(); t.filter = (self.g.LINEAR_MIPMAP_LINEAR, self.g.LINEAR); t.anisotropy = 8; self.tex[name] = t

    def shade(self, Q, T, uv, kind, bg=(168, 170, 169), **uni):
        """색을 입혀 그린 그림(uint8). kind: 0 살, 1 머리카락, 2 옷, 3 눈알."""
        self.f_ms.use(); self.f_ms.clear(*(np.array(bg) / 255), 0)
        for i, n in enumerate(("skin", "hair", "cloth")):
            if n in self.tex: self.tex[n].use(i); self.col["t_" + n].value = i
        for k, v in {**conf.LOOK, **uni}.items():
            if k in self.col: self.col[k].value = v
        b, v = self._vao(self.col, Q[T], uv, kind); self.c.enable(self.g.SAMPLE_ALPHA_TO_COVERAGE if hasattr(self.g, "SAMPLE_ALPHA_TO_COVERAGE") else 0) if False else None
        v.render(); self.c.copy_framebuffer(self.f_rs, self.f_ms); a = np.frombuffer(self.f_rs.read(components=4), "u1").reshape(self.h, self.w, 4)[::-1]; b.release(); v.release()
        return a[..., :3], a[..., 3] > 127


def edge(tid):
    """그린 모형의 가장자리 화소의 자리와 바깥 방향."""
    m = tid >= 0; e = m & ~nd.binary_erosion(m, border_value=1); y, x = np.nonzero(e)
    s = nd.gaussian_filter(m.astype("f4"), 2.5); gy, gx = np.gradient(s); n = -np.stack([gx[y, x], gy[y, x]], 1)
    return x, y, n / (np.linalg.norm(n, axis=1)[:, None] + 1e-9)
