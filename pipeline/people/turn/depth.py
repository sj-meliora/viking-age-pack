"""도는 영상의 이웃한 장들을 견주어 화소마다 깊이를 재는 것(다시점 스테레오). track.py, fuse.py, relief.py가 함께 쓴다.

모형의 깊이를 처음 값으로 두고, 앞뒤로 조금씩 옮겨 본 깊이마다 이웃한 장에 비춘 조각이 얼마나 닮았는지(정규화한 상관) 센다.
"""
import os, sys
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import numpy as np, cv2
from scipy import ndimage as nd
import conf, pose
from common import *

PARTS = ("fall", "braid_l", "braid_r", "knot", "front")


def smoothstep(x):
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def unproj(x, y, d, p):
    """화소와 깊이(mm)를 모형의 자리(mm)로. common.proj의 반대."""
    k = p[3] if conf.LENS is None else p[3] * conf.LENS / (conf.LENS + d); q = np.stack([(x - p[4]) / k, d, -(y - p[5]) / k], -1); return q @ rot(*p[:3]) + C0


def fill(d):
    i = nd.distance_transform_edt(np.isnan(d), return_distances=False, return_indices=True); return d[i[0], i[1]]


class Head:
    """몸의 살과 머리카락의 부품을 한 덩어리의 삼각형으로 든다(mm). group: 0 살, 1부터 PARTS의 차례."""

    def __init__(self, cfg, work):
        self.work = work; self.bz = dict(np.load(os.path.join(work, "body_t.npz"))); self.hz = dict(np.load(os.path.join(work, "hair.npz"))); tp = self.tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"]))
        self.skin = np.unique(tp.f[tp.group == 0]); v = self.bz["v"].astype(float).copy(); v[self.skin] = self.hz["cap_v"][self.skin]; V, T, G, n = [v], [tp.tris], [np.zeros(len(tp.tris), int)], len(v); self.at = {}
        for j, k in enumerate(PARTS):
            if k + ".v" not in self.hz: continue
            self.at[k] = (n, n + len(self.hz[k + ".v"])); V.append(self.hz[k + ".v"].astype(float)); T.append(self.hz[k + ".t"] + n); G.append(np.full(len(T[-1]), j + 1)); n = self.at[k][1]
        self.V, self.T, self.group, self.n = np.concatenate(V) * 1e3, np.concatenate(T), np.concatenate(G), len(v); self.gl = GL()

    def eye(self):
        """왼눈의 가운데(mm)."""
        e = np.unique(self.tp.f[self.tp.group == 1]); e = self.V[e]; return e[e[:, 0] > 0].mean(0)

    def ids(self, p, V=None):
        q = proj(self.V if V is None else V, p); return (q, *self.gl.ids_of(q, self.T))

    def depth(self, p, V=None):
        q, tid, bc = self.ids(p, V); return np.where(tid >= 0, (q[self.T[np.maximum(tid, 0)], 2] * bc).sum(2), np.nan), tid

    def save(self, V, scalp=None):
        """옮긴 자리를 몸과 머리카락에 적는다. scalp: 두피까지 든 살의 옮김(없으면 살의 옮김 그대로)."""
        d = (V - self.V) / 1e3; b = self.bz; h = self.hz; b["v"] = (b["v"] + d[:self.n]).astype(b["v"].dtype); h["cap_v"] = (h["cap_v"] + (d[:self.n] if scalp is None else scalp)).astype(h["cap_v"].dtype)
        for k, (a, c) in self.at.items(): h[k + ".v"] = (h[k + ".v"] + d[a:c]).astype(h[k + ".v"].dtype)
        np.savez(os.path.join(self.work, "body_t.npz"), **b); np.savez(os.path.join(self.work, "hair.npz"), **h)


def even(cost, p1, p2):
    """깊이마다의 비용(깊이, 세로, 가로)을 네 방향으로 고르게 잇는다."""
    tot = np.zeros_like(cost)
    for ax, rev in ((1, 0), (1, 1), (2, 0), (2, 1)):
        c = np.moveaxis(cost, ax, 0); c = c[::-1] if rev else c; o = np.empty_like(c); o[0] = c[0]
        for i in range(1, len(c)):
            q = o[i - 1]; m = q.min(0); u = np.minimum(q, m + p2); a = np.pad(q, ((1, 1), (0, 0)), mode="edge"); u = np.minimum(u, np.minimum(a[:-2], a[2:]) + p1); o[i] = c[i] + u - m
        tot += np.moveaxis(o[::-1] if rev else o, 0, ax)
    return tot


def measure(head, fd, P, ref, box, frames, span, step=.5, win=3, scale=2, keep=.5, p1=.03, p2=.25):
    """ref번째 장의 네모(box) 안의 깊이. span: 모형의 깊이에서 앞뒤로 살피는 폭(mm). 돌려주는 off는 모형과의 차이, score는 닮은 정도."""
    x0, y0, x1, y1 = box; p = P[ref]; d0 = nd.gaussian_filter(fill(head.depth(p)[0]), 3)[y0:y1, x0:x1]; s = scale; hh, ww = (y1 - y0) * s, (x1 - x0) * s
    gx, gy = np.meshgrid((np.arange(ww) + .5) / s + x0 - .5, (np.arange(hh) + .5) / s + y0 - .5); d0 = cv2.resize(d0.astype("f4"), (ww, hh)); g = lambda i: cv2.cvtColor(cv2.imread(os.path.join(fd, "%03d.png" % (i + 1))), cv2.COLOR_BGR2LAB).astype("f4")[..., 0]
    r = cv2.remap(g(ref), gx.astype("f4"), gy.astype("f4"), cv2.INTER_CUBIC); bl = lambda a: cv2.GaussianBlur(a, (0, 0), win * s * .6); mr = bl(r); vr = bl(r * r) - mr * mr + 4; src = [g(i) for i in frames]; ds = np.arange(-span, span + 1e-6, step); cost = np.empty((len(ds), hh, ww), "f4")
    for a, dd in enumerate(ds):
        X = unproj(gx, gy, d0 + dd, p); n = np.empty((len(frames), hh, ww), "f4")
        for b, (i, im) in enumerate(zip(frames, src)):
            q = proj(X, P[i]).astype("f4"); w = cv2.remap(im, q[..., 0], q[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE); mw = bl(w); n[b] = (bl(r * w) - mr * mw) / np.sqrt(vr * (bl(w * w) - mw * mw + 4))
        cost[a] = 1 - np.sort(n, 0)[-max(1, int(round(len(frames) * keep))):].mean(0)      # 가려진 장은 덜 닮으므로 가장 닮은 장들만 센다
    tot = even(cost, p1, p2); j = tot.argmin(0); jj = np.clip(j, 1, len(ds) - 2); I = np.ogrid[:hh, :ww]; a, b_, c_ = (tot[jj + k, I[0], I[1]] for k in (-1, 0, 1)); off = np.clip((a - c_) / (2 * (a - 2 * b_ + c_) + 1e-9), -.5, .5); d = ds[j] + np.where(j == jj, off, 0) * step
    return dict(x=gx, y=gy, d0=d0, off=d, d=d0 + d, score=1 - cost[j, I[0], I[1]], ref=ref, box=np.array(box))


class Field:
    """세제곱 B 스플라인의 격자로 적은 매끄러운 옮김. 격자의 굽은 정도(bend)를 줄여서 고르게 한다."""

    def __init__(self, lo, hi, cell):
        import scipy.sparse as sp
        self.sp, self.O, self.cell, self.N = sp, np.asarray(lo, float), cell, ((np.asarray(hi, float) - lo) / cell).astype(int) + 4; self.K = int(np.prod(self.N)); N = self.N
        e = [sp.identity(k, dtype=float) for k in N]; d2 = [sp.diags([1., -2., 1.], [0, 1, 2], shape=(k - 2, k)) for k in N]; d1 = [sp.diags([-1., 1.], [0, 1], shape=(k - 1, k)) for k in N]; k3 = lambda a, b, c: sp.kron(sp.kron(a, b), c)
        R = [k3(d2[0], e[1], e[2]), k3(e[0], d2[1], e[2]), k3(e[0], e[1], d2[2]), 1.414 * k3(d1[0], d1[1], e[2]), 1.414 * k3(d1[0], e[1], d1[2]), 1.414 * k3(e[0], d1[1], d1[2])]; self.bend = sum((r.T @ r) for r in R).tocsr()

    def __call__(self, X):
        q = (X - self.O) / self.cell; i, b = [], []; N = self.N
        for k in range(3): x = np.clip(q[:, k], 1, N[k] - 3.001); j = np.floor(x).astype(int); t = x - j; i.append(j - 1); b.append(np.stack([(1 - t) ** 3 / 6, (3 * t ** 3 - 6 * t ** 2 + 4) / 6, (-3 * t ** 3 + 3 * t ** 2 + 3 * t + 1) / 6, t ** 3 / 6], -1))
        o = np.arange(4); I = ((i[0][:, None] + o)[:, :, None, None] * N[1] + (i[1][:, None] + o)[:, None, :, None]) * N[2] + (i[2][:, None] + o)[:, None, None, :]; B = b[0][:, :, None, None] * b[1][:, None, :, None] * b[2][:, None, None, :]; n = len(X)
        return self.sp.csr_matrix((B.reshape(-1).astype("f4"), I.reshape(-1).astype("i4"), np.arange(0, 64 * n + 1, 64)), (n, self.K))
