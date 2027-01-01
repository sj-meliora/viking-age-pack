"""closing.py: 수영복 모델의 마감 채점표. 옆모습의 흠 여덟 가지를 흠마다 따로 채점하고, 게임에 있는 판보다 나빠진 각도가 없는지를 모든 방향과 여러 빛에서 확인한다
(사용자, 01-01: "A 해. 채점할 때 완벽하게 해.")

    python3 pipeline/body/closing.py <설정.json> <나갈 폴더> <기준 이름>=<모델 폴더>=<그림 폴더,...>[=<새 셰이더로 찍은 기준의 그림 폴더,...>] <이름>=<모델 폴더>=<그림 폴더,...> ...

그림 폴더는 shoot.py가 찍은 것이고, 이름의 끝이 같은 폴더(-c, -cl, -ey)끼리 짝을 짓는다. 기준은 게임에 있는 판이다. 셰이더도 함께 바꿀 때에는 기준의 모델을 새 셰이더로 찍은 그림을 네 번째로 주면, 고친 자리 밖의 검사를 모델만 바꾼 차이로 한다(셰이더가 바꾼 것은 흰 반사의 점수와 그림으로 따로 본다).
점수: 기준이 0점, 목표가 100점이다. 목표는 원본에서 잰 값이 있으면 그 값이고, 없으면 같은 그림의 둘레에 있는 깨끗한 살이나 머리카락에서 잰 값이다. 음수는 기준보다 나빠졌다는 뜻이다.
  1 눈의 선(눈꺼풀 가장자리와 쌍꺼풀의 어두운 정도), 1 속눈썹의 기울기와 길이, 1 눈동자(완전한 옆에서 검은 화소의 몫), 2 턱선, 2 뒷목, 3 귀 앞의 선, 4 귓불 뒤의 조각, 5 옆머리를 끊는 선, 5 뒷머리의 선(아래 조각이 뜬 거리), 6 머리카락의 흰 점, 7 턱 밑의 틈, 8 해를 등졌을 때의 흰 반사
깨끗한 값은 흠이 없는 둘레에서 잰 본래의 무늬라서, 견주는 두 판에서 잰 값의 평균을 함께 쓴다.
합격의 조건: 모든 흠의 점수가 기준보다 높고, 흠마다 기준보다 나빠진 그림이 한 장도 없고(fell), 어느 그림에서도 고친 자리 밖이 바뀌지 않았고(outside), 살에 새 줄이 생기지 않았고(born), 넓은 색 얼룩이 생기지 않았고(stain), 머리카락이 물러나 새로 드러난 살이 곁의 살보다 밝게 튀지 않는다(bare).
설정 closing: eye {hem 원본에서 잰 선의 밝기(단) [[게임에서의 거리(mm), 값], ...](쌍꺼풀 선의 높이가 달라서 lid_match의 fold와 crease로 옮긴 거리다), lash [기울기(도), 눈의 폭에 대한 길이], pupil 눈의 넓이에 대한 검은 화소의 몫}, jaw {y 높이의 범위, z 앞뒤의 범위}(m), ear 높이의 범위(m), ear_line 귀 앞의 선의 자리, outside [바뀐 색(ΔE), 살의 넓이에 대한 몫], born 새로 생긴 줄의 세기, stain [새로 생긴 색 얼룩의 세기(ΔE), 재지 않는 이음새 둘레(mm)], bare 새로 드러난 살이 곁의 살보다 밝은 정도(L*), fell 기준의 흠(깨끗한 값을 넘는 만큼)의 평균에 대해 이 몫보다 더 커지면 나빠진 그림으로 센다. 값은 Claude가 정했다, fleck 머리카락에 본래 있는 밝은 가닥의 넓이(mm², 이만큼은 흰 점으로 세지 않는다), nape 뒷목을 재는 빛(늦은 오후, 저녁, 집 안에서는 머리카락의 그림자 경계가 그 자리를 지나서 얼룩과 섞인다)
"""
import json, os, sys
import multiprocessing as mp
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as nd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
import bodyscore as B, common as C, judge as J, jawlines as JL
from chinseam import part
from earseam import closest

WHO = {"skin": 1, "limb": 2, "hair": 3, "strand": 3, "lash": 5}; PX = JL.PX
lum = lambda a: np.log2(B.lin(a / 255.) @ [.2126, .7152, .0722] + 1e-4)
NAME = {"line": "1 눈꺼풀의 선", "lash": "1 속눈썹", "pupil": "1 눈동자", "jaw": "2 턱선", "nape": "2 뒷목", "ear": "3 귀 앞의 선", "flap": "4 귓불 뒤의 조각", "cut": "5 머리카락을 끊는 선", "back": "5 뒷머리의 선", "fleck": "6 흰 점", "chin": "7 턱 밑의 틈", "sun": "8 흰 반사"}


def maps(gl, png):
    """그림 한 장의 지도: 부위, 텍스처의 자리, 묶은 자세의 자리, 깊이, 카메라를 보는 정도, 배율(화소/mm), 눈꺼풀 선과 속눈썹의 화면 자리"""
    d = json.load(open(png[:-4] + ".json"))
    w, h = Image.open(png).size; full = lambda r: np.vstack([np.array(r).reshape(3, 4), [0, 0, 0, 1]]); nm = lambda n: n.replace(".", "_") if n.replace(".", "_") in d["bones"] else n; c = np.array(d["camera"]).reshape(3, 4); f = h / 2 / np.tan(np.radians(d["fov"]) / 2); W = np.stack([full(d["bones"][nm(n)]) if nm(n) in d["bones"] else np.eye(4) for n in gl.jname]) @ gl.ibm; A = []; more = {}
    for p in gl.prims:
        X = np.einsum("nk,nkij,nj->ni", p["w"] / p["w"].sum(1, keepdims=True), W[p["j"]], np.c_[p["pos"], np.ones(len(p["pos"]))])[:, :3]; q = (X - c[:, 3]) @ c[:, :3]; z = -q[:, 2]; uv = np.stack([w / 2 + f * q[:, 0] / z, h / 2 - f * q[:, 1] / z], 1); t = p["tri"]; fn = np.cross(q[t[:, 1]] - q[t[:, 0]], q[t[:, 2]] - q[t[:, 0]]); vk = np.unique(np.round(p["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); vn = np.zeros((vk.max() + 1, 3)); [np.add.at(vn, vk[t[:, i]], fn) for i in range(3)]; vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12
        if p["name"] == "hair": k_ = gl.solid; t = t[k_]                                                         # 그림에서 투명한 면은 뺀다
        A.append((uv[t], z[t], p["pos"].astype(float)[t], vn[vk[t]], np.full(len(t), WHO.get(p["name"], 4)), gl.uv[p["name"]][t]))
        if p["name"] == "lash": more = dict(lash=uv, lash3=p["pos"].astype(float))
    uv, z, P, N, k, tx = [np.concatenate([a[i] for a in A]) for i in range(6)]; ok = (uv[..., 0].max(1) > 0) & (uv[..., 0].min(1) < w) & (uv[..., 1].max(1) > 0) & (uv[..., 1].min(1) < h) & (z.min(1) > .05); o = np.argsort(-z.mean(1)); o = o[ok[o]]; top = np.full((h, w), -1, np.int32); fx = np.round(uv * 16).astype(np.int32)
    for i in o: cv2.fillConvexPoly(top, fx[i], int(i), cv2.LINE_8, 4)
    r, q = np.nonzero(top >= 0); i = top[r, q]; a, b, e = uv[i, 0], uv[i, 1], uv[i, 2]; x = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]; s = np.stack([q, r], 1).astype(float); D = x(b - a, e - a); D = np.where(np.abs(D) < 1e-6, 1e-6, D); w1, w2 = x(s - a, e - a) / D, x(b - a, s - a) / D; bc = np.clip(np.stack([1 - w1 - w2, w1, w2], 1), 0, 1); bc /= bc.sum(1, keepdims=True); new = lambda n, v: np.full((h, w) + ((n,) if n > 1 else ()), v, np.float32)
    who = np.zeros((h, w), np.uint8); who[r, q] = k[i]; Z = new(1, 1e3); Z[r, q] = (z[i] * bc).sum(1); face = new(1, 0); n = (N[i] * bc[..., None]).sum(1); v = np.stack([(q - w / 2) / f, -(r - h / 2) / f, -np.ones(len(r))], 1); face[r, q] = -(n * v).sum(1) / (np.linalg.norm(n, axis=1) * np.linalg.norm(v, axis=1) + 1e-9); at = new(3, 9); at[r, q] = (P[i] * bc[..., None]).sum(1); t2 = new(2, -1); t2[r, q] = (tx[i] * bc[..., None]).sum(1)
    mm = f / np.where(who == 1, Z, 1e3).min() / 1000 if (who == 1).any() else f / 1000; return dict(who=who, mm=np.float32(mm), face=face, z=Z, at=at, uv=t2, **more)


def model(path):
    gl = J.Glb(os.path.join(path, "lady-swim.glb")); gl.uv = {p["name"]: part(gl, p["name"])[1]["TEXCOORD_0"].astype(float) for p in gl.prims}; a = np.asarray(Image.open(os.path.join(path, "lady-hair.png")).convert("RGBA"))[..., 3]; t = gl.uv["hair"][next(p for p in gl.prims if p["name"] == "hair")["tri"]]; w = np.array([(i, j, 4 - i - j) for i in range(5) for j in range(5 - i)]) / 4; q = np.clip((np.einsum("wk,tkc->twc", w, t) * len(a)).astype(int), 0, len(a) - 1); gl.solid = (a[q[..., 1], q[..., 0]] > 110).mean(1) > .4; return gl


def chin_gap(gl, o):
    """턱 밑에서 얼굴의 가장자리가 목의 면보다 밖으로 떠 있는 거리(mm)의 큰 값"""
    (_, s, T), (_, l, R) = part(gl, "skin"), part(gl, "limb"); P, Q = s["POSITION"].astype(float), l["POSITION"].astype(float); u, inv = np.unique(np.round(P * 1e6), axis=0, return_inverse=True); W = inv.ravel()[T]; E, n = np.unique(np.sort(np.concatenate([W[:, [0, 1]], W[:, [1, 2]], W[:, [2, 0]]]), 1), axis=0, return_counts=True); p = u[np.unique(E[n == 1])] / 1e6; p = p[(p[:, 1] < o["top"]) & (p[:, 2] > o["front"][0]) & (p[:, 2] < o["front"][1])]
    c = Q[R].mean(1); R = R[(np.abs(c - p.mean(0)) < .09).all(1)]; A, B_, C_ = (Q[R[:, i]] for i in range(3)); r, t = closest(p, A, B_, C_); N = np.cross(B_ - A, C_ - A)[t]; N /= np.linalg.norm(N, axis=1, keepdims=True); up = ((p - r) * N).sum(1) * 1000; return float(np.sort(np.maximum(up[up < 3], 0))[-5:].mean())


def hair_gap(gl, o):
    """뒷머리에서 아래 조각의 윗가장자리가 위 조각 밖으로 떠 있는 거리(mm)의 가운데값. 떠 있으면 비스듬한 뒤에서 가닥이 가로로 끊겨 보인다"""
    _, s, T = part(gl, "hair"); P, U = s["POSITION"].astype(float), s["TEXCOORD_0"].astype(float) * 2048; n = len(P); c = connected_components(coo_matrix((np.ones(T.size), (T.ravel(), np.roll(T, -1, 1).ravel())), (n, n)), directed=False)[1]; big = [k for k in range(c.max() + 1) if (c == k).sum() > 900]; up, dn = sorted(big, key=lambda k: U[c == k, 1].min())[:2]
    F = T[c[T[:, 0]] == up]; A, B_, C_ = (P[F[:, i]] for i in range(3)); p = P[(c == dn) & (np.abs(U[:, 1] - o["lower"]) < 20)]; r, t = closest(p, A, B_, C_); N = np.cross(B_ - A, C_ - A)[t]; N /= np.linalg.norm(N, axis=1, keepdims=True); N *= np.sign((N * (r - o["centre"]) * [1, 0, 1]).sum(1))[:, None]; return float(np.median(np.maximum(((p - r) * N).sum(1) * 1000, 0)))


def ridge(L, d, along, mask, near=3., part=5., cell=.3, wide=1.5, shift=(0.,)):
    """선 하나의 세기(밝기 L*): 선을 곧게 펴고 선을 따라 part(mm)씩 평균을 낸 단면에서, wide(mm)로 흐린 단면을 뺀 나머지의 가장 큰 값. 선을 따라 평균을 내므로 살결은 지워지고, 넓은 그늘은 흐린 단면과 함께 빠져서, 가는 선과 계단만 남는다. shift는 선을 옆으로 옮겨서 재는 거리(깨끗한 자리)이고, 여러 자리를 재면 그 가운데 가장 센 것을 준다. 선이 이보다 약하면 둘레의 결에 묻혀 보이지 않는다"""
    R = near + 2.5 * wide; out = []
    for h in shift:
        x = d - h; m = mask & (np.abs(x) < R)
        if m.sum() < 80: continue
        v, x, a = L[m], x[m], along[m]; b = np.floor((a - a.min()) / part).astype(int); n = int(2 * R / cell) + 1; k = np.clip(np.round((x + R) / cell).astype(int), 0, n - 1); S_, C_ = np.zeros((b.max() + 1, n)), np.zeros((b.max() + 1, n)); np.add.at(S_, (b, k), v); np.add.at(C_, (b, k), 1); S_, C_ = nd.gaussian_filter1d(S_, .7, axis=1), nd.gaussian_filter1d(C_, .7, axis=1); ok = C_ > 1.5; y = S_ / np.maximum(C_, 1e-6); w = wide / cell; low = nd.gaussian_filter1d(np.where(ok, y, 0), w, axis=1) / np.maximum(nd.gaussian_filter1d(ok.astype(float), w, axis=1), 1e-3)
        mid = ok & (np.abs(np.arange(n) * cell - R) <= near); full = mid.sum(1) > .6 * (2 * near / cell)
        if full.any(): out.append(float(np.where(mid, np.abs(y - low), 0)[full].max(1).mean()))
    return float(np.max(out)) if out else None


def jaw(m, L, side, o):
    """귀 밑에서 턱까지, 화면에서 얼굴의 면과 목의 면이 만나는 선의 세기와, 선에서 떨어진 깨끗한 살의 세기(L*). 선을 곧게 펴고 5 mm씩 평균을 내므로 살결에 묻히지 않는다"""
    mm, who, at, face = float(m["mm"]), m["who"], m["at"], m["face"]; flesh = ((who == 1) | (who == 2)) & (at[..., 0] * side > 0); neck = who == 2; e = flesh & (who == 1) & (at[..., 1] > o["y"][0]) & (at[..., 1] < o["y"][1]) & (at[..., 2] > o["z"][0]) & (at[..., 2] < o["z"][1]) & nd.binary_dilation(neck) & ~nd.binary_dilation(who >= 3, iterations=4); lab, n = nd.label(e, np.ones((3, 3)))
    if n: e = np.isin(lab, 1 + np.nonzero(nd.sum(e, lab, range(1, n + 1)) > 3 * mm)[0])
    if e.sum() < 10 * mm: return None
    d, ix = nd.distance_transform_edt(~e, return_indices=True); d = d / mm * np.where(neck, 1, -1); q = np.argwhere(e).astype(float); c = q.mean(0); ax = np.linalg.svd(q - c, full_matrices=False)[2][0]; al = ((ix[0] - c[0]) * ax[0] + (ix[1] - c[1]) * ax[1]) / mm; mask = flesh & (at[..., 1] > o["y"][0] - .012) & (at[..., 1] < o["y"][1] + .012) & (face > .15); a, b = ridge(L, d, al, mask, 4., 5., .3, 2.5), ridge(L, d, al, mask, 4., 5., .3, 2.5, (-16, -13, 13, 16)); return None if a is None or b is None else (a, b)


def energy(im, use, s): r = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR); return JL.lines(r, use, KEEP["jl"])[0]


def one(a):
    """그림 한 장에서 흠마다의 값과 둘레의 깨끗한 값: {흠: (값, 깨끗한 값, 무게)}"""
    name, shot, png, who = a; o, gl, c = KEEP["o"], KEEP["gl"][who], KEEP["c"]; m = maps(gl, png); im = np.asarray(Image.open(png).convert("RGB")); R = {}; mm = float(m["mm"]); s = PX / mm; g = lambda x: cv2.resize(x, None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST); cam = shot.split("/")[-1].split("-", 1)[1] if not shot.split("/")[-1].startswith(("morning", "evening", "late")) else shot.split("/")[-1].split("-", 1)[1]
    yaw = float("".join(x for x in cam if x in "-0123456789") or 0); side = 1 if yaw > 0 else -1; W_, at, face, z, uv = g(m["who"]), g(m["at"]), g(m["face"]), g(m["z"]), g(m["uv"]); flesh = (W_ == 1) | (W_ == 2); step = nd.maximum_filter(z, 5) - nd.minimum_filter(z, 5) > .006; use = flesh & ~step; e = energy(im, use, s); deep = nd.distance_transform_edt(np.pad(use, 1))[1:-1, 1:-1] / PX; calm = flesh & (deep > 2) & (face > .25)
    L = lum(cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR).astype(float))
    Lab = B.lab(B.lin(cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR) / 255.))[..., 0]
    def strip(k, d, along, mask, shift, near):
        a, b = ridge(Lab, d, along, mask, near), ridge(Lab, d, along, mask, near, shift=shift)
        if a is not None and b is not None: R[k] = (a, b, 1.)
    if abs(yaw) >= 60 and cam[0] in "wpb":
        x = at[..., 0] * side; fr = (x > 0) & flesh & use & (face > .25); r_ = jaw(m, B.lab(B.lin(im / 255.))[..., 0], side, o["jaw"])
        if r_: R["jaw"] = (*r_, 1.)
        e_ = fr & (at[..., 1] > o["ear"][0]) & (at[..., 1] < o["ear"][1]); strip("ear", (at[..., 2] - np.interp(at[..., 1], *KEEP["line"][side])) * 1000, at[..., 1] * 1000, e_, (6., 9., 12.), 1.5)
        hair = W_ == 3; t = uv * 2048; cell = [v for v in c["panel_mend"]["cells"]]; u = c["panel_mend"]["u"]; pan = hair & (uv[..., 0] > u[0]) & (uv[..., 0] < u[1]) & np.any([(uv[..., 1] > a) & (uv[..., 1] < b) for a, b in cell], 0) & (at[..., 1] > 1.465) & (at[..., 1] < 1.54)
        if cam[0] in "wp" and 80 <= abs(yaw) <= 100: R["flap"] = (float(pan.sum() / PX ** 2), 0., 1.)                                           # 귓불 뒤로 드러난 속머리의 넓이(mm²)
        v = []; who_, T0 = m["who"], m["uv"] * 2048; L0 = B.lab(B.lin(im / 255.))[..., 0]; h0 = (who_ == 3) & ~nd.binary_dilation(who_ != 3)
        for cut in c["hair_mend"]["cuts"]:
            ln = np.array(cut["line"], float); y = np.interp(T0[..., 0], ln[:, 0], ln[:, 1], left=-9999, right=-9999); d_ = T0[..., 1] - y; k_ = h0 & (y > 0); a, b = ridge(L0, d_, T0[..., 0], k_, 4., 20., 1., 5.), ridge(L0, d_, T0[..., 0], k_, 4., 20., 1., 5., (-30, -22, 22, 30))
            if a is not None and b is not None: v.append((a, b))
        if v: R["cut"] = (float(np.mean([x[0] for x in v])), float(np.mean([x[1] for x in v])), float(len(v)))
        box = [np.array(x, float) for x in c["hair_mend"]["flecks"]]; ax = 2 * c["hair_mend"]["axis"]; spot = np.zeros(hair.shape, bool)
        for x0, y0, x1, y1 in box:
            for a, b in ((x0, x1), (ax - x1, ax - x0)): spot |= hair & (t[..., 0] > a - 12) & (t[..., 0] < b + 12) & (t[..., 1] > y0 - 12) & (t[..., 1] < y1 + 12)
        if spot.sum() > 30: fill = np.where(hair, L, np.median(L[hair])); low = cv2.medianBlur((np.clip((fill + 12) / 14, 0, 1) * 255).astype(np.uint8), 15) / 255. * 14 - 12; R["fleck"] = (float((spot & (fill - low > .7)).sum() / PX ** 2), o["fleck"], 1.)        # 둘레의 머리카락보다 0.7단 넘게 밝은 넓이(mm²)
    if shot.split("/")[-1].startswith(("evening", "morning")) and abs(yaw) <= 130: R["sun"] = (float((flesh & (rgb_min(im, s) > 232) & (at[..., 1] < 1.50)).sum() / PX ** 2), 0., 1.)
    if 68 <= abs(yaw) <= 100 and cam[0] == "e": eye(R, m, im, gl, side, abs(yaw), o["eye"], mm)
    return name, shot, R


def rgb_min(im, s): return cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR).min(-1)


def eye(R, m, im, gl, side, yaw, o, mm):
    """옆에서 본 눈: 눈꺼풀 선의 둘레의 밝기를 원본에서 잰 곡선과 견주고, 속눈썹의 기울기와 길이, 눈 속의 검은 화소를 잰다"""
    uv, X = m["lash"].astype(float), m["lash3"]; half = gl.half; i = gl.hem[side]; p = uv[i]; L = lum(im.astype(float)); t = np.linspace(.45, .93, 40) * (len(p) - 1); k = np.clip(t.astype(int), 0, len(p) - 2); q = p[k] + (p[k + 1] - p[k]) * (t - k)[:, None]; T = np.gradient(q, axis=0); N = np.stack([T[:, 1], -T[:, 0]], 1); N /= np.linalg.norm(N, axis=1, keepdims=True); N *= np.sign(-N[:, 1:2])
    val = lambda d: np.median(nd.map_coordinates(L, [(q + N * d * mm)[:, 1], (q + N * d * mm)[:, 0]], order=1)); ref = np.median([val(d) for d in np.arange(7, 12, .5)]); hem = np.array(o["hem"]); err = float(np.sqrt(np.mean([(val(a) - ref - b) ** 2 for a, b in hem]))); R["line"] = (err, 0., 1.)
    g = gl.long[side]; root, tip = uv[g[:, 0]], uv[g[:, 1]]; far = np.argsort((tip - root)[:, 0] * -side)[-10:]; v = (tip - root)[far].mean(0); wide = np.abs(p[-1, 0] - p[len(p) // 3, 0]); slope = np.degrees(np.arctan2(-v[1], -v[0] * side)); R["lash"] = (float(np.hypot((slope - o["lash"][0]) / 20, (np.linalg.norm(v) / wide - o["lash"][1]) / .4)), 0., 1.) if yaw > 85 else None
    r = gl.eye_uv; e = (m["who"] == 1) & (m["uv"][..., 0] > r[0]) & (m["uv"][..., 0] < r[2]) & (m["uv"][..., 1] > r[1]) & (m["uv"][..., 1] < r[3]) & (m["at"][..., 0] * side > 0)
    if yaw > 85 and e.sum() > 60: R["pupil"] = (abs(float((L[e] < o["black"]).mean()) - o["pupil"]), 0., 1.)
    if R["lash"] is None: del R["lash"]


def blot(Lab, use, m):
    """살에서 얼룩과 띠의 세기: 살결을 지운 밝기(0.5 mm)에서 둘레 6 mm의 고른 그늘을 뺀 나머지의 크기(L*)"""
    g = lambda w: cv2.GaussianBlur(np.where(use, Lab, 0).astype(np.float32), (0, 0), w) / np.maximum(cv2.GaussianBlur(use.astype(np.float32), (0, 0), w), 1e-3); return float((g(.5 * PX) - g(6 * PX))[m].std())


def fuzz(x, use, w):
    """살 안에서만 w(mm)만큼 흐린 밝기"""
    g = lambda a: cv2.GaussianBlur(a.astype(np.float32), (0, 0), w * PX); return g(np.where(use, x, 0)) / np.maximum(g(use), 1e-3)


def same(a):
    """게임에 있는 판과 견주어, 고친 자리 밖에서 바뀐 살의 몫과 새로 생긴 줄"""
    name, shot, png, who, png0, who0 = a; m = maps(KEEP["gl"][who0], png0); mm = float(m["mm"]); s = PX / mm; g = lambda x: cv2.resize(x, None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST); f = lambda p: cv2.resize(np.asarray(Image.open(p).convert("RGB")), None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR); A, B_ = f(png0), f(png); W_, at, z, face, uv = g(m["who"]), g(m["at"]), g(m["z"]), g(m["face"]), g(m["uv"]); flesh = (W_ == 1) | (W_ == 2)
    solid = (~nd.binary_dilation(W_ == 0, iterations=2)).astype(np.float32); low = lambda x: B.lab(B.lin(np.clip(cv2.GaussianBlur(x * solid[..., None], (0, 0), 1.2) / np.maximum(cv2.GaussianBlur(solid, (0, 0), 1.2), 1e-3)[..., None], 0, 255) / 255.)); d = np.linalg.norm(low(A) - low(B_), axis=-1); q = flesh & (at[..., 1] > 1.36); allow, lids = np.zeros(W_.shape, bool), np.zeros(W_.shape, bool); side = np.sign(at[..., 0]); r = KEEP["gl"][who0].eye_uv; allow |= (W_ == 1) & (uv[..., 0] > r[0] - .002) & (uv[..., 0] < r[2] + .002) & (uv[..., 1] > r[1] - .002) & (uv[..., 1] < r[3] + .002)
    for sd in (1, -1): H = KEEP["gl"][who0].hem3[sd]; k = q & (side == sd) & (at[..., 1] > 1.52); allow[k] |= cKDTree(H).query(at[k])[0] < .018; lids |= allow.copy(); allow |= q & (side == sd) & (np.abs(at[..., 2] - np.interp(at[..., 1], *KEEP["line"][sd])) < .004) & (at[..., 1] > 1.488) & (at[..., 1] < 1.565)
    far = np.full(W_.shape, 99.); k = q & (at[..., 1] < 1.56); far[k] = KEEP["tree"].query(at[k], distance_upper_bound=.05)[0] * 1000; w = nd.binary_dilation(W_ >= 3, iterations=3) | nd.binary_dilation(W_ == 0, iterations=2); allow |= (far < 22) & (at[..., 2] < .09) | w; allow |= (W_ == 2) & (at[..., 1] > 1.425) & (at[..., 2] < .034); out = q & ~allow; bad = out & (d > KEEP["o"]["outside"][0]); lum_ = (rgb_min(np.asarray(Image.open(png0).convert("RGB")), s) > 200); bad &= ~nd.binary_dilation(lum_, iterations=3) if "evening" in shot or "morning" in shot else True
    use = flesh & ~(nd.maximum_filter(z, 3) - nd.minimum_filter(z, 3) > .012); use = use & ~lids; deep = nd.distance_transform_edt(np.pad(use, 1))[1:-1, 1:-1] / PX; h = lambda x: fuzz(x, use, .25) - fuzz(x, use, 2.); ha, hb = (h(B.lab(B.lin(x / 255.))[..., 0]) for x in (A, B_)); born = nd.uniform_filter(np.where(use & (deep > 2.5) & (face > .3) & (at[..., 1] > 1.38) & (at[..., 1] < 1.56), np.maximum(np.abs(hb) - nd.maximum_filter(np.abs(ha), int(2 * PX) + 1), 0), 0), max(3, int(.5 * PX)) | 1); i = np.unravel_index(born.argmax(), born.shape); st = stain(A, B_, use, use & (deep > 2.5) & (face > .3) & (at[..., 1] > 1.38) & (at[..., 1] < 1.56) & (KEEP["tree"].query(np.where(use[..., None], at, 9.), distance_upper_bound=.05)[0] * 1000 > KEEP["o"]["stain"][1])); j = np.unravel_index(st.argmax(), st.shape); R = {}; cam = shot.split("/")[-1]; cam = cam.split("-", 1)[1]; yaw = float("".join(x for x in cam if x in "-0123456789") or 0)
    if -125 < yaw < -70 and cam[0] in "wpb":                                                                 # 자국은 오른쪽 뒷목에만 있다
        sd = 1 if yaw > 0 else -1; fr = flesh & (W_ == 2) & (at[..., 0] * sd > 0) & (face > .25) & (nd.distance_transform_edt(np.pad(flesh & ~(nd.maximum_filter(z, 5) - nd.minimum_filter(z, 5) > .006), 1))[1:-1, 1:-1] / PX > 1.5); nape = fr & (at[..., 1] > 1.452) & (at[..., 1] < 1.488) & (at[..., 2] > -.015) & (at[..., 2] < .02); ref = fr & (at[..., 1] > 1.41) & (at[..., 1] < 1.45) & (at[..., 2] > 0) & (at[..., 2] < .04)
        if nape.sum() > 300 and ref.sum() > 300: v = [blot(B.lab(B.lin(x / 255.))[..., 0], flesh, nape) for x in (A, B_)]; n = min(blot(B.lab(B.lin(A / 255.))[..., 0], flesh, ref), .4); R["nape"] = ((v[0], n, 1.), (v[1], n, 1.))
    w1 = g(maps(KEEP["gl"][who], png)["who"]); both = flesh & ((w1 == 1) | (w1 == 2)); Lb = B.lab(B.lin(B_ / 255.))[..., 0]; lab_, cnt = nd.label(nd.binary_erosion((W_ == 3) & ((w1 == 1) | (w1 == 2))) & (np.roll(W_, 1, 0) > 0)); bare, bare_at = 0., None      # 머리카락이 물러나 새로 드러난 살이, 곁에 있던 살보다 얼마나 밝은가(L*)
    for c_ in range(1, cnt + 1):
        k = lab_ == c_
        if k.sum() < PX ** 2: continue
        y_, x_ = np.nonzero(k); r_ = int(5 * PX); bx = (slice(max(y_.min() - r_, 0), y_.max() + r_), slice(max(x_.min() - r_, 0), x_.max() + r_)); e_ = both[bx] & (nd.distance_transform_edt(~k[bx]) < 4 * PX)
        if e_.sum() > 20 and np.median(Lb[k]) - np.percentile(Lb[bx][e_], 75) > bare: bare = float(np.median(Lb[k]) - np.percentile(Lb[bx][e_], 75)); bare_at = [int(x_.mean() / s), int(y_.mean() / s)]
    return name, shot, dict(bare=bare, bare_at=bare_at, more=R, outside=float(bad.sum() / max(out.sum(), 1)), stain=float(st.max()), stain_at=[int(j[1] / s), int(j[0] / s)], born=float(born.max()), born_at=[round(float(v), 4) for v in at[i]], spot=[int(i[1]), int(i[0])], scale=s)


def stain(A, B_, use, where):
    """새로 생긴 넓은 색 얼룩(지름 2~12 mm): 1 mm로 흐린 살색에서 둘레 6 mm의 고른 색을 뺀 나머지가, 기준 판의 3 mm 안에 있던 것보다 커진 만큼(ΔE, 밝기는 빼고 색만)"""
    a, b = (np.stack([fuzz(L[..., i], use, 1.) - fuzz(L[..., i], use, 6.) for i in (1, 2)], -1) for L in (B.lab(B.lin(x / 255.)) for x in (A, B_))); r = np.linalg.norm(b, axis=-1) - nd.maximum_filter(np.linalg.norm(a, axis=-1), int(3 * PX) | 1); return nd.uniform_filter(np.where(where, np.maximum(np.minimum(np.linalg.norm(b - a, axis=-1), r), 0), 0), int(1.5 * PX) | 1)


KEEP = {}


def ready(cfg_path, dirs):
    cv2.setNumThreads(1); c = C.config(cfg_path); KEEP.update(c=c, o=c["closing"], jl=c["jaw_lines"], gl={n: model(d) for n, d in dirs.items()}); base = next(iter(KEEP["gl"].values())); KEEP["tree"] = cKDTree(JL.seam(base))
    for gl in KEEP["gl"].values():
        v = next(p for p in gl.prims if p["name"] == "lash")["pos"].astype(float); n = 28; size = 20 * (n + 12) + 44; gl.eye_uv = c["side_eye"]["lid"]["eye_uv"]; gl.half = 844; gl.hem, gl.hem3, gl.long = {}, {}, {}
        for a in (0, gl.half): i = np.arange(a, a + 44, 2); p = v[i]; i = i if abs(p[0, 0]) < abs(p[-1, 0]) else i[::-1]; sd = int(np.sign(p[:, 0].mean())); gl.hem[sd] = i; gl.hem3[sd] = v[i]; gl.long[sd] = np.array([[a + 44 + 20 * k, a + 44 + 20 * k + 8] for k in range(n)])
    KEEP["line"] = c["closing"]["ear_line"]; KEEP["line"] = {1: np.array(KEEP["line"]["left"]).T, -1: np.array(KEEP["line"]["right"]).T}


def main(cfg_path, dest, specs):
    os.makedirs(dest, exist_ok=True); fair = (specs[0].split("=") + [""])[3]; specs = ["=".join(x.split("=")[:3]) for x in specs]; sets = [(n, d, s.split(",")) for n, d, s in (x.split("=") for x in specs)]; tail = lambda a: a[a.rindex("-") + 1:]; head = sets[0]; cfg = C.config(cfg_path); o = cfg["closing"]; where = {(tail(a), f[:-4]): os.path.join(a, f) for a in head[2] for f in sorted(os.listdir(a)) if f.endswith(".png") and "warm" not in f}; twin = {(tail(a), f[:-4]): os.path.join(a, f) for a in fair.split(",") if a for f in os.listdir(a) if f.endswith(".png")}; J1, J2 = [], []
    for n, d, folders in sets:
        for a in folders:
            for f in sorted(os.listdir(a)):
                k = (tail(a), f[:-4])
                if k not in where or not f.endswith(".png"): continue
                J1.append((n, "/".join(k), os.path.join(a, f), n))
                if n != head[0] and "-e" not in k[1][4:]: J2.append((n, "/".join(k), os.path.join(a, f), n, twin.get(k, where[k]), head[0]))
    rows, keep, both = {}, {}, {}
    with mp.get_context("spawn").Pool(3, ready, (cfg_path, {n: d for n, d, _ in sets})) as pool:
        for n, k, r in pool.imap_unordered(one, J1, 2): rows.setdefault(n, {})[k] = r
        for n, k, r in pool.imap_unordered(same, J2, 2):
            keep.setdefault(n, {})[k] = r; both.setdefault(n, {})[k] = r.pop("more")
    gl_ = {n: model(d) for n, d, _ in sets}; gap = {"chin": {n: chin_gap(g, cfg["ear_seam"]["chin"]) for n, g in gl_.items()}, "back": {n: hair_gap(g, cfg["hair_join"]) for n, g in gl_.items()}}; out = {}
    for n, _, _ in sets[1:]:
        T = {}
        for key in NAME:
            if key in gap: a, b = gap[key][head[0]], gap[key][n]; T[key] = dict(score=round(100 * (1 - b / a), 1), base=round(a, 2), now=round(b, 2), clean=0., worst=None, shots=1, fell=[]); continue
            v = [(k, rows[head[0]][k][key], rows[n][k][key]) for k in rows[n] if key in rows[n][k] and key in rows[head[0]].get(k, {})]
            if key == "nape": v = [(k, *x["nape"]) for k, x in both[n].items() if "nape" in x and k.split("/")[-1].startswith(tuple(o["nape"]))]
            if not v: continue
            over = lambda x, c_: max(x[0] - c_, 0); w = np.array([a[2] for _, a, _ in v]); b0, b1 = np.array([over(a, (a[1] + b[1]) / 2) for _, a, b in v]), np.array([over(b, (a[1] + b[1]) / 2) for _, a, b in v]); i = int(np.argmax(np.where(b1 > 0, b1 - b0, -1e9))) if (b1 > 0).any() else int(np.argmax(b1 - b0)); fell = [v[j][0] for j in np.nonzero(b1 - b0 > o["fell"] * max(np.average(b0, weights=w), 1e-6))[0]]; T[key] = dict(fell=fell, score=round(float(100 * (1 - (b1 * w).sum() / max((b0 * w).sum(), 1e-6))), 1), base=round(float(np.average([a[0] for _, a, _ in v], weights=w)), 3), now=round(float(np.average([b[0] for _, _, b in v], weights=w)), 3), clean=round(float(np.average([a[1] for _, a, _ in v], weights=w)), 3), worst=[v[i][0], round(float(b0[i]), 3), round(float(b1[i]), 3)], shots=len(v), each={k: [round(a[0], 3), round(b[0], 3), round(a[1], 3)] for k, a, b in sorted(v)})
        q = keep[n]; a = max(q, key=lambda k: q[k]["outside"]); b = max(q, key=lambda k: q[k]["born"]); e = max(q, key=lambda k: q[k]["bare"]); h = max(q, key=lambda k: q[k]["stain"]); good = q[h]["stain"] <= o["stain"][0] and q[e]["bare"] <= o["bare"] and all(t["score"] > 0 and not t["fell"] for t in T.values()) and q[a]["outside"] <= o["outside"][1] and q[b]["born"] <= o["born"]; out[n] = dict(flaws=T, mean=round(float(np.mean([t["score"] for t in T.values()])), 1), outside=[a, round(q[a]["outside"], 5)], born=[b, round(q[b]["born"], 2), q[b]["born_at"]], stain=[h, round(q[h]["stain"], 2), q[h]["stain_at"]], bare=[e, round(q[e]["bare"], 1), q[e]["bare_at"]], views=len(q), ok=bool(good)); print("== %s: 평균 %.1f점, 그림 %d장, 고친 자리 밖에서 바뀐 살 %.3f%% (%s), 새로 생긴 줄 %.2f (%s, %s), 새로 생긴 색 얼룩 %.2f (%s, %s), 새로 드러난 살의 밝기 %+.1f (%s) %s" % (n, out[n]["mean"], len(q), 100 * q[a]["outside"], a, q[b]["born"], b, q[b]["born_at"], q[h]["stain"], h, q[h]["stain_at"], q[e]["bare"], e, "합격" if good else "불합격"))
        for k, t in T.items(): print("   %-14s %6.1f점 | 기준 %.3f → %.3f (깨끗한 값 %.3f) | 그림 %d장 | 가장 나쁜 그림 %s%s" % (NAME[k], t["score"], t["base"], t["now"], t["clean"], t["shots"], t["worst"], " | 기준보다 나빠진 그림 %s" % t["fell"] if t["fell"] else ""))
        out[n]["stain_all"] = {k: [round(v["stain"], 2), v["stain_at"]] for k, v in sorted(q.items(), key=lambda x: -x[1]["stain"])[:12]}
        out[n]["outside_all"] = {k: round(v["outside"], 5) for k, v in sorted(q.items(), key=lambda x: -x[1]["outside"])[:12]}; out[n]["born_all"] = {k: [round(v["born"], 2), v["born_at"], [round(x / v["scale"]) for x in v["spot"]]] for k, v in sorted(q.items(), key=lambda x: -x[1]["born"])[:12]}
    for n in out: out[n]["bare_all"] = {k: [round(v["bare"], 1), v["bare_at"]] for k, v in sorted(keep[n].items(), key=lambda x: -x[1]["bare"])[:12]}
    json.dump(out, open(os.path.join(dest, "closing.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__": main(sys.argv[1], sys.argv[2], sys.argv[3:])
