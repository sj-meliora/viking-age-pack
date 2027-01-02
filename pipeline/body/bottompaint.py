"""bottompaint.py: 비키니의 아랫도리를 팔을 내린 앞, 뒤 그림의 선에 맞춰 다시 칠한다

    MODELS=<폴더> python3 pipeline/body/bottompaint.py <설정.json> <작업 폴더> <찍은 glb> <지금 몸 텍스처.png> <고른 빛 폴더> <나갈 텍스처.png>

아랫도리는 T 자세의 앞, 옆, 뒤 그림에서 따로 칠해서, 세 그림이 만나는 골반의 옆에서 끈이 꺾이고 원본의 절반으로 가늘었다. 뒤판의 모서리에는 짙은 조각이 톱니처럼 남았고, 다리 둘레의 살에는 옛 가장자리를 메운 줄이 보였다(12-29).
  1. 골반을 위에서 본 각도(앞이 0, 뒤가 180도)와 높이로 편 판에 앞과 뒤 그림의 천을 옮긴다. 좌우는 평균해서 같게 한다.
  2. 앞과 뒤 그림이 닿지 않는 옆(side의 각도 사이)은 끈이다. 앞 그림의 끝과 뒤 그림의 끝을 부드럽게 이어 string_mm의 폭으로 그린다(옆 그림에서는 팔이 가려서 끈이 보이지 않는다).
  3. 선에서 벗어난 거리로 칠하므로 가장자리가 매끈하다. 천의 넓은 색은 지금 텍스처의 것을 좌우 평균해서 쓰고, 주름은 원본의 것을 얹는다.
  4. 천의 둘레(clear)의 살은 그 바깥의 살빛으로 메운다. 가랑이(low보다 아래)는 앞뒤 그림에서 보이지 않아 지금 텍스처를 그대로 둔다.
설정: bottom_paint = {z: [아래, 위](m, 펴는 높이), low: 이보다 아래는 그대로 둔다(m), center: 골반 가운데의 앞뒤 자리(m), side: [앞 그림을 쓰는 끝, 뒤 그림을 쓰는 시작](도), string_mm, color: 끈의 색, soft: 가장자리의 부드러움(mm), smooth: 선을 고르는 거리(mm), trim: 아래쪽의 톱니를 고르는 거리(mm), core: [가운데에서의 폭, 아래, 위](m, 앞뒤가 이어지는 접힌 곳. 모두 천으로 덮는다), wide: 천의 넓은 색을 고르는 거리(mm), fold: [주름을 재는 거리(mm), 세기], clear: [다 메우는 거리, 그대로 두는 거리](mm), calm: [다 고르는 거리, 그대로 두는 거리](mm, 옛 가장자리의 줄 자국을 넓은 살빛으로 고른다), fill: 메우는 살빛을 고르는 거리(mm)}
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodyscore as B, bodypaint as BP, views as VW, cuppaint as CP

DEG, ROW = .25, .5                                                                 # 편 판의 한 칸: 각도(도), 높이(mm)
ease = lambda t: (lambda u: u * u * (3 - 2 * u))(np.clip(t, 0, 1))


def near_mean(Q, V, at, sigma, k=120, reach=.12):
    """점 Q의 값 V를 자리 at에서 거리 sigma(m)로 고른다. 가까운 점이 멀면 그만큼 넓게 고른다"""
    size = max(sigma / 4, .0015); cell = np.unique(np.floor(Q / size).astype(int), axis=0, return_inverse=True)[1].ravel(); n = np.bincount(cell).astype(float); mean = lambda a: np.stack([np.bincount(cell, a[:, i]) for i in range(a.shape[1])], 1) / n[:, None]
    q, v = mean(Q), mean(V); d, i = cKDTree(q).query(at, k=min(k, len(q)), distance_upper_bound=reach); ok = np.isfinite(d); g = np.exp(-.5 * (np.where(ok, d, 9.) / np.maximum(sigma, d[:, :1] * .8)) ** 2) * ok; s = g.sum(1)
    return (g[..., None] * v[np.where(ok, i, 0)]).sum(1) / np.maximum(s, 1e-12)[:, None], s > 1e-9


def main(cfg_path, work, glb, tex, studio, out):
    cfg = C.config(cfg_path); o = cfg["bottom_paint"]; gl = J.Glb(glb); rise = VW.rise_of(glb); pics = {a: (v[0], B.holes_open(v[0], v[1], v[3][0])) + v[2:] for a, v in VW.pictures(cfg, work, "down").items()}; see = {}
    for shot, view in (("u0", "front"), ("u180", "back")):
        G = B.Game(gl, os.path.join(studio, "noon-%s.png" % shot)); G.ground = np.array(G.d["camera"]).reshape(3, 4)[1, 3] - json.load(open(os.path.join(studio, "cams.json")))[shot]["feet"][2]
        A, bA, hA, mm = B.original(cfg, pics, work, view, G, rise); d = B.sway(bA, hA, G.body, G.hair, mm); see[shot] = (G, np.roll(A, d, 1).astype(float), np.roll(bA, d, 1), mm)
    # 텍스처의 칸마다 골반의 자리와 살의 방향
    p = next(p for p in gl.prims if p["name"] == "limb"); prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float)
    im = np.asarray(Image.open(tex)).astype(float); N = len(im); (r, c), k, w = BP.texels(uv, p["tri"], N); t = p["tri"][k]; at = lambda q: (q[t] * w[..., None]).sum(1); P = at(np.c_[p["pos"][:, 0], -p["pos"][:, 2], p["pos"][:, 1]]); W = p["w"] / p["w"].sum(1, keepdims=True)
    arm = sum(W[:, i] * np.array([any(s in gl.jname[j] for s in ("arm", "hand", "index", "middle", "ring", "pinky", "thumb")) for j in p["j"][:, i]]) for i in range(W.shape[1])); z0, z1 = o["z"]; hip = (P[:, 2] > z0) & (P[:, 2] < z1) & (at(arm[:, None])[:, 0] < .3)
    X = see["u0"][0].X["limb"]; key = np.unique(np.round(p["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); tr = p["tri"]; fn = np.cross(X[tr[:, 1]] - X[tr[:, 0]], X[tr[:, 2]] - X[tr[:, 0]]); vn = np.zeros((key.max() + 1, 3)); [np.add.at(vn, key[tr[:, i]], fn) for i in range(3)]; vn = vn[key] / np.maximum(np.linalg.norm(vn[key], axis=1, keepdims=True), 1e-12)
    ang = np.degrees(np.arctan2(np.abs(P[:, 0]), o["center"] - P[:, 1])); cam = lambda s: np.array(see[s][0].d["camera"]).reshape(3, 4)[:, 2]; sign = np.sign(np.median((at(vn) @ cam("u0"))[hip & (ang < 30)])); face = {s: at(vn) @ cam(s) * sign for s in see}; px = {s: at(see[s][0].project(see[s][0].X["limb"])[0]) for s in see}
    px_ = im[r, c, :3]; L = B.lin(px_ / 255.); old = np.zeros((N, N), bool); old[r, c] = B.suit(px_[None].astype(np.uint8))[0]; was = old[r, c]
    # 편 판: 좌우의 칸을 함께 모은다
    H, WD = int((z1 - z0) * 1000 / ROW) + 1, int(180 / DEG) + 1
    def flat(sel, val, wt):
        a = np.clip(np.round(ang[sel] / DEG).astype(int), 0, WD - 1); b = np.clip(np.round((z1 - P[sel, 2]) * 1000 / ROW).astype(int), 0, H - 1); s, n = [nd.gaussian_filter(np.bincount(b * WD + a, v, H * WD).reshape(H, WD), 1.5, mode="constant") for v in (wt * val, wt)]; return s / np.maximum(n, 1e-12), n > 1e-4
    M = np.zeros((H, WD)); deg = np.arange(WD) * DEG; high = z1 * 1000 - np.arange(H) * ROW; a0, a1 = o["side"]; cov = {s: CP.cover(A, mm) * bA for s, (G, A, bA, mm) in see.items()}
    for s, cols in (("u0", deg <= a0), ("u180", deg >= a1)):
        m = hip & (face[s] > .15); v = nd.map_coordinates(cov[s], [px[s][m, 1], px[s][m, 0]], order=1); a, has = flat(m, v, face[s][m] ** 2); e = nd.distance_transform_edt(~has, return_indices=True)[1]; M[:, cols] = a[e[0], e[1]][:, cols]
    now, has = flat(hip, was[hip].astype(float), np.ones(hip.sum())); e = nd.distance_transform_edt(~has, return_indices=True)[1]; now = now[e[0], e[1]]; low = high < o["low"] * 1000; M[low] = now[low]
    # 옆의 끈: 앞과 뒤의 끝에서 가운데 자리와 폭을 재어 잇는다
    ends = []
    for j, side in ((int(a0 / DEG), 1), (int(a1 / DEG), -1)):
        q = []
        for i in (j - side * int(8 / DEG), j - side * int(1 / DEG)): y = np.nonzero(M[:, i] > .5)[0]; q.append((deg[i], high[y].mean(), np.ptp(high[y]))); 
        ends.append(q)
    (f0, f1), (b0, b1) = ends; x = (deg - f1[0]) / (b1[0] - f1[0]); span = b1[0] - f1[0]; s0, s1 = [(q[1][1] - q[0][1]) / (q[1][0] - q[0][0]) * span for q in ends]; rise_ = abs(b1[1] - f1[1]); s0, s1 = np.clip(s0, 0, 3 * rise_), np.clip(s1, -rise_, rise_); mid = (2 * x ** 3 - 3 * x ** 2 + 1) * f1[1] + (x ** 3 - 2 * x ** 2 + x) * s0 + (3 * x ** 2 - 2 * x ** 3) * b1[1] + (x ** 3 - x ** 2) * s1
    lean = np.hypot(1, np.gradient(mid, DEG) / 2.7)                                        # 비스듬한 곳에서는 세로로 더 두껍다(1도는 2.7 mm쯤이다)
    for i in np.nonzero((x > 0) & (x < 1))[0]: h = o["string_mm"] / 2 + (b1[2] / 2 - o["string_mm"] / 2) * ease((x[i] - .7) / .3) + (f1[2] / 2 - o["string_mm"] / 2) * ease((.3 - x[i]) / .3); h = max(h, o["string_mm"] / 2 * lean[i]); M[:, i] = np.clip(.5 + (h - np.abs(high - mid[i])) / ROW, 0, 1)
    print("끈: 앞의 끝 %.0f도 높이 %.0f 폭 %.0f mm, 뒤의 끝 %.0f도 높이 %.0f 폭 %.0f mm" % (f1 + b1))
    # 선에서 벗어난 거리(mm, 바깥이 +)
    R = np.interp(deg, *(lambda q: (q[0], nd.gaussian_filter1d(q[1], 4, mode="nearest")))((lambda b: (np.arange(0, 181, 5.), np.array([np.median(np.hypot(P[hip, 0], P[hip, 1] - o["center"])[np.abs(ang[hip] - a) < 4]) for a in b])))(np.arange(0, 181, 5.)))) * 1000; step = [ROW, float(np.radians(DEG) * R.mean())]
    wrap = lambda a: np.concatenate([a[:, 60:0:-1], a, a[:, -2:-62:-1]], 1); m = wrap(M) > .5; lab, n = nd.label(m); m = np.isin(lab, np.nonzero(np.bincount(lab.ravel()) > 400)[0][1:]); m = nd.binary_fill_holes(m); D = nd.distance_transform_edt(~m, sampling=step) - nd.distance_transform_edt(m, sampling=step); D = nd.gaussian_filter(D, [o["smooth"] / step[0], o["smooth"] / step[1]], mode="nearest")
    j_ = [(z1 - P[:, 2]) * 1000 / ROW, ang / DEG + 60]; dist = np.where(hip, nd.map_coordinates(D, j_, order=1, mode="nearest"), 99.); hold = ease((o["low"] * 1000 + 12 - P[:, 2] * 1000) / 12); new = np.clip(.5 - dist / o["soft"], 0, 1); new = np.where(hip, new * (1 - hold) + was * hold, 0)
    # 아래쪽: 앞뒤 그림의 선과 지금 선이 만나는 자리의 톱니를 살을 따라 고르고, 접힌 곳에 남은 살색 조각을 천으로 덮는다
    lo = o["low"]; zone = hip & (P[:, 2] < lo + .025); src = (P[:, 2] > z0 - .02) & (P[:, 2] < lo + .04); m, ok = near_mean(P[src], np.where(hip, new, was)[src][:, None], P[zone], o["trim"] / 1000.); q = ease((lo + .025 - P[zone, 2]) / .01); new[zone] = new[zone] * (1 - q) + np.clip(.5 + (m[:, 0] - .5) * 2.5, 0, 1) * q
    core = (np.abs(P[:, 0]) < o["core"][0]) & (P[:, 2] > o["core"][1]) & (P[:, 2] < o["core"][2]); new[core] = 1; hip = hip | core; moved, ok = near_mean(P[zone], (np.abs(new - was) > .3)[zone].astype(float)[:, None], P[zone], .003); hold[zone] *= 1 - ease(moved[:, 0] / .05); hold[core & ~was] = 0
    # 살: 옛 천과 새 천의 둘레
    ring = nd.binary_dilation(old, iterations=5)[r, c]; wash = np.maximum(ease((o["clear"][1] - dist) / (o["clear"][1] - o["clear"][0])), (ring & hip).astype(float)) * (1 - hold) * hip; good = hip & (dist > o["clear"][1]) & ~ring; gone = (wash > 0) & (new < 1); F = L.copy(); v, ok = near_mean(P[good], L[good], P[gone], o["fill"] / 1000.); i = np.nonzero(gone)[0][ok]; F[i] = L[i] * (1 - wash[i][:, None]) + v[ok] * wash[i][:, None]
    skin = hip & (new == 0) & (hold < 1); far = skin & (dist < o["calm"][1]); v, ok = near_mean(P[skin], F[skin], P[far], o["fill"] / 1000.); i2 = np.nonzero(far)[0][ok]; m_ = (ease((o["calm"][1] - dist[i2]) / (o["calm"][1] - o["calm"][0])) * (1 - hold[i2]))[:, None]; F[i2] = F[i2] * (1 - m_) + v[ok] * m_; gone = gone | far
    # 천: 넓은 색은 좌우 평균, 주름은 원본, 끈은 정한 색
    keep = hip & was & ~nd.binary_dilation(~old, iterations=5)[r, c] & (P[:, 2] > o["low"]); j = np.nonzero(new > 0)[0]; cloth = sum(.5 * near_mean(P[keep], L[keep], P[j] * [g, 1, 1], o["wide"] / 1000.)[0] for g in (1, -1)); tone = 1e-3; tot = 1e-3
    for s in see: G, A, bA, mm = see[s]; f = CP.folds(A, cov[s] > .5, mm, o); q = np.clip(face[s][j] - .25, 0, 1) ** 2; tone = tone + q * nd.map_coordinates(f, [px[s][j, 1], px[s][j, 0]], order=1, mode="nearest"); tot = tot + q
    cloth = cloth * (tone / tot)[:, None]; thin = np.interp(ang[j], [a0 - 18, a0 - 6, a1 - 4, a1 + 8], [0, 1, 1, 0]); round_ = 1 - .35 * ease((dist[j] + o["string_mm"] / 2) / (o["string_mm"] / 2)); cord = B.lin(np.array(o["color"]) / 255.)[None] * (1.15 * round_)[:, None]; cloth = cloth * (1 - thin[:, None]) + cord * thin[:, None]
    got = F.copy(); a = new[j][:, None]; h_ = hold[j][:, None]; got[j] = (F[j] * (1 - a) + cloth * a) * (1 - h_) + L[j] * h_; touch = (gone | (new > 0)) & (hold < 1); res = im.copy(); res[r[touch], c[touch], :3] = BP.to_srgb(np.clip(got[touch], 0, 1)) * 255
    full = np.zeros((N, N), bool); full[r, c] = True; e = nd.distance_transform_edt(~full, return_indices=True); pad = (e[0] > 0) & (e[0] < 9); res[pad] = res[tuple(e[1][:, pad])]; Image.fromarray(np.clip(np.round(res), 0, 255).astype(np.uint8)).save(out)
    print("아랫도리: 살로 돌린 천 %d칸, 새로 덮은 살 %d칸, 메운 살 %d칸, 나간 파일 %s" % ((hip & was & (new < .5)).sum(), (hip & ~was & (new > .5)).sum(), len(i), out))


if __name__ == "__main__": main(*sys.argv[1:7])
