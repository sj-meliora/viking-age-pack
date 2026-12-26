#!/usr/bin/env python3
"""소매와 치마 밖으로 나오는 아래팔, 종아리, 발의 텍스처를 맨몸 그림에서 읽는다. 밤 옷에만 쓴다.

실행: python3 pipeline/people/limb.py <설정.json>#night <출력 폴더>      (texture.py, night.py 다음)

팔과 다리의 왼쪽만 그리고 오른쪽은 뒤집어 쓴다. 팔과 종아리는 통을 펼친 좌표로, 발은 바탕 메시의 좌표로 담는다.
낮은 신에 가리는 발은 따로 표시해서(cover), 게임이 맨발일 때만 그리게 한다.
결과: limb.png, limb.npz (t: 몸의 삼각형, uv: 모서리마다의 좌표, cover)
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import cloth_texture as CT  # noqa: E402
import conf  # noqa: E402
import night  # noqa: E402
import pose  # noqa: E402
import raster as R  # noqa: E402
import texture as TX  # noqa: E402


def tube(v, t, axis, lo, hi, seam):
    """통을 펼친 좌표. axis: 길이의 축(0 x, 2 z). seam: 이음매를 둘 방향(라디안)."""
    a, b = (1, 2) if axis == 0 else (0, 1); s = np.linspace(lo, hi, 14); c = []; q = v[(v[:, 0] > 0.02) & (v[:, 0] < 0.3)] if axis == 2 else v[v[:, 0] > 0.3]
    for k in s:
        m = q[np.abs(q[:, axis] - k) < 0.02]; c.append([(m[:, a].min() + m[:, a].max()) / 2, (m[:, b].min() + m[:, b].max()) / 2])
    c = nd.gaussian_filter1d(np.array(c), 1.0, axis=0, mode="nearest"); p = v[t]; l = p[..., axis]
    g = np.mod(np.arctan2(p[..., a] - np.interp(l, s, c[:, 0]), p[..., b] - np.interp(l, s, c[:, 1])) - seam, 2 * np.pi)
    w = np.ptp(g, axis=1) > np.pi; g[w] = np.where(g[w] < np.pi, g[w] + 2 * np.pi, g[w])
    return np.stack([g / (2 * np.pi) * 0.9 + 0.01, (hi - l) / (hi - lo) * 0.96 + 0.02], -1)


def main():
    cfg = conf.load(sys.argv[1]); out = sys.argv[2]; A = cfg["atlas"]["limb"]; W, H = A["size"]
    tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); V = np.load(os.path.join(out, "body_t.npz"))["v"]
    T = tp.tris[tp.tri_group == 0]; TU = tp.uv[tp.tris_uv[tp.tri_group == 0]]; c = V[T].mean(1); N = R.vnormals(V, T)
    done = {tuple(q) for q in np.load(os.path.join(out, "tex.npz"))["skin_t"].tolist()}; free = np.array([tuple(q) not in done for q in T.tolist()])
    low = c[:, 2] < A["top"]; ft = low & (TU[:, :, 1].max(1) < 0.17) & (TU[:, :, 0].max(1) < 0.42); far = free & (np.abs(c[:, 0]) > A["from_x"])
    isl = {}; M = V * [-1, 1, 1]
    for sd, sg in (("L", 1), ("R", -1)):
        q = V if sg > 0 else M; on = c[:, 0] * sg > 0
        f = T[on & ft]; u = np.stack([TU[on & ft][..., 0], 1 - TU[on & ft][..., 1]], -1); lo, hi = u.reshape(-1, 2).min(0), u.reshape(-1, 2).max(0)
        if sg < 0:
            u[..., 0] = lo[0] + hi[0] - u[..., 0]
        k = min(A["foot"][2] / (hi[0] - lo[0]) / A["foot"][3], 1 / (hi[1] - lo[1])); isl["foot", sd] = (f, (u - lo) * [k * A["foot"][3] / A["foot"][2], k])
        f = T[on & low & ~ft]; isl["leg", sd] = (f, tube(q, f, 2, A["bottom"], A["top"] + 0.01, -np.pi / 2))
        f = T[on & far]; isl["arm", sd] = (f, tube(q, f, 0, A["from_x"] - 0.01, 0.645, np.pi * 0.9))
    z = np.load(os.path.join(out, "tex.npz")); sk = TX.lin(np.asarray(Image.open(os.path.join(out, "skin.png")).convert("RGB")) / 255.); S = len(sk); hx = np.abs(V[z["skin_t"]].mean(1)[:, 0])
    e = (hx < 0.655) & (hx > 0.6); q = (z["skin_uv"][e].mean(1) * S).astype(int); tone = np.median(sk[q[:, 1], q[:, 0]], 0)
    c_ = dict(cfg); c_["cloth"] = dict(cfg["cloth"], images=cfg["images"]); views = CT.Views(c_, V, T); img = np.zeros((H, W, 3)); full = np.zeros((H, W), bool)
    for k, use in (("foot", ("front", "left", "back")), ("leg", ("front", "left", "back")), ("arm", ("front", "back"))):
        x, y, w, h = A[k]; f, uv = isl[k, "L"]; m, p, nn, tid = TX.surface(uv, V, N, f, w, h); C, Wt = {}, {}
        for v in use:
            col, wt = views.read(p[m], nn[m], v, warp=None, tol=0.02, edge=5); a = np.zeros((h, w, 3)); b = np.zeros((h, w)); a[m], b[m] = col, wt
            s = TX.srgb(a); sat = (s.max(2) - s.min(2)) / (s.max(2) + 1e-6); good = nd.binary_erosion(((sat > 0.17) & (s.max(2) > 0.25)) | ~m, iterations=2); C[v], Wt[v] = a, b * good
        o, cov, _ = TX.blend(m, C, Wt, sigma=10, ref="front", lim=1.8); print("%s: 그림에서 읽은 비율 %.2f" % (k, (cov[m] > 0.5).mean()))
        o = TX.pushpull(o, np.where(m, cov, 0)); o = TX.pushpull(o, m.astype(float))
        # 그림마다의 빛의 차이를 덜어 낸다: 넓게 번진 색을 팔다리가 함께 쓰는 살색으로 맞춘다
        l = np.stack([nd.gaussian_filter(np.where(m, o[..., i], 0), 28) for i in range(3)], -1) / np.maximum(nd.gaussian_filter(m.astype(float), 28), 1e-3)[..., None]
        o = np.clip(o * (tone / np.maximum(l, 1e-3)) ** A["even"], 0, 1); img[y:y + h, x:x + w] = o; full[y:y + h, x:x + w] = True
    i = nd.distance_transform_edt(~full, return_distances=False, return_indices=True); img = img[i[0], i[1]]
    Image.fromarray((TX.srgb(img) * 255 + 0.5).astype("u1")).save(os.path.join(out, "limb.png"))
    o = np.array(cfg["cloth"]["shoe"]["opening"], float); t, u, cv = [], [], []
    for (k, sd), (f, uv) in isl.items():
        x, y, w, h = A[k]; t.append(f); u.append((uv * [w - 1, h - 1] + [x + 0.5, y + 0.5]) / [W, H]); q = (V if sd == "L" else M)[f]; s = night.foot_s(tp, V, q.reshape(-1, 3))
        cv.append((q[..., 2] < np.interp(s, o[:, 0], o[:, 1]).reshape(-1, 3) - 0.004).all(1) if k != "arm" else np.zeros(len(f), bool))
    np.savez(os.path.join(out, "limb.npz"), t=np.concatenate(t), uv=np.concatenate(u), cover=np.concatenate(cv)); print("팔다리의 삼각형 %d, 신발에 가리는 것 %d" % (sum(map(len, t)), np.concatenate(cv).sum()))


if __name__ == "__main__":
    main()
