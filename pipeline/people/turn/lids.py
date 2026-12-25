#!/usr/bin/env python3
"""눈꺼풀의 가장자리를 정면의 큰 그림에서 읽은 윤곽에 붙이고, 눈 둘레의 살을 그 그림에서 다시 칠한다.

실행: python3 pipeline/people/turn/lids.py <설정.json> <모형 폴더> <시험대 폴더>      (hollow.py 다음, lash.py 앞. 한 번만)

영상의 눈은 폭이 50화소뿐이라, 특징점과 영상으로 맞춘 눈은 눈머리 쪽의 흰자를 눈꺼풀이 비스듬히 덮고 있었다. 눈이 열린 모양과 속눈썹의 짙은 선이 달라서
이목구비의 자리가 맞아도 다른 사람의 눈빛으로 보였다. 정면의 큰 그림은 2.5배 선명하므로 그 그림의 윤곽(turn.lids.open)을 기준으로 삼는다.
설정: turn.lids = iris(눈동자의 가운데, 큰 그림의 화소. 눈알의 중심을 여기에 맞춰야 두 눈의 초점이 맞는다), toe(카메라를 볼 때 눈동자가 눈알의 앞 끝에서 벗어난 몫 [안쪽, 위]), open(눈마다 열린 자리의 윤곽, 큰 그림의 화소. 눈꼬리에서 위를 지나 눈머리로, 아래를 지나 눈꼬리로), reach(함께 움직이는 거리, mm),
paint(다시 칠하는 타원의 반지름 [옆, 위아래]과 옅어지는 폭, 큰 그림의 화소), wide(색을 맞추는 넓이, 화소),
more(그 밖에 큰 그림에서 칠하는 곳: center, radius, fade, wide는 큰 그림의 화소, facing은 정면을 보는
정도의 [시작, 끝], shine은 번들거림으로 보는 밝기의 [시작, 끝], gain은 결의 세기. 얼굴 전체를 이렇게 칠하면 눈썹 둘레가 어두워지고 살결이 뭉개져서 콧구멍 둘레에만 쓴다)
"""
import sys

import cv2
import numpy as np
from PIL import Image
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree

from common import GL, ROOT, cams, frame, nd, os, proj
import conf
import score
from mend import smooth
from paint import texels


def register(big, a, M, box):
    """큰 그림을 영상의 첫 장에 눈 하나의 둘레에서 겹친다(닮은꼴 변환). M은 처음 어림, box는 영상의 화소."""
    x0, y0, x1, y1 = box; z = 4; A = cv2.resize(a[y0:y1, x0:x1], None, fx=z, fy=z, interpolation=cv2.INTER_CUBIC).mean(-1).astype("f4"); T = np.float32([[z, 0, -x0 * z], [0, z, -y0 * z], [0, 0, 1]]) @ np.vstack([M, [0, 0, 1]])
    B = cv2.warpAffine(big, T[:2].astype("f4"), A.shape[::-1], flags=cv2.INTER_AREA).mean(-1).astype("f4"); f = lambda q: cv2.GaussianBlur(q, (0, 0), 3) - cv2.GaussianBlur(q, (0, 0), 30)
    c, w = cv2.findTransformECC(f(A), f(B), np.eye(2, 3, dtype="f4"), cv2.MOTION_EUCLIDEAN, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 300, 1e-7), None, 5)
    R = np.linalg.inv(np.vstack([w, [0, 0, 1]])) @ T; return c, (np.linalg.inv(np.float64([[z, 0, -x0 * z], [0, z, -y0 * z], [0, 0, 1]])) @ R)[:2]


def loop(tp, body, s):
    """눈 하나의 둘레에서 살이 터진 테두리(눈꺼풀의 가장자리)의 정점을 차례로."""
    f = tp.f[tp.group == 0]; e = np.sort(np.concatenate([f[:, [k, (k + 1) % 4]] for k in range(4)]), 1); u, c = np.unique(e, axis=0, return_counts=True); b = u[c == 1]; ev = np.unique(tp.f[tp.group == s]); o = (body[ev].min(0) + body[ev].max(0)) / 2
    b = b[np.linalg.norm(body[b].mean(1) - o, axis=1) < .03]; nb = {}
    for x, y in b: nb.setdefault(x, []).append(y); nb.setdefault(y, []).append(x)
    r = [b[0][0], nb[b[0][0]][0]]
    while True:
        q = [x for x in nb[r[-1]] if x != r[-2]]
        if not q or q[0] == r[0]: return np.array(r), ev, o
        r.append(q[0])


def center(v):
    """눈알의 가운데. 눈머리 쪽 끝은 틈을 막느라 늘여 두었으므로(carve.lids), 옆의 가운데는 위아래 끝의 정점으로 정한다."""
    c = (v.min(0) + v.max(0)) / 2; k = np.abs(v[:, 2] - c[2]) > .6 * np.ptp(v[:, 2]) / 2; c[0] = (v[k, 0].min() + v[k, 0].max()) / 2; return c


def around(q, c, h):
    return np.arctan2((q[:, 1] - c[1]) / h[1], (q[:, 0] - c[0]) / h[0])


def onto(t, P, c, h):
    """닫힌 윤곽 P에서 각도 t의 점."""
    n = len(P); d = np.concatenate([np.linspace(P[i], P[(i + 1) % n], 40, endpoint=False) for i in range(n)]); a = around(d, c, h); i = np.argsort(a); a, d = a[i], d[i]; a = np.r_[a[-1] - 2 * np.pi, a, a[0] + 2 * np.pi]; d = np.r_[d[-1:], d, d[:1]]
    return np.stack([np.interp(t, a, d[:, k]) for k in (0, 1)], 1)


def flow(big, a, M):
    """큰 그림을 영상의 첫 장에 얼굴 전체에서 겹친다: 영상의 화소마다 큰 그림의 어디인지. 닮은꼴 변환에 매끄러운 어긋남을 더한다."""
    z = 2; T = np.diag([z, z, 1.0]) @ np.vstack([M, [0, 0, 1]]); h, w = a.shape[0] * z, a.shape[1] * z; A = cv2.resize(a, (w, h), interpolation=cv2.INTER_CUBIC).mean(-1); B = cv2.warpAffine(big, T[:2], (w, h), flags=cv2.INTER_AREA).mean(-1)
    n = lambda q: np.clip((q - cv2.GaussianBlur(q, (0, 0), 24)) * 2.2 + 128, 0, 255).astype("u1"); d = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM).calc(n(A), n(B), None); d = np.stack([nd.gaussian_filter(nd.median_filter(d[..., k][::4, ::4], 9), 6) for k in (0, 1)], -1) / z; Mi = np.linalg.inv(np.vstack([M, [0, 0, 1]]))[:2]
    def at(u):
        v = np.stack([nd.map_coordinates(d[..., k], [u[:, 1] * z / 4, u[:, 0] * z / 4], order=1, mode="nearest") for k in (0, 1)], 1); return (u + v) @ Mi[:, :2].T + Mi[:, 2]
    return at


def patch(o, big, a, M, P, T, UV, K, X, N, y, x, img, cam):
    """코의 아래쪽처럼 정면에서 잘 보이는 곳을 큰 그림에서 칠한다. 넓은 얼룩(빛)은 원래의 색에 맞추고, 결과 이목구비의 가장자리만 큰 그림을 따른다."""
    u = proj(X, cam); q = flow(big, a, M)(u[:, :2]); c, r = np.array(o["center"], float), np.array(o["radius"], float); d = np.hypot(*((q - c) / r).T); j = np.flatnonzero((d < 1 + o["fade"]) & (u[:, 2] < 0) & (img[y, x, 3] < 200)); z = 2; c2 = cam.copy(); f = c @ M[:, :2].T + M[:, 2]
    c2[3] = cam[3] * z; c2[4] = (cam[4] - f[0]) * z + 640; c2[5] = (cam[5] - f[1]) * z + 360; Q = proj(P * 1e3, c2); tid, bb = GL().ids_of(Q, T); dep = np.where(tid >= 0, (Q[T[np.maximum(tid, 0)]][..., 2] * bb).sum(-1), 1e9); g = proj(X[j], c2); gx, gy = (g[:, k].round().astype(int).clip(0, m - 1) for k, m in ((0, 1280), (1, 720))); seen = g[:, 2] < nd.maximum_filter(dep, 3)[gy, gx] + .5
    s = .7; S = np.stack([nd.map_coordinates(nd.gaussian_filter(big[..., k], s), [q[j, 1], q[j, 0]], order=1) for k in range(3)], 1); old = img[y[j], x[j], :3].astype("f4"); w = (1 - smooth(d[j], 1, 1 + o["fade"])) * smooth(-N[j, 1], *o["facing"]) * seen; e = 2
    # 두 그림의 넓은 밝기: 큰 그림의 자리에 옛 색을 펼쳐 놓고 같은 넓이로 흐린다
    H, W_ = big.shape[0] // e + 1, big.shape[1] // e + 1; k = np.flatnonzero(seen & (-N[j, 1] > .15)); qi = (q[j[k]] / e).round().astype(int); qi = qi.clip(0, [W_ - 1, H - 1]); cnt = np.zeros((H, W_)); np.add.at(cnt, (qi[:, 1], qi[:, 0]), 1); L0, L1 = [], []; sg = o["wide"] / e; den = nd.gaussian_filter(cnt, sg) + 1e-6
    for v, out in ((np.log(old + 6), L0), (np.log(S + 6), L1)):
        for m in range(3): p = np.zeros((H, W_)); np.add.at(p, (qi[:, 1], qi[:, 0]), v[k, m]); out.append(nd.map_coordinates(nd.gaussian_filter(p, sg) / den, [q[j, 1] / e, q[j, 0] / e], order=1))
    dd = np.log(S + 6) - np.stack(L1, 1); l = dd.mean(1); hot = smooth(S.mean(1), *o["shine"]); dd = np.where(l[:, None] > 0, dd * (1 - hot * .85)[:, None], dd); new = np.exp(np.stack(L0, 1) + np.clip(dd * o.get("gain", 1), -1.6, .7)) - 6      # 번들거리는 곳은 둘레의 색에 맞춘다
    img[y[j], x[j], :3] = (old + (new - old) * w[:, None]).clip(0, 255); print("%s: 칠한 칸 %d" % (o["name"], (w > .5).sum()))


def main():
    import pose
    cfg = conf.load(sys.argv[1]); work, out = sys.argv[2:4]; o = cfg["turn"]["lids"]; tp = pose.Tpl(os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])); cam = np.load(os.environ.get("CAM") or os.path.join(out, cams(out)))["P"][0]
    fb, fh, fs = (os.path.join(work, n) for n in ("body_t.npz", "hair.npz", "skin.png")); b = dict(np.load(fb)); hz = dict(np.load(fh)); V = b["v"].astype(float); cap = hz["cap_v"].astype(float); skin = np.unique(tp.f[tp.group == 0]); body = V.copy(); body[skin] = cap[skin]
    big = np.asarray(Image.open(os.path.join(ROOT, cfg["close"]["front"])).convert("RGB"), "f4"); a = frame(os.path.join(out, "f"), 0); M0 = np.array(o["match"], float); eyes = []
    for s, nm in ((2, "right"), (1, "left")):
        C = np.array(o["open"][nm], float); p = C @ M0[:, :2].T + M0[:, 2]; x0, y0 = (p.min(0) - [14, 16]).astype(int); x1, y1 = (p.max(0) + [14, 16]).astype(int); cc, M = register(big, a, M0, (x0, y0, x1, y1)); go = C @ M[:, :2].T + M[:, 2]
        r, ev, c = loop(tp, body, s); px = lambda X: proj(X * 1e3, cam)[:, :2]; ic = np.array(o["iris"][nm], float) @ M[:, :2].T + M[:, 2]
        fr = V[ev[V[ev, 1].argmin()]]; fr = np.array([center(V[ev])[0], fr[1], center(V[ev])[2]])      # 눈알의 앞 끝. 눈동자의 가운데가 놓일 자리
        want = np.array([-np.sign(c[0]) * o["toe"][0], o["toe"][1]]) * 0.0125      # 카메라를 볼 때 앞 끝에서 벗어나는 만큼(안쪽, 위)
        mv = np.zeros(3)
        for _ in range(5):
            X = (fr + mv + [want[0], 0, want[1]])[None]; J = np.stack([(px(X + [1e-5, 0, 0]) - px(X))[0] / 1e-5, (px(X + [0, 0, 1e-5]) - px(X))[0] / 1e-5], -1); mv[[0, 2]] += np.linalg.solve(J, ic - px(X)[0])
        V[ev] += mv; body[ev] += mv; c = center(V[ev]); print("%s: 눈알을 옆으로 %+.2f, 위로 %+.2f mm 옮김" % (nm, mv[0] * 1e3, mv[2] * 1e3))
        px = lambda X: proj(X * 1e3, cam)[:, :2]; q = px(body[r]); mid = go.mean(0); h = np.ptp(go, 0) / 2; m0 = (q.min(0) + q.max(0)) / 2; h0 = np.ptp(q, 0) / 2; t = around(q, m0, h0); to = onto(t, go, mid, h)
        print("%s: 그림과 영상이 겹친 정도 %.3f, 가장자리의 어긋남 중앙 %.2f, 가장 큰 곳 %.2f (영상 화소)" % (nm, cc, np.median(np.linalg.norm(to - q, axis=1)), np.linalg.norm(to - q, axis=1).max()))
        k = cam[3]; near = np.flatnonzero(np.linalg.norm((body - c) * [1, .9, 1], axis=1) < .040); near = np.setdiff1d(near, np.concatenate([np.unique(tp.f[tp.group == g]) for g in (1, 2)])); near = near[body[near, 1] < c[1] + .012]; Q = px(body[near])
        ring = np.stack([mid + (h0 + o["reach"][1] * k) * [np.cos(v), np.sin(v)] for v in np.linspace(0, 2 * np.pi, 40, endpoint=False)]); A = np.r_[q, ring]; D = np.r_[to - q, np.zeros((40, 2))]; i = np.unique(np.round(A, 2), axis=0, return_index=True)[1]
        F = RBFInterpolator(A[i], D[i], kernel="linear", smoothing=o.get("smooth", .02)); d = cKDTree(np.concatenate([np.linspace(q[j], q[(j + 1) % len(q)], 12) for j in range(len(q))])).query(Q)[0] / k; w = 1 - smooth(d, *o["reach"]); goal = Q + F(Q) * w[:, None]
        R0 = np.linalg.norm(body[near] - c, axis=1); slide = 1 - smooth(R0, .0165, .0205); X = body[near].copy()
        for _ in range(6):                                   # 화면에서의 자리를 맞추되, 눈알 가까이의 살은 눈알의 겉을 따라 미끄러진다
            e = goal - px(X); J = np.stack([(px(X + [1e-5, 0, 0]) - px(X)) / 1e-5, (px(X + [0, 0, 1e-5]) - px(X)) / 1e-5], -1); X[:, [0, 2]] += np.linalg.solve(J, e[..., None])[..., 0]
            y = c[1] - np.sqrt(np.maximum(R0 ** 2 - (X[:, 0] - c[0]) ** 2 - (X[:, 2] - c[2]) ** 2, 1e-8)); X[:, 1] += (y - X[:, 1]) * slide * (body[near, 1] < c[1])
        mv = X - body[near]; V[near] += mv; m = np.isin(near, skin); cap[near[m]] += mv[m]; body[near] = X; eyes.append((nm, M, C)); print("   옮긴 정점 %d, 옮긴 거리의 90%% %.2f mm, 남은 어긋남 %.2f 화소" % ((w > .02).sum(), 1e3 * np.percentile(np.linalg.norm(mv, axis=1)[w > .02], 90), np.linalg.norm(px(body[r]) - to, axis=1).max()))
    b["v"] = V.astype(b["v"].dtype); hz["cap_v"] = cap.astype(hz["cap_v"].dtype); np.savez(fb, **b); np.savez(fh, **hz)
    # 눈 둘레를 큰 그림에서 칠한다. 정면에서 보이는 살만 칠하고, 색은 원래의 텍스처(빛을 뗀 색)에 넓게 맞춘다
    P, T, UV, K, e = score.load(cfg, work); img = np.asarray(Image.open(fs).convert("RGBA")).copy(); n = img.shape[0]; st = T[K == 0]; su = UV[K == 0]; td, bc = texels(GL(n, n, 1), su, n); y, x = np.nonzero(td >= 0); t = td[y, x]; X = (P[st[t]] * bc[y, x][..., None]).sum(1) * 1e3
    for f in o.get("more", []): patch(f, big, a, M0, P, T, UV, K, X, (score.normals(P, st)[t] * bc[y, x][..., None]).sum(1), y, x, img, cam)
    z = 6; c2 = cam.copy(); gl = GL()
    for nm, M, C in eyes:
        Mi = np.linalg.inv(np.vstack([M, [0, 0, 1]]))[:2]; u = proj(X, cam); q = u[:, :2] @ Mi[:, :2].T + Mi[:, 2]; mid = C.mean(0); rx, ry, fade = o["paint"]; r = np.hypot((q[:, 0] - mid[0]) / rx, (q[:, 1] - mid[1] - o.get("lower", 0)) / ry); j = np.flatnonzero((r < 1 + fade) & (u[:, 2] < -20))
        f = mid @ M[:, :2].T + M[:, 2]; c2[3] = cam[3] * z; c2[4] = (cam[4] - f[0]) * z + 640; c2[5] = (cam[5] - f[1]) * z + 360; tid, bb = gl.ids_of(proj(P * 1e3, c2), T); dep = np.where(tid >= 0, (proj(P * 1e3, c2)[T[np.maximum(tid, 0)]][..., 2] * bb).sum(-1), 1e9)
        g = proj(X[j], c2); gx, gy = (g[:, k].round().astype(int).clip(1, v - 2) for k, v in ((0, 1280), (1, 720))); zz = nd.maximum_filter(dep, 3)[gy, gx]; seen = g[:, 2] < zz + .45
        J = np.ptp(q[j], 0); den = np.sqrt(np.prod(J) / len(j)); print("%s: 텍스처의 한 칸이 큰 그림의 %.2f 화소" % (nm, den))
        co = nd.gaussian_filter(big[..., :3], (den * .5, den * .5, 0)); S = np.stack([nd.map_coordinates(co[..., k], [q[j, 1], q[j, 0]], order=1) for k in range(3)], 1); old = img[y[j], x[j], :3].astype("f4")
        far = cKDTree(np.concatenate([np.linspace(C[i], C[(i + 1) % len(C)], 20) for i in range(len(C))])).query(q[j])[0]; ls, lo = S.mean(1), old.mean(1); ok = seen & (far > 9) & (ls > 70) & (lo > 60); ok = np.flatnonzero(ok); ok = ok[:: max(1, len(ok) // 6000)]
        dd, ii = cKDTree(q[j[ok]]).query(q[j], k=min(700, len(ok))); wg = np.exp(-(dd / o["wide"]) ** 2) + 1e-6; ratio = np.exp((wg[..., None] * np.log((old[ok] + 4) / (S[ok] + 4))[ii]).sum(1) / wg.sum(1)[:, None]); new = S * ratio
        v = np.flatnonzero(seen); near = cKDTree(X[j[v]]).query(X[j])[1]; new = np.where(seen[:, None], new, new[v][near]); w = (1 - smooth(r[j], 1, 1 + fade)) * np.where(seen, 1, 1 - smooth(far, 6, 14)); img[y[j], x[j], :3] = (old + (new - old) * w[:, None]).clip(0, 255)
        print("%s: 칠한 화소 %d (정면에서 보이는 몫 %.0f%%), 색의 배율 중앙 %s" % (nm, (w > .5).sum(), 100 * seen.mean(), np.median(ratio, 0).round(2)))
    dist, ij = nd.distance_transform_edt(td < 0, return_indices=True); ed = (dist > 0) & (dist < 7); img[ed, :3] = img[ij[0][ed], ij[1][ed], :3]; Image.fromarray(img).save(fs)


if __name__ == "__main__":
    main()
